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
    assert [row['events'] for row in result['cases']]==[20,20,20]
    assert [row['delivered_per_event_kwh'] for row in result['cases']]==[15,30,45]
    assert [row['assumed_firm_kw'] for row in result['cases']]==[15,30,45]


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


def test_cost_sensitivity_changes_costs_without_double_counting_transfers():
    args=(30,30/.85,30/(.85*.9),8,8,1,10,100,20,50000,5,5000,30)
    result=calculate(*args, cost_low_factor=.25, cost_high_factor=2)
    low,base,high=result['cost_sensitivity']
    assert low['combined_net'] > base['combined_net'] > high['combined_net']
    assert base['combined_net']==pytest.approx(result['cases'][1]['combined_net'])
    assert base['cost_per_firm_kw_year']==pytest.approx(result['cases'][1]['cost_per_firm_kw_year'])
    changed=calculate(*args[:7], 900, *args[8:], cost_low_factor=.25, cost_high_factor=2)['cost_sensitivity']
    for previous,current in zip(result['cost_sensitivity'],changed):
        assert current['combined_net']==pytest.approx(previous['combined_net'])
        assert current['break_even_events']==pytest.approx(previous['break_even_events'])
        assert current['utility_net']<previous['utility_net'] and current['aggregator_net']>previous['aggregator_net']


def test_business_case_rejects_invalid_cost_ranges(client,proposed):
    assert client.post(f'/events/{proposed}/business-case',json={'cost_low_factor':1.1}).status_code==422
    assert client.post(f'/events/{proposed}/business-case',json={'cost_high_factor':.9}).status_code==422


@pytest.mark.parametrize('dimension,changed,unchanged',[
    ('install','aggregator_net',('utility_net','household_net')),
    ('om','aggregator_net',('utility_net','household_net')),
    ('energy','household_net',('utility_net','aggregator_net')),
    ('wear','household_net',('utility_net','aggregator_net')),
])
def test_individual_cost_sensitivity_isolates_stakeholder(dimension,changed,unchanged):
    result=calculate(30,30/.85,30/(.85*.9),8,8,1,10,100,20,50000,5,5000,30,cost_dimension=dimension)
    low,base,high=result['cost_sensitivity']
    assert low[changed]>base[changed]>high[changed]
    for key in unchanged: assert low[key]==pytest.approx(base[key])==pytest.approx(high[key])
    assert base['combined_net']==pytest.approx(result['cases'][1]['combined_net'])
    for row in (low,base,high):
        assert row['combined_net']==pytest.approx(row['utility_net']+row['aggregator_net']+row['household_net'])


def test_program_size_scales_energy_not_frequency_and_zero_break_even():
    result=calculate(30,30/.85,30/(.85*.9),8,8,1,10,100,20,50000,5,5000,30)
    low,base,high=result['cases']
    assert low['credits']==pytest.approx(base['credits']*.5)
    assert high['loss_cost']==pytest.approx(base['loss_cost']*1.5)
    assert low['fixed_cost']==base['fixed_cost']==high['fixed_cost']
    assert low['service_fees']==base['service_fees']==high['service_fees']
    zero=calculate(0,0,0,0,0,0,0,0,0,0,5,0,0)
    assert zero['break_even_events']==0
    assert all(row['cost_per_firm_kw_year'] is None for row in zero['cases'])


def test_invalid_cost_dimension_is_rejected(client,proposed):
    assert client.post(f'/events/{proposed}/business-case',json={'cost_dimension':'other'}).status_code==422


def test_shared_infrastructure_case_and_downside(client, monkeypatch):
    monkeypatch.setenv('BROWNIN_PUBLIC_READ_ONLY', '1')
    response = client.get('/evidence/commercial-case')
    assert response.status_code == 200
    base, lower, expensive, infrequent, settlement = response.json()['cases']
    assert base['simulated_full_delivery_runs'] == base['runs'] == 5
    assert base['credited_kwh'] == 30
    assert base['worst_interval_kw'] >= 30
    assert base['all_positive']
    assert base['minimum_fee'] == 125
    assert base['maximum_fee'] == 210
    assert base['minimum_events_to_profit'] == 30
    assert settlement['credited_kwh'] == 24
    assert settlement['annual_net']['utility_net'] == pytest.approx(-80)
    assert settlement['recharge_kwh'] == base['recharge_kwh']
    net = base['annual_net']
    assert net['combined_net'] == pytest.approx(net['utility_net'] + net['aggregator_net'] + net['household_net'])
    assert lower['credited_kwh'] < base['credited_kwh']
    assert lower['annual_net']['utility_net'] < 0
    assert not lower['all_positive']
    for downside in (expensive, infrequent):
        assert downside['annual_net']['aggregator_net'] < 0
        assert downside['minimum_fee'] > downside['maximum_fee']
        assert not downside['all_positive']
