"""Điều khiển quạt bằng PM2.5 cửa hút và dự báo XGBoost 1 h.

Mặc định hybrid dùng mẫu mới nhất, dự báo chỉ nâng tối đa một bậc khi PM2.5 ≥ 25.
Dưới 25 luôn gửi 0 %. Giữ optimal và rule để đối chứng trên dữ liệu ghi sẵn.
Chạy thử bằng .venv/bin/python server/controller.py --once --dry-run
"""
import argparse
import json
import math
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
from app import Store, cal  # noqa: E402

LAT, LON = 21.021939, 105.818806  # trạm dữ liệu huấn luyện (7 Láng Hạ); đổi sang tọa độ cột khi lắp
# Phải trùng include/control.h (test_controller.py kiểm tra)
AUTO_BP = (25, 50, 80, 150)
AUTO_PWM = (0, 40, 40, 40, 95)  # η đo bài E1 (14/12/2026), mức Tốt tắt quạt (15/12/2026); bảng cũ 20/40/60/80/95
AUTO_HYST = 3
HYBRID_PWM = (0, 40, 60, 80, 95)
MAX_RECV_AGE = 120  # hai chu kỳ LoRa 60 s. RTC của nút có thể chậm hơn giờ nhận
POLL_SECONDS = 2
WEATHER_VARS = "temperature_2m,relative_humidity_2m,dew_point_2m,precipitation,surface_pressure,wind_speed_10m,wind_direction_10m,cloud_cover,boundary_layer_height"


# ---- Bộ điều khiển tối ưu (mục 3.4.4): mỗi chu kỳ chọn mức p cực tiểu J(p) = Ĉ·(1 − α·CADR(p)) + λ·E(p) ----
# Tham số lấy từ mô phỏng (analysis/g2_control_results.json): λ* (cùng điện năng với bảng ngưỡng QĐ 1459), α = 0,05,
# hệ số hiệu chỉnh lệch thang log (Duan smearing). η theo mức quạt: bài E1 ngày 14/12/2026. test_controller.py kiểm tra.
_G2 = json.load(open(os.path.join(ROOT, "analysis", "g2_control_results.json")))
LAM, ALPHA, SMEAR = _G2["optimal"]["lambda_star"], _G2["alpha_main"], _G2["smearing"]["factor"]
LEVELS = (0, 20, 40, 60, 80, 95)
_DUTY, _RPM = (0, 15, 19, 37, 75, 90, 95), (0, 0, 470, 880, 1690, 1980, 1980)  # bậc đo PCNT 06/12/2026, như g2
ETA_E1 = {20: 0.654, 40: 0.707, 60: 0.427, 80: 0.355, 95: 0.372}
MAX_CLEAN_PM = 150  # từ mức Rất xấu chạy 95 % (chế độ làm sạch tối đa, như firmware MAX_CLEAN_PM)


def _interp(x, xs, ys):
    for i in range(1, len(xs)):
        if x <= xs[i]:
            return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1])
    return ys[-1]


def cost(c_hat):
    """J(p) cho từng mức; CADR tương đối so với màng η = 1 ở tốc độ tối đa, E(p) = (n/n_max)³."""
    out = {}
    for p in LEVELS:
        r = _interp(p * 0.95, _DUTY, _RPM) / _RPM[-1]
        out[p] = c_hat * (1 - ALPHA * r * ETA_E1.get(p, 0.0)) + LAM * r ** 3
    return out


def optimal_pwm(c_hat, prev=None):
    """Mức tối ưu, có vùng trễ ±AUTO_HYST như bảng ngưỡng và chế độ làm sạch tối đa từ MAX_CLEAN_PM."""
    best = lambda c: min(LEVELS, key=lambda p: cost(c)[p])
    if c_hat + (AUTO_HYST if prev == 95 else -AUTO_HYST) >= MAX_CLEAN_PM:
        return 95
    # Mức Tốt (< AUTO_BP[0]) tắt quạt, trễ ±AUTO_HYST như firmware goodOff (control.h)
    if c_hat + (0 if prev is None else -AUTO_HYST if prev == 0 else AUTO_HYST) < AUTO_BP[0]:
        return 0
    up, dn = best(c_hat - AUTO_HYST), best(c_hat + AUTO_HYST)
    if prev is None or prev == 95:
        return best(c_hat)
    return up if up > prev else dn if dn < prev else prev


def pm_band(pm):
    i = 0
    while i < 4 and pm >= AUTO_BP[i]:
        i += 1
    return i


def auto_band(prev, pm):
    up, dn = pm_band(pm - AUTO_HYST), pm_band(pm + AUTO_HYST)
    return up if up > prev else dn if dn < prev else prev


def ffill(hourly, limit=3):
    """hourly[0] = giờ hiện tại, hourly[k] = k giờ trước. Điền tiến như pandas ffill(limit=3): lấy giá trị gần nhất ở quá khứ."""
    out = []
    for k in range(len(hourly)):
        v = next((hourly[j] for j in range(k, min(k + limit + 1, len(hourly))) if hourly[j] is not None), None)
        out.append(v)
    return out


def build_features(hourly_pm25, weather, t_hour):
    """hourly_pm25: [c(t), c(t-1), …, c(t-26)]; weather: dict biến tại giờ t + 'rain3'; t_hour: datetime đầu giờ t (giờ VN)."""
    x = ffill(hourly_pm25)
    nan = float("nan")
    g = lambda k: x[k] if k < len(x) and x[k] is not None else nan
    last6 = [v for v in x[:6] if v is not None]
    tt = t_hour + timedelta(hours=1)
    f = {
        "pm_lag0": g(0), "pm_lag1": g(1), "pm_lag2": g(2), "pm_lag23": g(23),
        "pm_mean6": sum(last6) / len(last6) if len(last6) >= 4 else nan,
        "pm_d1": g(0) - g(1),
        "hour_sin": math.sin(2 * math.pi * tt.hour / 24), "hour_cos": math.cos(2 * math.pi * tt.hour / 24),
        "mon_sin": math.sin(2 * math.pi * (tt.month - 1) / 12), "mon_cos": math.cos(2 * math.pi * (tt.month - 1) / 12),
    }
    for k in ("temp", "rh", "dew", "pres", "wind", "cloud", "blh", "rain3"):
        f[k] = weather.get(k, nan)
    wd = weather.get("wdir", nan)
    f["wdir_sin"], f["wdir_cos"] = math.sin(math.radians(wd)), math.cos(math.radians(wd))
    return f


def fetch_weather(t_hour):
    """Thời tiết giờ t (giờ VN) từ Open-Meteo; lỗi mạng → {} (đặc trưng thời tiết = NaN, XGBoost vẫn dự báo được)."""
    url = (f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}&hourly={WEATHER_VARS}"
           f"&past_hours=3&forecast_hours=1&timezone=Asia%2FBangkok")
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            h = json.load(r)["hourly"]
    except Exception as e:
        print("  thời tiết: lỗi", e, file=sys.stderr)
        return {}
    key = t_hour.strftime("%Y-%m-%dT%H:00")
    if key not in h["time"]:
        return {}
    i = h["time"].index(key)
    v = lambda name, j=i: h[name][j] if h[name][j] is not None else float("nan")
    rain = [h["precipitation"][j] for j in range(max(0, i - 2), i + 1) if h["precipitation"][j] is not None]
    return {"temp": v("temperature_2m"), "rh": v("relative_humidity_2m"), "dew": v("dew_point_2m"),
            "pres": v("surface_pressure"), "wind": v("wind_speed_10m"), "wdir": v("wind_direction_10m"),
            "cloud": v("cloud_cover"), "blh": v("boundary_layer_height"), "rain3": sum(rain) if rain else float("nan")}


class Forecaster:
    def __init__(self):
        import xgboost as xgb
        meta = json.load(open(os.path.join(ROOT, "analysis", "models", "xgb_h1_meta.json")))
        self.feats, self.log = meta["features"], meta["target"] == "log"
        self.n_trees = meta["best_iteration"] + 1  # dừng sớm: chỉ dùng cây đến vòng tốt nhất, như lúc đánh giá
        self.model = xgb.Booster()
        self.model.load_model(os.path.join(ROOT, "analysis", "models", "xgb_h1.json"))

    def predict(self, f):
        import numpy as np
        import xgboost as xgb
        assert set(f) == set(self.feats), set(f) ^ set(self.feats)
        y = float(self.model.predict(xgb.DMatrix(np.array([[f[k] for k in self.feats]]), feature_names=self.feats),
                                    iteration_range=(0, self.n_trees))[0])
        return math.expm1(y) if self.log else y


def hybrid_band(prev, pm):
    """Tăng ngay khi chạm ngưỡng. Trễ 3 khi giảm, riêng mức Tốt luôn tắt."""
    band = pm_band(pm)
    if band == 0 or prev is None or band >= prev:
        return band
    return min(prev, pm_band(pm + AUTO_HYST))


def hybrid_decision(last, prev, forecast, now):
    if not last or not 0 <= now - last["recv"] <= MAX_RECV_AGE or not -60 <= now - last["ts"] <= 300:
        return {"action": "skip: thiếu bản tin mới"}, None
    raw = last["pm25"]
    if int(last["flags"] or 0) & 3 or raw is None or not math.isfinite(raw) or not 0 <= raw < 65535:
        return {"action": "skip: lỗi quạt hoặc PMS cửa hút"}, None
    pm = cal(raw)
    band = hybrid_band(prev, pm)
    target = band
    # Mức 95 dành cho bụi cao tại chỗ. Dự báo không được bật quạt khi không khí tốt.
    if 0 < band < 3 and forecast is not None and forecast >= AUTO_BP[band]:
        target += 1
    return {"action": "send", "seq": last["seq"], "pm25_latest": round(pm, 1),
            "drive": round(pm, 1), "level": band, "pwm": HYBRID_PWM[target],
            "reason": "good_off" if not band else "forecast_boost" if target > band else "measured"}, band


def predict_hour(store, fc, node, now, weather=None):
    t_hour = datetime.fromtimestamp(now).replace(minute=0, second=0, microsecond=0)
    hourly = [cal(v) for v in store.hourly_means(node, "pm25", now, hours=27)]
    if all(v is None for v in hourly[:3]):
        return {}
    w = fetch_weather(t_hour) if weather is None else weather
    f = build_features(hourly, w, t_hour)
    return {"pm25_forecast_1h": fc.predict(f), "pm25_now": f["pm_lag0"],
            "hours_with_data_24": sum(v is not None for v in hourly[:24]), "weather_ok": bool(w),
            "missing_features": sorted(k for k, v in f.items() if isinstance(v, float) and math.isnan(v))}


def step(store, fc, node, level, now=None, weather=None, policy="hybrid", prediction=None):
    """Một quyết định, không gửi lệnh. Hybrid lưu bậc đo riêng để dự báo không tự nâng liên tiếp."""
    if prediction is None:
        prediction = predict_hour(store, fc, node, now or time.time(), weather)
    # Đọc lại bản tin sau khi lấy thời tiết để tránh gửi lệnh theo mẫu đã cũ.
    last = store.last_received(node) if policy == "hybrid" else None
    now = now or time.time()
    d = {"time": datetime.fromtimestamp(now).isoformat(timespec="seconds"), "node": node,
         "policy": policy, **prediction}
    yhat = prediction.get("pm25_forecast_1h")
    if yhat is not None:
        d["pm25_forecast_1h"] = round(yhat, 1)
        d["pm25_now"] = round(prediction["pm25_now"], 1)
    recent = cal(store.recent_mean(node, "pm25", now, 10))
    d["pm25_10min"] = None if recent is None else round(recent, 1)
    if policy == "hybrid":
        forecast = None if yhat is None else (1 + yhat) * SMEAR - 1
        decision, level = hybrid_decision(last, level, forecast, now)
        d.update(decision)
        d["pm25_forecast_smeared"] = None if forecast is None else round(forecast, 1)
        if last:
            d.update(recv=last["recv"], mode=last["mode"], actual_pwm=last["pwm"])
        return d, level
    if yhat is None:
        d["action"] = "skip: không có PM2.5 trong 3 giờ gần nhất"
        return d, level
    now_pm = prediction["pm25_now"]
    if policy == "optimal":
        yhat_s = (1 + yhat) * SMEAR - 1  # hiệu chỉnh lệch thang log: bộ tối ưu cần kỳ vọng, không phải trung bình hình học
        # Dự báo chỉ được nâng mức (mục 3.5.2): Ĉ = max(giờ hiện tại, 10 phút gần nhất, dự báo đã hiệu chỉnh lệch)
        drive = max(v for v in (now_pm, yhat_s, recent) if v is not None and not math.isnan(v))
        level = optimal_pwm(drive, level)
        pwm, extra = level, {"policy": "optimal", "pm25_forecast_smeared": round(yhat_s, 1),
                             "J": {p: round(j, 3) for p, j in cost(drive).items()}}
    else:
        drive = max(v for v in (now_pm, yhat, recent) if v is not None and not math.isnan(v))
        level = pm_band(drive) if level is None else auto_band(level, drive)
        pwm, extra = AUTO_PWM[level], {"policy": "rule"}
    d.update({"drive": round(drive, 1), **extra, "level": level, "pwm": pwm, "action": "send"})
    return d, level


def send(api, node, pwm):
    req = urllib.request.Request(f"{api}/api/cmd", method="POST", headers={"Content-Type": "application/json"},
                                 data=json.dumps({"node": node, "mode": "remote", "pwm": pwm, "src": "ai"}).encode())  # src: app ghi nhận AI còn chạy
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--node", type=int, default=1)
    ap.add_argument("--interval", type=int, default=300, help="giây; phải < 600 vì nút về auto sau 15 phút không có lệnh")
    ap.add_argument("--api", default="http://127.0.0.1:8080")
    ap.add_argument("--db", default=os.path.join(ROOT, "data", "cotloc.db"))
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--policy", choices=("hybrid", "optimal", "rule"), default="hybrid",
                    help="hybrid: phản ứng theo từng bản tin. optimal và rule dùng cho đối chứng")
    a = ap.parse_args()
    if not 0 < a.interval < 600:
        ap.error("interval phải từ 1 đến 599 giây")
    store, fc, level = Store(a.db), Forecaster(), None
    log = os.path.join(ROOT, "data", "controller.jsonl")
    prediction, next_prediction = {}, 0
    last_recv, last_pwm = None, None
    while True:
        refresh = time.monotonic() >= next_prediction
        if refresh:
            prediction = predict_hour(store, fc, a.node, time.time())
            next_prediction = time.monotonic() + a.interval
        elif a.policy == "hybrid":
            last = store.last_received(a.node)
            if not last or last["recv"] == last_recv:
                time.sleep(POLL_SECONDS)
                continue
        d, level = step(store, fc, a.node, level, policy=a.policy, prediction=prediction)
        if a.policy == "hybrid" and d["action"] == "send":
            # Khi người vận hành chuyển chế độ, chờ chọn lại remote trên dashboard.
            if d["mode"] != 2 and not a.dry_run:
                d["action"] = "skip: chờ chế độ remote"
                last_pwm = level = None
            elif not refresh and d["pwm"] == last_pwm and not (last_pwm == 0 and d["actual_pwm"]):
                d["action"] = "hold"
        last_recv = d.get("recv")
        if d["action"] == "send" and not a.dry_run:
            try:
                send(a.api, a.node, d["pwm"])
                last_pwm = d["pwm"]
            except Exception as e:
                d["action"] = f"send lỗi: {e}"
                last_pwm = None
        elif a.dry_run and d["action"] == "send":
            d["action"] = "dry-run"
        print(json.dumps(d, ensure_ascii=False), flush=True)
        with open(log, "a") as fh:
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")
        if a.once:
            break
        time.sleep(POLL_SECONDS if a.policy == "hybrid" else a.interval)


if __name__ == "__main__":
    main()
