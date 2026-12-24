"""Illustrative phase scenario. It does not control or verify live dispatch."""
PHASES = ('A', 'B', 'C')

def phase_scenario(homes, phase_load, phase_limit, mappings):
    """Estimate mapped backed power, excluding unknown or unverified mappings."""
    result = []
    for phase in PHASES:
        mapped = sum(h['backed_kw'] * mappings[h['id']]['shares'].get(phase, 0)
                     for h in homes if h['id'] in mappings
                     and mappings[h['id']].get('verified')
                     and valid_mapping(mappings[h['id']]['shares']))
        shortage = max(0.0, phase_load[phase] - phase_limit[phase])
        result.append(dict(phase=phase, load_kw=phase_load[phase], limit_kw=phase_limit[phase],
                           shortage_kw=shortage, mapped_backed_kw=mapped,
                           remaining_kw=max(0.0, shortage-mapped)))
    excluded = sum(1 for h in homes if h['id'] not in mappings
                   or not mappings[h['id']].get('verified')
                   or not valid_mapping(mappings[h['id']].get('shares', {})))
    return {'phases':result, 'unknown_or_unverified_homes':excluded}

def valid_mapping(shares):
    return (bool(shares) and all(k in PHASES and isinstance(v, (int, float))
            and 0 <= v <= 1 for k, v in shares.items())
            and abs(sum(shares.values()) - 1) < 1e-9)
