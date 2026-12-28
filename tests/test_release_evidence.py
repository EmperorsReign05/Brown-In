import pytest

from scenarios.release_evidence import FRESH, SEEDS, capacity, economics, metrics, run_group, summarize
from scenarios.two_event import dispatch_plan, experiment


def test_fault_margin_boundary_and_total_pool():
    chosen, offered, plan = dispatch_plan([0, 1, 2, 3], [2, 1, 1, 1], 3, guarded=True)
    assert plan['available_kw'] == 5
    assert plan['available_after_fault_kw'] == 3
    assert chosen == [0, 1, 2, 3] and offered == 5
    assert dispatch_plan([0, 1, 2], [2, 1, 1], 3, guarded=True)[2]['reason'] == 'insufficient_fault_margin'
    assert dispatch_plan([0, 1], [2, 1], 4, guarded=True)[0] == []


@pytest.mark.parametrize('params', [
    {'enrollment': 0}, {'unknown_battery_fraction': 1},
    {'phase_target': 'A', 'unknown_phase_fraction': 1}, {'reach': 0},
    {'require_restoration': True}, {'paired_commitment': True, 'recovery_slots': 0},
])
def test_refusal_preserves_gap_and_no_dispatch(params):
    row = run_group([42], params)[0]['guarded']
    first = row['events'][0]
    assert first['action'] == 'abstain' and first['decision']['reason']
    assert first['utility_response_required']
    assert first['selected_homes'] == first['dispatch_credit_kwh'] == first['dispatch_battery_kwh'] == 0
    assert first['unmet_reduction_kwh'] == first['request_kw']
    assert metrics(row)['deadline_rate'] is None
    assert capacity([row])['qualifying_kw'] is None


def test_original_comparison_and_stronger_baseline():
    rows = run_group(SEEDS, {})
    for seed, run in zip(SEEDS, rows):
        original = experiment(seed=seed)
        for policy in original['policies']:
            extra = run[policy['policy']]
            for key in ('timeline', 'turn_gini', 'debt_after_second_kwh'):
                assert extra[key] == policy[key]
            if policy['policy'] == 'baseline':
                assert policy['recharge_peak_kw'] is None
                assert extra['recharge_peak_kw'] == max(original['recovery_baseline_kw'])
            else:
                assert extra['recharge_peak_kw'] == policy['recharge_peak_kw']
        guarded, staggered = run['guarded'], run['guarded_staggered']
        assert guarded['events'][0] == staggered['events'][0]
        assert guarded['timeline'][:4] == staggered['timeline'][:4]
        assert guarded['overload_minutes'] == 0 < staggered['overload_minutes']
        assert guarded['debt_after_second_kwh'] > staggered['debt_after_second_kwh']
    summary = summarize(rows)
    assert summary['policies']['brownin']['means']['end_debt_kwh'] == pytest.approx(65.49, abs=.005)
    assert summary['policies']['naive']['means']['end_debt_kwh'] == pytest.approx(49.65, abs=.005)
    assert summary['guarded_vs']['guarded_staggered']['end_debt_kwh']['losses'] == 5
    assert summary['guarded_vs']['guarded_staggered']['overload_minutes']['wins'] == 5


def test_low_enrollment_trip_and_recovery_counterfactual():
    rows = run_group(SEEDS, dict(enrollment=.25, recovery_slots=2, outage_model=True))
    for run in rows:
        idle, declined = run['baseline'], run['guarded']
        assert declined['final_soc'] == idle['final_soc']
        assert declined['timeline'] == idle['timeline']
        assert declined['max_turns'] == 0 and declined['overload_minutes'] == 30
        assert all(e['action'] == 'abstain' for e in declined['events'])
        assert all(e['outage_minutes'] == 60 for e in declined['events'])
        loss = lambda name: run[name]['events'][1]['household_unserved_kwh']
        assert loss('backup_constrained') == pytest.approx(loss('brownin'))
        assert loss('brownin') > loss('baseline')
    summary = summarize(rows)['policies']
    assert summary['guarded']['means']['second_household_unserved_kwh'] == pytest.approx(106.03, abs=.005)
    assert summary['brownin']['means']['second_household_unserved_kwh'] == pytest.approx(108.34, abs=.005)


def test_fault_is_not_foreseen_and_recovery_rechecks_capacity():
    good = run_group([42], {})[0]['guarded']
    fault = run_group([42], {'mid_event_loss_fraction': 1})[0]['guarded']
    assert good['events'][0]['decision'] == fault['events'][0]['decision']
    assert fault['events'][0]['action'] == 'dispatch'
    assert fault['events'][0]['shortfall_minutes'] == 30
    assert fault['events'][1]['action'] == 'abstain'
    assert fault['events'][1]['decision']['available_kw'] == 0
    assert fault['utility_response_required']


def test_costs_reconcile_and_deadline_disqualifies_capacity():
    rows = [r['brownin'] for r in run_group(SEEDS, {})]
    cost = economics(rows)
    assert cost['resource_per_kw_year'] == pytest.approx(313.13, abs=.005)
    assert cost['utility_per_kw_year'] == pytest.approx(426.67, abs=.005)
    assert cost['with_deadline']['qualifying_kw'] is None
    assert cost['with_deadline']['failed_conditions'] == ['deadline']
    for item in cost['household_costs_per_event']:
        homes = item['households']
        assert sum(h['net'] for h in homes) == pytest.approx(item['pooled_net'])
        assert sum(h['credit'] for h in homes) == pytest.approx(item['paid_kwh'] * 5)
        assert all(h['restored_kwh'] + h['remaining_kwh'] == pytest.approx(h['battery_kwh']) for h in homes)
        if item['wear_per_battery_kwh'] == 2 and item['paid_fraction'] == .8:
            assert item['losing_homes'] == item['participants']
    assert cost['break_even']['fee_exclusive_bounds'] == [125, 210]
    assert cost['lower_value_utility_net'] == -800


@pytest.mark.parametrize('seeds,homes,expected', [
    (SEEDS, 244, 4), (SEEDS, 245, 5), (FRESH, 249, 19), (FRESH, 250, 20),
])
def test_guarded_coverage_boundary(seeds, homes, expected):
    rows = run_group(seeds, {'enrollment': homes / 500})
    assert sum(metrics(r['guarded'])['both_covered'] for r in rows) == expected
    assert all(metrics(r['guarded'])['deadline_rate'] == 1 for r in rows)


def test_guarded_costs_use_the_largest_actual_restoration_bill():
    rows = run_group(SEEDS, {})
    result = economics([r['brownin'] for r in rows], [r['guarded'] for r in rows])
    guarded = result['guarded']
    assert guarded['capacity']['qualifying_kw'] == 30
    assert guarded['with_deadline']['qualifying_kw'] is None
    bills = guarded['household_costs_per_event']
    assert guarded['annual_household_net'] == pytest.approx(40 * min(b['pooled_net'] for b in bills))
    assert guarded['annual_resource_cost'] == pytest.approx(5000 + 40 * 150 - guarded['annual_household_net'])
    assert all(b['losing_homes'] == 0 for b in bills)
