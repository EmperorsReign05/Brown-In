import pytest


@pytest.mark.parametrize('weather',['sunny','cloudy'])
def test_daytime_recharge_window(client, weather):
    event = client.post('/events',json={'feeder_id':'F-12','solar_scenario':weather}).json()
    path = '/events/' + event['event_id']
    client.get(path+'/proposal').raise_for_status()
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    state = client.post(path+'/close').json()
    curve = state['rebound']['curve']
    assert [p['minute'] for p in curve if p['sunny_window']] == list(range(60,180,15))
    projected = state['rebound']['policies']['feeder_aware']
    assert 0 < projected['sunny_inside_kwh'] < projected['grid_kwh']
    for slot in (0,8):
        saved = client.post(path+'/recover',json={'start_slot':slot,'slots':8,'policy':'feeder_aware'}).json()
    assert saved['inside_window_kwh'] == pytest.approx(projected['sunny_inside_kwh'] if weather=='sunny' else 0)
    assert saved['inside_window_kwh'] + saved['outside_window_kwh'] == pytest.approx(projected['grid_kwh'])
    assert client.post(path+'/verify-replay').json()['matched']

def test_variable_surplus_caps_overlap_and_keeps_policy_energy():
    import copy
    from rebound import compare_charging
    from api.renewable import compare_surplus
    projection=compare_charging([{'kwh':.85,'backed_kw':1}], [5]*16,10)
    before=copy.deepcopy(projection)
    result=compare_surplus(projection, [0.5]*16, .25, .5)
    assert projection==before
    for row in result['policies']:
        assert 0 <= row['cloudy_overlap_kwh'] <= row['sunny_overlap_kwh'] <= row['grid_kwh']+1e-9
        assert row['forecast_low_overlap_kwh'] <= row['sunny_overlap_kwh']+1e-9
        assert row['grid_kwh']==pytest.approx(row['sunny_overlap_kwh']+row['outside_sunny_kwh'])
    zero=compare_surplus(projection,[0]*16,0,1)
    assert all(row['sunny_overlap_kwh']==0 for row in zero['policies'])


def test_phase_surplus_overlap_sums_charger_draw_not_phase_baseload():
    from rebound import compare_phase_charging
    from api.renewable import compare_surplus
    profiles={'A':{'load_kw':4,'limit_kw':10},'B':{'load_kw':3,'limit_kw':10},
              'C':{'load_kw':2,'limit_kw':10}}
    projection=compare_phase_charging([{'kwh':.85,'backed_kw':1,'shares':{'A':.5,'B':.5}}],profiles)
    result=compare_surplus(projection,[100]*16,0,.25)
    for row in result['policies']:
        assert row['sunny_overlap_kwh']==pytest.approx(row['grid_kwh'])
        assert row['cloudy_overlap_kwh']==0
        assert row['grid_kwh']==pytest.approx(projection['policies'][row['policy']]['grid_kwh'])


def test_solar_scenario_api_is_read_only_and_validates_signal(client, proposed):
    path='/events/'+proposed
    payload={'surplus_kw':[0]*4+[1]*8+[0]*4, 'cloudy_fraction':.25,'forecast_uncertainty':.5}
    assert client.post(path+'/renewable-comparison',json=payload).status_code==409
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    client.post(path+'/close').raise_for_status()
    before=client.get(path+'/state').json()
    result=client.post(path+'/renewable-comparison',json=payload)
    assert result.status_code==200 and len(result.json()['policies'])==3
    assert client.get(path+'/state').json()==before
    assert client.post(path+'/renewable-comparison',json={**payload,'surplus_kw':[1]*15}).status_code==422
    assert client.post(path+'/renewable-comparison',json={**payload,'surplus_kw':[-1]*16}).status_code==422
    assert client.post(path+'/renewable-comparison',json={**payload,'cloudy_fraction':1.5}).status_code==422
    assert client.post(path+'/verify-replay').json()['matched']


def test_solar_comparison_accepts_phase_projection(client):
    eid=client.post('/events',json={'target_phase':'A','forecast_deficit_kw':.2}).json()['event_id']
    path='/events/'+eid
    client.get(path+'/proposal').raise_for_status()
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    client.post(path+'/close').raise_for_status()
    result=client.post(path+'/renewable-comparison',json={'surplus_kw':[5]*16}).json()
    assert result['kind']=='phase'
    assert all(row['phase_peaks_kw'] is not None for row in result['policies'])
