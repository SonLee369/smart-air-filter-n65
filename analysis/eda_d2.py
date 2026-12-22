"""D2 – EDA PM2.5 theo giờ, Đại sứ quán Hoa Kỳ – Hà Nội (OpenAQ 7441) và thời tiết Open-Meteo.

Chạy: .venv/bin/python analysis/eda_d2.py
Ra: analysis/figs/d2_*.png (hình cho mục 3.2.2) và analysis/d2_summary.json (mọi con số trích trong bài).
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from statsmodels.graphics.tsaplots import plot_acf, plot_pacf

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "..", "data", "raw")
FIGS = os.path.join(HERE, "figs")
os.makedirs(FIGS, exist_ok=True)
plt.rcParams.update({"figure.dpi": 150, "savefig.bbox": "tight", "font.size": 9, "axes.grid": True, "grid.alpha": 0.3})
S = {}  # các con số tóm tắt


def save(fig, name):
    fig.savefig(os.path.join(FIGS, name))
    plt.close(fig)


# ---------- Đọc và làm sạch ----------
pm = pd.read_csv(os.path.join(RAW, "openaq_7441_hanoi_us_embassy.csv"))
pm = pm[pm.parameter == "pm25"]
pm["time"] = pd.to_datetime(pm.datetime.str[:19])  # giờ địa phương UTC+7 (offset trong file luôn là +07:00)
assert pm.datetime.str.endswith("+07:00").all()
pm = pm.set_index("time").value.astype(float)
S["raw_rows"] = int(pm.size)
S["raw_negative"] = int((pm < 0).sum())
pm = pm.where(pm >= 0)  # −999 = thiếu
full = pd.date_range(pm.index.min(), pm.index.max(), freq="h")
pm = pm.reindex(full)  # chuỗi giờ đầy đủ; giờ không có bản ghi = NaN
S["period"] = [str(full[0]), str(full[-1])]
S["hours_total"] = int(full.size)
S["hours_valid"] = int(pm.notna().sum())
S["missing_pct"] = round(100 * pm.isna().mean(), 1)

# Đoạn thiếu liên tục
isna = pm.isna().astype(int)
runs = isna.groupby((isna.diff() != 0).cumsum()).agg(["first", "size"])
gaps = runs[runs["first"] == 1]["size"]
S["gap_count"] = int(gaps.size)
S["gap_max_hours"] = int(gaps.max())
starts = pm.isna() & ~pm.isna().shift(1, fill_value=False)
gap_starts = pm.index[starts]
S["gap_max_start"] = str(gap_starts[int(np.argmax(gaps.values))])
S["gaps_le_3h_pct"] = round(100 * (gaps <= 3).mean(), 1)
S["gaps_gt_24h"] = int((gaps > 24).sum())

v = pm.dropna()
S["stats"] = {k: round(float(x), 1) for k, x in
              dict(min=v.min(), p05=v.quantile(.05), p25=v.quantile(.25), median=v.median(), mean=v.mean(),
                   p75=v.quantile(.75), p95=v.quantile(.95), p99=v.quantile(.99), max=v.max(), std=v.std()).items()}
S["skewness"] = round(float(v.skew()), 2)
S["zero_hours"] = int((v == 0).sum())

# Bước nhảy giữa hai giờ liền kề: dấu hiệu gai nhiễu
dv = pm.diff().abs()
S["jump_gt_100_count"] = int((dv > 100).sum())

# Mức VN_AQI (Bảng 2 QĐ 1459) áp lên nồng độ 1 giờ: chỉ để mô tả phân bố, không phải AQI NowCast
bp = [0, 25, 50, 80, 150, 250, 350, np.inf]
names = ["Tốt", "Trung bình", "Kém", "Xấu", "Rất xấu", "Nguy hại", "Nguy hại"]
band = pd.cut(v, bp, right=False, labels=["0–25", "25–50", "50–80", "80–150", "150–250", "250–350", "≥350"])
S["share_by_vnaqi_band_pct"] = {k: round(100 * x, 1) for k, x in band.value_counts(normalize=True).sort_index().items()}

daily = pm.resample("D").agg(["mean", "count"])
daily_ok = daily[daily["count"] >= 18]["mean"]  # ngày có ≥ 75% số giờ
S["days_with_ge18h"] = int(daily_ok.size)
S["days_gt_50_pct"] = round(100 * (daily_ok > 50).mean(), 1)   # QCVN 05:2023/BTNMT, 24 h `[CẦN KIỂM CHỨNG]`
S["days_gt_15_pct"] = round(100 * (daily_ok > 15).mean(), 1)   # WHO 2021, 24 h

# ---------- Hình 1: chuỗi thời gian + độ phủ dữ liệu ----------
fig, (a1, a2) = plt.subplots(2, 1, figsize=(9, 4.5), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
dfull = daily_ok.reindex(daily.index)  # ngày thiếu = NaN để đường bị ngắt, không nối qua lỗ dữ liệu
a1.plot(dfull.index, dfull.values, lw=0.5, color="#555")
a1.plot(dfull.rolling(30, min_periods=20).mean(), lw=1.5, color="C3", label="trung bình trượt 30 ngày")
a1.axhline(50, color="C1", ls="--", lw=1, label="50 µg/m³ (QCVN 05, 24 h)")
a1.set_ylabel("PM2.5 trung bình ngày (µg/m³)")
a1.legend(loc="upper right", fontsize=8)
cov = pm.notna().resample("MS").mean() * 100
a2.bar(cov.index, cov.values, width=25, color="C0")
a2.set_ylabel("Độ phủ\ntháng (%)")
a2.set_ylim(0, 100)
fig.suptitle("PM2.5 tại Đại sứ quán Hoa Kỳ – Hà Nội, 11/2016 – 4/2025")
save(fig, "d2_1_chuoi_thoi_gian.png")

# ---------- Hình 2: bản đồ nhiệt dữ liệu thiếu (năm × tháng) ----------
cov_tab = (pm.notna().groupby([pm.index.year, pm.index.month]).mean() * 100).unstack()
fig, ax = plt.subplots(figsize=(7, 3.2))
im = ax.imshow(cov_tab.values, aspect="auto", cmap="viridis", vmin=0, vmax=100)
ax.set_xticks(range(12), [f"T{m}" for m in range(1, 13)])
ax.set_yticks(range(len(cov_tab)), cov_tab.index)
ax.grid(False)
for (i, j), x in np.ndenumerate(cov_tab.values):
    if not np.isnan(x):
        ax.text(j, i, f"{x:.0f}", ha="center", va="center", fontsize=6, color="w" if x < 60 else "k")
fig.colorbar(im, ax=ax, label="% giờ có dữ liệu")
ax.set_title("Độ phủ dữ liệu theo tháng")
save(fig, "d2_2_do_phu.png")
S["coverage_by_year_pct"] = {int(y): round(100 * x, 1) for y, x in pm.notna().groupby(pm.index.year).mean().items()}

# ---------- Hình 3: phân bố ----------
fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.2))
a1.hist(v, bins=np.arange(0, 305, 5), color="C0")
for x in (25, 50, 80, 150, 250):
    a1.axvline(x, color="C3", lw=0.8, ls=":")
a1.set_xlabel("PM2.5 1 giờ (µg/m³); vạch đỏ: ngưỡng Bảng 2 QĐ 1459")
a1.set_ylabel("Số giờ")
a1.set_title(f"Phân bố (độ lệch {S['skewness']}, cắt ở 300)")
a2.hist(np.log1p(v), bins=60, color="C2")
a2.set_xlabel("log(1 + PM2.5)")
a2.set_title("Sau biến đổi log")
save(fig, "d2_3_phan_bo.png")

# ---------- Hình 4: chu kỳ ngày theo mùa, chu kỳ tuần, chu kỳ năm ----------
df = v.to_frame("pm25")
df["hour"], df["dow"], df["month"] = df.index.hour, df.index.day_of_week, df.index.month
df["season"] = np.where(df.month.isin([11, 12, 1, 2, 3]), "Mùa khô (T11–T3)",
                        np.where(df.month.isin([5, 6, 7, 8, 9]), "Mùa mưa (T5–T9)", "Chuyển mùa"))
fig, axs = plt.subplots(1, 3, figsize=(11, 3.2))
for name, c in (("Mùa khô (T11–T3)", "C3"), ("Mùa mưa (T5–T9)", "C0")):
    g = df[df.season == name].groupby("hour").pm25
    axs[0].plot(g.median(), color=c, label=name)
    axs[0].fill_between(range(24), g.quantile(.25), g.quantile(.75), color=c, alpha=0.15)
axs[0].set_xlabel("Giờ trong ngày")
axs[0].set_ylabel("PM2.5 (µg/m³), trung vị và IQR")
axs[0].set_xticks(range(0, 24, 3))
axs[0].legend(fontsize=7)
axs[0].set_title("Chu kỳ ngày")
g = df.groupby("dow").pm25
axs[1].bar(range(7), g.median(), color="C0")
axs[1].set_xticks(range(7), ["T2", "T3", "T4", "T5", "T6", "T7", "CN"])
axs[1].set_title("Chu kỳ tuần (trung vị)")
df.boxplot(column="pm25", by="month", ax=axs[2], showfliers=False)
axs[2].set_title("Chu kỳ năm")
axs[2].set_xlabel("Tháng")
fig.suptitle("")
save(fig, "d2_4_chu_ky.png")
S["monthly_median"] = {int(m): round(float(x), 1) for m, x in df.groupby("month").pm25.median().items()}
S["dow_median"] = {int(d): round(float(x), 1) for d, x in df.groupby("dow").pm25.median().items()}
for name in ("Mùa khô (T11–T3)", "Mùa mưa (T5–T9)"):
    h = df[df.season == name].groupby("hour").pm25.median()
    S[f"diurnal_{name[:7]}"] = {"min_hour": int(h.idxmin()), "min": round(float(h.min()), 1),
                                "max_hour": int(h.idxmax()), "max": round(float(h.max()), 1)}

# ---------- Hình 5: ACF / PACF ----------
fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.2))
plot_acf(pm, lags=72, missing="conservative", ax=a1, markersize=2)
a1.set_title("ACF PM2.5 giờ (72 trễ)")
a1.set_xlabel("Trễ (giờ)")
plot_pacf(pm.interpolate(limit=3).dropna(), lags=48, ax=a2, markersize=2, method="ywm")
a2.set_title("PACF (nội suy lỗ ≤ 3 h, bỏ phần còn thiếu)")
a2.set_xlabel("Trễ (giờ)")
save(fig, "d2_5_acf_pacf.png")
S["acf"] = {f"lag{k}": round(float(pm.autocorr(k)), 3) for k in (1, 2, 3, 6, 12, 24, 48, 168)}

# ---------- Thời tiết ----------
w = pd.read_csv(os.path.join(RAW, "openmeteo_hanoi_hourly.csv"), parse_dates=["time"]).set_index("time")
w.columns = ["temp", "rh", "dew", "rain", "pres", "wind", "wdir", "cloud", "blh"]
m = pd.concat([pm.rename("pm25"), w], axis=1, join="inner").dropna(subset=["pm25"])
S["merged_rows"] = int(len(m))
labels = {"temp": "Nhiệt độ", "rh": "Độ ẩm", "dew": "Điểm sương", "rain": "Mưa", "pres": "Áp suất",
          "wind": "Tốc độ gió", "cloud": "Mây", "blh": "Độ cao lớp biên"}
sp = m[list(labels) + ["pm25"]].corr(method="spearman")["pm25"].drop("pm25")
S["spearman_vs_weather"] = {k: round(float(x), 2) for k, x in sp.items()}

# ---------- Hình 6: tương quan với thời tiết ----------
fig, axs = plt.subplots(1, 3, figsize=(12, 3.4))
o = sp.sort_values()
axs[0].barh([labels[k] for k in o.index], o.values, color=np.where(o.values < 0, "C0", "C3"))
axs[0].axvline(0, color="k", lw=0.6)
axs[0].set_title("Spearman với PM2.5 (cùng giờ)")
for ax, col, bins, xl in ((axs[1], "wind", np.arange(0, 31, 2), "Tốc độ gió 10 m (km/h)"),
                          (axs[2], "blh", np.arange(0, 2001, 100), "Độ cao lớp biên (m)")):
    g = m.groupby(pd.cut(m[col], bins)).pm25
    mid = [i.mid for i in g.median().index]
    ax.plot(mid, g.median(), "o-", ms=3)
    ax.fill_between(mid, g.quantile(.25), g.quantile(.75), alpha=0.2)
    ax.set_xlabel(xl)
    ax.set_ylabel("PM2.5 (µg/m³)")
    ax.set_title(f"Theo {labels[col].lower()} (trung vị, IQR)")
save(fig, "d2_6_thoi_tiet.png")

# ---------- Hình 7: mưa và hướng gió ----------
fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.2))
rained = (m.rain.rolling(3, min_periods=1).sum() > 0.5)
a1.boxplot([m.pm25[~rained], m.pm25[rained]], showfliers=False)
a1.set_xticks([1, 2], ["Không mưa (3 h)", "Mưa > 0,5 mm (3 h)"])
a1.set_ylabel("PM2.5 (µg/m³)")
a1.set_title("Ảnh hưởng của mưa")
S["median_pm25_no_rain_3h"] = round(float(m.pm25[~rained].median()), 1)
S["median_pm25_rain_3h"] = round(float(m.pm25[rained].median()), 1)
sectors = pd.cut(m.wdir % 360, np.arange(0, 361, 45), right=False,
                 labels=["B", "ĐB", "Đ", "ĐN", "N", "TN", "T", "TB"])
g = m.groupby(sectors, observed=True).pm25.median()
a2.bar(g.index.astype(str), g.values, color="C0")
a2.set_title("PM2.5 trung vị theo hướng gió (gió thổi từ)")
a2.set_ylabel("PM2.5 (µg/m³)")
save(fig, "d2_7_mua_huong_gio.png")
S["median_by_wind_sector"] = {str(k): round(float(x), 1) for k, x in g.items()}

with open(os.path.join(HERE, "d2_summary.json"), "w") as f:
    json.dump(S, f, ensure_ascii=False, indent=1, default=str)
print(json.dumps(S, ensure_ascii=False, indent=1, default=str))
