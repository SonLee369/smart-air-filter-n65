"""Hình minh họa phần AI của quyển (nhóm tự vẽ): ô LSTM/GRU (1.6.3), cây quyết định và tăng cường gradient (1.6.2),
đường bao chi phí của bộ tối ưu (3.4.4), quy trình chưng cất bộ tối ưu xuống nút (3.4.5).

Chạy: .venv/bin/python analysis/ai_figs.py [--selftest] → analysis/figs/ai_*.png
--selftest: ngưỡng chuyển mức đọc trên đường bao phải khớp các ngưỡng ngầm định ghi ở 3.7.2 (≈ 3/18/47/87/130 µg/m³).
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch

FIGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "figs")
plt.rcParams.update({"font.size": 9, "figure.dpi": 150, "savefig.bbox": "tight", "font.family": "DejaVu Sans"})
GATE, ACT, OP, LINE = "#f6d7a7", "#cfe3f7", "#ffffff", "#333333"


def save(fig, name):
    fig.savefig(os.path.join(FIGS, name), facecolor="white")
    plt.close(fig)


def box(ax, x, y, text, w=0.9, h=0.6, fc=GATE, fs=9):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=fc, ec=LINE, lw=1))
    ax.text(x, y, text, ha="center", va="center", fontsize=fs)


def op(ax, x, y, sym):
    ax.add_patch(Circle((x, y), 0.25, fc=OP, ec=LINE, lw=1, zorder=3))
    ax.text(x, y, sym, ha="center", va="center", fontsize=10, zorder=4)


def path(ax, pts, arrow=True, lw=1.1, color=LINE):
    xs, ys = zip(*(pts[:-1] if arrow else pts))
    ax.plot(xs, ys, color=color, lw=lw, zorder=1)
    if arrow:
        ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle="-|>", mutation_scale=9, color=color, lw=lw, zorder=2, shrinkA=0, shrinkB=0))


def label(ax, x, y, t, fs=8, **kw):
    ax.text(x, y, t, ha="center", va="center", fontsize=fs, **kw)


def cell_frame(ax, title):
    ax.add_patch(FancyBboxPatch((0.9, 0.6), 8.4, 5.1, boxstyle="round,pad=0.05,rounding_size=0.3", fc="#eef5e9", ec="#7aa86b", lw=1.2))
    ax.set_xlim(-0.2, 10.4)
    ax.set_ylim(-0.6, 6.6)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title, fontsize=10)


# ---------- 1. Ô LSTM và ô GRU ----------
def fig_lstm_gru():
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.3))
    # LSTM: đường trạng thái nhớ ở trên, bus [h_{t-1}, x_t] ở dưới
    cell_frame(a1, "(a) Ô LSTM: ba cổng, có trạng thái nhớ $c_t$")
    path(a1, [(0, 5), (2.5, 5)], arrow=False)
    path(a1, [(2.75, 5), (4.75, 5)], arrow=False)
    path(a1, [(5.25, 5), (10.2, 5)])
    label(a1, 0, 5.35, "$c_{t-1}$", 9)
    label(a1, 10.0, 5.35, "$c_t$", 9)
    op(a1, 2.5, 5, "×")
    op(a1, 5.0, 5, "+")
    path(a1, [(0, 1.2), (6.6, 1.2)], arrow=False)  # bus
    label(a1, 0, 0.85, "$h_{t-1}$", 9)
    path(a1, [(1.5, -0.3), (1.5, 1.2)])
    label(a1, 1.5, -0.5, "$x_t$", 9)
    for x, t in ((2.5, "σ"), (3.9, "σ"), (5.0, "tanh"), (6.6, "σ")):
        path(a1, [(x, 1.2), (x, 2.5)])
        box(a1, x, 2.8, t, fc=GATE if t == "σ" else ACT)
    label(a1, 2.5, 2.05, "quên $f_t$", 7.5, color="#8a4b00")
    label(a1, 3.8, 2.05, "vào $i_t$", 7.5, color="#8a4b00")
    label(a1, 5.0, 1.7, "ứng viên", 7.5, color="#1f4e79")
    label(a1, 6.6, 2.05, "ra $o_t$", 7.5, color="#8a4b00")
    path(a1, [(2.5, 3.1), (2.5, 4.75)])
    op(a1, 4.45, 4.0, "×")
    path(a1, [(3.9, 3.1), (3.9, 4.0), (4.2, 4.0)])
    path(a1, [(5.0, 3.1), (5.0, 4.0), (4.7, 4.0)])
    path(a1, [(4.45, 4.25), (4.45, 4.6), (4.8, 4.85)])
    path(a1, [(8.0, 5), (8.0, 4.3)])
    box(a1, 8.0, 4.0, "tanh", fc=ACT)
    op(a1, 8.0, 2.8, "×")
    path(a1, [(8.0, 3.7), (8.0, 3.05)])
    path(a1, [(6.6, 3.1), (6.6, 3.4), (7.4, 3.4), (7.8, 2.95)])
    path(a1, [(8.25, 2.8), (10.2, 2.8)])
    label(a1, 10.0, 3.15, "$h_t$", 9)

    # GRU: chỉ có trạng thái ẩn h ở trên
    cell_frame(a2, "(b) Ô GRU: hai cổng, gộp nhớ vào trạng thái ẩn $h_t$")
    path(a2, [(0, 5), (4.75, 5)], arrow=False)
    path(a2, [(5.25, 5), (7.25, 5)], arrow=False)
    path(a2, [(7.75, 5), (10.2, 5)])
    label(a2, 0, 5.35, "$h_{t-1}$", 9)
    label(a2, 10.0, 5.35, "$h_t$", 9)
    op(a2, 5.0, 5, "×")
    op(a2, 7.5, 5, "+")
    path(a2, [(1.2, 5), (1.2, 1.2), (6.2, 1.2)], arrow=False)  # h_{t-1} xuống bus
    path(a2, [(1.9, -0.3), (1.9, 1.2)])
    label(a2, 1.9, -0.5, "$x_t$", 9)
    for x in (2.6, 3.9):
        path(a2, [(x, 1.2), (x, 2.5)])
        box(a2, x, 2.8, "σ")
    label(a2, 2.6, 2.05, "đặt lại $r_t$", 7.5, color="#8a4b00")
    label(a2, 3.9, 1.7, "cập nhật $z_t$", 7.5, color="#8a4b00")
    op(a2, 2.6, 4.0, "×")  # r ⊙ h_{t-1}
    path(a2, [(2.6, 3.1), (2.6, 3.75)])
    path(a2, [(1.2, 4.0), (2.35, 4.0)])
    box(a2, 6.2, 2.8, "tanh", fc=ACT)
    label(a2, 6.2, 2.05, "ứng viên $\\tilde h_t$", 7.5, color="#1f4e79")
    path(a2, [(6.2, 1.2), (6.2, 2.5)])
    path(a2, [(2.85, 4.0), (3.3, 4.0), (3.3, 3.5), (5.6, 3.5), (6.0, 3.1)])
    box(a2, 5.0, 4.1, "1 −", w=0.6, h=0.45, fc=OP, fs=8)
    path(a2, [(3.9, 3.1), (3.9, 3.75), (4.7, 4.1)])
    path(a2, [(5.0, 4.33), (5.0, 4.75)])
    op(a2, 7.5, 3.9, "×")  # z ⊙ h~
    path(a2, [(6.2, 3.1), (6.2, 3.9), (7.25, 3.9)])
    path(a2, [(3.9, 3.75), (3.9, 4.6), (6.9, 4.6), (7.3, 4.08)])
    path(a2, [(7.5, 4.15), (7.5, 4.75)])
    for a in (a1, a2):
        box(a, 0.3, 6.25, "σ", w=0.45, h=0.35, fs=7)
        a.text(0.65, 6.25, "cổng (sigmoid)", fontsize=7, va="center")
        box(a, 3.2, 6.25, "tanh", w=0.6, h=0.35, fc=ACT, fs=7)
        a.text(3.6, 6.25, "kích hoạt", fontsize=7, va="center")
        op(a, 5.3, 6.25, "×")
        a.text(5.65, 6.25, "nhân từng phần tử", fontsize=7, va="center")
        op(a, 8.6, 6.25, "+")
        a.text(8.95, 6.25, "cộng", fontsize=7, va="center")
    save(fig, "ai_lstm_gru.png")


# ---------- 2. Cây quyết định và tăng cường gradient ----------
def tnode(ax, x, y, t, leaf=False, fs=7.5, w=2.3, h=0.6):
    box(ax, x, y, t, w=w, h=h, fc="#d9ead3" if leaf else "#fff2cc", fs=fs)


def fig_tree_boost():
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 3.6), gridspec_kw={"width_ratios": [1, 1.15]})
    for a in (a1, a2):
        a.axis("off")
    a1.set_xlim(0, 10)
    a1.set_ylim(0, 6)
    a1.set_title("(a) Một cây phân loại: mỗi nút trong là một phép so sánh", fontsize=9.5)
    tnode(a1, 5, 5.2, "PM2.5 ≤ 47,0 ?")
    tnode(a1, 2.6, 3.4, "PM2.5 ≤ 17,9 ?")
    tnode(a1, 7.4, 3.4, "PM2.5 ≤ 92,2 ?")
    for x, t in ((1.3, "quạt 20%"), (3.9, "quạt 40%"), (6.1, "quạt 60%"), (8.7, "80–95%")):
        tnode(a1, x, 1.4, t, leaf=True, w=1.6)
    for (x0, y0), (x1, y1), t in (((5, 4.9), (2.6, 3.7), "đúng"), ((5, 4.9), (7.4, 3.7), "sai"), ((2.6, 3.1), (1.3, 1.7), "đúng"),
                                  ((2.6, 3.1), (3.9, 1.7), "sai"), ((7.4, 3.1), (6.1, 1.7), "đúng"), ((7.4, 3.1), (8.7, 1.7), "sai")):
        path(a1, [(x0, y0), (x1, y1)])
        label(a1, (x0 + x1) / 2 + (-0.35 if x1 < x0 else 0.35), (y0 + y1) / 2 + 0.1, t, 7, color="#555")
    label(a1, 5, 0.4, "Suy luận = đi từ gốc xuống lá: tối đa d phép so sánh (d = độ sâu)", 7.5, style="italic")

    a2.set_xlim(0, 11)
    a2.set_ylim(0, 6)
    a2.set_title("(b) Tăng cường gradient: mỗi cây mới học phần sai của các cây trước", fontsize=9.5)
    xs = (1.3, 4.3, 7.3)
    for i, x in enumerate(xs):
        tnode(a2, x, 4.6, "?", w=0.7, h=0.45)
        tnode(a2, x - 0.6, 3.6, "", leaf=True, w=0.5, h=0.4)
        tnode(a2, x + 0.6, 3.6, "", leaf=True, w=0.5, h=0.4)
        path(a2, [(x, 4.38), (x - 0.6, 3.8)], arrow=False)
        path(a2, [(x, 4.38), (x + 0.6, 3.8)], arrow=False)
        label(a2, x, 2.9, f"$h_{i + 1}(x)$" if i < 2 else "$h_K(x)$", 9)
        label(a2, x, 5.4, ("học $y$", "học phần dư $r_1$", "học phần dư $r_{K-1}$")[i], 7.5, color="#8a4b00")
    label(a2, 2.8, 4.1, "+ ν·", 10)
    label(a2, 5.8, 4.1, "+ … + ν·", 10)
    label(a2, 9.6, 4.1, "= $F_K(x)$", 10)
    label(a2, 5.5, 1.9, "$r_m = y - F_m(x)$: với sai số bình phương, phần dư chính là gradient âm của hàm mất mát", 7.5)
    label(a2, 5.5, 1.2, "Hàm mục tiêu XGBoost: $\\sum_i l(y_i,\\hat y_i) + \\sum_k (\\gamma T_k + \\frac{1}{2}\\lambda\\|w_k\\|^2)$", 8)
    label(a2, 5.5, 0.5, "ν: tốc độ học;  $T_k$: số lá;  $w_k$: giá trị lá của cây k", 7.5, color="#555")
    save(fig, "ai_tree_boost.png")


# ---------- 3. Đường bao chi phí của bộ tối ưu (tham số như g2_control_sim.py) ----------
DUTY = np.array([0, 15, 19, 37, 75, 90, 95])
RPM = np.array([0, 0, 470, 880, 1690, 1980, 1980])
LEVELS = np.array([0, 20, 40, 60, 80, 95])
LAM, ALPHA = 2.488, 0.05  # λ* và α của g2_control_results.json


def envelope():
    r = np.interp(LEVELS * 0.95, DUTY, RPM) / 1980.0
    c = np.linspace(0, 160, 16001)
    # J(p) − Ĉ = −α·Ĉ·CADR(p)/CADR_ref + λ·E(p), màng lý tưởng: CADR/CADR_ref = r, E = r³
    J = -ALPHA * c[:, None] * r[None, :] + LAM * r[None, :] ** 3
    best = J.argmin(1)
    sw = [round(float(c[i]), 1) for i in np.nonzero(np.diff(best))[0] + 1]
    return c, J, best, sw


def fig_cost():
    c, J, best, sw = envelope()
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    cols = plt.cm.viridis(np.linspace(0, 0.9, len(LEVELS)))
    for k, p in enumerate(LEVELS):
        ax.plot(c, J[:, k], color=cols[k], lw=1, alpha=0.8, label=f"quạt {p}%")
    ax.plot(c, J[np.arange(len(c)), best], color="k", lw=2.2, label="đường bao dưới (mức được chọn)")
    for s in sw:
        ax.axvline(s, color="#999", ls=":", lw=0.8)
        ax.text(s, 0.5, f"{s:.0f}", ha="center", fontsize=7.5, color="#444", bbox=dict(fc="white", ec="none", pad=0.5))
    ax.set_xlim(0, 160)
    ax.set_ylim(-6.5, 0.9)
    ax.set_xlabel("PM2.5 dự báo Ĉ(t + 1) (µg/m³)")
    ax.set_ylabel("J(p) − Ĉ (µg/m³)")
    ax.legend(fontsize=7, ncol=2, loc="lower left")
    ax.grid(alpha=0.3)
    save(fig, "ai_cost_envelope.png")
    return sw


# ---------- 4. Quy trình chưng cất ----------
def fig_distill():
    fig, ax = plt.subplots(figsize=(11, 4.0))
    ax.set_xlim(0, 22)
    ax.set_ylim(0, 8)
    ax.axis("off")
    for x0, w, t, fc in ((0.2, 13.0, "Thầy – trên máy tính, ngoại tuyến", "#fdf3e3"), (13.6, 8.2, "Trò – trên nút ESP32-S3, trực tuyến 1 Hz", "#e8f1fb")):
        ax.add_patch(FancyBboxPatch((x0, 0.3), w, 7.2, boxstyle="round,pad=0.05,rounding_size=0.3", fc=fc, ec="#999", lw=1))
        ax.text(x0 + 0.3, 7.15, t, fontsize=9, weight="bold", va="center")
    W = 3.2
    box(ax, 1.95, 5.3, "Số liệu lịch sử\nPM2.5 giờ + thời tiết\n(2016–2025)", w=W, h=1.3, fc="white", fs=7.5)
    box(ax, 6.05, 5.3, "XGBoost\ndự báo Ĉ(t + 1)", w=W, h=1.3, fc=ACT, fs=7.5)
    box(ax, 10.15, 5.3, "Bộ tối ưu J\nλ*, η(p), Q(p), E(p)", w=W, h=1.3, fc=GATE, fs=7.5)
    box(ax, 10.15, 2.6, "Nhãn: mức quạt\ncủa từng giờ", w=W, h=1.1, fc="white", fs=7.5)
    box(ax, 1.95, 2.6, "Đặc trưng tại chỗ\nPM2.5, ΔPM, RH, T,\ngiờ, mức hiện tại", w=W, h=1.3, fc="white", fs=7.5)
    box(ax, 6.05, 2.6, "Huấn luyện cây CART,\nchọn độ sâu,\nđánh giá vòng kín", w=W, h=1.3, fc="#d9ead3", fs=7.5)
    box(ax, 12.0, 1.2, "edge_tree.h\n5 mảng hằng", w=2.0, h=1.0, fc="white", fs=7.5)
    for a, b in (((3.55, 5.3), (4.45, 5.3)), ((7.65, 5.3), (8.55, 5.3)), ((10.15, 4.65), (10.15, 3.15)), ((8.55, 2.6), (7.65, 2.6)),
                 ((3.55, 2.6), (4.45, 2.6)), ((1.95, 4.65), (1.95, 3.25))):
        path(ax, [a, b])
    path(ax, [(6.05, 1.95), (6.05, 1.2), (11.0, 1.2)])
    box(ax, 15.6, 5.3, "Cảm biến\nPMS5003 (×k),\nDHT11, RTC DS1307", w=3.0, h=1.3, fc="white", fs=7.5)
    box(ax, 15.6, 2.6, "edgePredict(x)\ntra ở PM2.5 ∓ 3\n(1,3 µs)", w=3.0, h=1.3, fc="#d9ead3", fs=7.5)
    box(ax, 19.8, 2.6, "Mức quạt\nslew 5 %/s\n→ quạt BLDC", w=2.4, h=1.3, fc=GATE, fs=7.5)
    box(ax, 19.8, 5.3, "Bảng ngưỡng\n(khi thiếu\nđầu vào)", w=2.4, h=1.1, fc="white", fs=7.5)
    path(ax, [(13.0, 1.2), (15.6, 1.2), (15.6, 1.95)])
    path(ax, [(15.6, 4.65), (15.6, 3.25)])
    path(ax, [(17.1, 2.6), (18.6, 2.6)])
    path(ax, [(19.8, 4.75), (19.8, 3.25)])
    path(ax, [(19.8, 1.95), (19.8, 0.75), (14.4, 0.75), (14.4, 2.3)])
    ax.text(17.1, 0.5, "mức hiện tại quay lại làm đầu vào (vòng kín)", fontsize=7, ha="center", color="#1f4e79")
    ax.text(11.0, 1.45, "xuất C, nạp firmware", fontsize=7, ha="right", color="#555")
    save(fig, "ai_distill.png")


if __name__ == "__main__":
    fig_lstm_gru()
    fig_tree_boost()
    sw = fig_cost()
    fig_distill()
    print("ngưỡng chuyển mức trên đường bao:", sw)
    if "--selftest" in sys.argv:
        ref = [3, 18, 47, 87, 130]  # 3.7.2 của quyển
        assert len(sw) == len(ref) and all(abs(a - b) <= 1.5 for a, b in zip(sw, ref)), sw
        print("selftest OK")
