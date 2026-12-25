import pytest
import ledger


@pytest.mark.parametrize('guard',[False, True])
def test_proposal_excludes_missing_future_and_invalid_live_data(client,guard):
    with ledger.connect() as con:
        con.execute("UPDATE home SET enrolled=0 WHERE feeder_id='F-12'")
        con.execute("UPDATE home SET enrolled=1,medical=0,skipped=0,online=1,battery_type='lead_acid',turns=0,soc_est=.95,cap_kwh=2,backed_kw=.2 WHERE id BETWEEN 1 AND 4")
        con.execute('UPDATE home SET last_telemetry_ts=NULL WHERE id=1')
        con.execute('UPDATE home SET last_telemetry_ts=? WHERE id=2',(ledger.SIM_EPOCH+172800,))
        con.execute('UPDATE home SET soc_est=1.1 WHERE id=3')
        con.execute('UPDATE home SET online=0 WHERE id=4')
        for hid in range(1,5):
            con.execute("INSERT OR REPLACE INTO home_equipment(home_id,inverter_status,rooftop_solar,reserve_fraction) VALUES(?,'compatible',0,.3)",(hid,))
    eid=client.post('/events',json={'equipment_guard':guard,'forecast_deficit_kw':.1,'solar_scenario':'sunny'}).json()['event_id']
    proposal=client.get(f'/events/{eid}/proposal').json()
    assert proposal['eligible_homes']==0
    assert proposal['recommended_action']=='refuse_unsafe'
    assert proposal['exclusions']['TELEMETRY_UNKNOWN']==1
    assert proposal['exclusions']['TELEMETRY_FUTURE']==1
    assert proposal['exclusions']['BATTERY_DATA_INVALID']==1
    assert proposal['exclusions']['GATEWAY_OFFLINE']==1
    assert client.post(f'/events/{eid}/approve').status_code==409
