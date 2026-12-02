import json
import time
import uuid

import pytest

pytest.importorskip("flask")

import db
import thermal
from app import app


def test_thermal_api_endpoints():
    frame_node = "v6a-" + uuid.uuid4().hex[:8]
    trend_node = "v6b-" + uuid.uuid4().hex[:8]
    client = app.test_client()
    frame = [25.0] * (thermal.MLX_ROWS * thermal.MLX_COLS)
    frame[45] = 50.0
    posted = client.post("/api/thermal/hotspots", json={"node": frame_node, "ambient_c": 25.0, "frame": frame})
    assert posted.status_code == 200
    assert posted.get_json()["hotspot_count"] == 1
    hotspots = client.get(f"/api/thermal/hotspots?node={frame_node}").get_json()
    assert hotspots["max_c"] == 50.0
    for day in range(8):
        db.insert_thermal(trend_node, time.time() - (7 - day) * 86400, {
            "ambient_c": 25.0,
            "max_c": 63.0 + day,
            "hotspot_count": 0,
            "hotspot_json": json.dumps([]),
        })
    trend = client.get(f"/api/thermal/trend?node={trend_node}&threshold_c=80").get_json()
    assert trend["alarm"]["state"] == "WATCH"
    pt100 = client.get("/api/thermal/pt100?resistance_ohm=100").get_json()
    assert pt100["temp_c"] == pytest.approx(0.0, abs=0.001)
    report = client.get("/api/thermal/report?minutes=10080")
    assert report.status_code == 200
    assert report.mimetype == "application/pdf"
    assert report.data.startswith(b"%PDF-1.4")
