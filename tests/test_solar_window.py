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
