import csv
import io
import re
from pathlib import Path

FIELD_ORDER = ("ts", "node_id", "rms_vel", "peak", "crest", "kurt", "cur_rms", "temp", "b1", "b2", "b3")


def _escape_tag(value):
    text = str(value)
    return re.sub(r"([ ,=])", r"\\\1", text)


def csv_text(rows):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=FIELD_ORDER, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({field: row.get(field, "") for field in FIELD_ORDER})
    return output.getvalue()


def write_csv(path, rows):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(csv_text(rows), encoding="utf-8")
    return target


def influx_line(rows, measurement="vibrasense"):
    lines = []
    for row in rows:
        node = _escape_tag(row.get("node_id", "unknown"))
        fields = []
        for field in FIELD_ORDER:
            if field in ("ts", "node_id"):
                continue
            value = row.get(field)
            if value is None:
                continue
            fields.append("%s=%s" % (field, float(value)))
        if not fields:
            continue
        timestamp = int(float(row.get("ts", 0)) * 1_000_000_000)
        lines.append("%s,node=%s %s %d" % (_escape_tag(measurement), node, ",".join(fields), timestamp))
    return "\n".join(lines)


def grafana_plugin_manifest():
    return {
        "id": "vibrasense-local-datasource",
        "type": "datasource",
        "name": "VibraSense Local",
        "metrics": True,
        "annotations": False,
        "alerting": False,
        "backend": False,
        "routes": [{"path": "api/telemetry", "method": "GET"}],
        "binding": "127.0.0.1",
    }
