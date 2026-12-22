"""Bài đo tải máy chủ (mục 2.11.4): N nút ảo publish bản tin telemetry lên broker, đo độ trễ broker → CSDL của app.py,
thời gian phản hồi API dashboard và tải CPU của app.py. Chạy app.py riêng (cổng 8099, CSDL tạm) nên không đụng data/cotloc.db.

Chạy: .venv/bin/python server/load_test.py [--nodes 10 50 100] [--secs 60] [--period 10] → analysis/server_load_results.json
Mỗi nút ảo gửi mỗi `period` giây (mặc định 10 s, gấp 6 lần khoảng gửi thật 60 s của nút) để đo ở tải nặng hơn thực tế.
Cần mosquitto (broker/mosquitto.conf, cổng 1884); nếu cổng đã có broker thì dùng luôn.
"""
import argparse
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request

import numpy as np
import paho.mqtt.client as mqtt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
from app import read_secrets  # noqa: E402

PORT_HTTP, NODE0 = 8099, 1000


def port_open(p):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", p)) == 0


def cpu_ticks(pid):
    f = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
    return int(f[11]) + int(f[12])  # utime + stime


def run(n, secs, period, cl, db, app_pid):
    t0 = time.time()
    t_end = t0 + secs
    nxt = {k: time.time() + period * k / n for k in range(n)}  # rải đều thời điểm gửi
    seq, api_ms = 0, []
    c0, w0 = cpu_ticks(app_pid), time.time()
    last_api = 0
    while time.time() < t_end:
        now = time.time()
        for k in range(n):
            if now >= nxt[k]:
                seq += 1
                msg = {"node": NODE0 + k, "seq": seq, "ts": now, "pm1": 25, "pm25": 40, "pm10": 60, "pm25_out": 30, "co_mv": 440,  # như gateway
                       "temp": 29, "rh": 55, "pwm": 40, "mode": 1, "rpm": 880, "eta": 0.3, "flags": 0, "rssi": -70, "snr": 9, "rx": seq, "lost": 0}
                cl.publish(f"cotloc/{NODE0 + k}/telemetry", json.dumps(msg))
                nxt[k] += period
        if now - last_api >= 2:
            last_api = now
            t = time.time()
            urllib.request.urlopen(f"http://127.0.0.1:{PORT_HTTP}/api/nodes", timeout=5).read()
            api_ms.append(1000 * (time.time() - t))
        time.sleep(0.005)
    time.sleep(2)  # chờ bản tin cuối vào CSDL
    cpu = 100 * (cpu_ticks(app_pid) - c0) / os.sysconf("SC_CLK_TCK") / (time.time() - w0)
    rows = sqlite3.connect(db).execute("SELECT recv - ts FROM telemetry WHERE node >= ? AND node < ? AND ts >= ?", (NODE0, NODE0 + n, t0)).fetchall()
    lat = np.array([r[0] for r in rows]) * 1000
    return {"nodes": n, "sent": seq, "stored": len(lat), "msg_per_s": round(seq / secs, 2),
            "latency_ms_median": round(float(np.median(lat)), 1), "latency_ms_p95": round(float(np.percentile(lat, 95)), 1),
            "latency_ms_max": round(float(lat.max()), 1), "api_nodes_ms_median": round(float(np.median(api_ms)), 1),
            "api_nodes_ms_p95": round(float(np.percentile(api_ms, 95)), 1), "app_cpu_pct": round(cpu, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nodes", type=int, nargs="+", default=[10, 50, 100])
    ap.add_argument("--secs", type=float, default=60)
    ap.add_argument("--period", type=float, default=10)
    a = ap.parse_args()
    procs = []
    if not port_open(1884):
        procs.append(subprocess.Popen(["mosquitto", "-c", "broker/mosquitto.conf"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        time.sleep(1)
    assert not port_open(PORT_HTTP), f"cổng {PORT_HTTP} đang bận"
    tmp = tempfile.mkdtemp()
    db = os.path.join(tmp, "load.db")
    app = subprocess.Popen([sys.executable, os.path.join(HERE, "app.py"), "--port", str(PORT_HTTP), "--db", db],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    procs.append(app)
    try:
        for _ in range(100):
            if port_open(PORT_HTTP):
                break
            time.sleep(0.2)
        time.sleep(2)
        user, pw, port = read_secrets()
        cl = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="cotloc-loadtest")
        cl.username_pw_set(user, pw)
        cl.connect("127.0.0.1", port)
        cl.loop_start()
        res = [run(n, a.secs, a.period, cl, db, app.pid) for n in a.nodes]
        cl.loop_stop()
        for r in res:
            assert r["stored"] == r["sent"], f"mất bản tin: {r}"  # mọi bản tin đã gửi phải vào CSDL
        out = {"period_s": a.period, "secs_per_run": a.secs, "cpu_count": os.cpu_count(), "host": os.uname().machine,
               "note": "broker, app.py và máy phát tải chạy cùng một máy; độ trễ = thời điểm ghi CSDL − thời điểm publish",
               "runs": res}
        json.dump(out, open(os.path.join(ROOT, "analysis", "server_load_results.json"), "w"), ensure_ascii=False, indent=1)
        print(json.dumps(out, ensure_ascii=False, indent=1))
    finally:
        for p in procs:
            p.terminate()


if __name__ == "__main__":
    main()
