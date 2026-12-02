import json
import os
import subprocess
import sys
import time
from functools import wraps

import alerts
import audit
import auth
import db
import fleet
import historian
import i18n
import modbus
import models
import opcua
import paths
import snmp
import thermal
import timesync
from flask import Flask, Response, jsonify, render_template_string, request
from validation import valid_node_id

ROOT = paths.project_root()
if str(ROOT / "ml") not in sys.path:
    sys.path.insert(0, str(ROOT / "ml"))

import review
import rul
from high_freq import bearing_frequencies

app = Flask(__name__)
scorer = models.Scorer()
alert_router = alerts.AlertRouter([alerts.MemoryTransport()])
drift_monitor = timesync.DriftMonitor()
RUL_MODEL = None

INDEX = """
<!doctype html><title>{{ title }}</title>
<h1>{{ title }}</h1>
<label>Language
<select id="lang">
{% for language in languages %}<option value="{{ language }}">{{ language }}</option>{% endfor %}
</select>
</label>
<div id="machines">connecting...</div>
<h2>Alarms</h2><ul id="alarms"></ul>
<script>
const lang = new URLSearchParams(location.search).get("lang") || "en";
document.getElementById("lang").value = lang;
document.getElementById("lang").addEventListener("change", e => {
  location.search = "?lang=" + e.target.value;
});
function renderMachines(machines) {
  const root = document.getElementById("machines");
  root.replaceChildren();
  machines.forEach(m => {
    const line = document.createElement("div");
    const name = document.createElement("b");
    name.textContent = m.node_id;
    line.append(name, document.createTextNode(" " + m.status + " last seen: " + new Date(m.last_seen*1000).toLocaleTimeString()));
    root.appendChild(line);
  });
}
function renderAlarms(alarms) {
  const root = document.getElementById("alarms");
  root.replaceChildren();
  alarms.forEach(a => {
    const item = document.createElement("li");
    item.textContent = a.node_id + " [" + a.state + "] " + a.reason + " - " + new Date(a.ts*1000).toLocaleString();
    root.appendChild(item);
  });
}
const es = new EventSource("/stream");
es.onmessage = e => {
  const d = JSON.parse(e.data);
  renderMachines(d.machines);
  renderAlarms(d.alarms);
};
</script>
"""


def current_role():
    if os.environ.get("VIBRASENSE_AUTH_ENABLED", "0") != "1":
        return "admin"
    return auth.role_from_headers(request.headers, default=os.environ.get("VIBRASENSE_ROLE", "viewer"))


def require(action):
    def decorator(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            role = current_role()
            if not auth.allowed(role, action):
                audit.append(role, action, request.path, "denied")
                return jsonify({"error": "forbidden"}), 403
            return fn(*args, **kwargs)
        return wrapped
    return decorator


@app.route("/")
def index():
    language = request.args.get("lang", "en")
    return render_template_string(
        INDEX,
        title=i18n.translate(language, "dashboard_title"),
        languages=i18n.available_languages(),
    )


@app.route("/api/i18n/<language>")
def api_i18n(language):
    return jsonify(i18n.load(language))


@app.route("/api/machines")
@require("read")
def api_machines():
    return jsonify(db.machines())


@app.route("/api/telemetry")
@require("read")
def api_telemetry():
    node = request.args.get("node")
    if not valid_node_id(node):
        return jsonify({"error": "invalid node"}), 400
    try:
        minutes = int(request.args.get("minutes", 60))
    except ValueError:
        return jsonify({"error": "invalid minutes"}), 400
    if not 1 <= minutes <= 10080:
        return jsonify({"error": "minutes out of range"}), 400
    return jsonify(db.recent(node, minutes))


@app.route("/api/alarms")
@require("read")
def api_alarms():
    ack = request.args.get("ack")
    if ack is not None:
        if ack not in ("0", "1"):
            return jsonify({"error": "invalid ack"}), 400
        ack = int(ack)
    return jsonify(db.list_alarms(ack))


@app.route("/api/alarms/<int:aid>/ack", methods=["POST"])
@require("ack")
def api_ack(aid):
    db.conn().execute("UPDATE alarms SET ack=1 WHERE id=?", (aid,))
    db.conn().commit()
    audit.append(current_role(), "ack", str(aid))
    return jsonify({"ok": True})


@app.route("/api/models/retrain", methods=["POST"])
@require("retrain")
def api_retrain():
    payload = request.get_json(silent=True) or {}
    node = payload.get("node", "ALL")
    if node == "ALL":
        nodes = [m["node_id"] for m in db.machines()]
    elif valid_node_id(node):
        nodes = [node]
    else:
        return jsonify({"error": "invalid node"}), 400
    script = ROOT / "ml" / "train_baseline.py"
    logs = []
    ok = True
    for item in nodes:
        result = subprocess.run(
            [sys.executable, str(script), "--node", item],
            capture_output=True,
            text=True,
            cwd=str(ROOT),
        )
        ok = ok and result.returncode == 0
        logs.append((result.stdout + result.stderr)[-2000:])
    audit.append(current_role(), "retrain", node, "ok" if ok else "failed")
    return jsonify({"ok": ok, "log": "\n".join(logs)}), 200 if ok else 500


@app.route("/api/health")
@require("read")
def api_health():
    return jsonify({
        "db": True,
        "time": time.time(),
        "nodes": len(db.machines()),
        "models_loaded": sorted(scorer.aes.keys()),
        "languages": i18n.available_languages(),
    })


@app.route("/api/bearing-frequencies")
@require("read")
def api_bearing_frequencies():
    try:
        rpm = float(request.args["rpm"])
        ball_dia = float(request.args["ball_dia_mm"])
        pitch_dia = float(request.args["pitch_dia_mm"])
        balls = int(request.args["balls"])
        angle = float(request.args.get("contact_angle_deg", 0))
    except (KeyError, ValueError):
        return jsonify({"error": "invalid bearing parameters"}), 400
    try:
        return jsonify(bearing_frequencies(rpm, ball_dia, pitch_dia, balls, angle))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/fleet/import", methods=["POST"])
@require("onboard")
def api_fleet_import():
    payload = request.get_json(silent=True) or {}
    text = payload.get("csv") or request.get_data(as_text=True)
    try:
        rows = fleet.parse_csv(text)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    for row in rows:
        db.upsert_node(row["node_id"])
    audit.append(current_role(), "fleet_import", "%d nodes" % len(rows))
    return jsonify({
        "imported": len(rows),
        "hierarchy": fleet.hierarchy(rows),
        "qr": {row["node_id"]: fleet.qr_payload(row["node_id"]) for row in rows},
    })


@app.route("/api/alerts/test", methods=["POST"])
@require("manage_users")
def api_alert_test():
    payload = request.get_json(silent=True) or {}
    node = payload.get("node")
    state = payload.get("state", "WATCH")
    reason = payload.get("reason", "manual test")
    language = payload.get("language", "en")
    if not valid_node_id(node) or state not in snmp.SEVERITY_CODE:
        return jsonify({"error": "invalid alert parameters"}), 400
    ok = alert_router.publish(node, state, reason, language=language)
    audit.append(current_role(), "alert_test", node, "ok" if ok else "failed")
    return jsonify({"ok": ok, "messages": len(alert_router.transports[0].messages)})


@app.route("/api/snmp/trap")
@require("read")
def api_snmp_trap():
    node = request.args.get("node")
    state = request.args.get("state", "OK")
    if not valid_node_id(node) or state not in snmp.SEVERITY_CODE:
        return jsonify({"error": "invalid trap parameters"}), 400
    return jsonify(snmp.health_trap(node, state))


def latest_snapshot(node):
    rows = db.recent(node, 1440)
    if not rows:
        return None
    row = rows[-1]
    machines = {item["node_id"]: item for item in db.machines()}
    row["status"] = machines.get(node, {}).get("status", "learning")
    return row


def valid_local_endpoint(endpoint):
    if not isinstance(endpoint, str) or not endpoint:
        return False
    return any(token in endpoint for token in ("127.0.0.1", "localhost", "opc.tcp://127.0.0.1"))


@app.route("/api/industrial/profiles")
@require("read")
def api_industrial_profiles():
    return jsonify({"profiles": modbus.plc_profiles(), "links": db.list_industrial_links()})


@app.route("/api/industrial/links", methods=["POST"])
@require("export")
def api_industrial_link():
    payload = request.get_json(silent=True) or {}
    profile = payload.get("profile")
    kind = payload.get("kind")
    endpoint = payload.get("endpoint")
    enabled = bool(payload.get("enabled", False))
    if profile not in modbus.PLC_PROFILES or kind not in ("modbus", "opcua", "historian"):
        return jsonify({"error": "invalid industrial link"}), 400
    if not valid_local_endpoint(endpoint):
        return jsonify({"error": "endpoint must be loopback-only"}), 400
    db.upsert_industrial_link(profile, kind, endpoint, enabled)
    audit.append(current_role(), "industrial_link", profile, "ok", kind=kind, endpoint=endpoint)
    return jsonify({"ok": True, "profile": profile, "kind": kind, "endpoint": endpoint, "enabled": enabled})


@app.route("/api/industrial/modbus/<node_id>")
@require("read")
def api_modbus(node_id):
    if not valid_node_id(node_id):
        return jsonify({"error": "invalid node"}), 400
    snapshot = latest_snapshot(node_id)
    if snapshot is None:
        return jsonify({"error": "no telemetry"}), 404
    try:
        start = int(request.args.get("start", 0))
        count = int(request.args.get("count", 2))
        profile = request.args.get("profile", "siemens_s7_1200")
        return jsonify(modbus.read_response(node_id, snapshot, start, count, profile))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/industrial/opcua/tags")
@require("read")
def api_opcua_tags():
    node = request.args.get("node")
    if not valid_node_id(node):
        return jsonify({"error": "invalid node"}), 400
    snapshot = latest_snapshot(node)
    if snapshot is None:
        return jsonify({"error": "no telemetry"}), 404
    return jsonify(opcua.tag_tree(node, snapshot))


@app.route("/api/historian/export")
@require("export")
def api_historian_export():
    node = request.args.get("node")
    if not valid_node_id(node):
        return jsonify({"error": "invalid node"}), 400
    try:
        minutes = int(request.args.get("minutes", 1440))
    except ValueError:
        return jsonify({"error": "invalid minutes"}), 400
    if not 1 <= minutes <= 10080:
        return jsonify({"error": "minutes out of range"}), 400
    rows = db.recent(node, minutes)
    fmt = request.args.get("format", "csv")
    if fmt == "csv":
        return Response(historian.csv_text(rows), mimetype="text/csv")
    if fmt == "influx":
        return Response(historian.influx_line(rows), mimetype="text/plain")
    return jsonify({"error": "invalid export format"}), 400


@app.route("/api/time/drift", methods=["GET", "POST"])
@require("retrain")
def api_time_drift():
    if request.method == "GET":
        return jsonify({"samples": db.list_time_drift()})
    payload = request.get_json(silent=True) or {}
    node = payload.get("node")
    if not valid_node_id(node):
        return jsonify({"error": "invalid node"}), 400
    try:
        measurement = timesync.ntp_offset(
            float(payload["client_transmit_ts"]),
            float(payload["server_receive_ts"]),
            float(payload["server_transmit_ts"]),
            float(payload["client_receive_ts"]),
        )
    except (KeyError, ValueError):
        return jsonify({"error": "invalid timestamps"}), 400
    sample = drift_monitor.observe(node, measurement)
    db.save_time_drift(node, sample["offset_ms"], sample["delay_ms"], sample["status"])
    audit.append(current_role(), "time_sync", node, sample["status"])
    return jsonify(sample)


@app.route("/api/thermal/hotspots", methods=["GET", "POST"])
@require("read")
def api_thermal_hotspots():
    if request.method == "POST":
        if not auth.allowed(current_role(), "onboard"):
            return jsonify({"error": "forbidden"}), 403
        payload = request.get_json(silent=True) or {}
        node = payload.get("node")
        if not valid_node_id(node):
            return jsonify({"error": "invalid node"}), 400
        try:
            frame = payload.get("frame")
            ambient_c = float(payload["ambient_c"])
            result = thermal.hotspots(frame, ambient_c, float(payload.get("base_delta_c", 15.0)))
        except (KeyError, TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400
        max_c = max((spot["temp_c"] for spot in result["hotspots"]), default=ambient_c)
        db.upsert_node(node)
        db.insert_thermal(node, time.time(), {
            "ambient_c": result["ambient_c"],
            "max_c": max_c,
            "hotspot_count": result["hotspot_count"],
            "hotspot_json": json.dumps(result["hotspots"]),
            "status": "WATCH" if result["hotspot_count"] else "OK",
        })
        audit.append(current_role(), "thermal_frame", node, "ok")
        return jsonify({"node": node, **result})
    node = request.args.get("node")
    if not valid_node_id(node):
        return jsonify({"error": "invalid node"}), 400
    rows = db.recent_thermal(node, 1440)
    if not rows:
        return jsonify({"error": "no thermal readings"}), 404
    latest = rows[-1]
    return jsonify({
        "node": node,
        "ts": latest["ts"],
        "ambient_c": latest["ambient_c"],
        "max_c": latest["max_c"],
        "hotspot_count": latest["hotspot_count"],
        "hotspots": json.loads(latest["hotspot_json"] or "[]"),
        "terminal_temp_c": latest["terminal_temp_c"],
        "status": latest["status"],
    })


@app.route("/api/thermal/trend")
@require("read")
def api_thermal_trend():
    node = request.args.get("node")
    if not valid_node_id(node):
        return jsonify({"error": "invalid node"}), 400
    rows = db.recent_thermal(node, 10080)
    if not rows:
        return jsonify({"error": "no thermal readings"}), 404
    series = [(row["ts"], row["max_c"]) for row in rows]
    threshold = float(request.args.get("threshold_c", 80.0))
    return jsonify({
        "node": node,
        "samples": len(rows),
        "trend": thermal.rate_of_rise(series),
        "crossing": thermal.predict_threshold_crossing(series, threshold),
        "alarm": thermal.thermal_alarm(series, rows[-1]["ambient_c"] or 25.0, threshold),
    })


@app.route("/api/thermal/pt100")
@require("read")
def api_thermal_pt100():
    try:
        temperature = thermal.pt100_temperature(float(request.args["resistance_ohm"]))
    except (KeyError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"resistance_ohm": float(request.args["resistance_ohm"]), "temp_c": temperature})


@app.route("/api/thermal/report")
@require("read")
def api_thermal_report():
    try:
        minutes = int(request.args.get("minutes", 10080))
    except ValueError:
        return jsonify({"error": "invalid minutes"}), 400
    if not 1 <= minutes <= 43200:
        return jsonify({"error": "minutes out of range"}), 400
    pdf = thermal.weekly_report_pdf(db.thermal_report(minutes))
    response = Response(pdf, mimetype="application/pdf")
    response.headers["Content-Disposition"] = "inline; filename=vibrasense-thermal-report.pdf"
    return response


def current_rul_model():
    global RUL_MODEL
    if RUL_MODEL is not None:
        return RUL_MODEL
    configured = os.environ.get("VIBRASENSE_RUL_MODEL")
    path = paths.model_dir() / "rul_model.json" if not configured else configured
    if not os.path.exists(path):
        return None
    RUL_MODEL = rul.load_model(path)
    return RUL_MODEL


@app.route("/api/rul/predict", methods=["POST"])
@require("read")
def api_rul_predict():
    model = current_rul_model()
    if model is None:
        return jsonify({"error": "RUL model not loaded"}), 503
    payload = request.get_json(silent=True) or {}
    row = payload.get("features", payload)
    if not isinstance(row, dict):
        return jsonify({"error": "features must be an object"}), 400
    prediction = model.predict(row)
    audit.append(current_role(), "rul_predict", row.get("node_id", ""), "ok")
    return jsonify(prediction)


@app.route("/api/rul/explain", methods=["POST"])
@require("read")
def api_rul_explain():
    model = current_rul_model()
    if model is None:
        return jsonify({"error": "RUL model not loaded"}), 503
    payload = request.get_json(silent=True) or {}
    row = payload.get("features", payload)
    if not isinstance(row, dict):
        return jsonify({"error": "features must be an object"}), 400
    return jsonify(model.explain(row))


@app.route("/api/model-review", methods=["POST"])
@require("retrain")
def api_model_review():
    payload = request.get_json(silent=True) or {}
    try:
        result = review.monthly_review(
            payload.get("train", []),
            payload.get("live", []),
            payload.get("actual"),
            payload.get("predicted"),
        )
    except (TypeError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400
    audit.append(current_role(), "model_review", "", "ok", retrain=result["recommend_retrain"])
    return jsonify(result)


@app.route("/stream")
@require("read")
def stream():
    def gen():
        while True:
            try:
                yield "data: " + json.dumps({"machines": db.machines(), "alarms": db.list_alarms()}) + "\n\n"
            except Exception:
                pass
            time.sleep(2)
    return Response(gen(), mimetype="text/event-stream")


if __name__ == "__main__":
    import ingest
    scorer.load_autoencoders()
    broker = os.environ.get("MQTT_BROKER", "127.0.0.1")
    ing = ingest.Ingestor(broker=broker, on_telemetry=scorer.on_telemetry)
    ing.start()
    app.run(host=os.environ.get("VIBRASENSE_HOST", "127.0.0.1"), port=5000, threaded=True)
