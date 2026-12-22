"""G6 – Luồng B: dự báo PM2.5 15 và 30 phút trên số liệu 5 phút trạm Công viên Nhân Chính (moitruongthudo site 48).

Cùng quy trình luồng A (d3/g2): chia theo thời gian 70/15/15 trên số mẫu hợp lệ, XGBoost cùng siêu tham số,
chọn thang gốc/log theo RMSE kiểm định, so với Persistence bằng bootstrap theo khối ngày (2 000 lần).
Đích: giá trị 5 phút tại t + h (h = 3 bước = 15 phút, 6 bước = 30 phút). Đặc trưng chỉ dùng số liệu đến t:
PM2.5 trễ 0–11 bước (1 giờ), TB 1 h và 3 h, chênh 1 bước và 6 bước, PM10/NO2/CO tại t (cùng trạm), giờ (sin, cos).
Không dùng thời tiết (Open-Meteo chỉ có theo giờ).

Chạy: .venv/bin/python analysis/g6_lane_b.py [--selftest]
Ra:   analysis/g6_lane_b_results.json
"""
import glob
import json
import os
import sys

import numpy as np
import pandas as pd
import xgboost as xgb

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HORIZONS = {15: 3, 30: 6}
LAGS = 12
PARAMS = dict(n_estimators=3000, learning_rate=0.03, max_depth=6, subsample=0.8, colsample_bytree=0.8,
              min_child_weight=5, reg_lambda=1.0, early_stopping_rounds=100, random_state=0, n_jobs=4)


def load():
    frames = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "data/ref/moitruongthudo_site48_*.json"))):
        d = json.load(open(f))
        for k in ("PM2.5", "PM10", "NO2", "CO"):
            r = pd.DataFrame(d.get(k, []))
            if r.empty:
                continue
            s = pd.Series(pd.to_numeric(r.value, errors="coerce").values, index=pd.to_datetime(r.time))
            frames.setdefault(k, []).append(s)
    out = {}
    for k, ss in frames.items():
        s = pd.concat(ss)
        s = s[~s.index.duplicated(keep="last")].sort_index()
        out[k] = s.where(s >= 0)
    df = pd.DataFrame(out).asfreq("5min")
    return df


def features(df, h):
    """Đặc trưng tại t chỉ dùng hàng ≤ t; đích là PM2.5(t + h)."""
    p = df["PM2.5"]
    X = pd.DataFrame(index=df.index)
    for i in range(LAGS):
        X[f"pm_l{i}"] = p.shift(i)
    X["pm_m1h"] = p.rolling(12, min_periods=9).mean()
    X["pm_m3h"] = p.rolling(36, min_periods=27).mean()
    X["pm_d1"] = p - p.shift(1)
    X["pm_d6"] = p - p.shift(6)
    for k in ("PM10", "NO2", "CO"):
        if k in df:
            X[k.lower()] = df[k]
    hr = df.index.hour + df.index.minute / 60
    X["h_sin"], X["h_cos"] = np.sin(2 * np.pi * hr / 24), np.cos(2 * np.pi * hr / 24)
    y = p.shift(-h)
    ok = y.notna() & X["pm_l0"].notna()
    return X[ok], y[ok]


def metrics(y, p):
    e = p - y
    return {"MAE": float(np.mean(np.abs(e))), "RMSE": float(np.sqrt(np.mean(e ** 2))),
            "R2": float(1 - np.sum(e ** 2) / np.sum((y - y.mean()) ** 2))}


def block_boot(y, pa, pb, days, n=2000, seed=0):
    """KTC 95% của (sai số A − sai số B) cho MAE và RMSE, lấy mẫu lại theo ngày."""
    rng = np.random.default_rng(seed)
    ud = np.unique(days)
    idx = {d: np.flatnonzero(days == d) for d in ud}
    dm, dr = [], []
    for _ in range(n):
        ii = np.concatenate([idx[d] for d in rng.choice(ud, len(ud))])
        ea, eb = pa[ii] - y[ii], pb[ii] - y[ii]
        dm.append(np.mean(np.abs(ea)) - np.mean(np.abs(eb)))
        dr.append(np.sqrt(np.mean(ea ** 2)) - np.sqrt(np.mean(eb ** 2)))
    q = lambda a: [round(float(np.percentile(a, 2.5)), 3), round(float(np.percentile(a, 97.5)), 3)]
    return {"MAE_drop_CI95": q(dm), "RMSE_drop_CI95": q(dr)}


def run(df):
    res = {"period": [str(df.index.min()), str(df.index.max())],
           "n_pm25_valid": int(df["PM2.5"].notna().sum()), "horizons": {}}
    for mins, h in HORIZONS.items():
        X, y = features(df, h)
        n = len(y)
        a, b = int(n * 0.70), int(n * 0.85)
        sl = {"train": slice(0, a), "val": slice(a, b), "test": slice(b, n)}
        best = None
        for log in (False, True):
            yt = np.log1p(y) if log else y
            m = xgb.XGBRegressor(**PARAMS)
            m.fit(X.iloc[sl["train"]], yt.iloc[sl["train"]], eval_set=[(X.iloc[sl["val"]], yt.iloc[sl["val"]])], verbose=False)
            pv = m.predict(X.iloc[sl["val"]], iteration_range=(0, m.best_iteration + 1))
            pv = np.expm1(pv) if log else pv
            r = metrics(y.iloc[sl["val"]].values, pv)["RMSE"]
            if best is None or r < best[0]:
                best = (r, log, m)
        _, log, m = best
        Xt, yt = X.iloc[sl["test"]], y.iloc[sl["test"]].values
        px = m.predict(Xt, iteration_range=(0, m.best_iteration + 1))
        px = np.expm1(px) if log else px
        pp = Xt["pm_l0"].values
        days = Xt.index.normalize().values
        mp, mx = metrics(yt, pp), metrics(yt, px)
        res["horizons"][f"{mins} phút"] = {
            "n": {k: int(len(range(*s.indices(n)))) for k, s in sl.items()},
            "test_period": [str(Xt.index.min()), str(Xt.index.max())],
            "xgb_scale": "log" if log else "gốc", "xgb_trees": int(m.best_iteration + 1),
            "Persistence": {k: round(v, 3) for k, v in mp.items()},
            "XGBoost": {k: round(v, 3) for k, v in mx.items()},
            "RMSE_drop_pct": round(100 * (1 - mx["RMSE"] / mp["RMSE"]), 1),
            "XGB_vs_Persistence": block_boot(yt, pp, px, days),
        }
    return res


def selftest():
    idx = pd.date_range("2026-01-01", periods=600, freq="5min")
    df = pd.DataFrame({"PM2.5": np.arange(600, dtype=float)}, index=idx)
    X, y = features(df, 3)
    assert (X["pm_l0"].values == y.values - 3).all(), "đích phải là t + h, đặc trưng tại t"
    assert (X["pm_l2"].dropna().values == X.loc[X["pm_l2"].notna(), "pm_l0"].values - 2).all(), "trễ phải nhìn về quá khứ"
    m = metrics(np.array([1.0, 2, 3]), np.array([1.0, 2, 3]))
    assert m["MAE"] == 0 and m["R2"] == 1
    bb = block_boot(np.zeros(4), np.ones(4), np.ones(4), np.array([0, 0, 1, 1]), n=50)
    assert bb["MAE_drop_CI95"] == [0.0, 0.0]
    print("selftest OK")


if __name__ == "__main__":
    selftest()
    if "--selftest" in sys.argv:
        sys.exit()
    r = run(load())
    out = os.path.join(HERE, "g6_lane_b_results.json")
    json.dump(r, open(out, "w"), ensure_ascii=False, indent=1)
    print(json.dumps(r, ensure_ascii=False, indent=1))
