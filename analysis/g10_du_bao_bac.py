"""G10 – AI dự báo bậc ô nhiễm 15 phút tới cho nút (bài EX1, lớp "du" của chế độ hybrid).

Số liệu 5 phút trạm Nhân Chính (cùng nguồn g6_lane_b.load). Đầu vào tại t: pm = PM2.5(t), d5 = pm − PM(t−5′),
d15 = pm − PM(t−15′), gap = ngưỡng bậc kế tiếp − pm. Nhãn: số bậc TĂNG thêm (0–2) của PM2.5(t + 15′) so với bậc hiện tại
theo AUTO_BP {25, 50, 80, 150} (bậc 0–4 → HYBRID_PWM 0/40/60/80/95 %). Học thẳng bậc tương lai thì cây chỉ học lại bậc hiện tại
(không dùng d5/d15, thua ngoại suy) nên học phần tăng, có trọng số lớp; trọng số và độ sâu chọn theo F1 trên tập kiểm định.
Trên nút quạt = max(bậc hiện tại, bậc dự báo): AI chỉ được nâng sớm, không được hạ.
So sánh trên tập kiểm tra (chia theo thời gian 70/15/15) với Persistence (không nâng) và ngoại suy tuyến tính pm + d15.

Chạy: .venv/bin/python analysis/g10_du_bao_bac.py [--selftest] [--header firmware/node_idf/main/du_tree.h]
Ra:   analysis/g10_du_bao_bac_results.json
"""
import json
import os
import sys

import numpy as np
import pandas as pd
from sklearn.tree import DecisionTreeClassifier

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import g6_lane_b  # noqa: E402

BP = np.array([25, 50, 80, 150])         # control.h AUTO_BP
PWM = np.array([0, 40, 60, 80, 95])      # control.h HYBRID_PWM
RPM = np.array([0, 880, 1280, 1680, 1980])  # đo PCNT/E1 cho 0/40/60/80/95 %
E_REL = (RPM / RPM[-1]) ** 3              # điện năng tương đối ∝ n³ [GIẢ ĐỊNH, chưa có INA]
FEATS = ["pm", "d5", "d15", "gap"]
NEXT_BP = np.r_[BP, 1e9]
H = 3  # 3 bước 5 phút = 15 phút


def band(pm):
    return np.searchsorted(BP, pm, side="right")


def dataset(p):
    X = pd.DataFrame({"pm": p, "d5": p - p.shift(1), "d15": p - p.shift(3)})
    y = p.shift(-H)
    ok = X.notna().all(1) & y.notna()
    X = X[ok].values
    X = np.c_[X, NEXT_BP[band(X[:, 0])] - X[:, 0]].astype(np.float32)
    return X, band(y[ok].values)  # bậc tương lai; nhãn học = clip(bậc tương lai − bậc hiện tại, 0, 2)


def export_arrays(clf):  # như g4_edge_distill.export_arrays (g4 huấn luyện ngay khi import nên chép lại)
    t = clf.tree_
    leaf = t.children_left < 0
    return {"feat": np.where(leaf, -1, t.feature).astype(int), "thr": t.threshold.astype(np.float32),
            "left": t.children_left.astype(int), "right": t.children_right.astype(int),
            "val": clf.classes_[t.value[:, 0, :].argmax(1)].astype(int)}


def predict_arrays(a, x):
    n = 0
    while a["feat"][n] >= 0:
        n = a["left"][n] if np.float32(x[a["feat"][n]]) <= a["thr"][n] else a["right"][n]
    return a["val"][n]


def evaluate(now, pred, fut):
    out = np.maximum(now, pred)
    rise = fut > now
    boost = out > now
    tp = int((boost & rise & (out >= fut)).sum())
    return {"n": int(len(now)), "rises": int(rise.sum()), "caught": tp,
            "recall_pct": round(100 * tp / max(rise.sum(), 1), 1),
            "boosts": int(boost.sum()), "false_boosts": int((boost & ~rise).sum()),
            "false_boost_pct_of_time": round(100 * (boost & ~rise).mean(), 2),
            "E_rel_pct": round(100 * E_REL[out].mean(), 2)}


def f1(now, pred, fut):
    r = evaluate(now, pred, fut)
    prec = r["caught"] / max(r["boosts"], 1)
    rec = r["caught"] / max(r["rises"], 1)
    return 0 if prec + rec == 0 else 2 * prec * rec / (prec + rec)


def header_c(a, meta):
    n = len(a["feat"])
    f = lambda xs, fmt: ", ".join(fmt % v for v in xs)
    return f"""// SINH TỰ ĐỘNG bởi analysis/g10_du_bao_bac.py — đừng sửa tay. {meta}
// Cây dự báo số bậc PM2.5 (AUTO_BP) sẽ TĂNG trong 15 phút tới (0–2). Đầu vào: {", ".join(FEATS)}
// pm: PM2.5 đã hiệu chỉnh (µg/m³); d5, d15: pm − PM 5 và 15 phút trước; gap: ngưỡng bậc kế tiếp − pm (≥ 150: 1e9 − pm).
#pragma once
#include <stdint.h>
#define DU_N_FEATS 4
#define DU_N_NODES {n}
static const int8_t DU_FEAT[DU_N_NODES] = {{{f(a["feat"], "%d")}}};
static const float DU_THR[DU_N_NODES] = {{{f(np.where(a["feat"] < 0, 0, a["thr"]), "%.8ef")}}};
static const int16_t DU_LEFT[DU_N_NODES] = {{{f(a["left"], "%d")}}};
static const int16_t DU_RIGHT[DU_N_NODES] = {{{f(a["right"], "%d")}}};
static const uint8_t DU_VAL[DU_N_NODES] = {{{f(a["val"], "%d")}}};  // số bậc tăng ở lá
static inline uint8_t duPredict(const float x[DU_N_FEATS]) {{
  int n = 0;
  while (DU_FEAT[n] >= 0) n = x[DU_FEAT[n]] <= DU_THR[n] ? DU_LEFT[n] : DU_RIGHT[n];
  return DU_VAL[n];
}}
"""


def run():
    X, y = dataset(g6_lane_b.load()["PM2.5"])
    n = len(y)
    i1, i2 = int(0.7 * n), int(0.85 * n)
    S = {"tr": slice(0, i1), "va": slice(i1, i2), "te": slice(i2, n)}
    now = band(X[:, 0])
    inc = np.clip(y - now, 0, 2)
    fit = lambda w, d: DecisionTreeClassifier(max_depth=d, min_samples_leaf=20, class_weight={0: 1, 1: w, 2: w},
                                              random_state=0).fit(X[S["tr"]], inc[S["tr"]])
    v = S["va"]
    scan = {}
    for w in (1, 3, 5):
        for d in range(2, 7):
            c = fit(w, d)
            scan[f"w{w}_d{d}"] = {"val_F1": round(f1(now[v], now[v] + c.predict(X[v]), y[v]), 3), "nodes": int(c.tree_.node_count)}
    key = max(scan, key=lambda k: scan[k]["val_F1"])
    w, depth = int(key[1:key.index("_")]), int(key[key.index("_d") + 2:])
    clf = fit(w, depth)
    A = export_arrays(clf)
    te = S["te"]
    Xt, yt, nt = X[te], y[te], now[te]
    res = {
        "data": "moitruongthudo site 48, 5 phút", "n": {k: len(range(n)[s]) for k, s in S.items()},
        "scan_val": scan, "class_weight_up": w, "depth": depth, "nodes": int(clf.tree_.node_count), "flash_B": int(clf.tree_.node_count) * 10,
        "label_dist_test": np.bincount(yt, minlength=5).tolist(),
        "test": {"Persistence (không nâng)": evaluate(nt, nt, yt),
                 "Ngoại suy pm + d15": evaluate(nt, band(Xt[:, 0] + Xt[:, 2]), yt),
                 "Cây dự báo (du)": evaluate(nt, np.minimum(nt + clf.predict(Xt), 4), yt)},
        "val_extrap_F1": round(f1(now[v], band(X[v, 0] + X[v, 2]), y[v]), 3),
        "importance": dict(zip(FEATS, np.round(clf.feature_importances_, 3).tolist())),
        "note": "Số liệu trạm không có xung > 113 µg/m³ hay d5 > 76; trong buồng, đầu vào vượt dải học rơi vào lá biên.",
    }
    return res, clf, A, X


def selftest():
    assert band(np.array([24.9, 25, 49.9, 80, 150, 500])).tolist() == [0, 1, 1, 3, 4, 4]
    idx = pd.date_range("2026-01-01", periods=10, freq="5min")
    X, y = dataset(pd.Series(np.arange(10.0) * 10, index=idx))
    assert X[0].tolist() == [30, 10, 30, 20] and y[0] == band(np.array([60.0]))[0], "đặc trưng tại t, nhãn tại t+15′"
    r = evaluate(np.array([0, 0, 1]), np.array([1, 0, 0]), np.array([1, 1, 1]))
    assert (r["rises"], r["caught"], r["false_boosts"]) == (2, 1, 0)
    print("selftest OK")


if __name__ == "__main__":
    selftest()
    if "--selftest" in sys.argv and "--header" not in sys.argv:
        sys.exit()
    res, clf, A, X = run()
    rng = np.random.default_rng(0)
    Xr = np.c_[rng.uniform(0, 600, 5000), rng.uniform(-200, 300, 5000), rng.uniform(-200, 400, 5000), rng.uniform(-10, 160, 5000)].astype(np.float32)
    for Z in (X, Xr):
        assert all(predict_arrays(A, x) == p for x, p in zip(Z, clf.predict(Z))), "mảng xuất khác sklearn"
    json.dump(res, open(os.path.join(HERE, "g10_du_bao_bac_results.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    if "--header" in sys.argv:
        path = sys.argv[sys.argv.index("--header") + 1]
        open(path, "w").write(header_c(A, f"sâu {res['depth']}, {res['nodes']} nút, trạm Nhân Chính 5 phút"))
        print("đã ghi", path)
