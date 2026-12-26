"""Illustrative annualized stakeholder economics for a recorded simulated event."""

def calculate(delivered, battery, grid, credit_rate, energy_rate, wear_rate, benefit_rate, fee, annual_events, install, lifetime, om, firm_kw, cost_low_factor=.5, cost_high_factor=1.5):
    losses=max(0.0,grid-delivered)
    fixed=install/lifetime+om
    cases=[]
    for name,factor in (('low',.5),('base',1.0),('high',1.5)):
        events=annual_events*factor
        credit=delivered*credit_rate*events
        utility_benefit=delivered*benefit_rate*events
        service_fee=fee*events
        loss_cost=losses*energy_rate*events
        wear_cost=battery*wear_rate*events
        utility_net=utility_benefit-credit-service_fee
        aggregator_net=service_fee-fixed
        household_net=credit-loss_cost-wear_cost
        combined=utility_net+aggregator_net+household_net
        unit=firm_kw*factor
        cases.append({'name':name,'events':events,'utility_benefit':utility_benefit,'credits':credit,
          'service_fees':service_fee,'loss_cost':loss_cost,'wear_cost':wear_cost,'fixed_cost':fixed,
          'utility_net':utility_net,'aggregator_net':aggregator_net,'household_net':household_net,
          'combined_net':combined,'assumed_firm_kw':unit,'cost_per_firm_kw_year':(fixed+loss_cost+wear_cost)/unit if unit>0 else None})
    margin=delivered*benefit_rate-losses*energy_rate-battery*wear_rate
    sensitivities=[]
    for name, factor in (('low costs',cost_low_factor),('base costs',1.0),('high costs',cost_high_factor)):
        sensitivity_fixed=fixed*factor
        sensitivity_margin=delivered*benefit_rate-(losses*energy_rate+battery*wear_rate)*factor
        sensitivities.append({'name':name,'cost_factor':factor,
            'combined_net':annual_events*sensitivity_margin-sensitivity_fixed,
            'break_even_events':sensitivity_fixed/sensitivity_margin if sensitivity_margin>0 else None,
            'cost_per_firm_kw_year':(sensitivity_fixed+annual_events*(losses*energy_rate+battery*wear_rate)*factor)/firm_kw if firm_kw>0 else None})
    return {'cost_sensitivity':sensitivities,'label':'[SIM]','delivered_kwh':delivered,'battery_kwh':battery,'grid_kwh':grid,
            'incremental_loss_kwh':losses,'break_even_events':fixed/margin if margin>0 else None,
            'cases':cases}
