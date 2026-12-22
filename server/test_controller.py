"""Kiểm thử bộ điều khiển dựa trên dự báo. Chạy: .venv/bin/python server/test_controller.py (≈ 10 s, chạy lại D3)."""
import contextlib, io, math, os, re, runpy, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
import controller as C
from app import PM25_K, Store

# 1. Bảng mức quạt phải trùng firmware (include/control.h)
h = open(os.path.join(ROOT, "firmware", "include", "control.h")).read()
nums = lambda name: tuple(float(v) for v in re.search(name + r"\[\d\] = \{([^}]*)\}", h).group(1).split(","))
assert nums("AUTO_BP") == C.AUTO_BP and nums("AUTO_PWM") == C.AUTO_PWM, "lệch control.h"
assert float(re.search(r"AUTO_HYST = ([\d.]+)", h).group(1)) == C.AUTO_HYST
assert C.auto_band(1, 51) == 1 and C.auto_band(1, 53) == 2 and C.auto_band(2, 46) == 1

# 2. Đặc trưng dựng từng dòng phải trùng đặc trưng D3 (pandas) trên dữ liệu thật
with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path(os.path.join(ROOT, "analysis", "d3_baseline.py"))
pm, w, d, FEATS = g["pm"], g["w"], g["d"], g["FEATS"]
rng = np.random.default_rng(0)
checked = 0
for t in rng.choice(d.index[30:], 200, replace=False):
    t = d.index[d.index.get_loc(t)]
    hourly = [None if math.isnan(v) else float(v) for v in pm.reindex([t - np.timedelta64(k, "h") for k in range(27)]).values]
    wx = w.loc[t]
    weather = {"temp": wx.temp, "rh": wx.rh, "dew": wx.dew, "pres": wx.pres, "wind": wx.wind, "wdir": wx.wdir,
               "cloud": wx.cloud, "blh": wx.blh, "rain3": float(w.rain.loc[t - np.timedelta64(2, "h"):t].sum())}
    f = C.build_features(hourly, weather, t.to_pydatetime())
    ref = d.loc[t, FEATS]
    for k in FEATS:
        a, b = f[k], float(ref[k])
        assert (math.isnan(a) and math.isnan(b)) or abs(a - b) < 1e-9, (t, k, a, b)
    checked += 1
assert checked == 200

# 3. Mô hình nạp lại cho đúng dự báo như lúc huấn luyện
fc = C.Forecaster()
te = g["te"].iloc[:50]
direct = g["pred"](te[FEATS])
again = [fc.predict({k: float(te.iloc[i][k]) for k in FEATS}) for i in range(len(te))]
assert np.allclose(direct, again, atol=1e-3), (direct[:3], again[:3])

# 4. Một chu kỳ trên CSDL giả: đủ dữ liệu → gửi; thiếu dữ liệu gần đây → bỏ qua
s = Store(":memory:")
now = 1_800_000_000.0
for k in range(30):
    s.add({"node": 1, "ts": now - k * 3600, "pm25": 70 / PM25_K})  # đã hiệu chỉnh = 70
dd, lvl = C.step(s, fc, 1, None, now=now, weather={}, policy="rule")
assert dd["action"] == "send" and dd["pm25_now"] == 70 and dd["pwm"] == C.AUTO_PWM[lvl] and lvl >= 2, dd
s2 = Store(":memory:"); s2.add({"node": 1, "ts": now - 5 * 3600, "pm25": 70})
assert C.step(s2, fc, 1, None, now=now, weather={}, policy="rule")[0]["action"].startswith("skip")
# 5. Đỉnh ngắn: trung bình giờ thấp nhưng 10 phút gần nhất cao → mức theo 10 phút
s3 = Store(":memory:")
for k in range(30):
    s3.add({"node": 1, "ts": now - k * 3600 - 1800, "pm25": 10 / PM25_K})
for k in range(1, 6):
    s3.add({"node": 1, "ts": now - k * 60, "pm25": 160 / PM25_K})  # 160 sau hiệu chỉnh trong 5 phút gần nhất
d3, l3 = C.step(s3, fc, 1, None, now=now, weather={}, policy="rule")
assert d3["pm25_10min"] == 160 and d3["drive"] >= 160 and l3 == 4, d3
# 6. Bộ tối ưu: ngưỡng ngầm định với η đo (≈ 4,5 / 24,5 µg/m³), làm sạch tối đa từ 150, vùng trễ ±3
assert [C.optimal_pwm(c) for c in (3, 15, 30, 100, 160)] == [0, 0, 40, 40, 95]
assert C.optimal_pwm(149, prev=95) == 95 and C.optimal_pwm(146, prev=95) == 40
assert C.optimal_pwm(23, prev=40) == 40 and C.optimal_pwm(20, prev=40) == 0 and C.optimal_pwm(26, prev=20) == 20
assert C.optimal_pwm(28, prev=20) == 40
assert C.optimal_pwm(27, prev=0) == 0 and C.optimal_pwm(28, prev=0) == 40 and C.optimal_pwm(21, prev=20) == 0  # mức Tốt tắt quạt
do, so = C.step(s, fc, 1, None, now=now, weather={}, policy="optimal")
assert do["policy"] == "optimal" and do["pwm"] == 40 and so == 40 and do["action"] == "send", do
d4, _ = C.step(s3, fc, 1, None, now=now, weather={}, policy="optimal")
assert d4["pwm"] == 95, d4  # đỉnh 160 µg/m³ trong 10 phút → làm sạch tối đa
# 7. Hybrid dùng bản tin mới nhận. Không bật khi tốt dù đỉnh cũ và dự báo đều cao.
assert nums("HYBRID_PWM") == C.HYBRID_PWM
live = Store(":memory:")
live.add({"node": 1, "pm25": 600, "seq": 0, "ts": now - 30}, recv=now - 20)
def sample(raw, t, flags=0):
    live.add({"node": 1, "pm25": raw, "flags": flags, "mode": 2, "ts": t - 100}, recv=t)

sample(83, now)
high = {"pm25_forecast_1h": 200, "pm25_now": 150}
for prev in (None, 0, 1, 2, 3, 4):
    d, band = C.step(live, fc, 1, prev, now=now, prediction=high)
    assert d["pwm"] == band == 0 and d["pm25_latest"] == 24.9 and d["pm25_10min"] > 80
    assert d["reason"] == "good_off"
assert [C.hybrid_band(0, v) for v in (24.99, 25, 50, 80, 150)] == [0, 1, 2, 3, 4]
assert [C.hybrid_band(4, v) for v in (24.99, 25, 47, 77, 147)] == [0, 1, 2, 3, 4]
# Đỉnh 18/12. Có thể phản ứng kể cả lúc chưa dự báo được.
for i, (raw, expected) in enumerate(((44, 0), (172, 60), (69, 0), (267, 80), (500, 95), (84, 40)), 1):
    sample(raw, now + i)
    d, band = C.step(live, fc, 1, band, now=now + i, prediction={})
    assert d["pwm"] == expected, d
for _ in range(3):
    d, band = C.step(live, fc, 1, band, now=now + 6, prediction=high)
    assert d["pwm"] == 60 and band == 1 and d["reason"] == "forecast_boost"
for raw, flag in ((None, 0), (0, 2), (500, 1), (-1, 0), (65535, 0)):
    sample(raw, now + 7, flag)
    assert C.step(live, fc, 1, 2, now=now + 7, prediction=high)[0]["action"].startswith("skip")
sample(44, now + 8, 4)
assert C.step(live, fc, 1, 2, now=now + 8, prediction=high)[0]["pwm"] == 0
assert C.step(live, fc, 1, 2, now=now + 129, prediction=high)[0]["action"].startswith("skip")
print("OK", dd)
