"""Pure safety envelope. Operational callers provide the deterministic SIM clock."""
import time
import math
MAX_TELEMETRY_AGE_SEC = 120

def eligible(home, est_soc, turns, p, power_kw, duration_h, eta=0.85, now=None):
    if home['medical']:
        return False, 'MEDICAL_PROTECTED'
    if home.get('critical_backup'):
        return False, 'CRITICAL_BACKUP'
    if not home['enrolled']:
        return False, 'NOT_ENROLLED'
    if home.get('skipped'):
        return False, 'HOUSEHOLD_SKIPPED'
    if 'online' in home and home['online'] != 1:
        return False, 'GATEWAY_OFFLINE'
    # Offline studies omit telemetry; live callers supply a clock and must have it.
    timestamp = home.get('last_telemetry_ts')
    if now is not None or timestamp is not None:
        if not isinstance(timestamp,(int,float)) or not math.isfinite(timestamp):
            return False, 'TELEMETRY_UNKNOWN'
        age = (time.time() if now is None else now) - timestamp
        if age < 0:
            return False, 'TELEMETRY_FUTURE'
        if age > MAX_TELEMETRY_AGE_SEC:
            return False, 'STALE_TELEMETRY'
    def valid(value):
        return isinstance(value,(int,float)) and math.isfinite(value)
    capacity=home.get('cap_kwh')
    if (not valid(est_soc) or not 0 <= est_soc <= 1 or
        not valid(capacity) or capacity <= 0 or
        not valid(power_kw) or power_kw <= 0 or
        not valid(turns) or turns < 0 or turns != int(turns)):
        return False, 'BATTERY_DATA_INVALID'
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
