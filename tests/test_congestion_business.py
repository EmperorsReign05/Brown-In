import numpy as np
import pytest

from scenarios.congestion_business import ETA, INV, LIMIT, POLICIES, STEP, build, trial


def test_matched_replay_energy_deadline_and_fallback():
    report = build()
    for case in report['enrollment_cases'].values():
        for ordinary, staggered, optimized, guarded in zip(*(case['policies'][p] for p in POLICIES)):
            for result in (ordinary, staggered, optimized, guarded):
                assert result['unserved_backup_kwh'] == ordinary['unserved_backup_kwh']
                assert result['restored_kwh'] == pytest.approx(result['depletion_kwh'])
                assert result['grid_kwh'] * ETA == pytest.approx(result['depletion_kwh'])
                assert result['missed'] == result['reserve_breaches'] == 0
                assert result['worst_home_net_after_payment'] >= -1e-8
                assert all(q['base_kw'] + q['grid_kw'] - q['fallback_kw'] <= LIMIT + 1e-8
                           for q in result['intervals'])
            assert optimized['grid_kwh'] == pytest.approx(ordinary['grid_kwh'])
            assert optimized['initial_gap_kw'] == ordinary['initial_gap_kw']
            assert optimized['recovery_overload_kwh'] <= staggered['recovery_overload_kwh'] + 1e-8
            assert guarded['initial_gap_kw'] == pytest.approx(
                ordinary['initial_gap_kw'] - guarded['deliberate_battery_kwh'] * INV / STEP)
            if guarded['offered']:
                assert guarded['recovery_peak_kw'] <= LIMIT + 1e-8
    assert not any(o['feasible'] for o in report['enrollment_cases']['0.0']['contracts'])


def test_hotspot_dated_prices_and_fee_screen():
    case = build()
    assert case['dated_price_sensitivity']['policies']['ordinary']['intervals'][1]['price_rs_kwh'] == 6.40043
    contracts = case['enrollment_cases']['0.25']['contracts']
    reference = next(o for o in contracts if o['sites'] == 4 and o['fallback_rate'] == 100
                     and o['baseline'] == 'staggered' and o['setup'] == 25000)
    assert reference['buyer_fee_ceiling'] < reference['aggregator_fee_floor']
    assert reference['minimum_fallback_rs_kwh'] == pytest.approx(843.94, abs=.01)
    assert reference['contract_revenue'] is None
    assert not trial(42, .25, np.full(4, 169.), np.full(4, 5.), 'guarded_discharge')['offered']
