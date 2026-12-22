"""Mục 3.3.3 – Suy ra VN_AQI giờ (NowCast, QĐ 1459) từ PM2.5 dự báo và đánh giá độ đúng mức AQI.

Chạy: .venv/bin/python analysis/g2_aqi_category.py → analysis/g2_aqi_results.json
Với mỗi giờ t của tập kiểm tra D3: AQI giờ "thật" tại t+1 dùng NowCast trên c1 = PM2.5(t+1) đo, c2..c12 = PM2.5(t..t−10) đo.
AQI "dự báo" thay c1 bằng giá trị dự báo của mô hình (c2..c12 vẫn là số đo đã biết lúc t).
Chỉ dùng các giờ mà AQI thật tính được (đủ 2/3 giờ gần nhất theo QĐ 1459).
"""
import contextlib
import io
import json
import os
import runpy
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "server"))
import vn_aqi  # noqa: E402

with contextlib.redirect_stdout(io.StringIO()):
    D3 = runpy.run_path(os.path.join(HERE, "d3_baseline.py"))
pm, te, FEATS = D3["pm"], D3["te"], D3["FEATS"]
preds = {"Persistence": te.pm_lag0.values, "XGBoost": D3["pred"](te[FEATS])}
NAMES = [b[1] for b in vn_aqi.BANDS]


def cat(aqi):
    return None if aqi is None else vn_aqi.band(aqi)[0]


rows = []
for i, t in enumerate(te.index):
    past = [pm.get(t - pd.Timedelta(hours=k)) for k in range(11)]  # PM2.5(t), …, PM2.5(t−10)
    past = [None if v is None or np.isnan(v) else float(v) for v in past]
    a_true = vn_aqi.aqi_hourly(pm25_12h=[float(te.y.iloc[i])] + past)
    if a_true is None:
        continue
    r = {"true": a_true}
    for name, p in preds.items():
        r[name] = vn_aqi.aqi_hourly(pm25_12h=[float(p[i])] + past)
    rows.append(r)
df = pd.DataFrame(rows)
R = {"n": len(df), "true_category_share_pct": {k: round(100 * float(v), 1) for k, v in df.true.map(cat).value_counts(normalize=True).items()}}
bad = df.true > 100  # từ mức "Kém" trở lên
for name in preds:
    c_true, c_pred = df.true.map(cat), df[name].map(cat)
    hit = (c_true == c_pred)
    pb = df[name] > 100
    R[name] = {"AQI_MAE": round(float(np.mean(np.abs(df[name] - df.true))), 2),
               "category_accuracy_pct": round(100 * float(hit.mean()), 1),
               "within_one_category_pct": round(100 * float(np.mean(np.abs(c_pred.map(NAMES.index) - c_true.map(NAMES.index)) <= 1)), 1),
               "poor_or_worse_recall_pct": round(100 * float(pb[bad].mean()), 1),
               "poor_or_worse_precision_pct": round(100 * float(bad[pb].mean()), 1)}
with open(os.path.join(HERE, "g2_aqi_results.json"), "w") as fh:
    json.dump(R, fh, ensure_ascii=False, indent=1)
print(json.dumps(R, ensure_ascii=False, indent=1))
