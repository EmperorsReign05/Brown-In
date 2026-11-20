"""One complete, offline demonstration path through the public API."""
from fastapi.testclient import TestClient

from api.main import app


def test_demo_event_can_be_created_reviewed_approved_and_stopped():
    client = TestClient(app)
    assert client.get('/healthz').json() == {'ok': True}

    created = client.post('/events', json={'feeder_id': 'F-DEMO', 'forecast_deficit_kw': 30})
    assert created.status_code == 200
    event_id = created.json()['event_id']

    proposal = client.get(f'/events/{event_id}/proposal')
    assert proposal.status_code == 200
    assert proposal.json()['status'] == 'proposed'
    assert proposal.json()['checks']['soc_lower_bound_ok'] > 0

    assert client.post(f'/events/{event_id}/approve').json()['status'] == 'approved'
    assert client.get(f'/events/{event_id}/state').json()['status'] == 'approved'
    assert client.post(f'/events/{event_id}/abort').json()['status'] == 'aborted'
    assert client.get(f'/events/{event_id}/state').json()['status'] == 'aborted'
