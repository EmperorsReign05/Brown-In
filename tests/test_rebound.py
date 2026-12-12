import pytest
from rebound import reconnection_curve

def test_staggered_peak():
    r=reconnection_curve([.2]*40)
    assert r['staggered_rebound_peak_kw']<r['unstaggered_rebound_peak_kw']
    assert sum(p['staggered_rebound_kw'] for p in r['curve'])==pytest.approx(sum(p['unstaggered_rebound_kw'] for p in r['curve']))

def test_empty_rebound():
    assert reconnection_curve([])['staggered_rebound_peak_kw']==0

def test_charging_policies_conserve_energy_and_respect_headroom():
    from rebound import compare_charging
    homes = [{'kwh': 0.85, 'backed_kw': 1.0}] * 4
    result = compare_charging(homes, [10, 10, 9, 9], 10)
    assert result['battery_debt_kwh'] == pytest.approx(4)
    for metrics in result['policies'].values():
        assert metrics['grid_kwh'] * .9 + metrics['remaining_kwh'] == pytest.approx(4)
    policies = result['policies']
    assert policies['immediate']['grid_kwh'] == pytest.approx(4)
    assert policies['staggered']['grid_kwh'] == pytest.approx(2.5)
    assert policies['feeder_aware']['grid_kwh'] == pytest.approx(.5)
    assert policies['feeder_aware']['overload_minutes'] == 0
    assert policies['immediate']['overload_minutes'] == 60
