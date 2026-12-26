def test_visitors_are_isolated_and_shared_fallback_is_read_only(client,monkeypatch):
    monkeypatch.setenv('BROWNIN_PUBLIC_READ_ONLY','1')
    monkeypatch.setenv('BROWNIN_ISOLATED_DEMO','1')
    a=client.post('/demo/session').json()['session']
    b=client.post('/demo/session').json()['session']
    assert a!=b
    ha={'X-BrownIn-Session':a}; hb={'X-BrownIn-Session':b}
    assert client.get('/healthz',headers=ha).json()['public_read_only'] is False
    assert client.get('/healthz').json()['public_read_only'] is True
    eid=client.post('/events',json={'forecast_deficit_kw':.1},headers=ha).json()['event_id']
    assert client.get(f'/events/{eid}/proposal',headers=ha).status_code==200
    assert client.post(f'/events/{eid}/approve',headers=ha).status_code==200
    assert client.get(f'/events/{eid}/state',headers=hb).status_code==404
    assert client.get(f'/events/{eid}/state').status_code==404
    assert client.post('/events',json={}).status_code==403
    assert client.get('/feeders',headers=hb).json()['feeders'][1]['event_id'] is None
    c=client.post('/demo/session').json()['session']
    assert client.get(f'/events/{eid}/state',headers={'X-BrownIn-Session':c}).status_code==404
    assert client.get('/feeders',headers={'X-BrownIn-Session':'invalid'}).status_code==410


def test_cors_allows_session_header(client,monkeypatch):
    monkeypatch.setenv('BROWNIN_ISOLATED_DEMO','1')
    response=client.options('/events',headers={'Origin':'http://localhost:5173','Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'X-BrownIn-Session,Content-Type'})
    assert response.status_code==200


def test_isolated_mode_never_allows_shared_writes_even_if_readonly_flag_unset(client,monkeypatch):
    monkeypatch.delenv('BROWNIN_PUBLIC_READ_ONLY',raising=False)
    monkeypatch.setenv('BROWNIN_ISOLATED_DEMO','1')
    assert client.post('/events',json={}).status_code==403
    assert client.get('/healthz').json()['public_read_only'] is True


def test_capacity_and_expiry_fall_back_safely(client,monkeypatch):
    from api import demo_sessions
    monkeypatch.setenv('BROWNIN_ISOLATED_DEMO','1')
    monkeypatch.setattr(demo_sessions,'MAX_SESSIONS',0)
    assert client.post('/demo/session').status_code==503
    assert client.post('/events',json={}).status_code==403
    monkeypatch.setattr(demo_sessions,'MAX_SESSIONS',64)
    token=client.post('/demo/session').json()['session']
    with demo_sessions._lock:
        demo_sessions._sessions[token]['touched']-=demo_sessions.TTL_SECONDS+1
    assert client.get('/feeders',headers={'X-BrownIn-Session':token}).status_code==410


def test_demo_health_and_session_responses_are_not_cached(client, monkeypatch):
    monkeypatch.setenv('BROWNIN_ISOLATED_DEMO', '1')
    creation = client.post('/demo/session')
    token = creation.json()['session']
    for response in (
        creation,
        client.get('/healthz'),
        client.get('/healthz', headers={'X-BrownIn-Session': token}),
        client.get('/healthz', headers={'X-BrownIn-Session': 'expired-example'}),
    ):
        assert response.headers['cache-control'] == 'no-store'
        assert 'X-BrownIn-Session' in response.headers['vary']
