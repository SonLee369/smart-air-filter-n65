"""G4 – Edge AI: chưng cất bộ tối ưu tốc độ lọc khí (3.4.4) thành cây quyết định nhỏ chạy trên nút ESP32-S3.

Chạy: .venv/bin/python analysis/g4_edge_distill.py [--selftest] [--header <đường dẫn .h>] [--teacher-e1]
--teacher-e1: thầy dùng đường hiệu suất đo ở bài E1 ("đo E1") thay cho màng lý tưởng; kết quả ghi ra
g4_edge_distill_e1_results.json và figs/g4_edge_pareto_e1.png để giữ nguyên kết quả cây cho màng lý tưởng.
Ra: analysis/g4_edge_distill_results.json, analysis/figs/g4_edge_pareto.png, (tùy chọn) header C của cây.

- Thầy (teacher): optimal(dự báo XGBoost t+1, λ*, màng lý tưởng) của g2_control_sim.py — cần máy chủ (dự báo dùng
  9 biến thời tiết + trễ PM). Trò (student): cây quyết định chỉ dùng thứ nút có tại chỗ: PM2.5(t), ΔPM = PM(t) − PM(t−1),
  RH, nhiệt độ, giờ địa phương (RTC, UTC+7), mức quạt hiện tại. Mô hình KHÔNG dự báo PM mà bắt chước quyết định của bộ tối ưu.
- Chia theo thời gian như D3 (70/15/15). Nhãn ở tập huấn luyện dùng dự báo trong mẫu của XGBoost (thầy hơi "quá tốt"
  trên tập này) — chỉ ảnh hưởng nhãn, đánh giá chính trên tập kiểm tra.
- Mức quạt hiện tại: huấn luyện dùng nhãn giờ trước (teacher forcing); đánh giá chạy vòng kín (cây dùng đầu ra của chính nó).
- [GIẢ ĐỊNH] Lệch thang: học trên PM2.5 giờ của trạm Đại sứ quán Mỹ; trên nút đầu vào là EMA (30 s / 5 phút) của PMS5003
  đã hiệu chỉnh k = 0,30, ΔPM lấy trên cửa sổ 1 h. Mô phỏng không đo được sai lệch này (cần chạy phát lại trên phần cứng).
"""
import contextlib
import io
import json
import os
import runpy
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix
from sklearn.tree import DecisionTreeClassifier, export_text

HERE = os.path.dirname(os.path.abspath(__file__))
with contextlib.redirect_stdout(io.StringIO()):
    G = runpy.run_path(os.path.join(HERE, "g2_control_sim.py"))  # ghi lại đúng g2_control_results.json (tất định)
D3, LAM, LEVELS, optimal, evaluate, ALPHA = G["D3"], G["LAM"], G["LEVELS"], G["optimal"], G["evaluate"], G["ALPHA"]
FEATS = ["pm", "dpm", "rh", "temp", "hour", "lvl"]
FILT = "đo E1" if "--teacher-e1" in sys.argv else "lý tưởng"
SUF = "_e1" if FILT == "đo E1" else ""
DEFAULT_LVL = 20.0  # mức giả định khi bắt đầu / sau đoạn đứt quãng


def contig_of(df):
    return np.r_[False, np.diff(df.index.values).astype("timedelta64[h]").astype(int) == 1]


def dataset(df, lam=LAM):
    """Đặc trưng tại chỗ + nhãn của thầy. lvl = nhãn giờ trước (DEFAULT_LVL ở đầu đoạn liên tục)."""
    y = optimal(D3["pred"](df[D3["FEATS"]]), lam, FILT)
    c = contig_of(df)
    prev = np.where(c, np.r_[DEFAULT_LVL, y[:-1]], DEFAULT_LVL)
    X = np.c_[df.pm_lag0.values, df.pm_d1.values, df.rh.values, df.temp.values, df.index.hour.values, prev]
    return X.astype(np.float32), y, c


def closed_loop_fast(arr, X, c):
    """Chạy vòng kín: cột lvl lấy đầu ra của chính cây."""
    X, out, lvl = X.copy(), np.empty(len(X)), DEFAULT_LVL
    for i in range(len(X)):
        X[i, 5] = lvl if c[i] else DEFAULT_LVL
        lvl = out[i] = predict_arrays(arr, X[i])
    return out


# ---------- Xuất cây ra mảng phẳng (dùng cho C và để tự kiểm) ----------
def export_arrays(clf):
    t = clf.tree_
    leaf = t.children_left < 0
    return {"feat": np.where(leaf, -1, t.feature).astype(int), "thr": t.threshold.astype(np.float32),
            "left": t.children_left.astype(int), "right": t.children_right.astype(int),
            "val": clf.classes_[t.value[:, 0, :].argmax(1)].astype(int)}


def predict_arrays(a, x):
    """Đúng thuật toán của hàm C: x[f] <= thr → trái. So sánh float32 như trên ESP32-S3."""
    n = 0
    while a["feat"][n] >= 0:
        n = a["left"][n] if np.float32(x[a["feat"][n]]) <= a["thr"][n] else a["right"][n]
    return a["val"][n]


def header_c(a, meta):
    n = len(a["feat"])
    f = lambda xs, fmt: ", ".join(fmt % v for v in xs)
    return f"""// SINH TỰ ĐỘNG bởi analysis/g4_edge_distill.py — đừng sửa tay. {meta}
// Cây quyết định bắt chước bộ tối ưu J = Σ[C(t+1) + λ·E] (mục 3.4.4). Đầu vào theo thứ tự EDGE_FEATS.
#pragma once
#include <stdint.h>
// pm: PM2.5 đã hiệu chỉnh (µg/m³); dpm: PM(t) − PM(t−1 h); rh (%); temp (°C); hour: giờ địa phương 0–23; lvl: % quạt hiện tại
#define EDGE_N_FEATS 6
#define EDGE_N_NODES {n}
// Thứ tự đầu vào: {", ".join(FEATS)}
static const int8_t EDGE_FEAT[EDGE_N_NODES] = {{{f(a["feat"], "%d")}}};
static const float EDGE_THR[EDGE_N_NODES] = {{{f(np.where(a["feat"] < 0, 0, a["thr"]), "%.8ef")}}};
static const int16_t EDGE_LEFT[EDGE_N_NODES] = {{{f(a["left"], "%d")}}};
static const int16_t EDGE_RIGHT[EDGE_N_NODES] = {{{f(a["right"], "%d")}}};
static const uint8_t EDGE_VAL[EDGE_N_NODES] = {{{f(a["val"], "%d")}}};  // % quạt ở lá
static inline uint8_t edgePredict(const float x[EDGE_N_FEATS]) {{
  int n = 0;
  while (EDGE_FEAT[n] >= 0) n = x[EDGE_FEAT[n]] <= EDGE_THR[n] ? EDGE_LEFT[n] : EDGE_RIGHT[n];
  return EDGE_VAL[n];
}}
"""


# ---------- Huấn luyện ----------
Xtr, ytr, ctr = dataset(D3["tr"])
Xva, yva, cva = dataset(D3["va"])
Xte, yte, cte = dataset(D3["te"])
scan = {}
for depth in range(3, 11):
    clf = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=20, random_state=0).fit(Xtr, ytr)
    scan[depth] = {"val_acc_teacher_forced": round(100 * accuracy_score(yva, clf.predict(Xva)), 2),
                   "val_acc_closed_loop": round(100 * accuracy_score(yva, closed_loop_fast(export_arrays(clf), Xva, cva)), 2),
                   "nodes": int(clf.tree_.node_count)}
best = max(v["val_acc_closed_loop"] for v in scan.values())
DEPTH = min(d for d, v in scan.items() if v["val_acc_closed_loop"] >= best - 0.5)  # cây nhỏ nhất trong 0,5 điểm của tốt nhất
clf = DecisionTreeClassifier(max_depth=DEPTH, min_samples_leaf=20, random_state=0).fit(Xtr, ytr)
A = export_arrays(clf)

# ---------- Tự kiểm ----------
if "--selftest" in sys.argv:
    rng = np.random.default_rng(0)
    Xr = np.c_[rng.uniform(0, 400, 5000), rng.uniform(-100, 100, 5000), rng.uniform(20, 100, 5000),
               rng.uniform(5, 40, 5000), rng.integers(0, 24, 5000), rng.choice(LEVELS, 5000)].astype(np.float32)
    for X in (Xte, Xr):
        assert all(predict_arrays(A, x) == p for x, p in zip(X, clf.predict(X))), "mảng xuất khác sklearn"
    assert set(np.unique(A["val"])) <= set(LEVELS.astype(int)), "lá ra mức ngoài bảng"
    h = header_c(A, "selftest")
    assert h.count("EDGE_N_NODES") >= 6 and str(len(A["feat"])) in h
    print("selftest OK: mảng/cây khớp sklearn trên", len(Xte) + len(Xr), "mẫu")

# ---------- Đánh giá trên tập kiểm tra ----------
dist = closed_loop_fast(A, Xte, cte)
nxt, now, fc = G["nxt"], G["now"], G["fc"]
assert len(dist) == len(nxt)
pols = {"Theo ngưỡng (nút)": G["controllers"]["Theo ngưỡng (nút)"], "Cố định 20%": G["controllers"]["Cố định 20%"],
        "Tối ưu (Persistence)": optimal(now, LAM, FILT), "Tối ưu (dự báo AI)": optimal(fc, LAM, FILT),
        "Tối ưu (biết trước)": optimal(nxt, LAM, FILT), "Edge AI (cây chưng cất)": dist}
R = {"teacher": {"lambda_star": round(LAM, 3), "filter": FILT, "alpha": ALPHA}, "features": FEATS, "depth_scan": scan,
     "depth": DEPTH, "nodes": int(clf.tree_.node_count), "leaves": int(clf.get_n_leaves()),
     "c_bytes_est": int(clf.tree_.node_count) * (1 + 4 + 2 + 2 + 1),
     "feature_importance": {f: round(float(v), 3) for f, v in zip(FEATS, clf.feature_importances_)},
     "test": {"n_hours": len(yte), "acc_teacher_forced": round(100 * accuracy_score(yte, clf.predict(Xte)), 2),
              "acc_closed_loop": round(100 * accuracy_score(yte, dist), 2),
              "within_one_level_pct": round(100 * float(np.mean(np.abs(np.searchsorted(LEVELS, dist) - np.searchsorted(LEVELS, yte)) <= 1)), 2),
              "confusion_levels": LEVELS.astype(int).tolist(),
              "confusion": confusion_matrix(yte, dist, labels=LEVELS).tolist()},
     "scale_mismatch_note": "Huấn luyện trên PM2.5 giờ (trạm ĐSQ Mỹ); nút dùng EMA 30 s/5 phút PMS5003 hiệu chỉnh k=0,30 [GIẢ ĐỊNH]",
     "policies": {}, "policies_measured_filter": {}}
amb = float(nxt.mean())
for n, p in pols.items():
    for key, filt in (("policies", "lý tưởng"), ("policies_measured_filter", "cấp thấp")):
        m = evaluate(p, ALPHA, filt)
        m["local_pm25_mean_precise"] = round(float(np.mean(nxt * (1 - ALPHA * G["cadr"](p, filt)))), 4)
        m["pm_reduction"] = round(amb - m["local_pm25_mean_precise"], 4)
        R[key][n] = m
# Khoảng cách tới đường Pareto (bộ tối ưu dùng dự báo AI) ở cùng điện năng, và S_E ở cùng PM
par = np.array(G["R"]["pareto"]["lý tưởng"]["dự báo AI"])
o = np.argsort(par[:, 0])
d = R["policies"]["Edge AI (cây chưng cất)"]
R["edge_vs_ai_pareto"] = {"energy_pct": d["energy_pct_of_max"],
                          "pm_on_ai_pareto_at_same_energy": round(float(np.interp(d["energy_pct_of_max"], par[o, 0], par[o, 1])), 4),
                          "note": "Pareto trong g2 làm tròn 0,01 µg/m³"}
pe = G["per_day"]
R["edge_vs_threshold_ci95"] = G["boot"](pe(pols["Theo ngưỡng (nút)"]), pe(dist))
R["edge_vs_ai_optimal_ci95"] = G["boot"](pe(pols["Tối ưu (dự báo AI)"]), pe(dist))

# ---------- S_E ở cùng mức PM (đọc trên đường Pareto, không làm tròn) ----------
def curve(policy_of_lam, lams, filt):
    pts = [(energy_(p), pm_(p, filt)) for p in map(policy_of_lam, lams)]
    return np.array(pts)


def energy_(p):
    return 100 * float(np.mean((G["rpm_of"](p) / G["RPM_MAX"]) ** 3))


def pm_(p, filt):
    return float(np.mean(nxt * (1 - ALPHA * G["cadr"](p, filt))))


def energy_at_pm(cv, pm):
    """Điện năng mà đường cv cần để đạt PM; None nếu ngoài dải quét."""
    o = np.argsort(cv[:, 1])
    if not cv[o[0], 1] <= pm <= cv[o[-1], 1]:
        return None
    return float(np.interp(pm, cv[o, 1], cv[o, 0]))


LAMS_W = np.logspace(-2, 3.5, 80)
LAMS_E = LAM * np.logspace(-0.6, 0.6, 9)  # cây chưng cất: huấn luyện lại ở từng λ quanh λ*
def edge_policy(lam):
    Xl, yl, _ = dataset(D3["tr"], lam)
    t = DecisionTreeClassifier(max_depth=DEPTH, min_samples_leaf=20, random_state=0).fit(Xl, yl)
    return closed_loop_fast(export_arrays(t), Xte, cte)


R["S_E"] = {"definition": "S_E = (E_ngưỡng − E_chính sách)/E_ngưỡng, E_chính sách đọc trên đường Pareto ở cùng PM2.5 cục bộ TB với bộ ngưỡng",
            "curves": {}}
for fk, filt in (("lý tưởng", "lý tưởng"), ("cấp thấp", "cấp thấp"), ("đo E1", "đo E1")):
    thr_p = pols["Theo ngưỡng (nút)"]
    e0, pm0 = energy_(thr_p), pm_(thr_p, filt)
    cvs = {"Tối ưu (dự báo AI)": curve(lambda l: optimal(fc, l, filt), LAMS_W, filt),
           "Tối ưu (Persistence)": curve(lambda l: optimal(now, l, filt), LAMS_W, filt),
           "Tối ưu (dự báo AI, hiệu chỉnh lệch)": curve(lambda l: optimal(G["fc_s"], l, filt), LAMS_W, filt),
           "Tối ưu (biết trước)": curve(lambda l: optimal(nxt, l, filt), LAMS_W, filt)}
    if filt == FILT:
        cvs["Edge AI (cây chưng cất)"] = curve(edge_policy, LAMS_E, filt)
    out = {"threshold_energy_pct": round(e0, 3), "threshold_pm": round(pm0, 4)}
    for n, cv in cvs.items():
        e = energy_at_pm(cv, pm0)
        out[n] = {"energy_at_same_pm": None if e is None else round(e, 3),
                  "S_E_pct": None if e is None else round(100 * (e0 - e) / e0, 1)}
        R["S_E"]["curves"][f"{fk}|{n}"] = np.round(cv, 4).tolist()
    R["S_E"][fk] = out

# Độ ổn định của cây: 20 cây huấn luyện trên mẫu bootstrap (lấy lại theo ngày) của tập huấn luyện, so trên tập kiểm tra vòng kín
rng_b = np.random.default_rng(7)
days_tr = D3["tr"].index.floor("D").values
ud = np.unique(days_tr)
agree, acc_b, imp_pm = [], [], []
for _ in range(20):
    pick = np.isin(days_tr, rng_b.choice(ud, len(ud)))
    tb = DecisionTreeClassifier(max_depth=DEPTH, min_samples_leaf=20, random_state=0).fit(Xtr[pick], ytr[pick])
    db = closed_loop_fast(export_arrays(tb), Xte, cte)
    agree.append(100 * float(np.mean(db == dist)))
    acc_b.append(100 * accuracy_score(yte, db))
    imp_pm.append(float(tb.feature_importances_[0]))
R["bootstrap_stability"] = {"n_trees": 20, "agree_with_deployed_pct": [round(min(agree), 1), round(float(np.median(agree)), 1), round(max(agree), 1)],
                            "test_acc_closed_loop_pct": [round(min(acc_b), 1), round(float(np.median(acc_b)), 1), round(max(acc_b), 1)],
                            "importance_pm": [round(min(imp_pm), 3), round(max(imp_pm), 3)]}

# S_E theo độ dốc β của đường hiệu suất η ∝ n^(−β) [GIẢ ĐỊNH, thay cho một đường η cụ thể chưa đo]
R["S_E_beta"] = {}
for b in (0.0, 0.25, 0.5, 0.75, 0.9, 0.95, 1.0):
    thr_p = pols["Theo ngưỡng (nút)"]
    e0, pm0 = energy_(thr_p), pm_(thr_p, b)
    row = {"threshold_energy_pct": round(e0, 3)}
    for n, drv in (("Tối ưu (dự báo AI)", fc), ("Tối ưu (Persistence)", now), ("Tối ưu (biết trước)", nxt)):
        e = energy_at_pm(curve(lambda l: optimal(drv, l, b), LAMS_W, b), pm0)
        row[n] = None if e is None else round(100 * (e0 - e) / e0, 1)
    R["S_E_beta"][str(b)] = row

# ---------- Hình ----------
# Cây sâu 3 (15 nút) để minh họa cách đọc cây như bảng luật (Bảng 3.e2 của quyển); cây nạp xuống nút là cây sâu DEPTH
t3 = DecisionTreeClassifier(max_depth=3, min_samples_leaf=20, random_state=0).fit(Xtr, ytr)
R["tree_d3"] = {"nodes": int(t3.tree_.node_count), "test_acc_closed_loop": round(100 * accuracy_score(yte, closed_loop_fast(export_arrays(t3), Xte, cte)), 2)}
R["tree_d3"]["rules"] = export_text(t3, feature_names=FEATS, decimals=1)
fig, axs = plt.subplots(1, 2, figsize=(10, 3.8))
for ax, (xl, yl) in zip(axs, (((0, 45), (47.8, amb + 0.05)), ((19.5, 23.5), (48.06, 48.17)))):
    for pn, pc, ls in (("dự báo AI", "C0", "-"), ("biết trước", "C3", ":"), ("Persistence", "C1", "--")):
        xy = np.array(G["R"]["pareto"]["lý tưởng"][pn])
        ax.plot(xy[:, 0], xy[:, 1], ls, color=pc, lw=1, label=f"tối ưu, {pn}")
    for (n, m), c, mk in zip(R["policies"].items(), ("C1", "C7", "C1", "C0", "C3", "C2"), ("o", "s", "^", "D", "*", "P")):
        ax.scatter(m["energy_pct_of_max"], m["local_pm25_mean_precise"], color=c, marker=mk, s=55, zorder=3, label=n)
    ax.set_xlim(*xl)
    ax.set_ylim(*yl)
    ax.set_xlabel("Năng lượng (% của luôn chạy tối đa)")
axs[0].set_ylabel("PM2.5 cục bộ trung bình (µg/m³)")
axs[0].set_title(f"Màng lý tưởng, α = 0,05 — cây sâu {DEPTH}, {clf.tree_.node_count} nút", fontsize=9)
axs[1].set_title("Phóng to quanh điện năng của bộ ngưỡng (đường Pareto làm tròn 0,01)", fontsize=9)
axs[0].legend(fontsize=6.5)
fig.savefig(os.path.join(HERE, "figs", f"g4_edge_pareto{SUF}.png"))
plt.close(fig)

with open(os.path.join(HERE, f"g4_edge_distill{SUF}_results.json"), "w") as fh:
    json.dump(R, fh, ensure_ascii=False, indent=1)
if "--header" in sys.argv:
    path = sys.argv[sys.argv.index("--header") + 1]
    with open(path, "w") as fh:
        fh.write(header_c(A, f"sâu {DEPTH}, {clf.tree_.node_count} nút, λ* = {LAM:.3f}, màng {FILT}, α = {ALPHA}"))
    print("header ->", path)
    if "--selftest" in sys.argv:  # biên dịch header bằng g++ và so với sklearn trên tập kiểm tra + mẫu ngẫu nhiên
        import subprocess, tempfile
        X = np.r_[Xte, Xr]
        with tempfile.TemporaryDirectory() as td:
            np.savetxt(os.path.join(td, "x.txt"), np.c_[X, clf.predict(X)], fmt="%.9g")
            with open(os.path.join(td, "t.cpp"), "w") as fh:
                fh.write('#include <cstdio>\n#include "%s"\nint main(){float x[6],y;int bad=0,n=0;'
                         'while(scanf("%%f %%f %%f %%f %%f %%f %%f",x,x+1,x+2,x+3,x+4,x+5,&y)==7){n++;if(edgePredict(x)!=(int)y)bad++;}'
                         'printf("%%d %%d\\n",n,bad);return bad!=0;}' % os.path.abspath(path))
            subprocess.run(["g++", "-std=c++17", "-Wall", "-Werror", "-o", os.path.join(td, "t"), os.path.join(td, "t.cpp")], check=True)
            r = subprocess.run([os.path.join(td, "t")], stdin=open(os.path.join(td, "x.txt")), capture_output=True, text=True)
            assert r.returncode == 0, "header C khác sklearn: " + r.stdout
            print("selftest C OK (mẫu, sai):", r.stdout.strip())
print(json.dumps({k: R[k] for k in ("depth", "nodes", "feature_importance", "edge_vs_ai_pareto")}, ensure_ascii=False, indent=1))
print(json.dumps({k: v for k, v in R["S_E"].items() if k != "curves"}, ensure_ascii=False, indent=1))
for n, m in R["policies"].items():
    print(f"{n:26s} E={m['energy_pct_of_max']:5.1f}%  PM={m['local_pm25_mean_precise']:.4f}  ≥50: {m['hours_local_ge50_pct']}%  đổi/ngày {m['switches_per_day']}")
