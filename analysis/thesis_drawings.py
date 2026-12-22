"""Hình vẽ thiết kế cho quyển đồ án: sơ đồ mạch, nguyên lý cảm biến, mặt cắt cột, khoang lấy mẫu, sơ đồ đấu nối,
bố cục màn hình TFT. Mọi giá trị linh kiện và chân lấy từ thiết kế thật (Chương 2, firmware/src/node/main.cpp).

Chạy: .venv/bin/python analysis/thesis_drawings.py → analysis/figs/draw_*.png
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle
import schemdraw
import schemdraw.elements as elm

FIGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "figs")
plt.rcParams.update({"font.size": 9, "figure.dpi": 150, "savefig.bbox": "tight", "font.family": "DejaVu Sans"})


def save(fig, name):
    fig.savefig(os.path.join(FIGS, name), facecolor="white")
    plt.close(fig)


# ---------- 1. Mạch đóng cắt dây nhiệt MQ-7 và hai cầu chia áp ----------
schemdraw.config(fontsize=11, unit=2.2)
with schemdraw.Drawing(show=False) as d:
    d += elm.Vdd().label("+5 V")
    d += elm.Resistor().down().label("Dây nhiệt MQ-7\n≈ 33 Ω, ~150 mA", loc="bottom")
    q = elm.BjtNpn(circle=True).right().anchor("collector").label("Q1", loc="right")
    d += q
    d += elm.Ground().at(q.emitter)
    d += elm.Line().left().at(q.base).length(1)
    d += elm.Resistor().left().label("R_B = 180 Ω\nI_B ≈ 14 mA")
    d += elm.Dot(open=True).label("GPIO5\n(PWM 1 kHz)", loc="left")
    d.save(os.path.join(FIGS, "draw_ch2_mq7.png"), dpi=200)

with schemdraw.Drawing(show=False) as d:
    d += elm.Dot(open=True).label("MQ-7 AO\n(0–5 V)", loc="left")
    d += elm.Resistor().right().label("10 kΩ")
    n2 = d.here
    d += elm.Line().right().length(1.2)
    d += elm.Dot(open=True).label("GPIO4 (ADC1)\n5 × 15/25 = 3,0 V", loc="right")
    d += elm.Resistor().down().at(n2).label("15 kΩ", loc="bottom")
    d += elm.Ground()
    d.save(os.path.join(FIGS, "draw_ch2_chia_ap.png"), dpi=200)

# ---------- 2. Nguyên lý cảm biến bụi tán xạ laser ----------
fig, ax = plt.subplots(figsize=(7, 3.2))
ax.set_xlim(0, 14); ax.set_ylim(0, 6.4); ax.axis("off")
ax.add_patch(FancyBboxPatch((0.4, 0.4), 13.2, 5.4, boxstyle="round,pad=0.05", fill=False, lw=1.2))
ax.text(7, 6.05, "Vỏ cảm biến", ha="center")
ax.add_patch(Rectangle((2.5, 2.2), 6.5, 2.0, fc="#eef3fb", ec="k"))
ax.text(5.75, 4.4, "Buồng đo", ha="center")
for x, y in ((3.6, 3.0), (4.6, 3.5), (5.9, 2.7), (6.6, 3.4), (7.7, 2.9)):
    ax.add_patch(Circle((x, y), 0.12, color="#7a5c3a"))
ax.annotate("", xy=(2.5, 3.2), xytext=(0.5, 3.2), arrowprops=dict(arrowstyle="->", lw=1.5))
ax.text(0.6, 3.45, "Khí vào", fontsize=8)
ax.add_patch(Rectangle((9.6, 2.5), 1.2, 1.4, fc="#ddd", ec="k"))
ax.text(10.2, 2.1, "Quạt nhỏ", ha="center", fontsize=8)
ax.annotate("", xy=(13.5, 3.2), xytext=(10.8, 3.2), arrowprops=dict(arrowstyle="->", lw=1.5))
ax.text(11.6, 2.85, "Khí ra", fontsize=8)
ax.add_patch(Rectangle((5.35, 0.8), 0.8, 0.8, fc="#f6c", ec="k"))
ax.text(5.75, 0.55, "Nguồn laser", ha="center", fontsize=8)
ax.plot([5.75, 5.75], [1.6, 4.2], color="red", lw=2)
ax.text(5.9, 1.85, "Chùm laser", color="red", fontsize=8)
ax.add_patch(Rectangle((7.9, 4.4), 1.0, 0.7, fc="#9cf", ec="k"))
ax.text(8.4, 5.25, "Bộ thu quang", ha="center", fontsize=8)
ax.annotate("", xy=(8.15, 4.4), xytext=(5.9, 2.8), arrowprops=dict(arrowstyle="->", color="orange", ls="--"))
ax.text(6.5, 3.95, "ánh sáng tán xạ", color="darkorange", fontsize=8)
ax.add_patch(Rectangle((9.9, 4.25), 3.5, 1.3, fc="#efe", ec="k"))
ax.text(11.65, 4.9, "Vi xử lý: đếm xung,\nphân loại kích thước", ha="center", va="center", fontsize=7)
ax.annotate("", xy=(9.9, 4.8), xytext=(8.9, 4.8), arrowprops=dict(arrowstyle="->"))
ax.annotate("", xy=(13.9, 4.9), xytext=(13.4, 4.9), arrowprops=dict(arrowstyle="->"))
ax.text(10.9, 3.95, "→ UART: PM1, PM2.5, PM10", fontsize=6.5)
save(fig, "draw_ch1_laser.png")

# ---------- 3. Mặt cắt nguyên lý của cột lọc ----------
fig, ax = plt.subplots(figsize=(5.2, 6.6))
ax.set_xlim(-4.6, 6.8); ax.set_ylim(-0.3, 12.6); ax.axis("off"); ax.set_aspect("equal")
ax.add_patch(Rectangle((0, 0), 3, 11, fill=False, lw=1.6))
ax.add_patch(Polygon([[-0.5, 11], [3.5, 11], [1.5, 12.3]], closed=True, fc="#ccc", ec="k"))
ax.text(1.5, 11.45, "Mái che", ha="center", fontsize=8)
ax.add_patch(Rectangle((-0.05, 4.2), 0.25, 2.4, fc="#bbb", ec="k"))
for y in (4.5, 5.4, 6.3):
    ax.annotate("", xy=(0.4, y), xytext=(-2.2, y), arrowprops=dict(arrowstyle="->", color="#a33", lw=1.4))
ax.text(-4.5, 6.9, "Cửa hút (có lá chắn mưa)\nngang tầm thở 1,2–1,8 m", fontsize=7.5, color="#a33")
ax.add_patch(Rectangle((0.5, 4.6), 1.0, 0.7, fc="#ffd", ec="k"))
ax.text(1.0, 4.95, "PMS5003", ha="center", fontsize=6.5)
ax.add_patch(Rectangle((0.3, 7.0), 2.4, 0.9, fc="#e8f0e8", ec="k", hatch="////"))
ax.text(1.5, 7.45, "Màng lọc HEPA", ha="center", fontsize=8, bbox=dict(fc="white", ec="none", pad=0.5))
ax.add_patch(Rectangle((0.6, 8.4), 1.8, 1.0, fc="#ddd", ec="k"))
ax.text(1.5, 8.9, "Quạt BLDC 24 V", ha="center", fontsize=7.5)
ax.add_patch(Rectangle((2.0, 9.6), 0.9, 0.8, fc="#cfe", ec="k"))
ax.text(2.45, 10.0, "PMS5003\n(cửa xả)", ha="center", va="center", fontsize=5.5)
ax.add_patch(Rectangle((2.95, 9.6), 0.25, 1.0, fc="#bbb", ec="k"))
for y in (9.8, 10.3):
    ax.annotate("", xy=(5.6, y), xytext=(3.2, y), arrowprops=dict(arrowstyle="->", color="#36a", lw=1.4))
ax.text(3.7, 10.7, "Cửa xả: khí sạch\nhướng về chỗ người chờ", fontsize=7.5, color="#36a")
for y0, y1 in ((5.4, 7.0), (7.9, 8.4), (9.4, 9.6)):
    ax.annotate("", xy=(1.5, y1), xytext=(1.5, y0), arrowprops=dict(arrowstyle="->", color="#666"))
ax.add_patch(Rectangle((0.3, 1.2), 2.4, 2.2, fc="#f4f4f4", ec="k"))
ax.text(1.5, 2.3, "Hộp kín:\nnguồn 24 V, hạ áp,\nESP32-S3, SX1278,\nDHT11 trong hộp\nche nắng", ha="center", va="center", fontsize=6.5)
ax.plot([2.7, 3.6], [3.2, 3.2], color="k"); ax.plot([3.6, 3.6], [3.2, 4.0], color="k")
ax.text(3.7, 4.05, "Anten 433 MHz", fontsize=7)
ax.text(1.5, -0.25, "Đế, cáp điện 220 V vào từ dưới", ha="center", fontsize=7)
save(fig, "draw_ch2_mat_cat.png")

# ---------- 4. Khoang lấy mẫu của PMS5003 ở cửa xả ----------
fig, ax = plt.subplots(figsize=(7, 2.9))
ax.set_xlim(0, 14); ax.set_ylim(0, 5.6); ax.axis("off")
ax.add_patch(Rectangle((0.5, 3.2), 12.5, 1.6, fc="#eef3fb", ec="k"))
ax.text(1.2, 5.0, "Ống dẫn sau quạt (luồng gió mạnh)", fontsize=8)
for x in (1.5, 4.5, 7.5, 10.5):
    ax.annotate("", xy=(x + 2.2, 4.0), xytext=(x, 4.0), arrowprops=dict(arrowstyle="->", color="#36a", lw=1.6))
ax.plot([6.0, 6.0], [3.2, 2.3], color="k", lw=4)
ax.text(6.2, 2.75, "Ống lấy mẫu nhỏ", fontsize=8)
ax.add_patch(Rectangle((4.2, 0.4), 3.6, 1.9, fc="#f4f4f4", ec="k"))
ax.add_patch(Rectangle((4.8, 0.8), 2.4, 1.1, fc="#cfe", ec="k"))
ax.text(6.0, 1.35, "PMS5003\n(cửa xả)", ha="center", va="center", fontsize=7.5)
ax.text(8.0, 1.1, "Khoang kín, có vách chắn:\nquạt của cảm biến tự hút mẫu,\nkhông có luồng gió thổi\nthẳng vào cửa hút", fontsize=7.5)
ax.annotate("", xy=(3.2, 1.35), xytext=(4.2, 1.35), arrowprops=dict(arrowstyle="->", color="#666"))
ax.text(0.3, 1.25, "Khí ra (về ống chính\nhoặc ra ngoài)", fontsize=7.5)
save(fig, "draw_ch2_khoang_mau.png")

# ---------- 5. Sơ đồ đấu nối của nút (từ bảng phân bổ GPIO) ----------
fig, ax = plt.subplots(figsize=(7.4, 6.4))
ax.set_xlim(0, 16); ax.set_ylim(0, 14); ax.axis("off")
ax.add_patch(Rectangle((6.0, 1.0), 4.0, 12.0, fc="#f3f3f3", ec="k", lw=1.4))
ax.text(8.0, 12.45, "ESP32-S3\nDevKitC-1\nN16R8", ha="center", va="center", fontsize=9, weight="bold")
left = [("PMS5003 (cửa hút)", "5 V", [("TX → GPIO18", ""), ("RX ← GPIO17", ""), ("SET ← GPIO16", "")]),
        ("PMS5003 (cửa xả)", "5 V", [("TX → UART2 RX", "chân: nhóm xác nhận")]),
        ("MQ-7", "5 V", [("AO → GPIO4", "chia áp 10k/15k"), ("Dây nhiệt ← GPIO5", "NPN, R_B 180 Ω")]),
        ("DHT11", "3,3 V", [("DATA ↔ GPIO15", "kéo lên 10 kΩ")]),
        ("Nút bấm", "", [("→ GPIO6", "kéo lên nội")])]
right = [("SX1278 Ra-02", "3,3 V", [("NSS ← GPIO10", ""), ("MOSI ← GPIO11", ""), ("SCK ← GPIO12", ""), ("MISO → GPIO13", ""), ("RST ← GPIO14", ""), ("DIO0 → GPIO21", "")]),
         ("TFT ST7735", "3,3 V", [("SCK ← GPIO47", ""), ("MOSI ← GPIO48", ""), ("CS ← GPIO38", ""), ("DC ← GPIO39", ""), ("RST ← GPIO40", "")]),
         ("Quạt BLDC 24 V", "24 V", [("PWM ← GPIO46", "20 kHz, ≤ 95%"), ("FG → GPIO41", "kéo lên 3,3 V")])]


def column(items, x0, side):
    y = 12.6
    for name, pwr, pins in items:
        h = 0.55 * len(pins) + 0.55
        ax.add_patch(Rectangle((x0, y - h), 3.6, h, fc="white", ec="k"))
        ax.text(x0 + 1.8, y - 0.3, f"{name}" + (f"  ({pwr})" if pwr else ""), ha="center", fontsize=7.5, weight="bold")
        for k, (pin, note) in enumerate(pins):
            yy = y - 0.8 - 0.55 * k
            ax.text(x0 + 0.15, yy, pin, fontsize=6.8, va="center")
            xa, xb = (x0 + 3.6, 6.0) if side == "L" else (10.0, x0)
            ax.plot([xa, xb], [yy, yy], color="#555", lw=0.6)
            if note:
                ax.text((xa + xb) / 2, yy + 0.12, note, fontsize=5.5, ha="center", color="#a33")
        y -= h + 0.5


column(left, 0.2, "L")
column(right, 12.2, "R")
ax.text(8.0, 0.4, "GND chung nối hình sao về cực âm nguồn 24 V; DS1307 trên I2C (SDA GPIO8, SCL GPIO9)", ha="center", fontsize=7)
save(fig, "draw_ch2_dau_noi.png")

# ---------- 6. Bố cục màn hình TFT theo hàm drawTft() (mô phỏng, giá trị từ bản tin thật) ----------
W, H, S = 160, 128, 4
fig = plt.figure(figsize=(W * S / 150, H * S / 150), dpi=150)
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis("off")
ax.add_patch(Rectangle((0, 0), W, H, color="black"))
lines = [(2, "PM2.5 52  "), (1, ""), (1, "PM1 33   PM10 66     "), (1, "Sau loc PM2.5 66     "), (1, "CO 406   mV  MQ7 LO "),
         (1, "T 29.3  C  RH 76  % "), (1, "Quat   0% 0     rpm M "), (1, "LoRa 3/3 RSSI -62.0  ")]
y = 0
for size, txt in lines:
    ax.text(1, y, txt, color="white", family="DejaVu Sans Mono", fontsize=6.0 * size * S / 4 * 1.55, va="top")
    y += 8 * size
save(fig, "draw_ch2_tft.png")
print("ok")


# ---------- 7. Lưu đồ firmware nút và gateway (ký hiệu lưu đồ chuẩn, bố cục hai cột) ----------
def flow_ax(w, h, xlim, ylim):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(*xlim); ax.set_ylim(*ylim); ax.axis("off"); ax.set_aspect("equal")
    return fig, ax


def box(ax, x, y, w, h, text, kind="rect", fs=7.5):
    if kind == "rect":
        ax.add_patch(Rectangle((x - w / 2, y - h / 2), w, h, fc="#f7f7f7", ec="k", lw=1))
    elif kind == "oval":
        ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle=f"round,pad=0,rounding_size={h / 2}", fc="#e8e8e8", ec="k", lw=1))
    else:
        ax.add_patch(Polygon([[x, y + h / 2], [x + w / 2, y], [x, y - h / 2], [x - w / 2, y]], closed=True, fc="#fff8e6", ec="k", lw=1))
    ax.text(x, y, text, ha="center", va="center", fontsize=fs)


def line(ax, pts, label=None, lpos=0, arrow=True):
    xs, ys = zip(*pts)
    ax.plot(xs[:-1] + (xs[-1],), ys[:-1] + (ys[-1],), color="k", lw=0.9) if not arrow else None
    for (x0, y0), (x1, y1) in zip(pts[:-2], pts[1:-1]):
        ax.plot([x0, x1], [y0, y1], color="k", lw=0.9)
    (x0, y0), (x1, y1) = pts[-2], pts[-1]
    if arrow:
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="-|>", lw=0.9, color="k", shrinkA=0, shrinkB=0))
    if label:
        (lx0, ly0), (lx1, ly1) = pts[lpos], pts[lpos + 1]
        ax.text((lx0 + lx1) / 2 + 0.15, (ly0 + ly1) / 2 + 0.15, label, fontsize=7, style="italic")


# Lưu đồ nút
fig, ax = flow_ax(6.8, 7.4, (-0.6, 12.2), (-0.9, 13.8))
box(ax, 3, 13, 2.6, 0.9, "Khởi động", "oval")
box(ax, 3, 11.3, 5.2, 1.7, "In nguyên nhân khởi động lại;\nkhởi tạo UART, PWM, TFT;\nkhởi tạo LoRa (thử lại tối đa 5 lần);\nbật watchdog 10 s")
box(ax, 3, 9.1, 5.2, 1.4, "Báo watchdog; đọc khung bụi,\nlệnh serial, nút bấm;\nchuyển pha gia nhiệt MQ-7")
box(ax, 3, 6.85, 5.2, 1.9, "Theo chu kỳ:\n50 ms – dốc duty quạt;\n1 s – RPM, kẹt quạt, điều khiển\ndự phòng, CSV, màn hình;\n60 s – thống kê")
box(ax, 3, 4.3, 3.6, 1.8, "Đến lượt\ngửi LoRa?", "diamond")
box(ax, 8.6, 4.3, 4.2, 1.5, "Phát gói 30 byte;\nbật thu, chờ ACK\n≤ thời gian ACK + 300 ms")
box(ax, 8.6, 1.8, 4.0, 1.9, "ACK đúng nút,\nđúng seq,\ncó lệnh?", "diamond")
box(ax, 8.6, -0.35, 3.6, 0.9, "Đổi chế độ / mức quạt")
for a, b in ((12.55, 12.15), (10.45, 9.8), (8.4, 7.8), (5.8, 5.2)):
    line(ax, [(3, a), (3, b)])
line(ax, [(4.8, 4.3), (6.5, 4.3)], "có", 0)
line(ax, [(8.6, 3.55), (8.6, 2.75)])
line(ax, [(8.6, 0.85), (8.6, 0.1)], "có", 0)
line(ax, [(1.2, 4.3), (-0.3, 4.3), (-0.3, 9.1), (0.4, 9.1)], "không", 0)
line(ax, [(10.4, -0.35), (11.6, -0.35), (11.6, 9.1), (5.6, 9.1)])
line(ax, [(10.6, 1.8), (11.6, 1.8)], "không", 0, arrow=False)
save(fig, "draw_ch2_luu_do_nut.png")

# Lưu đồ gateway
fig, ax = flow_ax(6.8, 7.4, (-0.6, 12.2), (-0.9, 13.8))
box(ax, 3, 13, 2.6, 0.9, "Khởi động", "oval")
box(ax, 3, 11.5, 4.4, 1.0, "Khởi tạo LoRa, Wi-Fi, NTP")
box(ax, 3, 9.6, 5.2, 1.6, "Giữ kết nối broker: mất quá 5 s\nthì kết nối lại, đăng ký cotloc/+/cmd,\ngửi online (bản tin giữ lại)")
box(ax, 3, 7.0, 3.4, 1.8, "Có gói\nLoRa?", "diamond")
box(ax, 3, 4.4, 3.6, 1.9, "Đúng loại,\nđủ 30 byte?", "diamond")
box(ax, 3, 2.15, 4.6, 1.2, "Phát ngay gói xác nhận,\nkèm lệnh đang chờ (nếu có)")
box(ax, 3, 0.0, 5.2, 1.3, "Đếm gói nhận / mất theo seq;\nđổi sang JSON, điền giờ NTP;\nxuất bản cotloc/n/telemetry")
box(ax, 8.6, 7.0, 4.2, 1.4, "Nếu có lệnh MQTT hợp lệ:\nlưu làm lệnh đang chờ\ncủa nút")
box(ax, 8.6, 4.4, 2.6, 0.9, "Ghi lỗi")
for a, b in ((12.55, 12.0), (11.0, 10.4), (8.8, 7.9), (6.1, 5.35), (3.45, 2.75), (1.55, 0.65)):
    line(ax, [(3, a), (3, b)], "có" if a in (6.1, 3.45) else None, 0)
line(ax, [(4.7, 7.0), (6.5, 7.0)], "không", 0)
line(ax, [(4.8, 4.4), (7.3, 4.4)], "không", 0)
line(ax, [(0.4, 0.0), (-0.3, 0.0), (-0.3, 9.6), (0.4, 9.6)])
line(ax, [(8.6, 7.7), (8.6, 9.6), (5.6, 9.6)])
line(ax, [(9.9, 4.4), (11.6, 4.4), (11.6, 9.6), (8.6, 9.6)], arrow=False)
save(fig, "draw_ch2_luu_do_gateway.png")
print("flowcharts ok")
