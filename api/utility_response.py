"""Independent hypothetical response to simulated event shortfalls."""


def compare_response(target_kw, delivered_kw, capacity_kw, delay_minutes):
    gaps=[max(0.0,target_kw-power) for power in delivered_kw]
    first=next((i for i,gap in enumerate(gaps) if gap>1e-9),None)
    delay_slots=delay_minutes//15
    rows=[]
    for i,gap in enumerate(gaps):
        available=first is not None and i>=first+delay_slots
        response=min(gap,capacity_kw) if available else 0.0
        rows.append({'minute':i*15, 'shortfall_kw':gap, 'response_kw':response,
                     'remaining_kw':max(0.0,gap-response)})
    return {'label':'[SIM]', 'target_kw':target_kw, 'capacity_kw':capacity_kw,
            'delay_minutes':delay_minutes, 'intervals':rows,
            'shortfall_kwh':sum(row['shortfall_kw']*.25 for row in rows),
            'response_kwh':sum(row['response_kw']*.25 for row in rows),
            'remaining_kwh':sum(row['remaining_kw']*.25 for row in rows),
            'covered_minutes':15*sum(target_kw>0 and row['remaining_kw']<=1e-9 for row in rows)}
