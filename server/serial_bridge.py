"""Cầu nối USB ↔ MQTT thay gateway khi không có LoRa: nút cắm USB vào PC, số liệu vẫn lên dashboard.

- Đọc CSV 1 Hz của nút (cùng định dạng log_serial.py), mỗi PERIOD giây publish dòng mới nhất lên
  cotloc/<node>/telemetry với cùng khóa JSON như gateway (rssi/snr/eta/flags = null vì không qua LoRa).
- Nghe cotloc/<node>/cmd (lệnh từ web/controller) → lệnh serial: auto → "m auto"; manual/remote → "p <pwm>".
  shortcut: nút chưa có lệnh serial cho chế độ R nên "remote" chạy như thủ công (không có sàn an toàn);
  muốn giữ sàn thì thêm "m remote" vào firmware.
- Ghi kèm CSV data/node_YYYYMMDD_HHMM.csv như log_serial.py.
Mở /dev/ttyACM0 sẽ reset nút về thủ công 0 %. Tắt cầu nối khi gateway chạy lại (tránh ghi đôi).

Chạy: .venv/bin/python server/serial_bridge.py [cổng] [chu kỳ giây]     Tự kiểm: ... --selftest
"""
import json, os, sys, time

HEADER = "ts_unix,pm1,pm25,pm10,pm25_out,co_mv,mq7_phase,temp_c,rh,pwm,rpm,mode"
NODE = 1


def parse(line, seq, now):
    """Dòng CSV của nút → dict JSON như gateway, hoặc None nếu dòng hỏng."""
    v = line.split(",")
    if len(v) != HEADER.count(",") + 1:
        return None
    try:
        num = lambda s, f=int: f(s) if s != "" else None
        ts = num(v[0])
        return {"node": NODE, "seq": seq, "ts": ts if ts and ts > 1735689600 else int(now),
                "pm1": num(v[1]), "pm25": num(v[2]), "pm10": num(v[3]), "pm25_out": num(v[4]), "co_mv": num(v[5]),
                "temp": num(v[7], float), "rh": num(v[8]), "pwm": int(v[9]), "mode": int(v[11]), "rpm": int(v[10]),
                "eta": None, "flags": None, "rssi": None, "snr": None, "rx": seq + 1, "lost": 0}
    except ValueError:
        return None


def to_serial(payload):
    """JSON lệnh (cùng luật build_cmd của app.py) → lệnh serial của nút, hoặc None."""
    c = json.loads(payload)
    if c.get("mode") == "auto":
        return "m auto"
    pwm = c.get("pwm")
    if c.get("mode") in ("manual", "remote") and isinstance(pwm, int) and 0 <= pwm <= 100:
        return f"p {pwm}"
    return None


def selftest():
    d = parse("1796951923,27,46,55,28,473,1,28.5,53,47,1250,1", 3, 1.8e9)
    assert d["ts"] == 1796951923 and d["pm25"] == 46 and d["temp"] == 28.5 and d["pwm"] == 47 and d["mode"] == 1
    d = parse(",27,46,55,,473,1,,,0,0,0", 0, 1.8e9)
    assert d["ts"] == 1800000000 and d["pm25_out"] is None and d["temp"] is None and d["rh"] is None
    assert parse("ts_unix,pm1", 0, 0) is None and parse("a,b,c,d,e,f,g,h,i,j,k,l", 0, 0) is None
    assert to_serial('{"mode":"auto"}') == "m auto" and to_serial('{"mode":"remote","pwm":40}') == "p 40"
    assert to_serial('{"mode":"manual","pwm":101}') is None
    print("selftest ok")


def main():
    import queue, re, serial
    import paho.mqtt.client as mqtt
    port = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0"
    period = float(sys.argv[2]) if len(sys.argv) > 2 else 10
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    sec = open(os.path.join(root, "firmware", "include", "secrets.h")).read()
    get = lambda k: re.search(rf'#define {k} "?([^"\s]+)"?', sec).group(1)
    cmds = queue.Queue()
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="cotloc-serial-bridge")
    c.username_pw_set(get("MQTT_USER"), get("MQTT_PASS"))
    c.on_connect = lambda cl, *_: cl.subscribe(f"cotloc/{NODE}/cmd")
    c.on_message = lambda _c, _u, m: cmds.put(m.payload)
    c.connect_async("127.0.0.1", int(get("MQTT_PORT"))); c.loop_start()

    os.makedirs(os.path.join(root, "data"), exist_ok=True)
    path = os.path.join(root, "data", time.strftime("node_%Y%m%d_%H%M.csv"))
    seq, last, s = 0, None, None
    with open(path, "w", buffering=1) as f:
        f.write("pc_unix," + HEADER + "\n")
        print("cầu nối:", port, "→ MQTT, log ->", os.path.relpath(path), flush=True)
        while True:
            try:
                if s is None:
                    s = serial.Serial(port, 115200, timeout=1)
                while not cmds.empty():
                    raw = cmds.get()
                    try:
                        cmd = to_serial(raw)
                    except (ValueError, AttributeError):
                        cmd = None
                    if cmd:
                        s.write((cmd + "\n").encode())
                    f.write(f"#{time.time():.0f} #PC cmd {cmd or 'bỏ: ' + raw.decode(errors='replace')}\n")
                    print("lệnh:", cmd, flush=True)
                line = s.readline().decode(errors="replace").strip()
            except (serial.SerialException, OSError):
                if s is not None:
                    f.write(f"#PC port lost {time.time():.0f}\n")
                s = None; time.sleep(1); continue
            if not line or line.startswith("ts_unix"):
                continue
            if line.startswith("#"):
                f.write(f"#{time.time():.0f} {line}\n"); continue
            now = time.time()
            d = parse(line, seq, now)
            if d is None:
                continue
            f.write(f"{now:.3f},{line}\n")
            if last is None or now - last >= period:
                c.publish(f"cotloc/{NODE}/telemetry", json.dumps(d))
                seq += 1; last = now


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
