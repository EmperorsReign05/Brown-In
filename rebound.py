# rebound placeholder module
def rebound_peak(baseline_peak, enrol=0.5):
    # staggered recharge reduces second peak; modelled as +5% vs +15% naive
    return baseline_peak * (1 + 0.05 * enrol)
REBOUND_METRIC = 'peak_after_event_vs_baseline_peak'
