"""G11 – Mô phỏng chế độ hybrid đang chạy (0/40/60/80/95 %) so với bảng V3 (0/40/40/40/95 %).

Phần A: 6 582 giờ của tập kiểm tra D3; hybrid có và không có phần nâng bậc của XGBoost (như server/controller.py).
Phần B: 15 % cuối số liệu 5 phút trạm Nhân Chính (tập kiểm tra của g10); hybrid có và không có cây du (du_tree.h); du chỉ nâng khi quạt đang chạy.
Mức chọn tại t áp cho bước kế tiếp. PM cục bộ = PM·(1 − α·CADR), E = f0 + (1 − f0)·(n/n_max)³ khi quạt chạy, như g2/g8
[GIẢ ĐỊNH: α = 0,05, E ∝ n³]. Dùng mô hình đã lưu, không huấn luyện lại và không ghi đè kết quả của script khác.
shortcut: bỏ dốc quạt 5 %/s và ba nhịp chờ ở 25–28 µg/m³ (vài giây, nhỏ hơn bước 5 phút); cần thì phát lại log 1 Hz.
shortcut: chưa ghép XGBoost với du (không có thời tiết giờ cho 11–12/2026); tải thời tiết thì ghép được.

Chạy: .venv/bin/python analysis/g11_hybrid_sim.py [--selftest]  → analysis/g11_hybrid_sim_results.json
"""
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "server")]
import controller as C  # noqa: E402
import g10_du_bao_bac as g10  # noqa: E402
import g6_lane_b  # noqa: E402

LEVELS = np.array(C.LEVELS, float)
# Đường η: (lệnh %, η), nội suy tuyến tính. 16/12: mức 60 và 80 % không đo, chỉ là nội suy giữa 40 và 95 %.
ETA = {"đo E1 (14/12)": (list(C.ETA_E1), list(C.ETA_E1.values())), "đo hiện trường (16/12)": ([20, 40, 95], [0.591, 0.6545, 0.8098]),
       "lý tưởng": ([20, 95], [1.0, 1.0])}
F0 = (0.0, 0.1, 0.3)
V1, V3, HYB = (20, 40, 60, 80, 95), C.AUTO_PWM, C.HYBRID_PWM


def rpm(p):
    return np.interp(np.asarray(p, float) * 0.95, C._DUTY, C._RPM) / C._RPM[-1]


def cadr(p, eta):
    return rpm(p) * np.interp(p, *ETA[eta])  # p = 0 → rpm = 0


def energy(p, f0=0.0):
    return np.where(np.asarray(p) > 0, f0 + (1 - f0) * rpm(p) ** 3, 0.0)


def bands(pm, contig, rule):
    out, lv = [], None
    for v, c in zip(pm, contig):
        lv = C.pm_band(v) if lv is None or not c else rule(lv, v)
        out.append(lv)
    return np.array(out)


def xgb_boost(b, forecast):
    """Như hybrid_decision: dự báo chỉ nâng một bậc, chỉ từ bậc 1 và 2 (tối đa 80 %)."""
    bp = np.array(C.AUTO_BP)[np.minimum(b, 3)]
    return b + ((b > 0) & (b < 3) & (forecast >= bp))


def optimal(drive, lam, eta, off):
    j = drive[:, None] * (1 - C.ALPHA * cadr(LEVELS, eta)) + lam * energy(LEVELS)
    return np.where(off, 0.0, LEVELS[j.argmin(1)])


def boot(pa, pb, nxt, day, eta, n=2000):
    """KTC 95 % theo khối ngày của (b − a): điện (điểm % tối đa) và PM cục bộ (âm = b sạch hơn)."""
    d = np.c_[100 * (energy(pb) - energy(pa)), -nxt * C.ALPHA * (cadr(pb, eta) - cadr(pa, eta))]
    _, inv = np.unique(day, return_inverse=True)
    m = inv.max() + 1
    s = np.c_[np.bincount(inv, d[:, 0]), np.bincount(inv, d[:, 1]), np.bincount(inv)]
    rng = np.random.default_rng(42)
    t = np.array([s[rng.integers(0, m, m)].sum(0) for _ in range(n)])
    q = lambda x: [round(float(v), 4) for v in np.percentile(x, (2.5, 97.5))]
    return {"energy_pts": q(t[:, 0] / t[:, 2]), "pm_local": q(t[:, 1] / t[:, 2])}


def report(pols, nxt, contig, day, step_h, pairs):
    amb = float(nxt.mean())
    out = {"n": len(nxt), "days": int(len(np.unique(day))), "ambient_pm25": round(amb, 3), "policies": {}, "ci95": {}}
    for n, p in pols.items():
        out["policies"][n] = {
            "energy_pct": {str(f): round(100 * float(energy(p, f).mean()), 2) for f in F0},
            "pm_reduction": {e: round(float(np.mean(nxt * C.ALPHA * cadr(p, e))), 4) for e in ETA},
            "switches_per_day": round(float(np.sum((np.diff(p) != 0) & contig[1:]) / (len(p) * step_h / 24)), 2),
            "share_pct": {int(v): round(100 * float(np.mean(p == v)), 1) for v in np.unique(p)}}
    for a, b in pairs:
        out["ci95"][f"{b} − {a}"] = {e: boot(pols[a], pols[b], nxt, day, e) for e in ETA}
    return out


def part_a():
    import xgboost as xgb
    # Chỉ chạy phần dựng dữ liệu của D3, dừng trước đoạn huấn luyện và ghi tệp
    path = os.path.join(HERE, "d3_baseline.py")
    src, sep, _ = open(path).read().partition("# ---------- XGBoost: so")
    assert sep, "không tìm thấy mốc tách trong d3_baseline.py"
    ns = {"__file__": path}
    exec(src, ns)
    te = ns["te"]
    fc = C.Forecaster()
    raw = np.expm1(fc.model.predict(xgb.DMatrix(te[fc.feats].values, feature_names=fc.feats), iteration_range=(0, fc.n_trees)))
    now, nxt = te.pm_lag0.values, te.y.values
    rmse = float(np.sqrt(np.mean((raw - nxt) ** 2)))
    assert abs(rmse - 14.05) < 0.02, rmse
    fcs = (1 + raw) * C.SMEAR - 1
    contig = np.r_[False, np.diff(te.index.values) == np.timedelta64(1, "h")]
    day = te.index.floor("D").values
    old, hb = bands(now, contig, C.auto_band), bands(now, contig, C.hybrid_band)
    P = {"V1 20/40/60/80/95": np.take(V1, old), "V3 0/40/40/40/95": np.take(V3, old), "hybrid, chỉ số đo": np.take(HYB, hb),
         "hybrid + XGBoost": np.take(HYB, xgb_boost(hb, fcs))}
    assert abs(100 * energy(P["V1 20/40/60/80/95"]).mean() - 21.063) < 0.01 and abs(100 * energy(P["V3 0/40/40/40/95"]).mean() - 8.999) < 0.01
    v3, h0, h1 = list(P)[1:]
    R = report(P, nxt, contig, day, 1, ((v3, h0), (v3, h1), (h0, h1)))
    R["forecast_rmse"] = round(rmse, 3)
    boosted = P[h1] > P[h0]
    R["xgb_boost"] = {"hours": int(boosted.sum()), "pct": round(100 * float(boosted.mean()), 1),
                      "correct_pct": round(100 * float(np.mean([C.pm_band(v) > b for v, b in zip(nxt[boosted], hb[boosted])])), 1)}
    # Bộ tối ưu có quy tắc tắt ở mức Tốt, đọc điện năng ở cùng mức giảm PM với hybrid + XGBoost
    drive = np.maximum(now, fcs)
    off, prev = [], None
    for v in drive:
        prev = v + (0 if prev is None else -3 if prev else 3) < C.AUTO_BP[0]
        off.append(prev)
    R["optimizer_at_same_pm_as_hybrid_xgb"] = {}
    for e in ETA:
        cv = np.array([(np.mean(nxt * C.ALPHA * cadr(p, e)), 100 * energy(p).mean())
                       for p in (optimal(drive, l, e, np.array(off)) for l in np.logspace(-2, 3.5, 80))])
        cv, tgt = cv[np.argsort(cv[:, 0])], np.mean(nxt * C.ALPHA * cadr(P[h1], e))
        e1 = 100 * float(energy(P[h1]).mean())
        en = float(np.interp(tgt, cv[:, 0], cv[:, 1])) if cv[0, 0] <= tgt <= cv[-1, 0] else None
        R["optimizer_at_same_pm_as_hybrid_xgb"][e] = {"energy_pct": en and round(en, 2), "saving_pct": en and round(100 * (1 - en / e1), 1)}
    return R


def du_predict():
    """Đọc cây đang nạp từ du_tree.h."""
    h = open(os.path.join(HERE, "..", "firmware", "node_idf", "main", "du_tree.h")).read()
    arr = lambda n: np.array([float(x.rstrip("f")) for x in re.search(rf"DU_{n}\[DU_N_NODES\] = \{{([^}}]*)\}}", h).group(1).split(", ")])
    a = {k: arr(n).astype(int) for k, n in (("feat", "FEAT"), ("left", "LEFT"), ("right", "RIGHT"), ("val", "VAL"))}
    a["thr"] = arr("THR").astype(np.float32)
    return lambda X: np.array([g10.predict_arrays(a, x) for x in X])


def part_b():
    p = g6_lane_b.load()["PM2.5"]
    X, _ = g10.dataset(p)
    ok = (p.notna() & p.shift(1).notna() & p.shift(3).notna() & p.shift(-g10.H).notna()).values  # các hàng dataset() giữ lại
    idx = p.index[ok]
    assert len(idx) == len(X) and np.allclose(p[ok].values, X[:, 0], atol=1e-3)
    a = int(0.85 * len(X))
    X, idx, nxt = X[a:], idx[a:], p.shift(-1)[ok].values[a:]
    keep = ~np.isnan(nxt)
    X, idx, nxt = X[keep], idx[keep], nxt[keep]
    contig = np.r_[False, np.diff(idx.values) == np.timedelta64(5, "m")]
    now = X[:, 0].astype(float)
    hb = bands(now, contig, C.hybrid_band)
    du = np.minimum(4, g10.band(now) + du_predict()(X))
    P = {"V3 0/40/40/40/95": np.take(V3, bands(now, contig, C.auto_band)), "hybrid, chỉ số đo": np.take(HYB, hb),
         "hybrid + du": np.take(HYB, np.where((hb > 0) & (du > g10.band(now)), np.maximum(hb, du), hb))}
    v3, h0, h1 = P
    R = report(P, nxt, contig, idx.floor("D").values, 1 / 12, ((v3, h0), (v3, h1), (h0, h1)))
    R["period"] = [str(idx[0]), str(idx[-1])]
    R["du_raised_pct"] = round(100 * float(np.mean(P[h1] > P[h0])), 1)
    return R


def selftest():
    assert bands([60, 48, 46, 24, 26], [False, True, True, True, True], C.hybrid_band).tolist() == [2, 2, 1, 0, 1]
    assert xgb_boost(np.array([0, 1, 1, 2, 3, 4]), np.array([99, 49, 50, 80, 999, 999])).tolist() == [0, 1, 2, 3, 3, 4]
    assert energy([0, 95], 0.3).tolist() == [0, 1] and cadr(0, "lý tưởng") == 0
    # cùng quyết định với hybrid_decision thật của máy chủ
    last = {"recv": 0, "ts": 0, "flags": 0, "seq": 1}
    for prev in (None, 1, 2, 3, 4):
        for pm in (10, 24, 26, 49, 51, 78, 81, 148, 151):
            for f in (10, 55, 90, 200):
                d, b = C.hybrid_decision({**last, "pm25": pm / C.cal(1)}, prev, f, 0)
                mine = C.pm_band(pm) if prev is None else C.hybrid_band(prev, pm)
                assert b == mine and d["pwm"] == HYB[int(xgb_boost(np.array([mine]), np.array([f]))[0])]
    print("selftest OK")


if __name__ == "__main__":
    selftest()
    if "--selftest" in sys.argv:
        sys.exit()
    R = {"alpha": C.ALPHA, "A_gio": part_a(), "B_5phut": part_b()}
    with open(os.path.join(HERE, "g11_hybrid_sim_results.json"), "w") as fh:
        json.dump(R, fh, ensure_ascii=False, indent=1)
    print(json.dumps(R, ensure_ascii=False, indent=1))
