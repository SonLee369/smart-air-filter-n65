"""Backend giai đoạn G2 (bản đầu): MQTT → SQLite → API JSON + dashboard + gửi lệnh quạt.

Chạy:  .venv/bin/python server/app.py            # http://127.0.0.1:8080
       .venv/bin/python server/app.py --host 0.0.0.0   # cho máy khác trong LAN xem (lệnh quạt KHÔNG có đăng nhập!)

- Nhận cotloc/+/telemetry và cotloc/gw/status từ broker (tài khoản lấy từ firmware/include/secrets.h).
- Lưu vào data/cotloc.db (bảng telemetry). Lần đầu chạy, nạp lại data/telemetry.jsonl nếu có.
- GET  /api/nodes                 → mỗi nút: bản tin mới nhất + VN_AQI giờ (NowCast, QĐ 1459) + mức màu
- GET  /api/history?node=1&hours=24 → chuỗi thời gian
- POST /api/cmd {"node":1,"mode":"remote","pwm":60} → publish cotloc/1/cmd
- GET  /                          → dashboard (server/static/index.html)
"""
import argparse
import json
import os
import re
import sqlite3
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
import vn_aqi  # noqa: E402

FIELDS = ["node", "seq", "ts", "pm1", "pm25", "pm10", "pm25_out", "co_mv", "temp", "rh",
          "pwm", "mode", "rpm", "eta", "flags", "rssi", "snr", "rx", "lost"]
MODES = {"manual": 0, "auto": 1, "remote": 2}
# Hiệu chỉnh sơ bộ PM2.5 của PMS5003 theo trạm chuẩn Công viên Nhân Chính (2,5 km), 06/12/2026, 29 điểm 5 phút,
# RMSE kiểm định chéo ~8 µg/m³ (analysis/calib_ref.py). Gộp cả ảnh hưởng độ ẩm và khác vị trí. CSDL vẫn lưu số thô.
# PM10: k theo PM10 của trạm (RMSE ~18). PM1: trạm không đo → dùng chung k của PM2.5 [GIẢ ĐỊNH]. pm25_out (BGSY210):
# hiệu chuẩn chéo với PMS5003 khi quạt tắt (06/12 03:08, 5 phút, RH 84 %): PMS = 0,896·BGSY (KTC95 0,876–0,914)
# → k = 0,30 × 0,896 = 0,27 để "trước" = "sau" khi không lọc (analysis/calib_bg_crosscal_results.json). BGSY từng trôi ngoài trời.
# shortcut: một hệ số nhân, đo trong 2 đêm RH 81–94 %; thay bằng mô hình có RH sau khi có ≥ 7 ngày số liệu.
PM_K = {"pm25": 0.30, "pm10": 0.66, "pm1": 0.30, "pm25_out": 0.30}  # 13/12: cửa xả là PMS5003 thứ hai, cùng k cửa hút tới khi hiệu chuẩn chéo
PM25_K = PM_K["pm25"]


def cal(v, col="pm25"):
    return None if v is None else v * PM_K[col]


FLAG_NAMES = {1: "kẹt quạt", 2: "PMS5003 mất dữ liệu", 4: "PMS5003 cửa xả mất dữ liệu", 8: "DHT11 lỗi", 16: "không có RTC",
              32: "PMS5003 cửa xả lệch"}


# ---------- Lưu trữ ----------
class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        cols = ", ".join(f"{f} REAL" for f in FIELDS if f != "node")
        with self.lock:
            self.db.execute(f"CREATE TABLE IF NOT EXISTS telemetry (recv REAL NOT NULL, node INTEGER NOT NULL, {cols})")
            self.db.execute("CREATE INDEX IF NOT EXISTS idx_node_time ON telemetry(node, recv)")
            self.db.commit()

    def add(self, msg, recv=None):
        """msg: dict JSON từ gateway. Thời điểm đo = ts (NTP của gateway), không có thì dùng giờ nhận."""
        recv = recv or time.time()
        row = [recv] + [msg.get(f) for f in FIELDS]
        if row[3] is None:  # ts
            row[3] = recv
        with self.lock:
            self.db.execute(f"INSERT INTO telemetry (recv, {', '.join(FIELDS)}) VALUES ({', '.join('?' * (len(FIELDS) + 1))})", row)
            self.db.commit()

    def count(self):
        with self.lock:
            return self.db.execute("SELECT COUNT(*) FROM telemetry").fetchone()[0]

    def nodes(self):
        with self.lock:
            return [r[0] for r in self.db.execute("SELECT DISTINCT node FROM telemetry ORDER BY node")]

    def latest(self, node):
        with self.lock:
            cur = self.db.execute("SELECT * FROM telemetry WHERE node=? ORDER BY ts DESC LIMIT 1", (node,))
            r = cur.fetchone()
            return dict(zip([d[0] for d in cur.description], r)) if r else None

    def last_received(self, node):
        """Dùng đồng hồ server cho điều khiển trực tiếp vì RTC của nút có thể lệch."""
        with self.lock:
            cur = self.db.execute("SELECT * FROM telemetry WHERE node=? ORDER BY recv DESC, rowid DESC LIMIT 1", (node,))
            r = cur.fetchone()
            return dict(zip([d[0] for d in cur.description], r)) if r else None

    def history(self, node, since):
        with self.lock:
            cur = self.db.execute("SELECT ts, pm25, pm25_out, pm10, pwm, rpm, mode FROM telemetry "
                                  "WHERE node=? AND ts>=? ORDER BY ts", (node, since))
            names = [d[0] for d in cur.description]
            rows = [dict(zip(names, r)) for r in cur]
        for r in rows:  # giá trị đã hiệu chỉnh; <cột>_raw là số đo gốc
            for c in ("pm25", "pm25_out", "pm10"):
                r[c + "_raw"] = r[c]; r[c] = cal(r[c], c)
        return rows

    def hourly_means(self, node, col, now, hours=12):
        """[c1..c12]: trung bình theo giờ đồng hồ, c1 = giờ hiện tại (có thể chưa trọn), None = giờ không có số liệu."""
        h_now = int(now // 3600)
        with self.lock:
            rows = self.db.execute(f"SELECT CAST(ts/3600 AS INTEGER) h, AVG({col}) FROM telemetry "
                                   f"WHERE node=? AND ts>=? AND ts<? AND {col} IS NOT NULL GROUP BY h",
                                   (node, (h_now - hours + 1) * 3600, (h_now + 1) * 3600)).fetchall()
        m = dict(rows)
        return [m.get(h_now - i) for i in range(hours)]


    def recent_mean(self, node, col, now, minutes=10):
        """Trung bình `minutes` phút gần nhất (None nếu không có số liệu)."""
        with self.lock:
            return self.db.execute(f"SELECT AVG({col}) FROM telemetry WHERE node=? AND ts>? AND ts<=? AND {col} IS NOT NULL",
                                   (node, now - minutes * 60, now)).fetchone()[0]


def import_jsonl(store, path):
    """Nạp log cũ của server/log_mqtt.sh (mỗi dòng: giờ ISO, topic, JSON)."""
    n = 0
    with open(path) as f:
        for line in f:
            parts = line.split(" ", 2)
            if len(parts) != 3 or not parts[1].endswith("/telemetry"):
                continue
            try:
                recv = datetime.strptime(parts[0], "%Y-%m-%dT%H:%M:%S%z").timestamp()
                store.add(json.loads(parts[2]), recv)
                n += 1
            except (ValueError, json.JSONDecodeError):
                continue
    return n


# ---------- Tính toán cho API ----------
# Lần cuối controller.py (src "ai") gửi lệnh, theo nút. shortcut: chỉ trong RAM, mất khi khởi động lại app → web báo
# "AI không chạy" tới khi có lệnh kế tiếp (≤ 5 phút); lưu vào CSDL nếu cần lịch sử.
AI_LAST = {}


def node_summary(store, node, now=None):
    now = now or time.time()
    last = store.latest(node)
    if not last:
        return None
    pm25 = [cal(v) for v in store.hourly_means(node, "pm25", now)]
    pm10 = [cal(v, "pm10") for v in store.hourly_means(node, "pm10", now)]
    aqi = vn_aqi.aqi_hourly(pm25_12h=pm25, pm10_12h=pm10)
    band = vn_aqi.band(aqi)
    flags = int(last["flags"] or 0)
    return {
        "node": node, "last": last, "age_s": round(now - last["ts"]),
        "aqi": aqi, "aqi_band": band[0] if band else None, "aqi_rgb": band[1] if band else None,
        "pm25_cal": round(cal(last["pm25"]), 1) if last["pm25"] is not None else None, "pm25_k": PM25_K, "pm_k": PM_K,
        "cal": {c: (round(cal(last[c], c), 1) if last[c] is not None else None) for c in PM_K},
        "nowcast_pm25": round(vn_aqi.nowcast(pm25), 1) if vn_aqi.nowcast(pm25) is not None else None,
        "hours_with_data": sum(v is not None for v in pm25),
        "mode_name": {0: "thủ công", 1: "tự động", 2: "theo server"}.get(int(last["mode"] or 0)),
        "flags": [name for bit, name in FLAG_NAMES.items() if flags & bit],
        "ai_age_s": round(now - AI_LAST[node]) if node in AI_LAST else None,
    }


def build_cmd(body):
    """Kiểm tra lệnh từ dashboard/AI → (node, payload JSON) hoặc ValueError. Cùng luật với parseCmd ở gateway."""
    node = body.get("node")
    mode = body.get("mode")
    if not isinstance(node, int) or not 0 <= node <= 255:
        raise ValueError("node phải là số nguyên 0–255")
    if mode not in MODES:
        raise ValueError("mode phải là auto, manual hoặc remote")
    if mode == "auto":
        return node, json.dumps({"mode": "auto"})
    pwm = body.get("pwm")
    if not isinstance(pwm, int) or isinstance(pwm, bool) or not 0 <= pwm <= 100:
        raise ValueError("pwm phải là số nguyên 0–100 với manual/remote")
    return node, json.dumps({"mode": mode, "pwm": pwm})


# ---------- MQTT ----------
def read_secrets():
    s = open(os.path.join(ROOT, "firmware", "include", "secrets.h")).read()
    get = lambda k: re.search(rf'#define {k} "?([^"\s]+)"?', s).group(1)
    return get("MQTT_USER"), get("MQTT_PASS"), int(get("MQTT_PORT"))


def start_mqtt(store, state, host="127.0.0.1"):
    import paho.mqtt.client as mqtt
    user, pw, port = read_secrets()
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="cotloc-server")
    c.username_pw_set(user, pw)

    def on_connect(cl, _u, _f, rc, _p):
        state["mqtt"] = "connected" if rc == 0 else f"lỗi {rc}"
        cl.subscribe([("cotloc/+/telemetry", 0), ("cotloc/gw/status", 0)])

    def on_disconnect(_cl, _u, _f, rc, _p):
        state["mqtt"] = f"mất kết nối ({rc})"

    def on_message(_cl, _u, m):
        if m.topic == "cotloc/gw/status":
            state["gateway"] = m.payload.decode(errors="replace")
            return
        try:
            store.add(json.loads(m.payload))
        except (json.JSONDecodeError, sqlite3.Error) as e:
            print("bỏ bản tin lỗi:", m.topic, e, file=sys.stderr)

    c.on_connect, c.on_disconnect, c.on_message = on_connect, on_disconnect, on_message
    c.connect_async(host, port)
    c.loop_start()
    return c


# ---------- HTTP ----------
def make_handler(store, state, mqttc):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, obj, ctype="application/json; charset=utf-8"):
            data = obj if isinstance(obj, bytes) else json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path == "/":
                with open(os.path.join(HERE, "static", "index.html"), "rb") as f:
                    return self.send(200, f.read(), "text/html; charset=utf-8")
            if u.path == "/api/nodes":
                return self.send(200, {"mqtt": state["mqtt"], "gateway": state["gateway"], "server_time": time.time(),
                                       "nodes": [s for s in (node_summary(store, n) for n in store.nodes()) if s]})
            if u.path == "/api/history":
                try:
                    node = int(q.get("node", ["1"])[0])
                    hours = min(max(float(q.get("hours", ["24"])[0]), 0.1), 24 * 31)
                except ValueError:
                    return self.send(400, {"error": "node/hours không hợp lệ"})
                return self.send(200, store.history(node, time.time() - hours * 3600))
            self.send(404, {"error": "không có"})

        def do_POST(self):
            if urlparse(self.path).path != "/api/cmd":
                return self.send(404, {"error": "không có"})
            try:
                n = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(min(n, 1024)) or b"{}")
                node, payload = build_cmd(body)
            except (ValueError, json.JSONDecodeError, AttributeError) as e:
                return self.send(400, {"error": str(e)})
            if state["mqtt"] != "connected":
                return self.send(503, {"error": "chưa kết nối broker"})
            mqttc.publish(f"cotloc/{node}/cmd", payload)
            if body.get("src") == "ai":
                AI_LAST[node] = time.time()
            self.send(200, {"ok": True, "topic": f"cotloc/{node}/cmd", "payload": json.loads(payload),
                            "note": "lệnh tới nút kèm ACK của gói kế tiếp (≤ khoảng gửi LoRa)"})
    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--db", default=os.path.join(ROOT, "data", "cotloc.db"))
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.db), exist_ok=True)
    store = Store(a.db)
    old = os.path.join(ROOT, "data", "telemetry.jsonl")
    if store.count() == 0 and os.path.exists(old):
        print(f"nạp {import_jsonl(store, old)} bản tin từ {os.path.relpath(old)}")
    state = {"mqtt": "đang kết nối", "gateway": "chưa rõ"}
    mqttc = start_mqtt(store, state)
    srv = ThreadingHTTPServer((a.host, a.port), make_handler(store, state, mqttc))
    print(f"dashboard: http://{a.host}:{a.port}  (db {os.path.relpath(a.db)})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
