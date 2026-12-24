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

def phase_plan(homes, eligible, mappings, phase, shortage):
    """Independent what-if plan for one phase, using whole-home switching."""
    if phase not in PHASES or shortage < 0:
        raise ValueError('Invalid phase or shortage')
    candidates = []
    for home in eligible:
        mapping = mappings.get(home['id'])
        if not mapping or not mapping.get('verified') or not valid_mapping(mapping.get('shares', {})):
            continue
        contribution = home['backed_kw'] * mapping['shares'].get(phase, 0)
        if contribution > 0:
            candidates.append((home, contribution))
    selected = []
    total = 0.0
    for home, contribution in sorted(candidates, key=lambda item: (item[0]['turns'], item[0]['id'])):
        if total >= shortage:
            break
        selected.append(home)
        total += contribution
    available = sum(kw for _, kw in candidates)
    return {'phase': phase, 'shortage_kw': shortage, 'eligible_mapped_homes':len(candidates),
            'eligible_mapped_kw':available, 'selected_homes':len(selected),
            'planned_phase_kw':total, 'remaining_kw':max(0.0, shortage-total),
            'status':'no_shortage' if shortage == 0 else
                     'sufficient' if total >= shortage else 'insufficient'}
