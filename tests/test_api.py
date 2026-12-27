import ledger
import pytest


def test_feeder_reports_simulated_clock_after_recovery(client, proposed):
    path = f'/events/{proposed}'
    client.post(path + '/approve').raise_for_status()
    client.post(path + '/step').raise_for_status()
    client.post(path + '/close').raise_for_status()
    before = next(f for f in client.get('/feeders').json()['feeders'] if f['id'] == 'F-12')
    client.post(path + '/recover', json={'policy':'feeder_aware','start_slot':0,'slots':1}).raise_for_status()
    after = next(f for f in client.get('/feeders').json()['feeders'] if f['id'] == 'F-12')
    from datetime import datetime
    assert (datetime.fromisoformat(after['simulated_time']) - datetime.fromisoformat(before['simulated_time'])).total_seconds() == 900


def test_delivery_counts_completed_intervals_before_recruitment(client, proposed):
    path = f'/events/{proposed}'
    approved = client.post(path + '/approve').json()
    assert approved['delivery']['latest_shortfall_kw'] is None
    client.post(path + '/inject-fault', json={'type': 'gateway_loss', 'count': 5})
    before = client.get(path + '/state').json()
    step = client.post(path + '/step').json()
    with ledger.connect() as con:
        energy = con.execute('SELECT SUM(kwh) FROM dispatch').fetchone()[0]
    delivery = step['delivery']
    gap = max(0, before['deficit_kw'] - energy * 4)
    assert delivery['shifted_kwh'] == pytest.approx(energy)
    assert delivery['covered_minutes'] == (15 if gap <= 1e-9 else 0)
    assert delivery['latest_shortfall_kw'] == pytest.approx(gap)
    assert delivery['largest_shortfall_kw'] == pytest.approx(gap)
    closed = client.post(path + '/close').json()
    assert closed['delivery'] == delivery
    with ledger.connect() as con:
        settled = con.execute('SELECT SUM(kwh) FROM dispatch').fetchone()[0]
    assert closed['rebound']['battery_debt_kwh'] == pytest.approx(settled / .85)
    assert closed['rebound']['grid_required_kwh'] == pytest.approx(settled / (.85 * .9))
    assert client.post(path + '/close').json()['rebound'] == closed['rebound']

def test_full_lifecycle(client,proposed):
    eid=proposed
    assert client.get(f'/events/{eid}/state').json()['status']=='proposed'
    r=client.post(f'/events/{eid}/approve'); assert r.status_code==200
    assert r.json()['status']=='running'
    assert r.json()['relief_kw']>0
    r2=client.post(f'/events/{eid}/approve'); assert r2.json()==r.json()
    assert client.post(f'/events/{eid}/step').json()['step_index']==1
    assert client.post(f'/events/{eid}/close').json()['status']=='closed'
    assert client.post(f'/events/{eid}/step').status_code==409
    assert client.post(f'/events/{eid}/approve').status_code==409
    case=client.get(f'/events/{eid}/safety-case').json()
    assert case['seed']==42 and case['min_soc_margin']>=0
    with ledger.connect() as con:
        statuses=[__import__('json').loads(r[0])['to'] for r in con.execute("SELECT payload FROM audit WHERE type='transition'")]
    assert statuses==['proposed','approved','running','closed']

def test_draft_illegal_and_unknown(client):
    eid=client.post('/events',json={}).json()['event_id']
    assert client.post(f'/events/{eid}/approve').status_code==409
    assert client.get('/events/E-999/state').status_code==404
    assert client.post('/events',json={'feeder_id':'unknown'}).status_code==404

def test_unsafe_refusal(client,proposed):
    with ledger.connect() as con: con.execute('UPDATE home SET soc_est=.31')
    p=client.get(f'/events/{proposed}/proposal').json()
    assert p['recommended_action']=='refuse_unsafe' and p['expected_relief_kw']==0
    assert client.post(f'/events/{proposed}/approve').status_code==409

def test_uncertainty_refusal(client):
    eid=client.post('/events',json={'uncertainty':.9,'forecast_deficit_kw':1}).json()['event_id']
    assert client.get(f'/events/{eid}/proposal').json()['recommended_action']=='refuse_unsafe'

def test_mid_event_skip(client,proposed):
    before=client.post(f'/events/{proposed}/approve').json()['relief_kw']
    hid=next(h['id'] for h in client.get('/homes').json()['homes'] if h['dispatched'])
    assert client.post(f'/homes/{hid}/skip').status_code==200
    after=client.get(f'/events/{proposed}/state').json()['relief_kw']
    assert after<before
    with ledger.connect() as con:
        assert con.execute("SELECT release_reason FROM dispatch WHERE home_id=?",(int(hid[2:]),)).fetchone()[0]=='REVOKED_MID_EVENT'

def test_medical_override_audited(client,proposed):
    r=client.post(f'/events/{proposed}/inject-fault',json={'type':'medical_override'})
    assert r.status_code==403 and r.json()['detail']['code']=='MEDICAL_PROTECTED_IMMUTABLE'
    case=client.get(f'/events/{proposed}/safety-case').json()
    assert case['faults_injected'][0]['code']=='MEDICAL_PROTECTED_IMMUTABLE'


def test_critical_backup_releases_home_and_replays(client, proposed):
    path = f'/events/{proposed}'
    client.post(path + '/approve').raise_for_status()
    home = next(row for row in client.get('/homes').json()['homes'] if row['dispatched'])
    preference = f"/homes/{home['id']}/preferences"
    client.post(preference, json={'critical_backup': True, 'battery_type': 'lifepo4'}).raise_for_status()
    updated = next(row for row in client.get('/homes').json()['homes'] if row['id'] == home['id'])
    assert not updated['dispatched']
    assert updated['exclusion_reason'] == 'CRITICAL_BACKUP'
    assert updated['battery_type'] == 'lifepo4'
    client.post(path + '/step').raise_for_status()
    client.post(path + '/close').raise_for_status()
    assert client.post(path + '/verify-replay').json()['matched']

def test_stale_fault_commissioning_and_auth(client,proposed):
    r=client.post(f'/events/{proposed}/inject-fault',json={'type':'stale_telemetry','count':20})
    assert r.json()['count']==20
    assert client.get(f'/events/{proposed}/proposal').json()['exclusions']['STALE_TELEMETRY']>=20
    assert client.post('/homes/H-0001/commissioning',json={'item':'consent','checked':True}).status_code==200
    assert client.get('/homes').json()['homes'][0]['commissioning']['consent']
    token=client.post('/auth/demo').json()['access_token']
    assert client.post('/homes/H-0001/skip',headers={'Authorization':f'Bearer {token}'}).status_code==403

def test_multi_day_stress():
    from scenarios.run import multi_day_stress
    a=multi_day_stress(); assert a==multi_day_stress()
    assert [d['recommended_action'] for d in a['days']]==['dispatch','dispatch','refuse_unsafe']
    assert all(d['household_blackouts']==0 and d['min_soc']>=.3 for d in a['days'])


def test_commissioning_batch_saves_valid_checks_together(client):
    path = '/homes/H-0001/commissioning'
    checks = {'consent': True, 'isolation': True, 'relay_test': False}
    saved = client.post(path, json={'checks': checks})
    assert saved.status_code == 200
    assert saved.json() == {'checks': checks}

    invalid = client.post(path, json={'checks': {'consent': False, 'unknown': True}})
    assert invalid.status_code == 422
    assert client.get('/homes').json()['homes'][0]['commissioning'] == checks


def test_reserve_release_and_wave_limit(client,proposed):
    client.post(f'/events/{proposed}/approve')
    with ledger.connect() as con:
        hid=con.execute("SELECT home_id FROM dispatch WHERE status='relay_confirmed_open' LIMIT 1").fetchone()[0]
        con.execute('UPDATE home SET soc_est=.38,soc_true=.38 WHERE id=?',(hid,))
    first=client.post(f'/events/{proposed}/step')
    assert first.status_code==200
    with ledger.connect() as con:
        d=con.execute('SELECT * FROM dispatch WHERE home_id=?',(hid,)).fetchone()
        assert d['release_reason']=='SOC_RESERVE_FLOOR' and d['status']=='relay_confirmed_closed'
        assert con.execute('SELECT soc_est FROM home WHERE id=?',(hid,)).fetchone()[0]>=.3
        assert not con.execute('SELECT 1 FROM receipt WHERE dispatch_id=?',(d['id'],)).fetchone()
    for _ in range(2):
        client.post(f'/events/{proposed}/inject-fault',json={'type':'gateway_loss','count':25})
        stepped=client.post(f'/events/{proposed}/step').json()
        assert stepped['wave']<=3
    with ledger.connect() as con:
        assert con.execute('SELECT MAX(wave) FROM dispatch').fetchone()[0]<=3


def test_proposal_counts_and_deterministic_seed(client,proposed):
    p=client.get(f'/events/{proposed}/proposal').json()
    assert p['recruited_homes']+sum(p['exclusions'].values())==500
    assert p['eligible_homes']==p['recruited_homes']+p['exclusions']['NOT_NEEDED']
    with ledger.connect() as con:
        assert con.execute('SELECT COUNT(*) FROM home').fetchone()[0]==1500
        assert con.execute('SELECT COUNT(DISTINCT feeder_id) FROM home').fetchone()[0]==3
        assert not con.execute("SELECT 1 FROM home WHERE exclusion_reason='SELECTED' AND medical=1").fetchone()


def test_step_uses_estimated_soc_not_true_soc(client, proposed):
    assert client.post(f'/events/{proposed}/approve').status_code == 200
    with ledger.connect() as con:
        hid = con.execute("SELECT home_id FROM dispatch WHERE status='relay_confirmed_open' LIMIT 1").fetchone()[0]
        con.execute('UPDATE home SET soc_est=.95, soc_true=.20 WHERE id=?', (hid,))
    assert client.post(f'/events/{proposed}/step').status_code == 200
    with ledger.connect() as con:
        dispatch = con.execute('SELECT status, minutes FROM dispatch WHERE home_id=?', (hid,)).fetchone()
        assert dispatch['status'] == 'relay_confirmed_open'
        assert dispatch['minutes'] == 15


def test_close_schedules_from_estimated_soc_not_true_soc(client, proposed):
    assert client.post(f'/events/{proposed}/approve').status_code == 200
    with ledger.connect() as con:
        active = con.execute("SELECT d.home_id FROM dispatch d JOIN home h ON h.id=d.home_id WHERE d.event_id=? AND d.status='relay_confirmed_open'", (int(proposed[2:]),)).fetchall()
        assert len(active) >= 2
        hid = active[1]['home_id']
        con.execute('UPDATE home SET soc_est=.95, soc_true=.20 WHERE id=?', (hid,))
    assert client.post(f'/events/{proposed}/close').status_code == 200
    with ledger.connect() as con:
        first = con.execute('SELECT released_at FROM dispatch WHERE home_id=?', (active[0]['home_id'],)).fetchone()[0]
        second = con.execute('SELECT released_at, minutes FROM dispatch WHERE home_id=?', (hid,)).fetchone()
        assert second['released_at'] > first
        assert second['minutes'] == 15


def test_abort_releases_immediately_without_advancing_clock(client, proposed):
    assert client.post(f'/events/{proposed}/approve').json()['active_homes'] > 0
    with ledger.connect() as con:
        clock = con.execute('SELECT clock FROM event').fetchone()[0]
    result = client.post(f'/events/{proposed}/abort').json()
    assert result['status'] == 'aborted' and result['active_homes'] == 0
    assert result['rebound']['battery_debt_kwh'] == 0
    with ledger.connect() as con:
        assert con.execute('SELECT clock FROM event').fetchone()[0] == clock
        assert con.execute("SELECT COUNT(*) FROM dispatch WHERE status='relay_confirmed_open'").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM audit WHERE type='reconnection_wave'").fetchone()[0] == 1
        assert con.execute("SELECT COUNT(*) FROM device WHERE relay_state='open'").fetchone()[0] == 0


def test_gateway_loss_requires_confirmed_open_relay(client, proposed):
    fault = {'type': 'gateway_loss', 'count': 15}
    assert client.post(f'/events/{proposed}/inject-fault', json=fault).status_code == 409
    with ledger.connect() as con:
        con.execute('UPDATE home SET reach=0')
    approved = client.post(f'/events/{proposed}/approve').json()
    assert approved['status'] == 'approved' and approved['active_homes'] == 0
    assert client.post(f'/events/{proposed}/inject-fault', json=fault).status_code == 409
    with ledger.connect() as con:
        assert con.execute('SELECT COUNT(*) FROM ticket').fetchone()[0] == 0
