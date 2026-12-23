"""G12 – Quét siêu tham số XGBoost dự báo PM2.5 một giờ: 4 độ sâu × 3 tốc độ học × 3 min_child_weight = 36 cấu hình.

Dữ liệu, đặc trưng, cách chia, thang log và dừng sớm như d3_baseline.py. Chọn theo RMSE (µg/m³) trên tập KIỂM ĐỊNH.
Tập kiểm tra chỉ chấm cho cấu hình được chọn (và cấu hình đang dùng để đối chiếu), sau khi đã chọn xong.
Dao động do ngẫu nhiên: cấu hình đang dùng chạy thêm 5 hạt giống, chỉ xem tập kiểm định.
Không ghi đè mô hình hay kết quả của d3_baseline.py.

Chạy: .venv/bin/python analysis/g12_xgb_sweep.py  → analysis/sweep_xgb/results.json
"""
import itertools
import json
import os

import numpy as np
import xgboost as xgb

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "sweep_xgb")
DEPTH, LR, MCW = (3, 4, 6, 8), (0.01, 0.03, 0.1), (1, 5, 20)
CURRENT = (6, 0.03, 5)

# Chỉ chạy phần dựng dữ liệu của D3, dừng trước đoạn huấn luyện và ghi tệp (như g11)
path = os.path.join(HERE, "d3_baseline.py")
src, sep, _ = open(path).read().partition("# ---------- XGBoost: so")
assert sep, "không tìm thấy mốc tách trong d3_baseline.py"
D = {"__file__": path}
exec(src, D)
tr, va, te, FEATS, metrics = D["tr"], D["va"], D["te"], D["FEATS"], D["metrics"]


def fit(cfg, seed=42):
    d, lr, mcw = cfg
    m = xgb.XGBRegressor(n_estimators=10000, learning_rate=lr, max_depth=d, subsample=0.8, colsample_bytree=0.8,
                         min_child_weight=mcw, reg_lambda=1.0, early_stopping_rounds=100, random_state=seed,
                         n_jobs=-1, eval_metric="rmse")
    m.fit(tr[FEATS], np.log1p(tr.y), eval_set=[(va[FEATS], np.log1p(va.y))], verbose=False)
    assert m.best_iteration < 9900, "chạm trần số cây"
    return m


def pred(m, df):
    return np.expm1(m.predict(df[FEATS]))


def rmse(y, p):
    return float(np.sqrt(np.mean((y - p) ** 2)))


def boot(df, pa, pb, n=2000):
    """KTC 95 % của RMSE(a) − RMSE(b), lấy mẫu lại theo ngày; dương = b tốt hơn."""
    day, inv = np.unique(df.index.floor("D"), return_inverse=True)
    y = df.y.values
    s = np.c_[np.bincount(inv, (y - pa) ** 2), np.bincount(inv, (y - pb) ** 2), np.bincount(inv)]
    rng = np.random.default_rng(42)
    t = np.array([s[rng.integers(0, len(day), len(day))].sum(0) for _ in range(n)])
    return [round(float(v), 3) for v in np.percentile(np.sqrt(t[:, 0] / t[:, 2]) - np.sqrt(t[:, 1] / t[:, 2]), (2.5, 97.5))]


rows, models = [], {}
for cfg in itertools.product(DEPTH, LR, MCW):
    m = models[cfg] = fit(cfg)
    rows.append({"max_depth": cfg[0], "learning_rate": cfg[1], "min_child_weight": cfg[2], "trees": m.best_iteration + 1,
                 "train_RMSE": round(rmse(tr.y.values, pred(m, tr)), 3), "val_RMSE": round(rmse(va.y.values, pred(m, va)), 3)})
    print(rows[-1], flush=True)
assert abs(next(r for r in rows if (r["max_depth"], r["learning_rate"], r["min_child_weight"]) == CURRENT)["val_RMSE"] - 12.32) < 0.01, "không tái lập được D3"
rows.sort(key=lambda r: r["val_RMSE"])
best = (rows[0]["max_depth"], rows[0]["learning_rate"], rows[0]["min_child_weight"])
seeds = [round(rmse(va.y.values, pred(fit(CURRENT, s), va)), 3) for s in range(5)]
pc, pb = {k: pred(models[CURRENT], d) for k, d in (("val", va), ("test", te))}, {k: pred(models[best], d) for k, d in (("val", va), ("test", te))}
v = [r["val_RMSE"] for r in rows]
R = {"n_configs": len(rows), "rows_sorted_by_val": rows, "val_RMSE_range": [min(v), max(v)], "current": CURRENT, "current_rank": 1 + [(r["max_depth"], r["learning_rate"], r["min_child_weight"]) for r in rows].index(CURRENT),
     "current_seed_val_RMSE": seeds, "best": best,
     "mean_val_RMSE_by": {n: {str(x): round(float(np.mean([r["val_RMSE"] for r in rows if r[n] == x])), 3) for x in xs}
                          for n, xs in (("max_depth", DEPTH), ("learning_rate", LR), ("min_child_weight", MCW))},
     "val_gain_ci95": boot(va, pc["val"], pb["val"]),
     "test": {"Persistence": metrics(te.y, te.pm_lag0), "current": metrics(te.y, pc["test"]), "best": metrics(te.y, pb["test"])},
     "test_gain_ci95": boot(te, pc["test"], pb["test"])}
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "results.json"), "w") as fh:
    json.dump(R, fh, ensure_ascii=False, indent=1)
print(json.dumps({k: x for k, x in R.items() if k != "rows_sorted_by_val"}, ensure_ascii=False, indent=1))
