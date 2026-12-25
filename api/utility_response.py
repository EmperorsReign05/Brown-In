"""Independent hypothetical response to simulated event shortfalls."""


def compare_response(target_kw, delivered_kw, capacity_kw, delay_minutes,
                     shortfall_adjustments_kw=None, response_ramp_kw_per_interval=None):
    """Use recorded delivery with optional hypothetical, 15-minute request changes."""
    if shortfall_adjustments_kw is None:
        adjustments=[0.0]*len(delivered_kw)
    elif len(shortfall_adjustments_kw) != len(delivered_kw):
        raise ValueError('Provide one adjustment for each completed interval')
    else:
        adjustments=shortfall_adjustments_kw
    requests=[max(0.0,target_kw+delta) for delta in adjustments]
    gaps=[max(0.0,request-power) for request,power in zip(requests,delivered_kw)]
    first=next((i for i,gap in enumerate(gaps) if gap>1e-9),None)
    delay_slots=delay_minutes//15
    rows=[]
    previous=0.0
    for i,(gap,request,power) in enumerate(zip(gaps,requests,delivered_kw)):
        available=first is not None and i>=first+delay_slots
        limit=capacity_kw if response_ramp_kw_per_interval is None else min(capacity_kw,previous+response_ramp_kw_per_interval)
        response=min(gap,limit) if available else 0.0
        rows.append({'minute':i*15, 'request_kw':request, 'delivered_kw':power,
                     'shortfall_kw':gap, 'response_kw':response,
                     'remaining_kw':max(0.0,gap-response)})
        previous=response
    return {'label':'[SIM]', 'target_kw':target_kw, 'capacity_kw':capacity_kw,
            'delay_minutes':delay_minutes, 'adjustments_kw':adjustments,
            'response_ramp_kw_per_interval':response_ramp_kw_per_interval, 'intervals':rows,
            'shortfall_kwh':sum(row['shortfall_kw']*.25 for row in rows),
            'response_kwh':sum(row['response_kw']*.25 for row in rows),
            'remaining_kwh':sum(row['remaining_kw']*.25 for row in rows),
            'covered_minutes':15*sum(row['request_kw']>0 and row['remaining_kw']<=1e-9 for row in rows)}
