import pytest

pytest.importorskip("flask")

from app import app


def test_model_review_endpoint():
    train = [{"temp": 40.0, "rms_vel": 1.0} for _ in range(10)]
    live = [{"temp": 40.0, "rms_vel": 1.0} for _ in range(8)] + [{"temp": 90.0, "rms_vel": 1.0} for _ in range(2)]
    response = app.test_client().post("/api/model-review", json={
        "train": train,
        "live": live,
        "actual": [10, 20, 30],
        "predicted": [11, 19, 31],
    })
    assert response.status_code == 200
    assert response.get_json()["recommend_retrain"] is True


def test_rul_endpoint_requires_model():
    response = app.test_client().post("/api/rul/predict", json={"features": {"rms_vel": 1.0}})
    assert response.status_code == 503
