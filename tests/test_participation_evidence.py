import pytest
import ledger


def prepare(two=False):
    with ledger.connect() as con:
        con.execute("UPDATE home SET enrolled=0 WHERE feeder_id='F-12'")
        con.execute("""UPDATE home SET enrolled=1,medical=0,skipped=0,online=1,reach=1,turns=0,
                    soc_est=.95,soc_true=.95,cap_kwh=2,backed_kw=.2 WHERE id BETWEEN 1 AND ?""",(2 if two else 1,))


@pytest.mark.parametrize('kind,reason',[('consent_loss','CONSENT_WITHDRAWN'),('medical_change','MEDICAL_PROTECTED')])
@pytest.mark.parametrize('action',['step','close','abort'])
def test_active_participation_changes_release_and_replay(client,kind,reason,action):
    prepare()
    eid=client.post('/events',json={'forecast_deficit_kw':.1}).json()['event_id']
    path=f'/events/{eid}'
    client.get(path+'/proposal').raise_for_status()
    client.post(path+'/approve').raise_for_status()
    fault=client.post(path+'/inject-fault',json={'type':kind,'count':1})
    assert fault.status_code==200
    assert client.post(path+'/'+action).status_code==200
    with ledger.connect() as con:
        dispatch=con.execute('SELECT status,release_reason,kwh FROM dispatch WHERE event_id=?',(int(eid[2:]),)).fetchone()
        relay=con.execute('SELECT relay_state FROM device WHERE home_id=1').fetchone()[0]
    assert dispatch['status']=='relay_confirmed_closed' and dispatch['release_reason']==reason
    assert dispatch['kwh']==0 and relay=='closed'
    if action=='step': client.post(path+'/close').raise_for_status()
    result=client.post(path+'/verify-replay').json()
    assert result['matched'],result


def test_command_evidence_distinguishes_acknowledgement_and_measurement(client):
    prepare(two=True)
    with ledger.connect() as con:
        con.execute('UPDATE home SET reach=0 WHERE id=1')
    eid=client.post('/events',json={'forecast_deficit_kw':.3}).json()['event_id']
    path=f'/events/{eid}'
    p=client.get(path+'/proposal').json()
    assert p['recruited_homes']==2
    state=client.post(path+'/approve').json()
    summary=state['command_summary']
    assert summary=={'commanded':2,'acknowledged':1,'ever_reported_open':1,
                    'currently_reported_open':1,'no_ack':1,'measured_reduction_kw':None}
    after=client.post(path+'/close').json()['command_summary']
    assert after['currently_reported_open']==0 and after['ever_reported_open']==1
    assert client.post(path+'/verify-replay').json()['matched']


@pytest.mark.parametrize('kind',['consent_loss','medical_change'])
def test_participation_fault_requires_active_relay(client,proposed,kind):
    assert client.post(f'/events/{proposed}/inject-fault',json={'type':kind,'count':1}).status_code==409


@pytest.mark.parametrize('field,value,reason',[('enrolled',None,'CONSENT_WITHDRAWN'),
    ('medical',None,'MEDICAL_PROTECTED'),('skipped',None,'REVOKED_MID_EVENT')])
def test_unknown_participation_protection_fails_closed(field,value,reason):
    from api.controller import active_data_issue
    home={'medical':0,'enrolled':1,'skipped':0,'online':1,'last_telemetry_ts':1000,'soc_est':.9}
    home[field]=value
    assert active_data_issue(home,1000)==reason
