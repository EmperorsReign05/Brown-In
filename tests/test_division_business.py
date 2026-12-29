import pytest

from scenarios.division_business import GRANT_CAP_RS, contract, funding, household_ledger, society_bound


def test_amended_cap_overhead_and_payment_split():
    grant = funding(100_000_000, 2_000_000, GRANT_CAP_RS)
    assert grant['grant'] == 50_000_000
    assert grant['eligible_overhead'] == 1_500_000
    assert grant['sanction'] == grant['milestone']
    assert grant['sanction'] + grant['milestone'] + grant['completion'] == pytest.approx(grant['grant'])
    assert funding(500000, 50000, GRANT_CAP_RS)['grant'] == 324000
    assert funding(0, 50000, GRANT_CAP_RS)['grant'] == 0


def test_grant_is_a_cash_transfer_and_cannot_subsidize_renewal():
    with_grant = contract()
    without_grant = contract(award_limit=0)
    pilot = with_grant['pilot']
    assert pilot['gross_cost'] - pilot['funding']['eligible_cost'] == 177_500
    assert pilot['gross_cost'] - pilot['funding']['grant'] - pilot['approved_in_kind'] == pilot['net_cash_cost']
    assert with_grant['resources'] == without_grant['resources']
    assert with_grant['vendor'] == without_grant['vendor']
    assert with_grant['buyer']['annual_cost'] == without_grant['buyer']['annual_cost']
    assert with_grant['buyer']['minimum_verified_gross_value_for_term'] < without_grant['buyer'][
        'minimum_verified_gross_value_for_term']
    assert with_grant['buyer']['annual_renewal_fee_ceiling'] is None
    assert not with_grant['buyer']['term_pricing_passes']
    assert all(row['grant_receipt'] == 0 for row in with_grant['renewal_schedule'])


def test_recovery_costs_and_premiums_set_payment_at_each_household():
    result = household_ledger([(4, -10, 0, 1), (2, 10, 30, 5), (1, 20, 0, 0)])
    assert result['total_payment'] == 110
    assert result['total_bill_change'] == 0
    assert [group['net_per_home'] for group in result['groups']] == [10, 5, 0]


def test_buyer_must_clear_the_full_term_at_vendor_fee_floor():
    base = contract()
    renewal_value = base['buyer']['minimum_verified_gross_value_for_renewal']
    required = base['buyer']['minimum_verified_gross_value_for_term']
    assert required > renewal_value
    just_renewal = contract(assumed_annual_gross=renewal_value)['buyer']
    assert just_renewal['annual_renewal_fee_ceiling'] == pytest.approx(
        base['vendor']['annual_recurring_invoice_floor'])
    assert not just_renewal['term_pricing_passes']
    assert not contract(assumed_annual_gross=required - 1)['buyer']['term_pricing_passes']
    assert contract(assumed_annual_gross=required + 1)['buyer']['term_pricing_passes']


def test_payment_delays_are_party_specific_and_keep_costs_constant():
    base = contract()
    grant_delayed = contract(grant_month=9)
    acceptance_delayed = contract(acceptance_month=9)
    assert grant_delayed['buyer'] == acceptance_delayed['buyer'] == base['buyer']
    assert grant_delayed['cash']['buyer_peak_cash_deficit'] > base['cash']['buyer_peak_cash_deficit']
    assert grant_delayed['cash']['vendor_peak_cash_deficit'] == base['cash']['vendor_peak_cash_deficit']
    assert acceptance_delayed['cash']['vendor_peak_cash_deficit'] > base['cash']['vendor_peak_cash_deficit']
    assert acceptance_delayed['cash']['months'][-1]['buyer_cash_balance'] == pytest.approx(
        -base['pilot']['net_cash_cost'])


def test_society_channel_is_separate_and_billing_margin_cannot_cover_setup():
    result = society_bound({
        'source_report_version': 'test',
        'cases': [dict(case='reference', fee_ceiling_rs=8220.04, demand_savings_rs=9133.38)],
    })
    assert result['minimum_sites_recurring_only'] == 42
    at_100 = result['cases'][2]
    assert at_100['fee_floor'] == 780000
    assert at_100['fee_ceiling'] == pytest.approx(822004)
    assert 0 < at_100['maximum_upfront_setup_per_site'] < 2000
    assert not any(case['passes_at_25000_setup'] for case in result['cases'])
