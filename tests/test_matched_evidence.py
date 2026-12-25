import pytest
from twin import P
from scenarios.matched_evidence import compare


def test_matched_runs_are_reproducible_and_report_same_event_counts():
    params=P(n_homes=30,days=4,p_event=1,dur_h=(1,1))
    first=compare(seeds=(42,1042),base=params)
    assert first==compare(seeds=(42,1042),base=params)
    assert len(first['runs'])==6 and len(first['summaries'])==3
    for seed in first['seeds']:
        rows=[row for row in first['runs'] if row['seed']==seed]
        assert {row['policy'] for row in rows}=={'baseline','naive','brownin'}
        assert len({row['events'] for row in rows})==1
        assert all(row['unserved_kwh']>=0 and row['shortage_minutes']>=0 for row in rows)
    for summary in first['summaries']:
        rows=[row for row in first['runs'] if row['policy']==summary['policy']]
        assert summary['mean_unserved_kwh']==pytest.approx(sum(r['unserved_kwh'] for r in rows)/len(rows))
    assert 'resets SOC' in first['definitions']['limits']


def test_scenario_configuration_and_unknown_scenarios():
    params=P(n_homes=20,days=1,p_event=1,dur_h=(1,1))
    a=compare(seeds=(42,),scenario='low_participation',base=params)
    assert a['config']['enrol']==.25 and a['model_version']
    with pytest.raises(ValueError): compare(seeds=(42,),scenario='not-a-scenario',base=params)


def test_matched_evidence_api_is_available_in_public_read_only_mode(client,monkeypatch):
    monkeypatch.setenv('BROWNIN_PUBLIC_READ_ONLY','1')
    result=client.get('/evidence/matched-month?scenario=reference')
    assert result.status_code==200
    assert len(result.json()['runs'])==9
    assert client.get('/evidence/matched-month?scenario=invalid').status_code==422
