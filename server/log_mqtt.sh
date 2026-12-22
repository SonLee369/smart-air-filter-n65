#!/bin/sh
# Ghi mọi bản tin telemetry từ broker vào data/telemetry.jsonl (mỗi dòng: giờ nhận UTC ISO, topic, JSON).
# Tài khoản MQTT lấy từ firmware/include/secrets.h, đưa cho mosquitto_sub qua file cấu hình quyền 600
# để mật khẩu không lộ trên dòng lệnh (ps). Chạy: server/log_mqtt.sh   (dừng: Ctrl+C)
set -e
cd "$(dirname "$0")/.."
S=firmware/include/secrets.h
get() { sed -n "s/^#define $1 \"\{0,1\}\([^\" ]*\).*/\1/p" "$S"; }
CFG=$(mktemp -d); trap 'rm -rf "$CFG"' EXIT
umask 077
printf -- '-u %s\n-P %s\n' "$(get MQTT_USER)" "$(get MQTT_PASS)" > "$CFG/mosquitto_sub"
mkdir -p data
echo "log -> data/telemetry.jsonl (broker 127.0.0.1:$(get MQTT_PORT))"
XDG_CONFIG_HOME="$CFG" mosquitto_sub -h 127.0.0.1 -p "$(get MQTT_PORT)" -t 'cotloc/+/telemetry' -F '%I %t %p' >> data/telemetry.jsonl
