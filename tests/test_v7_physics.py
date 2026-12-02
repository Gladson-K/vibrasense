import json

import numpy as np
import pytest
import review
import rul


def sample_rows(count=80):
    rows = []
    targets = []
    for day in range(count):
        rows.append({
            "node_id": "v7-node",
            "rms_vel": 1.0 + 0.02 * day,
            "peak": 2.0 + 0.03 * day,
            "crest": 2.0 + 0.005 * day,
            "kurt": 3.0 + 0.01 * day,
            "cur_rms": 4.0 + 0.02 * day,
            "temp": 40.0 + 0.4 * day,
            "b1": 0.1 + 0.002 * day,
            "b2": 0.2 + 0.003 * day,
            "b3": 0.3 + 0.004 * day,
            "load": 0.5,
        })
        targets.append(max(0.0, 80.0 - day))
    return rows, np.asarray(targets, dtype=float)


def test_operating_regimes_and_envelope():
    assert rul.operating_regime(0.1) == "low"
    assert rul.operating_regime(0.5) == "medium"
    assert rul.operating_regime(0.9) == "high"
    rows, _ = sample_rows(30)
    envelope = rul.OperatingEnvelope().fit(rows)
    regime, vector = envelope.transform(rows[10])
    assert regime == "medium"
    assert vector.shape[0] == len(rul.FEATURE_NAMES)


def test_rul_accuracy_and_uncertainty():
    rows, targets = sample_rows(80)
    train = [row for index, row in enumerate(rows) if index % 4 != 0]
    train_targets = [targets[index] for index in range(len(rows)) if index % 4 != 0]
    test = [row for index, row in enumerate(rows) if index % 4 == 0]
    test_targets = [targets[index] for index in range(len(rows)) if index % 4 == 0]
    model = rul.PhysicsInformedRUL().fit(train, train_targets)
    predictions = [model.predict(row) for row in test]
    mae = float(np.mean([abs(item["rul_days"] - actual) for item, actual in zip(predictions, test_targets)]))
    assert mae <= 0.15 * float(max(targets))
    assert all(item["low_days"] <= item["rul_days"] <= item["high_days"] for item in predictions)


def test_rul_explanation_and_model_roundtrip(tmp_path):
    rows, targets = sample_rows(80)
    model = rul.PhysicsInformedRUL().fit(rows, targets)
    explanation = model.explain(rows[-1])
    assert explanation["regime"] == "medium"
    assert explanation["drivers"]
    assert "standard deviations" in explanation["drivers"][0]["statement"]
    path = tmp_path / "rul_model.json"
    digest = model.save(path)
    loaded = rul.load_model(path)
    assert len(digest) == 64
    assert loaded.predict(rows[-1]) == model.predict(rows[-1])
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["residual_sd"] += 1.0
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        rul.load_model(path)


def test_monthly_review_drift_and_accuracy():
    train, _ = sample_rows(30)
    live = [dict(row) for row in train]
    for row in live[:5]:
        row["temp"] += 80.0
    drift = review.drift_report(train, live)
    assert drift["drift_detected"] is True
    good = review.accuracy_report([10, 20, 30], [11, 19, 31])
    assert good["accuracy_ok"] is True
    bad = review.accuracy_report([10, 20, 30], [30, 40, 50])
    report = review.monthly_review(train, live, [10, 20, 30], [30, 40, 50])
    assert bad["accuracy_ok"] is False
    assert report["recommend_retrain"] is True
    assert "feature drift" in report["reasons"]
