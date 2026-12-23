"""G14 – Quét tiếp LSTM/GRU ở tầm 1, 6 và 24 giờ: tốc độ học, dropout, số lớp; thêm số đơn vị và cửa sổ ở tầm 6 và 24 giờ.

Dùng nguyên dữ liệu, mạng và cách huấn luyện của g2_horizons.py (Adam, lô 256, dừng sớm 6 vòng), chỉ đổi các tham số được quét.
Quét theo từng bước quanh cấu hình đang dùng (64 đơn vị, 24 giờ, tốc độ học 1e-3, 1 lớp, dropout 0,1), không quét lưới đầy đủ:
  A. số đơn vị 32/64/128 × cửa sổ 12/24/48 giờ (chỉ 6 và 24 giờ; tầm 1 giờ lấy từ g13_rnn_sweep.py);
  B. tốc độ học 3e-4/1e-3/3e-3 × 1/2 lớp;   C. dropout 0/0,1/0,3 tại cấu hình tốt nhất của B (2 lớp: dropout cả giữa hai lớp);
  D. ghép kết quả tốt nhất của A với B và C;
  E. hai cấu hình đứng đầu mỗi tầm và hai cấu hình đang dùng chạy đủ ba hạt giống.
Chọn theo RMSE KIỂM ĐỊNH; tập kiểm tra chỉ chấm cho cấu hình được chọn, hai cấu hình đang dùng và XGBoost.
Không ghi đè mô hình hay kết quả của script khác.

Chạy: .venv/bin/python analysis/g14_rnn_sweep2.py [--quick]  → analysis/sweep_rnn2/results.json (--quick: chỉ thử mã, không ghi)
"""
import itertools
import json
import multiprocessing as mp
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "sweep_rnn2")
HS, KINDS, PROCS, WMAX = (1, 6, 24), ("LSTM", "GRU"), 6, 48
BASE = (64, 24, 1e-3, 1, 0.1)  # đơn vị, cửa sổ, tốc độ học, số lớp, dropout
SHAPE_H1 = {"LSTM": (32, 48), "GRU": (64, 48)}  # tốt nhất trên kiểm định ở g13
_NS = {}


def ns():
    """Phần dữ liệu và hàm huấn luyện của g2_horizons.py; dữ liệu D3 chỉ dựng, không huấn luyện và không ghi tệp."""
    if _NS:
        return _NS
    import pandas as pd
    import torch
    import xgboost as xgb
    from torch import nn
    path = os.path.join(HERE, "d3_baseline.py")
    src, sep, _ = open(path).read().partition("# ---------- XGBoost: so")
    assert sep, "không tìm thấy mốc tách trong d3_baseline.py"
    D = {"__file__": path}
    exec(src, D)
    g = open(os.path.join(HERE, "g2_horizons.py")).read()
    code = g[g.index("x = pm.ffill(limit=3)"):g.index("class RNN(")] + g[g.index("def rnn_data("):g.index('R = {"horizons"')]
    for a, b in (("lr=1e-3", "lr=LR"), ("range(1, 61)", "range(1, EPOCHS + 1)"), ("return pred(ted), ep", "return pred(ted), best, ep")):
        assert code.count(a) == 1, a
        code = code.replace(a, b)

    class RNN(nn.Module):  # như g2_horizons.RNN, thêm số đơn vị, số lớp, dropout
        def __init__(self, kind, nin, h_extra):
            super().__init__()
            hid, _, _, layers, drop = _NS["CFG"]
            self.rnn = (nn.LSTM if kind == "LSTM" else nn.GRU)(nin, hid, num_layers=layers, dropout=drop if layers > 1 else 0.0, batch_first=True)
            self.head = nn.Sequential(nn.Dropout(drop), nn.Linear(hid + h_extra, 32), nn.ReLU(), nn.Linear(32, 1))

        def forward(self, X, E):
            out, _ = self.rnn(X)
            return self.head(torch.cat([out[:, -1], E], 1)).squeeze(-1)

    _NS.update(np=np, pd=pd, torch=torch, nn=nn, xgb=xgb, D3=D, pm=D["pm"], w=D["w"], C1=D["va"].index[0], C2=D["te"].index[0])
    exec(code, _NS)
    _NS["RNN"] = RNN
    return _NS


def split(h, wmin):
    n = ns()
    d = n["features"](h).dropna(subset=n["FEATS"] + ["y"])
    d = d[n["pos"].loc[d.index].values >= wmin - 1]
    return d[d.index < n["C1"]], d[(d.index >= n["C1"]) & (d.index < n["C2"])], d[d.index >= n["C2"]]


def job(a):
    h, kind, cfg, seed, epochs = a
    n = ns()
    n["torch"].set_num_threads(1)
    n.update(CFG=cfg, WIN=cfg[1], LR=cfg[2], EPOCHS=epochs)
    t = time.time()
    tr, va, te = split(h, WMAX)
    pt, val, ep = n["run_rnn"](kind, seed, n["rnn_data"](tr), n["rnn_data"](va), n["rnn_data"](te), va.y.values)
    print(f"{h} giờ, {kind} {cfg}, hạt giống {seed}: kiểm định {val:.3f}, {ep} vòng, {time.time() - t:.0f} s", flush=True)
    return {"h": h, "kind": kind, "cfg": cfg, "seed": seed, "val": val, "epochs": ep, "pt": pt}


def main():
    ctx = mp.get_context("spawn")
    if "--quick" in sys.argv:
        with ctx.Pool(PROCS) as pool:
            pool.map(job, [(1, "GRU", BASE, 0, 1), (6, "LSTM", (32, 48, 3e-3, 2, 0.3), 0, 1), (24, "GRU", (128, 12, 3e-4, 2, 0.0), 0, 1)], chunksize=1)
        print("thử nhanh OK")
        return
    from g13_rnn_sweep import boot
    done = {}

    with ctx.Pool(PROCS) as pool:
        def run(jobs):
            jobs = [j for j in dict.fromkeys(jobs) if j not in done]
            jobs.sort(key=lambda j: -j[2][0] * j[2][1] * j[2][3])  # việc nặng trước
            for j, r in zip(jobs, pool.map(job, [(*j, 60) for j in jobs], chunksize=1)):
                done[j] = r

        def top(h, kind, cfgs):
            return min(cfgs, key=lambda c: done[h, kind, c, 0]["val"])

        A = [(u, win, *BASE[2:]) for u, win in itertools.product((32, 64, 128), (12, 24, 48))]
        B = [(*BASE[:2], lr, lay, BASE[4]) for lr, lay in itertools.product((3e-4, 1e-3, 3e-3), (1, 2))]
        run([(h, k, c, 0) for h in HS for k in KINDS for c in B + (A if h > 1 else [])])
        C = {(h, k): [(*top(h, k, B)[:4], dr) for dr in (0.0, 0.1, 0.3)] for h in HS for k in KINDS}
        run([(h, k, c, 0) for (h, k), cs in C.items() for c in cs])
        for h, k in C:
            shape = top(h, k, A)[:2] if h > 1 else SHAPE_H1[k]
            C[h, k] = (*shape, *top(h, k, C[h, k])[2:])
        run([(h, k, c, 0) for (h, k), c in C.items()])
        final = {}
        for h in HS:
            order = sorted((j for j in done if j[0] == h), key=lambda j: done[j]["val"])
            final[h] = list(dict.fromkeys([j[1:3] for j in order[:2]] + [(k, BASE) for k in KINDS]))
        run([(h, k, c, s) for h in HS for k, c in final[h] for s in (1, 2)])

    n, name = ns(), lambda k, c: f"{k}, {c[0]} đơn vị, {c[1]} giờ, lr {c[2]}, {c[3]} lớp, dropout {c[4]}"
    R = {"base": BASE, "cfg_order": ["đơn vị", "cửa sổ (giờ)", "tốc độ học", "số lớp", "dropout"], "horizons": {}}
    for h in HS:
        tr, va, te = split(h, 24)  # XGBoost học đúng các dòng của g2_horizons.py
        fx, tgt = n["fit_xgb"](tr, va)
        y, px = te.y.values, fx(te[n["FEATS"]])
        runs = {kc: [done[h, *kc, s] for s in range(3)] for kc in final[h]}
        ranked = sorted(runs, key=lambda kc: np.mean([r["val"] for r in runs[kc]]))
        best, show = ranked[0], list(dict.fromkeys([ranked[0]] + [(k, BASE) for k in KINDS]))
        P = {kc: np.mean([r["pt"] for r in runs[kc]], 0) for kc in show}
        s0 = sorted((r for j, r in done.items() if j[0] == h and j[3] == 0), key=lambda r: r["val"])
        R["horizons"][h] = {
            "n": [len(split(h, WMAX)[0]), len(va), len(te)], "xgb_target": tgt,
            "xgb_val_RMSE": n["metrics"](va.y.values, fx(va[n["FEATS"]]))["RMSE"],
            "seed0": [{"kind": r["kind"], "cfg": r["cfg"], "epochs": r["epochs"], "val_RMSE": round(r["val"], 3)} for r in s0],
            "seeds3": [{"name": name(*kc), "val_RMSE_mean": round(float(np.mean([r["val"] for r in runs[kc]])), 3),
                        "val_RMSE_seeds": [round(r["val"], 3) for r in runs[kc]]} for kc in ranked],
            "best": name(*best),
            "test": {"Persistence": n["metrics"](y, te.pm_lag0.values), "XGBoost": n["metrics"](y, px), **{name(*kc): n["metrics"](y, p) for kc, p in P.items()}},
            "gain_vs_xgb_ci95": {name(*kc): boot(te, px, p) for kc, p in P.items()},
            "gain_best_vs_current_ci95": {name(*kc): boot(te, P[kc], P[best]) for kc in show[1:]}}
        old = json.load(open(os.path.join(HERE, "g2_horizons_results.json")))["horizons"][str(h)]["test"]
        assert abs(R["horizons"][h]["test"]["XGBoost"]["RMSE"] - old["XGBoost"]["RMSE"]) < 0.02, "XGBoost không khớp g2_horizons"
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "results.json"), "w") as fh:
        json.dump(R, fh, ensure_ascii=False, indent=1)
    print("XONG", len(done), "lần huấn luyện")


if __name__ == "__main__":
    main()
