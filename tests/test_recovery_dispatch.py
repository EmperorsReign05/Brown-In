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
