import pytest
import thermal


def test_mlx_frame_and_hotspots():
    frame = [25.0] * (thermal.MLX_ROWS * thermal.MLX_COLS)
    frame[10] = 45.0
    result = thermal.hotspots(frame, 25.0)
    assert result["hotspot_count"] == 1
    assert result["hotspots"][0]["row"] == 0
    assert result["hotspots"][0]["col"] == 10
    assert result["absolute_limit_c"] == 40.0
    with pytest.raises(ValueError):
        thermal.parse_mlx_frame([1.0, 2.0])


def test_thermal_trend_and_projection():
    series = [(day * 86400.0, 50.0 + day) for day in range(8)]
    trend = thermal.rate_of_rise(series)
    assert trend["rate_c_per_hour"] == pytest.approx(1.0 / 24.0)
    crossing = thermal.predict_threshold_crossing(series, 80.0)
    assert crossing["status"] == "projected"
    assert crossing["lead_days"] >= 7.0


def test_thermal_alarm_watch_and_overdue():
    series = [(day * 86400.0, 63.0 + day) for day in range(8)]
    alarm = thermal.thermal_alarm(series, 25.0, 80.0)
    assert alarm["state"] == "WATCH"
    overdue = thermal.thermal_alarm([(0.0, 81.0), (86400.0, 82.0)], 25.0, 80.0)
    assert overdue["state"] == "ALARM"


def test_pt100_and_max31865():
    assert thermal.pt100_temperature(100.0) == pytest.approx(0.0, abs=0.001)
    assert thermal.pt100_temperature(138.5055) == pytest.approx(100.0, abs=0.1)
    reading = thermal.max31865_resistance(0x7FFF)
    assert reading["resistance_ohm"] == pytest.approx(429.99, abs=0.01)
    assert reading["fault"] is False
    assert thermal.max31865_resistance(0x8001)["fault"] is True


def test_pdf_and_report_rows():
    rows = [
        {"node_id": "b", "max_c": 70.0, "hotspot_count": 1, "terminal_temp_c": 65.0},
        {"node_id": "a", "max_c": 60.0, "hotspot_count": 0, "terminal_temp_c": 55.0},
        {"node_id": "b", "max_c": 75.0, "hotspot_count": 2, "terminal_temp_c": None},
    ]
    report = thermal.report_rows(rows)
    assert report[0]["node_id"] == "a"
    assert report[1]["max_c"] == 75.0
    assert report[1]["hotspot_total"] == 3
    pdf = thermal.weekly_report_pdf(rows)
    assert pdf.startswith(b"%PDF-1.4")
    assert pdf.rstrip().endswith(b"%%EOF")
