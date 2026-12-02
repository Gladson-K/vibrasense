import math
import time

MLX_ROWS = 24
MLX_COLS = 32
PT100_A = 3.9083e-3
PT100_B = -5.775e-7


def parse_mlx_frame(values, rows=MLX_ROWS, cols=MLX_COLS):
    frame = [float(value) for value in values]
    if len(frame) != rows * cols:
        raise ValueError("MLX90640 frame must contain %d pixels" % (rows * cols))
    return [frame[index:index + cols] for index in range(0, len(frame), cols)]


def ambient_compensated_limit(ambient_c, base_delta_c=15.0):
    ambient = float(ambient_c)
    if ambient < -40 or ambient > 125:
        raise ValueError("ambient temperature out of range")
    return float(base_delta_c)


def hotspots(values, ambient_c, base_delta_c=15.0, top_n=5):
    matrix = values if values and isinstance(values[0], list) else parse_mlx_frame(values)
    ambient = float(ambient_c)
    delta_limit = ambient_compensated_limit(ambient, base_delta_c)
    spots = []
    for row_index, row in enumerate(matrix):
        for col_index, value in enumerate(row):
            temperature = float(value)
            delta = temperature - ambient
            if delta >= delta_limit:
                spots.append({
                    "row": row_index,
                    "col": col_index,
                    "temp_c": round(temperature, 2),
                    "delta_c": round(delta, 2),
                })
    spots.sort(key=lambda item: item["delta_c"], reverse=True)
    return {
        "ambient_c": ambient,
        "delta_limit_c": delta_limit,
        "absolute_limit_c": round(ambient + delta_limit, 2),
        "hotspots": spots[:int(top_n)],
        "hotspot_count": len(spots),
    }


def rate_of_rise(series, window_s=7 * 86400):
    points = [(float(ts), float(temp)) for ts, temp in series if temp is not None]
    if len(points) < 2:
        return None
    latest = points[-1][0]
    points = [point for point in points if point[0] >= latest - float(window_s)]
    if len(points) < 2:
        return None
    mean_x = sum(point[0] for point in points) / len(points)
    mean_y = sum(point[1] for point in points) / len(points)
    denominator = sum((point[0] - mean_x) ** 2 for point in points)
    if denominator == 0:
        return None
    slope_c_per_s = sum((point[0] - mean_x) * (point[1] - mean_y) for point in points) / denominator
    return {
        "rate_c_per_hour": slope_c_per_s * 3600.0,
        "samples": len(points),
        "window_s": float(window_s),
    }


def predict_threshold_crossing(series, threshold_c, window_s=7 * 86400):
    points = [(float(ts), float(temp)) for ts, temp in series if temp is not None]
    if not points:
        return None
    trend = rate_of_rise(points, window_s=window_s)
    if trend is None:
        return None
    last_ts, last_temp = points[-1]
    threshold = float(threshold_c)
    if last_temp >= threshold:
        return {"status": "overdue", "lead_days": 0.0, "crossing_ts": last_ts}
    if trend["rate_c_per_hour"] <= 0:
        return {"status": "stable", "lead_days": None, "crossing_ts": None}
    hours = (threshold - last_temp) / trend["rate_c_per_hour"]
    crossing_ts = last_ts + hours * 3600.0
    return {
        "status": "projected",
        "lead_days": hours / 24.0,
        "crossing_ts": crossing_ts,
        "rate_c_per_hour": trend["rate_c_per_hour"],
    }


def pt100_temperature(resistance_ohm):
    resistance = float(resistance_ohm)
    if not 50.0 <= resistance <= 400.0:
        raise ValueError("PT100 resistance out of range")
    c = 1.0 - resistance / 100.0
    discriminant = PT100_A ** 2 - 4.0 * PT100_B * c
    if discriminant < 0:
        raise ValueError("invalid PT100 resistance")
    temperature = (-PT100_A + math.sqrt(discriminant)) / (2.0 * PT100_B)
    if not -200.0 <= temperature <= 850.0:
        raise ValueError("PT100 temperature out of range")
    return round(temperature, 3)


def max31865_resistance(raw, reference_ohm=430.0):
    value = int(raw)
    if not 0 <= value <= 0xFFFF:
        raise ValueError("MAX31865 raw value out of range")
    fault = bool(value & 0x8000)
    resistance = (value & 0x7FFF) * float(reference_ohm) / 32768.0
    return {"resistance_ohm": resistance, "fault": fault}


def thermal_alarm(series, ambient_c, threshold_c=80.0, base_delta_c=15.0):
    crossing = predict_threshold_crossing(series, threshold_c)
    if crossing is None:
        return {"state": "OK", "reason": "insufficient thermal history"}
    if crossing["status"] == "overdue":
        return {"state": "ALARM", "reason": "temperature above absolute threshold"}
    if crossing["status"] == "projected" and crossing["lead_days"] is not None and crossing["lead_days"] <= 14.0:
        return {
            "state": "WATCH",
            "reason": "projected threshold crossing in %.1f days" % crossing["lead_days"],
            "crossing": crossing,
        }
    return {"state": "OK", "reason": "thermal trend within envelope", "crossing": crossing}


def report_rows(rows):
    grouped = {}
    for row in rows:
        node = row.get("node_id", "unknown")
        item = grouped.setdefault(node, {
            "node_id": node,
            "samples": 0,
            "max_c": None,
            "hotspot_total": 0,
            "terminal_max_c": None,
        })
        item["samples"] += 1
        if row.get("max_c") is not None:
            item["max_c"] = max(item["max_c"] or float(row["max_c"]), float(row["max_c"]))
        if row.get("terminal_temp_c") is not None:
            item["terminal_max_c"] = max(item["terminal_max_c"] or float(row["terminal_temp_c"]), float(row["terminal_temp_c"]))
        item["hotspot_total"] += int(row.get("hotspot_count") or 0)
    return [grouped[key] for key in sorted(grouped)]


def _pdf_text(value):
    text = str(value).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return text.encode("latin-1", "replace").decode("latin-1")


def build_pdf(title, lines):
    content = ["BT", "/F1 10 Tf", "14 TL", "72 720 Td"]
    for line in [title] + list(lines):
        content.append("(%s) Tj T*" % _pdf_text(line))
    content.append("ET")
    stream = "\n".join(content).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    pdf = b"%PDF-1.4\n%\xE2\xE3\xCF\xD3\n"
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += ("%d 0 obj\n" % index).encode("ascii") + obj + b"\nendobj\n"
    xref_offset = len(pdf)
    pdf += ("xref\n0 %d\n" % (len(objects) + 1)).encode("ascii")
    pdf += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        pdf += ("%010d 00000 n \n" % offset).encode("ascii")
    pdf += ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref_offset)).encode("ascii")
    return pdf


def weekly_report_pdf(rows, title="VibraSense weekly thermal report"):
    lines = ["Generated: %s" % time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())]
    for item in report_rows(rows):
        lines.append(
            "%s samples=%d max_c=%s hotspots=%d terminal_max_c=%s" % (
                item["node_id"],
                item["samples"],
                item["max_c"],
                item["hotspot_total"],
                item["terminal_max_c"],
            )
        )
    if len(lines) == 1:
        lines.append("No thermal readings in selected period.")
    return build_pdf(title, lines)
