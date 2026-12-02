import sqlite3
import pytest
import ledger

def test_chain_privacy_and_tampering(client,proposed):
    client.post(f'/events/{proposed}/approve')
    client.post(f'/events/{proposed}/step')
    client.post(f'/events/{proposed}/close')
    rows=client.get('/receipts').json()['receipts']
    assert rows and client.get('/receipts/verify').json()=={'valid':True,'checked':len(rows)}
    for row in rows:
        assert set(row)==set(ledger.RECEIPT_FIELDS)
        assert row['home_id'].startswith('H-') and row['kwh_shifted']>0
        assert not {'name','phone','address','email'} & row.keys()
    credits=client.get('/credits').json()
    assert credits['total_credit']==sum(r['credit'] for r in rows)
    with ledger.connect() as con:
        with pytest.raises(sqlite3.IntegrityError): con.execute('UPDATE receipt SET credit=999 WHERE id=1')
    # Simulate an attacker bypassing DB append-only protection.
    with ledger.connect() as con:
        con.execute('DROP TRIGGER receipt_no_update')
        con.execute('UPDATE receipt SET credit=999 WHERE id=1')
    assert client.get('/receipts/verify').json()['valid'] is False
