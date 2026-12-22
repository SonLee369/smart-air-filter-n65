"""G8 – S_E so với bảng mức đang nạp (20/40/40/40/95 %) và độ nhạy S_E theo công suất cố định của quạt.

Chạy: .venv/bin/python analysis/g8_se_current_table.py [--selftest]
Ra: analysis/g8_se_current_table_results.json

- Bảng đang nạp (control.h, controller.py từ 14/12/2026) = bảng ngưỡng cũ với mức 60 % và 80 % thay bằng 40 %
  (cùng ngưỡng 25/50/80/150 µg/m³, cùng vùng trễ ±3).
- S_E = (E_đối chứng − E_tối ưu)/E_đối chứng, E_tối ưu đọc trên đường Pareto (quét λ) ở cùng PM2.5 cục bộ TB
  với bộ đối chứng — cùng định nghĩa như g4_edge_distill.py.
- Độ nhạy công suất [GIẢ ĐỊNH]: E(p) = f0 + (1 − f0)·(n/n_max)³ khi quạt chạy, 0 khi tắt; f0 là phần công suất
  không phụ thuộc tốc độ (driver, tổn hao động cơ) tính theo phần của công suất ở tốc độ tối đa. f0 = 0 là giả định
  lập phương của quyển. Bộ tối ưu dùng đúng E(p) này khi chọn mức (nó "biết" công suất thật).
"""
import contextlib
import io
import json
import os
import runpy
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
with contextlib.redirect_stdout(io.StringIO()):
    G = runpy.run_path(os.path.join(HERE, "g2_control_sim.py"))  # ghi lại đúng g2_control_results.json (tất định)
ALPHA, LEVELS, rpm_of, cadr, RPM_MAX = G["ALPHA"], G["LEVELS"], G["rpm_of"], G["cadr"], G["RPM_MAX"]
fc, now, nxt = G["fc"], G["now"], G["nxt"]
OLD = G["controllers"]["Theo ngưỡng (nút)"]
CUR = np.where(np.isin(OLD, (60.0, 80.0)), 40.0, OLD)
LAMS = np.logspace(-2, 3.5, 80)  # cùng lưới với g4 để tái lập S_E của g4


def e_rel(pct, f0):
    r = (rpm_of(pct) / RPM_MAX) ** 3
    return np.where(np.asarray(pct) > 0, f0 + (1 - f0) * r, 0.0)


def energy(p, f0):
    return 100 * float(np.mean(e_rel(p, f0)))


def pm(p, filt):
    return float(np.mean(nxt * (1 - ALPHA * cadr(p, filt))))


def optimal(drive, lam, filt, f0):
    c, e = cadr(LEVELS, filt), e_rel(LEVELS, f0)
    cost = np.asarray(drive)[:, None] * (1 - ALPHA * c)[None, :] + lam * e[None, :]
    return LEVELS[np.argmin(cost, axis=1)]


def energy_at_pm(cv, target):
    o = np.argsort(cv[:, 1])
    if not cv[o[0], 1] <= target <= cv[o[-1], 1]:
        return None
    return float(np.interp(target, cv[o, 1], cv[o, 0]))


def s_e(base, drive, filt, f0):
    e0, pm0 = energy(base, f0), pm(base, filt)
    cv = np.array([(energy(p, f0), pm(p, filt)) for p in (optimal(drive, l, filt, f0) for l in LAMS)])
    e = energy_at_pm(cv, pm0)
    return {"base_energy_pct": round(e0, 3), "base_pm": round(pm0, 4),
            "opt_energy_at_same_pm": None if e is None else round(e, 3),
            "S_E_pct": None if e is None else round(100 * (e0 - e) / e0, 1)}


# Quy tắc mức Tốt (15/12/2026): PM2.5 < 25 µg/m³ thì tắt quạt, trễ ±3 (control.h goodOff). Bảng mới 0/40/40/40/95
# = bảng đang nạp với mức 0 tắt; bộ tối ưu có ràng buộc = bộ tối ưu rồi ép 0 ở những giờ quy tắc (trên cùng Ĉ) cho tắt.
def good_off(drive, bp=25.0, h=3.0):
    out, prev = np.zeros(len(drive), bool), None
    for i, c in enumerate(drive):
        prev = out[i] = c + (0 if prev is None else -h if prev else h) < bp
    return out


def selftest():
    assert set(np.unique(CUR)) <= {20.0, 40.0, 95.0}, np.unique(CUR)
    assert np.all(CUR[OLD == 95] == 95) and np.all(CUR[OLD == 20] == 20)
    # f0 = 0 phải tái lập S_E 68,7 % (đo E1, dự báo AI) của g4 so với bảng cũ
    g4 = json.load(open(os.path.join(HERE, "g4_edge_distill_results.json")))["S_E"]["đo E1"]["Tối ưu (dự báo AI)"]["S_E_pct"]
    mine = s_e(OLD, fc, "đo E1", 0.0)["S_E_pct"]
    assert abs(mine - g4) <= 0.3, (mine, g4)
    print("selftest OK", mine, g4)
    assert list(good_off(np.array([24.9, 27.9, 28, 22, 21.9]))) == [True, True, False, False, True]


if "--selftest" in sys.argv:
    selftest()
    sys.exit()

R = {"note": __doc__.strip().splitlines()[0], "share_current_table_pct": {int(p): round(100 * float(np.mean(CUR == p)), 1) for p in (20, 40, 95)}}
for filt in ("đo E1", "lý tưởng", "cấp thấp"):
    R[filt] = {}
    for f0 in (0.0, 0.05, 0.1, 0.2, 0.3):
        R[filt][str(f0)] = {
            f"{bn}|{dn}": s_e(base, drv, filt, f0)
            for bn, base in (("bảng cũ 20/40/60/80/95", OLD), ("bảng đang nạp 20/40/40/40/95", CUR))
            for dn, drv in (("dự báo AI", fc), ("Persistence", now), ("biết trước", nxt))}
NEW = np.where(OLD == 20, 0.0, CUR)


def s_e_rule(drive, filt, f0, off_drive=None):
    off = good_off(drive if off_drive is None else off_drive)
    e0, pm0 = energy(NEW, f0), pm(NEW, filt)
    cv = np.array([(energy(p, f0), pm(p, filt)) for p in (np.where(off, 0.0, optimal(drive, l, filt, f0)) for l in LAMS)])
    e = energy_at_pm(cv, pm0)
    return {"base_energy_pct": round(e0, 3), "base_pm": round(pm0, 4), "share_off_opt_pct": round(100 * float(off.mean()), 1),
            "opt_energy_at_same_pm": None if e is None else round(e, 3),
            "S_E_pct": None if e is None else round(100 * (e0 - e) / e0, 1)}


R["rule_tot_off"] = {"note": "bảng 0/40/40/40/95 vs bộ tối ưu có ràng buộc mức Tốt tắt quạt (cùng PM2.5 cục bộ TB)",
                     "share_new_table_pct": {int(p): round(100 * float(np.mean(NEW == p)), 1) for p in (0, 40, 95)}}
for filt in ("đo E1", "lý tưởng", "cấp thấp"):
    R["rule_tot_off"][filt] = {str(f0): {dn: s_e_rule(drv, filt, f0) for dn, drv in (("dự báo AI", fc), ("Persistence", now), ("biết trước", nxt))}
                               for f0 in (0.0, 0.05, 0.1, 0.2, 0.3)}
# Hai biến thể tách nguyên nhân (màng đo E1): (a) giờ tắt lấy theo PM hiện tại như bảng → chỉ so quyết định khi ≥ 25;
# (b) Ĉ = max(PM hiện tại, dự báo đã hiệu chỉnh lệch) như controller.py chạy thật.
R["rule_tot_off"]["variants_e1"] = {str(f0): {
    "tắt theo PM hiện tại|dự báo AI": s_e_rule(fc, "đo E1", f0, off_drive=now),
    "Ĉ = max(hiện tại, dự báo hiệu chỉnh)|dự báo AI": s_e_rule(np.maximum(now, G["fc_s"]), "đo E1", f0)} for f0 in (0.0, 0.1, 0.3)}
# Kết quả chính cho quyển (Ĉ như controller.py chạy thật): Ĉ = max(PM hiện tại, nguồn dự báo)
R["rule_tot_off"]["deployed"] = {filt: {str(f0): {dn: s_e_rule(np.maximum(now, drv), filt, f0) for dn, drv in (
    ("dự báo AI", G["fc_s"]), ("Persistence", now), ("biết trước", nxt))} for f0 in (0.0, 0.05, 0.1, 0.2, 0.3)}
    for filt in ("đo E1", "lý tưởng", "cấp thấp")}
off_ai = good_off(fc)
R["rule_tot_off"]["raw_e1_f0"] = {n: {"energy_pct": round(energy(p, 0.0), 3), "pm": round(pm(p, "đo E1"), 4)} for n, p in (
    ("bảng 0/40/40/40/95", NEW), ("tối ưu λ* có ràng buộc (dự báo AI)", np.where(off_ai, 0.0, optimal(fc, G["LAM"], "đo E1", 0.0))))}
# chênh lệch thô (không cùng PM) giữa bảng đang nạp và bảng cũ, f0 = 0, màng đo
R["raw_e1_f0"] = {n: {"energy_pct": round(energy(p, 0.0), 3), "pm": round(pm(p, "đo E1"), 4)}
                  for n, p in (("bảng cũ", OLD), ("bảng đang nạp", CUR), ("tối ưu λ*", optimal(fc, G["LAM"], "đo E1", 0.0)))}
with open(os.path.join(HERE, "g8_se_current_table_results.json"), "w") as fh:
    json.dump(R, fh, ensure_ascii=False, indent=1)
for filt in ("đo E1", "lý tưởng", "cấp thấp"):
    print(f"== {filt}")
    for f0, rows in R[filt].items():
        print(f"  f0={f0}: " + "; ".join(f"{k}: {v['S_E_pct']}" for k, v in rows.items()))
print(json.dumps(R["raw_e1_f0"], ensure_ascii=False))
print("== quy tắc mức Tốt tắt quạt:", R["rule_tot_off"]["share_new_table_pct"])
for filt in ("đo E1", "lý tưởng", "cấp thấp"):
    print(f"  {filt}: " + "; ".join(f"f0={f0} " + ", ".join(f"{d}: {v['S_E_pct']}" for d, v in rows.items()) for f0, rows in R["rule_tot_off"][filt].items()))
print(json.dumps(R["rule_tot_off"]["raw_e1_f0"], ensure_ascii=False))
print(json.dumps(R["rule_tot_off"]["variants_e1"], ensure_ascii=False))
for filt, rows in R["rule_tot_off"]["deployed"].items():
    print("Ĉ thật", filt, "; ".join(f"f0={f0} " + ", ".join(f"{d}: {v['S_E_pct']} (tắt {v['share_off_opt_pct']}%)" for d, v in r.items()) for f0, r in rows.items()))
