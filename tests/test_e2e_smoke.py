"""One complete deterministic local demonstration through the public API."""

def test_demo_event(client,proposed):
    assert client.get('/healthz').json()=={'ok':True,'public_read_only':False}
    assert client.post(f'/events/{proposed}/approve').json()['status']=='running'
    for i in range(4):
        r=client.post(f'/events/{proposed}/step')
        assert r.status_code==200
    assert r.json()['status']=='closed'
    assert client.get('/receipts/verify').json()['valid']
    assert client.get(f'/events/{proposed}/safety-case').json()['rebound_comparison']
