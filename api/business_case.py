"""Illustrative annualized stakeholder economics for a recorded simulated event."""

def calculate(delivered, battery, grid, credit_rate, energy_rate, wear_rate, benefit_rate, fee, annual_events, install, lifetime, om, firm_kw):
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
    return {'label':'[SIM]','delivered_kwh':delivered,'battery_kwh':battery,'grid_kwh':grid,
            'incremental_loss_kwh':losses,'break_even_events':fixed/margin if margin>0 else None,
            'cases':cases}
