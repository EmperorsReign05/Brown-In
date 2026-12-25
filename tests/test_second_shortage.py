import pytest
from api.second_shortage import compare


def test_carries_charge_and_compares_same_second_request():
    homes=[{'soc_after':.5,'capacity':1,'backed_kw':.2,'debt':.2,
            'charge_cap':.2,'charge_efficiency':.9,'discharge_efficiency':.85,'reserve':.3}]
    curve=[{'baseline_kw':1} for _ in range(16)]
    result=compare(homes,curve,1,.2,4)
    immediate,constrained=result['policies']
    assert immediate['debt_kwh']==pytest.approx(.02)
    assert constrained['debt_kwh']==pytest.approx(.2)
    assert immediate['grid_kwh']==pytest.approx(.2)
    assert immediate['above_limit_minutes']==60 and constrained['above_limit_minutes']==0
    assert immediate['eligible_kw']==pytest.approx(.2)
    assert constrained['second_gap_kwh']==pytest.approx(constrained['second_shortfall_kw']*.25)


def test_second_shortage_api_is_read_only_and_validates(client,proposed,monkeypatch):
    path=f'/events/{proposed}'
    assert client.post(path+'/second-shortage',json={}).status_code==409
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    client.post(path+'/close').raise_for_status()
    before=client.get(path+'/state').json()
    monkeypatch.setenv('BROWNIN_PUBLIC_READ_ONLY','1')
    result=client.post(path+'/second-shortage',json={'slots':4,'additional_shortage_kw':5})
    assert result.status_code==200,result.text
    assert result.json()['target_kw']==pytest.approx(before['deficit_kw']+5)
    assert client.get(path+'/state').json()==before
    assert client.post(path+'/second-shortage',json={'slots':17}).status_code==422
    assert client.post(path+'/second-shortage',json={'additional_shortage_kw':-1}).status_code==422
    assert client.post(path+'/verify-replay').json()['matched']


def test_phase_recovery_and_deadlines_count_at_deadline():
    home={'soc_after':.5,'capacity':1,'backed_kw':.2,'debt':.045,
          'charge_cap':.2,'charge_efficiency':.9,'discharge_efficiency':.85,'reserve':.3,
          'shares':{'A':.5,'B':.5},'deadline':15}
    curve=[{'baseline_phases_kw':{'A':1,'B':1,'C':1},'limits_kw':{'A':1,'B':1,'C':2}} for _ in range(16)]
    rows=compare([home],curve,None,.1,4,'A')['policies']
    assert rows[0]['deadlines']=={'met':1,'missed':0,'pending':0,'unknown':0}
    assert rows[1]['deadlines']['missed']==1
    assert rows[0]['eligible_kw']==pytest.approx(.1)
    assert rows[0]['phase_peaks_kw']['A']>1 and rows[1]['phase_peaks_kw']['A']==1
    pending=compare([home],curve,None,.1,0,'A')['policies'][0]['deadlines']
    assert pending['pending']==1


def test_second_shortage_phase_api_keeps_frozen_mapping_and_saved_state(client):
    eid=client.post('/events',json={'target_phase':'A','forecast_deficit_kw':.2}).json()['event_id']
    path=f'/events/{eid}'
    client.get(path+'/proposal').raise_for_status()
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    client.post(path+'/close').raise_for_status()
    before=client.get(path+'/state').json()
    result=client.post(path+'/second-shortage',json={'slots':4,'additional_shortage_kw':.1})
    assert result.status_code==200,result.text
    assert result.json()['target_phase']=='A' and result.json()['policies'][0]['phase_peaks_kw']
    assert result.json()['model_version']=='second-shortage-v1'
    assert client.get(path+'/state').json()==before
    assert client.post(path+'/verify-replay').json()['matched']
