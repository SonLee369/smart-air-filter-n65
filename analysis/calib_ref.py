"""Hiệu chuẩn PM2.5 của nút (PMS5003) theo trạm quan trắc chuẩn gần nhất (so sánh từ xa, không đặt cạnh).

Trạm: Công viên Nhân Chính – Khuất Duy Tiến (moitruongthudo.vn, site 48, số liệu 5 phút, API công khai giữ ~30 ngày),
cách nút ở Văn Quán ~2,5 km. Nút: log 1 Hz của server/log_serial.py (data/node_*.csv) + bản tin LoRa trong data/cotloc.db.

Các bước: trung vị 5 phút của nút (bỏ gai khói/đốt cục bộ: > 3 lần trung vị trượt 30 phút) → ghép với trạm (chọn độ
lệch thời gian có tương quan cao nhất trong ±10 phút) → 3 mô hình: ref = k·PMS; ref = a·PMS + b; ref = a·PMS + b·RH + c
→ kiểm định chéo bỏ-một-đợt (đợt = khối liên tục, cách nhau > 1 giờ) → analysis/calib_ref_results.json.

Chạy: .venv/bin/python analysis/calib_ref.py [--fetch]   (--fetch tải lại số liệu trạm; --selftest để tự kiểm tra)
Giới hạn: hai vị trí khác nhau (ngõ có nguồn cục bộ vs công viên), RH của DHT11 (±5 %), ít điểm → hệ số chỉ là sơ bộ.
"""
import glob, io, json, sqlite3, subprocess, sys, time
import numpy as np
import pandas as pd

SITE = 48
REF_GLOB = f"data/ref/moitruongthudo_site{SITE}_*.json"
SINCE = "2026-12-05"  # nút ra ban công từ 05/12; trước đó ở bàn thử trong nhà, không so được với trạm ngoài trời
# Các khoảng nút ở trong nhà (bụi trong nhà ≠ ngoài trời → không so với trạm). None = đến nay. Thêm khoảng mới khi chuyển chỗ.
INDOOR = [("2026-12-06 04:45", None)]  # 06/12: chuyển vào nhà (RH 89 → 66 %, nhiệt 26,7 → 33 °C)


def fetch():
    out = f"data/ref/moitruongthudo_site{SITE}_{time.strftime('%Y%m%d_%H%M')}.json"
    subprocess.run(["curl", "-s", "-m", "30", "-A", "Mozilla/5.0", "-o", out,
                    f"https://moitruongthudo.vn/public/dailystat/{SITE}"], check=True)
    return out


def load_ref(key="PM2.5"):
    r = pd.DataFrame(json.load(open(sorted(glob.glob(REF_GLOB))[-1]))[key])
    return pd.Series(pd.to_numeric(r.value, errors="coerce").values, index=pd.to_datetime(r.time), name="ref").dropna()


def load_node():
    parts = []
    for f in sorted(glob.glob("data/node_*.csv")):
        lines = open(f).read().splitlines()
        d = pd.read_csv(io.StringIO("\n".join(l for l in lines if not l.startswith("#")))).apply(pd.to_numeric, errors="coerce")
        parts.append(pd.DataFrame({"t": d.pc_unix, "pm1": d.pm1, "pm25": d.pm25, "pm10": d.pm10, "pm25_out": d.pm25_out, "rh": d.rh, "pwm": d.pwm}))
    db = pd.read_sql("select recv as t, pm1, pm25, pm10, pm25_out, rh, pwm from telemetry where node=1", sqlite3.connect("data/cotloc.db"))
    n = pd.concat(parts + [db]).dropna(subset=["pm25"])
    n.index = pd.to_datetime(n.t, unit="s") + pd.Timedelta(hours=7)  # giờ Việt Nam, như trạm
    n = n.sort_index().loc[SINCE:, ["pm1", "pm25", "pm10", "pm25_out", "rh", "pwm"]]
    for a, b in INDOOR:
        n = n[~((n.index >= a) & ((b is None) | (n.index < (b or a))))]
    return n


def five_min(n):
    m = n.resample("5min").median().dropna(subset=["pm25"])
    roll = m.pm25.rolling("30min", min_periods=1).median()
    return m[m.pm25 <= 3 * roll]  # bỏ khoảng có gai cục bộ


def fits(d):
    """Trả về hàm dự báo cho 3 mô hình, khớp trên d (cột pm25, rh, ref)."""
    k = float(np.dot(d.pm25, d.ref) / np.dot(d.pm25, d.pm25))
    a, b = np.polyfit(d.pm25, d.ref, 1)
    c = np.linalg.lstsq(np.c_[d.pm25, d.rh, np.ones(len(d))], d.ref, rcond=None)[0]
    return {
        "ratio": (lambda x: k * x.pm25, {"k": round(k, 4)}),
        "linear": (lambda x: a * x.pm25 + b, {"a": round(a, 4), "b": round(b, 2)}),
        "linear_rh": (lambda x: c[0] * x.pm25 + c[1] * x.rh + c[2], {"a": round(c[0], 4), "b_rh": round(c[1], 4), "c": round(c[2], 2)}),
    }


def score(y, p):
    e = p - y
    return {"rmse": round(float(np.sqrt((e ** 2).mean())), 2), "mbe": round(float(e.mean()), 2),
            "r2": round(float(1 - (e ** 2).sum() / ((y - y.mean()) ** 2).sum()), 3)}


def analyse():
    ref, m = load_ref(), five_min(load_node())
    lags = {}
    for lag in (-10, -5, 0, 5, 10):
        j = m.join(ref.shift(freq=f"{lag}min"), how="inner").dropna()
        lags[lag] = (round(float(j.pm25.corr(j.ref)), 3), len(j))
    best = max(lags, key=lambda k: lags[k][0])
    d = m.join(ref.shift(freq=f"{best}min"), how="inner").dropna()
    d["session"] = (d.index.to_series().diff() > pd.Timedelta("1h")).cumsum()
    R = {"n_5min": len(d), "sessions": int(d.session.nunique()), "period": [str(d.index.min()), str(d.index.max())],
         "lag_corr": {str(k): v for k, v in lags.items()}, "lag_min_used": best,
         "node_mean": round(float(d.pm25.mean()), 1), "ref_mean": round(float(d.ref.mean()), 1),
         "rh_mean": round(float(d.rh.mean()), 1), "ref_range": [round(float(d.ref.min()), 1), round(float(d.ref.max()), 1)],
         "node_range": [round(float(d.pm25.min()), 1), round(float(d.pm25.max()), 1)], "ratio_node_ref_median": round(float((d.pm25 / d.ref).median()), 2),
         "raw": score(d.ref, d.pm25), "models": {}}
    for name, (f, coef) in fits(d).items():
        cv = pd.Series(np.nan, index=d.index)
        if d.session.nunique() > 1:  # bỏ-một-đợt: khớp trên các đợt khác, dự báo đợt bị bỏ
            for s in d.session.unique():
                tr, te = d[d.session != s], d[d.session == s]
                if len(tr) >= 5: cv[te.index] = fits(tr)[name][0](te)
        ok = cv.notna()
        R["models"][name] = {"coef": coef, "fit": score(d.ref, f(d)),
                             "cv_leave_session_out": score(d.ref[ok], cv[ok]) if ok.sum() >= 5 else None}
    R["channels"] = channels(m)
    return R, d


def channels(m):
    """Hệ số tỉ lệ k (ref = k·kênh) cho các kênh khác. Trạm không đo PM1 → PM1 và BGSY210 (sau lọc) so với PM2.5 của trạm:
    chỉ là con số tham khảo cho lựa chọn của nhóm (PM1 dùng chung k của PM2.5; BGSY áp tạm), không phải hiệu chuẩn."""
    out = {}
    for col, key in (("pm10", "PM10"), ("pm1", "PM2.5"), ("pm25_out", "PM2.5")):
        ref, best = load_ref(key), None
        for lag in (-10, -5, 0, 5, 10):
            j = m[[col]].join(ref.shift(freq=f"{lag}min"), how="inner").dropna()
            r = float(j[col].corr(j.ref))
            if best is None or r > best[0]: best = (r, lag, j)
        r, lag, j = best
        k = float(np.dot(j[col], j.ref) / np.dot(j[col], j[col]))
        e = k * j[col] - j.ref
        out[col] = {"ref": key, "n": len(j), "lag_min": lag, "r": round(r, 2), "k": round(k, 3),
                    "rmse": round(float(np.sqrt((e ** 2).mean())), 1), "mbe": round(float(e.mean()), 1),
                    "node_mean": round(float(j[col].mean()), 1), "ref_mean": round(float(j.ref.mean()), 1)}
    return out


def selftest():
    rng = np.random.default_rng(0)
    idx = pd.date_range("2026-12-01", periods=60, freq="5min")
    d = pd.DataFrame({"pm25": rng.uniform(30, 120, 60), "rh": rng.uniform(60, 95, 60)}, index=idx)
    d["ref"] = 0.3 * d.pm25 - 0.2 * d.rh + 30 + rng.normal(0, 0.3, 60)
    c = fits(d)["linear_rh"][1]
    assert abs(c["a"] - 0.3) < 0.02 and abs(c["b_rh"] + 0.2) < 0.03, c
    assert score(d.ref, fits(d)["linear_rh"][0](d))["r2"] > 0.95
    print("selftest OK")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest(); sys.exit()
    if "--fetch" in sys.argv:
        print("tải", fetch())
    R, d = analyse()
    print(json.dumps(R, ensure_ascii=False, indent=1))
    json.dump(R, open("analysis/calib_ref_results.json", "w"), ensure_ascii=False, indent=1)
    d.round(2).to_csv("analysis/calib_ref_pairs.csv")
