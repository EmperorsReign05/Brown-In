"""Read-only two-transformer restoration, settlement and procurement replay."""

import argparse
from dataclasses import replace
from functools import lru_cache
import json
from pathlib import Path

import numpy as np

from rebound import CHARGE_EFFICIENCY, DISCHARGE_EFFICIENCY
from scenarios.portfolio_inputs import (
    BUCKETS, DT_LIMITS, FEEDER_LIMIT, PHASE_LIMITS, SECOND_OUTAGE, SLOTS, SOURCES, STEP,
    cohort, windows,
)
from verification import source_fingerprint


ETA = CHARGE_EFFICIENCY
INV = DISCHARGE_EFFICIENCY
EPS = 1e-7
FORECAST_MARGIN_KW = 1.8
POLICIES = ('ordinary', 'staggered', 'charge_only', 'guarded')
HOMES = cohort()


def phase_totals(homes, values):
    return np.bincount(homes.phase, weights=values, minlength=len(PHASE_LIMITS))


def headroom(load, phase):
    dt = phase // 3
    return max(0., min(PHASE_LIMITS[phase] - load[phase],
                       DT_LIMITS[dt] - load[list(BUCKETS[dt])].sum(),
                       FEEDER_LIMIT - load.sum()))


def spare_without_extra_relief(load, phase):
    """Allow charging on an unaffected branch if no network deficit increases."""
    dt = phase // 3
    phase_room = PHASE_LIMITS[phase] - load[phase]
    dt_room = DT_LIMITS[dt] - load[list(BUCKETS[dt])].sum()
    feeder_room = FEEDER_LIMIT - load.sum()
    if min(phase_room, dt_room, feeder_room) >= 0:
        return min(phase_room, dt_room, feeder_room)
    # A different branch can already require more local relief than the
    # feeder itself. Use that slack, but never deepen a local overload.
    return max(0., min(phase_room, dt_room, feeder_room + fallback_kw(load)))


def fallback_kw(load):
    """Minimum external local relief, provided it can be delivered anywhere required.

    Phase relief also reduces transformer and feeder loading, so count it once.
    """
    phase = np.maximum(0., load - PHASE_LIMITS)
    dt = sum(max(phase[list(bucket)].sum(), load[list(bucket)].sum() - DT_LIMITS[i])
             for i, bucket in enumerate(BUCKETS))
    return float(max(dt, load.sum() - FEEDER_LIMIT))


def default_charge(energy, target, homes):
    return np.minimum(homes.charger_kw, np.maximum(0., target - energy) / (STEP * ETA))


def deadline_plan(homes, energy, target, managed, forecast, price, priority, slot,
                  strict=False):
    """Try to fit each managed charge job within its unchanged deadline.

    Earliest deadlines first, with a stable fairness tie-break. The greedy planner
    may refuse a feasible request. It never labels an incomplete plan feasible.
    Base load includes an upper forecast envelope and autonomous chargers.
    """
    remaining = np.maximum(0., target - energy) / (ETA * STEP)
    plan = np.zeros((SLOTS, len(energy)))
    projected = forecast.copy()
    autonomous = remaining.copy()
    for interval in range(slot, SLOTS):
        if interval == SECOND_OUTAGE:
            continue
        charging = np.where(managed, 0., np.minimum(homes.charger_kw, autonomous))
        autonomous -= charging
        projected[interval] += phase_totals(homes, charging)
    order = sorted(np.flatnonzero(managed & (remaining > EPS)),
                   key=lambda i: (homes.deadline[i], -priority[i], i))
    for i in order:
        end = int(homes.deadline[i]) if strict else max(slot + 1, int(homes.deadline[i]))
        phase = homes.phase[i]
        intervals = sorted((s for s in range(slot, end) if s != SECOND_OUTAGE),
                           key=lambda s: (-headroom(projected[s], phase), price[s], s))
        for interval in intervals:
            charge = min(remaining[i], homes.charger_kw[i], headroom(projected[interval], phase))
            projected[interval, phase] += charge
            plan[interval, i] = charge
            remaining[i] -= charge
            if remaining[i] <= EPS:
                break
    return plan, not np.any(remaining[managed] > EPS)


def backup(homes, energy, hours):
    need = homes.backup_load * hours
    used = np.minimum(need / INV, np.maximum(0., energy - homes.capacity * .20))
    return energy - used, float(np.maximum(0., need - used * INV).sum())


def earliest_recovery(homes, energy):
    """Upper bound at each original deadline, ignoring every network limit."""
    state = energy.copy()
    at_deadline = np.zeros_like(state)
    for slot in range(int(homes.deadline.max())):
        if slot == SECOND_OUTAGE:
            state, _ = backup(homes, state, STEP)
        else:
            state += default_charge(state, homes.start, homes) * STEP * ETA
        due = homes.deadline == slot + 1
        at_deadline[due] = state[due]
    return np.maximum(0., homes.start - at_deadline)


def minimum_charger_rates(homes, sample):
    """Smallest device rates for these windows with immediate charging and unconstrained supply."""
    required = homes.charger_kw.copy()
    for window in sample:
        energy, _ = backup(homes, homes.start, window.outage_hours)
        low = required.copy()
        high = np.maximum(low, np.maximum(homes.start - energy, homes.backup_load * STEP / INV) / (STEP * ETA))
        for _ in range(30):
            mid = (low + high) / 2
            short = earliest_recovery(replace(homes, charger_kw=mid), energy) > EPS / 10
            low = np.where(short, mid, low)
            high = np.where(short, high, mid)
        required = high
    # Round up to the nearest watt for a practical minimum and numerical margin.
    return np.where(required > homes.charger_kw + EPS, np.ceil(required * 1000) / 1000, homes.charger_kw)


def deadline_charge_floor(homes, energy, slot):
    """Work backwards from each target to find what cannot be deferred now."""
    required = homes.start.copy()
    charge_per_slot = homes.charger_kw * STEP * ETA
    for future in range(int(homes.deadline.max()) - 1, slot, -1):
        before_due = future < homes.deadline
        if future == SECOND_OUTAGE:
            cutoff = homes.capacity * .20
            required += np.where(before_due & (required > cutoff), homes.backup_load * STEP / INV, 0.)
        else:
            required = np.where(before_due, np.maximum(0., required - charge_per_slot), required)
    return np.clip((required - energy) / (STEP * ETA), 0., default_charge(energy, homes.start, homes))


def recovery_anchor(homes, energy, enabled, shift, start, end, rate_limited, *, match_timer=False):
    """Use the tuned timer as a starting point and explicitly lock urgent charge."""
    plan = np.zeros((SLOTS, len(energy)))
    locked = np.zeros_like(plan)
    state = energy.copy()
    for slot in range(start, end):
        if slot == SECOND_OUTAGE:
            state, _ = backup(homes, state, STEP)
            continue
        automatic = default_charge(state, homes.start, homes)
        timer = stagger_plan(homes, state, enabled, shift, slot, slot + 1)[slot]
        urgent = deadline_charge_floor(homes, state, slot)
        locked[slot] = np.where(enabled, np.where(rate_limited, automatic, urgent), automatic)
        if match_timer:
            plan[slot] = timer
            locked[slot] = np.minimum(timer, locked[slot])
        else:
            plan[slot] = np.maximum(timer, locked[slot])
        state += plan[slot] * STEP * ETA
    return plan, locked


def guarded_request(homes, window, energy, managed, decisions, envelope):
    gap = window.shortage_kw
    offer = np.zeros(len(energy))
    if gap <= EPS:
        return offer, 'No initial shortage'
    eligible = managed & ~window.offline & (homes.phase == window.target_phase)
    floor = homes.reserve * homes.capacity
    # Keep a second-outage energy margin without relying on later charging.
    spare = energy - floor - homes.backup_load * STEP / INV
    order = sorted(np.flatnonzero(eligible & (spare > 0)), key=lambda i: (decisions[i], -spare[i], i))
    for i in order:
        power = min(homes.backup_load[i], spare[i] * INV / STEP, gap)
        offer[i] = power * STEP / INV
        gap -= power
        if gap <= EPS:
            break
    if gap > EPS:
        return np.zeros(len(energy)), 'Insufficient eligible relief on the constrained phase'
    if window.abort_slot == 0:
        return np.zeros(len(energy)), 'Operator abort before dispatch'
    # Admission reserves a known interruption in the second-outage stress.
    planning_energy = energy - offer - homes.backup_load * STEP / INV
    _, fits = deadline_plan(homes, planning_energy, homes.start, managed & ~window.offline,
                            envelope, window.price, decisions, 0, strict=True)
    if not fits:
        return np.zeros(len(energy)), 'Recovery cannot be guaranteed at modeled limits'
    return offer, 'Approved within the synthetic envelope'


def energy_bill(units):
    """Odisha FY26–27 LT domestic energy charge before fixed charges and rebates."""
    result = np.zeros_like(units, dtype=float)
    previous = 0
    for upper, rate in ((50, 2.9), (200, 4.7), (400, 5.7), (np.inf, 6.1)):
        result += np.clip(units - previous, 0., upper - previous) * rate
        previous = upper
    return result


def stagger_plan(homes, energy, managed, shift, start, end):
    """Simulate the OEM local timer over a contiguous online interval."""
    plan = np.zeros((SLOTS, len(energy)))
    charge_state = energy.copy()
    start_slots = (np.arange(len(energy)) + shift * homes.phase) % 3
    for slot in range(start, end):
        charge = default_charge(charge_state, homes.start, homes)
        slots_left = homes.deadline - slot - int(slot < SECOND_OUTAGE)
        reserve_for_second = homes.backup_load * STEP / INV if slot < SECOND_OUTAGE else 0.
        urgent = ((homes.start - charge_state + reserve_for_second)
                  > homes.charger_kw * STEP * ETA * (slots_left - 1))
        charge[managed & (slot < start_slots) & ~urgent] = 0.
        charge_state += charge * STEP * ETA
        plan[slot] = charge
    return plan


def reshape_recharge(homes, energy, plan, managed, forecast, price, start, end, moves, locked=None):
    """Shift only committed timer energy into conservatively safe headroom.

    Keep each home's deadline and outage reserve. A transfer may cross the
    interruption only when the battery can still serve the full backup load.
    """
    plan = plan.copy()
    if locked is None:
        locked = np.zeros_like(plan)
    load = forecast.copy()
    slots = [s for s in range(start, end) if s != SECOND_OUTAGE]
    for slot in slots:
        load[slot] += phase_totals(homes, plan[slot])
    moved = 0
    for source in sorted(slots, key=lambda s: -fallback_kw(load[s])):
        if fallback_kw(load[source]) <= EPS:
            break
        candidates = sorted(np.flatnonzero(managed & (plan[source] - locked[source] > EPS)),
                            key=lambda i: (moves[i], i))
        for i in candidates:
            phase = homes.phase[i]
            window = [s for s in slots if s != source and s < homes.deadline[i]
                      and not (source > SECOND_OUTAGE > s)]
            for dest in sorted(window, key=lambda s: (price[s], s)):
                if fallback_kw(load[source]) <= EPS:
                    break
                charge = min(plan[source, i] - locked[source, i], homes.charger_kw[i] - plan[dest, i],
                             spare_without_extra_relief(load[dest], phase))
                if dest > source:
                    # Do not defer any baseline recovery before the household
                    # first reaches its protected floor.
                    before = (energy[i] + plan[start:source + 1, i].sum() * STEP * ETA)
                    reserve = homes.reserve[i] * homes.capacity[i]
                    charge = min(charge, max(0., (before - reserve) / (STEP * ETA)))
                    if source < SECOND_OUTAGE < dest:
                        before = energy[i] + plan[start:SECOND_OUTAGE, i].sum() * STEP * ETA
                        needed = reserve + homes.backup_load[i] * STEP / INV
                        charge = min(charge, max(0., (before - needed) / (STEP * ETA)))
                if charge <= EPS:
                    continue
                # Never credit a reduction on an unrelated overloaded branch.
                before_gap = fallback_kw(load[source])
                reduced = load[source].copy()
                reduced[phase] -= charge
                if fallback_kw(reduced) >= before_gap - EPS:
                    continue
                if load[dest].sum() + charge > max(load[source].sum(), load[dest].sum()) + EPS:
                    continue
                plan[source, i] -= charge
                plan[dest, i] += charge
                load[source, phase] -= charge
                load[dest, phase] += charge
                moved += 1
                moves[i] += charge * STEP
    return plan, moved


def run_window(homes, window, policy, shift, dispatch_counts, *, initial_energy=None,
               refine=None, capture_state=False, protect_duration=False):
    managed = homes.compatible & ~homes.opted_out & ~homes.critical
    starting_energy = homes.start if initial_energy is None else initial_energy
    energy, unserved1 = backup(homes, starting_energy, window.outage_hours)
    natural_draw = float((starting_energy - energy).sum())
    envelope = window.forecast + FORECAST_MARGIN_KW
    offered = np.zeros(len(energy))
    reason = 'Restore backup only, initial shortage left to the utility'
    if policy == 'guarded':
        offered, reason = guarded_request(homes, window, energy, managed, dispatch_counts, envelope)
    dispatch_counts += offered > EPS
    energy -= offered
    start_after_dispatch = energy.copy()
    device_debt = earliest_recovery(homes, start_after_dispatch)
    rate_limited = device_debt > EPS
    relief = float(offered.sum() * INV / STEP)
    recover = np.zeros((SLOTS, len(energy)))
    fallback = np.zeros(SLOTS)
    trajectories = []
    missed = np.zeros(len(energy), dtype=bool)
    deadline_debt = np.zeros(len(energy))
    second_outage_unserved = second_draw = 0.
    reserve_at_second_start = 0
    controls_withdrawn = 0
    moved = 0
    plan = np.zeros_like(recover)
    moves = np.zeros(len(energy))
    shifted = np.zeros(len(energy), dtype=bool)
    locked = np.zeros_like(plan)
    fixed_fallback = background_fallback = 0.
    activated = policy in ('charge_only', 'guarded')
    states = []
    for slot in range(SLOTS):
        automatic = default_charge(energy, homes.start, homes)
        active = managed & ~window.offline
        if window.abort_slot >= 0 and slot >= window.abort_slot:
            active = np.zeros_like(active)
        controls_withdrawn = max(controls_withdrawn, int((managed & ~active).sum()))
        charge = automatic.copy()
        if slot == SECOND_OUTAGE:
            reserve_at_second_start = int((energy + EPS < homes.reserve * homes.capacity).sum())
            after, second_outage_unserved = backup(homes, energy, STEP)
            second_draw = float((energy - after).sum())
            energy = after
            charge[:] = 0.
        elif policy == 'staggered':
            charge = stagger_plan(homes, energy, active, shift, slot, slot + 1)[slot]
        elif activated and active.any():
            forecast = envelope.copy()
            forecast[slot] = window.load[slot]
            if slot == 0:
                plan, locked = recovery_anchor(homes, energy, active, shift, slot, SLOTS, rate_limited,
                                               match_timer=protect_duration)
            if slot < homes.deadline.max():
                if not protect_duration:
                    plan, applied = reshape_recharge(homes, energy, plan, active, forecast,
                                                     window.price, slot, SLOTS, moves, locked)
                    moved += applied
                if refine is not None:
                    plan, applied = refine(homes, energy, plan, active, forecast,
                                           slot, moves, locked)
                    moved += applied
            charge[active] = np.minimum(plan[slot, active], automatic[active])
            shifted |= active & (moves > EPS)
        recover[slot] = charge
        energy += charge * STEP * ETA
        if capture_state:
            states.append(energy.copy())
        due = homes.deadline == slot + 1
        deadline_debt[due] = np.maximum(0., homes.start[due] - energy[due])
        missed |= due & (energy < homes.start - EPS)
        load = window.load[slot] + phase_totals(homes, charge)
        if slot != SECOND_OUTAGE:
            fallback[slot] = fallback_kw(load)
            background_fallback += fallback_kw(window.load[slot]) * STEP
            fixed_fallback += fallback_kw(window.load[slot] + phase_totals(homes, charge * ~active)) * STEP
        trajectories.append(dict(slot=slot + 1, outage=slot == SECOND_OUTAGE,
                                 phase_kw=load.tolist() if slot != SECOND_OUTAGE else [0.] * 6,
                                 transformer_kw=[float(load[list(bucket)].sum()) for bucket in BUCKETS]
                                 if slot != SECOND_OUTAGE else [0.] * len(BUCKETS),
                                 utility_fallback_kw=float(fallback[slot]),
                                 battery_debt_kwh=float(np.maximum(0., homes.start - energy).sum())))

    initial_gap = max(0., window.shortage_kw - relief)
    # Sample monthly positions across published slabs. Meter category and actual
    # consumption are unknown. Displaced grid energy is only deliberate discharge.
    bill_base = np.resize([45., 50., 125., 198., 395., 450.], len(energy))
    imports = recover.sum(axis=0) * STEP
    value = float(recover.sum(axis=1) @ window.price * STEP)
    return dict(
        decision=reason, initial_request_kw=window.shortage_kw, initial_relief_kw=relief,
        initial_residual_kw=initial_gap, fallback_kwh=float((initial_gap + fallback.sum()) * STEP),
        background_fallback_kwh=background_fallback,
        uncontrolled_fallback_kwh=fixed_fallback - background_fallback,
        overload_kwh=float(fallback.sum() * STEP), overload_minutes=int((fallback > EPS).sum() * 15),
        peak_kw=max(sum(row['phase_kw']) for row in trajectories),
        household_unserved_kwh=unserved1 + second_outage_unserved,
        second_outage_unserved_kwh=second_outage_unserved,
        missed_deadlines=int(missed.sum()), homes_below_reserve_before_second=reserve_at_second_start,
        device_limited_misses=int((missed & rate_limited).sum()),
        additional_misses=int((missed & ~rate_limited).sum()),
        deadline_debt_kwh=float(deadline_debt.sum()),
        device_limit_debt_kwh=float(device_debt.sum()),
        deadline_receipts=[dict(home=int(i) + 1, deadline_minutes=int(homes.deadline[i]) * 15,
                                charger_kw=float(homes.charger_kw[i]), shortfall_kwh=float(deadline_debt[i]),
                                minimum_shortfall_at_full_rate_kwh=float(device_debt[i]))
                           for i in np.flatnonzero(missed)],
        controlled_reserve_breaches=int(((offered > EPS) &
                                        (start_after_dispatch < homes.reserve * homes.capacity - EPS)).sum()),
        battery_draw_kwh=natural_draw + second_draw + float(offered.sum()),
        stored_kwh=float(imports.sum() * ETA), ending_debt_kwh=float((homes.start - energy).sum()),
        recovery_debt_kwh={str(hour): trajectories[hour * 4 - 1]['battery_debt_kwh'] for hour in (1, 2, 3)},
        restoration_purchase_rs=value, safe_charge_moves=moved,
        control_unavailable_homes=controls_withdrawn,
        shifted_homes=int(shifted.sum()),
        intervals=trajectories,
        grid_imports=imports, bill_base=bill_base, discharge=offered, charging=recover * STEP,
        **({'battery_states': np.asarray(states), 'ending_energy': energy,
            'initial_energy': starting_energy.copy(), 'initial_outage_unserved_kwh': unserved1,
            'after_initial_outage_energy': start_after_dispatch} if capture_state else {}),
    )


def settlement(result, reference):
    ref = reference['grid_imports'] - reference['discharge'] * INV
    trial = result['grid_imports'] - result['discharge'] * INV
    retail = energy_bill(result['bill_base'] + trial) - energy_bill(result['bill_base'] + ref)
    battery_wear = (result['discharge'] - reference['discharge']) * (23393 / (1.8 * .8 * 1000))
    charging_shift = np.abs(result['charging'] - reference['charging']).sum(axis=0) / 2
    wear = battery_wear + .25 * charging_shift
    cost = retail + wear
    make_whole = np.maximum(0., cost)
    return dict(added_bill_rs=float(retail.sum()), added_wear_rs=float(wear.sum()),
                household_make_whole_rs=float(make_whole.sum()),
                homes_with_added_cost=int((cost > EPS).sum()),
                worst_home_net_before_rs=float(-cost.max()),
                worst_home_net_after_rs=float((make_whole - cost).min()))


def tariff_screen(account, charge_delta, base_units):
    if account != 'odisha_lt_domestic':
        return None
    return float(energy_bill(np.array([base_units + charge_delta]))[0] - energy_bill(np.array([base_units]))[0])


def score(rows):
    return (sum(r['missed_deadlines'] for r in rows), sum(r['household_unserved_kwh'] for r in rows),
            sum(r['overload_kwh'] for r in rows), max(r['peak_kw'] for r in rows))


def trial_set(homes, sample, policy, shift):
    counts = np.zeros(len(homes.phase), dtype=int)
    rows = [run_window(homes, window, policy, shift, counts) for window in sample]
    active = homes.compatible & ~homes.opted_out & ~homes.critical
    selected = counts[active]
    gini = None if not selected.sum() else float(
        np.abs(selected[:, None] - selected).sum() / (2 * len(selected) * selected.sum()))
    return rows, dict(eligible_homes=int(active.sum()), opted_out=int(homes.opted_out.sum()),
                      participating_homes=int((counts > 0).sum()), max_dispatches=int(counts.max()),
                      dispatch_turn_gini=gini)


def comparable_result(rows, reference):
    receipt = [settlement(row, base) for row, base in zip(rows, reference)]
    delta = np.array([b['overload_kwh'] - r['overload_kwh'] for r, b in zip(rows, reference)])
    paired = delta[np.random.default_rng(484).integers(0, len(delta), (1200, len(delta)))].sum(axis=1)
    relief = np.array([r['initial_relief_kw'] if r['missed_deadlines'] <= b['missed_deadlines']
                       and r['second_outage_unserved_kwh'] <= b['second_outage_unserved_kwh'] + EPS
                       else 0. for r, b in zip(rows, reference)])
    return dict(
        mean_overload_kwh=float(np.mean([r['overload_kwh'] for r in rows])),
        mean_household_unserved_kwh=float(np.mean([r['household_unserved_kwh'] for r in rows])),
        peak_kw=max(r['peak_kw'] for r in rows),
        mean_initial_residual_kw=float(np.mean([r['initial_residual_kw'] for r in rows])),
        matched_fallback_kwh=sum(r['fallback_kwh'] for r in rows),
        initial_fallback_kwh=sum(r['initial_residual_kw'] * STEP for r in rows),
        background_fallback_kwh=sum(r['background_fallback_kwh'] for r in rows),
        uncontrolled_fallback_kwh=sum(r['uncontrolled_fallback_kwh'] for r in rows),
        total_missed_deadlines=sum(r['missed_deadlines'] for r in rows),
        device_limited_misses=sum(r['device_limited_misses'] for r in rows),
        additional_misses=sum(r['additional_misses'] for r in rows),
        deadline_debt_kwh=sum(r['deadline_debt_kwh'] for r in rows),
        reserve_breaches=sum(r['controlled_reserve_breaches'] for r in rows),
        qualifying_minimum_relief_kw=float(relief.min()),
        qualified_cost_per_kw_year=None,
        avoided_overload_kwh=float(delta.sum()),
        avoided_overload_kwh_replay_ci=[float(v) for v in np.quantile(paired, [.05, .95])],
        candidate_restoration_energy_value_rs=sum(b['restoration_purchase_rs'] - r['restoration_purchase_rs']
                                                  for r, b in zip(rows, reference)),
        incremental_retail_revenue_rs=sum(r['added_bill_rs'] for r in receipt),
        household_compensation_rs=sum(r['household_make_whole_rs'] for r in receipt),
        worst_home_net_after_rs=min(r['worst_home_net_after_rs'] for r in receipt),
    )


def forecast_stress(rows, reference):
    """Retain the original charger commands and stress extra unseen load."""
    checks = []
    for error in (0., .5, 1., 2.):
        outcomes = []
        adverse = []
        for alternative, base in zip(rows, reference):
            candidate_loss = baseline_loss = 0.
            minimum_avoided = 0.
            for trial_slot, base_slot in zip(alternative['intervals'], base['intervals']):
                if trial_slot['outage']:
                    continue
                candidate = np.asarray(trial_slot['phase_kw'])
                comparator = np.asarray(base_slot['phase_kw'])
                candidate_loss += fallback_kw(candidate + error) * STEP
                baseline_loss += fallback_kw(comparator + error) * STEP
                # Test opposite signed errors at the two transformers as well
                # as a common error. This finite corner screen is not a proof.
                alternatives = (np.r_[[a] * 3, [b] * 3]
                                for a in (-error, error) for b in (-error, error))
                minimum_avoided += min(fallback_kw(np.maximum(0, comparator + delta))
                                       - fallback_kw(np.maximum(0, candidate + delta))
                                       for delta in alternatives) * STEP
            outcomes.append(baseline_loss - candidate_loss)
            adverse.append(minimum_avoided)
        checks.append(dict(additional_kw_per_phase=error, avoided_overload_kwh=sum(outcomes),
                           windows_worse_than_staggered=sum(v < -EPS for v in outcomes),
                           adverse_corner_avoided_kwh=sum(adverse),
                           adverse_corner_windows_worse=sum(v < -EPS for v in adverse)))
    return checks


def congestion_benchmark(homes, shift):
    """New seeds, fixed equipment and identical disturbances. Only pulse duration changes."""
    sample = windows(homes, 24, 64000)
    results = {}
    for name, duration in [('pulse', SECOND_OUTAGE), ('sustained', SLOTS)]:
        increment = np.zeros((SLOTS, len(PHASE_LIMITS)))
        increment[:duration] = 4.
        stress = [replace(w, load=w.load + increment, forecast=w.forecast + increment)
                  for w in sample]
        base, smart = [trial_set(homes, stress, policy, shift)[0]
                       for policy in ('staggered', 'charge_only')]
        pairs = []
        for w, a, b in zip(stress, base, smart):
            # A screening signal, not a guarantee. The forecast margin is the
            # same as the scheduler's. Account for local limits and autonomous load.
            room = 0.
            for slot in range(SECOND_OUTAGE + 1, int(homes.deadline.max())):
                load = w.forecast[slot] + 1.8 + phase_totals(homes, a['charging'][slot] / STEP)
                if fallback_kw(load) <= EPS:
                    room += (FEEDER_LIMIT - load.sum()) * STEP
            saved = a['fallback_kwh'] - b['fallback_kwh']
            pairs.append(dict(profile=w.name, forecast_spare_kwh=max(0., float(room)),
                              staggered_kwh=a['fallback_kwh'], brownin_kwh=b['fallback_kwh'],
                              avoided_kwh=saved, reduction_pct=100 * saved / a['fallback_kwh'],
                              staggered_peak_kw=a['peak_kw'], brownin_peak_kw=b['peak_kw'],
                              staggered_misses=a['missed_deadlines'], brownin_misses=b['missed_deadlines'],
                              staggered_unserved_kwh=a['household_unserved_kwh'],
                              brownin_unserved_kwh=b['household_unserved_kwh']))
        results[name] = dict(
            windows=pairs, staggered=comparable_result(base, base), charge_only=comparable_result(smart, base),
            improved_windows=sum(p['avoided_kwh'] > EPS for p in pairs),
            material_windows=sum(p['reduction_pct'] >= 10 and p['avoided_kwh'] >= 1 for p in pairs),
            avoided_with_room_kwh=sum(p['avoided_kwh'] for p in pairs if p['forecast_spare_kwh'] > EPS),
            baseline_with_room_kwh=sum(p['staggered_kwh'] for p in pairs if p['forecast_spare_kwh'] > EPS),
            windows_with_room=sum(p['forecast_spare_kwh'] > EPS for p in pairs),
            improved_with_room=sum(p['forecast_spare_kwh'] > EPS and p['avoided_kwh'] > EPS for p in pairs),
            worse_windows=sum(p['avoided_kwh'] < -EPS for p in pairs),
            reduction_pct=100 * sum(p['avoided_kwh'] for p in pairs) / sum(p['staggered_kwh'] for p in pairs),
        )
    return dict(seed_start=64000, added_kw_per_phase=4, pulse_minutes=45,
                materiality='Illustrative screen: at least 10% and 1 kWh less total fallback in a window.',
                scope='Same eight charger upgrades, 24 new paired windows. Pulse ends at second outage. '
                      'Sustained load persists throughout recovery. No annual extrapolation.',
                **results)


@lru_cache(maxsize=1)
def build():
    train = windows(HOMES, 12, 7000)
    held = windows(HOMES, 24, 32000)
    shift = min(range(3), key=lambda offset: score(trial_set(HOMES, train, 'staggered', offset)[0]))
    trials = {policy: trial_set(HOMES, held, policy, shift) for policy in POLICIES}
    reference = trials['staggered'][0]
    results = {policy: comparable_result(rows, reference) | fairness
               for policy, (rows, fairness) in trials.items()}
    cases = []
    for i, window in enumerate(held):
        rows = {}
        for policy, (episodes, _) in trials.items():
            row = episodes[i]
            rows[policy] = {key: value for key, value in row.items()
                            if key not in ('charging', 'bill_base', 'grid_imports', 'discharge')}
            rows[policy]['settlement'] = settlement(row, reference[i])
        cases.append(dict(id=i + 1, profile=window.name, phase=int(window.target_phase),
                          operator_abort_slot=window.abort_slot, offline_homes=int(window.offline.sum()),
                          policies=rows))
    mcp = held[0].price.copy()
    mcp[:4] = [10., 6.40043, 5.10047, 4.50063]
    dated = replace(held[0], price=mcp)
    dated_rows = {policy: run_window(HOMES, dated, policy, shift, np.zeros(len(HOMES.phase)))
                  for policy in ('staggered', 'charge_only')}
    required_rates = minimum_charger_rates(HOMES, held)
    upgraded = replace(HOMES, charger_kw=required_rates)
    upgraded_mask = required_rates > HOMES.charger_kw + EPS
    upgrade_rows = {policy: trial_set(upgraded, held, policy, shift)[0]
                    for policy in ('staggered', 'charge_only')}
    upgrade_summary = {policy: comparable_result(rows, upgrade_rows['staggered'])
                       for policy, rows in upgrade_rows.items()}
    # Extreme rerating is an engineering screening threshold, not an ROI input.
    # Ask how much eligible capital would need a documented one- or two-year delay.
    from scenarios.division_business import DISCOUNT_RATE, RENEWAL_YEARS, contract
    annuity = sum((1 + DISCOUNT_RATE) ** -(year + .5) for year in range(1, RENEWAL_YEARS + 1))
    required_pv = contract()['buyer']['minimum_verified_gross_value_for_term'] * annuity
    return dict(
        version='portfolio-recovery-v3', source_fingerprint=source_fingerprint(), sources=SOURCES,
        scope='Synthetic topology and fixed cohort. Profile anchors from published measurement aggregates.',
        evidence={'compatible_sites_verified': None, 'annual_utility_value_rs': None,
                  'approved_award_rs': None, 'quoted_costs': False},
        settings=dict(total_homes=len(HOMES.phase), train_windows=len(train), held_out_windows=len(held),
                      feeder_limit_kw=FEEDER_LIMIT, transformer_limits_kw=DT_LIMITS.tolist(),
                      phase_limits_kw=PHASE_LIMITS.tolist(), schedule_offset=shift,
                      price_scope='No price-based annual extrapolation', minutes=15,
                      recovery_window_hours=SLOTS * STEP, deadlines_minutes=[75, 105, 135]),
        policies=results, cases=cases, forecast_error_sensitivity=forecast_stress(trials['charge_only'][0], reference),
        congestion_benchmark=congestion_benchmark(upgraded, shift),
        recovery_upgrade=dict(
            scope='Retrospective charger sizing for these 24 windows. Higher supported charge rates assumed '
                  'for both policies, with original deadlines, backup loads, cohort and network limits. '
                  'Residual overload needs independent utility relief. No equipment upgrade or relief verified.',
            affected_devices=int(upgraded_mask.sum()),
            minimum_rates_kw=[dict(home=int(i) + 1, existing_kw=float(HOMES.charger_kw[i]),
                                   modeled_minimum_kw=float(required_rates[i]))
                              for i in np.flatnonzero(upgraded_mask)],
            policies=upgrade_summary),
        deferral_screen=dict(
            scope='No deferral credited. Hypothetical single project due immediately, with equal service and zero other value.',
            required_value_pv_rs=required_pv,
            total_capital_required_rs={str(year): required_pv / (1 - (1 + DISCOUNT_RATE) ** -year)
                                       for year in (1, 2)},
            proposed_utility_unit_cost_examples_rs={'63_kva': 9000000 / 20, '100_kva': 10200000 / 18,
                                                    '250_kva': 38800000 / 18}),
        dated_price_sensitivity=dict(date='2026-12-29', start_ist='09:00',
                                     scope='Four dated DAM blocks replace only the first four price slots. '
                                           'No annual benefit or utility-specific marginal price.',
                                     blocks_rs_kwh=dated.price[:4].tolist(),
                                     first_hour_charge_cost_rs={
                                         policy: float(row['charging'][:4].sum(axis=1) @ dated.price[:4])
                                         for policy, row in dated_rows.items()}),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    report = json.dumps(build(), indent=2, allow_nan=False) + '\n'
    if args.verify:
        if args.path.read_text(encoding='utf-8') != report:
            raise SystemExit('Portfolio evidence differs')
        print('Portfolio evidence reproduced')
        return
    args.path.parent.mkdir(parents=True, exist_ok=True)
    args.path.write_text(report, encoding='utf-8')


if __name__ == '__main__':
    main()
