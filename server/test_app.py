"""Kiểm thử backend không cần broker. Chạy: ../.venv/bin/python test_app.py  (hoặc từ gốc: .venv/bin/python server/test_app.py)"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import PM_K, PM25_K, Store, build_cmd, import_jsonl, node_summary

s = Store(":memory:")
now = 1_800_000_000.0                      # mốc cố định để kiểm thử
h0 = int(now // 3600) * 3600
RAW = 60 / PM25_K                          # số thô sao cho PM2.5 đã hiệu chỉnh = 60
for h in range(12):                        # 12 giờ, mỗi giờ 4 bản tin PM2.5 = RAW, PM10 = 70
    for k in range(4):
        s.add({"node": 1, "seq": h * 4 + k, "ts": h0 - h * 3600 + k * 600, "pm25": RAW, "pm10": 70, "pwm": 40, "mode": 1})
assert s.count() == 48 and s.nodes() == [1]
assert s.hourly_means(1, "pm25", now) == [RAW] * 12  # CSDL giữ số thô
h = s.history(1, h0 - 3600)
assert abs(h[-1]["pm25"] - 60) < 1e-9 and h[-1]["pm25_raw"] == RAW
assert h[-1]["pm10_raw"] == 70 and abs(h[-1]["pm10"] - 70 * PM_K["pm10"]) < 1e-9
sm = node_summary(s, 1, now)
# NowCast của chuỗi hằng = 60 → (150−100)/(80−50)·(60−50)+100 = 116,7 → 117; PM10 70×0,66 = 46 → AQI 46, thấp hơn
assert sm["aqi"] == 117 and sm["aqi_band"] == "Kém" and sm["nowcast_pm25"] == 60.0, sm
assert sm["pm25_cal"] == 60.0 and sm["last"]["pm25"] == RAW and sm["cal"]["pm10"] == round(70 * PM_K["pm10"], 1)
assert sm["mode_name"] == "tự động" and sm["hours_with_data"] == 12

# Thiếu giờ hiện tại và giờ trước → không đủ 2/3 giờ gần nhất → không tính AQI
s2 = Store(":memory:")
s2.add({"node": 2, "ts": h0 - 3 * 3600, "pm25": 30})
assert node_summary(s2, 2, now)["aqi"] is None

# Bản tin không có ts (nút không RTC, gateway chưa NTP) → dùng giờ nhận
s2.add({"node": 3, "ts": None, "pm25": 10, "flags": 1 | 16}, recv=now)
last = node_summary(s2, 3, now)
assert last["last"]["ts"] == now and last["flags"] == ["kẹt quạt", "không có RTC"]

# Kiểm tra lệnh: cùng luật với parseCmd của gateway
assert build_cmd({"node": 1, "mode": "auto"}) == (1, '{"mode": "auto"}')
assert json.loads(build_cmd({"node": 1, "mode": "remote", "pwm": 60})[1]) == {"mode": "remote", "pwm": 60}
for bad in ({"node": 1, "mode": "remote"}, {"node": 1, "mode": "manual", "pwm": 101}, {"node": 1, "mode": "turbo"},
            {"node": "1", "mode": "auto"}, {"node": 300, "mode": "auto"}, {"node": 1, "mode": "manual", "pwm": True},
            {"node": 1, "mode": "manual", "pwm": 50.5}):
    try:
        build_cmd(bad); raise AssertionError(f"phải từ chối {bad}")
    except ValueError:
        pass

# Nạp log JSONL cũ: bỏ dòng hỏng và topic không phải telemetry
with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
    f.write('2026-12-03T13:09:36+0700 cotloc/1/telemetry {"node":1,"seq":10,"ts":1796278176,"pm25":53}\n')
    f.write('2026-12-03T13:09:37+0700 cotloc/gw/status online\n')
    f.write('rác\n')
s3 = Store(":memory:")
assert import_jsonl(s3, f.name) == 1 and s3.latest(1)["pm25"] == 53
os.unlink(f.name)
print("OK")
