"""G2 – So sánh nhiều horizon (1, 3, 6, 24 h): Persistence, Seasonal naive 24 h, XGBoost, LSTM, GRU.

Chạy: .venv/bin/python analysis/g2_horizons.py   (CPU, khoảng 10–15 phút)
Ra: analysis/g2_horizons_results.json, analysis/figs/g2_2_horizons.png

Giữ nguyên quy ước D3 (analysis/D3_BASELINE.md), chỉ đổi mục tiêu thành PM2.5(t+h):
- Đặc trưng XGBoost như D3; mã hóa giờ/tháng là của thời điểm đích t+h; thời tiết vẫn chỉ đến giờ t
  (không dùng thời tiết tương lai, vì lúc vận hành chưa có số đo của t+h).
- Seasonal naive: PM2.5 lúc (t+h) − 24 h.
- RNN: cửa sổ 24 h như analysis/g2_rnn.py, mục tiêu là chênh log so với giờ t.
- Ranh giới huấn luyện/kiểm định/kiểm tra theo THỜI GIAN lấy đúng từ D3, dùng chung cho mọi horizon.
  Số dòng mỗi horizon khác nhau một chút (giờ đích phải có số đo thật); các mô hình trong cùng horizon so trên cùng dòng.
- Với h = 1, script kiểm tra lại: đặc trưng và các dòng trùng hệt D3.
"""
import contextlib
import io
import json
import os
import runpy
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
import xgboost as xgb
from torch import nn

HERE = os.path.dirname(os.path.abspath(__file__))
FIGS = os.path.join(HERE, "figs")
plt.rcParams.update({"figure.dpi": 150, "savefig.bbox": "tight", "font.size": 9, "axes.grid": True, "grid.alpha": 0.3})
HORIZONS, SEEDS, WIN = (1, 3, 6, 24), (0, 1, 2), 24
torch.set_num_threads(6)

with contextlib.redirect_stdout(io.StringIO()):
    D3 = runpy.run_path(os.path.join(HERE, "d3_baseline.py"))
pm, w = D3["pm"], D3["w"]
C1, C2 = pd.Timestamp(D3["R"]["split"]["train_end"]), pd.Timestamp(D3["R"]["split"]["val_end"])
x = pm.ffill(limit=3)


def features(h):
    """Bảng đặc trưng D3 cho horizon h (h = 1 phải trùng D3)."""
    f = pd.DataFrame(index=pm.index)
    for k in (0, 1, 2, 23):
        f[f"pm_lag{k}"] = x.shift(k)
    f["pm_mean6"] = x.rolling(6, min_periods=4).mean()
    f["pm_d1"] = x - x.shift(1)
    tt = f.index + pd.Timedelta(hours=h)
    f["hour_sin"], f["hour_cos"] = np.sin(2 * np.pi * tt.hour / 24), np.cos(2 * np.pi * tt.hour / 24)
    f["mon_sin"], f["mon_cos"] = np.sin(2 * np.pi * (tt.month - 1) / 12), np.cos(2 * np.pi * (tt.month - 1) / 12)
    for c in ("temp", "rh", "dew", "pres", "wind", "cloud", "blh"):
        f[c] = w[c]
    f["rain3"] = w.rain.rolling(3, min_periods=1).sum()
    f["wdir_sin"], f["wdir_cos"] = np.sin(np.deg2rad(w.wdir)), np.cos(np.deg2rad(w.wdir))
    f["y"] = pm.shift(-h)
    f["snaive"] = x.shift(24 - h)  # (t+h) − 24 h
    return f


FEATS = D3["FEATS"]
# Kiểm tra h = 1 trùng D3
f1 = features(1)
d1 = f1.dropna(subset=FEATS + ["y"])
assert d1.index.equals(D3["d"].index) and np.allclose(d1[FEATS].values, D3["d"][FEATS].values, equal_nan=True)


def metrics(y, p):
    return {"MAE": round(float(np.mean(np.abs(y - p))), 2), "RMSE": round(float(np.sqrt(np.mean((y - p) ** 2))), 2),
            "R2": round(float(1 - np.sum((y - p) ** 2) / np.sum((y - y.mean()) ** 2)), 3)}


def fit_xgb(tr, va):
    best = None
    for log in (False, True):
        m = xgb.XGBRegressor(n_estimators=3000, learning_rate=0.03, max_depth=6, subsample=0.8, colsample_bytree=0.8,
                             min_child_weight=5, reg_lambda=1.0, early_stopping_rounds=100, random_state=42, n_jobs=-1)
        tf = np.log1p if log else (lambda v: v)
        m.fit(tr[FEATS], tf(tr.y), eval_set=[(va[FEATS], tf(va.y))], verbose=False)
        pred = (lambda mm, lg: (lambda X: np.expm1(mm.predict(X)) if lg else mm.predict(X)))(m, log)
        r = metrics(va.y.values, pred(va[FEATS]))["RMSE"]
        if best is None or r < best[0]:
            best = (r, pred, "log" if log else "raw")
    return best[1], best[2]


# ---------- Chuỗi cho RNN (như g2_rnn.py) ----------
S = pd.DataFrame(index=pm.index)
S["lpm"] = np.log1p(x)
S["miss"] = x.isna().astype(float)
for c in ("temp", "rh", "dew", "pres", "wind", "cloud", "blh", "rain"):
    S[c] = w[c]
S["wdir_s"], S["wdir_c"] = np.sin(np.deg2rad(w.wdir)), np.cos(np.deg2rad(w.wdir))
S["h_s"], S["h_c"] = np.sin(2 * np.pi * S.index.hour / 24), np.cos(2 * np.pi * S.index.hour / 24)
S["m_s"], S["m_c"] = np.sin(2 * np.pi * (S.index.month - 1) / 12), np.cos(2 * np.pi * (S.index.month - 1) / 12)
std_cols = ["lpm", "temp", "rh", "dew", "pres", "wind", "cloud", "blh", "rain"]
m_tr = S.index < C1
S[std_cols] = (S[std_cols] - S.loc[m_tr, std_cols].mean()) / S.loc[m_tr, std_cols].std()
A = S.fillna(0.0).values.astype(np.float32)
pos = pd.Series(np.arange(len(S)), index=S.index)


class RNN(nn.Module):
    def __init__(self, kind, nin, h_extra):
        super().__init__()
        self.rnn = (nn.LSTM if kind == "LSTM" else nn.GRU)(nin, 64, batch_first=True)
        # Giờ/tháng của thời điểm đích (t+h) đưa thẳng vào đầu ra, như đặc trưng hour/mon của XGBoost
        self.head = nn.Sequential(nn.Dropout(0.1), nn.Linear(64 + h_extra, 32), nn.ReLU(), nn.Linear(32, 1))

    def forward(self, X, E):
        out, _ = self.rnn(X)
        return self.head(torch.cat([out[:, -1], E], 1)).squeeze(-1)


def rnn_data(rows):
    p = pos.loc[rows.index].values
    X = torch.tensor(np.stack([A[i - WIN + 1:i + 1] for i in p]))
    E = torch.tensor(rows[["hour_sin", "hour_cos", "mon_sin", "mon_cos"]].values.astype(np.float32))
    base = np.log1p(rows.pm_lag0.values)
    Y = torch.tensor((np.log1p(rows.y.values) - base).astype(np.float32))
    return X, E, Y, base


def run_rnn(kind, seed, trd, vad, ted, yva):
    torch.manual_seed(seed)
    m = RNN(kind, A.shape[1], 4)
    opt = torch.optim.Adam(m.parameters(), lr=1e-3)
    def pred(d):
        m.eval()
        with torch.no_grad():
            out = torch.cat([m(d[0][i:i + 4096], d[1][i:i + 4096]) for i in range(0, len(d[0]), 4096)]).numpy()
        return np.expm1(d[3] + out)

    best, state, bad = 1e9, None, 0
    for ep in range(1, 61):
        m.train()
        perm = torch.randperm(len(trd[0]))
        for i in range(0, len(perm), 256):
            j = perm[i:i + 256]
            opt.zero_grad()
            loss = nn.functional.mse_loss(m(trd[0][j], trd[1][j]), trd[2][j])
            loss.backward()
            nn.utils.clip_grad_norm_(m.parameters(), 1.0)
            opt.step()
        r = float(np.sqrt(np.mean((pred(vad) - yva) ** 2)))
        if r < best - 1e-3:
            best, state, bad = r, {k: v.clone() for k, v in m.state_dict().items()}, 0
        else:
            bad += 1
            if bad >= 6:
                break
    m.load_state_dict(state)
    return pred(ted), ep


R = {"horizons": {}, "split": {"train_end": str(C1), "val_end": str(C2)}}
for h in HORIZONS:
    t0 = time.time()
    d = features(h).dropna(subset=FEATS + ["y"])
    d = d[pos.loc[d.index].values >= WIN - 1]
    tr, va, te = d[d.index < C1], d[(d.index >= C1) & (d.index < C2)], d[d.index >= C2]
    yte = te.y.values
    P = {"Persistence": te.pm_lag0.values}
    ok = te.snaive.notna().values  # seasonal naive cần (t+h)−24 h có số liệu
    xg, tgt = fit_xgb(tr, va)
    P["XGBoost"] = xg(te[FEATS])
    trd, vad, ted = rnn_data(tr), rnn_data(va), rnn_data(te)
    runs = {}
    for kind in ("LSTM", "GRU"):
        preds = []
        for seed in SEEDS:
            p, ep = run_rnn(kind, seed, trd, vad, ted, va.y.values)
            preds.append(p)
            runs.setdefault(kind, []).append({"seed": seed, "epochs": ep, **metrics(yte, p)})
        P[kind] = np.mean(preds, axis=0)
    res = {"n": {"train": len(tr), "val": len(va), "test": len(te)}, "xgb_target": tgt, "test": {k: metrics(yte, p) for k, p in P.items()},
           "seasonal_naive_on_subset": {"n": int(ok.sum()), **metrics(yte[ok], te.snaive.values[ok])},
           "persistence_on_same_subset": metrics(yte[ok], P["Persistence"][ok]),
           "rnn_runs": runs,
           "rnn_seed_std_RMSE": {k: round(float(np.std([r["RMSE"] for r in v])), 2) for k, v in runs.items()}}
    pers = res["test"]["Persistence"]["RMSE"]
    res["skill_vs_persistence_RMSE_pct"] = {k: round(100 * (1 - v["RMSE"] / pers), 1) for k, v in res["test"].items()}
    # Bootstrap theo khối 1 ngày: GRU tốt hơn XGBoost bao nhiêu (MAE, RMSE); dương = GRU tốt hơn
    rng = np.random.default_rng(42)
    day = te.index.floor("D")
    days = day.unique()
    e_x, e_g = yte - P["XGBoost"], yte - P["GRU"]
    df = pd.DataFrame({"ax": np.abs(e_x), "ag": np.abs(e_g), "sx": e_x ** 2, "sg": e_g ** 2, "day": day}).groupby("day").agg(["sum", "count"])
    bm, br = [], []
    for _ in range(2000):
        s = df.loc[rng.choice(days, len(days))]
        n = s[("ax", "count")].sum()
        bm.append((s[("ax", "sum")].sum() - s[("ag", "sum")].sum()) / n)
        br.append(np.sqrt(s[("sx", "sum")].sum() / n) - np.sqrt(s[("sg", "sum")].sum() / n))
    res["gru_gain_vs_xgb_ci95"] = {"MAE": [round(float(np.percentile(bm, q)), 2) for q in (2.5, 97.5)],
                                   "RMSE": [round(float(np.percentile(br, q)), 2) for q in (2.5, 97.5)]}
    res["sec"] = round(time.time() - t0)
    R["horizons"][h] = res
    print(f"h={h}: " + json.dumps({k: (v["MAE"], v["RMSE"], v["R2"]) for k, v in res["test"].items()}), res["gru_gain_vs_xgb_ci95"], f"{res['sec']} s", flush=True)

# ---------- Hình ----------
fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.4))
hs = list(HORIZONS)
for name, c, mk in (("Persistence", "C1", "s"), ("XGBoost", "C0", "o"), ("LSTM", "C3", "^"), ("GRU", "C2", "v")):
    a1.plot(hs, [R["horizons"][h]["test"][name]["RMSE"] for h in hs], marker=mk, color=c, label=name)
    if name != "Persistence":
        a2.plot(hs, [R["horizons"][h]["skill_vs_persistence_RMSE_pct"][name] for h in hs], marker=mk, color=c, label=name)
a1.plot(hs, [R["horizons"][h]["seasonal_naive_on_subset"]["RMSE"] for h in hs], marker="x", ls=":", color="C7", label="Seasonal naive 24 h*")
for a in (a1, a2):
    a.set_xscale("log")
    a.set_xticks(hs, [f"{h} h" for h in hs])
    a.minorticks_off()
    a.set_xlabel("Horizon")
a1.set_ylabel("RMSE tập kiểm tra (µg/m³)")
a1.set_title("Sai số theo horizon")
a1.legend(fontsize=7)
a2.axhline(0, color="k", lw=0.6)
a2.set_ylabel("Giảm RMSE so với Persistence (%)")
a2.set_title("Kỹ năng so với Persistence")
a2.legend(fontsize=7)
fig.text(0.01, -0.04, "* Seasonal naive tính trên tập con có số liệu (t+h)−24 h.", fontsize=7)
fig.savefig(os.path.join(FIGS, "g2_2_horizons.png"))
plt.close(fig)

with open(os.path.join(HERE, "g2_horizons_results.json"), "w") as fh:
    json.dump(R, fh, ensure_ascii=False, indent=1)
