import json

import pytest

from scenarios.recovery_dispatch import Request, paired_trial, simulate
from scenarios.reviewer_evidence import FRESH, TARGET, build
from scenarios.two_event import experiment


@pytest.mark.parametrize('loss', [0, .3])
def test_rotating_service_reconciles_every_interval_and_deadline(loss):
    for seed in FRESH:
        first, second = paired_trial(seed, loss_fraction=loss)
        assert second['starts'] == first['final_soc']
        assert not set(first['lost_homes']).intersection(
            i for q in second['intervals'] for i in q['homes'])
        for event in (first, second):
            assert event['full_coverage']
            assert event['reserve_violations'] == event['missed'] == 0
            assert all(q['feeder_kw'] <= 170 + 1e-9 for q in event['recovery'])
            assert all(q['delivered_kw'] + q['utility_kw'] >= q['shortage_kw'] for q in event['intervals'])
            assert event['battery_kwh'] == pytest.approx(event['delivered_kwh'] / .85)
            assert sum(q['grid_kw'] * .25 * .9 for q in event['recovery']) == pytest.approx(event['battery_kwh'])
            assert event['final_soc'] == pytest.approx(event['starts'])
        assert all(not set(q['homes']).intersection(first['lost_homes']) for q in first['intervals'][2:])
        if loss:
            assert first['intervals'][:2] == paired_trial(seed)[0]['intervals'][:2]


def test_refusal_and_uncovered_power_are_explicit():
    for req in (Request(), Request(utility_kw=21.5, enrollment=0), Request(utility_kw=20.5)):
        event = simulate(42, req)
        assert event['decision'] == 'abstain'
        assert event['reason'] and event['utility_response_required']
        assert event['participants'] == event['battery_kwh'] == 0
        assert all(q['gap_kw'] == req.shortage_kw - req.utility_kw for q in event['intervals'])
    failed = paired_trial(42, loss_fraction=1)[0]
    assert not failed['full_coverage'] and failed['utility_response_required']
    assert failed['intervals'][2]['gap_kw'] == 8.5


def test_console_compares_support_without_changing_saved_events(client, proposed, monkeypatch):
    monkeypatch.setenv('BROWNIN_PUBLIC_READ_ONLY', '1')
    paths = [f'/events/{proposed}/state', '/homes?feeder_id=F-12', '/credits', '/receipts']
    before = [client.get(path).json() for path in paths]
    url = '/evidence/rotating-dispatch'
    response = client.get(url, params={'loss_fraction': .3})
    assert response.status_code == 200
    result = response.json()
    assert result == client.get(url, params={'loss_fraction': .3}).json()
    assert result['deadline_minutes'] == 60
    for event, target in zip(result['unsupported'], [30, 35]):
        assert event['decision'] == 'abstain'
        assert event['reason'] == 'insufficient_recharge_headroom'
        assert event['participants'] == event['delivered_kwh'] == 0
        assert all(q['gap_kw'] == target and not q['homes'] for q in event['intervals'])
    for event, support in zip(result['supported'], [21.5, 26.5]):
        assert event['full_coverage'] and event['missed'] == event['reserve_violations'] == 0
        assert all(q['utility_kw'] == support and q['homes'] for q in event['intervals'])
        assert all(q['feeder_kw'] <= result['feeder_limit_kw'] for q in event['recovery'])
        assert event['recovery'][-1]['debt_kwh'] == pytest.approx(0)
    assert result['supported'][0]['replacements'] > 0
    low = client.get(url, params={'enrollment': .25, 'loss_fraction': .3}).json()
    assert low['supported'][1]['decision'] == 'abstain'
    assert low['supported'][1]['intervals'][0]['gap_kw'] == 8.5
    assert low['revised'] is None
    retry = client.get(url, params={'enrollment': .25, 'loss_fraction': .3, 'retry': True}).json()
    assert retry['supported'] == low['supported']
    revised = retry['revised']
    assert revised['eligible'] == low['supported'][1]['eligible']
    assert revised['full_coverage'] and revised['missed'] == revised['reserve_violations'] == 0
    assert all(q['utility_kw'] == 28.5 and q['delivered_kw'] >= 6.5 for q in revised['intervals'])
    assert all(q['feeder_kw'] <= 170 for q in revised['recovery'])
    assert client.get(url, params={'enrollment': 0, 'retry': True}).json()['revised'] is None
    assert [client.get(path).json() for path in paths] == before


@pytest.mark.parametrize('params', [{'seed': -1}, {'enrollment': 'nan'}, {'loss_fraction': 1.1}])
def test_console_rejects_invalid_rotation_inputs(client, params):
    assert client.get('/evidence/rotating-dispatch', params=params).status_code == 422


def test_longer_observation_does_not_extend_a_binding_deadline():
    for minutes in (15, 30, 60, 120, 180, 240):
        result = experiment(seed=42, evidence=True, recovery_slots=16, required_minutes=minutes)
        event = next(r for r in result['policies'] if r['policy']=='guarded')['events'][0]
        assert event['action'] == 'abstain'
        assert event['decision']['required_minutes'] == minutes
        assert event['decision']['required_debt_kwh'] > 0
    staggered = next(r for r in result['policies'] if r['policy']=='guarded_staggered')
    first = staggered['events'][0]
    assert first['decision']['required_debt_kwh'] == pytest.approx(0)
    assert first['decision']['projected_overload_minutes'] > 0
    assert first['decision']['reason'] == 'recharge_overload'
    assert first['action'] == 'abstain'
    assert staggered['overload_minutes'] == 0


def test_reviewer_snapshot_reproduces_and_keeps_failed_cases():
    data = json.loads(TARGET.read_text(encoding='utf8'))
    assert data == json.loads(json.dumps(build()))
    assert data['rotation']['low_loss_pairs'] == 0
    assert data['rotation']['nine_kw_pairs'] == 18
    assert data['rotation']['economics']['utility'] < 0
    shared = data['rotation']['shared']
    assert shared['utility'] == pytest.approx(380)
    assert shared['aggregator'] == pytest.approx(750)
    assert shared['household'] > 0
    assert shared['break_even_events'] == 25
    assert shared['net_per_delivered_kwh'] > 0
    assert data['affordability']['hard_qualifying_kw'] == 0
    assert data['affordability']['hard_cost_per_kw_year'] is None
    assert data['recovery']['guarded']['points'][0]['restored'] == 0
    assert data['recovery']['guarded_staggered']['points'][2]['restored_pct'] == 100
    assert data['thresholds'][0]['tested'][-2] == {'enrolled':249, 'passed':19}
