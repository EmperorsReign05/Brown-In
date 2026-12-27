"""SQLite operational ledger and privacy-safe, append-only receipt chain."""
import hashlib
import json
import math
import os
import sqlite3
from contextlib import contextmanager
from contextvars import ContextVar

DB = os.getenv('BROWNIN_DB', os.path.join(os.path.dirname(__file__), '..', 'brownin-live.db'))
SESSION_DB = ContextVar('brownin_session_db', default=None)
RECEIPT_FIELDS = ('id', 'dispatch_id', 'home_id', 'kwh_shifted', 'minutes', 'soc_before', 'soc_after', 'turns_after', 'credit', 'prev_hash', 'receipt_hash')

@contextmanager
def connect(path=None):
    con = sqlite3.connect(path or SESSION_DB.get() or DB, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()

def init_db(path=None):
    with connect(path) as con:
        create_schema(con)
        seed_feeders(con)
        seed_network(con)

def create_schema(con):
    con.executescript('''
    CREATE TABLE IF NOT EXISTS home (id INTEGER PRIMARY KEY, feeder_id TEXT, enrolled INTEGER, medical INTEGER, language TEXT, inverter_model TEXT, battery_type TEXT, battery_nameplate_kwh REAL, battery_age_months INTEGER, backed_share REAL);
    CREATE TABLE IF NOT EXISTS device (id INTEGER PRIMARY KEY, home_id INTEGER, key_id TEXT, last_heartbeat TEXT, relay_state TEXT, fw_version TEXT);
    CREATE TABLE IF NOT EXISTS event (id INTEGER PRIMARY KEY, feeder_id TEXT, start TEXT, end TEXT, forecast_deficit_kw REAL, status TEXT, approved_by TEXT);
    CREATE TABLE IF NOT EXISTS dispatch (id INTEGER PRIMARY KEY, event_id INTEGER, home_id INTEGER, wave INTEGER, commanded_at TEXT, acked_at TEXT, released_at TEXT, release_reason TEXT);
    CREATE TABLE IF NOT EXISTS telemetry (device_id INTEGER, ts TEXT, soc_est REAL, relay_state TEXT, backed_kw REAL);
    CREATE TABLE IF NOT EXISTS receipt (id INTEGER PRIMARY KEY, dispatch_id INTEGER, kwh_shifted REAL, minutes REAL, soc_before REAL, soc_after REAL, turns_after INTEGER, signature TEXT);
    CREATE TABLE IF NOT EXISTS consent (home_id INTEGER PRIMARY KEY, version TEXT, accepted_at TEXT, skip_count INTEGER);
    CREATE TABLE IF NOT EXISTS feeder (id TEXT PRIMARY KEY, risk TEXT, deficit_kw REAL, base_kw REAL, seed INTEGER);
    CREATE TABLE IF NOT EXISTS home_equipment (home_id INTEGER PRIMARY KEY, inverter_status TEXT, rooftop_solar INTEGER, reserve_fraction REAL);
    CREATE TABLE IF NOT EXISTS network_transformer (id TEXT PRIMARY KEY, feeder_id TEXT NOT NULL, state_name TEXT NOT NULL, discom_name TEXT NOT NULL, substation_name TEXT NOT NULL, label TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS home_transformer (home_id INTEGER PRIMARY KEY, transformer_id TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS network_phase (transformer_id TEXT NOT NULL, phase TEXT NOT NULL, load_kw REAL NOT NULL, limit_kw REAL NOT NULL, PRIMARY KEY(transformer_id,phase));
    CREATE TABLE IF NOT EXISTS network_mapping (home_id INTEGER PRIMARY KEY, transformer_id TEXT NOT NULL, verified INTEGER NOT NULL, shares_json TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS replay_start (event_id INTEGER PRIMARY KEY, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS replay_action (id INTEGER PRIMARY KEY, event_id INTEGER, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS request_result (scope TEXT, token TEXT, response TEXT, PRIMARY KEY(scope, token));
        CREATE TABLE IF NOT EXISTS snapshot (id INTEGER PRIMARY KEY, event_id INTEGER, payload TEXT);
    CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, event_id INTEGER, type TEXT, payload TEXT, ts REAL);
    CREATE TABLE IF NOT EXISTS ticket (id INTEGER PRIMARY KEY, home_id INTEGER, event_id INTEGER, status TEXT DEFAULT 'urgent', relay_state TEXT DEFAULT 'closed', due_ts REAL);
    CREATE TABLE IF NOT EXISTS commissioning (home_id INTEGER, item TEXT, checked INTEGER, PRIMARY KEY(home_id,item));
    ''')
    # Older databases enforced one transformer per feeder. Preserve existing rows.
    for index in con.execute("PRAGMA index_list('network_transformer')").fetchall():
        if index['unique'] and [row['name'] for row in con.execute(f"PRAGMA index_info('{index['name']}')")] == ['feeder_id']:
            con.execute('CREATE TABLE network_transformer_new (id TEXT PRIMARY KEY, feeder_id TEXT NOT NULL, state_name TEXT NOT NULL, discom_name TEXT NOT NULL, substation_name TEXT NOT NULL, label TEXT NOT NULL)')
            con.execute('INSERT INTO network_transformer_new SELECT id,feeder_id,state_name,discom_name,substation_name,label FROM network_transformer')
            con.execute('DROP TABLE network_transformer')
            con.execute('ALTER TABLE network_transformer_new RENAME TO network_transformer')
            break
    columns = {
        'home': {'critical_backup':'INTEGER NOT NULL DEFAULT 0', 'soc_est':'REAL DEFAULT 0.9', 'soc_true':'REAL DEFAULT 0.9', 'turns':'INTEGER DEFAULT 0', 'skipped':'INTEGER DEFAULT 0', 'backed_kw':'REAL DEFAULT 0.2', 'last_telemetry_ts':'REAL', 'exclusion_reason':'TEXT', 'cap_kwh':'REAL DEFAULT 1.8', 'base_kw':'REAL DEFAULT 0.4', 'online':'INTEGER DEFAULT 1', 'reach':'REAL DEFAULT 1'},
        'event': {'max_wave_kw':'REAL', 'max_active_kw':'REAL', 'deadline_snapshot_json':'TEXT', 'profile_model':'INTEGER DEFAULT 0', 'battery_snapshot_json':'TEXT', 'equipment_guard':'INTEGER DEFAULT 0', 'equipment_snapshot_json':'TEXT', 'target_phase':'TEXT', 'network_snapshot_json':'TEXT', 'solar_scenario':'TEXT', 'recovery_json':'TEXT', 'seed':'INTEGER DEFAULT 42', 'step_index':'INTEGER DEFAULT 0', 'wave':'INTEGER DEFAULT 0', 'clock':'REAL', 'proposal_json':'TEXT', 'rebound_json':'TEXT', 'uncertainty':'REAL DEFAULT 0.07'},
        'home_equipment': {'recovery_deadline_minutes':'INTEGER'},
        'dispatch': {'status':"TEXT DEFAULT 'commanded'", 'soc_before':'REAL', 'kwh':'REAL DEFAULT 0', 'minutes':'REAL DEFAULT 0', 'confirmed_at':'REAL'},
        'receipt': {'home_id':'TEXT', 'credit':'REAL DEFAULT 0', 'prev_hash':'TEXT', 'receipt_hash':'TEXT'},
    }
    for table, additions in columns.items():
        existing = {r['name'] for r in con.execute(f'PRAGMA table_info({table})')}
        for name, kind in additions.items():
            if name not in existing:
                con.execute(f'ALTER TABLE {table} ADD COLUMN {name} {kind}')
    con.executescript('''
    CREATE TRIGGER IF NOT EXISTS receipt_no_update BEFORE UPDATE ON receipt BEGIN SELECT RAISE(ABORT, 'append-only receipt'); END;
    CREATE TRIGGER IF NOT EXISTS receipt_no_delete BEFORE DELETE ON receipt BEGIN SELECT RAISE(ABORT, 'append-only receipt'); END;
    CREATE UNIQUE INDEX IF NOT EXISTS one_consent_per_home ON consent(home_id);
    CREATE UNIQUE INDEX IF NOT EXISTS one_receipt_per_dispatch ON receipt(dispatch_id);
    CREATE UNIQUE INDEX IF NOT EXISTS one_dispatch_per_event_home ON dispatch(event_id,home_id);
    ''')


SIM_EPOCH = 1796211000.0

def seed_feeders(con):
    if con.execute('SELECT COUNT(*) FROM home').fetchone()[0]:
        return
    import numpy as np
    from twin import P, homes, event
    for j, (fid, risk, deficit, mean) in enumerate((('F-12','High',30,0.92), ('F-08','Severe',65,0.60), ('F-21','Moderate',15,0.86))):
        p = P(seed=42+j, soc0_mean=mean)
        rng = np.random.default_rng(p.seed)
        h = homes(rng,p); ev = event(rng,p,h)
        con.execute('INSERT OR IGNORE INTO feeder VALUES(?,?,?,?,?)',(fid,risk,deficit,float(h['base'].sum()),p.seed))
        for i in range(p.n_homes):
            hid = j*500+i+1
            soc = float(ev['soc0'][i])
            est = float(np.clip(soc+ev['soc_err'][i],0,1))
            con.execute('''INSERT INTO home(id,feeder_id,enrolled,medical,language,battery_type,battery_age_months,battery_nameplate_kwh,backed_share,soc_est,soc_true,turns,skipped,backed_kw,last_telemetry_ts,cap_kwh,base_kw,reach)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''', (hid,fid,int(h['enr'][i]),int(h['med'][i]),'en',('lead_acid','lithium_ion',None)[i%3],(12+(i%6)*12) if i%3!=2 else None,float(h['cap'][i]),float(h['phi'][i]),est,soc,int(rng.integers(0,5)),int(ev['skip'][i]),float(h['base'][i]*h['phi'][i]),SIM_EPOCH,float(h['cap'][i]),float(h['base'][i]),1.0 if ev['reach_u'][i]<p.reach else 0.0))
            con.execute("INSERT INTO device(id,home_id,relay_state) VALUES(?,?,'closed')",(hid,hid))


def seed_network(con):
    """Expand legacy topology once; later edits and missing phase data persist."""
    for feeder in con.execute('SELECT id FROM feeder ORDER BY id').fetchall():
        fid=feeder['id']
        first='SIM-T-'+fid
        second='SIM-T2-'+fid
        if not con.execute('SELECT 1 FROM network_transformer WHERE id=?',(first,)).fetchone():
            con.execute('INSERT INTO network_transformer VALUES(?,?,?,?,?,?)',
                (first,fid,'Synthetic state','Synthetic DISCOM','Illustrative substation','Transformer 1 [SIM]'))
            sample=con.execute('SELECT id,base_kw FROM home WHERE feeder_id=? ORDER BY id LIMIT 60',(fid,)).fetchall()
            total=con.execute('SELECT COUNT(*) FROM home WHERE feeder_id=?',(fid,)).fetchone()[0]
            base=sum(h['base_kw'] for h in con.execute('SELECT base_kw FROM home WHERE feeder_id=? ORDER BY id LIMIT ?', (fid,total//2)))
            for phase,fraction in zip(('A','B','C'),(.45,.30,.25)):
                con.execute('INSERT INTO network_phase VALUES(?,?,?,?)',(first,phase,base*fraction,base/3))
            for i,home in enumerate(sample):
                if i%10:
                    con.execute('INSERT INTO network_mapping VALUES(?,?,?,?)',
                        (home['id'],first,1,json.dumps({('A','B','C')[i%3]:1.0})))
        if con.execute('SELECT 1 FROM network_transformer WHERE id=?',(second,)).fetchone():
            continue
        con.execute('INSERT INTO network_transformer VALUES(?,?,?,?,?,?)',
            (second,fid,'Synthetic state','Synthetic DISCOM','Illustrative substation','Transformer 2 [SIM]'))
        homes=con.execute('SELECT id,base_kw FROM home WHERE feeder_id=? ORDER BY id',(fid,)).fetchall()
        midpoint=len(homes)//2
        for i,home in enumerate(homes):
            node=first if i<midpoint else second
            existing=con.execute('SELECT transformer_id FROM network_mapping WHERE home_id=?',(home['id'],)).fetchone()
            assigned=(existing['transformer_id'] if existing and con.execute('SELECT 1 FROM network_transformer WHERE id=? AND feeder_id=?',(existing['transformer_id'],fid)).fetchone() else node)
            con.execute('INSERT OR IGNORE INTO home_transformer VALUES(?,?)',(home['id'],assigned))
            # Preserve all legacy phase choices and unknowns for the first 60 homes.
            if i>=60 and i%10 and not existing:
                con.execute('INSERT INTO network_mapping VALUES(?,?,?,?)',
                    (home['id'],node,1,json.dumps({('A','B','C')[i%3]:1.0})))
        base=sum(home['base_kw'] for home in homes[midpoint:])
        for phase,fraction in zip(('A','B','C'),(.45,.30,.25)):
            con.execute('INSERT INTO network_phase VALUES(?,?,?,?)',
                        (second,phase,base*fraction,base/3))


def digest(row):
    payload = {k:row[k] for k in RECEIPT_FIELDS if k != 'receipt_hash'}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def append_receipt(con, dispatch, home):
    if not dispatch['confirmed_at'] or dispatch['kwh'] <= 0:
        return
    if con.execute('SELECT 1 FROM receipt WHERE dispatch_id=?',(dispatch['id'],)).fetchone():
        return
    prev = con.execute('SELECT receipt_hash FROM receipt ORDER BY id DESC LIMIT 1').fetchone()
    rid = con.execute('SELECT COALESCE(MAX(id),0)+1 FROM receipt').fetchone()[0]
    soc_after=home['soc_est']
    if not isinstance(soc_after,(int,float)) or not math.isfinite(soc_after) or not 0 <= soc_after <= 1:
        soc_after=None
    row = dict(id=rid,dispatch_id=dispatch['id'],home_id=f"H-{home['id']:04d}", kwh_shifted=dispatch['kwh'],minutes=dispatch['minutes'],soc_before=dispatch['soc_before'],soc_after=soc_after,turns_after=home['turns']+1,credit=round(dispatch['kwh']*8,6),prev_hash=prev[0] if prev else '0'*64)
    row['receipt_hash']=digest(row)
    con.execute(f"INSERT INTO receipt({','.join(RECEIPT_FIELDS)}) VALUES({','.join('?' for _ in RECEIPT_FIELDS)})", tuple(row[k] for k in RECEIPT_FIELDS))
    con.execute('UPDATE home SET turns=turns+1 WHERE id=?',(home['id'],))

def export_receipts(con):
    return [dict(r) for r in con.execute(f"SELECT {','.join(RECEIPT_FIELDS)} FROM receipt ORDER BY id")]

def verify_receipts(con):
    rows=export_receipts(con); prev='0'*64
    for row in rows:
        if row['prev_hash'] != prev or digest(row) != row['receipt_hash']:
            return {'valid':False,'checked':len(rows)}
        prev=row['receipt_hash']
    return {'valid':True,'checked':len(rows)}
