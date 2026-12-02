import sqlite3
import threading
import time

from paths import database_path

_local = threading.local()


def conn():
    if not hasattr(_local, "c"):
        path = database_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        _local.c = sqlite3.connect(str(path), check_same_thread=False)
        _local.c.row_factory = sqlite3.Row
        migrate(_local.c)
    return _local.c


def migrate(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS nodes(
      node_id TEXT PRIMARY KEY, name TEXT, machine_class TEXT,
      first_seen REAL, last_seen REAL, status TEXT DEFAULT "learning");
    CREATE TABLE IF NOT EXISTS telemetry(
      id INTEGER PRIMARY KEY AUTOINCREMENT, node_id TEXT, ts REAL,
      rms_vel REAL, peak REAL, crest REAL, kurt REAL,
      cur_rms REAL, temp REAL, b1 REAL, b2 REAL, b3 REAL, flags INTEGER);
    CREATE INDEX IF NOT EXISTS idx_tel ON telemetry(node_id, ts);
    CREATE TABLE IF NOT EXISTS alarms(
      id INTEGER PRIMARY KEY AUTOINCREMENT, node_id TEXT, ts REAL,
      state TEXT, reason TEXT, snapshot TEXT, ack INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS models(
      node_id TEXT, version INTEGER, trained_ts REAL,
      model_path TEXT, data_hash TEXT, PRIMARY KEY(node_id, version));
    CREATE TABLE IF NOT EXISTS industrial_links(
      profile TEXT PRIMARY KEY, kind TEXT, endpoint TEXT,
      enabled INTEGER DEFAULT 0, updated_ts REAL);
    CREATE TABLE IF NOT EXISTS time_drift(
      node_id TEXT PRIMARY KEY, offset_ms REAL, delay_ms REAL,
      status TEXT, ts REAL);
    CREATE TABLE IF NOT EXISTS thermal_readings(
      id INTEGER PRIMARY KEY AUTOINCREMENT, node_id TEXT, ts REAL,
      ambient_c REAL, max_c REAL, hotspot_count INTEGER, hotspot_json TEXT,
      terminal_temp_c REAL, status TEXT);
    CREATE INDEX IF NOT EXISTS idx_thermal ON thermal_readings(node_id, ts);
    """)
    c.commit()


def upsert_node(node_id, ts=None):
    c = conn()
    ts = ts or time.time()
    c.execute("INSERT OR IGNORE INTO nodes(node_id,first_seen,last_seen) VALUES(?,?,?)",
              (node_id, ts, ts))
    c.execute("UPDATE nodes SET last_seen=? WHERE node_id=?", (ts, node_id))
    c.commit()


def insert_telemetry(node_id, ts, d):
    conn().execute(
      "INSERT INTO telemetry(node_id,ts,rms_vel,peak,crest,kurt,cur_rms,temp,b1,b2,b3,flags)"
      " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
      (node_id, ts, d.get("rms_vel"), d.get("peak"), d.get("crest"), d.get("kurt"),
       d.get("cur_rms"), d.get("temp"), d.get("b1"), d.get("b2"), d.get("b3"),
       d.get("flags", 0)))
    conn().commit()


def recent(node_id, minutes=60):
    return [dict(r) for r in conn().execute(
      "SELECT * FROM telemetry WHERE node_id=? AND ts>? ORDER BY ts",
      (node_id, time.time() - minutes * 60)).fetchall()]


def add_alarm(node_id, state, reason, snapshot):
    conn().execute("INSERT INTO alarms(node_id,ts,state,reason,snapshot) VALUES(?,?,?,?,?)",
                   (node_id, time.time(), state, reason, snapshot))
    conn().commit()


def list_alarms(ack=None):
    q = "SELECT * FROM alarms" + (" WHERE ack=?" if ack is not None else "") + " ORDER BY ts DESC LIMIT 500"
    rows = conn().execute(q, (ack,) if ack is not None else ()).fetchall()
    return [dict(r) for r in rows]


def machines():
    return [dict(r) for r in conn().execute("SELECT * FROM nodes").fetchall()]


def upsert_industrial_link(profile, kind, endpoint, enabled=False):
    conn().execute(
        "INSERT INTO industrial_links(profile,kind,endpoint,enabled,updated_ts) VALUES(?,?,?,?,?)"
        " ON CONFLICT(profile) DO UPDATE SET kind=excluded.kind, endpoint=excluded.endpoint,"
        " enabled=excluded.enabled, updated_ts=excluded.updated_ts",
        (profile, kind, endpoint, 1 if enabled else 0, time.time()),
    )
    conn().commit()


def list_industrial_links():
    return [dict(r) for r in conn().execute("SELECT * FROM industrial_links ORDER BY profile").fetchall()]


def save_time_drift(node_id, offset_ms, delay_ms, status):
    conn().execute(
        "INSERT INTO time_drift(node_id,offset_ms,delay_ms,status,ts) VALUES(?,?,?,?,?)"
        " ON CONFLICT(node_id) DO UPDATE SET offset_ms=excluded.offset_ms,"
        " delay_ms=excluded.delay_ms, status=excluded.status, ts=excluded.ts",
        (node_id, offset_ms, delay_ms, status, time.time()),
    )
    conn().commit()


def list_time_drift():
    return [dict(r) for r in conn().execute("SELECT * FROM time_drift ORDER BY node_id").fetchall()]


def insert_thermal(node_id, ts, data):
    conn().execute(
        "INSERT INTO thermal_readings(node_id,ts,ambient_c,max_c,hotspot_count,hotspot_json,terminal_temp_c,status)"
        " VALUES(?,?,?,?,?,?,?,?)",
        (
            node_id,
            ts,
            data.get("ambient_c"),
            data.get("max_c"),
            int(data.get("hotspot_count") or 0),
            data.get("hotspot_json", "[]"),
            data.get("terminal_temp_c"),
            data.get("status", "OK"),
        ),
    )
    conn().commit()


def recent_thermal(node_id, minutes=10080):
    return [dict(r) for r in conn().execute(
        "SELECT * FROM thermal_readings WHERE node_id=? AND ts>? ORDER BY ts",
        (node_id, time.time() - minutes * 60),
    ).fetchall()]


def thermal_report(minutes=10080):
    return [dict(r) for r in conn().execute(
        "SELECT * FROM thermal_readings WHERE ts>? ORDER BY node_id, ts",
        (time.time() - minutes * 60,),
    ).fetchall()]
