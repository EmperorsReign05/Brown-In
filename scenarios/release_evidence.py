"""Offline matched evidence. Run python -m scenarios.release_evidence OUTPUT_DIR."""
import argparse
import csv
import json
import math
from pathlib import Path
from statistics import mean, median

import numpy as np

from api.commercial_case import ASSUMPTIONS, SEEDS, commercial_comparison
from rebound import CHARGE_EFFICIENCY
from verification import source_fingerprint
from .two_event import VERSION, experiment

FRESH = tuple(range(5042, 24043, 1000))
SCENARIOS = {
    'reference': {},
    'outage_low_participation': dict(enrollment=.25, recovery_slots=2, outage_model=True),
    'outage_reference': dict(outage_model=True),
    'aged_capacity': dict(capacity_factor=.55),
    'communication_loss': dict(reach=.6),
    'early_second_shortage': dict(recovery_slots=2),
    'phase_A': dict(phase_target='A'),
    'gateway_loss': dict(mid_event_loss_fraction=.3),
    'paired_service': dict(paired_commitment=True),
    'hard_restoration': dict(require_restoration=True),
    'two_hour_restoration': dict(require_restoration=True, recovery_slots=8),
}


def metrics(row):
    first, second = row['events']
    participants = first['selected_homes']
    result = {
        'both_covered': int(all(e['shortfall_minutes'] == 0 for e in row['events'])),
        'first_covered': int(first['shortfall_minutes'] == 0),
        'second_covered': int(second['shortfall_minutes'] == 0),
        'overload_minutes': row['overload_minutes'],
        'peak_kw': row['recharge_peak_kw'],
        'deadline_misses': row['one_hour_deadline_misses'],
        'deadline_rate': row['one_hour_deadline_misses'] / participants if participants else None,
        'participants': participants,
        'turn_gini': row['turn_gini'] if any(e['selected_homes'] for e in row['events']) else None,
        'max_turns': row['max_turns'],
        'recovery_debt_kwh': row['recovery_debt_kwh'],
        'end_debt_kwh': row['debt_after_second_kwh'],
        'grid_recharge_kwh': row['recharge_grid_kwh'],
    }
    for label, event in [('first', first), ('second', second)]:
        for name in ('min_interval_kw', 'shortfall_minutes', 'unmet_reduction_kwh',
                     'household_unserved_kwh', 'reserve_violations', 'outage_minutes'):
            result[label + '_' + name] = event[name]
    return result


def wilson(success, total):
    z = 1.96
    rate = success / total
    divisor = 1 + z*z/total
    centre = (rate + z*z/(2*total)) / divisor
    radius = z * math.sqrt(rate*(1-rate)/total + z*z/(4*total*total)) / divisor
    return [max(0., centre-radius), min(1., centre+radius)]


def paired_differences(rows, other):
    """Differences are guarded minus comparator. Unobserved metrics stay missing."""
    changes = {}
    pairs_by_run = [(metrics(r['guarded']), metrics(r[other])) for r in rows]
    for key in pairs_by_run[0][0]:
        pairs = [(a[key], b[key]) for a, b in pairs_by_run]
        diffs = [a-b for a, b in pairs if a is not None and b is not None]
        if not diffs:
            continue
        if key == 'participants':
            changes[key] = dict(n=len(diffs), median=median(diffs), minimum=min(diffs), maximum=max(diffs))
            continue
        sign = 1 if key.endswith('_covered') or key.endswith('_min_interval_kw') else -1
        wins = sum(1 for d in diffs if sign*d > 1e-9)
        losses = sum(1 for d in diffs if sign*d < -1e-9)
        changes[key] = dict(n=len(diffs), median=median(diffs), minimum=min(diffs),
                            maximum=max(diffs), wins=wins, ties=len(diffs)-wins-losses, losses=losses)
    return changes


def summarize(rows):
    result = {}
    for policy in rows[0]:
        values = [metrics(r[policy]) for r in rows]
        covered = sum(v['both_covered'] for v in values)
        means = {}
        for key in values[0]:
            observed = [v[key] for v in values if v[key] is not None]
            means[key] = mean(observed) if observed else None
        result[policy] = dict(means=means, both_covered=covered, runs=len(rows),
                              coverage_wilson_95=wilson(covered, len(rows)),
                              first_wilson_95=wilson(sum(v['first_covered'] for v in values), len(rows)),
                              second_wilson_95=wilson(sum(v['second_covered'] for v in values), len(rows)))
    return {'policies': result, 'guarded_vs': {
        name: paired_differences(rows, name) for name in ('baseline', 'naive', 'brownin', 'guarded_staggered')}}


def run_group(seeds, params):
    runs = []
    for seed in seeds:
        result = experiment(seed=seed, evidence=True, **params)
        runs.append({r['policy']: r for r in result['policies']})
    return runs


def capacity(rows, *, both=False, require_deadline=False):
    """A sample minimum for a declared service, including zero on refusal."""
    minima = []
    failures = set()
    completed = 0
    for row in rows:
        events = row['events'] if both else row['events'][:1]
        minima.append(min(e['min_interval_kw'] for e in events))
        if any(e['shortfall_minutes'] for e in events):
            failures.add('shortfall')
        else:
            completed += 1
        if any(e['reserve_violations'] for e in events):
            failures.add('reserve')
        if row['overload_minutes']:
            failures.add('overload')
        if require_deadline and row['one_hour_deadline_misses']:
            failures.add('deadline')
    return dict(runs=len(rows), full_deliveries=completed, minimum_kw=min(minima),
                p10_kw=float(np.percentile(minima, 10)), failed_conditions=sorted(failures),
                qualifying_kw=None if failures else min(30., min(minima)))


def enrollment_screen(seeds):
    """Report tested points, not an extrapolated enrollment guarantee."""
    points = []
    for homes in (125, 173, 174, 175, 177, 178, 188, 189, 225, 234, 235,
                  239, 240, 244, 245, 249, 250, 300):
        rows = run_group(seeds, {'enrollment': homes / 500})
        for policy in ('brownin', 'guarded', 'guarded_staggered'):
            sample = [r[policy] for r in rows]
            points.append(dict(enrolled_homes=homes, policy=policy,
                               first=capacity(sample), both=capacity(sample, both=True),
                               hard_deadline=capacity(sample, require_deadline=True)))
    return points


def household_costs(row, wear_rate=1., payable_fraction=1.):
    """Price one first event, with outstanding charge restored once at the same tariff."""
    a = ASSUMPTIONS
    delivered = row['events'][0]['delivered_kwh']
    paid = min(30., delivered) * payable_fraction
    households = []
    for h in row['first_dispatch']:
        energy = h['delivered_kwh']
        grid = (h['restored_kwh'] + h['remaining_kwh']) / CHARGE_EFFICIENCY
        loss = (grid - energy) * a['energy_rate']
        wear = h['battery_kwh'] * wear_rate
        credit = paid * energy / delivered * a['credit_rate']
        households.append(dict(home=h['home'], credit=credit, loss_cost=loss,
                               delivered_kwh=energy, battery_kwh=h['battery_kwh'],
                               restored_kwh=h['restored_kwh'], remaining_kwh=h['remaining_kwh'],
                               grid_kwh=grid,
                               wear_cost=wear, net=credit-loss-wear))
    net = sum(h['net'] for h in households)
    return dict(participants=len(households), paid_kwh=paid, pooled_net=net,
                worst_net=min((h['net'] for h in households), default=None),
                losing_homes=sum(h['net'] < -1e-9 for h in households),
                households=households)


def economics(rows, guarded_rows=None):
    cases = commercial_comparison()['cases']
    base = cases[0]
    a = base['assumptions']
    cap = capacity(rows)
    unit = cap['qualifying_kw']
    fixed = a['install']/a['lifetime'] + a['om']
    resource = fixed + a['annual_events'] * (base['loss_kwh'] * a['energy_rate']
                                               + base['recharge_kwh'] * CHARGE_EFFICIENCY * a['wear_rate'])
    spend = a['annual_events'] * (a['fee'] + base['credited_kwh'] * a['credit_rate'])
    result = {
        'scope': 'Original BrownIn, first 30 kW event only. Existing compatible hardware. No fee or credit for refusal.',
        'capacity': cap, 'two_events': capacity(rows, both=True),
        'with_deadline': capacity(rows, require_deadline=True),
        'annual_resource_cost': resource, 'annual_utility_spend': spend,
        'resource_per_kw_year': resource/unit if unit else None,
        'utility_per_kw_year': spend/unit if unit else None,
        'commercial_cases': cases,
        'break_even': {'paid_kwh_per_event': base['utility_break_even_kwh'],
                       'minimum_profitable_events': base['minimum_events_to_profit'],
                       'household_credit_per_kwh': base['household_break_even_credit'],
                       'fee_exclusive_bounds': [base['minimum_fee'], base['maximum_fee']]},
        'lower_value_utility_net': (10*base['credited_kwh'] - a['fee'] -
                                    a['credit_rate']*base['credited_kwh'])*a['annual_events'],
        'household_costs_per_event': [
            {'seed': seed, 'wear_per_battery_kwh': wear, 'paid_fraction': fraction,
             **household_costs(row, wear, fraction)}
            for seed, row in zip(SEEDS, rows) for wear, fraction in ((.5, 1.), (1., 1.), (2., 1.), (1., .8), (2., .8))],
        'assumptions': ('Flat tariff for displaced and restored energy. Wear is replacement cost divided '
                        'by usable lifetime battery throughput. No OEM quotes, new hardware, integration, '
                        'metering or additional support costs. Credits and fees are transfers. '
                        'Commercial screen uses minimum paid and maximum restored energy across seeds. '
                        'Household results use actual individual delivery per run, pro-rated at the cap. '
                        'The aggregator bears setup and operating costs. Hardware, metering, integration, '
                        'data and support require quotes and an agreed payer before a pilot. '
                        'Only the first event is priced. No field validation or tariff approval.'),
    }
    if guarded_rows is not None:
        qualified = capacity(guarded_rows)
        denominator = qualified['qualifying_kw']
        # The commercial screen budgets the largest restoration requirement.
        largest = max(guarded_rows, key=lambda r: r['events'][0]['dispatch_battery_kwh'])
        bill = household_costs(largest)
        household_expense = sum(h['loss_cost'] + h['wear_cost'] for h in bill['households'])
        annual_cost = fixed + a['annual_events'] * household_expense
        result['guarded'] = {
            'capacity': qualified, 'two_events': capacity(guarded_rows, both=True),
            'with_deadline': capacity(guarded_rows, require_deadline=True),
            'annual_resource_cost': annual_cost,
            'resource_per_kw_year': annual_cost / denominator if denominator else None,
            'utility_per_kw_year': spend / denominator if denominator else None,
            'annual_household_net': bill['pooled_net'] * a['annual_events'],
            'largest_restoration_seed': SEEDS[guarded_rows.index(largest)],
            'household_costs_per_event': [
                {'seed': seed, **household_costs(row)} for seed, row in zip(SEEDS, guarded_rows)],
        }
    return result


def build():
    groups, records = {}, []
    for label, seeds in [('original', SEEDS), ('fresh', FRESH)]:
        for name, params in SCENARIOS.items():
            runs = run_group(seeds, params)
            groups[label + '/' + name] = summarize(runs)
            for seed, run in zip(seeds, runs):
                for policy, row in run.items():
                    first, second = row['events']
                    records.append(dict(sample=label, scenario=name, seed=seed, policy=policy,
                                        first_action=first['action'], first_reason=first['decision']['reason'],
                                        second_action=second['action'], second_reason=second['decision']['reason'],
                                        first_available_kw=first['decision']['available_kw'],
                                        second_available_kw=second['decision']['available_kw'],
                                        first_guarded_kw=first['decision']['available_after_fault_kw'],
                                        second_guarded_kw=second['decision']['available_after_fault_kw'],
                                        first_residual_kw=first['decision']['guarded_gap_kw'],
                                        second_residual_kw=second['decision']['guarded_gap_kw'],
                                        first_eligible_homes=first['decision']['eligible_homes'],
                                        second_eligible_homes=second['decision']['eligible_homes'],
                                        first_fault_allowance_kw=first['decision']['fault_allowance_kw'],
                                        second_fault_allowance_kw=second['decision']['fault_allowance_kw'],
                                        utility_response_required=row['utility_response_required'],
                                        **metrics(row)))
            if label == 'original' and name == 'reference':
                costs = economics([r['brownin'] for r in runs], [r['guarded'] for r in runs])
    from .reviewer_evidence import build as reviewer_snapshot
    return {'label': '[SIM]', 'version': 'release-evidence-v2', 'source_fingerprint': source_fingerprint(),
            'reviewer_snapshot': reviewer_snapshot(),
            'baseline_version': VERSION, 'original_seeds': SEEDS, 'fresh_seeds': FRESH,
            'scenarios': SCENARIOS, 'enrollment_screen': {
                'original': enrollment_screen(SEEDS), 'fresh': enrollment_screen(FRESH)},
            'definitions': {
                'fault_margin': 'Largest eligible home, with selection covering loss of the largest selected home.',
                'deadlines': 'First participants with debt at one hour. Missing rate means no participants.',
                'outage': 'Optional trip on any short interval. All exposed homes have backup to the 20% cutoff.',
                'comparison': 'Guarded minus comparator. Higher is better for coverage and minimum relief only. '
                              'Participant counts are descriptive. Missing observations are excluded per metric.',
                'uncertainty': 'Wilson 95% intervals assume independent synthetic seeds. No field probabilities.',
                'fallback': 'On first refusal, ordinary backup and immediate recovery. Backup constrained isolates charging.',
                'service': '30 kW then 35 kW for one hour each. Phase A uses 10 then 15 kW. 15-minute intervals.',
            }, 'groups': groups, 'economics': costs, 'records': records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    data = build()
    target = args.directory / 'release-evidence.json'
    encoded = json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + '\n'
    import io
    csv_text = io.StringIO(newline='')
    writer = csv.DictWriter(csv_text, fieldnames=data['records'][0])
    writer.writeheader()
    writer.writerows(data['records'])
    csv_target = args.directory / 'release-evidence.csv'
    if args.verify:
        if target.read_text(encoding='utf8') != encoded:
            raise SystemExit('Evidence differs from recomputation')
        if csv_target.read_bytes() != csv_text.getvalue().encode('utf8'):
            raise SystemExit('CSV differs from recomputation')
        print('Evidence reproduced')
        return
    args.directory.mkdir(parents=True, exist_ok=True)
    target.write_text(encoded, encoding='utf8')
    csv_target.write_bytes(csv_text.getvalue().encode('utf8'))


if __name__ == '__main__':
    main()
