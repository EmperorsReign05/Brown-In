from api.network import phase_scenario

def test_phase_shortage_and_mapping_uncertainty():
    homes = [{'id': 1, 'backed_kw': 3}, {'id': 2, 'backed_kw': 6},
             {'id': 3, 'backed_kw': 100}, {'id': 4, 'backed_kw': 50}]
    mappings = {1: {'verified': True, 'shares': {'A': 1}},
                2: {'verified': True, 'shares': {'A': .5, 'B': .5}},
                3: {'verified': False, 'shares': {'A': 1}},
                4: {'verified': True, 'shares': {'A': .8, 'B': .8}}}
    result = phase_scenario(homes, {'A': 20, 'B': 9, 'C': 8},
                            {'A': 10, 'B': 10, 'C': 10}, mappings)
    a, b, c = result['phases']
    assert (a['shortage_kw'], a['mapped_backed_kw'], a['remaining_kw']) == (10, 6, 4)
    assert (b['shortage_kw'], b['mapped_backed_kw']) == (0, 3)
    assert c['mapped_backed_kw'] == 0
    assert result['unknown_or_unverified_homes'] == 2

def test_network_api_is_synthetic_and_feeder_specific(client):
    result = client.get('/feeders/F-12/network').json()
    assert result['label'] == '[SIM]' and result['feeder_id'] == 'F-12'
    assert result['unknown_or_unverified_homes'] > 0
    assert client.get('/feeders/missing/network').status_code == 404

def test_topology_persists_and_missing_mapping_is_excluded(client):
    import ledger
    first = client.get('/feeders/F-12/network').json()
    with ledger.connect() as con:
        row = con.execute("SELECT home_id FROM network_mapping WHERE transformer_id='SIM-T-F-12' LIMIT 1").fetchone()
        con.execute('DELETE FROM network_mapping WHERE home_id=?', (row['home_id'],))
    ledger.init_db()
    after = client.get('/feeders/F-12/network').json()
    assert after['unknown_or_unverified_homes'] == first['unknown_or_unverified_homes'] + 1
    assert sum(p['mapped_backed_kw'] for p in after['phases']) < sum(p['mapped_backed_kw'] for p in first['phases'])

def test_phase_plan_respects_eligibility_and_mapping():
    from api.network import phase_plan
    homes = [{'id': 1, 'backed_kw': 6, 'turns': 1},
             {'id': 2, 'backed_kw': 9, 'turns': 0},
             {'id': 3, 'backed_kw': 30, 'turns': 0}]
    mappings = {1: {'verified':True, 'shares':{'A':.5,'B':.5}},
                2: {'verified':True, 'shares':{'B':1}},
                3: {'verified':False, 'shares':{'A':1}}}
    plan = phase_plan(homes, homes, mappings, 'A', 5)
    assert plan['eligible_mapped_homes'] == 1
    assert plan['planned_phase_kw'] == 3
    assert plan['remaining_kw'] == 2
    assert plan['status'] == 'insufficient'
    assert phase_plan(homes, homes, mappings, 'C', 0)['selected_homes'] == 0
    assert phase_plan(homes, [homes[1]], mappings, 'A', 5)['planned_phase_kw'] == 0

def test_phase_plan_uses_current_eligibility(client):
    import ledger
    before = client.get('/feeders/F-12/network').json()
    with ledger.connect() as con:
        con.execute("UPDATE home SET skipped=1 WHERE feeder_id='F-12'")
    after = client.get('/feeders/F-12/network').json()
    assert sum(p['eligible_mapped_homes'] for p in before['plans']) > 0
    assert all(p['eligible_mapped_kw'] == 0 for p in after['plans'])
    assert all(p['selected_homes'] == 0 for p in after['plans'])

def test_event_phase_estimates_freeze_mappings_and_replay(client):
    import json
    import ledger

    event_id = client.post('/events', json={'feeder_id':'F-12','forecast_deficit_kw':20}).json()['event_id']
    with ledger.connect() as con:
        snapshot = json.loads(con.execute('SELECT network_snapshot_json FROM event').fetchone()[0])
        assert snapshot['mappings']
        con.execute('DELETE FROM network_mapping WHERE transformer_id=?', (snapshot['transformer_id'],))
    assert client.get(f'/events/{event_id}/proposal').status_code == 200
    state = client.post(f'/events/{event_id}/approve').json()
    phase = state['phase_estimate']
    assert sum(phase['estimated_kw'].values()) > 0
    assert phase['unmapped_confirmed_homes'] > 0
    assert sum(phase['estimated_kw'].values()) <= state['relief_kw'] + 1e-9
    client.post(f'/events/{event_id}/step').raise_for_status()
    client.post(f'/events/{event_id}/close').raise_for_status()
    bundle = client.get(f'/events/{event_id}/replay-package').json()
    assert any('phase_estimate' in point for point in bundle['expected']['timeline'])
    assert client.post(f'/events/{event_id}/verify-replay').json()['matched']

def test_event_phase_estimate_missing_or_invalid_mapping():
    from api.network import event_phase_estimate
    result = event_phase_estimate(
        [{'home_id': 1, 'backed_kw': 6}, {'home_id': 2, 'backed_kw': 8}],
        {'mappings': {'1': {'A': .5, 'B': .5}, '2': {'A': .9, 'B': .9}}})
    assert result['estimated_kw'] == {'A': 3, 'B': 3, 'C': 0}
    assert result['unmapped_confirmed_homes'] == 1

def test_phase_event_targets_correct_mapped_homes_and_replays(client):
    import json
    import ledger
    payload = {'feeder_id':'F-12','target_phase':'A','forecast_deficit_kw':.2}
    eid = client.post('/events',json=payload).json()['event_id']
    proposed = client.get(f'/events/{eid}/proposal').json()
    assert proposed['target_phase'] == 'A' and proposed['recommended_action'] == 'dispatch'
    started = client.post(f'/events/{eid}/approve').json()
    assert started['target_phase'] == 'A'
    assert started['target_relief_kw'] > 0
    with ledger.connect() as con:
        event = con.execute('SELECT * FROM event').fetchone()
        mapping = json.loads(event['network_snapshot_json'])['mappings']
        dispatched = con.execute('SELECT home_id FROM dispatch').fetchall()
        assert all(mapping[str(d['home_id'])].get('A',0)>0 for d in dispatched)
    client.post(f'/events/{eid}/step').raise_for_status()
    closed = client.post(f'/events/{eid}/close').json()
    assert closed['rebound']['kind'] == 'phase'
    recovery = client.post(f'/events/{eid}/recover',json={'policy':'feeder_aware','start_slot':0,'slots':4})
    assert recovery.status_code == 200
    assert client.post(f'/events/{eid}/verify-replay').json()['matched']

def test_phase_event_refuses_when_phase_mapping_is_unknown(client):
    import ledger
    with ledger.connect() as con:
        con.execute('UPDATE network_mapping SET verified=0')
    eid=client.post('/events',json={'target_phase':'A','forecast_deficit_kw':.2}).json()['event_id']
    result=client.get(f'/events/{eid}/proposal').json()
    assert result['recommended_action']=='refuse_unsafe'
    assert result['safely_eligible_kw']==0
    assert client.post(f'/events/{eid}/approve').status_code==409

def test_zero_shortage_phase_event_is_refused(client):
    assert client.post('/events',json={'target_phase':'A','forecast_deficit_kw':0}).status_code == 409

def test_phase_event_recruitment_after_gateway_loss(client):
    import json
    import ledger
    eid=client.post('/events',json={'target_phase':'A','forecast_deficit_kw':.2}).json()['event_id']
    client.get(f'/events/{eid}/proposal').raise_for_status()
    initial=client.post(f'/events/{eid}/approve').json()
    assert initial['target_relief_kw'] > 0
    client.post(f'/events/{eid}/inject-fault',json={'type':'gateway_loss','count':1}).raise_for_status()
    client.post(f'/events/{eid}/step').raise_for_status()
    with ledger.connect() as con:
        event=con.execute('SELECT * FROM event').fetchone()
        mappings=json.loads(event['network_snapshot_json'])['mappings']
        homes=con.execute('SELECT home_id FROM dispatch').fetchall()
        assert all(mappings[str(row['home_id'])].get('A',0)>0 for row in homes)
    client.post(f'/events/{eid}/close').raise_for_status()
    assert client.post(f'/events/{eid}/verify-replay').json()['matched']


def test_legacy_network_schema_migrates_without_losing_data():
    import ledger
    with ledger.connect(':memory:') as con:
        con.execute('CREATE TABLE network_transformer (id TEXT PRIMARY KEY, feeder_id TEXT UNIQUE NOT NULL, state_name TEXT NOT NULL, discom_name TEXT NOT NULL, substation_name TEXT NOT NULL, label TEXT NOT NULL)')
        con.execute("INSERT INTO network_transformer VALUES('old','F-12','S','D','Sub','Original')")
        ledger.create_schema(con)
        con.execute("INSERT INTO network_transformer VALUES('new','F-12','S','D','Sub','Second')")
        assert [row['id'] for row in con.execute('SELECT id FROM network_transformer ORDER BY id')]==['new','old']
        assert con.execute("SELECT label FROM network_transformer WHERE id='old'").fetchone()[0]=='Original'
        ledger.create_schema(con)
        assert con.execute('SELECT count(*) FROM network_transformer').fetchone()[0]==2


def test_each_simulated_home_has_one_transformer_and_unknown_phase_stays_unknown(client):
    import ledger
    first=client.get('/feeders/F-12/network').json()
    assert len(first['transformers'])==2
    second_id=first['transformers'][1]['id']
    second=client.get('/feeders/F-12/network',params={'transformer_id':second_id}).json()
    assert first['transformer_id']!=second['transformer_id']
    assert first['sample_homes']+second['sample_homes']==500
    assert first['unknown_or_unverified_homes']>0 and second['unknown_or_unverified_homes']>0
    with ledger.connect() as con:
        assert con.execute("SELECT count(*) FROM home_transformer ht JOIN home h ON h.id=ht.home_id WHERE h.feeder_id='F-12'").fetchone()[0]==500
        removed=con.execute("SELECT home_id FROM network_mapping WHERE transformer_id=? LIMIT 1",(second_id,)).fetchone()[0]
        con.execute('DELETE FROM network_mapping WHERE home_id=?',(removed,))
    ledger.init_db()
    with ledger.connect() as con:
        assert con.execute('SELECT 1 FROM network_mapping WHERE home_id=?',(removed,)).fetchone() is None
        assert con.execute('SELECT transformer_id FROM home_transformer WHERE home_id=?',(removed,)).fetchone()[0]==second_id


def test_target_transformer_phase_isolated_frozen_and_replayed(client):
    import json
    import ledger
    first=client.get('/feeders/F-12/network').json()
    tid=first['transformers'][1]['id']
    payload={'feeder_id':'F-12','target_transformer_id':tid,'target_phase':'A','forecast_deficit_kw':.2}
    eid=client.post('/events',json=payload).json()['event_id']
    path=f'/events/{eid}'
    proposal=client.get(path+'/proposal').json()
    assert proposal['recommended_action']=='dispatch'
    with ledger.connect() as con:
        event=con.execute('SELECT network_snapshot_json FROM event WHERE id=?',(int(eid[2:]),)).fetchone()
        snapshot=json.loads(event[0])
        assert snapshot['transformer_id']==tid
        assert all(snapshot['home_transformers'][hid]==tid for hid in snapshot['mappings'])
        con.execute('DELETE FROM network_mapping WHERE transformer_id=?',(tid,))
    state=client.post(path+'/approve').json()
    assert state['target_transformer_id']==tid and state['target_relief_kw']>0
    with ledger.connect() as con:
        ids=[str(r[0]) for r in con.execute('SELECT home_id FROM dispatch WHERE event_id=?',(int(eid[2:]),))]
    assert ids and all(snapshot['home_transformers'][hid]==tid for hid in ids)
    client.post(path+'/step').raise_for_status()
    client.post(path+'/close').raise_for_status()
    client.post(path+'/recover',json={'policy':'feeder_aware','start_slot':0,'slots':2}).raise_for_status()
    result=client.post(path+'/verify-replay').json()
    assert result['matched'],result


def test_transformer_mismatch_and_inconsistent_phase_mapping_are_excluded(client):
    import json
    import ledger
    first=client.get('/feeders/F-12/network').json()
    tid=first['transformers'][1]['id']
    assert client.get('/feeders/F-12/network',params={'transformer_id':'SIM-T-F-08'}).status_code==404
    assert client.post('/events',json={'target_phase':'A','target_transformer_id':'SIM-T-F-08'}).status_code==409
    assert client.post('/events',json={'target_transformer_id':tid}).status_code==422
    with ledger.connect() as con:
        home=con.execute("SELECT home_id FROM home_transformer WHERE transformer_id='SIM-T-F-12' ORDER BY home_id LIMIT 1").fetchone()[0]
        con.execute('INSERT OR REPLACE INTO network_mapping VALUES(?,?,1,?)',(home,tid,'{"A":1}'))
        con.execute('UPDATE network_mapping SET shares_json=? WHERE home_id=(SELECT home_id FROM network_mapping WHERE transformer_id=? LIMIT 1)',('not-json',tid))
    assert client.get('/feeders/F-12/network',params={'transformer_id':tid}).status_code==200
    eid=client.post('/events',json={'target_phase':'A','target_transformer_id':tid,'forecast_deficit_kw':.2}).json()['event_id']
    with ledger.connect() as con:
        snapshot=json.loads(con.execute('SELECT network_snapshot_json FROM event WHERE id=?',(int(eid[2:]),)).fetchone()[0])
    assert str(home) not in snapshot['mappings']


def test_phase_event_fails_closed_when_other_phase_input_missing_or_invalid(client):
    import ledger
    with ledger.connect() as con:
        con.execute("DELETE FROM network_phase WHERE transformer_id='SIM-T-F-12' AND phase='C'")
    payload={'feeder_id':'F-12','target_transformer_id':'SIM-T-F-12','target_phase':'A','forecast_deficit_kw':.2}
    assert client.get('/feeders/F-12/network').status_code==409
    assert client.post('/events',json=payload).status_code==409
    with ledger.connect() as con:
        assert con.execute('SELECT COUNT(*) FROM event').fetchone()[0]==0
        con.execute("INSERT INTO network_phase VALUES('SIM-T-F-12','C',3,0)")
    assert client.post('/events',json=payload).status_code==409


def test_legacy_topology_upgrade_preserves_unknown_mappings(tmp_path):
    import ledger
    path=str(tmp_path/'legacy.db')
    with ledger.connect(path) as con:
        ledger.create_schema(con)
        con.execute('DROP TABLE network_transformer')
        con.execute('CREATE TABLE network_transformer (id TEXT PRIMARY KEY, feeder_id TEXT UNIQUE NOT NULL, state_name TEXT NOT NULL, discom_name TEXT NOT NULL, substation_name TEXT NOT NULL, label TEXT NOT NULL)')
        con.execute("INSERT INTO feeder VALUES('F-12','High',2,4,42)")
        con.execute("INSERT INTO network_transformer VALUES('SIM-T-F-12','F-12','S','D','Sub','Legacy')")
        for phase in ('A','B','C'):
            con.execute('INSERT INTO network_phase VALUES(?,?,?,?)',('SIM-T-F-12',phase,2,1))
        for hid in range(1,5):
            con.execute("INSERT INTO home(id,feeder_id,base_kw) VALUES(?,'F-12',1)",(hid,))
        con.execute("INSERT INTO network_mapping VALUES(2,?,?,?)",('SIM-T-F-12',1,'{"A":1}'))
    ledger.init_db(path)
    with ledger.connect(path) as con:
        assert con.execute('SELECT count(*) FROM network_transformer').fetchone()[0]==2
        assert con.execute('SELECT count(*) FROM home_transformer').fetchone()[0]==4
        assert con.execute('SELECT shares_json FROM network_mapping WHERE home_id=2').fetchone()[0]=='{"A":1}'
        assert con.execute('SELECT 1 FROM network_mapping WHERE home_id=1').fetchone() is None
        assert con.execute("SELECT label FROM network_transformer WHERE id='SIM-T-F-12'").fetchone()[0]=='Legacy'
    ledger.init_db(path)
    with ledger.connect(path) as con:
        assert con.execute('SELECT count(*) FROM home_transformer').fetchone()[0]==4
        assert con.execute('SELECT 1 FROM network_mapping WHERE home_id=1').fetchone() is None


def test_phase_table_distinguishes_theoretical_power_and_eligible_residual():
    from api.network import phase_scenario, phase_plan
    homes=[{'id':1,'backed_kw':6.5,'turns':0},
           {'id':2,'backed_kw':7.0,'turns':1}]
    mappings={1:{'verified':True,'shares':{'A':1}},
              2:{'verified':True,'shares':{'A':1}}}
    scenario=phase_scenario(homes,{'A':44.6,'B':0,'C':0},
                            {'A':33,'B':33,'C':33},mappings)['phases'][0]
    plan=phase_plan(homes,[homes[0]],mappings,'A',scenario['shortage_kw'])
    import pytest
    assert scenario['shortage_kw']==pytest.approx(11.6)
    assert scenario['mapped_backed_kw']==pytest.approx(13.5)
    assert scenario['remaining_kw']==0  # Only the theoretical bound, not the trial residual.
    assert plan['eligible_mapped_kw']==pytest.approx(6.5)
    assert plan['planned_phase_kw']==pytest.approx(6.5)
    assert plan['remaining_kw']==pytest.approx(5.1)
