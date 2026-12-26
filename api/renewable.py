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


def compare_rooftop(debt_kwh, charger_kw, solar_surplus_kw, charge_efficiency):
    """One-home, four-hour what-if; solar is surplus after other home loads."""
    rows=[]
    for policy in ('grid_only', 'solar_then_grid', 'solar_only'):
        remaining=debt_kwh
        grid=solar=0.0
        for surplus in solar_surplus_kw:
            input_limit=min(charger_kw*.25, remaining/charge_efficiency)
            local=0.0 if policy == 'grid_only' else min(input_limit, surplus*.25)
            imported=0.0 if policy == 'solar_only' else input_limit-local
            solar+=local
            grid+=imported
            remaining=max(0.0, remaining-(local+imported)*charge_efficiency)
        rows.append({'policy':policy, 'grid_kwh':grid, 'rooftop_kwh':solar,
                     'restored_kwh':debt_kwh-remaining, 'remaining_kwh':remaining})
    return {'label':'[SIM]', 'slot_minutes':15, 'charge_efficiency':charge_efficiency,
            'debt_kwh':debt_kwh, 'policies':rows}

def schedule_solar_charging(homes, projection, grid_signal, rooftop_signal):
    """Project local-solar and grid charging under shared network limits."""
    debts = [home['debt'] for home in homes]
    grid_energy = [0.0] * len(homes)
    rooftop_energy = [0.0] * len(homes)
    grid_solar_energy = [0.0] * len(homes)
    misses = [False] * len(homes)
    phase = projection.get('kind') == 'phase'
    peak = {p: 0.0 for p in PHASES} if phase else {'feeder': 0.0}
    overload_minutes = 0
    trace = []
    order = sorted(range(len(homes)), key=lambda i: homes[i]['deadline'] or 240)
    for slot, point in enumerate(projection['curve']):
        base = point['baseline_phases_kw'] if phase else {'feeder': point['baseline_kw']}
        limits = point['limits_kw'] if phase else {'feeder': projection['limit_kw']}
        headroom = {key: max(0.0, limits[key] - base[key]) for key in base}
        grid_solar_left = grid_signal[slot]
        draws = [0.0] * len(homes)
        local_draw = []
        for i, home in enumerate(homes):
            draw = min(rooftop_signal[slot] if home['rooftop'] else 0, home['cap'], debts[i] / (.25 * home['efficiency']))
            local_draw.append(draw)
            rooftop_energy[i] += draw * .25
            debts[i] = max(0.0, debts[i] - draw * .25 * home['efficiency'])

        def allocate(i, requested):
            home = homes[i]
            shares = home['shares'] if phase else {'feeder': 1}
            available = min(headroom[key] / share for key, share in shares.items() if share > 0)
            draw = min(requested, available, home['cap'] - local_draw[i] - draws[i],
                       debts[i] / (.25 * home['efficiency']))
            for key, share in shares.items():
                headroom[key] = max(0.0, headroom[key] - draw * share)
            draws[i] += draw
            grid_energy[i] += draw * .25
            debts[i] = max(0.0, debts[i] - draw * .25 * home['efficiency'])
            return draw

        # First protect the energy needed now to remain on pace for the deadline.
        # Later opportunities are bounded by charger power, not guaranteed.
        for i in order:
            home = homes[i]
            future_slots = max(0, (home['deadline'] or 240) // 15 - slot - 1)
            needed_kw = max(0.0, debts[i] / (.25 * home['efficiency']) - future_slots * home['cap'])
            draw = allocate(i, needed_kw)
            from_solar = min(draw, grid_solar_left)
            grid_solar_left -= from_solar
            grid_solar_energy[i] += from_solar * .25
        for i in order:
            if grid_solar_left <= 0:
                break
            draw = allocate(i, grid_solar_left)
            grid_solar_left -= draw
            grid_solar_energy[i] += draw * .25

        network = {}
        for key in base:
            added = sum(draw * (home['shares'].get(key, 0) if phase else 1) for home, draw in zip(homes, draws))
            network[key] = base[key] + added
            peak[key] = max(peak[key], network[key])
        if any(network[key] > limits[key] + 1e-9 for key in network):
            overload_minutes += 15
        for i, home in enumerate(homes):
            deadline = home['deadline']
            if deadline is not None and (slot + 1) * 15 == deadline:
                misses[i] = debts[i] > 1e-9
        trace.append({'minute': slot * 15, 'grid_kw': sum(draws), 'rooftop_kw': sum(local_draw),
                      'grid_solar_kw': grid_signal[slot] - grid_solar_left, 'network_kw': network})

    groups = []
    for rooftop in (True, False):
        indices = [i for i, home in enumerate(homes) if home['rooftop'] == rooftop]
        groups.append({'rooftop': rooftop, 'homes': len(indices),
                       'grid_kwh': sum(grid_energy[i] for i in indices),
                       'grid_solar_kwh': sum(grid_solar_energy[i] for i in indices),
                       'rooftop_kwh': sum(rooftop_energy[i] for i in indices),
                       'remaining_kwh': sum(debts[i] for i in indices),
                       'deadlines_missed': sum(misses[i] for i in indices),
                       'saved_deadlines': sum(homes[i]['deadline'] is not None for i in indices)})
    return {'groups': groups, 'overload_minutes': overload_minutes, 'network_peaks_kw': peak, 'trace': trace}
