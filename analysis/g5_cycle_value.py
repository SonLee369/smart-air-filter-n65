"""G5 – Giá trị tối đa của dự báo theo chu kỳ quyết định (số liệu 5 phút trạm Công viên Nhân Chính).

Câu hỏi: dự báo chỉ có ích vì quyết định được giữ trong cả chu kỳ Δ. Nếu chu kỳ ngắn lại, nồng độ hiện tại
đã gần nồng độ của chu kỳ tới, nên phần lợi ích mà BẤT KỲ dự báo nào có thể thêm cũng nhỏ đi.
Cách đo: cùng bộ tối ưu một bước của g2 (màng lý tưởng, α = 0,05, λ* lấy từ g2_control_results.json), mỗi Δ chọn
mức quạt cho (t, t+Δ] từ hai nguồn: Persistence = giá trị 5 phút tại t; biết trước = trung bình thật của (t, t+Δ].
Khoảng cách J(Persistence) − J(biết trước) là chặn trên của lợi ích mà một dự báo hoàn hảo đem lại.

Chạy: .venv/bin/python analysis/g5_cycle_value.py [--selftest]
Ra: analysis/g5_cycle_value_results.json
"""
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
G2 = json.load(open(os.path.join(HERE, "g2_control_results.json")))
LAM, ALPHA = G2["optimal"]["lambda_star"], G2["alpha_main"]
LEVELS = np.array(G2["optimal"]["levels"])
DUTY = np.array([0, 15, 19, 37, 75, 90, 95])  # trùng g2_control_sim.py (bậc PCNT 06/12/2026)
RPM = np.array([0, 0, 470, 880, 1690, 1980, 1980])
R_LV = np.interp(LEVELS * 0.95, DUTY, RPM) / 1980.0  # CADR tương đối, màng lý tưởng
E_LV = R_LV ** 3
CYCLES = (5, 15, 30, 60)


def load():
    s = []
    for f in sorted(glob.glob(os.path.join(ROOT, "data/ref/moitruongthudo_site48_*.json"))):
        r = pd.DataFrame(json.load(open(f))["PM2.5"])
        s.append(pd.Series(pd.to_numeric(r.value, errors="coerce").values, index=pd.to_datetime(r.time)))
    s = pd.concat(s)
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s.asfreq("5min")


def choose(drive):
    return np.argmin(np.asarray(drive)[:, None] * (1 - ALPHA * R_LV)[None, :] + LAM * E_LV[None, :], axis=1)


def run(s, dmin):
    k = dmin // 5
    v = s.values
    n = (len(v) - 1) // k
    now = v[0:n * k:k]
    blocks = np.array([v[i * k + 1:(i + 1) * k + 1] for i in range(n)])  # (t, t+Δ]: các giá trị đo SAU thời điểm quyết định
    ok = ~np.isnan(now) & ~np.isnan(blocks).any(axis=1)
    now, blocks = now[ok], blocks[ok]
    fut = blocks.mean(axis=1)
    out = {"n_decisions": int(ok.sum())}
    for name, drv in (("Persistence", now), ("biết trước", fut)):
        lv = choose(drv)
        pm = float(np.mean(fut * (1 - ALPHA * R_LV[lv])))
        e = float(np.mean(E_LV[lv]))
        out[name] = {"local_pm": round(pm, 4), "energy_pct": round(100 * e, 2), "J": round(pm + LAM * e, 4)}
    out["J_gap"] = round(out["Persistence"]["J"] - out["biết trước"]["J"], 4)
    out["mae_now_vs_next"] = round(float(np.mean(np.abs(now - fut))), 2)
    return out


def selftest():
    s = pd.Series(30.0, index=pd.date_range("2026-01-01", periods=600, freq="5min"))
    assert all(run(s, d)["J_gap"] == 0 for d in CYCLES), "chuỗi hằng phải cho khoảng cách 0"
    print("selftest OK")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    s = load()
    R = {"source": "moitruongthudo.vn site 48 (Công viên Nhân Chính), PM2.5 5 phút", "period": [str(s.index[0]), str(s.index[-1])],
         "valid_5min": int(s.notna().sum()), "mean_pm25": round(float(s.mean()), 1), "lambda_star": LAM, "alpha": ALPHA,
         "cycles_min": {str(d): run(s, d) for d in CYCLES}}
    with open(os.path.join(HERE, "g5_cycle_value_results.json"), "w") as fh:
        json.dump(R, fh, ensure_ascii=False, indent=1)
    print(json.dumps(R, ensure_ascii=False, indent=1))
