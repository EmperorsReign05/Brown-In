"""Screen a division software contract offline, using INR and matched-service value."""

import argparse
import json
import math
from pathlib import Path


GRANT_RATE = .60
GRANT_CAP_RS = 50_000_000
VENDOR_MARGIN = .20
BUYER_SAVINGS_SHARE = .10
DISCOUNT_RATE = .083
RENEWAL_YEARS = 5
ADDENDUM = 'https://nise.res.in/uploads/pages/17980060667740-addendum-1-cfp-derms-pmsg.pdf'
CFP = 'https://nise.res.in/upload/CfP_Innovative.pdf'


def funding(core, overhead, award_limit):
    """Use the approved cost ceiling and assume proportional funding across heads."""
    allowed_overhead = min(overhead, .08 * core, 1_500_000)
    eligible = core + allowed_overhead
    grant = min(GRANT_RATE * eligible, GRANT_CAP_RS, award_limit)
    overhead_grant = grant * allowed_overhead / eligible if eligible else 0.
    return dict(eligible_cost=eligible, eligible_overhead=allowed_overhead, grant=grant,
                sanction=(grant - overhead_grant) / 2,
                milestone=(grant - overhead_grant) / 2, completion=overhead_grant)


def household_ledger(groups):
    """Set compensation by cost group and exclude independent nonparticipants."""
    rows = []
    for homes, bill_change, wear, premium in groups:
        payment = max(0., bill_change + wear + premium)
        rows.append(dict(homes=homes, bill_change_per_home=bill_change, wear_per_home=wear,
                         minimum_premium_per_home=premium, payment_per_home=payment,
                         net_per_home=payment - bill_change - wear))
    return dict(groups=rows, total_payment=sum(r['homes'] * r['payment_per_home'] for r in rows),
                total_wear=sum(r['homes'] * r['wear_per_home'] for r in rows),
                total_bill_change=sum(r['homes'] * r['bill_change_per_home'] for r in rows))


def line(name, quantity, rate, treatment):
    return dict(name=name, quantity=quantity, rate=rate, amount=quantity * rate,
                treatment=treatment)


def total(lines, *treatments):
    return sum(row['amount'] for row in lines if not treatments or row['treatment'] in treatments)


def vendor_annual_lines(sites, site_support, shared_support, business_overhead):
    return [
        line('Site support and monitoring', sites, site_support, 'vendor_cost'),
        line('Shared hosting and operations', 1, shared_support, 'vendor_cost'),
        line('Allocated administration, sales and procurement', 1, business_overhead, 'vendor_cost'),
    ]


def cash_schedule(pilot_invoice, buyer_cash_external, vendor_cost, grant, acceptance_month,
                  grant_month):
    """Stress vendor acceptance timing separately from public reimbursement."""
    buyer_balance = vendor_balance = 0.
    rows = []
    stages = sorted({0, 3, 6, acceptance_month, grant_month})
    for month in stages:
        invoice = pilot_invoice * (.2 * (month == 0) + .8 * (month == acceptance_month))
        receipt = grant['sanction'] * (month == 0)
        receipt += (grant['milestone'] + grant['completion']) * (month == grant_month)
        spend_share = {0: .30, 3: .45, 6: .25}.get(month, 0.)
        buyer_balance += receipt - invoice - buyer_cash_external * spend_share
        vendor_balance += invoice - vendor_cost * spend_share
        rows.append(dict(month=month, grant_receipt=receipt, vendor_invoice_paid=invoice,
                         buyer_cash_balance=buyer_balance, vendor_cash_balance=vendor_balance))
    return dict(months=rows, buyer_peak_cash_deficit=max(0., -min(r['buyer_cash_balance'] for r in rows)),
                vendor_peak_cash_deficit=max(0., -min(r['vendor_cash_balance'] for r in rows)))


def contract(sites=100, award_limit=GRANT_CAP_RS, assumed_annual_gross=None,
             site_support=6000, shared_support=24000, business_overhead=120000,
             acceptance_month=6, grant_month=6, site_setup=25000, central_integration=350000,
             metering=4000, annual_verification=200000, annual_fallback=100000,
             other_pilot_cost=0, other_annual_cost=0):
    annual_lines = vendor_annual_lines(sites, site_support, shared_support, business_overhead)
    annual_cost = total(annual_lines)
    annual_invoice = math.ceil(annual_cost / (1 - VENDOR_MARGIN))
    pilot_cost_lines = [
        line('Configuration, utility integration and security engineering', 1, central_integration, 'vendor_cost'),
        line('OEM/site commissioning and onboarding labour', sites, site_setup, 'vendor_cost'),
        line('Six months of pilot software operations', .5, annual_cost, 'vendor_cost'),
    ]
    pilot_cost = total(pilot_cost_lines)
    # Pilot billing separates implementation from the six-month licence. None of
    # the implementation labour is charged again as an annual site cost.
    implementation = math.ceil(total(pilot_cost_lines[:2]) / (1 - VENDOR_MARGIN))
    pilot_invoice = implementation + annual_invoice / 2
    # Cost groups are sensitivities for battery owners, not participation estimates.
    homes = household_ledger([(2 * sites, 0, 0, 40), (sites, 10, 20, 40)])
    pilot_buyer_lines = [
        line('One-time software configuration and integration invoice', 1, implementation, 'vendor_invoice'),
        line('Six-month pilot licence and managed service invoice', .5, annual_invoice, 'vendor_invoice'),
        line('New metering and communications procurement', sites, metering, 'eligible_cash'),
        line('Independent metering, verification and field demonstration', 1, 180000, 'eligible_cash'),
        line('Attributable utility staff time', 6, 30000, 'eligible_in_kind'),
        line('Incremental utility organizational overhead', 1, 90000, 'eligible_overhead'),
        line('Separate advisory and project preparation', 1, 120000, 'excluded_cash'),
        line('Pilot incremental utility fallback', .5, annual_fallback, 'excluded_cash'),
        line('Additional pilot cost without approved eligibility', 1, other_pilot_cost, 'excluded_cash'),
        line('Pilot household reimbursement and participation', .5, homes['total_payment'], 'transfer'),
    ]
    gross_pilot = total(pilot_buyer_lines)
    in_kind = total(pilot_buyer_lines, 'eligible_in_kind')
    grant = funding(total(pilot_buyer_lines, 'vendor_invoice', 'eligible_cash', 'eligible_in_kind'),
                    total(pilot_buyer_lines, 'eligible_overhead'), award_limit)
    net_pilot = gross_pilot - grant['grant']
    buyer_annual_lines = [
        line('Independent measurement and verification, security review', 1, annual_verification, 'external_resource'),
        line('Incremental utility fallback', 1, annual_fallback, 'external_resource'),
        line('Additional annual utility costs', 1, other_annual_cost, 'external_resource'),
        line('Household reimbursement and participation', 1, homes['total_payment'], 'transfer'),
    ]
    other_buyer_cost = total(buyer_annual_lines)
    # Gross utility value is after net upstream energy and actual retail effects.
    # It is before the separately listed incremental fallback and other costs.
    ceiling = None if assumed_annual_gross is None else (
        (1 - BUYER_SAVINGS_SHARE) * assumed_annual_gross - other_buyer_cost
    )
    renewal_payment_times = [year + .5 for year in range(1, RENEWAL_YEARS + 1)]
    annuity = sum((1 + DISCOUNT_RATE) ** -t for t in renewal_payment_times)
    annual_tco = annual_invoice + other_buyer_cost
    minimum_gross_renewal = annual_tco / (1 - BUYER_SAVINGS_SHARE)
    minimum_gross_term = (net_pilot / annuity + annual_tco) / (1 - BUYER_SAVINGS_SHARE)
    term_ceiling = None if ceiling is None else ceiling - net_pilot / annuity
    buyer_npv = None if assumed_annual_gross is None else (
        (assumed_annual_gross - annual_tco) * annuity - net_pilot
    )
    net_pilot_budget = None if ceiling is None else max(0., (ceiling - annual_invoice) * annuity)
    return dict(
        illustrative_compatible_sites=sites,
        assumed_annual_gross_utility_value=assumed_annual_gross,
        pilot=dict(buyer_lines=pilot_buyer_lines, gross_cost=gross_pilot, approved_in_kind=in_kind,
                   funding=grant, net_cost=net_pilot, net_cash_cost=net_pilot - in_kind),
        buyer=dict(post_pilot_lines=buyer_annual_lines, annual_cost=annual_tco,
                   first_12_month_cost=net_pilot + annual_tco / 2,
                   term_undiscounted_cost=net_pilot + RENEWAL_YEARS * annual_tco,
                   term_cost_npv=net_pilot + annuity * annual_tco,
                   minimum_verified_gross_value_for_renewal=minimum_gross_renewal,
                   minimum_verified_gross_value_for_term=minimum_gross_term,
                   annual_renewal_fee_ceiling=ceiling, annual_full_term_fee_ceiling=term_ceiling,
                   maximum_net_upfront_budget_at_fee_floor=net_pilot_budget,
                   term_net_value_npv=buyer_npv,
                   term_pricing_passes=term_ceiling is not None and annual_invoice <= term_ceiling),
        vendor=dict(pilot_cost_lines=pilot_cost_lines, annual_cost_lines=annual_lines,
                    pilot_invoice=pilot_invoice, one_time_implementation=implementation,
                    pilot_pretax_contribution=pilot_invoice - pilot_cost,
                    annual_recurring_invoice_floor=annual_invoice, annual_cost=annual_cost,
                    annual_pretax_contribution_at_floor=annual_invoice - annual_cost,
                    equivalent_upfront_invoice_npv_at_buyer_rate=pilot_invoice + annuity * annual_invoice,
                    term_invoice_revenue=pilot_invoice + RENEWAL_YEARS * annual_invoice,
                    term_pretax_contribution=pilot_invoice - pilot_cost
                    + RENEWAL_YEARS * (annual_invoice - annual_cost)),
        households=homes,
        resources=dict(pilot_nonenergy_cost=gross_pilot - pilot_invoice + pilot_cost
                       - total(pilot_buyer_lines, 'transfer') + homes['total_wear'] / 2,
                       annual_nonenergy_cost=annual_cost + total(buyer_annual_lines, 'external_resource')
                       + homes['total_wear']),
        renewal_schedule=[dict(year=year, payment_time_from_pilot_start=t, buyer_cost=annual_tco,
                               vendor_invoice=annual_invoice, grant_receipt=0,
                               household_payment=homes['total_payment'])
                          for year, t in enumerate(renewal_payment_times, start=1)],
        cash=cash_schedule(pilot_invoice, gross_pilot - in_kind - pilot_invoice, pilot_cost, grant,
                           acceptance_month, grant_month),
    )


def society_bound(bill_screen):
    reference = next(row for row in bill_screen['cases'] if row['case'] == 'reference')
    ceiling = reference['fee_ceiling_rs']
    contribution_limit = (1 - VENDOR_MARGIN) * ceiling - 6000
    minimum = math.ceil(24000 / contribution_limit) if contribution_limit > 0 else None
    annuity = sum((1 + DISCOUNT_RATE) ** -year for year in range(1, RENEWAL_YEARS + 1))
    rows = []
    for count, support, shared in ((25, 6000, 24000), (42, 6000, 24000), (100, 6000, 24000),
                                   (200, 6000, 24000), (100, 6500, 48000)):
        floor = (count * support + shared) / (1 - VENDOR_MARGIN)
        setup_cap = max(0., count * ceiling - floor) * annuity
        rows.append(dict(sites=count, site_support=support, shared_support=shared,
                         fee_floor=floor, fee_ceiling=count * ceiling,
                         maximum_upfront_setup_per_site=setup_cap / count,
                         passes_at_25000_setup=setup_cap >= 25000 * count))
    return dict(source_version=bill_screen['source_report_version'],
                annual_site_bill_reduction=reference['demand_savings_rs'],
                annual_site_fee_ceiling=ceiling, minimum_sites_recurring_only=minimum,
                setup_cost_sensitivity_per_site=25000, cases=rows)


def build(bill_screen):
    return dict(
        version='division-business-v1', sources=dict(amended_funding=ADDENDUM, original_terms=CFP,
                                                    bill_sensitivity=bill_screen['tariff_source']),
        currency='INR', discount_rate_sensitivity=DISCOUNT_RATE, pilot_months=6,
        renewal_years=RENEWAL_YEARS, buyer_savings_hurdle=BUYER_SAVINGS_SHARE,
        vendor_target_margin=VENDOR_MARGIN,
        scope=dict(costs='Illustrative pre-tax attributable costs. No price quote, pilot award or awarded contract.',
                   value='Utility value sensitivity only, after net energy and retail effects. No pilot benefit, '
                         'no performance bonus, unchanged annual value across the renewal term.',
                   sites='Compatible operating locations within an assumed wider division. '
                         'Counts do not define pilot coverage or project participation.',
                   resources='Nonenergy resource costs only. Gross utility value accounts for energy separately. '
                             'Bill and cash transfers are excluded from resource costs.'),
        decision='Unqualified until measured incremental value, costs, compatibility and authority are verified.',
        base_cases=dict(no_grant=contract(award_limit=0), partial_award=contract(award_limit=1_000_000),
                        maximum_rate=contract(), delayed_grant=contract(grant_month=9),
                        delayed_acceptance=contract(acceptance_month=9),
                        support_growth=contract(site_support=6500, shared_support=48000)),
        scale_stress={str(sites): contract(sites=sites) for sites in (25, 42, 200)},
        value_sensitivity={str(value): contract(assumed_annual_gross=value)
                           for value in (1_000_000, 1_500_000, 1_800_000, 2_000_000, 2_250_000)},
        cap_rule_only=funding(100_000_000, 2_000_000, GRANT_CAP_RS),
        society_sensitivity=society_bound(bill_screen),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='directory containing ht-vi-bill-screen.json')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    bill_screen = json.loads((args.directory / 'ht-vi-bill-screen.json').read_text(encoding='utf8'))
    path = args.directory / 'division-business.json'
    data = json.dumps(build(bill_screen), indent=2, allow_nan=False) + '\n'
    if args.verify:
        if path.read_text(encoding='utf8') != data:
            raise SystemExit('Division business model differs')
        print('Division business model reproduced')
    else:
        path.write_text(data, encoding='utf8')
        print(path)


if __name__ == '__main__':
    main()
