"""G3 – Có nên thêm ô nhiễm nền CAMS làm đặc trưng? (trả lời đề xuất bổ sung dữ liệu, mục 3.7.1 của quyển)

Chạy: .venv/bin/python analysis/g3_cams.py → analysis/g3_cams_results.json
Dữ liệu: PM2.5 của mô hình CAMS (Copernicus) qua Open-Meteo Air Quality API, cùng tọa độ trạm Đại sứ quán,
lưu ở data/raw/openmeteo_cams_hanoi_hourly.csv (tự tải nếu thiếu). CAMS chỉ có từ 04/08/2022, nên mọi biến thể
được huấn luyện trên CÙNG cửa sổ 08/2022 → hết tập kiểm định D3 (15% cuối làm kiểm định) và đánh giá trên CÙNG tập kiểm tra D3.
Biến thể: D3 gốc; + CAMS tại t (không rò rỉ); + CAMS tại t và t+h (biên trên lạc quan: kho lưu trữ ghép các lần chạy
dự báo mới nhất, giá trị tại t+h có thể đến từ lần chạy sau thời điểm t).
"""
import contextlib
import io
import json
import os
import urllib.request

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "..", "data", "raw", "openmeteo_cams_hanoi_hourly.csv")
URL = ("https://air-quality-api.open-meteo.com/v1/air-quality?latitude=21.0219&longitude=105.8188&hourly=pm2_5,pm10,dust,"
       "aerosol_optical_depth&start_date=2016-11-01&end_date=2025-04-10&timezone=Asia%2FBangkok&format=csv")
if not os.path.exists(RAW):
    urllib.request.urlretrieve(URL, RAW)
cams = pd.read_csv(RAW, skiprows=3)
cams.index = pd.to_datetime(cams.iloc[:, 0])
cams = cams.iloc[:, 1]

# Dùng lại hàm đặc trưng và huấn luyện XGBoost của g2_horizons.py (chỉ phần trước mạng hồi quy)
# shortcut: exec phần đầu g2_horizons.py thay vì tách module; tách ra nếu có script thứ ba cần dùng
src = open(os.path.join(HERE, "g2_horizons.py")).read().split("# ---------- Chuỗi cho RNN")[0]
ns = {"__file__": os.path.join(HERE, "g2_horizons.py")}
with contextlib.redirect_stdout(io.StringIO()):
    exec(src, ns)
BASE, C2 = list(ns["FEATS"]), ns["C2"]
START = cams.dropna().index.min().ceil("D")
REF = json.load(open(os.path.join(HERE, "g2_horizons_results.json")))["horizons"]

R = {"cams_start": str(START), "test_start": str(C2), "horizons": {}}
rng = np.random.default_rng(42)
for h in (1, 6, 24):
    f = ns["features"](h)
    f["cams_t"] = cams.reindex(f.index)
    f["cams_th"] = cams.shift(-h).reindex(f.index)
    V = {"D3 gốc": BASE, "+ CAMS(t)": BASE + ["cams_t"], "+ CAMS(t), CAMS(t+h)": BASE + ["cams_t", "cams_th"]}
    d = f.dropna(subset=BASE + ["y", "cams_t", "cams_th"])
    d = d[d.index >= START]
    trva, te = d[d.index < C2], d[d.index >= C2]
    cut = trva.index[int(len(trva) * 0.85)]
    tr, va = trva[trva.index < cut], trva[trva.index >= cut]
    P = {"Persistence": te.pm_lag0.values}
    for name, feats in V.items():
        ns["FEATS"] = feats
        pred, _ = ns["fit_xgb"](tr, va)
        P[name] = pred(te[feats])
    y = te.y.values
    res = {"n": {"train": len(tr), "val": len(va), "test": len(te)},
           "test": {k: ns["metrics"](y, p) for k, p in P.items()},
           "ref_full_history_xgb_rmse": REF[str(h)]["test"]["XGBoost"]["RMSE"]}
    # Bootstrap theo ngày: RMSE(D3 gốc) − RMSE(biến thể), dương = biến thể tốt hơn
    day = te.index.floor("D")
    se = pd.DataFrame({k: (y - P[k]) ** 2 for k in V}, index=te.index).groupby(day).agg(["sum", "count"])
    days = se.index.values
    for k in list(V)[1:]:
        g = []
        for _ in range(2000):
            s = se.loc[rng.choice(days, len(days))]
            n = s[("D3 gốc", "count")].sum()
            g.append(np.sqrt(s[("D3 gốc", "sum")].sum() / n) - np.sqrt(s[(k, "sum")].sum() / n))
        res[f"rmse_gain_ci95 {k}"] = [round(float(np.percentile(g, q)), 2) for q in (2.5, 97.5)]
    R["horizons"][h] = res
    print(h, json.dumps({k: v["RMSE"] for k, v in res["test"].items()}, ensure_ascii=False),
          {k: v for k, v in res.items() if k.startswith("rmse_gain")}, res["n"], "ref", res["ref_full_history_xgb_rmse"], flush=True)

with open(os.path.join(HERE, "g3_cams_results.json"), "w") as fh:
    json.dump(R, fh, ensure_ascii=False, indent=1)
