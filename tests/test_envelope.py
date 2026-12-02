import pytest
from envelope import eligible
P={'turn_cap':8,'soc_k':1,'soc_est_sigma':.07,'floor':.3}

@pytest.mark.parametrize('patch,soc,turns,reason',[
    ({'medical':True},.9,0,'MEDICAL_PROTECTED'),
    ({'skipped':True},.9,0,'HOUSEHOLD_SKIPPED'),
    ({},.37,0,'LOW_SOC_RESERVE'),
    ({},.9,8,'TURN_CAP_REACHED'),
    ({'last_telemetry_ts':879},.9,0,'STALE_TELEMETRY'),
    ({'enrolled':False},.9,0,'NOT_ENROLLED'),
    ({},.9,0,'OK'),
])
def test_reasons(patch,soc,turns,reason):
    h={'enrolled':True,'medical':False,'skipped':False,'cap_kwh':1.8,'last_telemetry_ts':1000}|patch
    ok,code=eligible(h,soc,turns,P,.19,1,now=1000)
    assert code==reason and ok==(reason=='OK')

def test_fresh_boundary():
    h={'enrolled':True,'medical':False,'cap_kwh':1.8,'last_telemetry_ts':880}
    assert eligible(h,.9,0,P,.19,1,now=1000)[0]
