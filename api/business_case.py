"""Illustrative annualized stakeholder economics for a recorded simulated event."""


def _break_even(fixed, margin):
    if margin > 0:
        return fixed / margin
    if fixed == 0 and margin == 0:
        return 0.0
    return None


def calculate(delivered, battery, grid, credit_rate, energy_rate, wear_rate, benefit_rate, fee, annual_events, install, lifetime, om, firm_kw, cost_low_factor=.5, cost_high_factor=1.5, cost_dimension='all'):
    losses=max(0.0,grid-delivered)
    dimensions={'all','install','om','energy','wear'}
    if cost_dimension not in dimensions:
        raise ValueError('Unknown cost dimension')

    def outcome(size=1., cost_factor=1., dimension='all'):
        # Scale the event energy and capacity together, holding event frequency,
        # per-event fee and total fixed costs constant. This is an assumption.
        scale=lambda name: cost_factor if dimension in ('all',name) else 1.
        fixed=install/lifetime*scale('install')+om*scale('om')
        event_delivered=delivered*size
        credit=event_delivered*credit_rate*annual_events
        utility_benefit=event_delivered*benefit_rate*annual_events
        service_fee=fee*annual_events
        loss_cost=losses*size*energy_rate*annual_events*scale('energy')
        wear_cost=battery*size*wear_rate*annual_events*scale('wear')
        utility_net=utility_benefit-credit-service_fee
        aggregator_net=service_fee-fixed
        household_net=credit-loss_cost-wear_cost
        combined=utility_net+aggregator_net+household_net
        unit=firm_kw*size
        margin=event_delivered*benefit_rate-losses*size*energy_rate*scale('energy')-battery*size*wear_rate*scale('wear')
        return {'events':annual_events,'size_factor':size,'delivered_per_event_kwh':event_delivered,
          'utility_benefit':utility_benefit,'credits':credit,'service_fees':service_fee,
          'loss_cost':loss_cost,'wear_cost':wear_cost,'fixed_cost':fixed,
          'utility_net':utility_net,'aggregator_net':aggregator_net,'household_net':household_net,
          'combined_net':combined,'assumed_firm_kw':unit,'break_even_events':_break_even(fixed,margin),
          'cost_per_firm_kw_year':(fixed+loss_cost+wear_cost)/unit if unit>0 else None}

    cases=[{'name':name,**outcome(size=factor)} for name,factor in (('low',.5),('base',1.),('high',1.5))]
    sensitivity=[{'name':name,'cost_factor':factor,**outcome(cost_factor=factor,dimension=cost_dimension)}
                 for name,factor in (('low costs',cost_low_factor),('base costs',1.),('high costs',cost_high_factor))]
    return {'label':'[SIM]','delivered_kwh':delivered,'battery_kwh':battery,'grid_kwh':grid,
            'incremental_loss_kwh':losses,'break_even_events':cases[1]['break_even_events'],
            'cost_dimension':cost_dimension,'cost_sensitivity':sensitivity,'cases':cases}
