"""G15 – Thử cải thiện dự báo PM2.5 ở tầm 1, 6, 24 giờ với dữ liệu hiện có.

1. Thêm đặc trưng quá khứ cho XGBoost: đủ 24 độ trễ PM2.5, trung bình và độ lệch chuẩn 12/24 giờ, thay đổi 3 giờ của gió, áp suất, lớp biên.
2. Cho XGBoost học mức thay đổi so với hiện tại (thang gốc hoặc thang log) thay vì giá trị tuyệt đối.
3. Trung bình có trọng số giữa XGBoost và mạng nơ-ron tốt nhất của g14_rnn_sweep2.py.
4. Chọn mọi thứ bằng kiểm định cuốn chiếu 4 đoạn trên 85 % dữ liệu đầu (huấn luyện + kiểm định).
   Trong mỗi đoạn, dừng sớm dựa vào 10 % cuối của phần học, không dựa vào đoạn được chấm.
Tập kiểm tra chỉ chấm một lần sau khi đã chọn xong; báo cáo cả khi không cải thiện. Mô hình cuối học đúng cách chia cũ để so được với D3/G2.
Không ghi đè mô hình hay kết quả của script khác.

Chạy: .venv/bin/python analysis/g15_improve.py [--quick]  → analysis/improve/results.json (--quick: chỉ thử mã, không ghi)
"""
import json
import multiprocessing as mp
import os
import sys
import time

import numpy as np

import g14_rnn_sweep2 as g
from g13_rnn_sweep import boot

OUT = os.path.join(g.HERE, "improve")
FOLDS, PROCS = 4, 6
TARGETS = {  # tên: (biến đổi y, đổi ngược), b = PM2.5 hiện tại
    "gốc": (lambda y, b: y, lambda p, b: p),
    "log": (lambda y, b: np.log1p(y), lambda p, b: np.expm1(p)),
    "thay đổi": (lambda y, b: y - b, lambda p, b: p + b),
    "thay đổi log": (lambda y, b: np.log1p(y) - np.log1p(b), lambda p, b: np.expm1(p + np.log1p(b)))}


def extra(x, w):
    """Đặc trưng thêm, chỉ dùng số liệu tới giờ hiện tại."""
    import pandas as pd
    f = {f"lag{k}": x.shift(k) for k in range(3, 23)}
    for k in (12, 24):
        f[f"mean{k}"], f[f"std{k}"] = x.rolling(k, min_periods=k // 2).mean(), x.rolling(k, min_periods=k // 2).std()
    for c in ("wind", "pres", "blh"):
        f[f"{c}_d3"] = w[c] - w[c].shift(3)
    return pd.DataFrame(f)


def folds(d):
    """Cuốn chiếu: 4 đoạn chấm nối tiếp, mỗi đoạn 12,5 %; phần học luôn nằm trước đoạn chấm."""
    e = np.linspace(len(d) // 2, len(d), FOLDS + 1).astype(int)
    for i in range(FOLDS):
        cut = int(e[i] * 0.9)
        yield d.iloc[:cut], d.iloc[cut:e[i]], d.iloc[e[i]:e[i + 1]]


def data(h):
    n = g.ns()
    X = extra(n["x"], n["w"])
    tr, va, te = (s.join(X) for s in g.split(h, g.WMAX))
    return tr, va, te, n["pd"].concat([tr, va])


def xgb_fit(tr, es, feats, target, trees):
    import xgboost as xgb
    f, inv = TARGETS[target]
    b = lambda d: d.pm_lag0.values
    m = xgb.XGBRegressor(n_estimators=trees, learning_rate=0.03, max_depth=6, subsample=0.8, colsample_bytree=0.8, min_child_weight=5,
                         reg_lambda=1.0, early_stopping_rounds=100, random_state=42, n_jobs=6)
    m.fit(tr[feats], f(tr.y.values, b(tr)), eval_set=[(es[feats], f(es.y.values, b(es)))], verbose=False)
    return lambda d: inv(m.predict(d[feats]).astype(float), b(d))


def rnn_job(a):
    h, fold, kind, cfg, seed, epochs = a
    n = g.ns()
    n["torch"].set_num_threads(1)
    n.update(CFG=cfg, WIN=cfg[1], LR=cfg[2], EPOCHS=epochs)
    tr, va, te = g.split(h, g.WMAX)
    if fold is not None:
        tr, va, te = list(folds(n["pd"].concat([tr, va])))[fold]
    S, c = n["S"], n["std_cols"]  # chuẩn hóa lại chỉ theo phần học của đoạn này
    S = S.copy()
    past = S.loc[S.index < va.index[0], c]
    S[c] = (S[c] - past.mean()) / past.std()
    n["A"] = S.fillna(0.0).values.astype(np.float32)
    t = time.time()
    p, val, ep = n["run_rnn"](kind, seed, n["rnn_data"](tr), n["rnn_data"](va), n["rnn_data"](te), va.y.values)
    print(f"{h} giờ, đoạn {fold}, {kind} {cfg}, hạt giống {seed}: {ep} vòng, {time.time() - t:.0f} s", flush=True)
    return p


def best_rnn(h):
    R = json.load(open(os.path.join(g.OUT, "results.json")))["horizons"][str(h)]
    for r in R["seed0"]:
        c = r["cfg"]
        if f"{r['kind']}, {c[0]} đơn vị, {c[1]} giờ, lr {c[2]}, {c[3]} lớp, dropout {c[4]}" == R["best"]:
            return r["kind"], tuple(c)
    raise SystemExit("không tìm thấy cấu hình tốt nhất trong kết quả G14")


def main():
    quick = "--quick" in sys.argv
    hs, seeds, epochs, trees = ((6,), (0,), 1, 20) if quick else (g.HS, (0, 1, 2), 60, 3000)
    n = g.ns()
    x, w, F0 = n["x"], n["w"], n["FEATS"]
    # Không nhìn trước: làm hỏng số liệu tương lai thì đặc trưng tới giờ đó không đổi
    k = len(x) // 2
    x2, w2 = x.copy(), w.copy()
    x2.iloc[k + 1:], w2.iloc[k + 1:] = 999.0, 999.0
    assert extra(x, w).iloc[:k + 1].equals(extra(x2, w2).iloc[:k + 1]), "đặc trưng nhìn thấy tương lai"
    F1 = F0 + list(extra(x, w).columns)
    rcfg = {h: ("GRU", g.BASE) if quick else best_rnn(h) for h in hs}
    jobs = [(h, f, *rcfg[h], s, epochs) for h in hs for f in [None, *range(FOLDS)] for s in seeds]
    order = sorted(jobs, key=lambda j: (j[1] is not None, -(j[1] or 0)))  # việc nặng trước
    with mp.get_context("spawn").Pool(PROCS) as pool:
        rp = dict(zip(order, pool.map(rnn_job, order, chunksize=1)))
    rnn = lambda h, f: np.mean([rp[h, f, *rcfg[h], s, epochs] for s in seeds], 0)

    out = {}
    for h in hs:
        tr, va, te, dev = data(h)
        fs = list(folds(dev))
        assert all(a.index[-1] < b.index[0] and b.index[-1] < c.index[0] for a, b, c in fs) and dev.index[-1] < te.index[0]
        y = np.concatenate([c.y.values for *_, c in fs])
        sizes = np.cumsum([len(c) for *_, c in fs])[:-1]
        score = lambda p: {"RMSE": round(g_rmse(y, p), 3), "RMSE_folds": [round(g_rmse(a, b), 2) for a, b in zip(np.split(y, sizes), np.split(p, sizes))]}
        cv = {(fn, t): np.concatenate([xgb_fit(a, b, F, t, trees)(c) for a, b, c in fs]) for fn, F in (("cũ", F0), ("thêm", F1)) for t in TARGETS}
        old = ("cũ", min(("gốc", "log"), key=lambda t: g_rmse(y, cv["cũ", t])))
        now = ("cũ", "log" if h == 1 else "gốc")  # cấu hình đang ghi trong D3/G2
        new = min(cv, key=lambda c: g_rmse(y, cv[c]))
        rn = np.concatenate([rnn(h, f) for f in range(FOLDS)])
        ws = np.round(np.arange(0, 1.01, 0.05), 2)
        wt = float(min(ws, key=lambda v: g_rmse(y, v * cv[new] + (1 - v) * rn)))
        mix = wt * cv[new] + (1 - wt) * rn
        cands = {"XGBoost hiện tại": cv[now], "XGBoost cải tiến": cv[new], "Mạng nơ-ron": rn, "Kết hợp": mix}
        chosen = min(cands, key=lambda c: g_rmse(y, cands[c]))
        # Chỉ từ đây mới dùng tập kiểm tra. XGBoost hiện tại học đúng các dòng cũ.
        t24, v24, _ = g.split(h, 24)
        P = {"XGBoost hiện tại": xgb_fit(t24, v24, F0, now[1], trees)(te), "XGBoost cải tiến": xgb_fit(tr, va, F1 if new[0] == "thêm" else F0, new[1], trees)(te),
             "Mạng nơ-ron": rnn(h, None)}
        P["Kết hợp"] = wt * P["XGBoost cải tiến"] + (1 - wt) * P["Mạng nơ-ron"]
        ref = P["XGBoost hiện tại"]
        out[h] = {"n": [len(tr), len(va), len(te)], "cv_n": len(y), "cv_blocks": [[str(c.index[0]), str(c.index[-1])] for *_, c in fs],
                  "cv_xgb": {f"đặc trưng {a}, mục tiêu {b}": score(p) for (a, b), p in cv.items()}, "xgb_old_best_target": old[1], "xgb_new": new,
                  "rnn": rcfg[h], "xgb_weight": wt, "cv": {c: score(p) for c, p in cands.items()}, "chosen_by_cv": chosen,
                  "test": {"Persistence": n["metrics"](te.y.values, te.pm_lag0.values), **{c: n["metrics"](te.y.values, p) for c, p in P.items()}},
                  "test_gain_vs_now_ci95": {c: boot(te, ref, p) for c, p in P.items() if c != "XGBoost hiện tại"},
                  "test_gain_mix_vs_rnn_ci95": boot(te, P["Mạng nơ-ron"], P["Kết hợp"])}
        if not quick:
            j = json.load(open(os.path.join(g.HERE, "g2_horizons_results.json")))["horizons"][str(h)]["test"]["XGBoost"]["RMSE"]
            assert abs(out[h]["test"]["XGBoost hiện tại"]["RMSE"] - j) < 0.02, "không tái lập được XGBoost cũ"
    if quick:
        print("thử nhanh OK")
        return
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "results.json"), "w") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("XONG")


def g_rmse(a, b):
    return float(np.sqrt(np.mean((a - b) ** 2)))


if __name__ == "__main__":
    main()
