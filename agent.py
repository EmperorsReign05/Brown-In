import json, os
STATE = 'agent_state.json'
def load():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {'homes': {}}
def save(state):
    json.dump(state, open(STATE, 'w'), indent=2)
def signoff(home_id, model, battery_age):
    s = load(); s['homes'][str(home_id)] = {'model': model, 'battery_age': battery_age, 'checked': True}; save(s); return s['homes'][str(home_id)]
