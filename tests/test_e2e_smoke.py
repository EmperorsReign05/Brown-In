"""One complete deterministic local demonstration through the public API."""

from datetime import datetime, timedelta

def test_demo_event(client,proposed):
    assert client.get('/healthz').json()['ok'] is True
    assert client.post(f'/events/{proposed}/approve').json()['status']=='running'
    for i in range(4):
        r=client.post(f'/events/{proposed}/step')
        assert r.status_code==200
    assert r.json()['status']=='closed'
    assert client.get('/receipts/verify').json()['valid']
    assert client.get(f'/events/{proposed}/safety-case').json()['rebound_comparison']


def test_recent_events_preserve_the_request_window_and_delivery(client):
    assert client.get('/events').json()['events'] == []
    event = client.post('/events', json={'solar_scenario': 'sunny'}).json()['event_id']
    client.get(f'/events/{event}/proposal').raise_for_status()
    client.post(f'/events/{event}/approve').raise_for_status()
    client.post(f'/events/{event}/step').raise_for_status()
    delivery = client.post(f'/events/{event}/close').json()['delivery']
    row, = client.get('/events').json()['events']
    assert row['outcome'] == 'Partial'
    assert datetime.fromisoformat(row['request_end']) - datetime.fromisoformat(row['start']) == timedelta(hours=1)
    assert row['delivered_kwh'] == sum(delivery['interval_kw']) / 4
    assert row['participating_homes'] > 0
    assert row['replay_available']

    declined = client.post('/events', json={'feeder_id': 'F-08'}).json()['event_id']
    client.get(f'/events/{declined}/proposal').raise_for_status()
    row, = client.get('/events?feeder_id=F-08').json()['events']
    assert (row['outcome'], row['delivered_kwh'], row['replay_available']) == ('Declined', None, False)
    client.post(f'/events/{declined}/abort').raise_for_status()
    assert client.get('/events?feeder_id=F-08').json()['events'][0]['outcome'] == 'Aborted'
    assert client.get('/events').json()['events'][0]['event_id'] == event
    assert client.post(f'/events/{event}/verify-replay').json()['matched']
