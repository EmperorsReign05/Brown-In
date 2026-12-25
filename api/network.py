"""Illustrative phase scenario. It does not control or verify live dispatch."""
PHASES = ('A', 'B', 'C')


def valid_phase_inputs(inputs):
    import math
    if set(inputs) != set(PHASES):
        return False
    return all(isinstance(inputs[p].get(key),(int,float)) and math.isfinite(inputs[p][key])
               and (inputs[p][key] >= 0 if key == 'load_kw' else inputs[p][key] > 0)
               for p in PHASES for key in ('load_kw','limit_kw'))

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


def capture_event_network(con, feeder_id, transformer_id=None):
    """Freeze only the synthetic assumptions needed for event phase estimates."""
    import json
    node = (con.execute('SELECT id, label FROM network_transformer WHERE feeder_id=? AND id=?', (feeder_id,transformer_id)).fetchone() if transformer_id else
            con.execute('SELECT id, label FROM network_transformer WHERE feeder_id=? ORDER BY id LIMIT 1', (feeder_id,)).fetchone())
    if node is None:
        return None
    mappings = {}
    for row in con.execute('''SELECT m.home_id,m.verified,m.shares_json FROM network_mapping m
        JOIN home_transformer ht ON ht.home_id=m.home_id AND ht.transformer_id=m.transformer_id
        JOIN home h ON h.id=m.home_id WHERE m.transformer_id=? AND h.feeder_id=?''', (node['id'],feeder_id)):
        try:
            shares = json.loads(row['shares_json'])
        except (ValueError, TypeError):
            continue
        if row['verified'] and isinstance(shares, dict) and valid_mapping(shares):
            mappings[str(row['home_id'])] = shares
    phases = {row['phase']: {'load_kw':row['load_kw'], 'limit_kw':row['limit_kw']}
              for row in con.execute('SELECT * FROM network_phase WHERE transformer_id=?',(node['id'],))}
    assignments={str(row['home_id']):row['transformer_id'] for row in con.execute('''SELECT ht.home_id,ht.transformer_id
        FROM home_transformer ht JOIN home h ON h.id=ht.home_id WHERE h.feeder_id=?''',(feeder_id,))}
    return {'transformer_id': node['id'], 'transformer_label': node['label'], 'mappings': mappings,
            'home_transformers':assignments, 'phase_inputs': phases}


def event_phase_estimate(dispatches, network):
    """Allocate confirmed household backed load using frozen synthetic phase shares."""
    result = {phase: 0.0 for phase in PHASES}
    unknown = 0
    for home in dispatches:
        shares = network['mappings'].get(str(home['home_id']))
        if not isinstance(shares, dict) or not valid_mapping(shares):
            unknown += 1
            continue
        for phase, share in shares.items():
            result[phase] += home['backed_kw'] * share
    return {'estimated_kw': result, 'unmapped_confirmed_homes': unknown}
