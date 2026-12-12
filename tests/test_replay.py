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
