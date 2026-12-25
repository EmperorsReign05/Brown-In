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
    assert len(a['runs'])==25 and len(a['summaries'])==15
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
    assert len(result.json()['runs'])==25 and result.json()['source_fingerprint']
