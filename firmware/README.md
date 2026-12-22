# Firmware giai đoạn 1 – bàn thử

Thiết kế bàn thử: [../giai_doan_1_ban_thu.md](../giai_doan_1_ban_thu.md). Một project PlatformIO, hai môi trường:

| Môi trường | Board | Mã nguồn |
|---|---|---|
| `node` | ESP32-S3-DevKitC-1 N16R8 | `src/node/main.cpp` |
| `gateway` | ESP32 DevKit 38 chân | `src/gateway/main.cpp` |

Phần dùng chung nằm trong `include/`: `frames.h` (giải mã khung PMS5003 và BGSY210), `packet.h` (gói LoRa 30 byte), `radio_cfg.h` (433,92 MHz, SF9, 14 dBm).

## Biên dịch, nạp, xem log

**Nút ESP32-S3, ESP-IDF 6.1.1** dùng `node_idf/` cho điều khiển hybrid. Từ `firmware/`, với cổng USB của nút ở `/dev/ttyACM0`, chạy

```bash
source ~/.espressif/tools/activate_idf_v6.1.1.sh
cd node_idf
idf.py build
idf.py -p /dev/ttyACM0 flash
```

Sau khi khởi động lại, chọn **Theo server** ở 0% trên dashboard để dùng AI của máy chủ hoặc `m auto` để tự điều khiển tại chỗ.

**Gateway ESP-IDF 6.1.1** dùng ESP32 DevKit 4 MB, SX1278 và `include/secrets.h` chung với PlatformIO. Kiểm tra `MQTT_HOST` là IPv4 hiện tại của máy chạy Mosquitto trên cùng mạng Wi-Fi. Từ thư mục `firmware/`, chạy:

```bash
source ~/.espressif/tools/activate_idf_v6.1.1.sh
cd gateway_idf
idf.py build
idf.py -p /dev/ttyUSB0 flash monitor
```

Khi chuyển từ PlatformIO, nạp đủ bootloader, bảng phân vùng và ứng dụng bằng `flash`. Theo dõi UART0 ở 115200 baud. Gateway sẵn sàng khi có `#LORA init 0`, `#WIFI ok` và `#MQTT connected`. Dòng `#RX` xuất hiện khi nhận gói từ nút. Thoát monitor bằng Ctrl+]. Dự án `node_idf/` dành cho nút ESP32-S3.

**Arduino IDE:** mở `node_arduino/node_arduino.ino` hoặc `gateway_arduino/gateway_arduino.ino` (hướng dẫn chọn board và thư viện ở đầu file). Đây là bản sao của `src/*/main.cpp` và các header trong `include/`; chỉ sửa `src/` và `include/`, rồi chạy `./sync_arduino.sh`.

```bash
cp include/secrets.example.h include/secrets.h   # điền Wi-Fi và MQTT cho gateway
pio run -e node -t upload
pio run -e gateway -t upload
pio device monitor -e node > log_$(date +%Y%m%d_%H%M).csv
```

Kiểm thử bộ giải mã khung trên máy tính:
```bash
g++ -std=c++17 -Iinclude test/test_host.cpp -o /tmp/t && /tmp/t
```

## Đầu ra của nút

- **CSV 1 Hz:** `ts_unix,pm1,pm25,pm10,pm25_out,co_mv,mq7_phase,temp_c,rh,pwm,rpm,mode`. Ô trống nghĩa là cảm biến chưa có dữ liệu, hoặc dữ liệu quá 5 s.
- **Dòng `#`:** log, đọc bằng `pandas.read_csv(f, comment='#')`.
  - `#STAT` mỗi 60 s: số khung PMS/BGSY đúng trên tổng, số gói LoRa được ACK trên số đã gửi. Dùng cho bài T1.
  - `#LORA,seq,ack,rtt_ms,toa_ms,ack_rssi,ack_snr` sau mỗi lần gửi. Dùng cho R1 và R2.
- **Gateway** in `#RX,node,seq,rssi,snr,rx,lost` và publish JSON lên `cotloc/<node>/telemetry`. PDR = rx / (rx + lost).

## Lệnh serial

| Lệnh | Nút | Gateway |
|---|---|---|
| `p 50` | Đặt quạt 50% (tăng dần, soft-start), chuyển sang chế độ thủ công | |
| `m auto` / `m manual` | Bật bộ điều khiển dự phòng / về thủ công | |
| `s` | Xóa khóa kẹt quạt | |
| `probe` | Thả nổi chân PWM motor (GPIO46) và đọc mức logic: 0 = motor không tự kéo lên | |
| `fg` | 64 khoảng cách sườn FG gần nhất (min/p50/max): đều nhau = tín hiệu sạch, toàn 0 = không có xung | |
| `t 1764720000` | Đặt RTC (lấy giá trị từ `date +%s`) | |
| `i 25` | Khoảng gửi LoRa (s); tự nâng lên mức tối thiểu ứng với chu kỳ hoạt động 1% | |
| `sf 7` | Đổi SF. **Phải đổi ở cả hai đầu** | Có |
| `raw` | In từng byte thô của BGSY210, để xác nhận khung `42 4D H L CS` | |

Nút bấm (GPIO6) bật/tắt quạt, chuyển về thủ công và xóa khóa kẹt.

**Khởi động và watchdog:** dòng đầu `#BOOT node phase1 reset=<lý do>`: `power-on`, `usb` (nạp/reset qua USB) là bình thường; `brownout` (sụt áp), `panic` (lỗi phần mềm), `task-wdt` (vòng loop treo > 10 s, watchdog tự reset) là có lỗi. Ngày 03/12 nút từng treo hẳn một lần, nên đã thêm watchdog 10 s.

## Chế độ quạt và lệnh từ server

| `mode` | Tên | Ai quyết định mức quạt |
|---|---|---|
| 0 (M) | Thủ công | Lệnh `p`, nút bấm, hoặc lệnh `manual` từ MQTT. Mặc định khi khởi động (`BOOT_MODE`; đổi thành `MODE_AUTO` khi lắp cột) |
| 1 (A) | Tự động tại chỗ | ESP-IDF hybrid tính mỗi giây theo PM2.5 cửa hút đã hiệu chỉnh. |
| 2 (R) | Theo server | ESP-IDF hybrid giới hạn mức server theo số đo tại chỗ. Sau 15 phút không có lệnh, nút tự về chế độ 1. |

**Nút ESP-IDF** mặc định dùng `ctl hybrid` cho A và R. Dưới 25 µg/m³ đặt 0% kể cả khi nhận lệnh cao qua LoRa. Từ 25/50/80/150 µg/m³ đặt 40/60/80/95%. Hạ bậc dưới 147/77/47, tắt dưới 25. Máy chủ chỉ nâng tối đa một bậc đến 80%. Cây `du` (dự báo 15 phút, lệnh `du on|off`) chỉ nâng khi quạt đang chạy, không bật quạt dưới 25. Khi đang tắt và PM2.5 từ 25 đến dưới 28, nếu cây chưa chọn 40% hoặc thiếu đầu vào của cây, chờ ba nhịp liên tiếp để tránh bật do dao động. Từ 28 trở lên tăng ngay. Tốc độ thực vẫn theo dốc PWM khoảng 5 điểm phần trăm mỗi giây. Mất dữ liệu cửa hút thì giữ đích trước đó. Lệnh `ctl edge` và `ctl bang` dùng cho đo đối chứng, kết thúc chọn lại `ctl hybrid`.

Gửi lệnh (gateway nhận, gửi kèm ACK của gói kế tiếp nên trễ tối đa bằng khoảng gửi LoRa, 25–60 s):
```bash
mosquitto_pub -h 127.0.0.1 -p 1884 -u gw1 -P <MQTT_PASS> -t cotloc/1/cmd -m '{"mode":"remote","pwm":60}'
mosquitto_pub -h 127.0.0.1 -p 1884 -u gw1 -P <MQTT_PASS> -t cotloc/1/cmd -m '{"mode":"auto"}'
mosquitto_pub -h 127.0.0.1 -p 1884 -u gw1 -P <MQTT_PASS> -t cotloc/1/cmd -m '{"mode":"manual","pwm":0}'
```
Gateway giữ một lệnh mới nhất cho mỗi nút và gửi đúng một lần; nếu ACK mất, server kiểm tra trường `mode`/`pwm` trong telemetry và gửi lại. Server ở chế độ `remote` phải gửi lại lệnh ít nhất mỗi 10 phút.

**Phát hiện kẹt quạt:** duty ≥ 15%, đã hết dốc tăng mà FG không có xung 5 s liền → tắt quạt, in `#FAN_STALL`, bật cờ `F_FAN_STALL` trong gói LoRa, TFT báo đỏ. Cũng xảy ra khi mất nguồn 24 V hoặc đứt dây FG.

## Bài thử ↔ cách chạy

| Bài | Cách làm |
|---|---|
| T1 | Cắm từng module, xem `#STAT`; yêu cầu đúng ≥ 99% |
| T2 | Đo dây nhiệt MQ-7: 60 s pha HI, 90 s pha LO (cột `mq7_phase`) |
| T3 | `p 25`, `p 50`, `p 75`, `p 100`, mỗi mức 60 s. Ghi dòng 24 V bằng ampe kìm và lưu lượng gió bằng máy đo gió |
| T4 | `p 25`, dùng que gỗ giữ cánh quạt → sau ~5 s có `#FAN_STALL`; `s` để xóa |
| T5 | `scripts/bench.sh start t5` (quạt tắt, 24 h), hai cảm biến cạnh nhau, chưa gắn lọc → SV3 hồi quy, sửa `CAL_A`/`CAL_B` |
| T6 | `scripts/bench.sh start t6` (quạt 50%, 24 h); xong chạy `server/check_log.py`: không có `#BOOT`, không có lỗ > 2 s |
| R1/R2 | `i 10` + `sf 7`, hoặc `i 25` + `sf 9`; mỗi điểm 50 gói; lưu log của cả nút và gateway |
| R3 | Bật broker (mục 4 bên dưới), rồi `mosquitto_sub -h 127.0.0.1 -p 1884 -u gw1 -P <pass> -t 'cotloc/#' -v` |

## Hằng số cần hiệu chuẩn (đầu `src/node/main.cpp`)

`DIV_MQ7`: đo lại điện trở chia áp thật. `CAL_A`, `CAL_B`: lấy từ T5. `MQ7_DUTY_LO`: chỉnh theo kết quả T2.

## Lưu ý phần cứng trước khi cấp điện

1. **Motor BLDC 3 chân 24 V** (VCC, GND, PWM←GPIO46, FG→GPIO41; nên thêm kéo lên 4,7 kΩ lên 3,3 V và lọc RC 1 kΩ + 100 nF), nguồn tổ ong 24 V. GND nguồn 24 V phải nối chung GND ESP32. Lệnh `probe` cho thấy motor không tự kéo chân PWM lên, nên nối thẳng GPIO46 được. Duty tối đa 95% vì ở 100% driver motor dừng. GPIO46 là chân strapping: nếu motor kéo nó lên cao khi đang nạp firmware, việc nạp có thể lỗi → rút dây PWM rồi nạp lại.
2. **Luôn gắn anten SX1278 trước khi phát.**
3. Trên DevKitC-1 **v1.0**, đèn RGB nối GPIO48, cũng là chân SDA của TFT. Trên v1.1 đèn nối GPIO38, cũng là chân CS của TFT. Đèn có thể nháy màu linh tinh, nhưng không làm hỏng TFT `[CẦN KIỂM CHỨNG trên board thật]`.
4. **Broker MQTT của project** (không cần sudo, cổng 1884, bắt buộc mật khẩu): `cd .. && mosquitto -c broker/mosquitto.conf`. Tạo/đổi tài khoản: `mosquitto_passwd -b broker/passwd gw1 <MQTT_PASS>`. Laptop và gateway phải cùng mạng Wi-Fi 2,4 GHz; `MQTT_HOST` = IP laptop (`hostname -I`), IP do DHCP cấp nên có thể đổi.

## Chưa làm ở giai đoạn 1 (để G2)

- Chia việc thành các task FreeRTOS.
- Mã hóa payload LoRa.
- OLED ở gateway.
- Tính ppm CO (cần hiệu chuẩn R0).
- VN_AQI đầy đủ (NowCast) ở server: hàm có sẵn trong `server/vn_aqi.py`, chưa nối vào luồng dữ liệu.
- Đo độ trễ đầu–cuối theo đồng hồ chung (hiện chỉ đo RTT LoRa).
