import time
import uuid

import pytest

pytest.importorskip("flask")

import db
from app import app


def test_industrial_api_endpoints():
    target = "v5-" + uuid.uuid4().hex[:8]
    client = app.test_client()
    profiles = client.get("/api/industrial/profiles").get_json()
    assert "siemens_s7_1200" in profiles["profiles"]
    db.insert_telemetry(target, time.time(), {"rms_vel": 2.0, "temp": 41.0, "b1": 0.1, "b2": 0.2, "b3": 0.3})
    modbus_result = client.get(f"/api/industrial/modbus/{target}?start=0&count=2").get_json()
    assert len(modbus_result["registers"]) == 2
    tags = client.get(f"/api/industrial/opcua/tags?node={target}").get_json()
    assert tags["node"] == target
    exported = client.get(f"/api/historian/export?node={target}&format=influx")
    assert exported.status_code == 200
    assert "vibrasense" in exported.get_data(as_text=True)
    drift = client.post("/api/time/drift", json={
        "node": target,
        "client_transmit_ts": 100.0,
        "server_receive_ts": 100.2,
        "server_transmit_ts": 100.3,
        "client_receive_ts": 100.4,
    }).get_json()
    assert drift["status"] == "OK"


def test_industrial_link_requires_loopback():
    client = app.test_client()
    rejected = client.post("/api/industrial/links", json={
        "profile": "siemens_s7_1200",
        "kind": "modbus",
        "endpoint": "10.0.0.5:502",
    })
    assert rejected.status_code == 400
