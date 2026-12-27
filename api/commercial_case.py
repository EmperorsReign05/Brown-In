"""Illustrative commercial screening using the seeded feeder experiment."""
from functools import lru_cache

from api.business_case import calculate
from scenarios.two_event import experiment

SEEDS = (42, 1042, 2042, 3042, 4042)
ASSUMPTIONS = dict(credit_rate=5, energy_rate=8, wear_rate=1, benefit_rate=12,
                   fee=170, annual_events=40, install=10000, lifetime=5, om=3000,
                   firm_kw=30)


@lru_cache(maxsize=2)
def delivery_sample(enrollment):
    events = []
    for seed in SEEDS:
        run = experiment(seed=seed, enrollment=enrollment)
        policy = next(row for row in run['policies'] if row['policy'] == 'brownin')
        events.append(policy['events'][0])
    return events


def commercial_case(enrollment, fixed_cost_multiplier=1, annual_events=40, payable_fraction=1):
    events = delivery_sample(enrollment)
    # Credit only the contracted quantity. Price full restoration using the
    # largest draw in the matched sample, including energy above the contract.
    delivered = min(30, min(row['delivered_kwh'] for row in events)) * payable_fraction
    actual_delivered = max(row['delivered_kwh'] for row in events)
    battery = actual_delivered / .85
    grid = battery / .90
    loss = grid - actual_delivered
    assumptions = {**ASSUMPTIONS, 'annual_events': annual_events,
                   'install': ASSUMPTIONS['install'] * fixed_cost_multiplier,
                   'om': ASSUMPTIONS['om'] * fixed_cost_multiplier}
    # Actual energy offsets direct grid consumption. Contracted energy alone
    # earns utility value and credits. Convert back to the calculator's inputs.
    result = calculate(delivered, battery, delivered + loss, **assumptions)
    net = result['cases'][1]
    floor = net['fixed_cost'] / annual_events
    ceiling = delivered * (assumptions['benefit_rate'] - assumptions['credit_rate'])
    return {
        'enrollment': enrollment, 'credited_kwh': delivered,
        'simulated_full_delivery_runs': sum(row['shortfall_minutes'] == 0 for row in events),
        'runs': len(events), 'worst_interval_kw': min(row['min_interval_kw'] for row in events), 'recharge_kwh': grid, 'loss_kwh': loss, 'assumptions': assumptions,
        'annual_net': {key: net[key] for key in ('utility_net', 'aggregator_net', 'household_net', 'combined_net')},
        'minimum_fee': floor, 'maximum_fee': ceiling,
        'minimum_events_to_profit': int(net['fixed_cost'] // assumptions['fee']) + 1,
        'utility_break_even_kwh': assumptions['fee'] / (assumptions['benefit_rate'] - assumptions['credit_rate']),
        'household_break_even_credit': (loss * assumptions['energy_rate'] + battery * assumptions['wear_rate']) / delivered,
        'payable_fraction': payable_fraction,
        'all_positive': all(net[key] > 0 for key in ('utility_net', 'aggregator_net', 'household_net')),
    }


def commercial_comparison():
    return {'label': '[SIM]', 'seeds': SEEDS, 'cases': [
        {'name': 'Shared infrastructure', **commercial_case(.5)},
        {'name': 'Lower enrollment', **commercial_case(.25)},
        {'name': 'Double fixed costs', **commercial_case(.5, fixed_cost_multiplier=2)},
        {'name': '20 events per year', **commercial_case(.5, annual_events=20)},
        {'name': '20% less eligible for payment', **commercial_case(.5, payable_fraction=.8)},
    ]}
