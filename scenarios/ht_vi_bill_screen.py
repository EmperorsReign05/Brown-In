"""Apply a conditional MSEDCL demand-charge screen to the existing synthetic replay."""
import argparse
import json
from datetime import date, timedelta
from pathlib import Path


DEMAND_RATE = 445.0
TARIFF_SOURCE = (
    'https://test.mahadiscom.in/wp-content/uploads/2026/07/'
    'Tariff-Order_Case-No.-75-of-2025-dated-25th-March-2026.pdf#page=100'
)


def monthly_demands(peaks, contract_kva, preceding_billed_kva):
    """Carry each policy's own rolling billing history."""
    history = list(preceding_billed_kva)
    billed = []
    for peak in peaks:
        ratchet = min(.75 * max(history), contract_kva)
        demand = max(peak, ratchet, .75 * contract_kva)
        billed.append(demand)
        history = history[1:] + [demand]
    return billed


def demand_charges(rows, power_factor, contract_kva, other_peak, bias_kw, months):
    maxima = dict.fromkeys(months, other_peak)
    for call in rows:
        # Synthetic placement within a financial year. All replay recovery
        # periods are assumed to fall inside the applicable demand window.
        day = date(2026, 4, 6) + timedelta(weeks=call['week'] - 1)
        month = day.isoformat()[:7]
        recovery_peak = max((q['base_kw'] + q['grid_kw'] + bias_kw) / power_factor
                            for q in call['intervals'])
        maxima[month] = max(maxima[month], recovery_peak)
    peaks = list(maxima.values())
    demands = monthly_demands(peaks, contract_kva, [180.] * 11)
    return [dict(month=month, maximum_kva=peak, billed_kva=demand, demand_charge=DEMAND_RATE*demand)
            for month, peak, demand in zip(months, peaks, demands)]


def build(report):
    cohort = report['enrollment_cases']['0.25']
    reference = next(x for x in cohort['contracts']
                     if x['baseline'] == 'staggered' and x['sites'] == 4
                     and x['setup'] == 25000 and x['fallback_rate'] == 100)
    floor = reference['aggregator_fee_floor']
    months = [f'2026-{m:02}' for m in range(4, 13)] + [f'2027-{m:02}' for m in range(1, 4)]
    cases = []
    for label, pf, contract, other, bias in (
        ('reference', .95, 200., 180., 0.),
        ('unity_power_factor', 1., 200., 180., 0.),
        ('higher_contract_demand', .95, 250., 180., 0.),
        ('unrelated_peak', .95, 200., 200., 0.),
        ('lower_recovery_load', .95, 200., 180., -3.),
        ('higher_recovery_load', .95, 200., 180., 3.),
    ):
        policies = {name: demand_charges(cohort['policies'][name], pf, contract, other, bias, months)
                    for name in ('ordinary', 'staggered', 'charge_only')}
        # Per-month changes can be negative. Reconcile the whole year's bill.
        savings = sum(a['demand_charge'] - b['demand_charge']
                      for a, b in zip(policies['staggered'], policies['charge_only']))
        ceiling = .90 * max(0., savings)
        cases.append(dict(case=label, synthetic_pf=pf, synthetic_contract_kva=contract,
                          synthetic_other_peak_kva=other, common_recovery_bias_kw=bias,
                          policies=policies, demand_savings_rs=savings, fee_ceiling_rs=ceiling,
                          recurring_fee_feasible=ceiling >= floor))
    return dict(
        scope='Hypothetical HT-VI bill applied to synthetic replay. No candidate readings or charger inputs.',
        source_report_version=report['version'], tariff_source=TARIFF_SOURCE,
        rs_per_kva_month=DEMAND_RATE, assumed_buyer_savings_share=.10,
        aggregator_fee_floor_rs=floor, initial_billing_history_kva=[180.] * 11,
        break_even_billable_kva_months=floor / (.90 * DEMAND_RATE), cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='directory containing congestion-business.json')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    data = build(json.loads((args.directory / 'congestion-business.json').read_text(encoding='utf8')))
    target = args.directory / 'ht-vi-bill-screen.json'
    result = json.dumps(data, indent=2, allow_nan=False) + '\n'
    if args.verify:
        if target.read_text(encoding='utf8') != result:
            raise SystemExit('HT-VI bill screen differs')
        print('HT-VI bill screen reproduced')
    else:
        target.write_text(result, encoding='utf8')
        print(target)


if __name__ == '__main__':
    main()
