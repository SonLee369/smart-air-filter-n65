"""G2 – LSTM/GRU dự báo PM2.5 horizon 1 h, so với Persistence và XGBoost của D3 trên CÙNG các dòng kiểm tra.

Chạy: .venv/bin/python analysis/g2_rnn.py   (CPU, vài phút)
Ra: analysis/g2_rnn_results.json, analysis/figs/g2_*.png

Quy ước (giữ nguyên D3, xem analysis/D3_BASELINE.md):
- Chạy lại analysis/d3_baseline.py để lấy đúng chuỗi dữ liệu, đúng các dòng và ranh giới huấn luyện/kiểm định/kiểm tra.
- Mỗi mẫu tại giờ t: cửa sổ 24 giờ (t−23 … t). Mỗi bước: log(1+PM2.5) đã điền tiến ≤ 3 h, cờ thiếu, 10 biến thời tiết
  (chuẩn hóa bằng thống kê tập huấn luyện), giờ và tháng dạng sin/cos. Thời tiết chỉ đến giờ t (nhân quả).
- Mục tiêu: log(1+PM2.5(t+1)) − log(1+PM2.5(t)) → mạng chỉ học phần chênh so với Persistence.
- Mỗi mô hình huấn luyện 3 hạt giống; dừng sớm theo RMSE (µg/m³) trên tập kiểm định; báo trung bình ± độ lệch chuẩn.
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
from torch import nn

HERE = os.path.dirname(os.path.abspath(__file__))
FIGS = os.path.join(HERE, "figs")
plt.rcParams.update({"figure.dpi": 150, "savefig.bbox": "tight", "font.size": 9, "axes.grid": True, "grid.alpha": 0.3})
WIN, SEEDS, MAX_EPOCHS, PATIENCE = 24, (0, 1, 2), 60, 6
torch.set_num_threads(6)

with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path(os.path.join(HERE, "d3_baseline.py"))
pm, w, d, tr, va, te, FEATS = g["pm"], g["w"], g["d"], g["tr"], g["va"], g["te"], g["FEATS"]
xgb_pred = g["pred"]

# ---------- Chuỗi đầu vào theo giờ ----------
x = pm.ffill(limit=3)
S = pd.DataFrame(index=pm.index)
S["lpm"] = np.log1p(x)
S["miss"] = x.isna().astype(float)
for c in ("temp", "rh", "dew", "pres", "wind", "cloud", "blh", "rain"):
    S[c] = w[c]
S["wdir_s"], S["wdir_c"] = np.sin(np.deg2rad(w.wdir)), np.cos(np.deg2rad(w.wdir))
S["h_s"], S["h_c"] = np.sin(2 * np.pi * S.index.hour / 24), np.cos(2 * np.pi * S.index.hour / 24)
S["m_s"], S["m_c"] = np.sin(2 * np.pi * (S.index.month - 1) / 12), np.cos(2 * np.pi * (S.index.month - 1) / 12)
std_cols = ["lpm", "temp", "rh", "dew", "pres", "wind", "cloud", "blh", "rain"]
train_mask = S.index < tr.index[-1]
mu, sd = S.loc[train_mask, std_cols].mean(), S.loc[train_mask, std_cols].std()  # chỉ thống kê tập huấn luyện
S[std_cols] = (S[std_cols] - mu) / sd
S = S.fillna(0.0)  # PM thiếu đã có cờ 'miss'; thời tiết không thiếu
A = S.values.astype(np.float32)
pos = pd.Series(np.arange(len(S)), index=S.index)


def windows(rows):
    p = pos.loc[rows.index].values
    X = np.stack([A[i - WIN + 1:i + 1] for i in p])
    base = np.log1p(rows.pm_lag0.values)
    return torch.tensor(X), torch.tensor((np.log1p(rows.y.values) - base).astype(np.float32)), base


assert (pos.loc[d.index].values >= WIN - 1).all()
Xtr, Ytr, _ = windows(tr)
Xva, Yva, bva = windows(va)
Xte, Yte, bte = windows(te)


class RNN(nn.Module):
    def __init__(self, kind, nin, hidden=64):
        super().__init__()
        self.rnn = (nn.LSTM if kind == "LSTM" else nn.GRU)(nin, hidden, batch_first=True)
        self.head = nn.Sequential(nn.Dropout(0.1), nn.Linear(hidden, 32), nn.ReLU(), nn.Linear(32, 1))

    def forward(self, x):
        out, _ = self.rnn(x)
        return self.head(out[:, -1]).squeeze(-1)


def to_ug(delta, base):
    return np.expm1(base + delta)


def predict(m, X):
    m.eval()
    with torch.no_grad():
        return torch.cat([m(X[i:i + 4096]) for i in range(0, len(X), 4096)]).numpy()


def rmse(a, b):
    return float(np.sqrt(np.mean((a - b) ** 2)))


def train(kind, seed):
    torch.manual_seed(seed)
    np.random.seed(seed)
    m = RNN(kind, A.shape[1])
    opt = torch.optim.Adam(m.parameters(), lr=1e-3)
    best, best_state, bad, ep = 1e9, None, 0, 0
    yva = va.y.values
    for ep in range(1, MAX_EPOCHS + 1):
        m.train()
        perm = torch.randperm(len(Xtr))
        for i in range(0, len(perm), 256):
            j = perm[i:i + 256]
            opt.zero_grad()
            loss = nn.functional.mse_loss(m(Xtr[j]), Ytr[j])
            loss.backward()
            nn.utils.clip_grad_norm_(m.parameters(), 1.0)
            opt.step()
        r = rmse(to_ug(predict(m, Xva), bva), yva)
        if r < best - 1e-3:
            best, best_state, bad = r, {k: v.clone() for k, v in m.state_dict().items()}, 0
        else:
            bad += 1
            if bad >= PATIENCE:
                break
    m.load_state_dict(best_state)
    return m, best, ep


def metrics(y, p):
    return {"MAE": round(float(np.mean(np.abs(y - p))), 2), "RMSE": round(rmse(y, p), 2),
            "R2": round(float(1 - np.sum((y - p) ** 2) / np.sum((y - y.mean()) ** 2)), 3)}


yte = te.y.values
P = {"Persistence": te.pm_lag0.values, "XGBoost": xgb_pred(te[FEATS])}
R = {"window_h": WIN, "inputs_per_step": list(S.columns), "seeds": list(SEEDS), "samples": {"train": len(tr), "val": len(va), "test": len(te)},
     "runs": {}, "test": {k: metrics(yte, p) for k, p in P.items()}}
for kind in ("LSTM", "GRU"):
    runs, preds = [], []
    for seed in SEEDS:
        t0 = time.time()
        m, val_rmse, ep = train(kind, seed)
        p = to_ug(predict(m, Xte), bte)
        runs.append({"seed": seed, "val_RMSE": round(val_rmse, 2), "epochs": ep, "sec": round(time.time() - t0),
                     **metrics(yte, p)})
        preds.append(p)
        print(kind, runs[-1], flush=True)
    R["runs"][kind] = runs
    R["test"][kind] = {k: f"{np.mean([r[k] for r in runs]):.{3 if k == 'R2' else 2}f} ± {np.std([r[k] for r in runs]):.{3 if k == 'R2' else 2}f}"
                       for k in ("MAE", "RMSE", "R2")}
    P[kind] = np.mean(preds, axis=0)  # trung bình 3 hạt giống, dùng cho hình và so sánh theo mùa
    R["test"][kind + " (trung bình 3 lần chạy)"] = metrics(yte, P[kind])

season = np.where(te.index.month.isin([11, 12, 1, 2, 3]), "dry", np.where(te.index.month.isin([5, 6, 7, 8, 9]), "wet", "transition"))
R["test_by_season"] = {s: {"n": int((season == s).sum()), **{k: metrics(yte[season == s], p[season == s]) for k, p in P.items()}}
                       for s in ("dry", "wet", "transition")}

# Bootstrap theo khối 1 ngày: mức giảm MAE so với XGBoost (dương = RNN tốt hơn)
rng = np.random.default_rng(42)
day = te.index.floor("D")
days = day.unique()
R["mae_gain_vs_xgb_ci95"] = {}
for kind in ("LSTM", "GRU"):
    dd = pd.DataFrame({"d": np.abs(yte - P["XGBoost"]) - np.abs(yte - P[kind]), "day": day}).groupby("day").d.agg(["sum", "count"])
    b = [(lambda s: s["sum"].sum() / s["count"].sum())(dd.loc[rng.choice(days, len(days))]) for _ in range(2000)]
    R["mae_gain_vs_xgb_ci95"][kind] = [round(float(np.percentile(b, 2.5)), 2), round(float(np.percentile(b, 97.5)), 2)]

# ---------- Hình ----------
names = ["Persistence", "XGBoost", "LSTM", "GRU"]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.4), gridspec_kw={"width_ratios": [1, 2]})
x0 = np.arange(len(names))
mae = [R["test"][n]["MAE"] if n in ("Persistence", "XGBoost") else np.mean([r["MAE"] for r in R["runs"][n]]) for n in names]
rm = [R["test"][n]["RMSE"] if n in ("Persistence", "XGBoost") else np.mean([r["RMSE"] for r in R["runs"][n]]) for n in names]
err = [0, 0] + [np.std([r["RMSE"] for r in R["runs"][n]]) for n in ("LSTM", "GRU")]
a1.bar(x0 - 0.2, mae, 0.4, label="MAE")
a1.bar(x0 + 0.2, rm, 0.4, yerr=err, capsize=3, label="RMSE")
a1.set_xticks(x0, names, rotation=20)
a1.set_ylabel("µg/m³")
a1.legend(fontsize=7)
a1.set_title("Tập kiểm tra (RNN: trung bình 3 hạt giống)")
idx = pd.date_range("2024-12-01", periods=24 * 7, freq="h")
a2.plot(idx, te.y.reindex(idx), "k-", lw=1.2, label="Đo")
for n, c in (("Persistence", "C1"), ("XGBoost", "C0"), ("GRU", "C2"), ("LSTM", "C3")):
    a2.plot(idx, pd.Series(P[n], te.index).reindex(idx), lw=0.8, color=c, label=n)
a2.set_ylabel("PM2.5 (µg/m³)")
a2.legend(fontsize=7, ncol=5)
a2.set_title("01–07/12/2024 (mùa khô)")
a2.tick_params(axis="x", labelrotation=30)
fig.savefig(os.path.join(FIGS, "g2_1_rnn_vs_baseline.png"))
plt.close(fig)

with open(os.path.join(HERE, "g2_rnn_results.json"), "w") as fh:
    json.dump(R, fh, ensure_ascii=False, indent=1)
print(json.dumps({k: R[k] for k in ("test", "mae_gain_vs_xgb_ci95")}, ensure_ascii=False, indent=1))
