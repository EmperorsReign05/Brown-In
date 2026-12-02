"""Pure safety envelope. Operational callers provide the deterministic SIM clock."""
import time
MAX_TELEMETRY_AGE_SEC = 120

def eligible(home, est_soc, turns, p, power_kw, duration_h, eta=0.85, now=None):
    if home['medical']:
        return False, 'MEDICAL_PROTECTED'
    if not home['enrolled']:
        return False, 'NOT_ENROLLED'
    if home.get('skipped'):
        return False, 'HOUSEHOLD_SKIPPED'
    if home.get('last_telemetry_ts') is not None and (time.time() if now is None else now)-float(home['last_telemetry_ts']) > MAX_TELEMETRY_AGE_SEC:
        return False, 'STALE_TELEMETRY'
    if turns >= p['turn_cap']:
        return False, 'TURN_CAP_REACHED'
    lower = est_soc-p['soc_k']*p['soc_est_sigma']
    available = (lower-p['floor'])*home['cap_kwh']
    if lower <= p['floor'] or available < power_kw*duration_h/eta:
        return False, 'LOW_SOC_RESERVE'
    return True, 'OK'

def check_dispatch(home, est_soc, turns, p, power_kw, duration_h, **kwargs):
    ok, reason=eligible(home,est_soc,turns,p,power_kw,duration_h,**kwargs)
    return {'allowed':ok,'reason':reason}
