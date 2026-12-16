# ML: failure prediction

Code: `backend/app/ml/` (features → train → predict). Model artifacts go to `ml/artifacts/` (git-ignored; `python -m app.seed` trains one automatically if missing).

```bash
python scripts/download_ai4i.py                       # real UCI AI4I 2020 data -> data/ai4i2020.csv
cd backend && python -m app.ml.train --data ../data/ai4i2020.csv
cat ../ml/artifacts/meta.json                          # model card: metrics, threshold, global SHAP importance
```

Rules followed (master plan section 7):
- Logistic regression baseline first, then XGBoost (`scale_pos_weight` for the ~3.4% failure rate)
- Stratified 70/15/15 train/val/test split; decision threshold tuned on **val**, reported on **test**
- Precision, recall, F1, PR-AUC (+ the "always no failure" accuracy, to show the accuracy trap)
- TWF/HDF/PWF/OSF/RNF are **never** inputs (leakage); enforced by an assert + a test

`notebooks/` is for your own EDA (class balance, feature distributions, PR curve, SHAP summary plot). Write it yourself; it's great interview material.
