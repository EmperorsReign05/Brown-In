import pytest

from api.division_screen import DivisionInputs, screen
from scenarios.division_business import contract


def test_empty_evidence_never_approves_procurement_even_with_optimistic_inputs():
    result = screen(DivisionInputs(assumed_annual_gross=9_000_000, other_pilot_cost=1_000_000))
    assert result['annual_verified_value_rs'] is None
    assert result['existing_grant_award_rs'] == 0
    assert result['decision'] == 'Procurement not qualified'
    assert result['scenarios']['max_rate']['buyer']['term_pricing_passes']
    assert not result['quoted_costs']


def test_additional_costs_impact_price_and_remain_outside_eligibility():
    base = contract()
    itemized = contract(other_pilot_cost=100_000, other_annual_cost=50_000)
    assert itemized['pilot']['funding'] == base['pilot']['funding']
    assert itemized['vendor'] == base['vendor']
    assert itemized['buyer']['annual_cost'] - base['buyer']['annual_cost'] == 50_000
    assert itemized['resources']['pilot_nonenergy_cost'] - base['resources']['pilot_nonenergy_cost'] == 100_000
    assert itemized['buyer']['minimum_verified_gross_value_for_term'] > base['buyer'][
        'minimum_verified_gross_value_for_term']


def test_api_can_calculate_read_only_and_cannot_claim_a_verified_award(client, monkeypatch):
    monkeypatch.setenv('BROWNIN_PUBLIC_READ_ONLY', '1')
    expected = contract(award_limit=0, assumed_annual_gross=2_250_000)
    route = '/evidence/division-business'
    default = client.get(route).json()['scenarios']
    assert default['no_grant'] == expected
    assert not default['no_grant']['buyer']['term_pricing_passes']
    assert default['max_rate']['buyer']['term_pricing_passes']
    assert default['max_rate']['buyer']['annual_full_term_fee_ceiling'] == pytest.approx(1_150_828, abs=2)
    zero_value = screen(DivisionInputs(assumed_annual_gross=0))['scenarios']['no_grant']['buyer']
    assert zero_value['annual_full_term_fee_ceiling'] < 0
    assert not zero_value['term_pricing_passes']
    result = client.post(route, json={'preset': 'higher_cost', 'sites': 50, 'grant_month': 9}).json()
    assert result['scenarios']['no_grant']['pilot']['funding']['grant'] == 0
    assert result['scenarios']['partial']['pilot']['funding']['grant'] == pytest.approx(1_000_000)
    assert client.post(route, json={'assumed_annual_gross': 'NaN'}).status_code == 422
    assert client.post(route, json={'approved_grant': True}).status_code == 422
    assert client.post(route, json={'sites': 0}).status_code == 422
    assert client.post('/events', json={}).status_code == 403
