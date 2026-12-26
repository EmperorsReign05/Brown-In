import pytest
from scenarios.two_event import experiment


def test_experiment_determinism_energy_and_reserve():
    a=experiment(42,.5,5)
    assert a==experiment(42,.5,5)
    assert len(a['policies'])==3
    for row in a['policies']:
        assert row['events'][0]['request_kw']==30
        assert row['events'][1]['request_kw']==35
        assert row['debt_after_second_kwh']>=0
        for event in row['events']:
            assert event['delivered_kwh']>=0 and event['unmet_reduction_kwh']>=0
            assert event['min_soc']>=-1e-9
    guarded=a['policies'][2]
    assert all(e['reserve_violations']==0 for e in guarded['events'])
    assert a['policies'][0]['events'][1]['unmet_reduction_kwh']==35


def test_zero_enrollment_and_api_validation(client,monkeypatch):
    a=experiment(42,0,5)
    assert all(row['events'][0]['selected_homes']==0 for row in a['policies'])
    monkeypatch.setenv('BROWNIN_PUBLIC_READ_ONLY','1')
    r=client.get('/evidence/two-event?seed=42&enrollment=.25&solar_drop_kw=10')
    assert r.status_code==200 and r.json()['policies'][0]['events'][1]['request_kw']==40
    assert client.get('/evidence/two-event?enrollment=2').status_code==422
    assert client.get('/evidence/two-event?solar_drop_kw=-1').status_code==422


def test_matrix_is_reproducible_and_reports_failures_and_percentiles():
    from scenarios.two_event import scenario_matrix
    import numpy as np
    a=scenario_matrix()
    assert a==scenario_matrix()
    assert len(a['runs'])==60 and len(a['summaries'])==36
    for row in a['summaries']:
        runs=[r for r in a['runs'] if r['scenario']==row['scenario']]
        values=[next(p for p in r['policies'] if p['policy']==row['policy'])['events'][1]['min_interval_kw'] for r in runs]
        assert row['p10_second_min_kw']==pytest.approx(np.percentile(values,10,method='linear'))
        assert row['worst_second_min_kw']==min(values)
        assert 0 <= row['failed_to_cover'] <= 5
    assert all(row['failed_to_cover']==5 for row in a['summaries'] if row['policy']=='baseline')


def test_matrix_api_works_in_public_mode(client,monkeypatch):
    monkeypatch.setenv('BROWNIN_PUBLIC_READ_ONLY','1')
    result=client.get('/evidence/two-event-matrix')
    assert result.status_code==200
    assert len(result.json()['runs'])==60 and result.json()['source_fingerprint']


def test_phase_scenarios_use_target_phase_and_exclude_unknown_mapping():
    known=experiment(42,.5,5,phase_target='A',unknown_phase_fraction=0)
    unknown=experiment(42,.5,5,phase_target='A',unknown_phase_fraction=1)
    assert known['phase_target']=='A' and unknown['unknown_phase_homes']==500
    assert all(r['events'][0]['selected_homes']==0 for r in unknown['policies'])
    assert known['policies'][2]['events'][0]['selected_homes']>0
    assert known['policies'][0]['events'][1]['unmet_reduction_kwh']==15
    assert known['phase_limits_kw']['A']==60


def test_unknown_battery_excludes_guarded_policy_and_reports_deadlines():
    result=experiment(42,.5,5,unknown_battery_fraction=1)
    baseline,naive,guarded=result['policies']
    assert result['unknown_battery_homes']==500
    assert guarded['events'][0]['selected_homes']==0
    assert naive['events'][0]['selected_homes']>0
    assert guarded['one_hour_deadline_misses']==0
    assert 0 <= naive['turn_gini'] <= 1
    assert 0 <= naive['events'][1]['shortfall_minutes'] <= 60


def test_matrix_export_recomputes_and_detects_changes(client, monkeypatch):
    from scenarios.two_event import verify_export
    monkeypatch.setenv('BROWNIN_PUBLIC_READ_ONLY','1')
    bundle=client.get('/evidence/two-event-matrix').json()
    assert verify_export(bundle)['matched']
    bundle['summaries'][0]['mean_second_gap_kwh'] += 1
    assert not verify_export(bundle)['matched']
    bundle['source_fingerprint']='wrong'
    assert not verify_export(bundle)['source_matches']
    with pytest.raises(ValueError): verify_export({'model_version':'other'})


def test_mid_event_gateway_loss_releases_homes_and_carries_unavailability():
    intact=experiment(42,.5,5,mid_event_loss_fraction=0)
    faulted=experiment(42,.5,5,mid_event_loss_fraction=1)
    for good,failed in zip(intact['policies'],faulted['policies']):
        assert failed['mid_event_releases']==failed['events'][0]['selected_homes']
        assert failed['events'][1]['selected_homes']==0
        assert failed['events'][0]['unmet_reduction_kwh']>=15
        assert failed['events'][0]['shortfall_minutes']>=30
        assert failed['events'][0]['delivered_kwh']<=good['events'][0]['delivered_kwh']
        assert failed['events'][1]['unmet_reduction_kwh']==35
    assert faulted==experiment(42,.5,5,mid_event_loss_fraction=1)


def test_matrix_fault_summary_matches_runs():
    from scenarios.two_event import scenario_matrix
    import numpy as np
    matrix=scenario_matrix()
    runs=[r for r in matrix['runs'] if r['scenario']=='mid_event_gateway_loss']
    assert len(runs)==5
    for summary in (s for s in matrix['summaries'] if s['scenario']=='mid_event_gateway_loss'):
        policies=[next(p for p in run['policies'] if p['policy']==summary['policy']) for run in runs]
        assert summary['mean_first_gap_kwh']==pytest.approx(np.mean([p['events'][0]['unmet_reduction_kwh'] for p in policies]))
        assert summary['mean_mid_event_releases']==pytest.approx(np.mean([p['mid_event_releases'] for p in policies]))


@pytest.mark.parametrize('phase',[None,'A'])
def test_timeline_reconciles_events_recharge_and_carried_debt(phase):
    result=experiment(42,.5,5,phase_target=phase)
    for row in result['policies']:
        points=row['timeline']
        assert len(points)==12
        assert [p['minute_end'] for p in points]==list(range(15,181,15))
        assert [p['stage'] for p in points]==['first_shortage']*4+['recharge']*4+['second_shortage']*4
        for start,event in ((0,row['events'][0]),(8,row['events'][1])):
            assert sum(p['delivered_kw']*.25 for p in points[start:start+4])==pytest.approx(event['delivered_kwh'])
            assert sum(p['gap_kw']*.25 for p in points[start:start+4])==pytest.approx(event['unmet_reduction_kwh'])
        assert sum(p['charging_kw']*.25 for p in points[4:8])==pytest.approx(row['recharge_grid_kwh'])
        assert points[-1]['debt_kwh']==pytest.approx(row['debt_after_second_kwh'])
        assert points[7]['debt_kwh']<=points[3]['debt_kwh']+1e-9
        if phase:
            assert set(points[4]['phase_loads_kw'])=={'A','B','C'}
        else:
            assert points[4]['network_kw']>=points[4]['charging_kw']
        if row['policy']=='baseline':
            assert all(p['charging_kw']==0 and p['debt_kwh']==0 for p in points[4:8])


@pytest.mark.parametrize('slots',[0,2,4,8])
def test_variable_recovery_window_and_deadline(slots):
    result=experiment(42,.5,5,recovery_slots=slots)
    assert result['recovery_slots']==slots
    for policy in result['policies']:
        points=policy['timeline']
        assert len(points)==8+slots
        assert points[-1]['minute_end']==120+15*slots
        assert sum(p['charging_kw']*.25 for p in points if p['stage']=='recharge')==pytest.approx(policy['recharge_grid_kwh'])
        assert isinstance(policy['one_hour_deadline_misses'],int)
        assert 0<=policy['one_hour_deadline_misses']<=policy['events'][0]['selected_homes']
        if slots==0: assert policy['one_hour_deadline_misses']==policy['events'][0]['selected_homes']
        assert points[-1]['debt_kwh']==pytest.approx(policy['debt_after_second_kwh'])


def test_short_window_and_gateway_fault_api(client,monkeypatch):
    monkeypatch.setenv('BROWNIN_PUBLIC_READ_ONLY','1')
    result=client.get('/evidence/two-event?recovery_slots=2&mid_event_loss_fraction=1')
    assert result.status_code==200
    data=result.json()
    assert data['recovery_slots']==2
    assert data['policies'][2]['mid_event_releases']>0
    assert data['policies'][2]['events'][1]['selected_homes']==0
    assert 0 <= data['policies'][2]['one_hour_deadline_misses'] <= data['policies'][2]['events'][0]['selected_homes']
    assert client.get('/evidence/two-event?recovery_slots=9').status_code==422
    assert client.get('/evidence/two-event?mid_event_loss_fraction=1.1').status_code==422


def test_early_shortage_matrix_deadline_is_evaluated():
    from scenarios.two_event import scenario_matrix
    rows=[r for r in scenario_matrix()['summaries'] if r['scenario']=='early_second_shortage']
    assert len(rows)==3 and all(r['mean_deadline_misses'] is not None for r in rows)


def test_ordinary_backup_serves_load_and_carries_consumption_forward():
    dry=experiment(enrollment=0, outage_model=True, recovery_slots=0)
    for row in dry['policies']:
        first,second=row['events']
        assert first['outage_minutes']==second['outage_minutes']==60
        assert first['household_unserved_kwh']>first['unmet_reduction_kwh']
        assert second['household_unserved_kwh']>first['household_unserved_kwh']
        assert row['timeline'][3]['debt_kwh']>0
        assert row['timeline'][-1]['debt_kwh']>row['timeline'][3]['debt_kwh']
    assert dry['policies'][0]['events']==dry['policies'][2]['events']


def test_outage_comparison_preserves_dispatch_reserve_and_accounts_for_recharge():
    data=experiment(outage_model=True)
    baseline,naive,guarded=data['policies']
    assert baseline['recharge_grid_kwh']>0
    assert baseline['events'][1]['household_unserved_kwh']>0
    assert guarded['events'][1]['household_unserved_kwh']==0
    assert all(event['reserve_violations']==0 for event in guarded['events'])
    for row in data['policies']:
        for start,event in ((0,row['events'][0]),(8,row['events'][1])):
            assert sum(x['household_unserved_kwh'] for x in row['timeline'][start:start+4])==pytest.approx(event['household_unserved_kwh'])
