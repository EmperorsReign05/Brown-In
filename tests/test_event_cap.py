import pytest
import ledger


def prepare(client):
    with ledger.connect() as con:
        con.execute("UPDATE home SET enrolled=0 WHERE feeder_id='F-12'")
        con.execute("""UPDATE home SET enrolled=1,medical=0,skipped=0,online=1,reach=1,turns=0,
                    battery_type='lead_acid',soc_est=.95,soc_true=.95,cap_kwh=2,backed_kw=.2
                    WHERE id BETWEEN 1 AND 4""")
        for hid in range(1,5):
            con.execute("INSERT OR REPLACE INTO network_mapping VALUES(?,'SIM-T-F-12',1,?)",
                        (hid,'{"A":0.5,"B":0.5}'))


def test_cap_refuses_plan_that_cannot_cover_request(client):
    prepare(client)
    assert client.post('/events',json={'max_active_kw':0}).status_code==422
    eid=client.post('/events',json={'forecast_deficit_kw':.5,'max_active_kw':.4}).json()['event_id']
    proposal=client.get(f'/events/{eid}/proposal').json()
    assert proposal['recommended_action']=='refuse_unsafe'
    assert proposal['cap_allows_request'] is False
    assert proposal['proposed_total_kw']==pytest.approx(.4)
    assert client.post(f'/events/{eid}/approve').status_code==409


def test_cap_applies_to_replacement_and_replays(client):
    prepare(client)
    eid=client.post('/events',json={'forecast_deficit_kw':.35,'max_active_kw':.4}).json()['event_id']
    path=f'/events/{eid}'
    proposal=client.get(path+'/proposal').json()
    assert proposal['recommended_action']=='dispatch' and proposal['proposed_total_kw']==pytest.approx(.4)
    assert client.post(path+'/approve').json()['relief_kw']<=.4+1e-9
    client.post(path+'/inject-fault',json={'type':'gateway_loss','count':1}).raise_for_status()
    state=client.post(path+'/step').json()
    assert state['relief_kw']<=.4+1e-9 and state['max_active_kw']==.4
    client.post(path+'/close').raise_for_status()
    check=client.post(path+'/verify-replay').json()
    assert check['matched'],check


def test_phase_cap_counts_entire_home_load(client):
    prepare(client)
    base={'target_phase':'A','forecast_deficit_kw':.25}
    eid=client.post('/events',json={**base,'max_active_kw':.4}).json()['event_id']
    p=client.get(f'/events/{eid}/proposal').json()
    assert p['recommended_action']=='refuse_unsafe'
    assert p['expected_relief_kw']==pytest.approx(.2)
    assert p['proposed_total_kw']==pytest.approx(.4)
    eid=client.post('/events',json={**base,'max_active_kw':.6}).json()['event_id']
    path=f'/events/{eid}'
    p=client.get(path+'/proposal').json()
    assert p['recommended_action']=='dispatch' and p['proposed_total_kw']==pytest.approx(.6)
    state=client.post(path+'/approve').json()
    assert state['relief_kw']<=.6+1e-9
    client.post(path+'/step').raise_for_status()
    client.post(path+'/close').raise_for_status()
    assert client.post(path+'/verify-replay').json()['matched']


def test_cap_rechecked_when_active_load_changes(client):
    prepare(client)
    eid=client.post('/events',json={'forecast_deficit_kw':.35,'max_active_kw':.4}).json()['event_id']
    path=f'/events/{eid}'
    client.get(path+'/proposal').raise_for_status()
    client.post(path+'/approve').raise_for_status()
    with ledger.connect() as con:
        home=con.execute("SELECT home_id FROM dispatch WHERE event_id=? AND status='relay_confirmed_open' ORDER BY id LIMIT 1",(int(eid[2:]),)).fetchone()[0]
        con.execute('UPDATE home SET backed_kw=.4 WHERE id=?',(home,))
    state=client.post(path+'/step').json()
    assert state['relief_kw'] <= .4+1e-9
    with ledger.connect() as con:
        count=con.execute("SELECT COUNT(*) FROM dispatch WHERE event_id=? AND release_reason='EVENT_CAP_EXCEEDED'",(int(eid[2:]),)).fetchone()[0]
    assert count==1


def test_invalid_active_load_releases_and_does_not_invent_recovery(client):
    prepare(client)
    eid=client.post('/events',json={'forecast_deficit_kw':.35,'max_active_kw':.4}).json()['event_id']
    path=f'/events/{eid}'
    client.get(path+'/proposal').raise_for_status()
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    with ledger.connect() as con:
        home=con.execute("SELECT home_id FROM dispatch WHERE event_id=? AND status='relay_confirmed_open' ORDER BY id LIMIT 1",(int(eid[2:]),)).fetchone()[0]
        con.execute('UPDATE home SET backed_kw=NULL WHERE id=?',(home,))
    closed=client.post(path+'/close')
    assert closed.status_code==200,closed.text
    assert closed.json()['rebound'] is None and closed.json()['recovery_unavailable']
    with ledger.connect() as con:
        row=con.execute('SELECT status,release_reason FROM dispatch WHERE event_id=? AND home_id=?',(int(eid[2:]),home)).fetchone()
        assert row['status']=='relay_confirmed_closed' and row['release_reason']=='BATTERY_DATA_INVALID'
        assert con.execute("SELECT COUNT(*) FROM audit WHERE event_id=? AND type='recovery_unavailable'",(int(eid[2:]),)).fetchone()[0]==1


def test_wave_cap_refuses_inadequate_first_wave_and_validates(client):
    prepare(client)
    for value in (0,-1,10001):
        assert client.post('/events',json={'max_wave_kw':value}).status_code==422
    eid=client.post('/events',json={'forecast_deficit_kw':.35,'max_wave_kw':.2}).json()['event_id']
    proposal=client.get(f'/events/{eid}/proposal').json()
    assert proposal['recommended_action']=='refuse_unsafe'
    assert proposal['max_wave_kw']==.2 and not proposal['cap_allows_request']
    assert proposal['exclusions']['WAVE_CAP']>0
    assert client.post(f'/events/{eid}/approve').status_code==409


@pytest.mark.parametrize('phase',[None,'A'])
def test_wave_cap_combines_with_event_cap_and_replays_replacements(client,phase):
    prepare(client)
    body={'forecast_deficit_kw':.15 if phase else .35,'max_active_kw':.6,'max_wave_kw':.4}
    if phase: body['target_phase']=phase
    eid=client.post('/events',json=body).json()['event_id']
    path=f'/events/{eid}'
    proposal=client.get(path+'/proposal').json()
    assert proposal['recommended_action']=='dispatch'
    assert proposal['proposed_total_kw'] <= .4+1e-9
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/inject-fault',json={'type':'gateway_loss','count':1}).raise_for_status()
    state=client.post(path+'/step').json()
    assert state['max_wave_kw']==.4 and state['relief_kw']<=.6+1e-9
    with ledger.connect() as con:
        waves=con.execute('SELECT d.wave,SUM(h.backed_kw) AS kw FROM dispatch d JOIN home h ON h.id=d.home_id WHERE d.event_id=? GROUP BY d.wave',(int(eid[2:]),)).fetchall()
    assert all(row['kw'] <= .4+1e-9 for row in waves)
    client.post(path+'/close').raise_for_status()
    check=client.post(path+'/verify-replay').json()
    assert check['matched'],check


def test_stricter_total_cap_applies_with_larger_wave_cap(client):
    prepare(client)
    eid=client.post('/events',json={'forecast_deficit_kw':.35,'max_active_kw':.2,'max_wave_kw':.6}).json()['event_id']
    result=client.get(f'/events/{eid}/proposal').json()
    assert result['recommended_action']=='refuse_unsafe'
    assert result['proposed_total_kw']==pytest.approx(.2)
    assert result['exclusions']['EVENT_CAP']>0
