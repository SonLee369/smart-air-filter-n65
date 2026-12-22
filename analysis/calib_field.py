"""Hiệu chuẩn chéo tại hiện trường từ một log của server/log_serial.py (PMS5003 và BGSY210 đặt cạnh nhau, quạt 0%).

Ra: hệ số CAL_A, CAL_B (PM2.5_PMS = A·PM2.5_BG + B, dùng trong firmware để tính η) với khoảng tin cậy 95 %
bằng bootstrap theo khối 5 phút (số liệu 1 Hz tự tương quan mạnh), thống kê RH/nhiệt, LoRa, số lần reset,
và giá trị PM2.5 theo công thức US EPA (Barkjohn et al. 2021, Eq. 10) CHỈ ĐỂ THAM KHẢO.

Chạy: .venv/bin/python analysis/calib_field.py data/node_....csv      (--selftest để tự kiểm tra)
"""
import json, sys
import numpy as np
import pandas as pd


def fit(bg, pms):
    """OLS pms = a·bg + b và tỉ số qua gốc a0 = Σ(pms·bg)/Σ(bg²)."""
    a, b = np.polyfit(bg, pms, 1)
    return a, b, float(np.dot(pms, bg) / np.dot(bg, bg))


def boot(m, n=2000, block=5, seed=0):
    """Bootstrap theo khối `block` phút liên tiếp → khoảng tin cậy 95 % cho (a, b, a0)."""
    rng = np.random.default_rng(seed)
    blocks = [m.iloc[i:i + block] for i in range(0, len(m) - block + 1, block)]
    out = []
    for _ in range(n):
        s = pd.concat([blocks[i] for i in rng.integers(0, len(blocks), len(blocks))])
        out.append(fit(s.bg.values, s.pms.values))
    return np.percentile(np.array(out), [2.5, 97.5], axis=0)


def analyse(path):
    lines = open(path).read().splitlines()
    rows = [l for l in lines if not l.startswith("#")]
    d = pd.read_csv(pd.io.common.StringIO("\n".join(rows))).apply(pd.to_numeric, errors="coerce")  # dòng hỏng (nút in lại tiêu đề khi reset) → NaN
    d["t"] = pd.to_datetime(d.pc_unix, unit="s")
    ok = d.dropna(subset=["pm25", "pm25_out"])
    # trung bình theo phút, chỉ giữ phút có ≥ 45 mẫu
    m = ok.set_index("t").resample("1min").agg({"pm25": ["mean", "count"], "pm25_out": "mean", "rh": "mean", "temp_c": "mean"})
    m.columns = ["pms", "n", "bg", "rh", "temp"]
    m = m[m.n >= 45].dropna(subset=["pms", "bg"])
    if len(m) < 10:
        sys.exit(f"Chỉ có {len(m)} phút đủ số liệu, cần ≥ 10 phút")
    a, b, a0 = fit(m.bg.values, m.pms.values)
    ci = boot(m)
    pred = a * m.bg + b
    r2 = 1 - ((m.pms - pred) ** 2).sum() / ((m.pms - m.pms.mean()) ** 2).sum()
    rmse = float(np.sqrt(((m.pms - pred) ** 2).mean()))

    lora = [l.split(" ", 1)[1].split(",") for l in lines if "#LORA," in l]
    acked = [x for x in lora if x[2] == "1"]
    # US EPA (Barkjohn 2021, Eq. 10): đầu vào phải là cf_1 trung bình 24 h và RH trong vỏ PurpleAir;
    # ở đây dùng PMS "atm" 1 phút + RH của DHT11 ngoài trời → chỉ là con số tham khảo
    epa = 0.524 * m.pms - 0.0862 * m.rh + 5.75
    R = {
        "file": path, "minutes": int(len(m)), "samples_1hz": int(len(ok)), "rows": int(len(d)),
        "pms_pm25": [round(float(m.pms.min()), 1), round(float(m.pms.mean()), 1), round(float(m.pms.max()), 1)],
        "bgsy_pm25": [round(float(m.bg.min()), 1), round(float(m.bg.mean()), 1), round(float(m.bg.max()), 1)],
        "CAL_A": round(float(a), 3), "CAL_B": round(float(b), 2), "CAL_A_ci95": [round(float(x), 3) for x in ci[:, 0]],
        "CAL_B_ci95": [round(float(x), 2) for x in ci[:, 1]],
        "ratio_through_origin": round(a0, 3), "ratio_ci95": [round(float(x), 3) for x in ci[:, 2]],
        "r2": round(float(r2), 3), "rmse": round(rmse, 2),
        "rh": [round(float(m.rh.min()), 0), round(float(m.rh.mean()), 1), round(float(m.rh.max()), 0)],
        "temp": [round(float(m.temp.min()), 1), round(float(m.temp.mean()), 1), round(float(m.temp.max()), 1)],
        "epa_ref_only_mean": round(float(epa.mean()), 1),
        "lora_sent": len(lora), "lora_acked": len(acked),
        "lora_rtt_ms": sorted({int(x[3]) for x in acked}) if acked else [],
        "lora_rssi": [min(float(x[5]) for x in acked), max(float(x[5]) for x in acked)] if acked else [],
        "boots": sum("#BOOT" in l for l in lines),
        "stat_last": next((l.split(" ", 1)[1] for l in reversed(lines) if "#STAT" in l), None),
    }
    return R


def selftest():
    rng = np.random.default_rng(1)
    t = pd.date_range("2026-01-01", periods=60, freq="1min")
    bg = 80 + 20 * np.sin(np.arange(60) / 9) + rng.normal(0, 1, 60)
    m = pd.DataFrame({"bg": bg, "pms": 0.5 * bg + 3 + rng.normal(0, 0.5, 60)}, index=t)
    a, b, _ = fit(m.bg.values, m.pms.values)
    assert abs(a - 0.5) < 0.05 and abs(b - 3) < 4, (a, b)
    lo, hi = boot(m, n=300)
    assert lo[0] < 0.5 < hi[0], (lo, hi)
    print("selftest OK")


if __name__ == "__main__":
    if sys.argv[1] == "--selftest":
        selftest()
    else:
        R = analyse(sys.argv[1])
        print(json.dumps(R, ensure_ascii=False, indent=1))
        json.dump(R, open("analysis/calib_field_results.json", "w"), ensure_ascii=False, indent=1)
