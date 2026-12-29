"""Offline, synthetic 15-minute congestion management and contract screen."""
import argparse
import json
from pathlib import Path

import numpy as np

from rebound import CHARGE_EFFICIENCY, DISCHARGE_EFFICIENCY
from twin import P, homes


STEP = .25
ETA = CHARGE_EFFICIENCY
INV = DISCHARGE_EFFICIENCY
LIMIT = 170.
SLOTS = 4
FLOOR = .30
EPS = 1e-8
POLICIES = ('ordinary', 'staggered', 'charge_only', 'guarded_discharge')
SOURCE = {
    'checked': '2026-12-29',
    'delhi_cost_study': 'https://aeee.in/wp-content/uploads/2025/01/automated-demand-response-pilot-in-delhi.pdf',
    'market_context': 'https://www.ceew.in/publications/how-india-can-create-demand-flexibility-market-five-pillars',
    'tariff_order_index': 'https://rerc.rajasthan.gov.in/TariffOrders',
    'equipment_proxy': 'https://www.exidecare.com/find-exide/products/exide-invamaster/imtt1500',
    'cycle_rating': 'https://www.exidecare.com/brand/exide-home/exide-invamaster-imtt1500-star12v1125',
    'measured_load_candidate': 'https://energy.prayaspune.org/our-work/article-and-blog/about-emarc',
    'iex_price_blocks': 'https://www.iexindia.com/market-data/day-ahead-market/market-snapshot',
}


def schedule(debt, cap, unmanaged, base, prices):
    """Minimize peak overload, then interval energy cost for a common deadline.

    Managed jobs have the same charge-to-debt ratio. A proportional split
    therefore realizes any feasible aggregate schedule at each individual cap.
    """
    background = base + unmanaged
    room = np.maximum(0., LIMIT - background)
    if debt <= EPS:
        return np.zeros(SLOTS)
    # Compare fallback separately. Choose the smallest residual peak that can
    # deliver all required energy by the deadline, with or without fallback.
    low, high = max(LIMIT, max(background)), max(LIMIT, max(background) + cap)
    for _ in range(45):
        middle = (low + high) / 2
        allowed = np.minimum(cap, np.maximum(0., middle - background))
        if allowed.sum() >= debt:
            high = middle
        else:
            low = middle
    allowed = np.minimum(cap, np.maximum(0., high - background))
    plan = np.zeros(SLOTS)
    for slot in sorted(range(SLOTS), key=lambda s: (prices[s], -room[s], s)):
        # Exhaust in-limit capacity first. This minimizes excess kWh even
        # when choosing lower price intervals would otherwise add overload.
        plan[slot] = min(room[slot], allowed[slot], max(0., debt - plan.sum()))
    for slot in sorted(range(SLOTS), key=lambda s: (prices[s], s)):
        plan[slot] += min(allowed[slot] - plan[slot], max(0., debt - plan.sum()))
    return plan


def trial(seed, enrollment, base, price, policy):
    rng = np.random.default_rng(seed)
    population = homes(rng, P(n_homes=100, enrol=enrollment))
    load = population['base'] * population['phi']
    capacity = population['cap']
    soc = rng.uniform(.55, .95, len(load))
    opted_out = rng.random(len(load)) < .15
    managed = population['enr'] & ~population['med'] & ~opted_out
    # Existing natural backup on this branch. Its service is identical across
    # policies and capped at the backup cutoff, regardless of the feeder offer.
    natural = np.minimum(load * .5 / INV, (soc - .20) * capacity)
    available = soc - .07 - (natural + load * STEP / INV) / capacity > FLOOR
    extra = np.zeros(len(load))
    shortage = 8.
    if policy == 'guarded_discharge':
        for i in np.flatnonzero(managed & available):
            extra[i] = load[i] * STEP / INV
            if extra.sum() * INV / STEP >= 2.:
                break
        if extra.sum() * INV / STEP < 2.:
            extra[:] = 0
    debt = natural + extra
    # Nameplate proxies restore half the natural backup debt per interval.
    # Keep these fixed across all policy arms.
    grid_need = debt / (STEP * ETA)
    cap = natural / (2 * STEP * ETA)
    original = np.zeros((SLOTS, len(load)))
    original[:2] = cap
    power = original.copy()
    optimized = policy in ('charge_only', 'guarded_discharge')
    if optimized and managed.any():
        total = grid_need[managed].sum()
        unmanaged = power[:, ~managed].sum(axis=1)
        common_cap = min(cap[managed] / grid_need[managed]) * total
        plan = schedule(total, common_cap, unmanaged, base, price)
        if policy == 'guarded_discharge' and extra.any() and max(base + unmanaged + plan) > LIMIT + EPS:
            # The emergency offer is indivisible and needs all-device
            # restoration with no recovery overload before approval.
            return trial(seed, enrollment, base, price, 'charge_only') | {'offered': False}
        if total > EPS:
            power[:, managed] = plan[:, None] * grid_need[managed] / total
    elif policy == 'staggered':
        for i in np.flatnonzero(managed):
            start = min(i % SLOTS, 2)
            power[:, i] = 0
            power[start:start + 2, i] = cap[i]

    draw = power.sum(axis=1)
    raw = base + draw
    relief = extra.sum() * INV / STEP
    initial_fallback = max(0., shortage - relief)
    fallback = np.maximum(0., raw - LIMIT)
    outstanding = np.maximum(0., debt - power.sum(axis=0) * STEP * ETA)
    # Toy tariff stays within one ₹7/kWh energy slab. Delay-related wear
    # remains an explicit stress, separate from additional throughput wear.
    shifted = np.maximum(0., power - original).sum(axis=0) * STEP
    wear = 23393 / (1.8 * .8 * 1000)
    incremental_bill = 7 * (power.sum(axis=0) * STEP - natural / ETA - extra * INV)
    harm = incremental_bill + extra * wear + .25 * shifted
    payout = np.maximum(0., harm)
    grid_cost = float(draw @ price * STEP - relief * STEP * 6)
    return dict(
        offered=bool(extra.any()), managed=int(managed.sum()), opt_outs=int((population['enr'] & opted_out).sum()),
        recovery_peak_kw=float(max(raw)), overload_minutes=int((fallback > EPS).sum() * 15),
        recovery_overload_kwh=float(fallback.sum() * STEP),
        initial_gap_kw=float(initial_fallback),
        fallback_kwh=float((initial_fallback + fallback.sum()) * STEP),
        initial_shortfall_without_fallback_kwh=float(initial_fallback * STEP),
        unserved_backup_kwh=float((load * .5 - natural * INV).sum()),
        reserve_breaches=int(((extra > 0) & (soc - debt / capacity < FLOOR)).sum()),
        missed=int((outstanding > EPS).sum()), battery_debt_kwh=float(outstanding.sum()),
        depletion_kwh=float(debt.sum()), restored_kwh=float(draw.sum() * STEP * ETA),
        grid_kwh=float(draw.sum() * STEP), deliberate_battery_kwh=float(extra.sum()),
        ordinary_grid_kwh=float(original.sum() * STEP), wholesale_cost=grid_cost,
        household_bill_change=float(incremental_bill.sum()),
        incremental_wear=float((extra * wear + .25 * shifted).sum()),
        household_compensation=float(payout.sum()),
        worst_home_net_before_payment=float(min(-harm)),
        worst_home_net_after_payment=float(min(payout - harm)),
        delayed_homes=int((shifted > EPS).sum()), max_shifted_home_kwh=float(max(shifted)),
        intervals=[dict(slot=i+1, base_kw=float(base[i]), grid_kw=float(draw[i]),
                        fallback_kw=float(fallback[i]), price_rs_kwh=float(price[i])) for i in range(SLOTS)])


def contract(trials, alternative, sites, fallback_rate, operations, shared, setup, margin=.20):
    """Same site replicated as a sensitivity. No fee credited until contracted."""
    delta = lambda key: sum(a[key] - b[key] for a, b in zip(alternative, trials))
    avoided_fallback = delta('fallback_kwh')
    # Retail revenue changes are the same bill differences paid by households.
    value = delta('wholesale_cost') - delta('household_bill_change')
    compensation = sum(r['household_compensation'] for r in trials)
    buyer_budget = (value + fallback_rate * avoided_fallback - compensation) * .90
    recurring_cost = operations + shared / sites
    amortized_cost = recurring_cost + setup / 5
    minimum_fee = amortized_cost / (1 - margin)
    threshold = ((minimum_fee / .90 - value + compensation) / avoided_fallback
                 if avoided_fallback > EPS else None)
    max_setup = max(0., 5 * (buyer_budget * (1 - margin) - recurring_cost))
    contribution = buyer_budget * (1 - margin) - operations - setup / 5
    min_sites = (int(np.ceil(shared / contribution)) if contribution > EPS else None)
    feasible = buyer_budget + EPS >= minimum_fee
    per_call = (value + fallback_rate * avoided_fallback - compensation) / len(trials)
    return dict(sites=sites, fallback_rate=fallback_rate, fallback_kwh_avoided=avoided_fallback,
                annual_energy_and_retail_value=value, annual_compensation=compensation,
                buyer_fee_ceiling=buyer_budget, aggregator_fee_floor=minimum_fee,
                feasible=feasible, minimum_fallback_rs_kwh=threshold, max_setup_rs=max_setup,
                additional_verified_annual_value=max(0., (minimum_fee - buyer_budget) / .90),
                calls_needed_at_same_mix=int(np.ceil(minimum_fee / (.90 * per_call))) if per_call > EPS else None,
                max_setup_is_feasible=buyer_budget*(1-margin) >= recurring_cost,
                annual_recurring_cost=recurring_cost, minimum_sites=min_sites,
                contract_revenue=minimum_fee * sites if feasible else None,
                utility_net_at_floor=buyer_budget / .90 - minimum_fee,
                aggregator_annualized_net_at_floor=minimum_fee - amortized_cost,
                first_year_cash_at_floor=(minimum_fee - recurring_cost - setup) * sites if feasible else None)


def build():
    windows = {
        'summer_hotspot': ([159, 166, 147, 149], [6, 6, 3, 4]),
        'monsoon_tight': ([165, 166, 163, 164], [5, 6, 5, 4]),
        'winter_headroom': ([145, 149, 151, 155], [4, 5, 3, 4]),
    }
    out = {}
    for enrollment in (0., .10, .25, .50):
        rows = {p: [] for p in POLICIES}
        for week in range(52):
            if week in range(9, 25):
                window = 'summer_hotspot'
            elif week in range(25, 35):
                window = 'monsoon_tight'
            elif week in range(45, 51):
                window = 'winter_headroom'
            else:
                continue
            base, price = map(np.array, windows[window])
            for policy in POLICIES:
                row = trial(5042 + week * 1000, enrollment, base, price, policy)
                rows[policy].append(dict(week=week+1, window=window, **row))
        offers = []
        for baseline in ('ordinary', 'staggered'):
            for site_count in (1, 4, 12):
                for rate in (0, 10, 100, 500):
                    args = (rows['charge_only'], rows[baseline], site_count, rate)
                    for setup in (0, 25000, 100000):
                        offers.append(dict(baseline=baseline, setup=setup, **contract(
                            *args, operations=6000, shared=24000, setup=setup)))
        out[str(enrollment)] = dict(policies=rows, contracts=offers)
    # Dated MCP sensitivity, not an annual or site procurement trace.
    dated_base = np.array(windows['summer_hotspot'][0])
    dated_prices = np.array([10000., 6400.43, 5100.47, 5300.35]) / 1000
    dated = {p: trial(5042, .25, dated_base, dated_prices, p) for p in POLICIES}
    return dict(version='congestion-business-v1', sources=SOURCE, windows=windows,
                dated_price_sensitivity=dict(delivery_date='2026-12-29', recovery_start_ist='09:00',
                                             scope='IEX DAM MCP, synthetic feeder', policies=dated),
                scope='Synthetic calendar and prices. Existing controls assumed. All fallback supplied if needed.',
                assumptions=dict(homes=100, limit_kw=LIMIT, deadline_minutes=60, max_buyer_share=.90,
                                 aggregator_margin=.20, setup_life_years=5, site_ops=6000, shared_ops=24000,
                                 incremental_retail=7, shifted_charge_wear_proxy=.25),
                enrollment_cases=out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    report = build()
    path = args.directory / 'congestion-business.json'
    encoded = json.dumps(report, indent=2, allow_nan=False) + '\n'
    if args.verify:
        if path.read_text(encoding='utf8') != encoded:
            raise SystemExit('Congestion replay differs')
        print('Congestion replay reproduced')
        return
    args.directory.mkdir(parents=True, exist_ok=True)
    path.write_text(encoded, encoding='utf8')
    print(path)


if __name__ == '__main__':
    main()
