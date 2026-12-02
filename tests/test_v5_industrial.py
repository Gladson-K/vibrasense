import uuid

import historian
import modbus
import opcua
import pytest
import timesync


def node():
    return "v5-" + uuid.uuid4().hex[:8]


def test_reference_plc_profiles():
    profiles = modbus.plc_profiles()
    assert "siemens_s7_1200" in profiles
    assert "automationdirect" in profiles
    assert profiles["automationdirect"]["transport"] == "rtu"


def test_modbus_float_and_register_map():
    words = modbus.encode_float(12.5)
    assert modbus.decode_float(words) == 12.5
    snapshot = {"rms_vel": 1.0, "temp": 42.0, "ts": 100.0, "status": "ALARM"}
    registers = modbus.snapshot_registers(snapshot, "v5-node")
    assert len(registers) == 21
    assert registers[18] == 1
    assert registers[19:] == [0, 100]


def test_modbus_frames_are_bounded():
    response = modbus.read_response("v5-node", {"rms_vel": 1.0, "ts": 100.0}, 0, 4)
    tcp = bytes.fromhex(response["tcp_adu"])
    rtu = bytes.fromhex(response["rtu_frame"])
    assert tcp[4:6] == b"\x00\x0b"
    assert rtu[-2:] == modbus.crc16(rtu[:-2]).to_bytes(2, "little")
    with pytest.raises(ValueError):
        modbus.read_response("v5-node", {}, 20, 4)


def test_opcua_tag_provider():
    tree = opcua.tag_tree("v5-node", {"rms_vel": 1.25, "temp": 40.0, "status": "WATCH"})
    assert tree["endpoint"].startswith("opc.tcp://")
    assert any(tag["browse_name"] == "RmsVelocity" and tag["value"] == 1.25 for tag in tree["tags"])
    assert any(tag["browse_name"] == "Status" and tag["value"] == "WATCH" for tag in tree["tags"])


def test_historian_exports(tmp_path):
    rows = [{"ts": 1.0, "node_id": "v5-node,a", "rms_vel": 1.5, "temp": 40.0}]
    text = historian.csv_text(rows)
    assert "node_id" in text
    line = historian.influx_line(rows)
    assert line.startswith("vibrasense,node=v5-node\\,a")
    target = historian.write_csv(tmp_path / "export.csv", rows)
    assert target.read_text(encoding="utf-8") == text
    assert historian.grafana_plugin_manifest()["id"] == "vibrasense-local-datasource"


def test_ntp_offset_and_drift_monitor():
    result = timesync.ntp_offset(100.0, 100.2, 100.3, 100.4)
    assert result["offset_ms"] == pytest.approx(50.0)
    assert result["delay_ms"] == pytest.approx(300.0)
    monitor = timesync.DriftMonitor()
    assert monitor.observe("v5-node", result)["status"] == "OK"
    assert monitor.observe("v5-node", {"offset_ms": 500.0, "delay_ms": 10.0})["status"] == "DRIFT"
