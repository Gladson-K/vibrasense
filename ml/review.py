import numpy as np
from rul import FEATURE_NAMES


def drift_report(train_rows, live_rows, feature_names=FEATURE_NAMES):
    if not train_rows or not live_rows:
        raise ValueError("train and live rows are required")
    report = {}
    for name in feature_names:
        train = np.asarray([float(row.get(name, 0.0) or 0.0) for row in train_rows], dtype=float)
        live = np.asarray([float(row.get(name, 0.0) or 0.0) for row in live_rows], dtype=float)
        sd = float(train.std()) or 1e-9
        shift = abs(float(live.mean()) - float(train.mean())) / sd
        report[name] = round(shift, 3)
    maximum = max(report.values()) if report else 0.0
    return {
        "feature_shift": report,
        "max_shift_sd": maximum,
        "drift_detected": maximum >= 1.0,
    }


def accuracy_report(actual, predicted):
    actual_values = np.asarray(actual, dtype=float)
    predicted_values = np.asarray(predicted, dtype=float)
    if actual_values.size == 0 or actual_values.size != predicted_values.size:
        raise ValueError("actual and predicted arrays must be non-empty and equal length")
    errors = np.abs(actual_values - predicted_values)
    mae = float(errors.mean())
    denominator = float(np.mean(np.abs(actual_values))) or 1e-9
    mae_pct = mae / denominator * 100.0
    return {
        "samples": int(actual_values.size),
        "mae_days": round(mae, 3),
        "mae_pct": round(mae_pct, 3),
        "accuracy_ok": mae_pct <= 15.0,
    }


def monthly_review(train_rows, live_rows, actual=None, predicted=None):
    drift = drift_report(train_rows, live_rows)
    accuracy = accuracy_report(actual, predicted) if actual is not None and predicted is not None else None
    reasons = []
    if drift["drift_detected"]:
        reasons.append("feature drift")
    if accuracy is not None and not accuracy["accuracy_ok"]:
        reasons.append("RUL error above 15 percent")
    return {
        "monthly_review": True,
        "drift": drift,
        "accuracy": accuracy,
        "recommend_retrain": bool(reasons),
        "reasons": reasons,
    }
