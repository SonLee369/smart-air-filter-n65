"""D3 – Baseline dự báo PM2.5 horizon 1 h: Persistence, Seasonal naive 24 h và XGBoost.

Chạy: .venv/bin/python analysis/d3_baseline.py
Ra: analysis/d3_results.json, analysis/figs/d3_*.png.

Quy ước (xem analysis/D2_EDA.md, mục 6):
- Tại thời điểm t dự báo y = PM2.5(t+1). Mọi đặc trưng chỉ dùng thông tin đến hết giờ t (nhân quả).
- Lỗ dữ liệu: điền tiến (ffill) tối đa 3 giờ cho đặc trưng; KHÔNG nội suy hai phía vì sẽ dùng giá trị tương lai.
- Mục tiêu y luôn là giá trị đo thật, không điền.
- Thời tiết: dùng giá trị quan sát (tái phân tích) tại giờ t, không dùng giờ t+1, để mô phỏng đúng lúc vận hành không có dự báo thời tiết.
- Chia 70/15/15 theo số mẫu hợp lệ, theo thứ tự thời gian.
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "..", "data", "raw")
FIGS = os.path.join(HERE, "figs")
os.makedirs(FIGS, exist_ok=True)
plt.rcParams.update({"figure.dpi": 150, "savefig.bbox": "tight", "font.size": 9, "axes.grid": True, "grid.alpha": 0.3})
SEED = 42

# ---------- Dữ liệu ----------
pm = pd.read_csv(os.path.join(RAW, "openaq_7441_hanoi_us_embassy.csv"))
pm = pm[pm.parameter == "pm25"]
pm.index = pd.to_datetime(pm.datetime.str[:19])
pm = pm.value.astype(float).where(lambda s: s >= 0)
pm = pm.reindex(pd.date_range(pm.index.min(), pm.index.max(), freq="h"))

w = pd.read_csv(os.path.join(RAW, "openmeteo_hanoi_hourly.csv"), parse_dates=["time"]).set_index("time")
w.columns = ["temp", "rh", "dew", "rain", "pres", "wind", "wdir", "cloud", "blh"]
w = w.reindex(pm.index)

f = pd.DataFrame(index=pm.index)
x = pm.ffill(limit=3)  # điền tiến, nhân quả
for k in (0, 1, 2, 23):  # pm(t), pm(t-1), pm(t-2), pm(t-23) = cùng giờ hôm trước so với t+1
    f[f"pm_lag{k}"] = x.shift(k)
f["pm_mean6"] = x.rolling(6, min_periods=4).mean()
f["pm_d1"] = x - x.shift(1)
tt = f.index + pd.Timedelta(hours=1)  # thời điểm của mục tiêu
f["hour_sin"], f["hour_cos"] = np.sin(2 * np.pi * tt.hour / 24), np.cos(2 * np.pi * tt.hour / 24)
f["mon_sin"], f["mon_cos"] = np.sin(2 * np.pi * (tt.month - 1) / 12), np.cos(2 * np.pi * (tt.month - 1) / 12)
for c in ("temp", "rh", "dew", "pres", "wind", "cloud", "blh"):
    f[c] = w[c]
f["rain3"] = w.rain.rolling(3, min_periods=1).sum()
f["wdir_sin"], f["wdir_cos"] = np.sin(np.deg2rad(w.wdir)), np.cos(np.deg2rad(w.wdir))
f["y"] = pm.shift(-1)          # mục tiêu: giá trị đo thật ở t+1
f["snaive"] = x.shift(23)      # PM2.5 lúc (t+1) − 24 h
FEATS = [c for c in f.columns if c not in ("y", "snaive")]

d = f.dropna(subset=FEATS + ["y"])
n = len(d)
c1, c2 = d.index[int(n * 0.70)], d.index[int(n * 0.85)]
tr, va, te = d[d.index < c1], d[(d.index >= c1) & (d.index < c2)], d[d.index >= c2]
R = {"samples": {"train": len(tr), "val": len(va), "test": len(te)},
     "split": {"train_end": str(c1), "val_end": str(c2), "test_end": str(d.index[-1])},
     "features": FEATS}


def metrics(y, p):
    return {"MAE": round(mean_absolute_error(y, p), 2), "RMSE": round(float(np.sqrt(mean_squared_error(y, p))), 2),
            "R2": round(r2_score(y, p), 3)}


# ---------- XGBoost: so mục tiêu thang gốc và thang log trên tập kiểm định ----------
def fit(log_target):
    yt = np.log1p(tr.y) if log_target else tr.y
    yv = np.log1p(va.y) if log_target else va.y
    m = xgb.XGBRegressor(n_estimators=3000, learning_rate=0.03, max_depth=6, subsample=0.8, colsample_bytree=0.8,
                         min_child_weight=5, reg_lambda=1.0, early_stopping_rounds=100, random_state=SEED,
                         n_jobs=-1, eval_metric="rmse")
    m.fit(tr[FEATS], yt, eval_set=[(va[FEATS], yv)], verbose=False)
    pred = lambda X: np.expm1(m.predict(X)) if log_target else m.predict(X)
    return m, pred


cands = {}
for log_target in (False, True):
    m, pred = fit(log_target)
    cands["log" if log_target else "raw"] = (m, pred, metrics(va.y, pred(va[FEATS])))
R["xgb_val"] = {k: {**v[2], "best_iteration": int(v[0].best_iteration)} for k, v in cands.items()}
best = min(cands, key=lambda k: cands[k][2]["RMSE"])  # chọn theo RMSE kiểm định, không nhìn tập kiểm tra
model, pred = cands[best][0], cands[best][1]
R["xgb_chosen_target"] = best

# ---------- Đánh giá trên tập kiểm tra ----------
P = {"Persistence": te.pm_lag0.values, "Seasonal naive 24 h": te.snaive.values, "XGBoost": pred(te[FEATS])}
R["test"] = {k: metrics(te.y, p) for k, p in P.items()}
season = np.where(te.index.month.isin([11, 12, 1, 2, 3]), "dry", np.where(te.index.month.isin([5, 6, 7, 8, 9]), "wet", "transition"))
R["test_by_season"] = {}
for s in ("dry", "wet", "transition"):
    k = season == s
    R["test_by_season"][s] = {"n": int(k.sum()), **{name: metrics(te.y[k], p[k]) for name, p in P.items()}}
# Kỹ năng so với Persistence
R["skill_vs_persistence_RMSE_pct"] = round(100 * (1 - R["test"]["XGBoost"]["RMSE"] / R["test"]["Persistence"]["RMSE"]), 1)

# Bootstrap theo khối 1 ngày: khoảng tin cậy 95% của chênh lệch MAE (Persistence − XGBoost)
rng = np.random.default_rng(SEED)
err_p, err_x = np.abs(te.y - P["Persistence"]), np.abs(te.y - P["XGBoost"])
day = te.index.floor("D")
days = day.unique()
diff_by_day = pd.DataFrame({"d": err_p.values - err_x.values, "day": day}).groupby("day").d.agg(["sum", "count"])
boots = []
for _ in range(2000):
    s = diff_by_day.loc[rng.choice(days, len(days))]
    boots.append(s["sum"].sum() / s["count"].sum())
R["mae_gain_ci95"] = [round(float(np.percentile(boots, 2.5)), 2), round(float(np.percentile(boots, 97.5)), 2)]

imp = pd.Series(model.get_booster().get_score(importance_type="gain")).reindex(FEATS).fillna(0)
imp = (imp / imp.sum()).sort_values(ascending=False)
R["feature_importance_gain"] = {k: round(float(v), 3) for k, v in imp.items()}

# ---------- Hình ----------
fig, ax = plt.subplots(figsize=(5, 4))
ax.barh(imp.index[::-1], imp.values[::-1], color="C0")
ax.set_xlabel("Tỉ trọng gain")
ax.set_title("XGBoost – mức quan trọng của đặc trưng")
fig.savefig(os.path.join(FIGS, "d3_1_dac_trung.png")); plt.close(fig)

fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.4), gridspec_kw={"width_ratios": [2, 1]})
idx = pd.date_range("2024-12-01", periods=24 * 14, freq="h")  # 2 tuần đầu tháng 12/2024: mùa khô, sai số lớn nhất
win = te.reindex(idx)  # giờ không có mẫu = NaN → đường bị ngắt
a1.plot(win.index, win.y, "k-", lw=1, label="Đo")
a1.plot(win.index, win.pm_lag0, "-", lw=0.8, color="C1", label="Persistence")
a1.plot(win.index, pd.Series(pred(te[FEATS]), te.index).reindex(idx), "-", lw=0.8, color="C0", label="XGBoost")
a1.set_ylabel("PM2.5 (µg/m³)")
a1.legend(fontsize=7)
a1.set_title(f"Tập kiểm tra, {win.index[0]:%d/%m/%Y} – {win.index[-1]:%d/%m/%Y}")
a1.tick_params(axis="x", labelrotation=30)
names = list(P)
x0 = np.arange(len(names))
for i, (key, lab) in enumerate((("MAE", "MAE"), ("RMSE", "RMSE"))):
    a2.bar(x0 + (i - 0.5) * 0.38, [R["test"][k][key] for k in names], 0.38, label=lab)
a2.set_xticks(x0, ["Persist.", "S-naive\n24 h", "XGBoost"])
a2.set_ylabel("µg/m³")
a2.legend(fontsize=7)
a2.set_title("Sai số trên tập kiểm tra")
fig.savefig(os.path.join(FIGS, "d3_2_du_bao.png")); plt.close(fig)

# Lưu mô hình để bộ điều khiển dựa trên dự báo (server/controller.py) dùng lại, kèm danh sách đặc trưng đúng thứ tự
os.makedirs(os.path.join(HERE, "models"), exist_ok=True)
model.save_model(os.path.join(HERE, "models", "xgb_h1.json"))
with open(os.path.join(HERE, "models", "xgb_h1_meta.json"), "w") as fh:
    json.dump({"features": FEATS, "target": best, "best_iteration": int(model.best_iteration), "test": R["test"]["XGBoost"], "trained_until": R["split"]["train_end"],
               "data": "PM2.5 giờ Đại sứ quán Hoa Kỳ – Hà Nội (OpenAQ 7441) + Open-Meteo"}, fh, ensure_ascii=False, indent=1)
with open(os.path.join(HERE, "d3_results.json"), "w") as fh:
    json.dump(R, fh, ensure_ascii=False, indent=1)
print(json.dumps(R, ensure_ascii=False, indent=1))
