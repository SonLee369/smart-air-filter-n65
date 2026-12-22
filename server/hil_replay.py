"""Bài C3 – phát lại có phần cứng trong vòng (HIL): cùng một chuỗi PM2.5 giờ ghi sẵn, nén thời gian, được bơm vào khâu quyết
định của nút (lệnh 'inj'); ba bộ điều khiển chạy lần lượt trên nút với quạt quay thật: cố định / ngưỡng (control.h) / Edge AI
(cây chưng cất). Ghi log bằng log_serial.py; phân tích bằng analysis/hil_analyze.py.

Chạy: .venv/bin/python server/hil_replay.py [--start 2025-01-10] [--hours 24] [--step 6] [--fixed 40] [--port /dev/ttyACM0] [--dry-run]
Mặc định 3 × (20 s nghỉ + 24 × 6 s) + 15 s ≈ 8,5 phút. Mở cổng có thể reset nút; cuối bài nút được đặt lại 'ctl hybrid' + 'm auto'.
Giá trị bơm vào = PM2.5 giờ của trạm ĐSQ Mỹ (cùng thang mà cây được huấn luyện), coi như PM2.5 đã hiệu chỉnh của nút.
"""
import argparse
import os
import subprocess
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "..", "data", "raw", "openaq_7441_hanoi_us_embassy.csv")
REST = 20  # giây quạt về 0 trước mỗi bộ điều khiển (dốc 5 %/s: 95 % → 0 mất ~19 s)


def sequence(start, hours):
    """[(pm, dpm, giờ)] của `hours` giờ từ `start`; giá trị thiếu (−999) điền tiến."""
    pm = pd.read_csv(RAW)
    pm = pm[pm.parameter == "pm25"]
    s = pd.Series(pm.value.astype(float).values, pd.to_datetime(pm.datetime.str[:19])).where(lambda v: v >= 0)
    t0 = pd.Timestamp(start)
    s = s.reindex(pd.date_range(t0 - pd.Timedelta(hours=1), periods=hours + 1, freq="h")).ffill().bfill()
    assert s.notna().all(), "cửa sổ không có số liệu"
    return [(round(float(s.iloc[i]), 1), round(float(s.iloc[i] - s.iloc[i - 1]), 1), int(s.index[i].hour)) for i in range(1, len(s))]


def schedule(seq, step, fixed):
    """Danh sách (giây, lệnh) cho log_serial.py."""
    out, t = [], 5.0  # chờ nút khởi động lại nếu mở cổng làm reset
    for name, setup in (("fixed", [f"p {fixed}"]), ("bang", ["ctl bang", "m auto"]), ("edge", ["ctl edge", "m auto"])):
        out += [(t, "inj off"), (t + 0.2, "p 0")]
        t += REST
        out.append((t, f"mark hil {name} start"))
        for i, c in enumerate(setup):
            out.append((t + 0.2 * (i + 1), c))
        t += 0.2 * (len(setup) + 1)
        for pm, dpm, h in seq:
            out.append((t, f"inj {pm} {dpm} {h}"))
            t += step
    out += [(t, "mark hil end"), (t + 0.2, "inj off"), (t + 0.4, "ctl hybrid"), (t + 0.6, "m auto")]
    return out, t + 3


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2025-01-10")
    ap.add_argument("--hours", type=int, default=24)
    ap.add_argument("--step", type=float, default=6)
    ap.add_argument("--fixed", type=int, default=40)
    ap.add_argument("--port", default="/dev/ttyACM0")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    seq = sequence(a.start, a.hours)
    cmds, total = schedule(seq, a.step, a.fixed)
    assert len(cmds) == 3 * (2 + 1 + a.hours) + 3 + 2 + 4 and all(len(c) <= 40 for _, c in cmds), "lệnh quá dài cho bộ đệm 40 ký tự của nút"
    print(f"{len(seq)} giờ từ {a.start}, PM {min(p for p, _, _ in seq)}–{max(p for p, _, _ in seq)} µg/m³; "
          f"{len(cmds)} lệnh, {total / 60:.1f} phút")
    if a.dry_run:
        for t, c in cmds[:12]:
            print(f"{t:7.1f}  {c}")
        sys.exit(0)
    subprocess.run([sys.executable, os.path.join(HERE, "log_serial.py"), a.port, str(total)] + [f"{t:.1f}:{c}" for t, c in cmds], check=True)
