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
    debts = [home['kwh'] / DISCHARGE_EFFICIENCY for home in homes]
    caps = [home['backed_kw'] for home in homes]
    result = {'battery_debt_kwh': sum(debts), 'grid_required_kwh': sum(debts) / CHARGE_EFFICIENCY,
              'limit_kw': limit_kw, 'policies': {}, 'curve': []}
    for policy in ('immediate', 'staggered', 'feeder_aware'):
        remaining = debts.copy()
        grid_kwh = 0.0
        overloaded = 0
        peak = 0.0
        for slot, base in enumerate(baseline_kw):
            draw = charge_interval(remaining, caps, policy, slot, base, limit_kw)
            grid_kwh += draw * 0.25
            peak = max(peak, base + draw)
            overloaded += 15 if base + draw > limit_kw + 1e-9 else 0
            if policy == 'immediate':
                result['curve'].append({'minute': slot * 15, 'baseline_kw': base, 'limit_kw': limit_kw})
            result['curve'][slot][policy] = base + draw
        result['policies'][policy] = {'grid_kwh': grid_kwh, 'remaining_kwh': sum(remaining),
                                      'peak_kw': peak, 'overload_minutes': overloaded}
    return result


def charge_interval(remaining, caps, policy, slot, base, limit_kw):
    """Apply one quarter-hour to per-home battery debts and return grid draw in kW."""
    requests = [min(cap, debt / (0.25 * CHARGE_EFFICIENCY))
                if policy != 'staggered' or slot >= i % 4 else 0.0
                for i, (debt, cap) in enumerate(zip(remaining, caps))]
    requested = sum(requests)
    scale = 1.0
    if policy == 'feeder_aware' and requested:
        scale = min(1.0, max(0.0, limit_kw - base) / requested)
    draw = requested * scale
    for i, kw in enumerate(requests):
        remaining[i] = max(0.0, remaining[i] - kw * scale * 0.25 * CHARGE_EFFICIENCY)
    return draw
