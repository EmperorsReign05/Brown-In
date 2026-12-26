import pytest
import ledger


@pytest.mark.parametrize('guard',[False, True])
def test_proposal_excludes_missing_future_and_invalid_live_data(client,guard):
    with ledger.connect() as con:
        con.execute("UPDATE home SET enrolled=0 WHERE feeder_id='F-12'")
        con.execute("UPDATE home SET enrolled=1,medical=0,skipped=0,online=1,battery_type='lead_acid',turns=0,soc_est=.95,cap_kwh=2,backed_kw=.2 WHERE id BETWEEN 1 AND 4")
        con.execute('UPDATE home SET last_telemetry_ts=NULL WHERE id=1')
        con.execute('UPDATE home SET last_telemetry_ts=? WHERE id=2',(ledger.SIM_EPOCH+172800,))
        con.execute('UPDATE home SET soc_est=1.1 WHERE id=3')
        con.execute('UPDATE home SET online=0 WHERE id=4')
        for hid in range(1,5):
            con.execute("INSERT OR REPLACE INTO home_equipment(home_id,inverter_status,rooftop_solar,reserve_fraction) VALUES(?,'compatible',0,.3)",(hid,))
    eid=client.post('/events',json={'equipment_guard':guard,'forecast_deficit_kw':.1,'solar_scenario':'sunny'}).json()['event_id']
    proposal=client.get(f'/events/{eid}/proposal').json()
    assert proposal['eligible_homes']==0
    assert proposal['recommended_action']=='refuse_unsafe'
    assert proposal['exclusions']['TELEMETRY_UNKNOWN']==1
    assert proposal['exclusions']['TELEMETRY_FUTURE']==1
    assert proposal['exclusions']['BATTERY_DATA_INVALID']==1
    assert proposal['exclusions']['GATEWAY_OFFLINE']==1
    assert client.post(f'/events/{eid}/approve').status_code==409


@pytest.mark.parametrize('action',['step','close','abort'])
def test_missing_charge_releases_and_replays_after_prior_delivery(client, proposed, action):
    path=f'/events/{proposed}'
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    fault=client.post(path+'/inject-fault',json={'type':'missing_soc','count':1})
    assert fault.status_code==200
    home_id=int(fault.json()['home_ids'][0][2:])
    result=client.post(path+'/'+action)
    assert result.status_code==200, result.text
    with ledger.connect() as con:
        row=con.execute('SELECT status,release_reason FROM dispatch WHERE event_id=? AND home_id=?',
                        (int(proposed[2:]),home_id)).fetchone()
        relay=con.execute('SELECT relay_state FROM device WHERE home_id=?',(home_id,)).fetchone()[0]
        receipt=con.execute('SELECT soc_after FROM receipt WHERE home_id=?',(f'H-{home_id:04d}',)).fetchone()
    assert row['status']=='relay_confirmed_closed' and row['release_reason']=='BATTERY_DATA_INVALID'
    assert relay=='closed' and receipt is not None and receipt['soc_after'] is None
    if action=='step':
        client.post(path+'/close').raise_for_status()
    safety=client.get(path+'/safety-case').json()
    assert safety['unknown_charge_readings']==1
    assert client.get('/receipts/verify').json()['valid']
    assert client.post(path+'/verify-replay').json()['matched']
    assert client.post(path+'/recover',json={'policy':'immediate','start_slot':0,'slots':1}).status_code==409


@pytest.mark.parametrize('timestamp_kind,reason', [('missing','TELEMETRY_UNKNOWN'),('future','TELEMETRY_FUTURE'),('stale','STALE_TELEMETRY')])
def test_active_invalid_telemetry_releases_before_step(client, proposed, timestamp_kind, reason):
    path=f'/events/{proposed}'
    client.post(path+'/approve').raise_for_status()
    with ledger.connect() as con:
        event=con.execute('SELECT id,clock FROM event WHERE id=?',(int(proposed[2:]),)).fetchone()
        home=con.execute("SELECT home_id FROM dispatch WHERE event_id=? AND status='relay_confirmed_open' LIMIT 1",(event['id'],)).fetchone()[0]
        stamp={'missing':None,'future':event['clock']+1,'stale':event['clock']-121}[timestamp_kind]
        con.execute('UPDATE home SET last_telemetry_ts=? WHERE id=?',(stamp,home))
    client.post(path+'/step').raise_for_status()
    with ledger.connect() as con:
        row=con.execute('SELECT status,release_reason FROM dispatch WHERE event_id=? AND home_id=?',(event['id'],home)).fetchone()
    assert row['status']=='relay_confirmed_closed' and row['release_reason']==reason


def test_missing_soc_fault_requires_active_relay(client, proposed):
    assert client.post(f'/events/{proposed}/inject-fault',json={'type':'missing_soc','count':1}).status_code==409


@pytest.mark.parametrize('action',['step','close','abort'])
@pytest.mark.parametrize('cap',[None,1.0])
def test_invalid_capacity_fault_releases_blocks_recovery_and_replays(client, action, cap):
    payload={'forecast_deficit_kw':.2}
    if cap is not None: payload['max_active_kw']=cap
    eid=client.post('/events',json=payload).json()['event_id']
    path=f'/events/{eid}'
    client.get(path+'/proposal').raise_for_status()
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    fault=client.post(path+'/inject-fault',json={'type':'invalid_capacity','count':1})
    assert fault.status_code==200, fault.text
    home_id=int(fault.json()['home_ids'][0][2:])
    response=client.post(path+'/'+action)
    assert response.status_code==200,response.text
    if action=='step': client.post(path+'/close').raise_for_status()
    state=client.get(path+'/state').json()
    assert state['recovery_unavailable'] and state['rebound'] is None
    assert client.post(path+'/recover',json={'policy':'immediate','start_slot':0,'slots':1}).status_code==409
    with ledger.connect() as con:
        row=con.execute('SELECT status,release_reason FROM dispatch WHERE event_id=? AND home_id=?',(int(eid[2:]),home_id)).fetchone()
        assert row['status']=='relay_confirmed_closed' and row['release_reason']=='BATTERY_DATA_INVALID'
    replay=client.post(path+'/verify-replay').json()
    assert replay['matched'],replay


@pytest.mark.parametrize('action',['step','close','abort'])
def test_uncapped_invalid_active_load_releases_before_arithmetic(client,proposed,action):
    path=f'/events/{proposed}'
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    with ledger.connect() as con:
        home=con.execute("SELECT home_id FROM dispatch WHERE event_id=? AND status='relay_confirmed_open' LIMIT 1",(int(proposed[2:]),)).fetchone()[0]
        con.execute('UPDATE home SET backed_kw=NULL WHERE id=?',(home,))
    result=client.post(path+'/'+action)
    assert result.status_code==200,result.text
    if action=='step': client.post(path+'/close').raise_for_status()
    state=client.get(path+'/state').json()
    assert state['recovery_unavailable'] and state['rebound'] is None
    with ledger.connect() as con:
        row=con.execute('SELECT status,release_reason FROM dispatch WHERE event_id=? AND home_id=?',(int(proposed[2:]),home)).fetchone()
        assert row['status']=='relay_confirmed_closed' and row['release_reason']=='BATTERY_DATA_INVALID'


def test_recovery_rejects_capacity_invalidated_after_closure(client,proposed):
    path=f'/events/{proposed}'
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    client.post(path+'/close').raise_for_status()
    with ledger.connect() as con:
        home=con.execute('SELECT home_id FROM dispatch WHERE event_id=? AND kwh>0 LIMIT 1',(int(proposed[2:]),)).fetchone()[0]
        con.execute('UPDATE home SET cap_kwh=0 WHERE id=?',(home,))
    result=client.post(path+'/recover',json={'policy':'immediate','start_slot':0,'slots':1})
    assert result.status_code==409


@pytest.mark.parametrize('value',[0,-.1])
def test_uncapped_nonpositive_active_load_releases(client,proposed,value):
    path=f'/events/{proposed}'
    client.post(path+'/approve').raise_for_status()
    with ledger.connect() as con:
        home=con.execute("SELECT home_id FROM dispatch WHERE event_id=? AND status='relay_confirmed_open' LIMIT 1",(int(proposed[2:]),)).fetchone()[0]
        con.execute('UPDATE home SET backed_kw=? WHERE id=?',(value,home))
    result=client.post(path+'/step')
    assert result.status_code==200,result.text
    with ledger.connect() as con:
        row=con.execute('SELECT release_reason FROM dispatch WHERE event_id=? AND home_id=?',(int(proposed[2:]),home)).fetchone()
        assert row['release_reason']=='BATTERY_DATA_INVALID'
