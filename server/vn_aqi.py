"""VN_AQI cho PM2.5 và PM10 theo Quyết định 1459/QĐ-TCMT (12/11/2019), mục 2.2 và Bảng 2.

Dùng chung cho backend (AQI hiển thị) và cho đánh giá mô hình (AQI suy ra từ PM dự báo).
Chỉ PM2.5 và PM10: nút không đo O3/SO2/NO2, còn CO mới là mV thô chưa hiệu chuẩn.
"""
from math import floor

# Bảng 2 (µg/m³). Mức 8 trong quyết định ghi "≥500" (PM2.5) và "≥600" (PM10) ứng với I = 500.
I = (0, 50, 100, 150, 200, 300, 400, 500)
BP = {
    "pm25": (0, 25, 50, 80, 150, 250, 350, 500),
    "pm10": (0, 50, 150, 250, 350, 420, 500, 600),
}

# Bảng 1: (AQI tối đa của khoảng, tên mức, mã màu RGB)
BANDS = (
    (50, "Tốt", (0, 228, 0)),
    (100, "Trung bình", (255, 255, 0)),
    (150, "Kém", (255, 126, 0)),
    (200, "Xấu", (255, 0, 0)),
    (300, "Rất xấu", (143, 63, 151)),
    (500, "Nguy hại", (126, 0, 35)),
)


def _round(x):
    return int(floor(x + 0.5))  # làm tròn nửa lên (round() của Python làm tròn về số chẵn)


def nowcast(hourly):
    """hourly[0] = c1 (giờ hiện tại) … hourly[11] = c12; None = thiếu dữ liệu.

    Trọng số w* = Cmin/Cmax trên 12 giờ; w* ≤ 1/2 thì lấy w = 1/2 (mục 2.2.1.a, ví dụ 2.3.a).
    Cần ít nhất 2 trong 3 giá trị c1, c2, c3; c_i thiếu thì trọng số của nó bằng 0.
    Trả về None khi không đủ dữ liệu.
    """
    c = list(hourly[:12]) + [None] * (12 - len(hourly[:12]))
    if sum(v is not None for v in c[:3]) < 2:
        return None
    vals = [v for v in c if v is not None]
    cmax = max(vals)
    if cmax <= 0:
        return 0.0
    w = max(min(vals) / cmax, 0.5)
    num = sum(w ** i * v for i, v in enumerate(c) if v is not None)
    den = sum(w ** i for i, v in enumerate(c) if v is not None)
    return num / den


def aqi_param(conc, param):
    """Công thức 1/2: nội suy tuyến tính trên Bảng 2. Trả về số thực (chưa làm tròn).

    shortcut: nồng độ vượt mức 8 (≥500 PM2.5, ≥600 PM10) được chặn ở AQI 500; quyết định không nêu cách ngoại suy.
    """
    bp = BP[param]
    if conc is None:
        return None
    if conc >= bp[-1]:
        return float(I[-1])
    for i in range(len(bp) - 1):
        if conc < bp[i + 1]:
            return (I[i + 1] - I[i]) / (bp[i + 1] - bp[i]) * (conc - bp[i]) + I[i]
    return float(I[-1])


def aqi_hourly(pm25_12h=None, pm10_12h=None):
    """AQI giờ: NowCast từng thông số → công thức 2 → lấy max → làm tròn. Cần ít nhất PM2.5 hoặc PM10."""
    parts = []
    for series, p in ((pm25_12h, "pm25"), (pm10_12h, "pm10")):
        if series:
            nc = nowcast(series)
            if nc is not None:
                parts.append(aqi_param(nc, p))
    return _round(max(parts)) if parts else None


def aqi_daily(pm25_24h_mean=None, pm10_24h_mean=None):
    """AQI ngày: trung bình 24 h của PM → công thức 1 → max → làm tròn."""
    parts = [aqi_param(v, p) for v, p in ((pm25_24h_mean, "pm25"), (pm10_24h_mean, "pm10")) if v is not None]
    return _round(max(parts)) if parts else None


def band(aqi):
    """(tên mức, RGB) theo Bảng 1; dùng cho màu trên TFT và dashboard."""
    if aqi is None:
        return None
    for top, name, rgb in BANDS:
        if aqi <= top:
            return name, rgb
    return BANDS[-1][1], BANDS[-1][2]
