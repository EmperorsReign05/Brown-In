import pytest


def test_profiles_use_explicit_capacity_factors_and_efficiencies(client):
    base={'capacity_kwh':2, 'soc':.8, 'reserve':.3, 'uncertainty':.07,
          'backed_kw':.2, 'usable_fraction':.8, 'temperature_factor':1,
          'duration_hours':1}
    lead=client.post('/battery/compare',json={**base,'profile':'lead_acid'}).json()
    lithium=client.post('/battery/compare',json={**base,'profile':'lithium_ion'}).json()
    assert lead['eligible'] and lithium['eligible']
    assert lead['effective_capacity_kwh']==pytest.approx(1.6)
    assert lead['backup_minutes']==pytest.approx((.8-.07-.3)*1.6*.8/.2*60)
    assert lead['grid_recharge_kwh']==pytest.approx(.2/(.8*.85))
    assert lithium['backup_minutes'] > lead['backup_minutes']
    degraded=client.post('/battery/compare',json={**base,'profile':'lead_acid','temperature_factor':.6}).json()
    assert degraded['backup_minutes'] < lead['backup_minutes']


def test_unknown_and_low_charge_do_not_produce_positive_eligibility(client):
    unknown=client.post('/battery/compare',json={'profile':'unknown'}).json()
    assert not unknown['eligible'] and 'backup_minutes' not in unknown
    low=client.post('/battery/compare',json={'profile':'lead_acid','soc':.36}).json()
    assert not low['eligible'] and low['backup_minutes']==0
    power=client.post('/battery/compare',json={'profile':'lead_acid','backed_kw':.6}).json()
    assert not power['eligible'] and 'discharge limit' in power['reason']
    assert client.post('/battery/compare',json={'profile':'other'}).status_code==422
    assert client.post('/battery/compare',json={'profile':'lead_acid','temperature_factor':0}).status_code==422


def test_battery_comparison_does_not_modify_households_or_events(client):
    before=client.get('/homes?feeder_id=F-12').json()
    client.post('/battery/compare',json={'profile':'lead_acid'}).raise_for_status()
    client.post('/battery/compare',json={'profile':'unknown'}).raise_for_status()
    assert client.get('/homes?feeder_id=F-12').json()==before
