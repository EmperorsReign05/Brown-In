def eligible(home, est_soc, turns, p, power_kw, duration_h, eta=0.85):
    """Return (allowed: bool, reason: str). Pure function."""
    if not home['enrolled']:
        return False, 'not_enrolled'
    if home['medical']:
        return False, 'medical'
    if home.get('skipped'):
        return False, 'skipped'
    if turns >= p['turn_cap']:
        return False, 'turn_cap'
    cap = home['cap_kwh']
    need = power_kw * duration_h / eta
    lb = (est_soc - p['soc_k'] * p['soc_est_sigma'] - p['floor']) * cap
    if lb < need:
        return False, 'soc_lower_bound'
    return True, 'ok'

def check_dispatch(home, est_soc, turns, p, power_kw, duration_h):
    ok, reason = eligible(home, est_soc, turns, p, power_kw, duration_h)
    return {'allowed': ok, 'reason': reason}
