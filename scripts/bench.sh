#!/bin/sh
# Chạy bài log dài trên bàn thử, độc lập với terminal (nohup): broker MQTT, log MQTT và log serial 1 Hz của nút.
#   scripts/bench.sh start t5      # T5: quạt TẮT, 24 h (hai cảm biến cạnh nhau, chưa lọc)
#   scripts/bench.sh start t6      # T6: quạt 50%, 24 h (đủ module)
#   scripts/bench.sh start e1      # E1: bậc quạt 0–95 %, 180 s/bậc, lặp 3 lần (~57 phút); STEP=…, REP=… để đổi
#   scripts/bench.sh start t3      # T3: bậc quạt 0–95 %, 300 s/bậc (đo gió, ampe kìm ở mỗi bậc, ~31 phút)
#   scripts/bench.sh services      # chỉ bật broker + log MQTT + dashboard http://127.0.0.1:8080 (không đụng nút)
#   scripts/bench.sh status        # đang chạy gì, số dòng đã ghi
#   scripts/bench.sh stop          # dừng log (broker vẫn chạy để gateway publish tiếp)
#   scripts/bench.sh controller    # bật bộ điều khiển AI (server/controller.py, chọn Theo server trên dashboard) — KHÔNG tự bật cùng services
#   scripts/bench.sh controller-stop
#   scripts/bench.sh bridge         # cầu nối USB↔MQTT thay gateway (server/serial_bridge.py); reset nút về thủ công 0 %
#   scripts/bench.sh bridge-stop
# Sau khi xong: .venv/bin/python server/check_log.py data/node_....csv  (hoặc python3)
set -e
cd "$(dirname "$0")/.."
RUN=data/run; mkdir -p "$RUN"
PY=~/.platformio/penv/bin/python   # có pyserial
SECS=${SECS:-86400}
PORT=${PORT:-/dev/ttyACM0}

alive() { [ -f "$RUN/$1.pid" ] && kill -0 "$(cat "$RUN/$1.pid")" 2>/dev/null; }

services() {
  if ss -ltn | grep -q ':1884 '; then echo "broker: đã chạy"; else
    nohup mosquitto -c broker/mosquitto.conf > "$RUN/broker.log" 2>&1 & echo $! > "$RUN/broker.pid"; echo "broker: bật"; fi
  if pgrep -f server/log_mqtt.sh > /dev/null; then echo "log MQTT: đã chạy"; else
    nohup server/log_mqtt.sh > "$RUN/mqtt.log" 2>&1 & echo $! > "$RUN/mqtt.pid"; echo "log MQTT: bật"; fi
  if alive app || ss -ltn | grep -q ':8080 '; then echo "dashboard: đã chạy"; else
    nohup .venv/bin/python server/app.py > "$RUN/app.log" 2>&1 & echo $! > "$RUN/app.pid"; echo "dashboard: bật, http://127.0.0.1:8080"; fi
}

case "$1" in
services) services;;
start)
  TEST=$2
  case "$TEST" in
    t5) set -- "0:mark t5" "0:p 0";;
    t6) set -- "0:mark t6" "0:p 50";;
    # E1: bậc 0→20→40→60→80→95→0 %, mỗi bậc STEP s (gồm ~19 s tăng tốc vì giới hạn 5 %/s), lặp REP lần
    e1|t3)
      STEP=${STEP:-$([ "$TEST" = t3 ] && echo 300 || echo 180)}; REP=${REP:-$([ "$TEST" = t3 ] && echo 1 || echo 3)}
      set --; k=0; r=1
      while [ $r -le $REP ]; do
        for v in 0 20 40 60 80 95; do set -- "$@" "$k:mark $TEST r$r p$v" "$k:p $v"; k=$((k + STEP)); done; r=$((r + 1))
      done
      set -- "$@" "$k:mark $TEST end" "$k:p 0"; SECS=${SECS_OVERRIDE:-$((k + 60))};;
    *) echo "dùng: $0 start t5|t6|e1|t3   (e1/t3: STEP=giây mỗi bậc, REP=số lần lặp)"; exit 1;;
  esac
  services
  if alive serial; then echo "log serial: ĐANG CHẠY, dừng trước"; exit 1; fi
  if fuser "$PORT" > /dev/null 2>&1; then echo "LỖI: $PORT đang bị chiếm (Serial Monitor?)"; exit 1; fi
  nohup $PY server/log_serial.py "$PORT" "$SECS" "$@" > "$RUN/serial.log" 2>&1 & echo $! > "$RUN/serial.pid"
  sleep 2; cat "$RUN/serial.log"; echo "log serial: bật, $TEST, $SECS s, $# lệnh hẹn giờ";;
controller)
  services
  if alive controller; then echo "controller: đã chạy (pid $(cat "$RUN/controller.pid"))"; else
    nohup .venv/bin/python server/controller.py > "$RUN/controller.log" 2>&1 & echo $! > "$RUN/controller.pid"
    sleep 5; tail -1 "$RUN/controller.log"; echo "controller: bật (log data/controller.jsonl)"; fi;;
bridge)
  services
  if alive bridge; then echo "bridge: đã chạy (pid $(cat "$RUN/bridge.pid"))"; exit 0; fi
  if alive serial || fuser "$PORT" > /dev/null 2>&1; then echo "LỖI: $PORT đang bị chiếm (log serial / Serial Monitor?)"; exit 1; fi
  nohup .venv/bin/python server/serial_bridge.py "$PORT" > "$RUN/bridge.log" 2>&1 & echo $! > "$RUN/bridge.pid"
  sleep 3; cat "$RUN/bridge.log"; echo "bridge: bật";;
bridge-stop)
  alive bridge && kill "$(cat "$RUN/bridge.pid")" && echo "dừng bridge"; rm -f "$RUN/bridge.pid";;
controller-stop)
  alive controller && kill "$(cat "$RUN/controller.pid")" && echo "dừng controller"; rm -f "$RUN/controller.pid";;
stop)
  for n in serial mqtt; do alive $n && kill "$(cat "$RUN/$n.pid")" && echo "dừng $n"; rm -f "$RUN/$n.pid"; done
  pkill -f "mosquitto_sub -h 127.0.0.1" 2>/dev/null || true;;
status)
  for n in broker mqtt app serial controller bridge; do alive $n && echo "$n: chạy (pid $(cat "$RUN/$n.pid"))" || echo "$n: không chạy (từ script này)"; done
  ss -ltn | grep -q ':1884 ' && echo "cổng 1884: có broker"
  f=$(ls -t data/node_*.csv 2>/dev/null | head -1); [ -n "$f" ] && echo "$f: $(grep -vc '^#' "$f") dòng, sửa lúc $(date -r "$f" +%H:%M:%S)"
  echo "data/telemetry.jsonl: $(wc -l < data/telemetry.jsonl 2>/dev/null || echo 0) bản tin";;
*) sed -n '2,13p' "$0";;
esac
