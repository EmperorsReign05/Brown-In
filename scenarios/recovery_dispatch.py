"""One-hour feeder service with a binding one-hour restoration requirement.

This is a separate synthetic experiment. The utility must confirm the remaining
reduction before any battery is used. No future device outcomes enter planning.
"""
from dataclasses import asdict, dataclass
import math

import numpy as np

from rebound import CHARGE_EFFICIENCY, charge_interval
from twin import P, homes


@dataclass(frozen=True)
class Request:
    shortage_kw: float = 30.
    utility_kw: float = 0.
    enrollment: float = .5
    capacity_factor: float = 1.
    reach: float = 1.
    loss_fraction: float = 0.


def simulate(seed, request, *, prior=None):
    """Rotate disjoint groups for 15 minutes each, then restore the energy used."""
    if (not all(math.isfinite(v) for v in asdict(request).values())
            or request.shortage_kw <= 0 or not 0 <= request.utility_kw <= request.shortage_kw
            or not 0 <= request.enrollment <= 1 or not 0 <= request.reach <= 1
            or not 0 <= request.loss_fraction <= 1 or request.capacity_factor <= 0):
        raise ValueError('Invalid feeder service request')
    p = P(seed=seed, enrol=request.enrollment)
    rng = np.random.default_rng(seed)
    sample = homes(rng, p)
    soc = np.clip(rng.normal(.8, .08, p.n_homes), .35, 1)
    loads = sample['base'] * sample['phi']
    caps = sample['cap'] * request.capacity_factor
    reachable = rng.random(p.n_homes) < request.reach
    if prior is not None:
        if (prior['seed'] != seed or prior['missed'] or prior['recovery'][-1]['debt_kwh'] > 1e-9
                or any(prior['request'][k] != getattr(request, k)
                       for k in ('enrollment', 'capacity_factor', 'reach'))):
            raise ValueError('The next request requires a fully restored starting state')
        # Full restoration returns each battery to its original charge. Carry
        # participation history and known gateway failures into the next event.
        reachable[prior['lost_homes']] = False
        soc = np.asarray(prior['final_soc']).copy()
        previous = {i for q in prior['intervals'] for i in q['homes']}
    else:
        previous = set()
    eligible = [i for i in range(p.n_homes) if sample['enr'][i] and not sample['med'][i]
                and reachable[i] and soc[i] - p.soc_est_sigma
                - loads[i] * p.step_h / (p.eta_inv * caps[i]) > p.floor]
    eligible.sort(key=lambda i: (i in previous, i))
    baseline = [150., 155., 160., 165.]
    limit = 170.
    budget = sum((limit-base)*p.step_h for base in baseline) * CHARGE_EFFICIENCY * p.eta_inv
    needed = request.shortage_kw - request.utility_kw
    groups, debt = [], [0.] * p.n_homes
    reason = None
    if needed <= 0:
        reason = 'utility_covers_request'
    elif needed > budget + 1e-9:
        reason = 'insufficient_recharge_headroom'
    else:
        # Try four disjoint groups first. With fewer reachable homes, allow
        # two 30-minute groups only after checking both turns against reserve.
        for duration in (1, 2):
            pool = iter(i for i in eligible if soc[i] - p.soc_est_sigma
                        - duration*loads[i]*p.step_h/(p.eta_inv*caps[i]) > p.floor)
            groups, debt, reason = [], [0.] * p.n_homes, None
            for _ in range(4 // duration):
                group, power, largest = [], 0., 0.
                while power - largest < needed - 1e-9:
                    i = next(pool, None)
                    if i is None:
                        reason = 'insufficient_rotating_capacity'
                        break
                    group.append(i)
                    power += loads[i]
                    largest = max(largest, loads[i])
                    debt[i] = duration*loads[i]*p.step_h/p.eta_inv
                if reason:
                    break
                groups.extend([group] * duration)
            if not reason:
                break
        if not reason:
            projected = debt.copy()
            for slot, base in enumerate(baseline):
                charge_interval(projected, loads, 'feeder_aware', slot, base, limit)
            if any(d > 1e-9 for d in projected):
                reason = 'cannot_restore_by_deadline'
    if reason:
        groups = [[], [], [], []]
        debt = [0.] * p.n_homes
    # The failure draw is an outcome, never an input to initial selection.
    lost = rng.random(p.n_homes) < request.loss_fraction
    intervals, participants = [], []
    used = [0] * p.n_homes
    start_soc = soc.copy()
    debt = [0.] * p.n_homes
    replacements = 0
    for slot, group in enumerate(groups):
        active = [i for i in group if slot < 2 or not lost[i]]
        if slot >= 2 and len(active) < len(group):
            # Prefer unused homes. A second turn needs a fresh reserve check and
            # enough charging time for both turns. Never use a failed gateway.
            future_homes = [j for future in groups[slot+1:] for j in future if not lost[j]]
            candidates = sorted((i for i in eligible if not lost[i] and i not in active
                                 and i not in future_homes and used[i] < 2),
                                key=lambda i: (used[i], i in previous, i))
            for i in candidates:
                if sum(loads[j] for j in active) >= needed - 1e-9:
                    break
                energy = loads[i]*p.step_h/p.eta_inv
                if soc[i] - p.soc_est_sigma - energy/caps[i] <= p.floor:
                    continue
                active.append(i)
            # Check the entire remaining schedule before committing the changes.
            projected = debt.copy()
            for i in active + future_homes:
                projected[i] += loads[i]*p.step_h/p.eta_inv
            for t, base in enumerate(baseline):
                charge_interval(projected, loads, 'feeder_aware', t, base, limit)
            if any(d > 1e-9 for d in projected):
                active = [i for i in group if not lost[i]]
            replacements += sum(i not in group for i in active)
        participants.extend(active)
        for i in active:
            energy = loads[i]*p.step_h/p.eta_inv
            debt[i] += energy
            used[i] += 1
            soc[i] -= energy/caps[i]
        delivered = sum(float(loads[i]) for i in active)
        intervals.append(dict(quarter=slot+1, homes=active, delivered_kw=delivered,
                              gap_kw=max(0., needed-delivered),
                              utility_kw=request.utility_kw, shortage_kw=request.shortage_kw))
    initial = sum(debt)
    recovery = []
    before = debt.copy()
    for slot, base in enumerate(baseline):
        grid = charge_interval(debt, loads, 'feeder_aware', slot, base, limit)
        recovery.append(dict(quarter=slot+1, grid_kw=grid, feeder_kw=base+grid, debt_kwh=sum(debt)))
    for i in set(participants):
        soc[i] += (before[i] - debt[i]) / caps[i]
    return dict(seed=seed, request=asdict(request), decision='abstain' if reason else 'dispatch',
                reason=reason, eligible_homes=len(eligible), budget_kwh=budget, intervals=intervals,
                lost_homes=sorted(set(np.flatnonzero(lost).tolist()) | set(prior['lost_homes'] if prior else [])),
                final_soc=soc.tolist(),
                participants=len(set(participants)), battery_kwh=initial, recovery=recovery,
                replacements=replacements, starts=start_soc.tolist(),
                delivered_kwh=sum(q['delivered_kw']*p.step_h for q in intervals),
                reserve_violations=sum(1 for i in set(participants) if start_soc[i] - before[i]/caps[i] < p.floor-1e-9),
                missed=sum(1 for i in set(participants) if debt[i] > 1e-9),
                full_coverage=all(q['gap_kw'] <= 1e-9 for q in intervals),
                utility_response_required=any(q['gap_kw'] > 1e-9 for q in intervals))


def paired_trial(seed, *, enrollment=.5, loss_fraction=0., service_kw=8.5, utility_support=True):
    """Two separately approved requests with an hour of recovery after each."""
    first = simulate(seed, Request(utility_kw=30-service_kw if utility_support else 0.,
                                   enrollment=enrollment, loss_fraction=loss_fraction))
    second = simulate(seed, Request(shortage_kw=35, utility_kw=35-service_kw if utility_support else 0.,
                                    enrollment=enrollment), prior=first)
    return first, second


def _console_result(event):
    intervals = [{**q, 'homes': len(q['homes'])} for q in event['intervals']]
    return dict(
        decision=event['decision'], reason=event['reason'], full_coverage=event['full_coverage'],
        eligible=event['eligible_homes'], participants=event['participants'],
        replacements=event['replacements'], missed=event['missed'],
        reserve_violations=event['reserve_violations'], intervals=intervals,
        recovery=event['recovery'], budget_kwh=event['budget_kwh'],
        delivered_kwh=event['delivered_kwh'], battery_kwh=event['battery_kwh'],
        utility_response_required=event['utility_response_required'])


def compare_support(seed, *, enrollment, loss_fraction, retry=False):
    """Run both offers from the same synthetic population, with no session writes."""
    cases = {}
    for name, supported in [('unsupported', False), ('supported', True)]:
        events = paired_trial(seed, enrollment=enrollment, loss_fraction=loss_fraction,
                              utility_support=supported)
        cases[name] = [_console_result(event) for event in events]
    # Keep the original refusal. A new offer needs separate utility confirmation
    # and starts from the first event's actual recovery and known failures.
    first, second = events
    revised = None
    if retry and first['full_coverage'] and second['decision'] == 'abstain' and second['eligible_homes']:
        for half_kw in range(16, 0, -1):
            request = Request(shortage_kw=35, utility_kw=35-half_kw/2, enrollment=enrollment)
            candidate = simulate(seed, request, prior=first)
            if candidate['full_coverage'] and not candidate['missed'] and not candidate['reserve_violations']:
                revised = _console_result(candidate)
                break
    return dict(label='[SIM]', seed=seed, enrollment=enrollment, loss_fraction=loss_fraction,
                deadline_minutes=60, feeder_limit_kw=170, revised=revised, **cases)
