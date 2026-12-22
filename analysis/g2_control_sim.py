"""G2 – Mô phỏng các bộ điều khiển quạt trên dữ liệu lịch sử (tập kiểm tra D3, 09/2023 → 04/2025, theo giờ).

Chạy: .venv/bin/python analysis/g2_control_sim.py
Ra: analysis/g2_control_results.json, analysis/figs/g2_3_*.png

Mô hình (CHỈ để so sánh tương đối giữa các bộ điều khiển; tham số [GIẢ ĐỊNH] chưa đo):
- Quyết định lúc t (dùng thông tin đến t) áp dụng cho giờ t+1; hiệu quả tính theo PM2.5 đo được ở t+1.
- Lệnh % → duty = % × 0,95 (firmware giới hạn 95%) → RPM theo các bậc ĐO bằng PCNT ngày 06/12/2026
  (cùng các lần đo hiệu suất lọc): 20% → 470, 40% → 880, 80% → 1 690, 95% → 1 980 vòng/phút.
- Lưu lượng Q ∝ RPM. Công suất ∝ RPM³ (định luật đồng dạng quạt) → năng lượng báo theo % của "luôn chạy tối đa".
- Lưu lượng khí sạch CADR = η_lọc(mức)·Q. PM2.5 cục bộ = PM2.5 môi trường × (1 − α·CADR/CADR_ref),
  CADR_ref = CADR của màng lý tưởng (η_lọc = 1) ở tốc độ tối đa; α = mức giảm cục bộ khi chạy tối đa với màng
  lý tưởng, lấy từ mô hình hộp ở mục 2.7.1 của quyển: α = CADR/(CADR + Q_gió) với vùng thở 2 m × 2 m, gió 1 m/s
  (Q_gió = 14 400 m³/h) và CADR_ref ≈ 700 m³/h → α ≈ 0,05 [GIẢ ĐỊNH: Q chưa đo]; độ nhạy α = 0,02 / 0,05 / 0,12
  (dải của Bảng 2.z3) và 0,5 (biên trên lạc quan, dùng ở phiên bản trước).
- Màng lọc theo họ tham số η_lọc(n) = η₂₀·(n/n₂₀)^(−β), chặn ≤ 1 (n = tốc độ quay, n₂₀ = tốc độ ở lệnh 20%)
  [GIẢ ĐỊNH: chưa có đường η đo bằng hai PMS5003]. Hai kịch bản chính: "lý tưởng" (η_lọc = 1 mọi mức, HEPA cấp cao)
  và "cấp thấp" (η₂₀ = 0,5; β = 0,9: CADR = η·Q gần như không tăng theo tốc độ). Quét β ∈ [0; 1] ở g4.
Bộ điều khiển:
- Cố định 40%, cố định tối đa.
- Theo ngưỡng (giống chế độ tự động của nút, include/control.h): mức của PM2.5(t), trễ ±3 µg/m³.
- Dựa trên dự báo (giống server/controller.py): mức của max(PM2.5(t), dự báo XGBoost t+1).
- Mờ (Sugeno bậc 0): vào PM2.5(t) và xu hướng = dự báo − PM2.5(t); ra % quạt.
- Lý tưởng (oracle): mức của PM2.5(t+1) thật — chặn trên, không thực hiện được.
"""
import contextlib
import io
import json
import os
import runpy

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
FIGS = os.path.join(HERE, "figs")
plt.rcParams.update({"figure.dpi": 150, "savefig.bbox": "tight", "font.size": 9, "axes.grid": True, "grid.alpha": 0.3})

# Bảng mức (trùng include/control.h, server/controller.py)
BP, PWM, HYST = (25, 50, 80, 150), (20, 40, 60, 80, 95), 3
# Bậc đo bằng PCNT 06/12/2026 (fan20_results.json, fan_step_eta_indoor_results.json): duty % → RPM
DUTY = np.array([0, 15, 19, 37, 75, 90, 95])
RPM = np.array([0, 0, 470, 880, 1690, 1980, 1980])
RPM_MAX = 1980.0
# Họ đường hiệu suất lọc [GIẢ ĐỊNH]: η = ETA20·(n/n20)^(−β); "cấp thấp" = β 0,9 (CADR gần như không tăng theo tốc độ)
ETA20, BETA_LOW = 0.5, 0.9
# η đo bằng hai PMS5003 ở bài E1 ngày 14/12/2026 (màng lắp, PMS cửa xả trong khoang lấy mẫu, quy đổi a = 1,154,
# 2 lần lặp; analysis/calib_pms2_results.json): lệnh % → η, nội suy tuyến tính
ETA_E1_CMD = np.array([20, 40, 60, 80, 95])
ETA_E1_VAL = np.array([0.654, 0.707, 0.427, 0.355, 0.372])
FILTERS = ("lý tưởng", "cấp thấp", "đo E1")
ALPHA, ALPHAS = 0.05, (0.02, 0.05, 0.12, 0.5)
BAD = 50  # µg/m³: từ mức "Kém" (Bảng 2 QĐ 1459, nồng độ 1 h)


def band(pm):
    i = 0
    while i < 4 and pm >= BP[i]:
        i += 1
    return i


def auto_band(prev, pm):
    up, dn = band(pm - HYST), band(pm + HYST)
    return up if up > prev else dn if dn < prev else prev


def rpm_of(pct):
    return np.interp(np.asarray(pct) * 0.95, DUTY, RPM)


def tri(x, a, b, c):
    return max(0.0, min((x - a) / (b - a) if b > a else 1.0, (c - x) / (c - b) if c > b else 1.0))


def fuzzy(pm, trend):
    """Sugeno bậc 0. PM: Thấp/TB/Cao/RấtCao (đỉnh 0/37/65/115+); xu hướng: Giảm/Ổn/Tăng (±10 µg/m³)."""
    P = {"low": tri(pm, -1, 0, 37), "med": tri(pm, 20, 37, 65), "high": tri(pm, 50, 65, 115),
         "vhigh": 1.0 if pm >= 115 else tri(pm, 80, 115, 116)}
    T = {"fall": 1.0 if trend <= -15 else tri(trend, -16, -15, 0), "steady": tri(trend, -15, 0, 15),
         "rise": 1.0 if trend >= 15 else tri(trend, 0, 15, 16)}
    OUT = {"low": (15, 20, 35), "med": (30, 40, 55), "high": (50, 60, 80), "vhigh": (75, 85, 95)}  # giảm/ổn/tăng
    num = den = 0.0
    for p, mp in P.items():
        for k, (t, mt) in enumerate(T.items()):
            w = min(mp, mt)
            num += w * OUT[p][k]
            den += w
    return num / den if den else 40.0


with contextlib.redirect_stdout(io.StringIO()):
    D3 = runpy.run_path(os.path.join(HERE, "d3_baseline.py"))
te, FEATS = D3["te"], D3["FEATS"]
fc = D3["pred"](te[FEATS])
# Hiệu chỉnh lệch khi đổi ngược từ thang log (Duan smearing, ước lượng trên tập kiểm định): expm1 của trung bình log
# là trung bình hình học → lệch thấp so với E[C]; bộ tối ưu (tuyến tính theo C) cần E[C].
va_ = D3["va"]
SMEAR = float(np.mean(np.exp(np.log1p(va_.y.values) - np.log1p(D3["pred"](va_[FEATS]))))) if D3["R"]["xgb_chosen_target"] == "log" else 1.0
fc_s = (1 + fc) * SMEAR - 1
now, nxt = te.pm_lag0.values, te.y.values
# Bỏ dòng đứt quãng: chỉ mô phỏng các đoạn giờ liên tiếp để trễ/hysteresis có nghĩa
contig = np.r_[False, np.diff(te.index.values).astype("timedelta64[h]").astype(int) == 1]

controllers = {}
controllers["Cố định 20%"] = np.full(len(te), 20.0)
controllers["Cố định 40%"] = np.full(len(te), 40.0)
controllers["Luôn tối đa"] = np.full(len(te), 100.0)


def banded(drive):
    out, lvl = [], None
    for i, v in enumerate(drive):
        lvl = band(v) if (lvl is None or not contig[i]) else auto_band(lvl, v)
        out.append(PWM[lvl])
    return np.array(out, float)


controllers["Theo ngưỡng (nút)"] = banded(now)
controllers["Dự báo (server)"] = banded(np.maximum(now, fc))
controllers["Mờ (dự báo)"] = np.array([fuzzy(p, f - p) for p, f in zip(now, fc)])
controllers["Lý tưởng (biết trước)"] = np.array([PWM[band(v)] for v in nxt], float)


def eta(pct, beta):
    n = np.maximum(rpm_of(pct), 1e-9)
    return np.minimum(1.0, ETA20 * (n / rpm_of(20)) ** (-beta))


def cadr(pct, filt):
    """CADR tương đối so với màng lý tưởng ở tốc độ tối đa. filt: "lý tưởng", "cấp thấp" hoặc số β."""
    r = rpm_of(pct) / RPM_MAX
    if filt == "lý tưởng":
        return r
    if filt == "đo E1":
        return r * np.interp(pct, ETA_E1_CMD, ETA_E1_VAL, left=ETA_E1_VAL[0])
    return r * eta(pct, BETA_LOW if filt == "cấp thấp" else float(filt))


def evaluate(pct, alpha, filt="lý tưởng"):
    r = rpm_of(pct) / RPM_MAX
    local = nxt * (1 - alpha * cadr(pct, filt))
    need = np.array([PWM[band(v)] for v in nxt])
    sw = np.sum(np.abs(np.diff(pct))[contig[1:]] >= 5)
    return {"energy_pct_of_max": round(100 * float(np.mean(r ** 3)) / 1.0, 1),
            "local_pm25_mean": round(float(local.mean()), 2),
            "hours_local_ge50_pct": round(100 * float(np.mean(local >= BAD)), 1),
            # Thiếu hụt so với mức cần cho giờ t+1 (điểm %), chỉ xét giờ ô nhiễm; dung sai 10 điểm để công bằng với bộ mờ (ra liên tục)
            "shortfall_when_bad_pts": round(float(np.mean(np.maximum(0, need - pct)[nxt >= BAD])), 1),
            "under_by_10pts_when_bad_pct": round(100 * float(np.mean((need - pct > 10)[nxt >= BAD])), 1),
            "switches_per_day": round(float(sw) / (len(te) / 24), 2)}


R = {"n_hours": len(te), "period": [str(te.index[0]), str(te.index[-1])], "ambient_ge50_pct": round(100 * float(np.mean(nxt >= BAD)), 1),
     "ambient_pm25_mean": round(float(nxt.mean()), 2), "alpha_main": ALPHA, "results": {}, "results_measured_filter": {},
     "sensitivity": {}, "sensitivity_measured_filter": {}}
for name, pct in controllers.items():
    R["results"][name] = evaluate(pct, ALPHA)
    R["results_measured_filter"][name] = evaluate(pct, ALPHA, "cấp thấp")
for a in ALPHAS:
    for key, filt in (("sensitivity", "lý tưởng"), ("sensitivity_measured_filter", "cấp thấp")):
        R[key][a] = {n: {k: v for k, v in evaluate(p, a, filt).items() if k in ("local_pm25_mean", "hours_local_ge50_pct")}
                     for n, p in controllers.items()}
# Hiệu quả trên năng lượng: giảm PM2.5 cục bộ (so với không chạy) trên mỗi % năng lượng
for name, m in list(R["results"].items()) + list(R["results_measured_filter"].items()):
    m["pm_reduction_per_energy_pct"] = round((R["ambient_pm25_mean"] - m["local_pm25_mean"]) / m["energy_pct_of_max"], 3) if m["energy_pct_of_max"] else None

# Bootstrap theo khối 1 ngày: "Dự báo" so với "Theo ngưỡng" (dương = dự báo tốt hơn)
rng = np.random.default_rng(42)
need = np.array([PWM[band(v)] for v in nxt])
bad = nxt >= BAD
day = te.index.floor("D")
def per_day(pct, filt="lý tưởng"):
    r = rpm_of(pct) / RPM_MAX
    return pd.DataFrame({"short": ((need - pct > 10) & bad).astype(float), "bad": bad.astype(float),
                         "ge50": (nxt * (1 - ALPHA * cadr(pct, filt)) >= BAD).astype(float),
                         "pm": nxt * (1 - ALPHA * cadr(pct, filt)), "e": r ** 3, "day": day}).groupby("day").sum()
n_h = pd.Series(1, index=te.index).groupby(day).sum()


def boot(A_, B_):
    """Khoảng tin cậy 95% của chênh lệch A − B (dương = B tốt hơn), lấy mẫu lại theo ngày."""
    days = A_.index.values
    bs = {"under_by_10pts_when_bad_pct": [], "hours_local_ge50_pct": [], "local_pm25_mean": [], "energy_pct_of_max": []}
    for _ in range(2000):
        k = rng.choice(days, len(days))
        a, b, nh = A_.loc[k].sum(), B_.loc[k].sum(), n_h.loc[k].sum()
        bs["under_by_10pts_when_bad_pct"].append(100 * (a.short - b.short) / a.bad)
        bs["hours_local_ge50_pct"].append(100 * (a.ge50 - b.ge50) / nh)
        bs["local_pm25_mean"].append((a.pm - b.pm) / nh)
        bs["energy_pct_of_max"].append(100 * (b.e - a.e) / nh)  # dương = B tốn thêm
    return {k: [round(float(np.percentile(v, q)), 3) for q in (2.5, 97.5)] for k, v in bs.items()}


thr, fcst = controllers["Theo ngưỡng (nút)"], controllers["Dự báo (server)"]
R["forecast_vs_threshold_ci95"] = boot(per_day(thr), per_day(fcst))
R["forecast_vs_threshold_ci95_measured_filter"] = boot(per_day(thr, "cấp thấp"), per_day(fcst, "cấp thấp"))
R["threshold_vs_fixed20_ci95_measured_filter"] = boot(per_day(controllers["Cố định 20%"], "cấp thấp"), per_day(thr, "cấp thấp"))

# ---------- Bài toán tối ưu tốc độ quạt ----------
# Mỗi giờ chọn mức p ∈ LEVELS cực tiểu J = PM2.5 cục bộ(t+1) + λ·E(p), với PM2.5(t+1) lấy từ dự báo AI (XGBoost),
# từ giá trị hiện tại (Persistence) hoặc giá trị thật (biết trước, chặn trên của lợi ích). E(p) = (RPM/RPM_max)³ là điện năng tương đối.
LEVELS = np.array([0, 20, 40, 60, 80, 95], float)


def optimal(drive, lam, filt):
    c, e = cadr(LEVELS, filt), (rpm_of(LEVELS) / RPM_MAX) ** 3
    cost = np.asarray(drive)[:, None] * (1 - ALPHA * c)[None, :] + lam * e[None, :]
    return LEVELS[np.argmin(cost, axis=1)]


def energy(pct):
    return 100 * float(np.mean((rpm_of(pct) / RPM_MAX) ** 3))


# λ* sao cho bộ tối ưu dùng dự báo tốn đúng điện năng như bộ theo ngưỡng (so sánh ở cùng điện năng)
lo, hi = 1e-3, 1e4
for _ in range(60):
    mid = np.sqrt(lo * hi)
    lo, hi = (mid, hi) if energy(optimal(fc, mid, "lý tưởng")) > energy(thr) else (lo, mid)
LAM = float(np.sqrt(lo * hi))
assert abs(energy(optimal(fc, LAM, "lý tưởng")) - energy(thr)) < 1.0, "không khớp được điện năng của bộ theo ngưỡng"
R["optimal"] = {"lambda_star": round(LAM, 3), "levels": LEVELS.tolist()}
for key, filt in (("results", "lý tưởng"), ("results_measured_filter", "cấp thấp")):
    for name, drive in (("Tối ưu (dự báo AI)", fc), ("Tối ưu (biết trước)", nxt)):
        R[key][name] = evaluate(optimal(drive, LAM, filt), ALPHA, filt)
        m = R[key][name]
        m["pm_reduction_per_energy_pct"] = round((R["ambient_pm25_mean"] - m["local_pm25_mean"]) / m["energy_pct_of_max"], 3) if m["energy_pct_of_max"] else None
R["optimal_vs_threshold_ci95"] = boot(per_day(thr), per_day(optimal(fc, LAM, "lý tưởng")))
R["optimal_vs_threshold_ci95_measured_filter"] = boot(per_day(thr, "cấp thấp"), per_day(optimal(fc, LAM, "cấp thấp"), "cấp thấp"))
R["optimal_forecast_vs_persistence_ci95"] = boot(per_day(optimal(now, LAM, "lý tưởng")), per_day(optimal(fc, LAM, "lý tưởng")))
# Kịch bản màng đo (E1): các bộ điều khiển, bộ tối ưu và bảng ngưỡng chặn ở 40 %
cap40 = np.minimum(thr, 40.0)
R["results_e1"] = {n: evaluate(p, ALPHA, "đo E1") for n, p in controllers.items()}
R["results_e1"]["Theo ngưỡng, chặn 40%"] = evaluate(cap40, ALPHA, "đo E1")
for name, drive in (("Tối ưu (dự báo AI)", fc), ("Tối ưu (Persistence)", now), ("Tối ưu (biết trước)", nxt)):
    R["results_e1"][name] = evaluate(optimal(drive, LAM, "đo E1"), ALPHA, "đo E1")
R["optimal_level_share_e1"] = {int(p): round(100 * float(np.mean(optimal(fc, LAM, "đo E1") == p)), 1) for p in LEVELS}
R["optimal_vs_threshold_ci95_e1"] = boot(per_day(thr, "đo E1"), per_day(optimal(fc, LAM, "đo E1"), "đo E1"))
R["cap40_vs_threshold_ci95_e1"] = boot(per_day(thr, "đo E1"), per_day(cap40, "đo E1"))
R["sensitivity_e1"] = {a: {n: evaluate(p, a, "đo E1")["local_pm25_mean"] for n, p in
                           (("Theo ngưỡng (nút)", thr), ("Theo ngưỡng, chặn 40%", cap40), ("Luôn tối đa", controllers["Luôn tối đa"]))}
                       for a in ALPHAS}
R["smearing"] = {"factor": round(SMEAR, 4), "test_bias_raw": round(float(np.mean(fc - nxt)), 3),
                 "test_bias_smeared": round(float(np.mean(fc_s - nxt)), 3),
                 "test_rmse_raw": round(float(np.sqrt(np.mean((fc - nxt) ** 2))), 3),
                 "test_rmse_smeared": round(float(np.sqrt(np.mean((fc_s - nxt) ** 2))), 3)}
for key, filt in (("results", "lý tưởng"), ("results_measured_filter", "cấp thấp")):
    R[key]["Tối ưu (dự báo AI, hiệu chỉnh lệch)"] = evaluate(optimal(fc_s, LAM, filt), ALPHA, filt)
R["optimal_smeared_vs_raw_ci95"] = boot(per_day(optimal(fc, LAM, "lý tưởng")), per_day(optimal(fc_s, LAM, "lý tưởng")))
R["optimal_level_share_measured_filter"] = {int(p): round(100 * float(np.mean(optimal(fc, LAM, "cấp thấp") == p)), 1) for p in LEVELS}
# Đường Pareto: quét λ
LAMS = np.logspace(-1, 3.5, 40)
R["pareto"] = {}
for key, filt in (("lý tưởng", "lý tưởng"), ("cấp thấp", "cấp thấp")):
    R["pareto"][key] = {}
    for name, drive in (("dự báo AI", fc), ("Persistence", now), ("biết trước", nxt)):
        pts = [evaluate(optimal(drive, l, filt), ALPHA, filt) for l in LAMS]
        R["pareto"][key][name] = [[p["energy_pct_of_max"], p["local_pm25_mean"]] for p in pts]

# ---------- Hình ----------
names = list(controllers)
cols = ["C4", "C7", "k", "C1", "C0", "C2", "C3"]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(10.5, 3.6), sharey=True)
for ax, key, ttl in ((a1, "results", "Màng lý tưởng (η lọc = 1)"), (a2, "results_measured_filter", "Màng cấp thấp giả định (η ∝ n^−0,9)")):
    for n, c in zip(names, cols):
        m = R[key][n]
        ax.scatter(m["energy_pct_of_max"], m["local_pm25_mean"], color=c, s=40, label=n, marker="*" if "Lý tưởng" in n else "o")
    pk = "lý tưởng" if key == "results" else "cấp thấp"
    for pn, pc, ls in (("dự báo AI", "C0", "-"), ("biết trước", "C3", ":"), ("Persistence", "C1", "--")):
        xy = np.array(R["pareto"][pk][pn])
        ax.plot(xy[:, 0], xy[:, 1], ls, color=pc, lw=1, label=f"tối ưu, {pn}")
    ax.axhline(R["ambient_pm25_mean"], color="C3", ls=":", lw=1)
    ax.text(30, R["ambient_pm25_mean"] - 0.12, f"không chạy quạt: {R['ambient_pm25_mean']:.1f} µg/m³", fontsize=7, color="C3")
    ax.set_xlabel("Năng lượng (% của luôn chạy tối đa)")
    ax.set_title(ttl + ", α = 0,05", fontsize=9)
a1.set_ylabel("PM2.5 cục bộ trung bình (µg/m³)")
a1.legend(fontsize=6, ncol=2)
fig.savefig(os.path.join(FIGS, "g2_3_control_sim.png"))
plt.close(fig)

idx = pd.date_range("2024-12-01", periods=24 * 5, freq="h")
fig, (b1, b2) = plt.subplots(2, 1, figsize=(10, 4.4), sharex=True, gridspec_kw={"height_ratios": [1.3, 1]})
b1.plot(idx, te.y.reindex(idx), "k-", lw=1.2, label="PM2.5 giờ t+1 (đo)")
b1.plot(idx, pd.Series(fc, te.index).reindex(idx), color="C0", lw=0.9, label="dự báo XGBoost")
for y in BP[:3]:
    b1.axhline(y, color="C7", lw=0.6, ls=":")
b1.set_ylabel("µg/m³")
b1.legend(fontsize=7)
for n, c in (("Theo ngưỡng (nút)", "C1"), ("Dự báo (server)", "C0"), ("Mờ (dự báo)", "C2"), ("Lý tưởng (biết trước)", "C3")):
    b2.step(idx, pd.Series(controllers[n], te.index).reindex(idx), where="post", color=c, lw=1, label=n)
b2.set_ylabel("Lệnh quạt (%)")
b2.legend(fontsize=7, ncol=4)
b2.tick_params(axis="x", labelrotation=20)
fig.savefig(os.path.join(FIGS, "g2_3_control_example.png"))
plt.close(fig)

with open(os.path.join(HERE, "g2_control_results.json"), "w") as fh:
    json.dump(R, fh, ensure_ascii=False, indent=1)
print(json.dumps(R, ensure_ascii=False, indent=1))
