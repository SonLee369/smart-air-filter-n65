"""Bài EX1: sinh lệnh hẹn giờ "giây:lệnh" cho server/log_serial.py; in tổng số giây ra stderr.
Mỗi lần chạy MỘT lượt (hỏi người dùng trước mỗi lượt):
  a <doc|xung> <on|off> – phần A: phát lại PM2.5 (đã hiệu chỉnh) bằng 'inj'. Vòng hở: quạt không ảnh hưởng PM phát lại,
      nên chỉ kiểm thử QUYẾT ĐỊNH, không đo hiệu quả làm sạch. Dốc ~17 phút, xung ~10 phút.
  r <1|2|3> <on|off> – phần B trong phòng < 10 m³: KB1 bằng nhang 10 phút + thông gió 5 phút; 'du reset' đầu lượt
      làm phẳng lịch sử 15 phút của lớp du (coi như nền ổn định) để các lượt so được với nhau.
Chạy: eval ".venv/bin/python server/log_serial.py /dev/ttyACM0 <tổng giây> $(.venv/bin/python experiments/ex1_seq.py a doc on)"
"""
import math
import time

H = time.localtime().tm_hour


def ramp():  # 120 s nền 10, dốc 10→120 trong 480 s, giữ 120 s, giảm mũ về 10 trong 300 s
    v = [10] * 12 + [10 + 110 * i / 48 for i in range(48)] + [120] * 12
    return v + [10 + 110 * math.exp(-i / 8) for i in range(1, 31)]  # mỗi phần tử = 10 s


def pulse():  # 120 s nền, vọt lên 150 trong ~30 s (bước 5 s), giảm mũ τ 120 s trong 480 s
    v = [(t, 10) for t in range(0, 120, 10)]
    v += [(120 + 5 * i, x) for i, x in enumerate([20, 35, 60, 100, 150, 150])]
    return v + [(150 + 10 * i, 10 + 140 * math.exp(-10 * i / 120)) for i in range(1, 49)]


def run_a(shape, du):  # một lượt phần A
    pts = [(10 * i, x) for i, x in enumerate(ramp())] if shape == "doc" else pulse()
    n = f"A_{shape}_du{du}"
    out = [(0, "m auto"), (1, "ctl hybrid"), (2, f"du {du}"), (3, f"mark {n}_batdau")]
    out += [(5 + dt, f"inj {x:.1f} 0 {H}") for dt, x in pts]
    t = 5 + pts[-1][0] + 10
    out += [(t, "du"), (t + 1, "inj off"), (t + 2, f"mark {n}_ket"), (t + 3, "du on")]
    return out, t + 8


def run_r(k, du):  # một lượt KB1 bằng nhang trong phòng < 10 m³ (21/12): 10 phút đo + 5 phút thông gió
    n = f"R{k}_du{du}"
    return [(0, "m auto"), (1, "ctl hybrid"), (2, f"du {du}"), (3, "du reset"), (4, f"mark {n}_batdau"),
            (60, f"mark {n}_nhang1"), (180, f"mark {n}_nhang2"), (300, f"mark {n}_nhang3"),  # người vận hành thắp nén
            (420, f"mark {n}_dap"),                       # dập cả 3 nén, mang ra khỏi phòng
            (595, "du"), (600, f"mark {n}_ket"), (602, "p 95"),  # mở cửa thông gió, quạt tối đa; đóng cửa ở 870 s
            (900, "m auto"), (901, "du on")], 905


if __name__ == "__main__":
    import sys
    a = sys.argv[1:]
    s, total = run_a(a[1], a[2]) if a[0] == "a" else run_r(int(a[1]), a[2])
    assert all(x[0] <= y[0] for x, y in zip(s, s[1:])), "lệnh phải theo thứ tự thời gian"
    print(" ".join(f'"{t}:{c}"' for t, c in s))
    print(total, file=sys.stderr)
