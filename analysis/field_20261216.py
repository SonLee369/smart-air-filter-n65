"""Phiên hiện trường 16/12/2026 tại nút giao (nút, gateway, laptop cùng chỗ) – tổng hợp từ gói LoRa.

Vào: data/telemetry.jsonl (gói 1 phút, số đọc tức thời), data/ref/moitruongthudo_site48_*.json (trạm Nhân Chính, 5 phút),
data/controller.jsonl, analysis/field_steps_results.json (bậc quạt, analysis/field_steps.py).
Ra: analysis/field_20261216_results.json, analysis/figs/field_20261216.png.
Chạy: .venv/bin/python analysis/field_20261216.py [--selftest]
"""
import json, sys
import numpy as np, pandas as pd

T0, T1 = "2026-12-16T18:39:00", "2026-12-16T23:11:00"
K, A = 0.30, 1.154   # hệ số quy đổi trạm (tạm) và hệ số chéo cửa hút/xả (L5)


def segments(seq, gap_s, t):
    """Tách đoạn khi seq quay về nhỏ hơn (khởi động lại) hoặc mất gói > 5 phút."""
    new = (seq.diff() < 0) | (t.diff().dt.total_seconds() > 300)
    return new.cumsum()


def pdr(g):
    return len(g) / (g.seq.max() - g.seq.min() + 1)


def kfit(raw, ref):
    """ref ≈ k·raw qua gốc (bình phương nhỏ nhất)."""
    return float((raw * ref).sum() / (raw * raw).sum())


def selftest():
    t = pd.Series(pd.to_datetime(["2026-01-01 00:00", "2026-01-01 00:01", "2026-01-01 00:02", "2026-01-01 00:20", "2026-01-01 00:21"]))
    s = pd.Series([5, 6, 8, 0, 1])
    seg = segments(s, 300, t)
    assert list(seg) == [0, 0, 0, 1, 1], list(seg)
    assert abs(pdr(pd.DataFrame({"seq": [5, 6, 8]})) - 0.75) < 1e-12
    assert abs(kfit(pd.Series([10.0, 20.0]), pd.Series([3.0, 6.0])) - 0.3) < 1e-12
    print("selftest OK")


def load():
    rows = []
    for l in open("data/telemetry.jsonl"):
        t, _, j = l.split(" ", 2)
        if T0 <= t[:19] <= T1:
            d = json.loads(j); d["t"] = pd.Timestamp(t[:19]); rows.append(d)
    p = pd.DataFrame(rows).sort_values("t").reset_index(drop=True)
    p["seg"] = segments(p.seq, 300, p.t)
    ref = json.load(open(sorted(__import__("glob").glob("data/ref/moitruongthudo_site48_*.json"))[-1]))
    st = {k: pd.Series(pd.to_numeric(pd.DataFrame(ref[k]).value, errors="coerce").values,
                       index=pd.to_datetime(pd.DataFrame(ref[k]).time)).dropna().sort_index() for k in ("PM2.5", "PM10")}
    return p, st


def main():
    p, st = load()
    # trạm: giá trị 5 phút gần nhất trước gói (trạm ghi theo mốc đầu khoảng)
    for k, col in (("PM2.5", "st25"), ("PM10", "st10")):
        s = st[k].rename(col).rename_axis("t").reset_index()
        p = pd.merge_asof(p, s, on="t", direction="backward", tolerance=pd.Timedelta("10min"))
    off = p[(p.pwm == 0) & (p.rpm == 0)].dropna(subset=["pm25", "pm25_out"])
    off_st = off.dropna(subset=["st25"])
    segs = [{"from": str(g.t.min()), "to": str(g.t.max()), "n": len(g), "seq": [int(g.seq.min()), int(g.seq.max())],
             "pdr": round(pdr(g), 3)} for _, g in p.groupby("seg")]
    gaps = [{"from": str(a), "to": str(b), "min": round((b - a).total_seconds() / 60, 1)}
            for a, b in zip(p.t[:-1], p.t[1:]) if (b - a).total_seconds() > 300]
    rh_bins = {f"{lo}-{hi}": round(kfit(g.pm25, g.st25), 3) for lo, hi in ((80, 88), (88, 101))
               if len(g := off_st[(off_st.rh >= lo) & (off_st.rh < hi)]) >= 5}
    ctl = [json.loads(l) for l in open("data/controller.jsonl") if T0 <= json.loads(l)["time"] <= T1]
    res = {
        "window": [T0, T1], "packets": len(p), "segments": segs, "gaps_over_5min": gaps,
        "lora": {"rssi_mean": round(p.rssi.mean(), 1), "rssi_min": p.rssi.min(), "rssi_max": p.rssi.max(),
                 "snr_mean": round(p.snr.mean(), 1), "snr_min": p.snr.min(),
                 "pdr_in_segments": round(len(p) / sum(s["seq"][1] - s["seq"][0] + 1 for s in segs), 3)},
        "env": {"rh": [int(p.rh.min()), int(p.rh.max())], "temp": [float(p.temp.min()), float(p.temp.max())]},
        "fan_off": {
            "n": len(off), "in_raw_mean": round(off.pm25.mean(), 1), "out_raw_mean": round(off.pm25_out.mean(), 1),
            "in_over_out": round(float((off.pm25 / off.pm25_out).median()), 3), "a_L5": A,
            "n_with_station": len(off_st), "station_pm25_mean": round(off_st.st25.mean(), 2),
            "node_cal_mean": round(K * off_st.pm25.mean(), 2),
            "ratio_cal_to_station_median": round(float((K * off_st.pm25 / off_st.st25).median()), 2),
            "k_fit_through_origin": round(kfit(off_st.pm25, off_st.st25), 3), "k_fit_by_rh": rh_bins,
            "r_node_station": round(float(off_st.pm25.corr(off_st.st25)), 3),
            "pm10_ratio_raw_to_station_median": round(float((off_st.pm10 / off_st.st10).median()), 2)},
        "controller": {"n": len(ctl), "levels": pd.Series([c["level"] for c in ctl]).value_counts().to_dict(),
                       "pm25_now_range": [min(c["pm25_now"] for c in ctl), max(c["pm25_now"] for c in ctl)] if ctl else None},
        "fan_steps": json.load(open("analysis/field_steps_results.json"))["by_pwm"],
    }
    json.dump(res, open("analysis/field_20261216_results.json", "w"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))

    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(9, 5.2), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    for _, g in p.groupby("seg"):
        a1.plot(g.t, K * g.pm25, "o-", ms=3, color="C0", lw=1)
        a1.plot(g.t, K * g.pm25_out, "o-", ms=3, color="C2", lw=1)
        a2.step(g.t, g.pwm / 0.95, where="post", color="C3")
    a1.plot([], [], "o-", color="C0", label="Nút – cửa hút (×0,30)"); a1.plot([], [], "o-", color="C2", label="Nút – cửa xả (×0,30)")
    s = st["PM2.5"][T0:T1]; a1.plot(s.index, s.values, "k--", lw=1.2, label="Trạm Nhân Chính (5 phút)")
    a1.set_ylabel("PM2.5 (µg/m³)"); a1.legend(fontsize=8); a1.grid(alpha=.3)
    a2.set_ylabel("Quạt (%)"); a2.set_ylim(-5, 105); a2.grid(alpha=.3); a2.set_xlabel("Giờ, 16/12/2026")
    a2.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%H:%M"))
    fig.tight_layout(); fig.savefig("analysis/figs/field_20261216.png", dpi=150)


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
