import pytest

from scenarios.congestion_business import build as replay
from scenarios.ht_vi_bill_screen import build, monthly_demands


def test_measured_peak_ratchet_expiry_and_contract_floor():
    assert monthly_demands([100] * 12, 180, [0] * 10 + [200]) == [150] * 11 + [135]
    assert monthly_demands([300, 20], 200, [0] * 11) == [300, 200]


def test_matched_year_preserves_no_go_after_tariff_and_unrelated_peaks():
    result = build(replay())
    cases = {row['case']: row for row in result['cases']}
    base = cases['reference']
    assert base['demand_savings_rs'] == pytest.approx(9133.38, abs=.01)
    assert base['fee_ceiling_rs'] == pytest.approx(8220.04, abs=.01)
    assert len(base['policies']['staggered']) == 12
    assert cases['unrelated_peak']['demand_savings_rs'] == pytest.approx(113.41, abs=.01)
    assert not any(c['recurring_fee_feasible'] for c in cases.values())
