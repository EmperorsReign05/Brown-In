import pytest


def test_profiles_use_explicit_capacity_factors_and_efficiencies(client):
    base={'capacity_kwh':2, 'soc':.8, 'reserve':.3, 'uncertainty':.07,
          'backed_kw':.2, 'usable_fraction':.8, 'temperature_factor':1,
          'duration_hours':1}
    lead=client.post('/battery/compare',json={**base,'profile':'lead_acid'}).json()
    lithium=client.post('/battery/compare',json={**base,'profile':'lithium_ion'}).json()
    assert lead['eligible'] and lithium['eligible']
    assert lead['effective_capacity_kwh']==pytest.approx(1.6)
    assert lead['backup_minutes']==pytest.approx((.8-.07-.3)*1.6*.8/.2*60)
    assert lead['grid_recharge_kwh']==pytest.approx(.2/(.8*.85))
    assert lithium['backup_minutes'] > lead['backup_minutes']
    degraded=client.post('/battery/compare',json={**base,'profile':'lead_acid','temperature_factor':.6}).json()
    assert degraded['backup_minutes'] < lead['backup_minutes']


def test_unknown_and_low_charge_do_not_produce_positive_eligibility(client):
    unknown=client.post('/battery/compare',json={'profile':'unknown'}).json()
    assert not unknown['eligible'] and 'backup_minutes' not in unknown
    low=client.post('/battery/compare',json={'profile':'lead_acid','soc':.36}).json()
    assert not low['eligible'] and low['backup_minutes']==0
    power=client.post('/battery/compare',json={'profile':'lead_acid','backed_kw':.6}).json()
    assert not power['eligible'] and 'discharge limit' in power['reason']
    assert client.post('/battery/compare',json={'profile':'other'}).status_code==422
    assert client.post('/battery/compare',json={'profile':'lead_acid','temperature_factor':0}).status_code==422


def test_battery_comparison_does_not_modify_households_or_events(client):
    before=client.get('/homes?feeder_id=F-12').json()
    client.post('/battery/compare',json={'profile':'lead_acid'}).raise_for_status()
    client.post('/battery/compare',json={'profile':'unknown'}).raise_for_status()
    assert client.get('/homes?feeder_id=F-12').json()==before

def test_synthetic_battery_metadata_is_distinct_and_seed_is_idempotent(client):
    import ledger
    with ledger.connect() as con:
        before=[dict(row) for row in con.execute(
            "SELECT id,battery_type,battery_age_months FROM home WHERE feeder_id='F-12' ORDER BY id LIMIT 3")]
    assert [h['battery_type'] for h in before]==['lead_acid','lithium_ion',None]
    assert before[0]['battery_age_months'] is not None and before[2]['battery_age_months'] is None
    ledger.init_db()
    with ledger.connect() as con:
        after=[dict(row) for row in con.execute(
            "SELECT id,battery_type,battery_age_months FROM home WHERE feeder_id='F-12' ORDER BY id LIMIT 3")]
    assert after==before
    homes=client.get('/homes?feeder_id=F-12').json()['homes']
    assert homes[0]['battery_type']=='lead_acid' and homes[2]['battery_type'] is None


def test_existing_unknown_metadata_is_not_filled_on_reinitialization(client):
    import ledger
    with ledger.connect() as con:
        con.execute("UPDATE home SET battery_type=NULL,battery_age_months=NULL WHERE id=1")
    ledger.init_db()
    with ledger.connect() as con:
        row=con.execute('SELECT battery_type,battery_age_months FROM home WHERE id=1').fetchone()
    assert row['battery_type'] is None and row['battery_age_months'] is None

def test_uncertainty_and_explicit_wear_cost(client):
    base={'profile':'lead_acid','uncertainty':.03}
    certain=client.post('/battery/compare',json=base).json()
    uncertain=client.post('/battery/compare',json={**base,'uncertainty':.15}).json()
    assert uncertain['backup_minutes'] < certain['backup_minutes']
    assert certain['assumed_wear_cost'] is None
    priced=client.post('/battery/compare',json={**base,'wear_cost_per_kwh':5}).json()
    assert priced['battery_energy_requested_kwh'] == pytest.approx(.2/.8)
    assert priced['assumed_wear_cost'] == pytest.approx(1.25)
    no_event=client.post('/battery/compare',json={**base,'wear_cost_per_kwh':5,'soc':.31}).json()
    assert not no_event['eligible'] and no_event['assumed_wear_cost'] is None
    unknown=client.post('/battery/compare',json={'profile':'unknown','wear_cost_per_kwh':5}).json()
    assert unknown['status']=='unknown' and 'assumed_wear_cost' not in unknown
    assert client.post('/battery/compare',json={**base,'wear_cost_per_kwh':-1}).status_code==422

def test_equipment_scenario_keeps_unknown_and_participation_separate(client):
    import ledger
    with ledger.connect() as con:
        con.execute("""UPDATE home SET enrolled=1,medical=0,skipped=0,battery_type='lead_acid',
                       battery_nameplate_kwh=2,soc_est=.8,backed_kw=.2 WHERE id=1""")
    path='/homes/H-0001/equipment'
    unknown=client.get(path).json()
    assert unknown['equipment']['inverter_status'] is None
    assert not unknown['information_complete']
    assert 'Inverter compatibility is unknown.' in unknown['issues']
    assumed={'inverter_status':'compatible','rooftop_solar':False,'reserve_fraction':.4}
    saved=client.post(path,json=assumed).json()
    assert saved['information_complete']
    assert saved['equipment']['rooftop_solar']==0
    ledger.init_db()
    assert client.get(path).json()['equipment']==saved['equipment']
    client.post('/homes/H-0001/skip').raise_for_status()
    skipped=client.get(path).json()
    assert not skipped['information_complete'] and 'Home opted out.' in skipped['issues']
    assert skipped['equipment']==saved['equipment']


def test_equipment_scenario_unknown_and_incompatible_never_approve(client):
    import ledger
    with ledger.connect() as con:
        con.execute("""UPDATE home SET enrolled=1,medical=0,skipped=0,battery_type=NULL,
                       battery_nameplate_kwh=2,soc_est=.8,backed_kw=.2 WHERE id=1""")
    path='/homes/H-0001/equipment'
    body={'inverter_status':'incompatible','rooftop_solar':None,'reserve_fraction':None}
    result=client.post(path,json=body).json()
    assert not result['information_complete']
    assert 'Battery profile is unknown.' in result['issues']
    assert 'Rooftop solar status is unknown.' in result['issues']
    assert 'Inverter is marked incompatible in this scenario.' in result['issues']
    assert client.post(path,json={**body,'reserve_fraction':1.1}).status_code==422
    assert client.get('/homes/H-99999/equipment').status_code==404


def test_scenario_save_does_not_change_event_proposal(client, proposed):
    path=f'/events/{proposed}/proposal'
    before=client.get(path).json()
    response=client.post('/homes/H-0001/equipment',json={
        'inverter_status':'incompatible','rooftop_solar':True,'reserve_fraction':.6})
    assert response.status_code==200
    after=client.get(path).json()
    assert after==before
