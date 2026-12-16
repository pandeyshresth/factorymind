"""Train failure-prediction models.

Usage (backend/ folder se):
    python -m app.ml.train --data ../data/ai4i2020.csv      # real UCI data
    python -m app.ml.train --synthetic                       # offline fallback

Steps: stratified 70/15/15 split -> logistic regression baseline -> XGBoost (class imbalance ke
liye scale_pos_weight) -> validation set pe threshold tune (best F1) -> test set pe final report.
Accuracy ke saath "sab ko no-failure bolo" baseline bhi report hota hai, taaki dikhe ki
imbalanced data me accuracy kaise dhokha deti hai.
"""
import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.features import FEATURES, LEAKY_COLUMNS, TARGET, build_features, normalize_columns, synthetic_ai4i


def metrics(y, p, thr) -> dict:
    pred = (p >= thr).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {"threshold": round(float(thr), 3), "precision": round(precision_score(y, pred, zero_division=0), 3),
            "recall": round(recall_score(y, pred), 3), "f1": round(f1_score(y, pred), 3),
            "pr_auc": round(average_precision_score(y, p), 3), "roc_auc": round(roc_auc_score(y, p), 3),
            "accuracy": round(accuracy_score(y, pred), 4),
            "confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}}


def best_threshold(y, p) -> float:
    prec, rec, thr = precision_recall_curve(y, p)
    f1 = 2 * prec * rec / np.clip(prec + rec, 1e-9, None)
    return float(thr[int(np.argmax(f1[:-1]))]) if len(thr) else 0.5


def main(data: str | None, synthetic: bool, out_dir: str) -> dict:
    if synthetic or not data:
        raw, source = synthetic_ai4i(), "synthetic AI4I-like generator"
    else:
        raw, source = pd.read_csv(data), f"UCI AI4I 2020 ({Path(data).name})"
    df = normalize_columns(raw)
    y = df[TARGET].astype(int).to_numpy()
    X = build_features(df)
    assert not set(LEAKY_COLUMNS) & set(X.columns), "leaky column in features!"

    X_tr, X_tmp, y_tr, y_tmp = train_test_split(X, y, test_size=0.30, stratify=y, random_state=42)
    X_va, X_te, y_va, y_te = train_test_split(X_tmp, y_tmp, test_size=0.50, stratify=y_tmp, random_state=42)

    # 1) Baseline
    lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced"))
    lr.fit(X_tr, y_tr)
    lr_thr = best_threshold(y_va, lr.predict_proba(X_va)[:, 1])
    lr_test = metrics(y_te, lr.predict_proba(X_te)[:, 1], lr_thr)

    # 2) XGBoost
    spw = float((y_tr == 0).sum() / max(1, (y_tr == 1).sum()))
    model = xgb.XGBClassifier(n_estimators=400, max_depth=4, learning_rate=0.05, subsample=0.9,
                              colsample_bytree=0.9, scale_pos_weight=spw, eval_metric="aucpr",
                              early_stopping_rounds=40, random_state=42, n_jobs=2)
    model.fit(X_tr, y_tr, eval_set=[(X_va, y_va)], verbose=False)
    xgb_thr = best_threshold(y_va, model.predict_proba(X_va)[:, 1])
    xgb_test = metrics(y_te, model.predict_proba(X_te)[:, 1], xgb_thr)

    # Global importance = mean |SHAP| (XGBoost ka built-in TreeSHAP)
    contribs = model.get_booster().predict(xgb.DMatrix(X_te, feature_names=FEATURES), pred_contribs=True)
    imp = np.abs(contribs[:, :-1]).mean(axis=0)
    importance = sorted(({"feature": f, "mean_abs_shap": round(float(v), 4)} for f, v in zip(FEATURES, imp)),
                        key=lambda d: -d["mean_abs_shap"])

    version = "xgb-" + datetime.now(UTC).strftime("%Y%m%d%H%M")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    model.save_model(out / "model.json")
    report = {
        "model_version": version, "data_source": source, "rows": int(len(df)),
        "failure_rate_pct": round(100 * y.mean(), 2), "features": FEATURES, "excluded_leaky": LEAKY_COLUMNS,
        "split": {"train": len(y_tr), "val": len(y_va), "test": len(y_te), "stratified": True},
        "threshold": round(xgb_thr, 4),
        "test": {"always_no_failure_accuracy": round(float((y_te == 0).mean()), 4),
                 "logistic_regression": lr_test, "xgboost": xgb_test},
        "global_importance": importance,
        "trained_at": datetime.now(UTC).isoformat(),
    }
    (out / "meta.json").write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", help="path to ai4i2020.csv")
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    from app.core.config import get_settings
    r = main(a.data, a.synthetic, a.out or get_settings().model_dir)
    print(json.dumps({k: r[k] for k in ["model_version", "data_source", "failure_rate_pct", "test"]}, indent=2))
