"""Độ nhạy của quyết định quạt theo hệ số hiệu chỉnh k (PM2.5_hc = k · PM2.5_nút, mục 3.8.1).

Phát lại số đo thô PM2.5 của nút (data/cotloc.db) qua đúng hàm chọn mức của server/controller.py
(bộ tối ưu, η đo E1, trễ ±3, ≥150 → 95 %) và bảng mức tại nút (20/40/40/40/95 trên 25/50/80/150, trễ ±3),
với k quét 0,15–0,70, mỗi 5 phút như controller; so với k = 0,30 đang nạp.
Đầu vào quyết định = max(TB giờ, TB 10 phút) · k.
shortcut: bỏ qua dự báo XGBoost (cần thời tiết lịch sử); dự báo nhận đầu vào đã nhân k nên cũng xấp xỉ tỉ lệ với k.

Chạy:  .venv/bin/python analysis/k_sensitivity.py [--selftest]
"""
import json
import os
import sqlite3
import sys

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "server"))
import controller as C  # noqa: E402

K_NOW = 0.30
K_GRID = np.round(np.arange(0.15, 0.701, 0.05), 2)
# k suy từ tỉ số nút/trạm theo độ ẩm (mục 3.8.1): 1/1,6 (RH ≤ 80 %), 1/2,9 (80–90 %), 1/3,1 (> 90 %); 0,33 ước lượng lại
K_EVIDENCE = {"0,33 (ước lượng lại)": 0.33, "1/1,6 (RH ≤ 80%)": 0.625, "1/2,9 (RH 80–90%)": 0.345, "1/3,1 (RH > 90%)": 0.323}
STEP, GAP = 300, 900  # chu kỳ controller; khoảng trống > 15 phút → nút đã về tự động, reset trễ


def thresholds():
    """Ngưỡng Ĉ mà bộ tối ưu (không trễ) đổi mức, quét 0,1 µg/m³."""
    out, prev = [], None
    for c in np.arange(0, 160, 0.1):
        p = C.optimal_pwm(float(c))
        if prev is not None and p != prev:
            out.append((round(float(c), 1), prev, p))
        prev = p
    return out


def load():
    con = sqlite3.connect(os.path.join(ROOT, "data", "cotloc.db"))
    t, v = np.array(con.execute("select recv, pm25 from telemetry where node=1 and pm25 is not null order by recv").fetchall()).T
    return t, v


def drives(t, v):
    """(thời điểm, max(TB giờ, TB 10 phút) thô) mỗi 5 phút, như controller (TB giờ = giờ đồng hồ hiện tại)."""
    out = []
    for now in np.arange(t[0] + STEP, t[-1] + 1, STEP):
        m10 = v[(t > now - 600) & (t <= now)]
        if not len(m10):
            continue
        h0 = now - (now + 7 * 3600) % 3600  # đầu giờ địa phương
        mh = v[(t >= h0) & (t <= now)]
        out.append((now, max(m10.mean(), mh.mean() if len(mh) else 0)))
    return np.array(out)


def run(d, k, policy):
    lv, last, res = None, None, []
    for now, raw in d:
        if last is not None and now - last > GAP:
            lv = None
        c = k * raw
        if policy == "optimal":
            lv = C.optimal_pwm(c, lv)
            res.append(lv)
        else:
            lv = C.pm_band(c) if lv is None else C.auto_band(lv, c)
            res.append(C.AUTO_PWM[lv])
        last = now
    return np.array(res)


def energy(p):
    r = np.array([C._interp(x * 0.95, C._DUTY, C._RPM) / C._RPM[-1] for x in p])
    return 100 * float(np.mean(r ** 3))


def selftest():
    th = thresholds()
    assert [x[2] for x in th] == [20, 40, 95], th
    assert 3 < th[0][0] < 6 and 22 < th[1][0] < 27, th  # ngưỡng ngầm định ≈ 4,5 / 24,5 ghi trong quyển
    d = np.array([[0, 10.0], [300, 100.0], [600, 100.0], [5000, 10.0]])
    assert run(d, 0.3, "optimal").tolist() == [0, 40, 40, 0]  # Ĉ = 3 < 4,5 → tắt
    assert run(d, 0.3, "table").tolist() == [20, 40, 40, 20]
    print("selftest OK", th)


def main():
    th = thresholds()
    t, v = load()
    d = drives(t, v)
    raw = d[:, 1]
    R = {"n_cycles": int(len(d)), "period": [str(np.datetime64(int(t[0]), "s")), str(np.datetime64(int(t[-1]), "s"))],
         "raw_drive_percentiles": {q: round(float(np.percentile(raw, q)), 1) for q in (5, 25, 50, 75, 95)},
         "optimal_thresholds": th, "k_now": K_NOW, "policies": {}}
    for pol in ("optimal", "table"):
        base = run(d, K_NOW, pol)
        rows = {}
        for k in K_GRID:
            p = run(d, float(k), pol)
            rows[f"{k:.2f}"] = {"diff_vs_k030_pct": round(100 * float(np.mean(p != base)), 1),
                                "share_pct": {int(x): round(100 * float(np.mean(p == x)), 1) for x in sorted(set(p))},
                                "energy_pct_of_max": round(energy(p), 2)}
        ev = {name: round(100 * float(np.mean(run(d, k, pol) != base)), 1) for name, k in K_EVIDENCE.items()}
        R["policies"][pol] = {"by_k": rows, "diff_vs_k030_at_evidence_k_pct": ev}
    # k tới hạn: k mà Ĉ = k·raw vượt ngưỡng 20→40 (≈24,5) ở các phân vị thô
    c40 = th[1][0]
    R["k_crit_20_to_40"] = {q: round(c40 / val, 3) for q, val in R["raw_drive_percentiles"].items() if val > 0}
    out = os.path.join(ROOT, "analysis", "k_sensitivity_results.json")
    json.dump(R, open(out, "w"), ensure_ascii=False, indent=1)
    print(json.dumps(R, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
