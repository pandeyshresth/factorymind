"""Model load karke per-reading risk + SHAP explanation."""
import json
import threading
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb

from app.core.config import get_settings
from app.ml.features import FEATURES, build_features

FRIENDLY = {
    "air_temp": "Air temperature", "process_temp": "Process temperature", "rpm": "Rotational speed",
    "torque": "Torque", "tool_wear": "Tool wear", "temp_diff": "Process-air temp gap (cooling)",
    "power_w": "Mechanical power", "wear_x_torque": "Tool wear x torque (overstrain)",
    "type_L": "Product type L", "type_M": "Product type M", "type_H": "Product type H",
}

_lock = threading.Lock()
_state: dict = {}


class ModelNotTrained(RuntimeError):
    pass


def _load():
    with _lock:
        if _state:
            return _state
        d = Path(get_settings().model_dir)
        if not (d / "model.json").exists():
            raise ModelNotTrained("No model found. Run: python -m app.ml.train --synthetic (or --data ai4i2020.csv)")
        booster = xgb.Booster()
        booster.load_model(d / "model.json")
        meta = json.loads((d / "meta.json").read_text())
        _state.update(booster=booster, meta=meta)
        return _state


def reload() -> None:
    with _lock:
        _state.clear()


def model_info() -> dict:
    return _load()["meta"]


def predict(readings: list[dict]) -> list[dict]:
    """readings: [{air_temp, process_temp, rpm, torque, tool_wear, product_type}]"""
    st = _load()
    X = build_features(pd.DataFrame(readings))
    dm = xgb.DMatrix(X, feature_names=FEATURES)
    risk = st["booster"].predict(dm)
    contribs = st["booster"].predict(dm, pred_contribs=True)[:, :-1]
    out = []
    for i in range(len(X)):
        order = np.argsort(-contribs[i])[:3]  # risk badhane wale top factors
        factors = [{"feature": FEATURES[j], "label": FRIENDLY[FEATURES[j]], "value": round(float(X.iloc[i, j]), 2),
                    "shap": round(float(contribs[i, j]), 3)} for j in order if contribs[i, j] > 0]
        out.append({"risk": round(float(risk[i]), 4), "top_factors": factors,
                    "model_version": st["meta"]["model_version"], "threshold": st["meta"]["threshold"]})
    return out
