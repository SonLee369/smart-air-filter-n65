"""Hình bổ sung cho quyển đồ án (Chương 1 và Chương 2), sinh từ số liệu thật và công thức đã dùng trong đồ án.

Chạy: .venv/bin/python analysis/thesis_figs.py → analysis/figs/thesis_*.png, analysis/thesis_figs.json (số liệu trích trong bài)
"""
import json
import math
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
FIGS = os.path.join(HERE, "figs")
plt.rcParams.update({"figure.dpi": 150, "savefig.bbox": "tight", "font.size": 9, "axes.grid": True, "grid.alpha": 0.3})
J = {}


def save(fig, name):
    fig.savefig(os.path.join(FIGS, name))
    plt.close(fig)


# ---------- Chương 1: PM2.5 theo năm (trung bình các tháng đủ số liệu) ----------
pm = pd.read_csv(os.path.join(ROOT, "data", "raw", "openaq_7441_hanoi_us_embassy.csv"))
pm.index = pd.to_datetime(pm.datetime.str[:19])
pm = pm.value.where(pm.value >= 0)
pm = pm.reindex(pd.date_range(pm.index.min(), pm.index.max(), freq="h"))
mon = pd.DataFrame({"mean": pm.resample("MS").mean(), "cov": pm.notna().resample("MS").mean()})
ok = mon[mon["cov"] >= 0.5]
yr = ok.groupby(ok.index.year)["mean"].agg(["mean", "count"])
yr = yr[yr["count"] >= 9]
J["pm25_annual_mean_of_monthly"] = {int(y): {"mean": round(float(r["mean"]), 1), "months": int(r["count"])} for y, r in yr.iterrows()}
fig, ax = plt.subplots(figsize=(6.5, 3))
ax.bar(yr.index.astype(str), yr["mean"], color="C0")
for x, (y, r) in enumerate(yr.iterrows()):
    ax.text(x, r["mean"] + 1, f"{r['mean']:.1f}", ha="center", fontsize=8)
ax.axhline(25, color="C1", ls="--", lw=1, label="QCVN 05:2023, trung bình năm (25 µg/m³)")
ax.axhline(5, color="C2", ls=":", lw=1, label="WHO 2021, trung bình năm (5 µg/m³)")
ax.set_ylabel("PM2.5 (µg/m³)")
ax.set_title("PM2.5 trung bình năm (trung bình các tháng có ≥ 50% số giờ, năm có ≥ 9 tháng)")
ax.legend(fontsize=7, loc="lower right")
save(fig, "thesis_ch1_pm25_nam.png")

# ---------- Chương 1: trọng số NowCast ----------
fig, ax = plt.subplots(figsize=(6.5, 2.8))
h = np.arange(1, 13)
for w in (0.5, 0.7, 0.9, 1.0):
    wt = w ** (h - 1)
    ax.plot(h, wt / wt.sum(), "o-", ms=3, label=f"w = {w}")
ax.set_xticks(h, [f"c{i}" for i in h])
ax.set_xlabel("Giờ (c1 = giờ hiện tại, c12 = 11 giờ trước)")
ax.set_ylabel("Tỉ trọng trong NowCast")
ax.set_title("Tỉ trọng của 12 giờ trong giá trị NowCast theo trọng số w (QĐ 1459)")
ax.legend(fontsize=7)
save(fig, "thesis_ch1_nowcast.png")
J["nowcast_c1_share"] = {str(w): round(float(1 / sum(w ** i for i in range(12))), 3) for w in (0.5, 0.7, 0.9, 1.0)}

# ---------- Chương 1: minh họa chirp LoRa ----------
SF, BW = 7, 125e3
Ts = 2 ** SF / BW
fig, (a1, a2) = plt.subplots(1, 2, figsize=(8, 2.8), gridspec_kw={"width_ratios": [1.5, 1], "wspace": 0.35})
syms = [0, 0, 32, 96, 64]  # 2 chirp lên của phần mở đầu, rồi 3 ký hiệu dữ liệu
for k, s in enumerate(syms):
    t = np.linspace(0, Ts, 400)
    f = ((s / 2 ** SF) * BW + BW * t / Ts) % BW - BW / 2
    jump = np.where(np.abs(np.diff(f)) > BW / 2)[0]
    f[jump + 1] = np.nan if len(jump) else f[jump + 1]
    a1.plot((t + k * Ts) * 1e3, f / 1e3, color="C0" if k < 2 else "C3")
    a1.text((k + 0.5) * Ts * 1e3, 70, "mở đầu" if k < 2 else f"s = {s}", ha="center", fontsize=7)
a1.set_xlabel("Thời gian (ms)")
a1.set_ylabel("Tần số lệch tâm (kHz)")
a1.set_ylim(-70, 80)
a1.set_title(f"Chirp LoRa, SF{SF}, BW 125 kHz (T_s = {Ts * 1e3:.3f} ms)")
sfs = np.arange(7, 13)
a2.bar(sfs, [sf * BW / 2 ** sf * 0.8 for sf in sfs], color="C0")
a2.set_yscale("log")
a2.set_xlabel("SF")
a2.set_ylabel("Tốc độ bit (bit/s, CR 4/5)")
a2.set_title("Tốc độ theo SF")
save(fig, "thesis_ch1_chirp.png")


# ---------- Chương 2: thời gian chiếm kênh theo SF ----------
def toa(pl, sf, bw=125e3, cr=1, pre=8, crc=1, ih=0):
    ts = 2 ** sf / bw
    de = 1 if ts > 0.016 else 0
    n = 8 + max(math.ceil((8 * pl - 4 * sf + 28 + 16 * crc - 20 * ih) / (4 * (sf - 2 * de))) * (cr + 4), 0)
    return ((pre + 4.25) + n) * ts * 1e3


J["toa_30B_ms"] = {sf: round(toa(30, sf), 1) for sf in range(7, 13)}
J["toa_6B_ms"] = {sf: round(toa(6, sf), 1) for sf in range(7, 13)}
fig, ax = plt.subplots(figsize=(6.5, 2.8))
ax.bar(sfs - 0.2, [toa(30, s) for s in sfs], 0.4, label="Gói dữ liệu 30 byte")
ax.bar(sfs + 0.2, [toa(6, s) for s in sfs], 0.4, label="Gói xác nhận 6 byte")
for s in sfs:
    ax.text(s - 0.2, toa(30, s) * 1.08, f"{toa(30, s):.0f}", ha="center", fontsize=7)
ax.set_yscale("log")
ax.set_xlabel("Hệ số trải phổ SF (BW 125 kHz, CR 4/5)")
ax.set_ylabel("Thời gian chiếm kênh (ms)")
ax.set_title("Thời gian chiếm kênh theo SF (công thức Semtech)")
ax.legend(fontsize=7)
save(fig, "thesis_ch2_thoi_gian_phat.png")

# ---------- Chương 2: suy hao Okumura–Hata ----------
f_mhz, hb, hm = 433.92, 10, 1.5
a_hm = (1.1 * math.log10(f_mhz) - 0.7) * hm - (1.56 * math.log10(f_mhz) - 0.8)
d = np.logspace(-1.3, 0.7, 200)
L = 69.55 + 26.16 * math.log10(f_mhz) - 13.82 * math.log10(hb) - a_hm + (44.9 - 6.55 * math.log10(hb)) * np.log10(d)
fspl = 20 * np.log10(d * 1e3) + 20 * math.log10(f_mhz * 1e6) - 147.55
fig, ax = plt.subplots(figsize=(6.5, 3))
ax.plot(d, L, label="Okumura–Hata, đô thị vừa và nhỏ (h_b = 10 m, h_m = 1,5 m)")
ax.plot(d, fspl, "--", label="Không gian tự do")
for mapl, sf, c in ((131, 7, "C2"), (137, 9, "C3")):
    dd = 10 ** ((mapl - (L[0] - (44.9 - 6.55 * math.log10(hb)) * math.log10(d[0]))) / (44.9 - 6.55 * math.log10(hb)))
    ax.axhline(mapl, color=c, ls=":", lw=1)
    ax.plot([dd], [mapl], "o", color=c)
    ax.text(0.06, mapl + 1, f"MAPL SF{sf} = {mapl} dB → {dd:.2f} km", color=c, fontsize=7)
    J[f"hata_range_km_sf{sf}"] = round(dd, 2)
ax.set_xscale("log")
ax.set_xlabel("Khoảng cách (km)")
ax.set_ylabel("Suy hao đường truyền (dB)")
ax.set_title("Suy hao theo khoảng cách ở 433,92 MHz và cự ly ứng với MAPL")
ax.legend(fontsize=7, loc="lower right")
save(fig, "thesis_ch2_suy_hao.png")

# ---------- Chương 2: dung lượng ALOHA ----------
T = (toa(30, 9) + toa(6, 9)) / 1000
fig, ax = plt.subplots(figsize=(6.5, 2.8))
N = np.arange(1, 31)
for tau in (25, 60, 120):
    ax.plot(N, 100 * np.exp(-2 * N * T / tau), label=f"khoảng gửi {tau} s")
ax.axhline(95, color="k", ls=":", lw=1)
ax.text(21, 95.6, "PDR 95%", fontsize=7)
ax.set_xlabel("Số nút trên một kênh SF9")
ax.set_ylabel("PDR ước lượng (%)")
ax.set_title("Tỉ lệ gói tới đích theo số nút (ALOHA thuần, gói + xác nhận = %.1f ms)" % (T * 1000))
ax.legend(fontsize=7)
save(fig, "thesis_ch2_aloha.png")

# ---------- Chương 2: số liệu bàn thử ----------
def load(name):
    lines = [l for l in open(os.path.join(ROOT, "data", name), encoding="utf-8") if not l.startswith("#")]
    from io import StringIO
    return pd.read_csv(StringIO("".join(lines)))


a = load("node_20261203_1326.csv")
a["t"] = a.pc_unix - a.pc_unix.iloc[0]
fig, (b1, b2) = plt.subplots(2, 1, figsize=(6.5, 4.2), sharex=True, gridspec_kw={"height_ratios": [1, 1.2]})
b1.plot(a.t, a.rpm, color="C0", lw=1, label="RPM (FG)")
b1b = b1.twinx()
b1b.step(a.t, a.pwm, where="post", color="C7", lw=1, label="duty (%)")
b1.set_ylabel("RPM")
b1b.set_ylabel("Duty (%)")
b1b.grid(False)
b1.set_title("Thử bậc tốc độ quạt trên bàn thử, 03/12/2026")
b2.plot(a.t, a.pm25, color="C1", lw=1, label="PMS5003 (cửa hút)")
b2.plot(a.t, a.pm25_out, color="C0", lw=1, label="BGSY210 (đặt cạnh, chưa có lọc)")
b2.set_ylabel("PM2.5 (µg/m³)")
b2.set_xlabel("Thời gian từ lúc bắt đầu (s)")
b2.legend(fontsize=7, loc="upper left")
save(fig, "thesis_ch2_ban_thu.png")
by = a[a.pwm > 0].groupby("pwm").agg(rpm=("rpm", "median"), ratio=("pm25_out", "median"), pms=("pm25", "median"))
by["ratio"] = by["ratio"] / by["pms"]
J["bench_by_duty"] = {int(k): {"rpm_median": float(v.rpm), "bgsy_pms_ratio": round(float(v.ratio), 2)} for k, v in by.iterrows() if k in (23, 47, 71, 90)}

with open(os.path.join(HERE, "thesis_figs.json"), "w") as fh:
    json.dump(J, fh, ensure_ascii=False, indent=1)
print(json.dumps(J, ensure_ascii=False, indent=1))
