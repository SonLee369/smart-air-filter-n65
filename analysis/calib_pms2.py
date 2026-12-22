"""Hiệu chuẩn chéo hai PMS5003 (cửa hút ↔ cửa xả) khi quạt tắt, và tỉ số ra/vào theo mức quạt.

Vào: log 1 Hz của server/log_serial.py (cột pm25 = cửa hút, pm25_out = cửa xả, pwm, rpm, rh; dòng '#STAT pms a/b pms2 c/d lora x/y').
- Hiệu chuẩn: chỉ các dòng pwm = 0, trung bình 5 phút, hồi quy PM_vào = a·PM_ra + b và tỉ số qua gốc a0; theo dải độ ẩm.
- Bậc quạt: tỉ số ra/vào ở từng pwm (bỏ 60 s đầu mỗi bậc), η_sơ bộ = 1 − (ra/vào)/(ra/vào khi quạt tắt cùng lần chạy).
Chạy: .venv/bin/python analysis/calib_pms2.py [--selftest] [--cal <log quạt tắt>] [--steps <log bậc quạt, vd bài E1>]
      [--chamber <log bậc quạt KHÔNG màng, PMS cửa xả trong khoang (bài T5b)>]
Bài T5b: hiệu chuẩn a theo mức quạt đúng bố trí vận hành (khoang lấy mẫu, quạt cột chạy) nhưng tháo màng, nên η thật = 0;
a(p) = 1 / (ra/vào ở mức p). Khi có, η ở bài E1 tính thêm bằng a(p) cùng mức (eta_ap) thay cho a0 cạnh nhau.
Bài E1 (scripts/bench.sh start e1): gộp các lần lặp theo mức, báo η trung bình ± độ lệch chuẩn và độ dốc β của
η ∝ n^(−β) (hồi quy log η theo log tốc độ quay, các mức có quạt quay) để thay β giả định trong g2_control_sim.py.
Ra: analysis/calib_pms2_results.json
"""
import json
import os
import re
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CAL_LOG = "data/node_20261214_0413.csv"  # 14/12/2026 04:13–11:25, quạt tắt suốt lần chạy
STEP_LOG = "data/node_20261213_2247.csv"  # 13/12/2026, bậc quạt 0 / 40 / 80 %


def load(path):
    d = pd.read_csv(os.path.join(ROOT, path), comment="#", on_bad_lines="skip")
    d = d.apply(pd.to_numeric, errors="coerce").dropna(subset=["pc_unix", "pm25", "pm25_out", "pwm"])
    d.index = pd.to_datetime(d.pc_unix, unit="s") + pd.Timedelta(hours=7)
    return d


def stats(path):
    """Dòng #STAT cuối: khung đúng/tổng của hai PMS và gói LoRa được xác nhận/đã gửi."""
    last = None
    for line in open(os.path.join(ROOT, path), errors="ignore"):
        m = re.search(r"#STAT pms (\d+)/(\d+) pms2 (\d+)/(\d+) lora (\d+)/(\d+)", line)
        if m:
            last = list(map(int, m.groups()))
    return dict(zip(("pms_ok", "pms_all", "pms2_ok", "pms2_all", "lora_ack", "lora_sent"), last)) if last else None


def fit(x, y):
    a, b = np.polyfit(x, y, 1)
    r2 = 1 - np.sum((y - (a * x + b)) ** 2) / np.sum((y - y.mean()) ** 2)
    a0 = float(np.dot(x, y) / np.dot(x, x))
    return {"a": round(float(a), 3), "b": round(float(b), 2), "R2": round(float(r2), 3), "a0_through_origin": round(a0, 3), "n": int(len(x))}


def calib(d):
    q = d[d.pwm == 0][["pm25", "pm25_out", "rh"]].resample("5min").mean().dropna()
    out = {"period": [str(q.index[0]), str(q.index[-1])], "rh_mean": round(float(q.rh.mean()), 1),
           "pm25_in_range": [round(float(q.pm25.min()), 1), round(float(q.pm25.max()), 1)],
           "all": fit(q.pm25_out.values, q.pm25.values), "by_rh": {}}
    for lo, hi in ((0, 70), (70, 80), (80, 101)):
        s = q[(q.rh >= lo) & (q.rh < hi)]
        if len(s) >= 6:
            out["by_rh"][f"{lo}-{hi}"] = fit(s.pm25_out.values, s.pm25.values)
    return out


def steps(d):
    d = d.copy()
    d["blk"] = (d.pwm != d.pwm.shift()).cumsum()
    rows = []
    for _, g in d.groupby("blk"):
        g = g[g.index >= g.index[0] + pd.Timedelta(seconds=60)]
        if len(g) >= 30:
            rows.append({"pwm": int(g.pwm.iloc[0]), "n_s": len(g), "rpm": round(float(g.rpm.median()), 0),
                         "in": round(float(g.pm25.mean()), 1), "out": round(float(g.pm25_out.mean()), 1),
                         "ratio": round(float(g.pm25_out.sum() / g.pm25.sum()), 3)})
    r0 = [r["ratio"] for r in rows if r["pwm"] == 0]
    for r in rows:
        r["eta_rel_to_fan_off"] = round(1 - r["ratio"] / np.mean(r0), 3) if r0 else None
    return rows


def chamber_a(rows):
    """a(p) từ bậc quạt không màng (bài T5b): η thật = 0 nên vào = a(p)·ra; trả {duty: (a, sd giữa các lần lặp, số bậc)}."""
    df = pd.DataFrame(rows)
    df["a"] = 1 / df.ratio
    g = df.groupby("pwm")
    m = 1 / g.ratio.mean()  # nghịch đảo của tỉ số trung bình, cùng cách gộp với summarize()
    return {int(p): (round(float(m[p]), 3), round(float(g.a.std()[p]), 3) if g.size()[p] > 1 else None, int(g.size()[p]))
            for p in m.index}


def summarize(rows, a0=None, a_p=None):
    """Gộp các bậc cùng mức (nhiều lần lặp); η theo mốc quạt tắt, theo hệ số qua gốc a0 và (nếu có) theo a(p) đo trong khoang."""
    df = pd.DataFrame(rows)
    if a0:
        df["eta_a0"] = 1 - df.ratio * a0
    if a_p:
        df["eta_ap"] = [1 - r * a_p[p][0] if p in a_p else np.nan for p, r in zip(df.pwm, df.ratio)]
    agg = df.groupby("pwm").agg(n_steps=("ratio", "size"), rpm=("rpm", "median"), ratio=("ratio", "mean"),
                                eta=("eta_rel_to_fan_off", "mean"), eta_sd=("eta_rel_to_fan_off", "std"),
                                **({"eta_a0": ("eta_a0", "mean")} if a0 else {}),
                                **({"eta_ap": ("eta_ap", "mean")} if a_p else {})).round(3)
    out = {"by_pwm": agg.reset_index().to_dict(orient="records")}
    fitd = agg[(agg.index > 0) & (agg.eta > 0) & (agg.rpm > 0)]  # cột pwm là duty (lệnh 20 % → 19)
    if len(fitd) >= 3:
        slope = np.polyfit(np.log(fitd.rpm), np.log(fitd.eta), 1)[0]
        out["beta_fit"] = round(float(-slope), 3)  # η ∝ n^(−β); β < 0 nghĩa là η tăng theo tốc độ
    return out


def selftest():
    idx = pd.date_range("2026-01-01", periods=3600, freq="s")
    x = 20 + 10 * np.sin(np.arange(3600) / 300)
    d = pd.DataFrame({"pm25": 0.9 * x + 1, "pm25_out": x, "rh": 75.0, "pwm": 0, "rpm": 0}, index=idx)
    c = calib(d)["all"]
    assert abs(c["a"] - 0.9) < 1e-6 and abs(c["b"] - 1) < 1e-6 and c["R2"] > 0.999
    rpm = {0: 0, 20: 470, 40: 880, 60: 1290, 80: 1690, 95: 1980}
    rows = [{"pwm": p, "rpm": rpm[p], "ratio": 1.0 if p == 0 else 1 - 0.5 * (rpm[p] / 470) ** -0.5,
             "eta_rel_to_fan_off": 0.0 if p == 0 else 0.5 * (rpm[p] / 470) ** -0.5} for p in rpm for _ in range(3)]
    assert abs(summarize(rows)["beta_fit"] - 0.5) < 0.01  # agg làm tròn 3 chữ số
    ch = [{"pwm": p, "rpm": rpm[p], "eta_rel_to_fan_off": 0.0, "ratio": 1 / (1.2 + 0.001 * p)} for p in rpm for _ in range(2)]  # a tăng theo mức quạt
    a_p = chamber_a(ch)
    assert abs(a_p[40][0] - 1.24) < 1e-9 and a_p[40][2] == 2
    by = {r["pwm"]: r for r in summarize(ch, a_p=a_p)["by_pwm"]}
    assert all(abs(by[p]["eta_ap"]) < 1e-3 for p in rpm)  # không màng → η = 0 ở mọi mức
    print("selftest OK")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    cal_log, step_log = arg("--cal", CAL_LOG), arg("--steps", STEP_LOG)
    dc = load(cal_log)
    cal = calib(dc)
    st = steps(load(step_log))
    ch_log = arg("--chamber", None)
    a_p = chamber_a(steps(load(ch_log))) if ch_log else None
    R = {"calibration_fan_off": {"log": cal_log, **cal, "stat": stats(cal_log),
                                 "hours": round((dc.index[-1] - dc.index[0]).total_seconds() / 3600, 2)},
         "fan_steps": {"log": step_log, "steps": st, "stat": stats(step_log),
                       "summary": summarize(st, cal["all"]["a0_through_origin"], a_p)}}
    if a_p:
        R["chamber_a_by_pwm"] = {"log": ch_log, "a_sd_n": a_p}
    with open(os.path.join(HERE, "calib_pms2_results.json"), "w") as fh:
        json.dump(R, fh, ensure_ascii=False, indent=1)
    print(json.dumps(R, ensure_ascii=False, indent=1))
