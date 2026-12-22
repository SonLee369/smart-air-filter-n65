"""Hiệu chuẩn BGSY210 theo phiên ("kẹp" trước–sau) và hiệu suất lọc η theo mức quạt.

Pha A (trước) và C (sau): PMS5003 và BGSY210 cạnh nhau ở cửa hút TRƯỚC màng lọc → a(mức) = PMS/BGSY.
Pha B: BGSY sau màng lọc → r(mức) = BGSY/PMS. η(mức) = 1 − a(mức)·r(mức).
Mỗi log là của server/log_serial.py, đổi mức quạt bằng lệnh hẹn giờ "giây:p <mức>" (dòng "#PC cmd p <mức>").
Bỏ 30 s đầu mỗi mức (quạt tăng tốc, khí trong khoang thay mới). KTC95 bằng bootstrap khối 10 s.
Phiên hợp lệ khi: a_C/a_A trong 0,9–1,1 ở mọi mức đo lại; RH max − min ≤ 5 điểm %; không có #BGSY_DRIFT trong pha B.

Chạy: .venv/bin/python analysis/bgsy_session_cal.py A.csv B.csv C.csv   (--selftest để tự kiểm tra)
Ra:   analysis/bgsy_session_cal_<giờ bắt đầu A>.json và in lệnh 'cal <mức> <a>' để nạp vào nút.
"""
import io, json, sys
import numpy as np
import pandas as pd

SKIP_S, BLOCK_S = 30, 10
LEVELS = (0, 20, 40, 80, 95)


def load(path):
    """→ DataFrame 1 Hz (t, pms, bg, rh, lv) với lv = mức quạt đã ra lệnh; và cờ có #BGSY_DRIFT on."""
    lines = open(path).read().splitlines()
    d = pd.read_csv(io.StringIO("\n".join(l for l in lines if not l.startswith("#")))).apply(pd.to_numeric, errors="coerce")
    d = pd.DataFrame({"t": d.pc_unix, "pms": d.pm25, "bg": d.pm25_out, "rh": d.rh}).dropna(subset=["t", "pms", "bg"])
    cmds = sorted((float(l.split()[0][1:]), int(l.rsplit(" ", 1)[1])) for l in lines if "#PC cmd p " in l)
    d["lv"], d["since"] = np.nan, np.nan
    for i, (t0, lv) in enumerate(cmds):
        t1 = cmds[i + 1][0] if i + 1 < len(cmds) else np.inf
        m = (d.t >= t0) & (d.t < t1)
        d.loc[m, "lv"], d.loc[m, "since"] = lv, d.t[m] - t0
    d = d[(d.since >= SKIP_S) & (d.pms >= 5)]
    return d, any("#BGSY_DRIFT on" in l for l in lines)


def boot(num, den, n=2000, seed=0):
    """Tỉ số Σnum/Σden và KTC95 bằng bootstrap khối BLOCK_S mẫu liên tiếp."""
    num, den = np.asarray(num, float), np.asarray(den, float)
    k = max(1, len(num) // BLOCK_S)
    bn, bd = np.array_split(num, k), np.array_split(den, k)
    sn, sd = np.array([b.sum() for b in bn]), np.array([b.sum() for b in bd])
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, k, (n, k))
    s = sn[idx].sum(1) / sd[idx].sum(1)
    return float(num.sum() / den.sum()), np.percentile(s, [2.5, 97.5]), s


def per_level(d, num, den):
    return {int(lv): boot(g[num], g[den]) for lv, g in d.groupby("lv") if len(g) >= 30}


def analyse(pa, pb, pc):
    (A, _), (B, driftB), (C, _) = load(pa), load(pb), load(pc)
    a, r, a2 = per_level(A, "pms", "bg"), per_level(B, "bg", "pms"), per_level(C, "pms", "bg")
    R = {"files": [pa, pb, pc], "start": str(pd.to_datetime(A.t.min(), unit="s") + pd.Timedelta(hours=7)), "levels": {}}
    for lv in sorted(set(a) & set(r)):
        (av, aci, as_), (rv, rci, rs) = a[lv], r[lv]
        eta = 1 - as_ * rs  # hai bootstrap độc lập → phân bố của η
        R["levels"][lv] = {"a": round(av, 3), "a_ci95": [round(x, 3) for x in aci], "r": round(rv, 3),
                           "eta": round(1 - av * rv, 3), "eta_ci95": [round(float(x), 3) for x in np.percentile(eta, [2.5, 97.5])],
                           "a_post": round(a2[lv][0], 3) if lv in a2 else None}
    rh = pd.concat([A.rh, B.rh, C.rh]).dropna()
    drift = {lv: v["a_post"] / v["a"] for lv, v in R["levels"].items() if v["a_post"]}
    R["checks"] = {"a_post_over_pre": {k: round(v, 3) for k, v in drift.items()},
                   "a_stable": bool(drift) and all(0.9 <= v <= 1.1 for v in drift.values()),
                   "rh_range": [float(rh.min()), float(rh.max())], "rh_ok": float(rh.max() - rh.min()) <= 5,
                   "no_drift_flag_B": not driftB}
    R["valid"] = all(R["checks"][k] for k in ("a_stable", "rh_ok", "no_drift_flag_B"))
    # lệnh nạp vào nút: 95 % dùng bảng của 80 % trên nút, nên chỉ nạp 0/20/40/80
    R["node_cmds"] = [f"cal {lv} {R['levels'][lv]['a']}" for lv in (0, 20, 40, 80) if lv in R["levels"]]
    return R


def selftest():
    rng = np.random.default_rng(1)
    t0 = 1_800_000_000

    def fake(path, factor):  # BGSY = PMS/a_true (trước lọc) hoặc PMS·(1−η)/a_true (sau lọc)
        rows, cmds, t = [], [], t0
        for lv in (0, 40):
            cmds.append(f"#{t} #PC cmd p {lv}")
            for s in range(150):
                p = 100 + rng.normal(0, 3)
                rows.append(f"{t + s},,{p:.0f},{p:.0f},{p:.0f},{p * factor(lv) / 0.8:.1f},,1,25,60,{lv},0,0")
            t += 150
        open(path, "w").write("\n".join(["pc_unix,ts_unix,pm1,pm25,pm10,pm25_out,co_mv,mq7_phase,temp_c,rh,pwm,rpm,mode"] + rows + cmds))

    import tempfile, os
    tmp = tempfile.mkdtemp()
    fA, fB, fC = (os.path.join(tmp, n) for n in "ABC")
    fake(fA, lambda lv: 1.0); fake(fB, lambda lv: 1 - (0.5 if lv else 0.0)); fake(fC, lambda lv: 1.0)
    R = analyse(fA, fB, fC)
    assert abs(R["levels"][0]["a"] - 0.8) < 0.02 and abs(R["levels"][40]["eta"] - 0.5) < 0.03, R["levels"]
    assert R["valid"] and R["node_cmds"][0].startswith("cal 0 0.8"), R
    print("selftest OK")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest(); sys.exit()
    R = analyse(*sys.argv[1:4])
    out = "analysis/bgsy_session_cal_" + R["start"][:16].replace("-", "").replace(" ", "_").replace(":", "") + ".json"
    print(json.dumps(R, ensure_ascii=False, indent=1))
    json.dump(R, open(out, "w"), ensure_ascii=False, indent=1)
    print("->", out)
