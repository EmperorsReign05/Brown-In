"""Conservative charge transfers for the continuous reliability experiment."""

import numpy as np

from scenarios.portfolio import EPS, ETA, INV, STEP, fallback_kw, headroom, phase_totals
from scenarios.portfolio_inputs import BUCKETS, DT_LIMITS, FEEDER_LIMIT, PHASE_LIMITS, SECOND_OUTAGE, SLOTS


def relief_budget(load, phase, allowed_relief):
    """Extra kW allowed without increasing independent relief.

    Clamp against every nested constraint, including relief already needed on
    sibling phases. A binding constraint elsewhere can leave usable room here.
    """
    branch = phase // 3
    sibling = 1 - branch
    local_ids, other_ids = list(BUCKETS[branch]), list(BUCKETS[sibling])
    gaps = np.maximum(0., load - PHASE_LIMITS)
    other_need = max(gaps[other_ids].sum(), load[other_ids].sum() - DT_LIMITS[sibling])
    local_budget = allowed_relief - other_need
    return max(0., min(
        local_budget - gaps[local_ids].sum() + max(0., PHASE_LIMITS[phase] - load[phase]),
        DT_LIMITS[branch] + local_budget - load[local_ids].sum(),
        FEEDER_LIMIT + allowed_relief - load.sum(),
    ))


def improve_current_slot(homes, energy, plan, active, forecast, slot, moves, locked):
    """Use measured simulated load now and the upper envelope for future slots.

    Move only scheduled, unlocked energy. Preserve the source reserve and the
    reserve plus backup draw before the known interruption. The receiving slot
    cannot add to its expected relief requirement or the pair's peak.
    """
    if slot == SECOND_OUTAGE:
        return plan, 0
    loads = np.array([row + phase_totals(homes, charge) for row, charge in zip(forecast, plan)])
    source = loads[slot]
    if fallback_kw(source) <= EPS:
        return plan, 0
    result = plan.copy()
    shifted = 0
    reserve = homes.capacity * homes.reserve
    order = sorted(np.flatnonzero(active & (plan[slot] > locked[slot] + EPS)),
                   key=lambda i: (moves[i], -homes.deadline[i], i))
    for home in order:
        phase = homes.phase[home]
        options = [s for s in range(slot + 1, int(homes.deadline[home])) if s != SECOND_OUTAGE]
        options.sort(key=lambda s: (fallback_kw(loads[s]), loads[s].sum(), s))
        for dest in options:
            available = result[slot, home] - locked[slot, home]
            if available <= EPS:
                break
            safe_to_defer = max(0., (energy[home] + result[slot, home] * STEP * ETA
                                     - reserve[home]) / (STEP * ETA))
            if slot < SECOND_OUTAGE < dest:
                before = energy[home] + result[slot:SECOND_OUTAGE, home].sum() * STEP * ETA
                minimum = reserve[home] + homes.backup_load[home] * STEP / INV
                safe_to_defer = min(safe_to_defer, max(0., (before - minimum) / (STEP * ETA)))
            receiving = loads[dest]
            allowed = fallback_kw(receiving)
            charge = min(
                available, safe_to_defer, homes.charger_kw[home] - result[dest, home],
                relief_budget(receiving, phase, allowed),
                max(0., source.sum() - receiving.sum()),
            )
            if charge <= EPS:
                continue
            reduced = source.copy()
            reduced[phase] -= charge
            if fallback_kw(source) - fallback_kw(reduced) <= EPS:
                continue
            result[slot, home] -= charge
            result[dest, home] += charge
            source[phase] -= charge
            receiving[phase] += charge
            moves[home] += charge * STEP
            shifted += 1
    return result, shifted


def pull_into_measured_headroom(homes, energy, plan, active, forecast, slot, moves, _locked):
    """Advance timer energy within the same uninterrupted segment."""
    result = plan.copy()
    receiving = forecast[slot] + phase_totals(homes, plan[slot])
    allowed = fallback_kw(receiving)
    moved = 0
    end = SECOND_OUTAGE if slot < SECOND_OUTAGE else SLOTS
    for source in range(slot + 1, end):
        load = forecast[source] + phase_totals(homes, result[source])
        if fallback_kw(load) <= EPS:
            continue
        order = sorted(np.flatnonzero(active & (result[source] > EPS)),
                       key=lambda i: (moves[i], homes.deadline[i], i))
        for i in order:
            phase = homes.phase[i]
            room = headroom(receiving, phase) if allowed <= EPS else relief_budget(receiving, phase, allowed)
            charge = min(room, result[source, i],
                         homes.charger_kw[i] - result[slot, i],
                         (homes.start[i] - energy[i]) / (STEP * ETA) - result[slot, i])
            if charge <= EPS:
                continue
            reduced = load.copy()
            reduced[phase] -= charge
            if fallback_kw(reduced) >= fallback_kw(load) - EPS:
                continue
            result[source, i] -= charge
            result[slot, i] += charge
            receiving[phase] += charge
            load = reduced
            moves[i] += charge * STEP
            moved += 1
    return result, moved
