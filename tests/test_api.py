import ledger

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
