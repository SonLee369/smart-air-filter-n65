#!/bin/sh
# Tạo lại bản Arduino IDE từ mã PlatformIO: giữ khối hướng dẫn đầu .ino (đến dòng trống đầu tiên), nối main.cpp, chép header.
# Chỉ sửa src/*/main.cpp và include/*.h, rồi chạy: ./sync_arduino.sh
set -e
cd "$(dirname "$0")"
for t in node gateway; do
  d=${t}_arduino; ino=$d/$d.ino
  sed '/^$/q' "$ino" > "$ino.tmp" && cat src/$t/main.cpp >> "$ino.tmp" && mv "$ino.tmp" "$ino"
  cp include/packet.h include/radio_cfg.h include/control.h $d/
done
cp include/frames.h node_arduino/
[ -f include/secrets.h ] && cp include/secrets.h gateway_arduino/
echo "OK: node_arduino, gateway_arduino đã đồng bộ"
