"""Deterministic four-wave recharge model [SIM], not a physical inverter model."""
def reconnection_curve(powers):
    buckets=[0.0]*4
    for i,power in enumerate(powers):
        buckets[i%4]+=power
    # Each inverter recharges at its backed load for a 15-minute interval.
    total=sum(powers)
    curve=[{'minute':i*15,'unstaggered_rebound_kw':total if i==0 else 0.0,'staggered_rebound_kw':kw} for i,kw in enumerate(buckets)]
    return {'label':'[SIM]', 'unstaggered_rebound_peak_kw':total,'staggered_rebound_peak_kw':max(buckets),'curve':curve}

def rebound_peak(baseline_peak,enrol=0.5):
    return baseline_peak+reconnection_curve([baseline_peak*enrol/4]*4)['staggered_rebound_peak_kw']
REBOUND_METRIC='peak_after_event_vs_baseline_peak'


DISCHARGE_EFFICIENCY = 0.85
CHARGE_EFFICIENCY = 0.90


def compare_charging(homes, baseline_kw, limit_kw):
    """Project four hours after all homes reconnect, using identical initial debts."""
    debts = [home['kwh'] / home.get('discharge_efficiency',DISCHARGE_EFFICIENCY) for home in homes]
    caps = [min(home['backed_kw'],home.get('max_charge_kw',home['backed_kw'])) for home in homes]
    efficiencies = [home.get('charge_efficiency',CHARGE_EFFICIENCY) for home in homes]
    required = (sum(debt / eta for debt,eta in zip(debts,efficiencies))
                if any('charge_efficiency' in home for home in homes) else sum(debts) / CHARGE_EFFICIENCY)
    result = {'battery_debt_kwh': sum(debts), 'grid_required_kwh': required,
              'limit_kw': limit_kw, 'policies': {}, 'curve': []}
    for policy in ('immediate', 'staggered', 'feeder_aware'):
        remaining = debts.copy()
        grid_kwh = 0.0
        overloaded = 0
        peak = 0.0
        for slot, base in enumerate(baseline_kw):
            draw = charge_interval(remaining, caps, policy, slot, base, limit_kw, efficiencies)
            grid_kwh += draw * 0.25
            peak = max(peak, base + draw)
            overloaded += 15 if base + draw > limit_kw + 1e-9 else 0
            if policy == 'immediate':
                result['curve'].append({'minute': slot * 15, 'baseline_kw': base, 'limit_kw': limit_kw})
            result['curve'][slot][policy] = base + draw
        result['policies'][policy] = {'grid_kwh': grid_kwh, 'remaining_kwh': sum(remaining),
                                      'peak_kw': peak, 'overload_minutes': overloaded}
    return result


def charge_interval(remaining, caps, policy, slot, base, limit_kw, efficiencies=None):
    """Apply one quarter-hour to per-home battery debts and return grid draw in kW."""
    efficiencies = efficiencies if efficiencies is not None else [CHARGE_EFFICIENCY]*len(remaining)
    requests = [min(cap, debt / (0.25 * eta))
                if policy != 'staggered' or slot >= i % 4 else 0.0
                for i, (debt, cap, eta) in enumerate(zip(remaining, caps, efficiencies))]
    requested = sum(requests)
    scale = 1.0
    if policy == 'feeder_aware' and requested:
        scale = min(1.0, max(0.0, limit_kw - base) / requested)
    draw = requested * scale
    for i, kw in enumerate(requests):
        remaining[i] = max(0.0, remaining[i] - kw * scale * 0.25 * efficiencies[i])
    return draw


def phase_charge_interval(remaining, caps, shares, policy, slot, baseline, limits, efficiencies=None):
    """Allocate charging against every synthetic phase's spare capacity."""
    phases = ('A','B','C')
    efficiencies = efficiencies if efficiencies is not None else [CHARGE_EFFICIENCY]*len(remaining)
    requests = [min(cap, debt / (.25 * eta))
                if policy != 'staggered' or slot >= i % 4 else 0.0
                for i, (debt, cap, eta) in enumerate(zip(remaining, caps, efficiencies))]
    requested = {p: sum(kw * share.get(p, 0) for kw, share in zip(requests, shares)) for p in phases}
    scale = 1.0
    if policy == 'feeder_aware':
        for p in phases:
            if requested[p] > 0:
                scale = min(scale, max(0.0, limits[p] - baseline[p]) / requested[p])
    for i, kw in enumerate(requests):
        remaining[i] = max(0.0, remaining[i] - kw * scale * .25 * efficiencies[i])
    return {p: requested[p] * scale for p in phases}


def compare_phase_charging(homes, phase_inputs):
    """Compare charging on three phases. Charger shares are assumed, not measured."""
    phases=('A','B','C')
    limits={p:phase_inputs[p]['limit_kw'] for p in phases}
    baseline=[{p: phase_inputs[p]['load_kw'] +
               (.9*limits[p]-phase_inputs[p]['load_kw'])*min(slot,4)/4
               for p in phases} for slot in range(16)]
    debts=[h['kwh']/h.get('discharge_efficiency',DISCHARGE_EFFICIENCY) for h in homes]
    caps=[min(h['backed_kw'],h.get('max_charge_kw',h['backed_kw'])) for h in homes]
    efficiencies=[h.get('charge_efficiency',CHARGE_EFFICIENCY) for h in homes]
    shares=[h['shares'] for h in homes]
    required=(sum(debt/eta for debt,eta in zip(debts,efficiencies))
              if any('charge_efficiency' in h for h in homes) else sum(debts)/CHARGE_EFFICIENCY)
    result={'kind':'phase', 'battery_debt_kwh':sum(debts),
            'grid_required_kwh':required,
            'limits_kw':limits, 'policies':{}, 'curve':[]}
    for policy in ('immediate','staggered','feeder_aware'):
        remaining=debts.copy(); grid=0.0; overloaded=0; peaks={p:0.0 for p in phases}
        for slot,base in enumerate(baseline):
            draws=phase_charge_interval(remaining,caps,shares,policy,slot,base,limits,efficiencies)
            grid+=sum(draws.values())*.25
            totals={p:base[p]+draws[p] for p in phases}
            for p in phases:
                peaks[p]=max(peaks[p],totals[p])
            overloaded+=15 if any(totals[p]>limits[p]+1e-9 for p in phases) else 0
            if policy=='immediate':
                result['curve'].append({'minute':slot*15, 'baseline_phases_kw':base,
                                        'limits_kw':limits})
            result['curve'][slot][policy]=totals
        result['policies'][policy]={'grid_kwh':grid, 'remaining_kwh':sum(remaining),
                                    'phase_peaks_kw':peaks,'overload_minutes':overloaded}
    return result
