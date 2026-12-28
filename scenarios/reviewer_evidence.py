"""Generate the small, reproducible reviewer snapshot shipped with the frontend."""
import argparse
import json
from pathlib import Path
from statistics import mean

from .release_evidence import ASSUMPTIONS, FRESH, SEEDS, economics, run_group, wilson
from rebound import CHARGE_EFFICIENCY
from .two_event import experiment
from .recovery_dispatch import Request, paired_trial, simulate

TARGET = Path(__file__).resolve().parents[1] / 'web/src/reviewer-evidence.json'
POLICIES = ('guarded', 'guarded_staggered')


def recovery_curve(rows, policy):
    """One uninterrupted recovery, with the same participants at every checkpoint."""
    runs = [r[policy] for r in rows]
    participants = sum(r['events'][0]['selected_homes'] for r in runs)
    initial = mean(r['timeline'][3]['debt_kwh'] for r in runs)
    points = []
    for index in range(4):
        checks = [r['checkpoints'][index] for r in runs]
        debt = mean(c['debt_kwh'] for c in checks)
        restored = sum(c['restored_homes'] for c in checks)
        points.append(dict(hours=index+1, debt=debt, restored=restored,
                           restored_pct=100 * restored / participants,
                           energy_pct=100 * (1 - debt / initial)))
    return dict(initial=initial, participants=participants, points=points,
                peak=mean(r['recharge_peak_kw'] for r in runs),
                overload=mean(r['overload_minutes'] for r in runs))


def coverage(enrolled, first, capacity_factor, hours):
    rows = [experiment(seed=seed, enrollment=enrolled/500, evidence=True, guarded_only=True,
                       first_target_kw=first, capacity_factor=capacity_factor,
                       recovery_slots=4*hours)['policies'][0] for seed in FRESH]
    return sum(all(e['shortfall_minutes'] == 0 for e in r['events']) for r in rows)


def threshold(first, capacity_factor, hours):
    # Scan the declared grid in order. A pass at one point does not imply a pass above it.
    tested = []
    counts = list(range(125, 501, 25))
    if (first, capacity_factor, hours) == (30, 1., 1):
        counts.insert(counts.index(250), 249)
    for count in counts:
        passed = coverage(count, first, capacity_factor, hours)
        tested.append(dict(enrolled=count, passed=passed))
        if passed == len(FRESH):
            break
    return dict(first=first, second=first+5, capacity_factor=capacity_factor, hours=hours,
                tested=tested, boundary=count if passed == len(FRESH) else None)


def affordability(rows):
    base = economics([r['brownin'] for r in rows], [r['guarded'] for r in rows])
    guarded = base['guarded']
    bill = min(guarded['household_costs_per_event'], key=lambda b: b['pooled_net'])
    bills = bill['households']
    loss = sum(h['loss_cost'] for h in bills)
    wear = sum(h['wear_cost'] for h in bills)
    cases = []
    for label, rate, fraction, fixed, events in [
        ('Lower wear', .5, 1., 5000, 40), ('Base case', 1., 1., 5000, 40),
        ('Double wear', 2., 1., 5000, 40), ('20% less paid', 1., .8, 5000, 40),
        ('Double wear and 20% less paid', 2., .8, 5000, 40),
        ('Double fixed costs', 1., 1., 10000, 40), ('20 events', 1., 1., 5000, 20),
    ]:
        paid = 30 * fraction
        resource = fixed + events * (loss + wear*rate)
        spend = events * (170 + 5*paid)
        net = [h['credit']*fraction - h['loss_cost'] - rate*h['wear_cost'] for h in bills]
        cases.append(dict(label=label, resource=resource/30, spend=spend/30,
                          utility=events*paid*12-spend, aggregator=events*170-fixed,
                          household=events*sum(net), losing=sum(v < -1e-9 for v in net),
                          participants=len(net), worst_per_event=min(net)))
    return dict(capacity=guarded['capacity'], hard_deadline=guarded['with_deadline'],
                hard_cost_per_kw_year=None, hard_qualifying_kw=0,
                assumptions=base['commercial_cases'][0]['assumptions'], cases=cases,
                seed=guarded['largest_restoration_seed'], loss=loss, wear=wear)


def rotation_evidence():
    pairs = [paired_trial(seed) for seed in FRESH]
    runs = [event for pair in pairs for event in pair]
    lost = [paired_trial(seed, loss_fraction=.3) for seed in FRESH]
    low_loss = [paired_trial(seed, enrollment=.25, loss_fraction=.3) for seed in FRESH]
    # Price the largest restoration bill, with payment capped at the contracted energy.
    highest = max(runs, key=lambda event: event['battery_kwh'])
    a = ASSUMPTIONS
    fixed = a['install']/a['lifetime'] + a['om']
    energy = highest['delivered_kwh']
    battery = highest['battery_kwh']
    household_cost = (battery/CHARGE_EFFICIENCY-energy)*a['energy_rate'] + battery*a['wear_rate']
    paid = 8.5
    count = a['annual_events']
    fee = a['fee']
    credit = paid*a['credit_rate']
    # One shared platform, independent feeder contracts. Charge each feeder
    # for its own events. A new site or extra staffing consumes the margin.
    shared_fee = 50
    sites = 4
    shared = dict(sites=sites, fee=shared_fee, fixed=fixed,
                  utility=count*(paid*a['benefit_rate']-credit-shared_fee),
                  aggregator=count*shared_fee-fixed/sites,
                  household=count*(credit-household_cost),
                  break_even_events=fixed/(sites*shared_fee),
                  max_extra_per_site=count*shared_fee-fixed/sites,
                  min_value=a['credit_rate']+shared_fee/paid,
                  net_per_delivered_kwh=a['credit_rate']-a['energy_rate']*(1/(.85*CHARGE_EFFICIENCY)-1)-a['wear_rate']/.85)
    return dict(
        service_kw=8.5, utility_kw=[21.5, 26.5], shortages=[30, 35],
        nine_kw_pairs=sum(all(e['full_coverage'] for e in paired_trial(s, service_kw=9)) for s in FRESH),
        original_pairs=sum(all(e['full_coverage'] for e in paired_trial(s)) for s in SEEDS),
        budget_kwh=runs[0]['budget_kwh'],
        covered_pairs=sum(all(e['full_coverage'] for e in pair) for pair in pairs),
        participants=sum(e['participants'] for e in runs),
        missed=sum(e['missed'] for e in runs),
        violations=sum(e['reserve_violations'] for e in runs),
        peak=max(q['feeder_kw'] for e in runs for q in e['recovery']),
        max_debt_at_deadline=max(e['recovery'][-1]['debt_kwh'] for e in runs),
        min_delivered_kw=min(q['delivered_kw'] for e in runs for q in e['intervals']),
        no_utility_refusals=sum(simulate(s, Request())['decision']=='abstain' for s in FRESH),
        low_enrollment_pairs=sum(all(e['full_coverage'] for e in paired_trial(s, enrollment=.25)) for s in FRESH),
        low_loss_pairs=sum(all(e['full_coverage'] for e in pair) for pair in low_loss),
        loss_replacements=sum(e['replacements'] for pair in lost for e in pair),
        loss_missed=sum(e['missed'] for pair in lost for e in pair),
        loss_violations=sum(e['reserve_violations'] for pair in lost for e in pair),
        loss_peak=max(q['feeder_kw'] for pair in lost for e in pair for q in e['recovery']),
        loss_pairs_covered=sum(all(e['full_coverage'] for e in pair) for pair in lost),
        loss_max_gap_kw=max(q['gap_kw'] for pair in lost for e in pair for q in e['intervals']),
        near_limit_refusals=sum(simulate(s, Request(utility_kw=20.5))['decision']=='abstain' for s in FRESH),
        mean_first_battery_kwh=mean(pair[0]['battery_kwh'] for pair in pairs),
        shared=shared,
        economics=dict(utility=count*(paid*a['benefit_rate']-credit-fee),
                       aggregator=count*fee-fixed, household=count*(credit-household_cost),
                       resource_per_kw_year=(fixed+count*household_cost)/paid,
                       spend_per_kw_year=count*(fee+credit)/paid,
                       fee_floor=fixed/count, fee_ceiling=paid*(a['benefit_rate']-a['credit_rate']),
                       utility_value_floor=a['credit_rate']+fee/paid),
    )


def build():
    reference = run_group(FRESH, {})
    uninterrupted = run_group(FRESH, {'recovery_slots': 16})
    low = run_group(SEEDS, dict(enrollment=.25, recovery_slots=2, outage_model=True))
    strict = run_group(FRESH, dict(recovery_slots=16, required_minutes=60))
    first = [r['guarded']['events'][0] for r in strict]
    if not all(e['action'] == 'abstain' and e['decision']['reason'] == 'restoration_unavailable' for e in first):
        raise ValueError('Review the hard deadline decision before publishing')
    comparisons = {}
    for policy in POLICIES:
        runs = [r[policy] for r in reference]
        comparisons[policy] = dict(peak=mean(r['recharge_peak_kw'] for r in runs),
            overload=mean(r['overload_minutes'] for r in runs),
            debt=mean(r['debt_after_second_kwh'] for r in runs),
            covered=sum(all(e['shortfall_minutes']==0 for e in r['events']) for r in runs),
            violations=sum(e['reserve_violations'] for r in runs for e in r['events']),
            missed=sum(r['one_hour_deadline_misses'] for r in runs))
    return dict(version='reviewer-v2', seeds=FRESH, original_seeds=SEEDS,
                rotation=rotation_evidence(),
                recovery={k: recovery_curve(uninterrupted, k) for k in POLICIES},
                comparisons=comparisons, interval=wilson(comparisons['guarded']['covered'], len(FRESH)),
                hard_refusals=len(first), required_minutes=60,
                thresholds=[threshold(*args) for args in [(30,1.,1),(20,1.,1),(40,1.,1),
                    (30,.75,1),(30,.55,1),(30,1.,0),(30,1.,2),(30,1.,3),(30,1.,4)]],
                low={k: dict(unserved=mean(r[k]['events'][1]['household_unserved_kwh'] for r in low),
                             overload=mean(r[k]['overload_minutes'] for r in low),
                             refusals=sum(e['action']=='abstain' for r in low for e in r[k]['events']))
                     for k in ('baseline','guarded','backup_constrained','brownin')},
                affordability=affordability(run_group(SEEDS, {})))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    data = json.dumps(build(), indent=2, allow_nan=False) + '\n'
    if args.verify:
        if TARGET.read_text(encoding='utf8') != data:
            raise SystemExit('Reviewer evidence differs from the simulator')
        print('Reviewer snapshot reproduced')
    else:
        TARGET.write_text(data, encoding='utf8')


if __name__ == '__main__':
    main()
