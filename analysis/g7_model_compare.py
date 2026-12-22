"""G7 – So sánh mô hình học máy cho bài toán "dự đoán mức quạt tối ưu" (đề cương decuong02, mục 3.1.2 / 3.3).

Chạy: .venv/bin/python analysis/g7_model_compare.py [--selftest]
Ra: analysis/g7_model_compare_results.json

Cùng tập dữ liệu và nhãn với cây đang nạp (g4_edge_distill.py --teacher-e1): đặc trưng tại chỗ
[pm, ΔPM 1 h, RH, T, giờ, mức hiện tại], nhãn = mức quạt của bộ tối ưu (λ*, đường η đo E1); chia theo thời gian 70/15/15.
Mô hình: hồi quy tuyến tính (làm tròn về mức gần nhất), cây CART sâu 5 (cấu hình đang nạp), Random Forest, MLP, XGBoost.
Chỉ số trên tập kiểm tra (vòng kín: "mức hiện tại" là đầu ra của chính mô hình): đúng mức, MAE/RMSE theo % dải điều khiển
(0–95 %), R²; kích thước ước tính khi xuất sang C (float32) và số phép toán mỗi lần suy luận.
Lưu ý: chạy g2_control_sim.py bên trong (ghi lại g2_control_results.json, tất định — như g4).
"""
import contextlib
import io
import json
import os
import runpy
import sys
import time

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import accuracy_score, r2_score
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

HERE = os.path.dirname(os.path.abspath(__file__))
LEVELS = np.array([0., 20., 40., 60., 80., 95.])
SPAN = 95.0  # dải điều khiển, % PWM
DEFAULT_LVL = 20.0


def snap(v):
    """Giá trị liên tục → mức hợp lệ gần nhất."""
    return LEVELS[np.abs(np.asarray(v, float)[:, None] - LEVELS).argmin(1)]


def metrics(y, p):
    e = (np.asarray(p, float) - y) / SPAN * 100
    return {"acc_pct": round(100 * accuracy_score(y, p), 2), "mae_pct_range": round(float(np.mean(np.abs(e))), 3),
            "rmse_pct_range": round(float(np.sqrt(np.mean(e ** 2))), 3), "r2": round(float(r2_score(y, p)), 4),
            "within_one_level_pct": round(100 * float(np.mean(np.abs(np.searchsorted(LEVELS, p) - np.searchsorted(LEVELS, y)) <= 1)), 2)}


if "--selftest" in sys.argv:
    assert snap([-5, 9, 11, 70, 200]).tolist() == [0, 0, 20, 60, 95]
    y = np.array([0., 20, 40, 95])
    m = metrics(y, y)
    assert m["acc_pct"] == 100 and m["mae_pct_range"] == 0 and m["r2"] == 1
    assert metrics(y, np.array([20., 20, 40, 95]))["mae_pct_range"] == round(20 / 95 * 100 / 4, 3)
    print("selftest OK")
    sys.exit(0)

with contextlib.redirect_stdout(io.StringIO()):
    G = runpy.run_path(os.path.join(HERE, "g2_control_sim.py"))
D3, LAM, optimal = G["D3"], G["LAM"], G["optimal"]
assert np.array_equal(G["LEVELS"], LEVELS)
FILT = "đo E1"


def dataset(df):  # giống g4_edge_distill.dataset
    y = optimal(D3["pred"](df[D3["FEATS"]]), LAM, FILT)
    c = np.r_[False, np.diff(df.index.values).astype("timedelta64[h]").astype(int) == 1]
    prev = np.where(c, np.r_[DEFAULT_LVL, y[:-1]], DEFAULT_LVL)
    X = np.c_[df.pm_lag0.values, df.pm_d1.values, df.rh.values, df.temp.values, df.index.hour.values, prev]
    return X.astype(np.float32), y, c


Xtr, ytr, _ = dataset(D3["tr"])
Xte, yte, cte = dataset(D3["te"])


def closed_loop(predict1, X, c):
    X, out, lvl = X.copy(), np.empty(len(X)), DEFAULT_LVL
    for i in range(len(X)):
        X[i, 5] = lvl if c[i] else DEFAULT_LVL
        lvl = out[i] = predict1(X[i:i + 1])
    return out


def tree_nodes(est):
    return int(est.tree_.node_count)


lr = LinearRegression().fit(Xtr, ytr)
logit = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(Xtr, ytr)
# Luật đơn giản nhất có ý nghĩa: ngưỡng trên riêng PM2.5 (cây sâu 1 hoặc 2 chỉ dùng cột pm), không xét mức hiện tại
th1 = DecisionTreeClassifier(max_depth=1, random_state=0).fit(Xtr[:, :1], ytr)
th2 = DecisionTreeClassifier(max_depth=2, min_samples_leaf=20, random_state=0).fit(Xtr[:, :1], ytr)
THRESH = {"1": [round(float(t), 2) for t in th1.tree_.threshold if t != -2],
          "2": sorted(round(float(t), 2) for t in th2.tree_.threshold if t != -2)}
cart = DecisionTreeClassifier(max_depth=5, min_samples_leaf=20, random_state=0).fit(Xtr, ytr)
rf = RandomForestClassifier(n_estimators=30, max_depth=8, min_samples_leaf=20, random_state=0, n_jobs=-1).fit(Xtr, ytr)
mlp = make_pipeline(StandardScaler(), MLPClassifier((16, 16), max_iter=600, random_state=0)).fit(Xtr, ytr)
enc = {v: i for i, v in enumerate(LEVELS)}
xg = XGBClassifier(n_estimators=60, max_depth=3, learning_rate=0.2, random_state=0).fit(Xtr, np.vectorize(enc.get)(ytr))
xg_nodes = sum(t.count("\n") for t in xg.get_booster().get_dump())  # mỗi dòng của dump là một nút

vals, cnts = np.unique(ytr, return_counts=True)
MAJ = float(vals[cnts.argmax()])  # mốc thấp nhất: luôn chọn mức phổ biến nhất của tập huấn luyện
M = {
    "Luôn chọn mức phổ biến nhất": (lambda x: np.full(len(x), MAJ), {"params": 1, "c_bytes_est": 1, "ops_per_inference": "0"}),
    "Một ngưỡng PM2.5": (lambda x: th1.predict(x[:, :1]), {"thresholds": THRESH["1"], "c_bytes_est": 4, "ops_per_inference": "1 phép so sánh"}),
    "Hai ngưỡng PM2.5 (cây sâu 2 chỉ dùng PM2.5)": (lambda x: th2.predict(x[:, :1]), {"thresholds": THRESH["2"], "c_bytes_est": tree_nodes(th2) * 10,
                                                                                  "ops_per_inference": "≤ 2 phép so sánh"}),
    "Hồi quy logistic": (logit.predict, {"params": int(logit[-1].coef_.size + logit[-1].intercept_.size),
                                         "c_bytes_est": int(logit[-1].coef_.size + logit[-1].intercept_.size + 12) * 4,
                                         "ops_per_inference": "K×6 nhân-cộng + chuẩn hóa + argmax"}),
    "Hồi quy tuyến tính (làm tròn)": (lambda x: snap(lr.predict(x)), {"params": 7, "c_bytes_est": 7 * 4, "ops_per_inference": "6 nhân-cộng + làm tròn"}),
    "Cây CART sâu 5 (đang nạp)": (cart.predict, {"nodes": tree_nodes(cart), "c_bytes_est": tree_nodes(cart) * 10, "ops_per_inference": "≤ 5 phép so sánh"}),
    "Random Forest (30 cây, sâu ≤ 8)": (rf.predict, {"nodes": sum(tree_nodes(e) for e in rf.estimators_),
                                                    "c_bytes_est": sum(tree_nodes(e) for e in rf.estimators_) * 10, "ops_per_inference": "≤ 30×8 so sánh + bỏ phiếu"}),
    "MLP 6-16-16-6": (mlp.predict, {"params": int(sum(w.size for w in mlp[-1].coefs_) + sum(b.size for b in mlp[-1].intercepts_)),
                                    "ops_per_inference": "≈ 448 nhân-cộng + ReLU + chuẩn hóa"}),
    "XGBoost (60 vòng × 6 lớp, sâu 3)": (lambda x: LEVELS[xg.predict(x)], {"nodes": xg_nodes, "c_bytes_est": xg_nodes * 10,
                                                                            "ops_per_inference": "360 cây × ≤ 3 so sánh + softmax"}),
}
M["MLP 6-16-16-6"][1]["c_bytes_est"] = M["MLP 6-16-16-6"][1]["params"] * 4 + 12 * 4

R = {"note": "Nhãn = mức của bộ tối ưu (λ*, η đo E1); tập kiểm tra theo thời gian; MAE/RMSE theo % dải 0–95 % PWM",
     "n_train": len(ytr), "n_test": len(yte), "label_share_test_pct": {int(v): round(100 * float(np.mean(yte == v)), 1) for v in LEVELS},
     "models": {}}
for name, (pred, size) in M.items():
    t0 = time.perf_counter()
    cl = closed_loop(lambda x: pred(x)[0], Xte, cte)
    R["models"][name] = {"teacher_forced": metrics(yte, pred(Xte)), "closed_loop": metrics(yte, cl), **size,
                         "closed_loop_runtime_s_python": round(time.perf_counter() - t0, 1)}
    print(f"{name:34s} vòng kín {R['models'][name]['closed_loop']}  ~{size.get('c_bytes_est')} B")
R["models"]["Cây CART sâu 5 (đang nạp)"]["measured_on_esp32s3"] = {"inference_us": 1.31, "tree_bytes": 610}
with open(os.path.join(HERE, "g7_model_compare_results.json"), "w") as fh:
    json.dump(R, fh, ensure_ascii=False, indent=1)
