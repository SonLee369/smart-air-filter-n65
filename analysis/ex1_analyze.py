"""EX1 – phân tích log bài thử AI tại nút (phần A phát lại 'inj', phần B buồng kín).

Đoạn = giữa hai lệnh 'mark <tên>_batdau' và 'mark <tên>_ket' (tên: A_doc_duon, B_xung1_duoff, …).
PM của đoạn: giá trị 'inj' nếu đoạn có phát lại, ngược lại PM2.5 cửa hút × PM25_K (đã hiệu chỉnh, như bộ điều khiển thấy).
Mức quạt: đích trong các dòng '#AUTO … -> quat N% (nguồn)'. Mốc bơm (tùy chọn): 'mark <tên>_bom'.
Chỉ số: đỉnh, AUC trên 25 (µg/m³·phút), thời gian về < 25 sau đỉnh, quạt bật sớm/trễ so với lúc PM chạm 25,
trễ từ mốc bơm tới quạt ≥ 40 % và tới mức cao nhất, số lần đổi mức, giây do lớp du nâng, điện năng tương đối (rpm/1980)³.

Chạy: .venv/bin/python analysis/ex1_analyze.py data/node_….csv [--plot] [--selftest]
Ra:   analysis/ex1_<tên log>_results.json (+ analysis/figs/ex1_<tên log>.png khi --plot)
"""
import json
import os
import re
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
PM25_K = 0.30   # firmware/node_idf/main/main.cpp PM25_K
RPM_MAX = 1980  # 95 %, đo PCNT
TH = 25


def parse(path):
    rows, ev = [], []
    for line in open(path, errors="replace"):
        if line.startswith("#"):
            m = re.match(r"#(\d+) (.*)", line.strip())
            if m:
                ev.append((float(m.group(1)), m.group(2)))
        elif line[:1].isdigit():
            rows.append(line)
    from io import StringIO
    hdr = open(path).readline()
    df = pd.read_csv(StringIO(hdr + "".join(rows)))
    return df, ev


def segments(ev):
    seg, start = {}, {}
    for t, s in ev:
        m = re.match(r"#PC cmd mark (\S+)_(batdau|ket|bom|nhang1)$", s)
        if not m:
            continue
        name, kind = m.groups()
        if kind == "batdau":
            start[name] = t
        elif kind in ("bom", "nhang1"):  # nén nhang đầu tiên = mốc bơm của KB1
            seg.setdefault(name, {})["bom"] = t
        elif name in start:
            seg.setdefault(name, {}).update(t0=start.pop(name), t1=t)
    return {k: v for k, v in seg.items() if "t0" in v}


def step_series(ev, t0, t1, pat, init):
    """Chuỗi bậc thang theo giây từ các dòng sự kiện khớp pat (nhóm 1 = giá trị)."""
    ts = np.arange(int(t0), int(t1) + 1)
    val, out, j = init, [], 0
    pts = [(t, float(m.group(1))) for t, s in ev if (m := re.search(pat, s))]
    for t in ts:
        while j < len(pts) and pts[j][0] <= t:
            val = pts[j][1]; j += 1
        out.append(val)
    return ts, np.array(out, float)


def metrics(ts, pm, fan, bom=None, rpm=None, src=None):
    dt = np.diff(ts, append=ts[-1] + 1).astype(float)
    above = np.nonzero(pm >= TH)[0]
    t25 = ts[above[0]] if len(above) else None
    on = np.nonzero(fan >= 40)[0]
    ipk = int(np.argmax(pm))
    after = np.nonzero(pm[ipk:] < TH)[0]
    r = {"pm_base": round(float(np.median(pm[:60])), 1), "pm_peak": round(float(pm[ipk]), 1),
         "auc25_ugm3_min": round(float(np.sum(np.clip(pm - TH, 0, None) * dt) / 60), 1),
         "recover_s": int(after[0]) if len(after) else None,
         "fan_on_vs_cross25_s": int(ts[on[0]] - t25) if len(on) and t25 is not None else None,
         "fan_max_pct": int(fan.max()), "fan_changes": int(np.sum(np.diff(fan) != 0)),
         "duration_s": int(ts[-1] - ts[0])}
    if bom is not None:
        k = ts >= bom
        on_b = np.nonzero((fan >= 40) & k)[0]
        mx = np.nonzero((fan >= fan[k].max()) & k)[0] if k.any() else []
        r["lag_bom_to_fan40_s"] = int(ts[on_b[0]] - bom) if len(on_b) else None
        r["lag_bom_to_fanmax_s"] = int(ts[mx[0]] - bom) if len(mx) else None
        r["lag_bom_to_peak_s"] = int(ts[ipk] - bom)
    if rpm is not None:
        r["E_rel_pct"] = round(100 * float(np.nanmean((np.clip(rpm, 0, None) / RPM_MAX) ** 3)), 2)  # [GIẢ ĐỊNH] P ∝ n³
    if src is not None:
        r["du_boost_s"] = int(np.sum(src))
    return r


def analyse(path):
    df, ev = parse(path)
    res = {}
    for name, s in segments(ev).items():
        t0, t1 = s["t0"], s["t1"]
        inj = [(t, x) for t, x in ev if t0 <= t <= t1 and x.startswith("#INJ pm")]
        if inj:
            ts, pm = step_series(ev, t0, t1, r"^#INJ pm ([\d.]+)", float(inj[0][1].split()[2]))
        else:
            d = df[(df.pc_unix >= t0) & (df.pc_unix <= t1)]
            ts = np.arange(int(t0), int(t1) + 1)
            pm = np.interp(ts, d.pc_unix, d.pm25 * PM25_K)
        prior = [float(m.group(1)) for t, x in ev if t < t0 and (m := re.search(r"#AUTO .*-> quat (\d+)%", x))]
        _, fan = step_series(ev, t0, t1, r"#AUTO .*-> quat (\d+)%", prior[-1] if prior else 0)
        du_ev = [(t, f"#X {int('hybrid+du' in x)}") for t, x in ev if x.startswith("#AUTO")]
        _, src = step_series(du_ev, t0, t1, r"#X (\d)", 0)
        d = df[(df.pc_unix >= t0) & (df.pc_unix <= t1)]
        rpm = np.interp(ts, d.pc_unix, d.rpm) if len(d) > 1 else None
        res[name] = metrics(ts, pm, fan, s.get("bom"), rpm, src)
        res[name]["_series"] = (ts - ts[0], pm, fan)
    return res


def plot(res, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = sorted(res)
    fig, axs = plt.subplots(len(names), 1, figsize=(9, 2.4 * len(names)), sharex=False, squeeze=False)
    for ax, n in zip(axs[:, 0], names):
        t, pm, fan = res[n]["_series"]
        ax.plot(t / 60, pm, label="PM2.5 hiệu chỉnh (µg/m³)")
        ax.axhline(TH, ls=":", c="grey")
        ax2 = ax.twinx(); ax2.step(t / 60, fan, where="post", c="tab:red", label="quạt (%)"); ax2.set_ylim(0, 100)
        ax.set_title(n, fontsize=9); ax.set_ylabel("µg/m³"); ax2.set_ylabel("%")
    axs[-1, 0].set_xlabel("phút")
    fig.tight_layout(); fig.savefig(out, dpi=130)


def selftest():
    ts = np.arange(0, 600)
    pm = np.r_[np.full(100, 10.0), np.full(200, 100.0), np.full(300, 10.0)]
    fan = np.r_[np.full(95, 0.0), np.full(305, 60.0), np.full(200, 0.0)]
    r = metrics(ts, pm, fan, bom=90)
    assert r["pm_peak"] == 100 and r["fan_on_vs_cross25_s"] == -5 and r["auc25_ugm3_min"] == 250.0
    assert r["recover_s"] == 200 and r["lag_bom_to_fan40_s"] == 5 and r["fan_changes"] == 2
    ev = [(1, "#PC cmd mark X_batdau"), (5, "#PC cmd mark X_bom"), (9, "#PC cmd mark X_ket")]
    assert segments(ev) == {"X": {"t0": 1, "t1": 9, "bom": 5}}
    _, s = step_series([(3, "#AUTO pm25 30 -> quat 40% (hybrid)")], 0, 5, r"#AUTO .*-> quat (\d+)%", 0)
    assert s.tolist() == [0, 0, 0, 40, 40, 40]
    print("selftest OK")


if __name__ == "__main__":
    selftest()
    if "--selftest" in sys.argv:
        sys.exit()
    path = sys.argv[1]
    res = analyse(path)
    tag = os.path.splitext(os.path.basename(path))[0]
    if "--plot" in sys.argv:
        os.makedirs(os.path.join(HERE, "figs"), exist_ok=True)
        plot(res, os.path.join(HERE, "figs", f"ex1_{tag}.png"))
    for v in res.values():
        v.pop("_series")
    json.dump({"log": os.path.relpath(path, os.path.dirname(HERE)), "segments": res},
              open(os.path.join(HERE, f"ex1_{tag}_results.json"), "w"), ensure_ascii=False, indent=1)
    print(pd.DataFrame(res).T.to_string())
