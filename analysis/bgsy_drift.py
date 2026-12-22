"""Trôi BGSY210 khi quạt tắt: tỉ số BGSY/PMS (thô) phụ thuộc RH, nhiệt độ, thời gian quạt tắt hay mức bụi?

Nguồn: log 1 Hz data/node_*.csv + bản tin LoRa trong data/cotloc.db (từ 05/12). Chỉ lấy phút quạt tắt (pwm = 0),
PMS ≥ 10 µg/m³ thô. Gộp trung bình theo phút; "phút tắt" = số phút liên tục quạt tắt tới thời điểm đó.
Ra: analysis/bgsy_drift_results.json (tương quan Spearman, bảng theo khoảng RH, các đợt trôi > 1,3).
Chạy: .venv/bin/python analysis/bgsy_drift.py
"""
import glob, io, json, sqlite3
import numpy as np
import pandas as pd


def load():
    parts = []
    for f in sorted(glob.glob("data/node_*.csv")):
        lines = [l for l in open(f).read().splitlines() if not l.startswith("#")]
        d = pd.read_csv(io.StringIO("\n".join(lines))).apply(pd.to_numeric, errors="coerce")
        parts.append(pd.DataFrame({"t": d.pc_unix, "pms": d.pm25, "bg": d.pm25_out, "rh": d.rh, "temp": d.temp_c, "pwm": d.pwm}))
    db = pd.read_sql("select recv t, pm25 pms, pm25_out bg, rh, temp, pwm from telemetry where node=1", sqlite3.connect("data/cotloc.db"))
    n = pd.concat(parts + [db]).dropna(subset=["pms", "bg", "pwm"])
    n.index = pd.to_datetime(n.t, unit="s") + pd.Timedelta(hours=7)
    return n.sort_index().loc["2026-12-05":]


def minutes(n):
    m = n.resample("1min").agg({"pms": "mean", "bg": "mean", "rh": "mean", "temp": "mean", "pwm": "max"}).dropna(subset=["pms", "bg"])
    off = m.pwm == 0
    # phút tắt liên tục: đếm lại khi quạt chạy hoặc khi hở số liệu > 5 phút
    gap = m.index.to_series().diff() > pd.Timedelta("5min")
    run = (~off | gap).cumsum()
    m["off_min"] = off.groupby(run).cumsum()
    m = m[off & (m.pms >= 10)].copy()
    m["ratio"] = m.bg / m.pms
    return m


def analyse(m):
    R = {"n_min": len(m), "period": [str(m.index.min()), str(m.index.max())],
         "spearman_ratio_vs": {c: round(float(m.ratio.corr(m[c], method="spearman")), 2) for c in ("rh", "temp", "off_min", "pms")},
         "by_rh": {}, "drift_episodes": []}
    for lo, hi in ((0, 70), (70, 80), (80, 90), (90, 101)):
        s = m[(m.rh >= lo) & (m.rh < hi)].ratio
        if len(s): R["by_rh"][f"{lo}-{hi}"] = {"n": len(s), "median": round(float(s.median()), 2),
                                               "p10": round(float(s.quantile(.1)), 2), "p90": round(float(s.quantile(.9)), 2)}
    hi = m.ratio > 1.3  # trong nhà ổn định 0,9–1,15
    ep = (hi != hi.shift()).cumsum()[hi]
    for _, g in m[hi].groupby(ep):
        if len(g) >= 5:
            R["drift_episodes"].append({"start": str(g.index[0]), "min": len(g), "ratio": [round(float(g.ratio.iloc[0]), 2), round(float(g.ratio.max()), 2)],
                                        "rh": round(float(g.rh.mean()), 0), "temp": round(float(g.temp.mean()), 1), "pms": round(float(g.pms.mean()), 0)})
    R["share_ratio_gt_1_3"] = round(float(hi.mean()), 3)
    return R


if __name__ == "__main__":
    m = minutes(load())
    assert (m.off_min >= 1).all() and (m.ratio > 0).all()
    R = analyse(m)
    print(json.dumps(R, ensure_ascii=False, indent=1))
    json.dump(R, open("analysis/bgsy_drift_results.json", "w"), ensure_ascii=False, indent=1)
