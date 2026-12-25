import pytest

from api.utility_response import compare_response


def test_response_delay_begins_at_first_shortfall_and_is_capped():
    result = compare_response(10, [10, 4, 2, 12, 8], 5, 15)
    assert [r['shortfall_kw'] for r in result['intervals']] == [0, 6, 8, 0, 2]
    assert [r['response_kw'] for r in result['intervals']] == [0, 0, 5, 0, 2]
    assert result['shortfall_kwh'] == pytest.approx(4)
    assert result['response_kwh'] == pytest.approx(1.75)
    assert result['remaining_kwh'] == pytest.approx(2.25)
    assert result['covered_minutes'] == 45


def test_zero_response_and_no_shortfall():
    no_response=compare_response(10,[5,0],0,0)
    assert no_response['remaining_kwh']==pytest.approx(no_response['shortfall_kwh'])
    assert no_response['response_kwh']==0
    no_gap=compare_response(10,[10,11],10,0)
    assert no_gap['remaining_kwh']==0 and no_gap['response_kwh']==0
    assert no_gap['covered_minutes']==30


@pytest.mark.parametrize('phase',[None,'A'])
def test_response_api_is_read_only_and_validated(client, phase):
    options={'forecast_deficit_kw':.2}
    if phase: options['target_phase']=phase
    eid=client.post('/events',json=options).json()['event_id']
    path=f'/events/{eid}'
    assert client.post(path+'/utility-response',json={'capacity_kw':2,'delay_minutes':15}).status_code==409
    client.get(path+'/proposal').raise_for_status()
    client.post(path+'/approve').raise_for_status()
    client.post(path+'/step').raise_for_status()
    before=client.get(path+'/state').json()
    result=client.post(path+'/utility-response',json={'capacity_kw':2,'delay_minutes':15})
    assert result.status_code==200 and len(result.json()['intervals'])==1
    assert client.get(path+'/state').json()==before
    for invalid in ({'capacity_kw':-1,'delay_minutes':0}, {'capacity_kw':1,'delay_minutes':10}):
        assert client.post(path+'/utility-response',json=invalid).status_code==422
    client.post(path+'/close').raise_for_status()
    assert client.post(path+'/verify-replay').json()['matched']
