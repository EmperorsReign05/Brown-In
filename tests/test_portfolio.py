from dataclasses import replace

import numpy as np
import pytest

from scenarios.portfolio import (
    EPS, HOMES, INV, STEP, backup, earliest_recovery, fallback_kw, guarded_request, reshape_recharge, run_window,
    spare_without_extra_relief, tariff_screen,
)
from scenarios.portfolio_inputs import SECOND_OUTAGE, SLOTS, windows


def test_local_gaps_are_not_reused_in_the_feeder_fallback_ledger():
    assert fallback_kw(np.array([11., 5., 5., 4., 5., 5.])) == 3.
    assert fallback_kw(np.array([11., 8., 8., 10., 8., 8.])) == 8.
    assert fallback_kw(np.array([8., 9., 7., 10., 8., 6.])) == 3.


def test_room_on_an_independent_branch_does_not_increase_required_relief():
    load = np.array([11., 5., 5., 8., 7., 7.])
    assert spare_without_extra_relief(load, 0) == 0
    assert spare_without_extra_relief(load, 3) == 2
    updated = load.copy()
    updated[3] += 2
    assert fallback_kw(updated) == fallback_kw(load)
    assert spare_without_extra_relief(updated, 4) == 0


def test_portfolio_replay_and_matched_service(client):
    report = client.get('/evidence/portfolio').json()
    assert len(report['cases']) == 24
    assert len(report['source_fingerprint']) == 64
    assert report['settings']['train_windows'] == 12
    assert report['evidence']['annual_utility_value_rs'] is None
    assert all(summary['eligible_homes'] == report['policies']['staggered']['eligible_homes']
               for summary in report['policies'].values())
    for event in report['cases']:
        base, smart = (event['policies'][key] for key in ('staggered', 'charge_only'))
        assert smart['missed_deadlines'] <= base['missed_deadlines']
        assert smart['fallback_kwh'] <= base['fallback_kwh'] + EPS
        assert smart['peak_kw'] <= base['peak_kw'] + EPS
        assert smart['homes_below_reserve_before_second'] <= base['homes_below_reserve_before_second']
        assert smart['second_outage_unserved_kwh'] <= base['second_outage_unserved_kwh'] + EPS
        assert event['policies']['guarded']['controlled_reserve_breaches'] == 0
        for row in event['policies'].values():
            assert row['stored_kwh'] + row['ending_debt_kwh'] == pytest.approx(row['battery_draw_kwh'])
            assert row['intervals'][SECOND_OUTAGE]['transformer_kw'] == [0., 0.]
    assert report['policies']['guarded']['qualifying_minimum_relief_kw'] == 0
    assert report['policies']['guarded']['qualified_cost_per_kw_year'] is None
    assert any(event['policies']['charge_only']['safe_charge_moves'] > 0 for event in report['cases'])
    assert report['forecast_error_sensitivity'][0]['avoided_overload_kwh'] == pytest.approx(
        report['policies']['charge_only']['avoided_overload_kwh'])
    assert client.get('/evidence/portfolio').json() == report


def test_deadline_losses_are_device_limited_and_upgrade_still_needs_utility_relief(client):
    report = client.get('/evidence/portfolio').json()
    actual = report['policies']['charge_only']
    assert actual['device_limited_misses'] == actual['total_missed_deadlines'] == 112
    assert actual['additional_misses'] == 0
    assert actual['deadline_debt_kwh'] == pytest.approx(5.3774462165)
    receipts = [receipt for case in report['cases']
                for receipt in case['policies']['charge_only']['deadline_receipts']]
    assert {receipt['deadline_minutes'] for receipt in receipts} == {75}
    assert len({receipt['home'] for receipt in receipts}) == 8
    for receipt in receipts:
        assert receipt['shortfall_kwh'] == pytest.approx(receipt['minimum_shortfall_at_full_rate_kwh'])
    upgrade = report['recovery_upgrade']['policies']
    assert upgrade['staggered']['total_missed_deadlines'] == upgrade['charge_only']['total_missed_deadlines'] == 0
    assert upgrade['charge_only']['matched_fallback_kwh'] > 0
    assert upgrade['charge_only']['matched_fallback_kwh'] < upgrade['staggered']['matched_fallback_kwh']
    assert upgrade['charge_only']['matched_fallback_kwh'] < 850.43
    assert upgrade['charge_only']['avoided_overload_kwh'] == pytest.approx(31.50746747)


def test_high_congestion_needs_later_headroom_for_a_material_gain(client):
    benchmark = client.get('/evidence/portfolio').json()['congestion_benchmark']
    pulse = benchmark['pulse']
    assert pulse['windows_with_room'] == pulse['improved_with_room'] == 8
    assert pulse['material_windows'] == 7
    assert pulse['charge_only']['avoided_overload_kwh'] == pytest.approx(35.14327241)
    assert benchmark['sustained']['improved_windows'] == 0
    for case in (pulse, benchmark['sustained']):
        assert len(case['windows']) == 24
        assert not case['worse_windows']
        for row in case['windows']:
            assert row['brownin_misses'] == row['staggered_misses'] == 0
            assert row['brownin_unserved_kwh'] == pytest.approx(row['staggered_unserved_kwh'])
            assert row['brownin_peak_kw'] <= row['staggered_peak_kw'] + EPS


def test_moving_charge_across_outage_preserves_second_backup_and_deadline():
    plan = np.zeros((SLOTS, len(HOMES.phase)))
    plan[0, 0] = .2
    forecast = np.zeros((SLOTS, 6))
    forecast[:SECOND_OUTAGE, 0] = 8
    enabled = np.zeros(len(HOMES.phase), dtype=bool)
    enabled[0] = True
    energy = HOMES.start.copy()
    energy[0] = HOMES.reserve[0] * HOMES.capacity[0] + HOMES.backup_load[0] * STEP / INV
    shifted, _ = reshape_recharge(HOMES, energy, plan, enabled, forecast, np.arange(SLOTS), 0,
                                  SLOTS, np.zeros(len(energy)))
    assert shifted[SECOND_OUTAGE + 1, 0] == pytest.approx(.2)
    assert shifted[SECOND_OUTAGE].sum() == 0
    assert not shifted[HOMES.deadline[0]:].any()
    energy[0] -= .2
    protected, _ = reshape_recharge(HOMES, energy, plan, enabled, forecast, np.arange(SLOTS), 0,
                                    SLOTS, np.zeros(len(energy)))
    assert protected[0, 0] == pytest.approx(.2)


def test_guard_approves_small_feasible_request_and_refuses_faulted_or_impossible_case():
    window = windows(HOMES, 1, 2500)[0]
    homes = replace(HOMES, compatible=np.ones(len(HOMES.phase), dtype=bool),
                    opted_out=np.zeros(len(HOMES.phase), dtype=bool),
                    critical=np.zeros(len(HOMES.phase), dtype=bool))
    window = replace(window, load=np.zeros_like(window.load), forecast=np.zeros_like(window.load),
                     shortage_kw=.15, offline=np.zeros(len(homes.phase), dtype=bool))
    eligible = homes.compatible
    energy = homes.start.copy()
    turns = np.zeros(len(energy))
    offer, reason = guarded_request(homes, window, energy, eligible, turns, window.forecast)
    assert reason.startswith('Approved')
    assert offer.sum() * INV / STEP == pytest.approx(.15)
    assert not offer[homes.phase != window.target_phase].any()
    for rejected in (replace(window, abort_slot=0), replace(window, shortage_kw=100.),
                     replace(window, offline=np.ones(len(homes.phase), dtype=bool))):
        offer, decision = guarded_request(homes, rejected, energy, eligible, turns, rejected.forecast)
        assert not offer.any()
        assert not decision.startswith('Approved')


def test_shape_preserves_each_home_deadline_energy_and_obeys_local_limits():
    plan = np.zeros((SLOTS, len(HOMES.phase)))
    plan[0, 0] = .2
    forecast = np.zeros((SLOTS, 6))
    forecast[0, 0] = 8
    enabled = np.zeros(len(HOMES.phase), dtype=bool)
    enabled[0] = True
    changed, moves = reshape_recharge(HOMES, HOMES.start, plan, enabled, forecast, np.arange(SLOTS), 0, 3,
                                      np.zeros(len(HOMES.phase)))
    assert moves == 1
    assert changed[0, 0] == 0.
    assert changed[1, 0] == .2
    assert changed[:3].sum(axis=0) == pytest.approx(plan[:3].sum(axis=0))
    assert not changed[3:].any()
    below_floor = np.zeros(len(HOMES.phase))
    unchanged, moves = reshape_recharge(HOMES, below_floor, plan, enabled, forecast,
                                        np.arange(SLOTS), 0, 3, np.zeros(len(HOMES.phase)))
    assert moves == 0
    assert (unchanged == plan).all()


def test_abort_suspends_managed_charging_and_no_compatible_homes_means_no_action():
    window = replace(windows(HOMES, 1, 3500)[0], abort_slot=0)
    counts = np.zeros(len(HOMES.phase))
    step = run_window(HOMES, window, 'charge_only', 0, counts)
    ordinary = run_window(HOMES, window, 'ordinary', 0, counts)
    assert step['safe_charge_moves'] == 0
    assert step['overload_kwh'] == ordinary['overload_kwh']
    unavailable = replace(HOMES, compatible=np.zeros(len(HOMES.phase), dtype=bool))
    no_go = run_window(unavailable, replace(window, abort_slot=-1), 'guarded', 0, counts)
    assert no_go['initial_relief_kw'] == 0
    assert no_go['initial_residual_kw'] == window.shortage_kw


def test_full_rate_bound_accounts_for_original_deadline_and_second_outage():
    energy, _ = backup(HOMES, HOMES.start, 1.)
    shortfall = earliest_recovery(HOMES, energy)
    assert np.all(shortfall[HOMES.deadline > 5] <= EPS)
    assert np.count_nonzero(shortfall > EPS) == 8
    hypothetical = replace(HOMES, charger_kw=np.full(len(HOMES.phase), .5))
    assert not np.any(earliest_recovery(hypothetical, energy) > EPS)


def test_utility_tariff_only_applies_to_matching_account_and_crosses_slabs():
    assert tariff_screen('odisha_lt_domestic', 2., 49.) == pytest.approx(2.90 + 4.70)
    assert tariff_screen('odisha_lt_domestic', -2., 201.) == pytest.approx(-(5.70 + 4.70))
    assert tariff_screen('msedcl_ht_vi', 2., 49.) is None
