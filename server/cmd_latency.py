"""Đo trễ lệnh trang giám sát → nút (TC5): gửi lệnh qua POST /api/cmd của app.py giống nút bấm trên trang giám sát,
đọc cổng serial của nút tới dòng '#CMD_RX' (firmware node_idf từ 14/12/2026). Hai mốc cùng đồng hồ máy tính.

Cần: scripts/bench.sh services đang chạy, gateway nối MQTT, nút cắm USB (không chạy log_serial/bridge cùng lúc).
Chạy: ~/.platformio/penv/bin/python server/cmd_latency.py [cổng] [số lệnh] [giây giữa hai lệnh]
Ra: analysis/cmd_latency_results.json (trễ từng lệnh, trung vị, lớn nhất, số lệnh không tới trong 10 s)
"""
import json
import os
import statistics
import sys
import time
import urllib.request

import serial

PORT = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0"
N = int(sys.argv[2]) if len(sys.argv) > 2 else 10
GAP = float(sys.argv[3]) if len(sys.argv) > 3 else 30
API = "http://127.0.0.1:8080/api/cmd"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "analysis", "cmd_latency_results.json")


def post(pwm):
    req = urllib.request.Request(API, data=json.dumps({"node": 1, "mode": "manual", "pwm": pwm}).encode(),
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=5).read()


s = serial.Serial(PORT, 115200, timeout=0.05)  # mở cổng có thể reset nút: chờ nút khởi động xong
time.sleep(8)
s.reset_input_buffer()
res = []
for i in range(N):
    pwm = 20 if i % 2 == 0 else 40  # đổi mức mỗi lần để nhận ra lệnh mới
    t0 = time.time()
    post(pwm)
    dt = None
    while time.time() - t0 < 10:
        line = s.readline().decode(errors="replace").strip()
        if line.startswith("#CMD_RX") and line.endswith(f" {pwm}"):
            dt = time.time() - t0
            break
    res.append(None if dt is None else round(dt, 3))
    print(f"lệnh {i + 1}/{N}: {pwm}% → {'không tới' if dt is None else f'{dt:.3f} s'}", flush=True)
    time.sleep(max(0.0, GAP - (time.time() - t0)))
post(0)
ok = [r for r in res if r is not None]
R = {"n": N, "received": len(ok), "latency_s": res,
     "median_s": round(statistics.median(ok), 3) if ok else None, "max_s": max(ok) if ok else None}
json.dump(R, open(OUT, "w"), ensure_ascii=False, indent=1)
print(json.dumps(R, ensure_ascii=False))
