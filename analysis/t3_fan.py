"""Bài T3 – lưu lượng và công suất quạt theo mức, từ phiếu ghi tay data/do_tay/t3_quat.csv.

Q = trung bình 5 điểm vận tốc × A_x × 3600 (m³/h); P = u_24 · i_24 (W).
Kiểm tra hai giả định của mô phỏng (mục 2.5.1, 3.7.2): Q ∝ n (hồi quy qua gốc) và P ∝ n³ (số mũ k của P = c·n^k).
Chạy: .venv/bin/python analysis/t3_fan.py [--selftest] [phiếu.csv]
Ra: analysis/t3_fan_results.json
"""
import json
import os
import re
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SHEET = os.path.join(os.path.dirname(HERE), "data", "do_tay", "t3_quat.csv")


def analyse(df, ax):
    df = df.dropna(subset=["rpm", "v1", "u_24", "i_24"]).copy()
    if len(df) < 3:
        raise SystemExit("phiếu T3 chưa đủ 3 mức có số đo")
    v = df[[c for c in df if re.fullmatch(r"v\d", c)]].astype(float)
    df["v_mean"], df["v_cv"] = v.mean(axis=1), v.std(axis=1) / v.mean(axis=1)
    df["Q_m3h"] = df.v_mean * ax * 3600
    df["P_W"] = df.u_24 * df.i_24
    run = df[df.rpm > 0]
    cq = float(np.dot(run.rpm, run.Q_m3h) / np.dot(run.rpm, run.rpm))
    r2q = 1 - np.sum((run.Q_m3h - cq * run.rpm) ** 2) / np.sum((run.Q_m3h - run.Q_m3h.mean()) ** 2)
    k, lc = np.polyfit(np.log(run.rpm), np.log(run.P_W), 1)
    pmax, nmax = run.P_W.max(), run.rpm.max()
    df["E_measured"] = df.P_W / pmax
    df["E_cube"] = (df.rpm / nmax) ** 3
    return {"A_x_m2": ax, "Q_per_rpm_m3h": round(cq, 4), "Q_proportional_R2": round(float(r2q), 3),
            "power_exponent_k": round(float(k), 2), "P_max_W": round(float(pmax), 2),
            "table": df[["lenh_pct", "rpm", "v_mean", "v_cv", "Q_m3h", "P_W", "E_measured", "E_cube"]].round(3).to_dict(orient="records")}


def read(path):
    ax = None
    for line in open(path, encoding="utf-8"):
        m = re.match(r"#\s*A_x_m2\s*=\s*([0-9.,]+)", line)
        if m:
            ax = float(m.group(1).replace(",", "."))
    if not ax:
        raise SystemExit("chưa điền A_x_m2 trong phiếu")
    return pd.read_csv(path, comment="#"), ax


def selftest():
    n = np.array([0, 470, 880, 1290, 1690, 1980.0])
    df = pd.DataFrame({"lenh_pct": [0, 20, 40, 60, 80, 95], "rpm": n, "u_24": 24.0, "i_24": 2.0 * (n / 1980) ** 3})
    for i in range(1, 6):
        df[f"v{i}"] = n / 1980 * 5.0
    r = analyse(df, 0.01)
    assert abs(r["power_exponent_k"] - 3) < 1e-6 and r["Q_proportional_R2"] > 0.999
    print("selftest OK")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    df, ax = read(args[0] if args else SHEET)
    R = analyse(df, ax)
    json.dump(R, open(os.path.join(HERE, "t3_fan_results.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(R, ensure_ascii=False, indent=1))
