# Cột hút bụi thông minh: hướng dẫn chạy và kiểm thử

Nút ESP32-S3 đo PM2.5 ở cửa hút và điều khiển quạt. Gateway ESP32 chuyển số đo và lệnh qua LoRa và Wi-Fi. Máy tính chạy Mosquitto, trang giám sát, SQLite và bộ điều khiển XGBoost cho nút 1.

Các lệnh dùng Bash, chạy từ thư mục `~/thesis-finally`. Nếu hệ thống đã cài đặt xong, bắt đầu từ mục ngay bên dưới. Cài mới thì xem [cài đặt lần đầu](#cài-đặt-lần-đầu). Không có phần cứng thì chuyển thẳng đến [kiểm thử không cần phần cứng](#kiểm-thử-không-cần-phần-cứng).

Muốn hiểu mã nguồn mà không cần biết lập trình, đọc [giải thích firmware](firmware/phan_tich_firmware.md) và [giải thích phần AI](analysis/phan_tich_AI_data_training_.md).

## Khởi động hằng ngày

1. Gắn ăng-ten LoRa cho cả hai thiết bị, cố định quạt và để trống khu vực cánh quạt. Cấp nguồn cho gateway, nút và quạt. Khi chạy bình thường qua LoRa thì không bắt buộc cắm USB.
2. Khởi động các dịch vụ và bộ điều khiển trên máy tính.

   ```bash
   cd ~/thesis-finally
   ./scripts/bench.sh controller
   ./scripts/bench.sh status
   curl -fsS http://127.0.0.1:8080/api/nodes | .venv/bin/python -m json.tool
   ```

3. Mở [trang giám sát](http://127.0.0.1:8080). Cần thấy `mqtt` = `connected`, `gateway` = `online` và số đo mới từ nút 1. Gói đầu tiên có thể mất khoảng một phút. Kiểm tra `last.seq` có tăng không, vì trang giám sát có thể đang hiện số liệu cũ lưu trên đĩa.
4. Chọn nút 1, kéo thanh trượt về **0%** rồi bấm **Theo server**. Quạt có thể chạy ngay nếu PM2.5 đang cao. Chờ một gói mới có `last.mode` = **2**. Làm lại bước này mỗi khi nút khởi động lại.
5. Xem quyết định của bộ điều khiển và gói số đo tiếp theo. Bấm **Ctrl+C** để thoát phần xem nhật ký; các dịch vụ nền vẫn chạy.

   ```bash
   tail -n 2 -F data/controller.jsonl data/telemetry.jsonl
   ```

**Thế nào là đạt:** bộ điều khiển ghi `policy: hybrid` và `action: send` hoặc `hold`. Khi PM2.5 cửa hút hợp lệ và giữ dưới 25 µg/m³, nhật ký phải có `reason: good_off` với mức đích 0%, sau đó gói số đo có `pwm: 0` và `rpm: 0`. Yêu cầu HTTP thành công chỉ cho biết máy chủ đã nhận lệnh, chưa cho biết quạt đã làm theo.

| Nút bấm trên trang giám sát | Chế độ | Hoạt động |
|---|---|---|
| **Thủ công** | 0 | Chạy theo thanh trượt. Nút luôn khởi động ở chế độ này, mức 0%. |
| **Tự động (dự phòng)** | 1 | Nút tự điều khiển quạt, kể cả khi không có máy tính. |
| **Theo server** | 2 | Máy chủ được nâng mức mà nút tự chọn, trong giới hạn của chế độ hybrid. |

Ở chế độ 0 và 1, bộ điều khiển đứng chờ. Ở chế độ 2, nếu 15 phút không có lệnh từ xa, nút tự về chế độ 1.

### Dừng quạt hoặc khởi động lại bộ điều khiển

Để quạt tắt hẳn, chạy `./scripts/bench.sh controller-stop`, kéo thanh trượt về **0%** và bấm **Thủ công**. Kiểm tra có gói mới với chế độ 0, PWM 0 và RPM 0. Nếu chỉ dừng bộ điều khiển, nút vẫn tự điều khiển quạt. Khi mất kết nối LoRa, gõ `p 0` trong [cổng serial của nút](#thử-quạt-thật).

Sau khi sửa `server/controller.py`, khởi động lại bằng các lệnh dưới đây rồi kiểm tra lại chế độ.

```bash
./scripts/bench.sh controller-stop
./scripts/bench.sh controller
```

`./scripts/bench.sh services` khởi động broker, bộ ghi MQTT và trang giám sát, không bật thêm bộ điều khiển. `./scripts/bench.sh stop` dừng bộ ghi serial và MQTT, và có thể dừng cả các phiên `mosquitto_sub` khác trên máy; broker, trang giám sát và bộ điều khiển vẫn chạy.

## Cài đặt lần đầu

### Máy tính

Hệ thống đang dùng Linux, Python 3.14 và ESP-IDF 6.1.1. Nếu `.venv` có sẵn vẫn chạy tốt thì giữ nguyên. Với máy Ubuntu mới, tải mã nguồn về rồi cài các công cụ và gói Python mà hướng dẫn này cần.

```bash
git clone https://github.com/SonLee369/smart-air-filter-n65 ~/thesis-finally
```

```bash
cd ~/thesis-finally
sudo apt install python3-venv g++ curl iproute2 procps psmisc mosquitto mosquitto-clients
python3 -m venv .venv
.venv/bin/python -m pip install 'paho-mqtt>=2,<3' pyserial numpy pandas matplotlib scikit-learn xgboost
mkdir -p data/run
```

Danh sách gói đầy đủ cho phần nghiên cứu nằm trong [requirements.lock.txt](requirements.lock.txt). Trước khi chạy AI, kiểm tra các tệp mô hình.

```bash
ls -lh analysis/g2_control_results.json analysis/models/xgb_h1{,_meta}.json
.venv/bin/python -c 'import paho.mqtt.client, serial, xgboost, numpy'
```

Nếu thiếu tệp mô hình, lấy lại từ bản sao lưu của dự án. Khi có dữ liệu huấn luyện, lệnh `.venv/bin/python analysis/d3_baseline.py` tạo lại được hai tệp XGBoost. Lệnh này ghi đè mô hình, kết quả D3 và hình đang có, nên hãy sao lưu trước khi huấn luyện lại. Tệp kết quả G2 phải khôi phục riêng.

Thư mục `data/` không có trong repo. Lệnh sau tải dữ liệu huấn luyện về `data/raw/`:

```bash
.venv/bin/python server/fetch_d1.py
```

### Wi-Fi và MQTT

Dùng một mạng tin cậy, trong đó gateway kết nối được tới máy tính qua cổng TCP **1884**. Trang giám sát không có đăng nhập, vì vậy hãy giữ nó ở địa chỉ mặc định, chỉ mở được trên chính máy này.

```bash
ip -brief -4 address
cp -n firmware/include/secrets.example.h firmware/include/secrets.h
chmod 600 firmware/include/secrets.h
```

Sửa `firmware/include/secrets.h` trên máy. Giữ nguyên tên các macro và khoảng trắng.

| Mục | Giá trị |
|---|---|
| `WIFI_SSID`, `WIFI_PASS` | Tên và mật khẩu Wi-Fi 2,4 GHz cho gateway |
| `MQTT_HOST` | Địa chỉ IPv4 của máy tính trong mạng đó |
| `MQTT_PORT` | Số nguyên **1884**. Tệp mẫu ghi 1883, cần đổi lại. |
| `MQTT_USER`, `MQTT_PASS` | Trùng với tài khoản của broker. Dùng `gw1` cho lệnh bên dưới và một mật khẩu không có khoảng trắng. |

**Chỉ tạo tệp mật khẩu khi chưa có.** Khi được hỏi, nhập đúng mật khẩu MQTT ở trên. Không chia sẻ `secrets.h`, tệp mật khẩu và tệp nhị phân của gateway.

```bash
if [ ! -e broker/passwd ]; then
  mosquitto_passwd -c broker/passwd gw1
fi
./scripts/bench.sh services
ss -ltn | grep -E ':(1884|8080) '
```

Cả hai cổng phải ở trạng thái lắng nghe. Trang giám sát và bộ ghi MQTT đọc `secrets.h` lúc khởi động, còn gateway nhúng các giá trị này lúc biên dịch. Vì vậy, mỗi khi đổi Wi-Fi hoặc broker phải biên dịch và nạp lại gateway.

## Biên dịch và nạp bằng ESP-IDF

Hệ thống đã cài đặt xong thì bỏ qua phần nạp. Dùng shell có ESP-IDF 6.1.1; đường dẫn kích hoạt bên dưới là của máy đang dùng, máy khác có thể khác. Lần biên dịch đầu có thể cần Internet để tải RadioLib và ESP-MQTT.

```bash
cd ~/thesis-finally
source ~/.espressif/tools/activate_idf_v6.1.1.sh
idf.py --version
ls -l /dev/serial/by-id/
(cd firmware/gateway_idf && idf.py build)
(cd firmware/node_idf && idf.py build)
```

Cả hai lần đều phải in `Project build complete`. Biên dịch chưa làm thay đổi gì trên bo mạch. **Xác định cổng bằng cách cắm từng bo một** và xem `ls /dev/ttyUSB* /dev/ttyACM*`. Đóng các chương trình đang mở cổng serial trước khi nạp, và thay đúng tên cổng của bạn vào từng lệnh.

| Bo mạch | Dự án ESP-IDF | Ví dụ cổng USB |
|---|---|---|
| Gateway ESP32 DevKit, 4 MB | `firmware/gateway_idf` | `/dev/ttyUSB0` |
| Nút ESP32-S3 DevKitC-1 N16R8 | `firmware/node_idf` | `/dev/ttyACM0` |

Nạp **gateway** và tìm các dòng `#LORA init 0`, `#WIFI ok`, `#MQTT connected`. Khi nút bắt đầu phát sẽ có thêm `#RX`. Bấm **Ctrl+]** để thoát.

```bash
(cd firmware/gateway_idf && idf.py -p /dev/ttyUSB0 flash monitor)
```

Nạp **nút** và tìm `#BOOT node idf`, `#LORA init 0` cùng một dòng CSV mỗi giây. Thoát bằng **Ctrl+]** rồi làm theo [khởi động hằng ngày](#khởi-động-hằng-ngày).

```bash
(cd firmware/node_idf && idf.py -p /dev/ttyACM0 flash monitor)
```

## Kiểm thử không cần phần cứng

Các bài này không cần broker, thiết bị USB hay quạt. Chạy từng khối lệnh bằng Bash ở thư mục gốc của dự án. Mỗi khối dừng ngay khi có lỗi đầu tiên và tự dọn tệp tạm.

### Firmware, API, AQI và phần đọc serial

```bash
(
  set -e
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  for test in test_host test_gateway_idf; do
    g++ -std=c++17 -Wall -Wextra -Werror -Ifirmware/include "firmware/test/$test.cpp" -o "$work/$test"
    "$work/$test"
  done
  .venv/bin/python server/test_app.py
  .venv/bin/python server/test_vn_aqi.py
  .venv/bin/python server/serial_bridge.py --selftest
  echo "Basic tests passed"
)
```

Kết quả đúng gồm một mẫu JSON của gateway và dòng cuối `Basic tests passed`. Phần C++ kiểm tra khung dữ liệu cảm biến, các ngưỡng quạt hybrid, cách đọc lệnh và số đo của gateway.

### Bộ điều khiển và mô hình

Bài này cần `openaq_7441_hanoi_us_embassy.csv` và `openmeteo_hanoi_hourly.csv` trong `data/raw/`. Hãy chạy bản sao như bên dưới, vì `test_controller.py` huấn luyện lại mô hình. Mọi tệp sinh ra đều nằm trong thư mục tạm.

```bash
(
  set -e
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  mkdir -p "$work"/{analysis,server,data}
  cp server/{app,controller,test_controller,vn_aqi}.py "$work/server/"
  cp analysis/{g2_control_results.json,d3_baseline.py} "$work/analysis/"
  ln -s "$PWD/data/raw" "$work/data/raw"
  ln -s "$PWD/firmware" "$work/firmware"
  OMP_NUM_THREADS=2 MPLCONFIGDIR="$work/mpl" .venv/bin/python "$work/server/test_controller.py"
)
```

Kết quả đúng là `OK`, theo sau là một quyết định mẫu. Bài thử kiểm tra 200 vectơ đặc trưng, việc nạp lại mô hình, các ngưỡng của firmware, số đo quá cũ, lỗi cảm biến và phản ứng của hybrid khi PM2.5 tăng vọt trong thời gian ngắn.

### Xem trước một quyết định từ số đo đã có

```bash
.venv/bin/python server/controller.py --once --dry-run --node 1
```

Lệnh này đọc `data/cotloc.db`, có thể tải thời tiết và ghi thêm vào `data/controller.jsonl`, nhưng không gửi lệnh quạt. Kết quả là `dry-run` nếu số đo hợp lệ, hoặc `skip` kèm lý do. Lệnh vẫn có thể đề xuất một mức quạt dù nút đang ở chế độ thủ công.

## Kiểm tra điều khiển hybrid

Dùng số đo **cửa hút đã hiệu chỉnh** mới nhất: `pm25_latest` trong nhật ký bộ điều khiển hoặc `pm25_cal` trong API. Trường thô `pm25` được nhân hệ số tạm thời **0,30**. Ví dụ, số thô 83 thành 24,9 µg/m³ và 172 thành 51,6 µg/m³. AQI theo giờ và cảm biến cửa xả là các phép đo riêng.

| PM2.5 cửa hút khi đang tăng (µg/m³) | Mức cơ bản | Mức cao nhất khi dự báo nâng thêm |
|---|---:|---:|
| Dưới 25 | 0% | 0% |
| Từ 25 đến dưới 50 | 40% | 60% |
| Từ 50 đến dưới 80 | 60% | 80% |
| Từ 80 đến dưới 150 | 80% | 80% |
| Từ 150 trở lên | 95% | 95% |

- **Nhịp làm việc.** Nút kiểm tra mỗi giây một lần. Máy chủ hỏi gói mới hai giây một lần, thường khoảng một phút mới có một gói. Dự báo một giờ tới được tính lại mỗi năm phút.
- **Dự báo.** Khi dự báo đã hiệu chỉnh chạm ngưỡng kế tiếp, bộ điều khiển có thể nâng 40% lên 60% hoặc 60% lên 80%. Tìm `forecast_boost` trong nhật ký. Mức 95% chỉ được dùng khi số đo thật đã ở mức cao nhất.
- **Ngưỡng khi giảm.** Khi bụi giảm, các mức trên hạ xuống ở dưới 147, 77 và 47. Số đo hợp lệ dưới 25 luôn đưa mức đích về 0. Khi bật lại trong khoảng 25–28, nút có thể chờ đủ ba số đo liên tiếp.
- **Phản hồi.** `pwm` của bộ điều khiển là mức đích, còn `actual_pwm` lấy từ gói trước khi gửi lệnh. Nút đổi tốc độ khoảng năm điểm phần trăm mỗi giây, và mức 100% tương ứng với độ rộng xung (duty) 95%. Vì vậy lệnh 40% thường hiện thành duty 37%. Kiểm tra RPM ở gói sau đó.

### Thử quạt thật

Bài này không bắt buộc và **sẽ làm quạt quay thật**. Số đo cửa hút được giả lập bên trong nút nên không cần khói hay bụi. Trang giám sát vẫn hiện số đo thật của cảm biến. Muốn kiểm tra riêng phản ứng của máy chủ, dùng bài thử bộ điều khiển ở mục trên.

Chạy dòng đầu bên dưới để dừng bộ điều khiển. Chọn **Thủ công** ở mức **0%**, kiểm tra chế độ là 0, rồi nối nút với máy tính qua USB. Đóng mọi chương trình đang mở cổng serial trước khi chạy dòng thứ hai. Việc mở cổng có thể làm nút khởi động lại.

```bash
./scripts/bench.sh controller-stop
.venv/bin/python -m serial.tools.miniterm /dev/ttyACM0 115200 --eol LF --echo
```

Gõ các lệnh sau **trong cửa sổ serial**, lần lượt từng hàng, nhấn Enter sau mỗi lệnh. Theo dõi `#AUTO` và ba trường cuối của dòng CSV (`pwm,rpm,mode`). Mỗi bước chờ tối đa 25 giây để quạt ổn định.

| Bước | Lệnh gõ | Kết quả mong đợi |
|---|---|---|
| 1 | `p 0` rồi `ctl hybrid` | Thủ công mức 0 và `#OK ctl hybrid` |
| 2 | `inj 20 0 12` rồi `m auto` | Chế độ 1, mức đích 0%, RPM 0 |
| 3 | `inj 55 0 12` | Mức đích 60%, duty khoảng 56%, RPM tăng |
| 4 | `inj 20 0 12` | Mức đích 0%, duty và RPM về 0 |
| 5 | `p 0` rồi `inj off` | Thủ công mức 0, `#INJ off`, dùng lại số đo thật |

Luôn làm xong bước 5, kể cả khi bài thử bị ngắt giữa chừng. Thoát bằng **Ctrl+]**. Để AI trên máy chủ chạy lại, làm theo [khởi động hằng ngày](#khởi-động-hằng-ngày).

## Xử lý sự cố

| Hiện tượng | Cần kiểm tra |
|---|---|
| Không thấy cổng USB hoặc bị từ chối truy cập | Thử cáp có dây dữ liệu và cổng USB khác. Xem `ls -l /dev/serial/by-id/`, `groups` và `fuser /dev/ttyACM0` (cho nút). Nếu cổng thuộc nhóm `dialout`, quyền chỉ có hiệu lực sau khi đăng xuất rồi đăng nhập lại. |
| MQTT mất kết nối hoặc gateway offline | Xem `data/run/broker.log`, `data/run/app.log` và nhật ký serial của gateway. Kiểm tra địa chỉ IP hiện tại của máy tính, cổng 1884 và tài khoản có khớp không. DHCP có thể đã đổi địa chỉ. |
| Gateway online nhưng không có gói mới từ nút | Xem `#RX` ở gateway, `#LORA` ở nút, hai ăng-ten và [cài đặt sóng](firmware/include/radio_cfg.h) có giống nhau không. Nếu chỉ thiếu nhật ký dạng chữ, xem `data/run/mqtt.log`. |
| Bộ điều khiển bỏ qua, không gửi lệnh | Đọc `action` trong `data/controller.jsonl`. Kiểm tra chế độ 2, gói nhận trong vòng 120 giây, giờ của số đo không cũ quá 300 giây và không sớm quá 60 giây. So `rtc` của nút với `date +%s` trên máy tính. |
| PM2.5 tăng nhưng quạt vẫn tắt | Kiểm tra số đo cửa hút đã hiệu chỉnh và chế độ. Trong `last.flags`, bit `0x01` là quạt kẹt, `0x02` là số đo cửa hút quá cũ. Gặp một trong hai lỗi này, máy chủ không gửi lệnh. Khi mất số đo cửa hút, nút giữ mức đích trước đó. |
| `#FAN_STALL` hoặc không có RPM | Đưa về thủ công mức 0. **Ngắt nguồn trước khi** kiểm tra nguồn quạt, vật cản và dây phản hồi FG. Chỉ xóa lỗi bằng lệnh serial `s` sau khi đã sửa nguyên nhân. |
| Thiếu dự báo hoặc `weather_ok` là false | Kiểm tra tệp mô hình, kết nối mạng và số giờ dữ liệu đã có. Hybrid vẫn chọn được mức theo số đo nếu gói hợp lệ. |

Xem thêm: [API của máy chủ](server/README.md), [firmware của nút](firmware/node_idf/main/main.cpp), [các ngưỡng hybrid](firmware/include/control.h) và [script vận hành](scripts/bench.sh).
