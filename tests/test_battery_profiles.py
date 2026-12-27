import pytest


@pytest.mark.parametrize(('profile', 'family'), [
    ('tubular', 'lead_acid'), ('flat_plate', 'lead_acid'),
    ('vrla_gel', 'lead_acid'), ('lifepo4', 'lithium_ion'),
])
def test_battery_subtypes_use_existing_family_assumptions(client, profile, family):
    subtype = client.post('/battery/compare', json={'profile': profile}).json()
    generic = client.post('/battery/compare', json={'profile': family}).json()
    assert subtype['model_family'] == family
    for key in ('available_load_kwh', 'max_charge_kw', 'discharge_efficiency'):
        assert subtype[key] == generic[key]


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

def prepare_guarded_home(client, reserve=.4, soc=.9):
    import ledger
    with ledger.connect() as con:
        con.execute("UPDATE home SET enrolled=0 WHERE feeder_id='F-12'")
        con.execute("""UPDATE home SET enrolled=1,medical=0,skipped=0,battery_type='lead_acid',
                    soc_est=?,soc_true=?,cap_kwh=2,backed_kw=.2,online=1,reach=1 WHERE id=1""",(soc,soc))
    client.post('/homes/H-0001/equipment',json={
        'inverter_status':'compatible','rooftop_solar':None,'reserve_fraction':reserve}).raise_for_status()


def test_guard_excludes_missing_data_but_legacy_events_remain_available(client):
    with_guard=client.post('/events',json={'equipment_guard':True,'forecast_deficit_kw':.1}).json()['event_id']
    guarded=client.get(f'/events/{with_guard}/proposal').json()
    assert guarded['equipment_guard'] and guarded['recommended_action']=='refuse_unsafe'
    assert guarded['exclusions']['INVERTER_UNKNOWN_OR_INCOMPATIBLE'] > 0
    legacy=client.post('/events',json={'forecast_deficit_kw':.1}).json()['event_id']
    unguarded=client.get(f'/events/{legacy}/proposal').json()
    assert not unguarded['equipment_guard'] and unguarded['recommended_action']=='dispatch'


def test_guarded_reserve_is_frozen_and_replays(client):
    import json
    import ledger
    prepare_guarded_home(client, reserve=.4)
    eid=client.post('/events',json={'equipment_guard':True,'forecast_deficit_kw':.1}).json()['event_id']
    proposal=client.get(f'/events/{eid}/proposal').json()
    assert proposal['equipment_guard'] and proposal['eligible_homes']==1
    # Later equipment edits cannot silently change the existing event.
    client.post('/homes/H-0001/equipment',json={
        'inverter_status':'incompatible','rooftop_solar':True,'reserve_fraction':.8}).raise_for_status()
    approved=client.post(f'/events/{eid}/approve').json()
    assert approved['equipment_guard'] and approved['active_homes']==1
    client.post(f'/events/{eid}/step').raise_for_status()
    client.post(f'/events/{eid}/close').raise_for_status()
    recovered=client.post(f'/events/{eid}/recover',json={'policy':'immediate','start_slot':0,'slots':1}).json()
    assert recovered['homes'][0]['reserve_fraction']==.4
    with ledger.connect() as con:
        frozen=json.loads(con.execute('SELECT equipment_snapshot_json FROM event').fetchone()[0])
    assert frozen['1']['reserve_fraction']==.4
    check=client.post(f'/events/{eid}/verify-replay').json()
    assert check['matched'],check


def test_guard_refuses_high_reserve_and_honours_opt_out(client):
    prepare_guarded_home(client, reserve=.7, soc=.75)
    eid=client.post('/events',json={'equipment_guard':True,'forecast_deficit_kw':.1}).json()['event_id']
    proposal=client.get(f'/events/{eid}/proposal').json()
    assert proposal['recommended_action']=='refuse_unsafe'
    assert proposal['exclusions']['LOW_SOC_RESERVE'] == 1
    client.post('/homes/H-0001/skip').raise_for_status()
    assert client.get(f'/events/{eid}/proposal').json()['exclusions']['HOUSEHOLD_SKIPPED']==1


def test_guarded_active_home_releases_before_its_chosen_reserve(client):
    import ledger
    prepare_guarded_home(client, reserve=.4)
    eid=client.post('/events',json={'equipment_guard':True,'forecast_deficit_kw':.1}).json()['event_id']
    client.get(f'/events/{eid}/proposal').raise_for_status()
    client.post(f'/events/{eid}/approve').raise_for_status()
    with ledger.connect() as con:
        con.execute('UPDATE home SET soc_est=.49,soc_true=.49 WHERE id=1')
    state=client.post(f'/events/{eid}/step').json()
    assert state['target_relief_kw']==0
    with ledger.connect() as con:
        dispatch=con.execute('SELECT release_reason FROM dispatch WHERE home_id=1').fetchone()
        assert dispatch['release_reason']=='SOC_RESERVE_FLOOR'
        assert con.execute('SELECT soc_est FROM home WHERE id=1').fetchone()[0]==.49

def test_guard_and_phase_selection_work_together(client):
    import ledger
    with ledger.connect() as con:
        con.execute("UPDATE home SET enrolled=0 WHERE feeder_id='F-12'")
        con.execute("""UPDATE home SET enrolled=1,medical=0,skipped=0,battery_type='lead_acid',
                    soc_est=.9,soc_true=.9,cap_kwh=2,backed_kw=.2,online=1,reach=1 WHERE id=4""")
    client.post('/homes/H-0004/equipment',json={
        'inverter_status':'compatible','rooftop_solar':False,'reserve_fraction':.4}).raise_for_status()
    eid=client.post('/events',json={'equipment_guard':True,'target_phase':'A',
                                   'forecast_deficit_kw':.1}).json()['event_id']
    p=client.get(f'/events/{eid}/proposal').json()
    assert p['eligible_homes']==1 and p['recommended_action']=='dispatch'
    result=client.post(f'/events/{eid}/approve').json()
    assert result['target_phase']=='A' and result['equipment_guard']
    client.post(f'/events/{eid}/step').raise_for_status()
    client.post(f'/events/{eid}/close').raise_for_status()
    check=client.post(f'/events/{eid}/verify-replay').json()
    assert check['matched'],check


def test_guard_does_not_treat_unknown_battery_or_reserve_as_eligible(client):
    import ledger
    prepare_guarded_home(client)
    with ledger.connect() as con:
        con.execute("UPDATE home SET battery_type=NULL WHERE id=1")
    eid=client.post('/events',json={'equipment_guard':True,'forecast_deficit_kw':.1}).json()['event_id']
    p=client.get(f'/events/{eid}/proposal').json()
    assert p['exclusions']['BATTERY_DETAILS_UNKNOWN']==1 and p['recommended_action']=='refuse_unsafe'
    with ledger.connect() as con:
        con.execute("UPDATE home SET battery_type='lead_acid' WHERE id=1")
    client.post('/homes/H-0001/equipment',json={
        'inverter_status':'compatible','rooftop_solar':False,'reserve_fraction':None}).raise_for_status()
    eid2=client.post('/events',json={'equipment_guard':True,'forecast_deficit_kw':.1}).json()['event_id']
    p2=client.get(f'/events/{eid2}/proposal').json()
    assert p2['exclusions']['RESERVE_UNKNOWN']==1 and p2['recommended_action']=='refuse_unsafe'

def test_guarded_event_opt_out_is_recorded_and_replays(client):
    prepare_guarded_home(client, reserve=.4)
    eid=client.post('/events',json={'equipment_guard':True,'forecast_deficit_kw':.1}).json()['event_id']
    client.get(f'/events/{eid}/proposal').raise_for_status()
    client.post(f'/events/{eid}/approve').raise_for_status()
    client.post('/homes/H-0001/skip').raise_for_status()
    assert client.get(f'/events/{eid}/state').json()['active_homes']==0
    client.post(f'/events/{eid}/close').raise_for_status()
    check=client.post(f'/events/{eid}/verify-replay').json()
    assert check['matched'],check


def test_guard_reserve_never_below_thirty_percent(client):
    from api.controller import event_reserve
    assert event_reserve({'equipment_guard':True,
                          'equipment_snapshot_json':'{"1":{"reserve_fraction":0.1}}'},1)==.3
    assert event_reserve({'equipment_guard':True,
                          'equipment_snapshot_json':'{}'},1)==1

def prepare_two_profiled_homes(client):
    import ledger
    with ledger.connect() as con:
        con.execute("UPDATE home SET enrolled=0 WHERE feeder_id='F-12'")
        con.execute("""UPDATE home SET enrolled=1,medical=0,skipped=0,battery_type='lead_acid',
                    soc_est=.95,soc_true=.95,cap_kwh=2,backed_kw=.2,online=1,reach=1,turns=0 WHERE id=1""")
        con.execute("""UPDATE home SET enrolled=1,medical=0,skipped=0,battery_type='lithium_ion',
                    soc_est=.95,soc_true=.95,cap_kwh=2,backed_kw=.2,online=1,reach=1,turns=0 WHERE id=2""")
    for hid in (1,2):
        client.post(f'/homes/H-{hid:04d}/equipment',json={
            'inverter_status':'compatible','rooftop_solar':False,'reserve_fraction':.3}).raise_for_status()


def test_profiled_event_uses_frozen_efficiencies_and_replays(client):
    import ledger
    prepare_two_profiled_homes(client)
    assert client.post('/events',json={'profile_model':True}).status_code==422
    eid=client.post('/events',json={'equipment_guard':True,'profile_model':True,
                                   'forecast_deficit_kw':.35}).json()['event_id']
    path=f'/events/{eid}'
    proposal=client.get(path+'/proposal').json()
    assert proposal['profile_model'] and proposal['recruited_homes']==2
    with ledger.connect() as con:
        con.execute("UPDATE home SET battery_type='lithium_ion' WHERE id=1")
    client.post(path+'/approve').raise_for_status()
    state=client.post(path+'/step').json()
    assert state['profile_model']
    assert state['battery_debt_kwh']==pytest.approx(.05/.80+.05/.92)
    with ledger.connect() as con:
        rows=con.execute('SELECT id,soc_est FROM home WHERE id IN (1,2) ORDER BY id').fetchall()
    assert rows[0]['soc_est']==pytest.approx(.95-.05/(.8*2))
    assert rows[1]['soc_est']==pytest.approx(.95-.05/(.92*2))
    closed=client.post(path+'/close').json()
    assert closed['rebound']['profile_model']
    with ledger.connect() as con:
        energies={r['home_id']:r['kwh'] for r in con.execute('SELECT home_id,kwh FROM dispatch')}
    expected=energies[1]/(.8*.85)+energies[2]/(.92*.93)
    assert closed['rebound']['grid_required_kwh']==pytest.approx(expected)
    recovery=client.post(path+'/recover',json={'policy':'immediate','start_slot':0,'slots':16})
    assert recovery.status_code==200
    assert recovery.json()['remaining_kwh']==pytest.approx(0,abs=1e-9)
    assert recovery.json()['grid_kwh']==pytest.approx(expected)
    check=client.post(path+'/verify-replay').json()
    assert check['matched'],check


def test_profiled_event_refuses_backed_load_above_profile_power(client):
    import ledger
    prepare_guarded_home(client)
    with ledger.connect() as con:
        con.execute('UPDATE home SET backed_kw=.6 WHERE id=1')
    eid=client.post('/events',json={'equipment_guard':True,'profile_model':True,
                                   'forecast_deficit_kw':.1}).json()['event_id']
    p=client.get(f'/events/{eid}/proposal').json()
    assert p['recommended_action']=='refuse_unsafe'
    assert p['exclusions']['BATTERY_POWER_LIMIT']==1


def test_profiled_phase_event_recovery_and_replay(client):
    import ledger
    prepare_two_profiled_homes(client)
    with ledger.connect() as con:
        con.execute("INSERT OR REPLACE INTO network_mapping VALUES(1,'SIM-T-F-12',1,?)",('{"A":0.5,"B":0.5}',))
        con.execute("INSERT OR REPLACE INTO network_mapping VALUES(2,'SIM-T-F-12',1,?)",('{"A":1}',))
    eid=client.post('/events',json={'equipment_guard':True,'profile_model':True,'target_phase':'A',
                                   'forecast_deficit_kw':.25}).json()['event_id']
    path=f'/events/{eid}'
    assert client.get(path+'/proposal').json()['recruited_homes']==2
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    state=client.post(path+'/close').json()
    assert state['rebound']['kind']=='phase' and state['rebound']['profile_model']
    client.post(path+'/recover',json={'policy':'feeder_aware','start_slot':0,'slots':4}).raise_for_status()
    check=client.post(path+'/verify-replay').json()
    assert check['matched'],check

def test_recharge_deadline_is_frozen_and_replayed_with_actual_outcome(client):
    prepare_guarded_home(client,reserve=.3)
    equipment={'inverter_status':'compatible','rooftop_solar':False,'reserve_fraction':.3,
               'recovery_deadline_minutes':15}
    client.post('/homes/H-0001/equipment',json=equipment).raise_for_status()
    eid=client.post('/events',json={'equipment_guard':True,'profile_model':True,
                                   'forecast_deficit_kw':.1}).json()['event_id']
    path=f'/events/{eid}'
    client.post('/homes/H-0001/equipment',json={**equipment,'recovery_deadline_minutes':240}).raise_for_status()
    client.get(path+'/proposal').raise_for_status()
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    closed=client.post(path+'/close').json()
    row=closed['rebound']['policies']['feeder_aware']['deadlines']['homes'][0]
    assert row['deadline_minutes']==15 and row['met'] is False
    applied=client.post(path+'/recover',json={'policy':'feeder_aware','start_slot':0,'slots':1}).json()
    assert applied['homes'][0]['deadline_minutes']==15
    assert applied['homes'][0]['deadline_status']=='missed'
    assert applied['homes'][0]['deadline_remaining_kwh']>0
    later=client.post(path+'/recover',json={'policy':'feeder_aware','start_slot':1,'slots':15}).json()
    assert later['homes'][0]['deadline_status']=='missed'
    assert later['homes'][0]['deadline_remaining_kwh']==pytest.approx(applied['homes'][0]['deadline_remaining_kwh'])
    check=client.post(path+'/verify-replay').json()
    assert check['matched'],check


def test_equipment_deadline_validation_and_unknown_default(client):
    path='/homes/H-0001/equipment'
    assert client.get(path).json()['equipment']['recovery_deadline_minutes'] is None
    assert client.post(path,json={'recovery_deadline_minutes':45}).status_code==422
    assert client.post(path,json={'recovery_deadline_minutes':60}).json()['equipment']['recovery_deadline_minutes']==60

def test_legacy_event_without_deadline_snapshot_still_replays(client):
    import json
    import ledger
    eid=client.post('/events',json={'forecast_deficit_kw':20}).json()['event_id']
    with ledger.connect() as con:
        con.execute('UPDATE event SET deadline_snapshot_json=NULL WHERE id=?',(int(eid[2:]),))
        row=con.execute('SELECT payload FROM replay_start WHERE event_id=?',(int(eid[2:]),)).fetchone()
        start=json.loads(row['payload'])
        start['event'].pop('deadline_snapshot_json',None)
        con.execute('UPDATE replay_start SET payload=? WHERE event_id=?',(json.dumps(start),int(eid[2:])))
    path=f'/events/{eid}'
    client.get(path+'/proposal').raise_for_status()
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    closed=client.post(path+'/close').json()
    assert 'deadlines' not in closed['rebound']['policies']['immediate']
    client.post(path+'/recover',json={'policy':'immediate','start_slot':0,'slots':1}).raise_for_status()
    assert client.post(path+'/verify-replay').json()['matched']


def test_event_capacity_factors_validate_freeze_and_replay(client):
    import json
    import ledger
    prepare_two_profiled_homes(client)
    assert client.post('/events', json={'age_capacity_factor': .8}).status_code == 422
    for value in (0, -1, 1.1):
        assert client.post('/events', json={'equipment_guard': True, 'profile_model': True,
                                          'temperature_capacity_factor': value}).status_code == 422
    eid = client.post('/events', json={'equipment_guard': True, 'profile_model': True,
        'age_capacity_factor': .8, 'temperature_capacity_factor': .9,
        'forecast_deficit_kw': .35}).json()['event_id']
    path = f'/events/{eid}'
    with ledger.connect() as con:
        event = con.execute('SELECT battery_snapshot_json FROM event WHERE id=?', (int(eid[2:]),)).fetchone()
        spec = json.loads(event[0])['1']
        assert spec['capacity_kwh'] == pytest.approx(2 * .8 * .9)
        assert spec['age_capacity_factor'] == .8 and spec['temperature_capacity_factor'] == .9
        con.execute('UPDATE home SET cap_kwh=5 WHERE id=1')
    client.get(path + '/proposal').raise_for_status()
    client.post(path + '/approve').raise_for_status()
    client.post(path + '/step').raise_for_status()
    with ledger.connect() as con:
        soc = con.execute('SELECT soc_est FROM home WHERE id=1').fetchone()[0]
    assert soc == pytest.approx(.95 - .05 / (.8 * 2 * .8 * .9))
    client.post(path + '/close').raise_for_status()
    client.post(path + '/recover', json={'policy':'immediate','start_slot':0,'slots':16}).raise_for_status()
    check = client.post(path + '/verify-replay').json()
    assert check['matched'], check


def test_lower_event_capacity_can_exclude_a_home(client):
    prepare_guarded_home(client)
    common = {'equipment_guard': True, 'profile_model': True, 'forecast_deficit_kw': .1}
    normal = client.post('/events', json=common).json()['event_id']
    baseline = client.get(f'/events/{normal}/proposal').json()
    reduced = client.post('/events', json={**common, 'age_capacity_factor': .05}).json()['event_id']
    stressed = client.get(f'/events/{reduced}/proposal').json()
    assert baseline['eligible_homes'] == 1
    assert stressed['eligible_homes'] == 0
