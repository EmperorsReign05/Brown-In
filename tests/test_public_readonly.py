import ledger
from fastapi.testclient import TestClient
from api.main import app


def test_public_fallback_blocks_changes_for_two_visitors_and_keeps_read_only_what_ifs(client,monkeypatch):
    eid=client.post('/events',json={'forecast_deficit_kw':.1}).json()['event_id']
    path=f'/events/{eid}'
    with ledger.connect() as con:
        before=con.total_changes
        initial=con.execute('SELECT status,proposal_json FROM event WHERE id=?',(int(eid[2:]),)).fetchone()
        assert initial['status']=='draft' and initial['proposal_json'] is None
    monkeypatch.setenv('BROWNIN_PUBLIC_READ_ONLY','1')
    with TestClient(app) as second:
        for visitor in (client,second):
            assert visitor.get('/healthz').json()['public_read_only'] is True
            assert visitor.get(path+'/proposal').status_code==200
            for url,body in [('/events',{}),(path+'/approve',{}),(path+'/step',{}),
                             (path+'/abort',{}),('/homes/H-0001/skip',{}),
                             ('/homes/H-0001/equipment',{}),('/homes/H-0001/commissioning',{'item':'consent','checked':True}),
                             (path+'/inject-fault',{'type':'stale_telemetry','count':1})]:
                result=visitor.post(url,json=body,headers={'Origin':'http://localhost:5173'})
                assert result.status_code==403,(url,result.text)
                assert result.headers['access-control-allow-origin']=='http://localhost:5173'
            assert visitor.post('/battery/compare',json={'profile':'lead_acid'}).status_code==200
            assert visitor.get('/feeders').status_code==200
        assert client.get(path+'/proposal').status_code==200
    with ledger.connect() as con:
        after=con.execute('SELECT status,proposal_json FROM event WHERE id=?',(int(eid[2:]),)).fetchone()
        assert tuple(after)==tuple(initial)
        assert con.execute('SELECT count(*) FROM dispatch').fetchone()[0]==0
        assert con.execute('SELECT count(*) FROM receipt').fetchone()[0]==0


def test_local_mode_remains_interactive(client,monkeypatch):
    monkeypatch.delenv('BROWNIN_PUBLIC_READ_ONLY',raising=False)
    assert client.get('/healthz').json()['public_read_only'] is False
    assert client.post('/events',json={}).status_code==200
