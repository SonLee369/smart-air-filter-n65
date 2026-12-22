"""Hình 3.1 (quyển v2): kiến trúc phân tầng biên – đám mây, theo quy tắc mức Tốt từ 15/12/2026.
Chạy: .venv/bin/python analysis/fig_3_1_kien_truc.py  → analysis/figs/h3_1_kien_truc.png (cùng khổ 1280×671 px của ảnh cũ)."""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "figs", "h3_1_kien_truc.png")
FILL, EDGE, LINE = "#f1f5f9", "#475569", "#334155"
plt.rcParams["font.family"] = "DejaVu Sans"

fig = plt.figure(figsize=(6.4, 3.355), dpi=200)
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 1280); ax.set_ylim(671, 0); ax.axis("off")


def box(x, y, w, h, lines, size=9.6):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=14", fc=FILL, ec=EDGE, lw=1.1))
    ax.text(x + w / 2, y + h / 2, "\n".join(lines), ha="center", va="center", fontsize=size, linespacing=1.35)


def arrow(x0, y0, x1, y1):
    ax.annotate("", (x1, y1), (x0, y0), arrowprops=dict(arrowstyle="->", color=LINE, lw=1.3))


box(20, 18, 590, 215, ["Máy chủ · chu kỳ 5 phút",
                       "Ĉ = max(TB giờ, TB 10 phút, XGBoost)",
                       "Ĉ < 25 µg/m³ (trễ ±3) → 0 %",
                       "còn lại: bộ tối ưu → mức nền"])
box(650, 18, 612, 215, ["Nút · chu kỳ 1 s",
                        "PMS5003 → EMA và hiệu chỉnh",
                        "< 25 (trễ ±3) → 0 %;  ≥ 150 → 95 %",
                        "còn lại: cây hoặc bảng 0/40/40/40/95",
                        "→ mức tại chỗ"])
ax.text(150, 258, "MQTT / LoRa", fontsize=7.2, ha="center")
arrow(320, 233, 470, 282)
arrow(955, 233, 805, 282)
box(325, 282, 630, 165, ["Chế độ theo máy chủ",
                         "Mức tại chỗ ≤ 20%: dùng mức nền",
                         "Mức tại chỗ > 20%: lấy giá trị lớn hơn"], size=10)
arrow(640, 447, 640, 506)
box(433, 510, 413, 128, ["Giới hạn tốc độ đổi lệnh", "Quạt BLDC 24 V"], size=10)
fig.savefig(OUT, dpi=200, facecolor="white")
print(OUT)
