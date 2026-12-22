"""Ghi CSV 1 Hz của nút qua USB ra file, thêm cột pc_unix (giờ máy tính, vì nút chưa có RTC).

Chạy: ~/.platformio/penv/bin/python server/log_serial.py [cổng] [số giây, 0 = chạy mãi] ["giây:lệnh" ...]
Ví dụ quạt theo bậc: ... /dev/ttyACM0 480 "0:p 25" "120:p 50" "240:p 75" "360:p 95" "475:p 0"
File: data/node_YYYYMMDD_HHMM.csv. Dòng '#' giữ nguyên làm log → pandas.read_csv(f, comment='#').
Mất cổng USB (rút dây, nút reset) thì ghi '#PC port lost' và tự mở lại.
"""
import os, sys, time
import serial

port = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0"
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 0
cmds = sorted((float(a.split(":", 1)[0]), a.split(":", 1)[1]) for a in sys.argv[3:])  # lệnh gửi cho nút theo thời điểm
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
os.makedirs(root, exist_ok=True)
path = os.path.join(root, time.strftime("node_%Y%m%d_%H%M.csv"))
HEADER = "ts_unix,pm1,pm25,pm10,pm25_out,co_mv,mq7_phase,temp_c,rh,pwm,rpm,mode"

t0 = time.time(); s = None
with open(path, "w", buffering=1) as f:
    f.write("pc_unix," + HEADER + "\n")
    print("log ->", os.path.relpath(path), flush=True)
    while not secs or time.time() - t0 < secs:
        try:
            if s is None:
                s = serial.Serial(port, 115200, timeout=1)
            while cmds and time.time() - t0 >= cmds[0][0]:
                c = cmds.pop(0)[1]; s.write((c + "\n").encode())
                f.write(f"#{time.time():.0f} #PC cmd {c}\n")
            line = s.readline().decode(errors="replace").strip()
        except (serial.SerialException, OSError):
            if s is not None:
                f.write(f"#PC port lost {time.time():.0f}\n")
            s = None; time.sleep(1); continue
        if not line or line.startswith("ts_unix"):
            continue
        if line.startswith("#"):
            f.write(f"#{time.time():.0f} {line}\n")
        elif line.count(",") == HEADER.count(","):
            f.write(f"{time.time():.3f},{line}\n")
