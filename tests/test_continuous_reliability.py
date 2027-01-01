from dataclasses import replace

import numpy as np
import pytest

from scenarios.continuous_recovery import improve_current_slot, pull_into_measured_headroom, relief_budget
from scenarios.continuous_reliability import charger_feasibility, chain_fixture, load_baseline, replay_chain
from scenarios.portfolio import ETA, HOMES, INV, STEP, backup, fallback_kw
from scenarios.portfolio_inputs import SECOND_OUTAGE, SLOTS, windows


def test_relief_budget_accounts_for_the_binding_network_constraint():
    load = np.array([6., 8., 6., 7., 8., 16.])
    allowed = fallback_kw(load)
    extra = relief_budget(load, 0, allowed)
    assert extra > 0
    load[0] += extra
    assert fallback_kw(load) == pytest.approx(allowed)
    load[0] += .001
    assert fallback_kw(load) > allowed


def test_refinement_protects_deadline_and_backup_margin():
    # Choose a household with an original deadline after the interruption.
    home = 0
    phase = HOMES.phase[home]
    deadline = HOMES.deadline[home]
    forecast = np.zeros((SLOTS, 6))
    forecast[:SECOND_OUTAGE, phase] = 10.
    plan = np.zeros((SLOTS, len(HOMES.phase)))
    plan[0, home] = .2
    active = np.zeros(len(HOMES.phase), dtype=bool)
    active[home] = True
    reserve = HOMES.capacity[home] * HOMES.reserve[home]
    energy = HOMES.start.copy()
    energy[home] = reserve + HOMES.backup_load[home] * STEP / INV
    shifted, moved = improve_current_slot(HOMES, energy, plan, active, forecast, 0,
                                          np.zeros(len(energy)), np.zeros_like(plan))
    assert moved == 1
    assert shifted[0, home] == 0
    assert not shifted[deadline:, home].any()
    assert not shifted[SECOND_OUTAGE].any()
    assert shifted[:, home].sum() == pytest.approx(.2)
    energy[home] = reserve + HOMES.backup_load[home] * STEP / INV - .2 * STEP * ETA
    protected, moved = improve_current_slot(HOMES, energy, plan, active, forecast, 0,
                                            np.zeros(len(energy)), np.zeros_like(plan))
    assert not moved
    assert (protected == plan).all()


def test_repeat_outage_uses_carried_charge_and_preserves_unserved_energy():
    b = load_baseline()
    one = windows(HOMES, 1, b['continuous']['train_seed_start'])[0]
    # Force substantial debt so both carryover and household energy loss are observable.
    homes = replace(HOMES, charger_kw=HOMES.charger_kw * .02)
    one = replace(one, outage_hours=3.)
    row = replay_chain(homes, [one, one], 'brownin_candidate', b['tuned_stagger_offset'], trace=True)
    first, second = row['episodes']
    assert first['ending_debt_kwh'] > 0
    assert second['starting_battery_kwh'] == first['battery_by_slot_kwh'][-1]
    state, lost = backup(homes, np.array(second['starting_battery_kwh']), one.outage_hours)
    assert second['after_initial_outage_kwh'] == pytest.approx(state)
    assert second['initial_outage_unserved_kwh'] == pytest.approx(lost)
    assert lost > 0


def test_replay_is_deterministic_and_compares_the_same_low_control_fixture():
    b = load_baseline()
    homes, mode, episodes = chain_fixture(HOMES, 1, b['continuous']['train_seed_start'] + 3, b['continuous'])
    assert mode == 'low-control'
    assert homes.compatible.sum() < HOMES.compatible.sum()
    shift = b['tuned_stagger_offset']
    stagger = replay_chain(homes, episodes, 'staggered', shift)
    candidate = replay_chain(homes, episodes, 'brownin_candidate', shift)
    assert candidate == replay_chain(homes, episodes, 'brownin_candidate', shift)
    assert candidate['initial_fallback_kwh'] == pytest.approx(stagger['initial_fallback_kwh'])
    assert candidate['fallback_kwh'] <= stagger['fallback_kwh'] + 1e-7
    assert candidate['missed_deadlines'] <= stagger['missed_deadlines']
    assert candidate['household_unserved_kwh'] == pytest.approx(stagger['household_unserved_kwh'])


def test_duration_guard_preserves_the_tuned_timer_when_only_admission_is_uncertain():
    baseline = load_baseline()
    seed = baseline['continuous']['train_seed_start']
    homes, _, episodes = chain_fixture(HOMES, 0, seed, baseline['continuous'])
    shift = baseline['tuned_stagger_offset']
    timer = replay_chain(homes, episodes, 'staggered', shift)
    guard = replay_chain(homes, episodes, 'duration_guard', shift)
    for metric in ('overload_minutes', 'fallback_kwh', 'missed_deadlines', 'deadline_debt_kwh',
                   'household_unserved_kwh', 'homes_below_reserve_before_second'):
        assert guard[metric] <= timer[metric] + 1e-7


def test_guard_advances_timer_energy_into_measured_headroom():
    home = 0
    phase = HOMES.phase[home]
    plan = np.zeros((SLOTS, len(HOMES.phase)))
    plan[1, home] = .2
    plan[SECOND_OUTAGE + 1, home] = .2
    forecast = np.zeros((SLOTS, 6))
    forecast[1:, phase] = 15.
    active = np.zeros(len(HOMES.phase), dtype=bool)
    active[home] = True
    energy = HOMES.start.copy()
    energy[home] -= .4 * STEP * ETA
    shifted, moved = pull_into_measured_headroom(
        HOMES, energy, plan, active, forecast, 0, np.zeros(len(energy)), plan.copy())
    assert moved == 1
    assert shifted[0, home] == pytest.approx(.2)
    assert shifted[1, home] == 0
    assert shifted[SECOND_OUTAGE + 1, home] == plan[SECOND_OUTAGE + 1, home]
    assert shifted[:, home].sum() == pytest.approx(plan[:, home].sum())


def test_device_bound_accounts_for_debt_carried_across_outages():
    episode = replace(windows(HOMES, 1, 42)[0], outage_hours=3.)
    homes = replace(HOMES, charger_kw=HOMES.charger_kw * .02)
    one, _ = charger_feasibility(homes, [episode])
    repeated, required = charger_feasibility(homes, [episode, episode])
    assert repeated.sum() >= 2 * one.sum() > 0
    assert (required[repeated > 0] > homes.charger_kw[repeated > 0]).all()
    assert repeated.sum() == replay_chain(homes, [episode, episode], 'ordinary', 2)['missed_deadlines']
