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
