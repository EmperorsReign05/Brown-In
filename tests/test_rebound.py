import pytest
from rebound import reconnection_curve

def test_staggered_peak():
    r=reconnection_curve([.2]*40)
    assert r['staggered_rebound_peak_kw']<r['unstaggered_rebound_peak_kw']
    assert sum(p['staggered_rebound_kw'] for p in r['curve'])==pytest.approx(sum(p['unstaggered_rebound_kw'] for p in r['curve']))

def test_empty_rebound():
    assert reconnection_curve([])['staggered_rebound_peak_kw']==0

def test_charging_policies_conserve_energy_and_respect_headroom():
    from rebound import compare_charging
    homes = [{'kwh': 0.85, 'backed_kw': 1.0}] * 4
    result = compare_charging(homes, [10, 10, 9, 9], 10)
    assert result['battery_debt_kwh'] == pytest.approx(4)
    for metrics in result['policies'].values():
        assert metrics['grid_kwh'] * .9 + metrics['remaining_kwh'] == pytest.approx(4)
    policies = result['policies']
    assert policies['immediate']['grid_kwh'] == pytest.approx(4)
    assert policies['staggered']['grid_kwh'] == pytest.approx(2.5)
    assert policies['feeder_aware']['grid_kwh'] == pytest.approx(.5)
    assert policies['feeder_aware']['overload_minutes'] == 0
    assert policies['immediate']['overload_minutes'] == 60

def test_phase_charging_respects_all_phase_headrooms_and_conserves_energy():
    from rebound import compare_phase_charging, CHARGE_EFFICIENCY
    homes=[{'kwh':.85, 'backed_kw':2, 'shares':{'A':.5,'B':.5}},
           {'kwh':.85, 'backed_kw':2, 'shares':{'C':1}}]
    inputs={'A':{'load_kw':12,'limit_kw':10},
            'B':{'load_kw':5,'limit_kw':10},
            'C':{'load_kw':5,'limit_kw':10}}
    result=compare_phase_charging(homes,inputs)
    for name,row in result['policies'].items():
        assert row['grid_kwh'] * CHARGE_EFFICIENCY + row['remaining_kwh'] == pytest.approx(2)
    first=result['curve'][0]
    assert first['feeder_aware']['A'] == pytest.approx(12)
    assert first['feeder_aware']['B'] == pytest.approx(5)
    assert result['policies']['feeder_aware']['overload_minutes'] > 0
    for point in result['curve']:
        for phase in ('A','B','C'):
            assert point['feeder_aware'][phase] <= max(point['baseline_phases_kw'][phase],point['limits_kw'][phase])+1e-9

def test_individual_charging_efficiencies_and_power_caps():
    from rebound import compare_charging
    homes=[{'kwh':.8,'backed_kw':1,'discharge_efficiency':.8,'charge_efficiency':.8,'max_charge_kw':.4},
           {'kwh':.9,'backed_kw':1,'discharge_efficiency':.9,'charge_efficiency':.9,'max_charge_kw':.3}]
    result=compare_charging(homes,[0]*16,10)
    assert result['battery_debt_kwh']==pytest.approx(2)
    assert result['grid_required_kwh']==pytest.approx(1/.8+1/.9)
    assert result['policies']['immediate']['peak_kw']==pytest.approx(.7)
    assert result['policies']['immediate']['grid_kwh'] == pytest.approx(result['grid_required_kwh'])
    assert result['policies']['immediate']['remaining_kwh']==pytest.approx(0,abs=1e-9)
    short=compare_charging(homes,[0]*4,10)['policies']['immediate']
    assert short['grid_kwh']==pytest.approx(.7)
    assert short['remaining_kwh']==pytest.approx(2-.4*.8-.3*.9)

def test_deadline_projection_tracks_each_home_and_preserves_unknowns():
    from rebound import compare_charging
    homes=[{'id':1,'kwh':.85,'backed_kw':1},
           {'id':2,'kwh':.85,'backed_kw':1},
           {'id':3,'kwh':.85,'backed_kw':1}]
    result=compare_charging(homes,[0]*16,10,{'1':60,'2':240})
    deadlines=result['policies']['immediate']['deadlines']
    assert (deadlines['known'],deadlines['unknown'],deadlines['met'],deadlines['missed'])==(2,1,1,1)
    assert deadlines['homes'][0]['home']=='H-0001'
    assert deadlines['homes'][0]['remaining_kwh']==pytest.approx(.1)
    assert deadlines['homes'][1]['met'] is True


def test_phase_deadline_projection_handles_existing_overload():
    from rebound import compare_phase_charging
    inputs={p:{'load_kw':12,'limit_kw':10} for p in ('A','B','C')}
    homes=[{'home_id':1,'kwh':.85,'backed_kw':1,'shares':{'A':1}}]
    result=compare_phase_charging(homes,inputs,{'1':15})
    row=result['policies']['feeder_aware']['deadlines']['homes'][0]
    assert row['met'] is False and row['remaining_kwh']==pytest.approx(1)
