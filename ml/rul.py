import math

import model_io
import numpy as np

SCHEMA = "vibrasense-rul-v1"
FEATURE_NAMES = ("rms_vel", "peak", "crest", "kurt", "cur_rms", "temp", "b1", "b2", "b3", "load")
PLAIN_NAMES = {
    "rms_vel": "vibration RMS",
    "peak": "peak vibration",
    "crest": "crest factor",
    "kurt": "kurtosis",
    "cur_rms": "motor current",
    "temp": "bearing temperature",
    "b1": "low-frequency band energy",
    "b2": "mid-frequency band energy",
    "b3": "high-frequency band energy",
    "load": "machine load",
}


def operating_regime(load):
    value = float(load)
    if value < 0.33:
        return "low"
    if value < 0.66:
        return "medium"
    return "high"


def _row_load(row):
    if row.get("load") is not None:
        return float(row["load"])
    return min(max(float(row.get("cur_rms", 0.0) or 0.0) / 10.0, 0.0), 1.0)


class OperatingEnvelope:
    def __init__(self, feature_names=FEATURE_NAMES):
        self.feature_names = tuple(feature_names)
        self.stats = {}
        self.global_stats = None

    def fit(self, rows):
        grouped = {}
        for row in rows:
            regime = operating_regime(_row_load(row))
            grouped.setdefault(regime, []).append(row)
        values = np.asarray([[float(row.get(name, 0.0) or 0.0) for name in self.feature_names] for row in rows], dtype=float)
        self.global_stats = {
            "mu": values.mean(axis=0).tolist(),
            "sd": (values.std(axis=0) + 1e-9).tolist(),
        }
        self.stats = {}
        for regime, group in grouped.items():
            group_values = np.asarray([[float(row.get(name, 0.0) or 0.0) for name in self.feature_names] for row in group], dtype=float)
            self.stats[regime] = {
                "mu": group_values.mean(axis=0).tolist(),
                "sd": (group_values.std(axis=0) + 1e-9).tolist(),
                "samples": len(group),
            }
        return self

    def transform(self, row):
        regime = operating_regime(_row_load(row))
        stats = self.stats.get(regime, self.global_stats)
        vector = np.asarray([float(row.get(name, 0.0) or 0.0) for name in self.feature_names], dtype=float)
        return regime, (vector - np.asarray(stats["mu"])) / np.asarray(stats["sd"])

    def to_dict(self):
        return {
            "feature_names": list(self.feature_names),
            "stats": self.stats,
            "global_stats": self.global_stats,
        }

    @classmethod
    def from_dict(cls, payload):
        envelope = cls(payload["feature_names"])
        envelope.stats = payload["stats"]
        envelope.global_stats = payload["global_stats"]
        return envelope


class DecisionStump:
    def __init__(self):
        self.feature = None
        self.threshold = 0.0
        self.left_value = 0.0
        self.right_value = 0.0
        self.gain = 0.0

    def fit(self, X, residual):
        values = np.asarray(residual, dtype=float)
        best = None
        for feature in range(X.shape[1]):
            candidates = np.unique(X[:, feature])
            if candidates.size < 2:
                continue
            if candidates.size > 32:
                candidates = np.quantile(candidates, np.linspace(0.1, 0.9, 16))
                thresholds = (candidates[:-1] + candidates[1:]) / 2.0
            else:
                thresholds = (candidates[:-1] + candidates[1:]) / 2.0
            for threshold in thresholds:
                left = X[:, feature] <= threshold
                right = ~left
                if not left.any() or not right.any():
                    continue
                left_value = float(values[left].mean())
                right_value = float(values[right].mean())
                sse = float(((values[left] - left_value) ** 2).sum() + ((values[right] - right_value) ** 2).sum())
                if best is None or sse < best[0]:
                    best = (sse, feature, float(threshold), left_value, right_value)
        if best is None:
            mean = float(values.mean())
            self.left_value = mean
            self.right_value = mean
            self.gain = 0.0
            return self
        parent_sse = float(((values - values.mean()) ** 2).sum())
        self.feature = best[1]
        self.threshold = best[2]
        self.left_value = best[3]
        self.right_value = best[4]
        self.gain = max(parent_sse - best[0], 0.0)
        return self

    def predict(self, X):
        if self.feature is None:
            return np.full(X.shape[0], self.left_value)
        return np.where(X[:, self.feature] <= self.threshold, self.left_value, self.right_value)

    def to_dict(self):
        return {
            "feature": self.feature,
            "threshold": self.threshold,
            "left_value": self.left_value,
            "right_value": self.right_value,
            "gain": self.gain,
        }

    @classmethod
    def from_dict(cls, payload):
        stump = cls()
        stump.feature = payload["feature"]
        stump.threshold = payload["threshold"]
        stump.left_value = payload["left_value"]
        stump.right_value = payload["right_value"]
        stump.gain = payload["gain"]
        return stump


class GradientBoostingRegressor:
    def __init__(self, n_estimators=80, learning_rate=0.1):
        self.n_estimators = int(n_estimators)
        self.learning_rate = float(learning_rate)
        self.base = 0.0
        self.stumps = []
        self.feature_importance = None
        self.residual_sd = 0.0

    def fit(self, X, y):
        values = np.asarray(y, dtype=float)
        self.base = float(values.mean())
        prediction = np.full(values.shape[0], self.base)
        importance = np.zeros(X.shape[1])
        self.stumps = []
        for _ in range(self.n_estimators):
            residual = values - prediction
            stump = DecisionStump().fit(X, residual)
            prediction += self.learning_rate * stump.predict(X)
            if stump.feature is not None:
                importance[stump.feature] += stump.gain
            self.stumps.append(stump)
        total = importance.sum()
        self.feature_importance = (importance / total if total > 0 else importance).tolist()
        self.residual_sd = float(np.std(values - prediction))
        return self

    def predict(self, X):
        prediction = np.full(X.shape[0], self.base)
        for stump in self.stumps:
            prediction += self.learning_rate * stump.predict(X)
        return prediction

    def to_dict(self):
        return {
            "n_estimators": self.n_estimators,
            "learning_rate": self.learning_rate,
            "base": self.base,
            "stumps": [stump.to_dict() for stump in self.stumps],
            "feature_importance": self.feature_importance,
            "residual_sd": self.residual_sd,
        }

    @classmethod
    def from_dict(cls, payload):
        model = cls(payload["n_estimators"], payload["learning_rate"])
        model.base = payload["base"]
        model.stumps = [DecisionStump.from_dict(item) for item in payload["stumps"]]
        model.feature_importance = payload["feature_importance"]
        model.residual_sd = payload["residual_sd"]
        return model


class WeibullModel:
    def __init__(self):
        self.shape = 1.0
        self.scale = 1.0

    def fit(self, durations):
        data = np.asarray([max(float(value), 1e-6) for value in durations], dtype=float)
        mean = float(data.mean())
        std = float(data.std())
        cv = std / mean if mean > 0 else 1.0
        self.shape = max(cv ** -1.086, 0.2)
        self.scale = max(mean / math.gamma(1.0 + 1.0 / self.shape), 1e-6)
        return self

    def median(self):
        return self.scale * (math.log(2.0)) ** (1.0 / self.shape)

    def quantile(self, probability):
        p = min(max(float(probability), 1e-6), 0.999999)
        return self.scale * (-math.log(1.0 - p)) ** (1.0 / self.shape)

    def to_dict(self):
        return {"shape": self.shape, "scale": self.scale}

    @classmethod
    def from_dict(cls, payload):
        model = cls()
        model.shape = payload["shape"]
        model.scale = payload["scale"]
        return model


class PhysicsInformedRUL:
    def __init__(self, feature_names=FEATURE_NAMES):
        self.envelope = OperatingEnvelope(feature_names)
        self.gb = GradientBoostingRegressor()
        self.weibull = WeibullModel()
        self.residual_sd = 0.0

    def fit(self, rows, targets):
        values = np.asarray(targets, dtype=float)
        self.envelope.fit(rows)
        X = np.asarray([self.envelope.transform(row)[1] for row in rows], dtype=float)
        self.gb.fit(X, values)
        self.weibull.fit(values)
        self.residual_sd = max(self.gb.residual_sd, float(np.std(values)) * 0.05)
        return self

    def predict(self, row):
        regime, vector = self.envelope.transform(row)
        point = max(float(self.gb.predict(np.asarray([vector]))[0]), 0.0)
        spread = 1.96 * self.residual_sd
        low = max(min(point - spread, self.weibull.quantile(0.1)), 0.0)
        high = max(point + spread, self.weibull.quantile(0.9))
        return {
            "rul_days": round(point, 2),
            "low_days": round(low, 2),
            "high_days": round(high, 2),
            "regime": regime,
        }

    def explain(self, row, top_n=3):
        _, vector = self.envelope.transform(row)
        importance = np.asarray(self.gb.feature_importance or np.zeros(len(self.envelope.feature_names)), dtype=float)
        scores = importance * np.abs(vector)
        order = np.argsort(scores)[::-1][:int(top_n)]
        drivers = []
        for index in order:
            feature = self.envelope.feature_names[index]
            z_score = float(vector[index])
            direction = "above" if z_score >= 0 else "below"
            drivers.append({
                "feature": feature,
                "plain_name": PLAIN_NAMES.get(feature, feature),
                "z_score": round(z_score, 3),
                "statement": "%s is %.1f standard deviations %s its normal regime band" % (
                    PLAIN_NAMES.get(feature, feature),
                    abs(z_score),
                    direction,
                ),
            })
        return {"regime": operating_regime(_row_load(row)), "drivers": drivers}

    def to_dict(self):
        return {
            "schema": SCHEMA,
            "envelope": self.envelope.to_dict(),
            "gb": self.gb.to_dict(),
            "weibull": self.weibull.to_dict(),
            "residual_sd": self.residual_sd,
        }

    @classmethod
    def from_dict(cls, payload):
        model = cls(payload["envelope"]["feature_names"])
        model.envelope = OperatingEnvelope.from_dict(payload["envelope"])
        model.gb = GradientBoostingRegressor.from_dict(payload["gb"])
        model.weibull = WeibullModel.from_dict(payload["weibull"])
        model.residual_sd = payload["residual_sd"]
        return model

    def save(self, path):
        return model_io.write_artifact(path, self.to_dict())


def load_model(path):
    payload = model_io.load_verified_artifact(path, schema=SCHEMA)
    return PhysicsInformedRUL.from_dict(payload)
