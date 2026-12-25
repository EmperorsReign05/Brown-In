import pytest
from api.business_case import calculate


def test_energy_losses_transfers_and_negative_economics():
    result=calculate(30,30/.85,30/(.85*.9),8,8,1,10,100,20,50000,5,5000,30)
    assert result['grid_kwh']==pytest.approx(39.215686)
    assert result['incremental_loss_kwh']==pytest.approx(9.215686)
    base=result['cases'][1]
    assert base['credits']==pytest.approx(240*20)
    assert base['combined_net']==pytest.approx(base['utility_net']+base['aggregator_net']+base['household_net'])
    assert base['combined_net']<0
    assert base['cost_per_firm_kw_year']>0
    assert [row['events'] for row in result['cases']]==[10,20,30]


def test_break_even_and_zero_firm_capacity():
    x=calculate(1,1,1,0,0,0,10,0,1,100,10,0,0)
    assert x['break_even_events']==1
    assert x['cases'][1]['cost_per_firm_kw_year'] is None
    assert calculate(1,1,2,0,10,0,0,0,1,100,10,0,1)['break_even_events'] is None


def test_business_case_uses_completed_event_without_mutating_it(client,proposed,monkeypatch):
    path=f'/events/{proposed}'
    assert client.post(path+'/business-case',json={}).status_code==409
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    closed=client.post(path+'/close').json()
    before=client.get(path+'/state').json()
    monkeypatch.setenv('BROWNIN_PUBLIC_READ_ONLY','1')
    result=client.post(path+'/business-case',json={})
    assert result.status_code==200
    assert result.json()['battery_kwh']==pytest.approx(closed['battery_debt_kwh'])
    assert result.json()['grid_kwh']==pytest.approx(closed['rebound']['grid_required_kwh'])
    assert result.json()['delivered_kwh']>=closed['delivery']['shifted_kwh']
    assert client.get(path+'/state').json()==before
    assert client.post(path+'/business-case',json={'lifetime':0}).status_code==422
