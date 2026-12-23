"""G13 – Quét LSTM/GRU dự báo PM2.5 một giờ: 2 mạng × 3 số đơn vị (32, 64, 128) × 3 cửa sổ (12, 24, 48 giờ) = 18 cấu hình.

Dùng nguyên mã huấn luyện của g2_rnn.py (Adam 1e-3, lô 256, dừng sớm 6 vòng), chỉ đổi số đơn vị và cửa sổ.
Mọi cấu hình học và thi trên cùng các giờ (bỏ vài giờ đầu chuỗi chưa đủ 48 giờ quá khứ).
Vòng 1: mỗi cấu hình một hạt giống. Vòng 2: ba cấu hình đứng đầu và hai cấu hình đang dùng (64 đơn vị, 24 giờ) chạy đủ ba hạt giống.
Chọn theo RMSE KIỂM ĐỊNH trung bình ba hạt giống; tập kiểm tra chỉ chấm cho cấu hình được chọn và hai cấu hình đang dùng.
Không ghi đè mô hình hay kết quả của script khác.

Chạy: .venv/bin/python analysis/g13_rnn_sweep.py [--quick]  → analysis/sweep_rnn/results.json (--quick: chỉ thử mã, không ghi)
"""
import itertools
import json
import multiprocessing as mp
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "sweep_rnn")
GRID = list(itertools.product(("LSTM", "GRU"), (32, 64, 128), (12, 24, 48)))
CURRENT = [("LSTM", 64, 24), ("GRU", 64, 24)]
WMAX, PROCS, THREADS = 48, 4, 3
_D3 = {}


def d3():
    """Phần dựng dữ liệu của D3, dừng trước đoạn huấn luyện và ghi tệp (như g11, g12)."""
    if not _D3:
        path = os.path.join(HERE, "d3_baseline.py")
        src, sep, _ = open(path).read().partition("# ---------- XGBoost: so")
        assert sep, "không tìm thấy mốc tách trong d3_baseline.py"
        _D3["__file__"] = path
        exec(src, _D3)
        t0 = _D3["pm"].index[WMAX - 1]
        for k in ("d", "tr", "va", "te"):
            _D3[k] = _D3[k][_D3[k].index >= t0]
    return _D3


def job(a):
    (kind, hidden, win), seed, epochs = a
    import pandas as pd
    import torch
    from torch import nn
    torch.set_num_threads(THREADS)
    src = open(os.path.join(HERE, "g2_rnn.py")).read()
    i, j = src.index("# ---------- Chuỗi đầu vào theo giờ"), src.index("yte = te.y.values")
    ns = {"np": np, "pd": pd, "torch": torch, "nn": nn, "WIN": win, "MAX_EPOCHS": epochs, "PATIENCE": 6,
          **{k: d3()[k] for k in ("pm", "w", "d", "tr", "va", "te")}}
    exec(src[i:j], ns)
    base = ns["RNN"]
    ns["RNN"] = lambda k, nin: base(k, nin, hidden)
    t = time.time()
    m, val, ep = ns["train"](kind, seed)
    pv, pt = (ns["to_ug"](ns["predict"](m, X), b) for X, b in ((ns["Xva"], ns["bva"]), (ns["Xte"], ns["bte"])))
    assert ns["Xtr"].shape[1:] == (win, 16) and abs(ns["rmse"](pv, ns["va"].y.values) - val) < 1e-3
    print(f"{kind} {hidden} đơn vị, {win} giờ, hạt giống {seed}: kiểm định {val:.3f}, {ep} vòng, {time.time() - t:.0f} s", flush=True)
    return {"cfg": (kind, hidden, win), "seed": seed, "val": val, "epochs": ep, "params": sum(p.numel() for p in m.parameters()), "pv": pv, "pt": pt}


def rmse(y, p):
    return float(np.sqrt(np.mean((y - p) ** 2)))


def boot(df, pa, pb, n=2000):
    """KTC 95 % của RMSE(a) − RMSE(b) và MAE(a) − MAE(b), lấy mẫu lại theo ngày; dương = b tốt hơn."""
    day, inv = np.unique(df.index.floor("D"), return_inverse=True)
    y = df.y.values
    s = np.stack([np.bincount(inv, x) for x in ((y - pa) ** 2, (y - pb) ** 2, abs(y - pa), abs(y - pb), np.ones(len(y)))], 1)
    rng = np.random.default_rng(42)
    t = np.array([s[rng.integers(0, len(day), len(day))].sum(0) for _ in range(n)])
    q = lambda x: [round(float(v), 3) for v in np.percentile(x, (2.5, 97.5))]
    return {"RMSE": q(np.sqrt(t[:, 0] / t[:, 4]) - np.sqrt(t[:, 1] / t[:, 4])), "MAE": q((t[:, 2] - t[:, 3]) / t[:, 4])}


def main():
    quick = "--quick" in sys.argv
    with mp.get_context("spawn").Pool(PROCS) as pool:
        if quick:
            pool.map(job, [(("LSTM", 32, 12), 0, 1), (("GRU", 128, 48), 0, 1)], chunksize=1)
            print("thử nhanh OK")
            return
        heavy = sorted(GRID, key=lambda c: -c[1] * c[2])  # việc nặng trước để các tiến trình xong gần nhau
        r1 = pool.map(job, [(c, 0, 60) for c in heavy], chunksize=1)
        r1.sort(key=lambda r: r["val"])
        final = list(dict.fromkeys([r["cfg"] for r in r1[:3]] + CURRENT))
        r2 = pool.map(job, [(c, s, 60) for c in final for s in (1, 2)], chunksize=1)
    D = d3()
    va, te, metrics = D["va"], D["te"], D["metrics"]
    runs = {c: [r for r in r1 + r2 if r["cfg"] == c] for c in final}
    stage2 = sorted(({"cfg": c, "val_RMSE_mean": round(float(np.mean([r["val"] for r in rs])), 3), "val_RMSE_seeds": [round(r["val"], 3) for r in rs],
                      "epochs": [r["epochs"] for r in rs]} for c, rs in runs.items()), key=lambda x: x["val_RMSE_mean"])
    best = stage2[0]["cfg"]
    import xgboost as xgb
    meta = json.load(open(os.path.join(HERE, "models", "xgb_h1_meta.json")))
    b = xgb.Booster()
    b.load_model(os.path.join(HERE, "models", "xgb_h1.json"))
    px = np.expm1(b.predict(xgb.DMatrix(te[meta["features"]].values, feature_names=meta["features"]), iteration_range=(0, meta["best_iteration"] + 1)))
    pred = lambda c: np.mean([r["pt"] for r in runs[c]], 0)
    name = lambda c: f"{c[0]}, {c[1]} đơn vị, {c[2]} giờ"
    y = te.y.values
    R = {"n": {k: len(D[k]) for k in ("tr", "va", "te")},
         "stage1_seed0": [{"cfg": r["cfg"], "params": r["params"], "epochs": r["epochs"], "val_RMSE": round(r["val"], 3)} for r in r1],
         "stage2_3seeds": stage2, "best": best,
         "test": {"Persistence": metrics(y, te.pm_lag0.values), "XGBoost": metrics(y, px),
                  **{name(c): {**metrics(y, pred(c)), "RMSE_seeds": [round(rmse(y, r["pt"]), 2) for r in runs[c]]} for c in dict.fromkeys([best] + CURRENT)}},
         "gain_vs_xgb_ci95": {name(c): boot(te, px, pred(c)) for c in dict.fromkeys([best] + CURRENT)},
         "gain_best_vs_current_ci95": {name(c): boot(te, pred(c), pred(best)) for c in CURRENT if c != best}}
    assert abs(R["test"]["XGBoost"]["RMSE"] - 14.05) < 0.02
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "results.json"), "w") as fh:
        json.dump(R, fh, ensure_ascii=False, indent=1)
    print(json.dumps(R, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
