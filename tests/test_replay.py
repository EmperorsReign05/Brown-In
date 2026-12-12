from api import replay
import ledger


def test_retries_and_offline_replay(client, proposed):
    path = f'/events/{proposed}'
    client.post(path + '/approve').raise_for_status()
    key = {'Idempotency-Key': 'one'}
    one = client.post(path + '/step', headers=key).json()
    assert client.post(path + '/step', headers=key).json() == one
    two = client.post(path + '/step', headers={'Idempotency-Key':'two'}).json()
    assert two['step_index'] == 2
    homes = client.get('/homes').json()['homes']
    hid = next(h['id'] for h in homes if h['dispatched'])
    for _ in range(2):
        client.post(f'/homes/{hid}/skip', headers=key).raise_for_status()
    client.post(path + '/inject-fault', json={'type':'gateway_loss','count':1}).raise_for_status()
    for _ in range(2):
        client.post(path + '/close', headers=key).raise_for_status()
    bundle = client.get(path + '/replay-package').json()
    assert [a['action'] for a in bundle['actions']] == ['propose','approve','step','step','skip','fault','close']
    with ledger.connect() as db:
        assert db.execute('SELECT skip_count FROM consent WHERE home_id=?',(int(hid[2:]),)).fetchone()[0] == 1
    check = client.post(path + '/verify-replay').json()
    assert check['matched'], check
    assert check['original'] == check['replayed']
    bundle['actions'].pop(2)
    assert replay.verify(bundle)['first_difference']


def test_recovery_carries_charge_into_next_event(client, proposed):
    import pytest
    path = f'/events/{proposed}'
    client.post(path + '/approve').raise_for_status()
    client.post(path + '/step').raise_for_status()
    closed = client.post(path + '/close').json()
    body = {'policy':'feeder_aware', 'start_slot':0, 'slots':2}
    first = client.post(path + '/recover', json=body).json()
    assert first['grid_kwh'] > 0
    assert first['remaining_kwh'] + .9 * first['grid_kwh'] == pytest.approx(closed['battery_debt_kwh'])
    assert client.post(path + '/recover', json=body).json() == first
    assert client.post(path + '/recover', json={**body,'slots':1}).status_code == 409
    assert client.post(path + '/recover', json={**body,'policy':'immediate','start_slot':2}).status_code == 409
    for row in first['homes']:
        lost = row['ordinary_minutes'] - row['brownin_minutes']
        assert lost == pytest.approx(row['remaining_kwh'] * .85 * 60 / row['load_kw'], abs=1e-8)
    check = client.post(path + '/verify-replay').json()
    assert check['matched'], check
    new = client.post('/events',json={'feeder_id':'F-12'}).json()['event_id']
    client.get(f'/events/{new}/proposal').raise_for_status()
    with ledger.connect() as con:
        start = con.execute('SELECT clock FROM event WHERE id=?',(int(new[2:]),)).fetchone()[0]
        assert start == con.execute('SELECT clock FROM event WHERE id=?',(int(proposed[2:]),)).fetchone()[0]
        for row in first['homes']:
            assert con.execute('SELECT soc_est FROM home WHERE id=?',(int(row['home'][2:]),)).fetchone()[0] == pytest.approx(row['soc_est'])
    assert client.post(path + '/recover',json={**body,'start_slot':2}).status_code == 409
