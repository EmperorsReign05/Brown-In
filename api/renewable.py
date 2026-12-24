"""Read-only comparison of charging timing with synthetic surplus signals."""
POLICIES = ('immediate', 'staggered', 'feeder_aware')
PHASES = ('A', 'B', 'C')


def compare_surplus(projection, surplus_kw, cloudy_fraction, forecast_uncertainty):
    """Return a per-slot capped overlap, not a claim of renewable electricity."""
    curve=projection['curve']
    if len(curve) != len(surplus_kw):
        raise ValueError('Surplus profile must match the 16 recovery intervals')
    signals={'sunny':surplus_kw,
             'cloudy':[value*cloudy_fraction for value in surplus_kw],
             'forecast_low':[value*(1-forecast_uncertainty) for value in surplus_kw]}
    rows=[]
    for policy in POLICIES:
        charging=[]
        for point in curve:
            if projection.get('kind') == 'phase':
                charging.append(sum(max(0.0,point[policy][p]-point['baseline_phases_kw'][p]) for p in PHASES))
            else:
                charging.append(max(0.0,point[policy]-point['baseline_kw']))
        grid_kwh=sum(charging)*.25
        overlap={name:sum(min(charge,available)*.25 for charge,available in zip(charging,signal))
                 for name,signal in signals.items()}
        metrics=projection['policies'][policy]
        rows.append({'policy':policy, 'grid_kwh':grid_kwh,
                     'sunny_overlap_kwh':overlap['sunny'],
                     'cloudy_overlap_kwh':overlap['cloudy'],
                     'forecast_low_overlap_kwh':overlap['forecast_low'],
                     'outside_sunny_kwh':max(0.0,grid_kwh-overlap['sunny']),
                     'remaining_kwh':metrics['remaining_kwh'],
                     'overload_minutes':metrics['overload_minutes'],
                     'peak_kw':metrics.get('peak_kw'),
                     'phase_peaks_kw':metrics.get('phase_peaks_kw')})
    return {'label':'[SIM]', 'kind':projection.get('kind','feeder'),
            'slot_minutes':15, 'surplus_kw':surplus_kw,
            'cloudy_fraction':cloudy_fraction, 'forecast_uncertainty':forecast_uncertainty,
            'policies':rows}
