"""Kiểm thử bằng ví dụ tính mẫu mục 2.3 của QĐ 1459 và các điểm ngưỡng của Bảng 2. Chạy: python3 test_vn_aqi.py"""
from vn_aqi import nowcast, aqi_param, aqi_hourly, aqi_daily, band

# 2.3.a: số liệu 09:00 → 20:00; c1 là giờ mới nhất (20:00)
hours_old_to_new = [26.9, 24.7, 20.5, 23.5, 19.5, 16.5, 19.0, 16.5, 20.3, 22.4, 19.6, 20.6]
c = hours_old_to_new[::-1]
nc = nowcast(c)
assert round(nc, 1) == 20.3, nc               # quyết định: Nowcast = 20,3 µg/m³ (w* = 16,5/26,9 = 0,61)
# 2.3.b: AQI PM2.5 = 50/25 × 20,3 = 40,6 → 41
assert aqi_hourly(pm25_12h=c) == 41

# Điểm ngưỡng Bảng 2 (PM2.5 / PM10) rơi đúng vào I_i
for conc, want in ((0, 0), (25, 50), (50, 100), (80, 150), (150, 200), (250, 300), (350, 400), (500, 500), (900, 500)):
    assert round(aqi_param(conc, "pm25"), 6) == want, (conc, want)
for conc, want in ((50, 50), (150, 100), (420, 300), (600, 500)):
    assert round(aqi_param(conc, "pm10"), 6) == want, (conc, want)

# Tính tay: PM2.5 trung bình 24 h = 60 → (150−100)/(80−50) × (60−50) + 100 = 116,7 → 117
assert aqi_daily(pm25_24h_mean=60) == 117
# Lấy max giữa các thông số: PM10 = 200 → (150−100)/(250−150) × 50 + 100 = 125 > PM2.5 = 30 → 60
assert aqi_daily(pm25_24h_mean=30, pm10_24h_mean=200) == 125

# Thiếu dữ liệu: cần ≥ 2 trong 3 giờ gần nhất
assert nowcast([None, None, 30] + [30] * 9) is None
assert nowcast([None, 30, 30] + [30] * 9) == 30
# w* ≤ 1/2 → w = 1/2
assert abs(nowcast([100, 10]) - (100 + 0.5 * 10) / 1.5) < 1e-9

assert band(41) == ("Tốt", (0, 228, 0))
assert band(117)[0] == "Kém" and band(301)[0] == "Nguy hại"
print("OK")
