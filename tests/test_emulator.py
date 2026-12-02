import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from emulator import Gateway

def test_relay_closes_on_gateway_loss():
    g = Gateway(1)
    assert g.command(open_relay=True) is True
    assert g.relay_state == 'open'
    g.fail()
    assert g.relay_state == 'closed'
    assert g.is_closed_on_loss()


def test_zero_reach_refuses_command_without_changing_relay():
    g = Gateway(1, reach=0)
    assert g.command(open_relay=True) is False
    assert g.relay_state == 'closed'


def test_ghost_relief_and_wave_compensation(client,proposed):
    import ledger
    initial=client.post(f'/events/{proposed}/approve').json()
    with ledger.connect() as con:
        actual=con.execute("SELECT SUM(h.backed_kw) FROM dispatch d JOIN home h ON h.id=d.home_id WHERE d.status='relay_confirmed_open'").fetchone()[0]
        assert initial['relief_kw']==actual
        assert con.execute("SELECT COUNT(*) FROM dispatch WHERE status='unreachable'").fetchone()[0]>0
    r=client.post(f'/events/{proposed}/inject-fault',json={'type':'gateway_loss','count':15})
    assert r.json()['count']==15
    dropped=client.get(f'/events/{proposed}/state').json()
    assert dropped['relief_kw']<initial['relief_kw']
    stepped=client.post(f'/events/{proposed}/step').json()
    assert stepped['wave']==2 and stepped['relief_kw']>dropped['relief_kw']
    assert len(client.get('/faults').json()['tickets'])==15
    with ledger.connect() as con:
        assert not con.execute("SELECT 1 FROM device d JOIN home h ON d.home_id=h.id WHERE h.online=0 AND d.relay_state!='closed'").fetchone()


def test_no_ack_means_zero(client,proposed):
    import ledger
    with ledger.connect() as con: con.execute('UPDATE home SET reach=0')
    r=client.post(f'/events/{proposed}/approve').json()
    assert r['relief_kw']==0 and r['status']=='approved'
    assert client.get('/receipts').json()['receipts']==[]
