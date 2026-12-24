from api.network import phase_scenario

def test_phase_shortage_and_mapping_uncertainty():
    homes = [{'id': 1, 'backed_kw': 3}, {'id': 2, 'backed_kw': 6},
             {'id': 3, 'backed_kw': 100}, {'id': 4, 'backed_kw': 50}]
    mappings = {1: {'verified': True, 'shares': {'A': 1}},
                2: {'verified': True, 'shares': {'A': .5, 'B': .5}},
                3: {'verified': False, 'shares': {'A': 1}},
                4: {'verified': True, 'shares': {'A': .8, 'B': .8}}}
    result = phase_scenario(homes, {'A': 20, 'B': 9, 'C': 8},
                            {'A': 10, 'B': 10, 'C': 10}, mappings)
    a, b, c = result['phases']
    assert (a['shortage_kw'], a['mapped_backed_kw'], a['remaining_kw']) == (10, 6, 4)
    assert (b['shortage_kw'], b['mapped_backed_kw']) == (0, 3)
    assert c['mapped_backed_kw'] == 0
    assert result['unknown_or_unverified_homes'] == 2

def test_network_api_is_synthetic_and_feeder_specific(client):
    result = client.get('/feeders/F-12/network').json()
    assert result['label'] == '[SIM]' and result['feeder_id'] == 'F-12'
    assert result['unknown_or_unverified_homes'] > 0
    assert client.get('/feeders/missing/network').status_code == 404
