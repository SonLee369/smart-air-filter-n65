"""Phân tích bài C3 (phát lại HIL, server/hil_replay.py): bảng điện năng / PM2.5 cục bộ / S_E của ba bộ điều khiển chạy trên nút,
và đối chiếu từng quyết định của nút với bản sao Python (bảng ngưỡng control.h; cây đọc thẳng từ edge_tree.h đang nạp).

Chạy: .venv/bin/python analysis/hil_analyze.py data/node_YYYYMMDD_HHMM.csv | --selftest
Ra: analysis/hil_<tên log>_results.json và bảng in ra.
- Điện năng: E = TB (rpm/RPM_MAX)³ trên toàn đoạn của mỗi bộ (giả định công suất ∝ rpm³, mục 2.5.1) — khi có cột công suất INA226
  trong CSV thì thay bằng Wh đo `[CHƯA CÓ]`.
- PM2.5 cục bộ: mô hình hộp như g2_control_sim.py, màng lý tưởng: PM·(1 − α·rpm/RPM_MAX), α = 0,05, rpm đo thật trong từng bước.
- S_E = (E_ngưỡng − E_x)/E_ngưỡng. Chỉ có 3 điểm nên KHÔNG ở cùng mức PM: luôn đọc kèm ΔPM.
"""
import json
import os
import re
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
HEADER = os.path.join(HERE, "..", "firmware", "node_idf", "main", "edge_tree.h")
BP, PWM, HYST = (25, 50, 80, 150), (20, 40, 60, 80, 95), 3  # trùng include/control.h
RPM_MAX, ALPHA = 1980.0, 0.05


def load_tree(path=HEADER):
    src = open(path).read()
    arr = lambda n: np.array([float(v.rstrip("f")) for v in re.search(n + r"\[EDGE_N_NODES\] = \{([^}]*)\}", src).group(1).split(",")])
    return {k: arr(n) for k, n in (("feat", "EDGE_FEAT"), ("thr", "EDGE_THR"), ("left", "EDGE_LEFT"), ("right", "EDGE_RIGHT"), ("val", "EDGE_VAL"))}


def tree_predict(T, x):
    n = 0
    while T["feat"][n] >= 0:
        f = int(T["feat"][n])
        n = int(T["left"][n] if np.float32(x[f]) <= np.float32(T["thr"][n]) else T["right"][n])
    return int(T["val"][n])


def band(pm):
    i = 0
    while i < 4 and pm >= BP[i]:
        i += 1
    return i


def replica(ctl, steps, T, fixed=40):
    """Mức quạt (% lệnh) bản sao Python cho từng bước, cùng logic trễ ±3 với firmware (autoTick lặp mỗi giây → lặp tới điểm dừng)."""
    out, pct, lvl = [], -1, -1
    for s in steps:
        if ctl == "fixed":
            out.append(fixed)
            continue
        for _ in range(10):
            if ctl == "bang":
                up, dn = band(s["pm"] - HYST), band(s["pm"] + HYST)
                lvl = band(s["pm"]) if lvl < 0 else up if up > lvl else dn if dn < lvl else lvl
                new = PWM[lvl]
            else:
                x = [s["pm"], s["dpm"], s["rh"], s["t"], s["h"], 20 if pct < 0 else pct]
                if pct < 0:
                    new = tree_predict(T, x)
                else:
                    up = tree_predict(T, [x[0] - HYST] + x[1:])
                    dn = tree_predict(T, [x[0] + HYST] + x[1:])
                    new = up if up > pct else dn if dn < pct else pct
            if new == pct:
                break
            pct = new
        out.append(pct)
    return out


def parse(path):
    """Trả về {bộ: {"steps": [...], "rows": DataFrame}} từ log của log_serial.py."""
    marks, injs, autos, rows = [], [], [], []
    for line in open(path):
        line = line.rstrip("\n")
        if line.startswith("#"):
            m = re.match(r"#(\d+) (.*)", line)
            if not m:
                continue
            t, body = float(m.group(1)), m.group(2)
            if (mm := re.match(r"#MARK hil (\w+)", body)):
                marks.append((t, mm.group(1)))
            elif (mm := re.match(r"#INJ pm ([\d.]+) dpm (-?[\d.]+) h (\d+) rh (\S+) t (\S+)", body)):
                injs.append({"time": t, "pm": float(mm.group(1)), "dpm": float(mm.group(2)), "h": int(mm.group(3)),
                             "rh": float(mm.group(4)), "t": float(mm.group(5))})
            elif (mm := re.match(r"#AUTO .*-> quat (\d+)%", body)):
                autos.append((t, int(mm.group(1))))
        elif line and line[0].isdigit():
            rows.append(line.split(","))
    df = pd.DataFrame(rows).iloc[:, [0, 10, 11]].astype(float)
    df.columns = ["time", "pwm", "rpm"]
    seg = {}
    bounds = marks + [(np.inf, "end")]
    for (t0, name), (t1, _) in zip(bounds[:-1], bounds[1:]):
        if name == "end":
            continue
        st = [s for s in injs if t0 <= s["time"] < t1]
        for i, s in enumerate(st):  # mức của nút ở cuối bước = #AUTO cuối cùng trước bước kế (hoặc mức trước đó)
            te = st[i + 1]["time"] if i + 1 < len(st) else t1
            prev = [p for tt, p in autos if t0 <= tt < te]
            s["node_pct"] = prev[-1] if prev else None
            s["end"] = te
        seg[name] = {"steps": st, "rows": df[(df.time >= (st[0]["time"] if st else t0)) & (df.time < t1)]}
    return seg


def analyze(seg, T, fixed=40):
    R = {"controllers": {}}
    for name, d in seg.items():
        st, rows = d["steps"], d["rows"]
        rep = replica(name, st, T, fixed)
        node = [s["node_pct"] if name != "fixed" else fixed for s in st]
        pm_loc = []
        for s in st:
            r = rows[(rows.time >= s["time"]) & (rows.time < s["end"])].rpm
            pm_loc.append(s["pm"] * (1 - ALPHA * min(1.0, r.mean() / RPM_MAX)) if len(r) else np.nan)
        R["controllers"][name] = {
            "steps": len(st),
            "decision_agreement_pct": round(100 * float(np.mean([a == b for a, b in zip(node, rep)])), 1) if st else None,
            "node_levels": node, "replica_levels": rep,
            "energy_rel_pct": round(100 * float(np.mean((rows.rpm / RPM_MAX) ** 3)), 3),
            "mean_rpm": round(float(rows.rpm.mean()), 1),
            "pm_in_mean": round(float(np.mean([s["pm"] for s in st])), 3),
            "pm_local_mean": round(float(np.nanmean(pm_loc)), 4)}
    if "bang" in R["controllers"]:
        b = R["controllers"]["bang"]
        for n, c in R["controllers"].items():
            c["S_E_vs_bang_pct"] = round(100 * (b["energy_rel_pct"] - c["energy_rel_pct"]) / b["energy_rel_pct"], 1) if b["energy_rel_pct"] else None
            c["dPM_vs_bang"] = round(c["pm_local_mean"] - b["pm_local_mean"], 4)
    return R


def table(R):
    print("| Bộ | Bước | Khớp bản sao (%) | RPM TB | E (% tối đa) | PM2.5 cục bộ TB | S_E so với ngưỡng (%) | ΔPM so với ngưỡng |")
    print("|---|---|---|---|---|---|---|---|")
    for n, c in R["controllers"].items():
        print(f"| {n} | {c['steps']} | {c['decision_agreement_pct']} | {c['mean_rpm']} | {c['energy_rel_pct']} | {c['pm_local_mean']} | "
              f"{c.get('S_E_vs_bang_pct')} | {c.get('dPM_vs_bang')} |")


def selftest():
    """Log giả: nút làm đúng như bản sao, rpm theo bảng PCNT → khớp 100 % và thứ tự điện năng hợp lý."""
    import tempfile
    T = load_tree()
    rpm_of = lambda p: float(np.interp(p * 0.95, [0, 15, 19, 37, 75, 90, 95], [0, 0, 470, 880, 1690, 1980, 1980]))
    seq = [(p, d, h % 24) for h, (p, d) in enumerate([(39, -8), (25, -5), (18, -1), (30, 12), (50, 20), (81, 31), (70, -11), (20, -50)])]
    lines, t = [], 1000
    for name in ("fixed", "bang", "edge"):
        lines.append(f"#{t} #MARK hil {name} start")
        st = [{"pm": p, "dpm": d, "h": h, "rh": 55.0, "t": 30.0} for p, d, h in seq]
        lv = replica(name, st, T)
        for (p, d, h), pct in zip(seq, lv):
            t += 1
            lines.append(f"#{t} #INJ pm {p} dpm {d} h {h} rh 55.0 t 30.0 lvl 0 ctl x")
            if name != "fixed":
                lines.append(f"#{t} #AUTO pm25 {p} -> quat {pct}% (x)")
            for k in range(6):
                lines.append(f"{t + k / 6:.3f},0,1,{p},1,1,1,1,30,55,{pct},{rpm_of(pct)},1")
            t += 5
    lines.append(f"#{t} #MARK hil end")
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as fh:
        fh.write("pc_unix,ts_unix,pm1,pm25,pm10,pm25_out,co_mv,mq7_phase,temp_c,rh,pwm,rpm,mode\n" + "\n".join(lines) + "\n")
    R = analyze(parse(fh.name), T)
    os.unlink(fh.name)
    for n, c in R["controllers"].items():
        assert c["steps"] == len(seq) and c["decision_agreement_pct"] == 100.0, (n, c)
    assert R["controllers"]["bang"]["S_E_vs_bang_pct"] == 0.0
    assert R["controllers"]["fixed"]["pm_local_mean"] < R["controllers"]["fixed"]["pm_in_mean"]
    table(R)
    print("selftest OK")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    path = sys.argv[1]
    R = analyze(parse(path), load_tree())
    R["log"] = os.path.basename(path)
    R["note"] = "E giả định ∝ rpm³ (chưa có INA226); PM cục bộ theo mô hình hộp α = 0,05 màng lý tưởng; S_E không ở cùng mức PM"
    out = os.path.join(HERE, f"hil_{os.path.splitext(os.path.basename(path))[0]}_results.json")
    with open(out, "w") as fh:
        json.dump(R, fh, ensure_ascii=False, indent=1)
    table(R)
    print("->", os.path.relpath(out))
