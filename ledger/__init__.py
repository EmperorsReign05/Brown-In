import json, sqlite3, os

DB = os.path.join(os.path.dirname(__file__), '..', 'brownin.db')

def init_db(path=DB):
    con = sqlite3.connect(path)
    con.executescript('''
    CREATE TABLE IF NOT EXISTS home (id INTEGER PRIMARY KEY, feeder_id TEXT, enrolled INTEGER, medical INTEGER, language TEXT, inverter_model TEXT, battery_type TEXT, battery_nameplate_kwh REAL, battery_age_months INTEGER, backed_share REAL);
    CREATE TABLE IF NOT EXISTS device (id INTEGER PRIMARY KEY, home_id INTEGER, key_id TEXT, last_heartbeat TEXT, relay_state TEXT, fw_version TEXT);
    CREATE TABLE IF NOT EXISTS event (id INTEGER PRIMARY KEY, feeder_id TEXT, start TEXT, end TEXT, forecast_deficit_kw REAL, status TEXT, approved_by TEXT);
    CREATE TABLE IF NOT EXISTS dispatch (id INTEGER PRIMARY KEY, event_id INTEGER, home_id INTEGER, wave INTEGER, commanded_at TEXT, acked_at TEXT, released_at TEXT, release_reason TEXT);
    CREATE TABLE IF NOT EXISTS telemetry (device_id INTEGER, ts TEXT, soc_est REAL, relay_state TEXT, backed_kw REAL);
    CREATE TABLE IF NOT EXISTS receipt (id INTEGER PRIMARY KEY, dispatch_id INTEGER, kwh_shifted REAL, minutes REAL, soc_before REAL, soc_after REAL, turns_after INTEGER, signature TEXT);
    CREATE TABLE IF NOT EXISTS consent (home_id INTEGER, version TEXT, accepted_at TEXT, skip_count INTEGER);
    ''')
    con.commit(); con.close()

def write_receipt(dispatch_id, kwh_shifted, minutes, soc_before, soc_after, turns_after, signature='unsigned'):
    con = sqlite3.connect(DB); con.execute('INSERT INTO receipt(dispatch_id,kwh_shifted,minutes,soc_before,soc_after,turns_after,signature) VALUES(?,?,?,?,?,?,?)',
        (dispatch_id,kwh_shifted,minutes,soc_before,soc_after,turns_after,signature)); con.commit(); con.close()
