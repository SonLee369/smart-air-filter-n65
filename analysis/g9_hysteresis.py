"""G9: chọn độ trễ h của quy tắc mức Tốt (tắt quạt khi PM2.5 < 25, bật lại khi ≥ 25 + h; quạt đang chạy tắt khi < 25 − h).
Ba chuỗi, mỗi chuỗi cho một thang thời gian của hệ thống:
  (1) nút 1 Hz: max(EMA 30 s, EMA 5 phút) của PM2.5 đã hiệu chỉnh (k 0,30) như firmware, log quạt tắt 14/12 (7,2 h)
      và lần ngoài ban công 05/12; chuỗi được nhân để trung vị = 25 [GIẢ ĐỊNH: dao động tỉ lệ với nồng độ];
  (2) trạm Nhân Chính 5 phút: Ĉ ≈ max(giá trị 5 phút, TB 10 phút, TB 1 giờ) như controller.py (không có dự báo);
  (3) giờ, tập kiểm tra C1 (g2): Ĉ = max(PM hiện tại, dự báo hiệu chỉnh) và bảng 0/40/40/40/95 → điện, PM cục bộ.
Chạy: .venv/bin/python analysis/g9_hysteresis.py [--selftest] → g9_hysteresis_results.json"""
import contextlib
import io
import json
import os
import runpy
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
BP, HS, K = 25.0, (0, 1, 2, 3, 4, 5), 0.30


def off_seq(c, h, bp=BP):
    """Giống goodOff() trong control.h: đang tắt → tắt khi c − h < bp; đang chạy → tắt khi c + h < bp."""
    out, prev = np.zeros(len(c), bool), None
    for i, x in enumerate(c):
        prev = out[i] = x + (0 if prev is None else -h if prev else h) < bp
    return out


def switches(off):
    return int(np.sum(off[1:] != off[:-1]))


def runs(off):
    """Độ dài (số bước) của các đoạn quạt chạy, bỏ đoạn đầu/cuối bị cắt."""
    b = np.flatnonzero(np.diff(off.astype(int)))
    lens = np.diff(b)
    return lens[~off[b[:-1] + 1]] if len(b) > 1 else np.array([], int)


def selftest():
    c = np.array([30, 24, 26, 24, 26, 21, 26, 27, 28, 20])
    assert list(off_seq(c, 0)) == [False, True, False, True, False, True, False, False, False, True]
    assert list(off_seq(c, 3)) == [False, False, False, False, False, True, True, True, False, True]
    assert switches(off_seq(c, 0)) == 7 and switches(off_seq(c, 3)) == 3
    assert list(runs(np.array([1, 0, 0, 1, 0, 1, 1], bool))) == [2, 1]
    print("selftest OK")


def node_series(f):
    d = pd.read_csv(f, comment="#", on_bad_lines="skip", usecols=["pm25", "pwm"])
    p = pd.to_numeric(d.pm25, errors="coerce").dropna().to_numpy() * K
    slow, fast = np.empty_like(p), np.empty_like(p)
    slow[0] = fast[0] = p[0]
    for i in range(1, len(p)):  # cùng hệ số firmware: EMA_ALPHA 1/300, EMA_FAST 1/30
        slow[i] = slow[i - 1] + (p[i] - slow[i - 1]) / 300
        fast[i] = fast[i - 1] + (p[i] - fast[i - 1]) / 30
    return np.maximum(slow, fast)[300:]  # bỏ 5 phút khởi động EMA


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit()
    R = {"note": __doc__.splitlines()[0], "h": list(HS)}

    # (1) nút 1 Hz
    R["node_1hz"] = {}
    for f in ("data/node_20261214_0413.csv", "data/node_20261205_2337.csv"):
        drv = node_series(os.path.join(ROOT, f))
        z = drv * BP / np.median(drv)
        dev = z - pd.Series(z).rolling(1800, center=True, min_periods=600).median().to_numpy()
        hours = len(z) / 3600
        R["node_1hz"][f] = {"hours": round(hours, 2), "scale_to_median25": round(BP / float(np.median(drv)), 2),
                            "dev_p95_abs": round(float(np.nanpercentile(np.abs(dev), 95)), 2),
                            "dev_p99_abs": round(float(np.nanpercentile(np.abs(dev), 99)), 2),
                            "switches_per_h": {h: round(switches(off_seq(z, h)) / hours, 1) for h in HS}}

    # (2) trạm 5 phút
    with contextlib.redirect_stdout(io.StringIO()):
        L = runpy.run_path(os.path.join(HERE, "g6_lane_b.py"), run_name="g9")
    s = L["load"]()["PM2.5"].dropna()
    s = s.asfreq("5min")
    c = pd.concat([s, s.rolling(2, min_periods=1).mean(), s.rolling(12, min_periods=6).mean()], axis=1).max(axis=1).dropna()
    days = len(c) / 288
    R["station_5min"] = {"n": len(c), "days": round(days, 1), "share_17_33_pct": round(100 * float(((c > 17) & (c < 33)).mean()), 1)}
    for h in HS:
        off = off_seq(c.to_numpy(), h)
        rl = runs(off)
        R["station_5min"][h] = {"switches_per_day": round(switches(off) / days, 2), "off_pct": round(100 * float(off.mean()), 1),
                                "on_runs_le_15min_pct": round(100 * float(np.mean(rl <= 3)), 1) if len(rl) else None}

    # (3) giờ, C1
    with contextlib.redirect_stdout(io.StringIO()):
        G = runpy.run_path(os.path.join(HERE, "g8_se_current_table.py"))
    now, fc_s, OLD = G["now"], G["G"]["fc_s"], G["OLD"]
    on_lvl = np.where(OLD == 95, 95.0, 40.0)
    days = len(now) / 24
    R["hourly_c1"] = {"hours": len(now)}
    for h in HS:
        r = {}
        for name, drv in (("bảng (PM hiện tại)", now), ("máy chủ (Ĉ = max(hiện tại, dự báo))", np.maximum(now, fc_s))):
            off = off_seq(drv, h)
            p = np.where(off, 0.0, on_lvl)
            r[name] = {"switches_per_day": round(switches(off) / days, 2), "off_pct": round(100 * float(off.mean()), 1),
                       "energy_pct_f0": round(G["energy"](p, 0.0), 3), "pm_local": round(G["pm"](p, "đo E1"), 4)}
        R["hourly_c1"][h] = r

    json.dump(R, open(os.path.join(HERE, "g9_hysteresis_results.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(R, ensure_ascii=False, indent=1))
