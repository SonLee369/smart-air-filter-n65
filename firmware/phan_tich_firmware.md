# Giải thích mã nguồn firmware của cột hút bụi

Tài liệu này dành cho người chưa từng lập trình. Mỗi phần nói về một việc mà thiết bị làm, đưa ra đoạn mã thật đảm nhận việc đó, rồi giải thích bằng lời thường. Bạn có thể bỏ qua các khung mã mà vẫn theo dõi được toàn bộ nội dung.

**Phạm vi:** mã trong `firmware/node_idf`, `firmware/gateway_idf` và `firmware/include`, đọc ngày 23/12/2026. Các bản Arduino cũ (`src/`, `node_arduino/`, `gateway_arduino/`) không được mô tả ở đây.

> **Lưu ý về phiên bản.** Thay đổi ngày 23/12 (cây dự báo `du` không được bật quạt khi không khí đang tốt) đã có trong mã và đã biên dịch, nhưng chưa nạp vào thiết bị. Nút đang chạy bản 21/12, nên riêng điểm này hoạt động khác tài liệu.

## Mục lục

1. [Bức tranh chung](#1-bức-tranh-chung)
2. [Khởi động và nhịp làm việc](#2-khởi-động-và-nhịp-làm-việc)
3. [Các giác quan: cảm biến và đồng hồ](#3-các-giác-quan-cảm-biến-và-đồng-hồ)
4. [Điều khiển quạt](#4-điều-khiển-quạt)
5. [Bộ não: chọn mức quạt](#5-bộ-não-chọn-mức-quạt)
6. [Liên lạc qua LoRa](#6-liên-lạc-qua-lora)
7. [Màn hình, nút bấm và lệnh gõ](#7-màn-hình-nút-bấm-và-lệnh-gõ)
8. [Gateway: người đưa thư](#8-gateway-người-đưa-thư)
9. [Ví dụ trọn vẹn: một đợt bụi đi qua](#9-ví-dụ-trọn-vẹn-một-đợt-bụi-đi-qua)
10. [Tra cứu](#10-tra-cứu)

---

## 1. Bức tranh chung

**Firmware** là chương trình nằm sẵn trong con chip của thiết bị và tự chạy khi có điện. Hệ thống có hai thiết bị, mỗi thiết bị một firmware riêng:

- **Nút** là cột hút bụi. Nó đo bụi, quyết định quạt chạy nhanh hay chậm, và báo số đo về.
- **Gateway** là trạm trung chuyển đặt trong nhà. Nó nhận tin của nút qua sóng LoRa rồi chuyển tiếp qua Wi-Fi tới máy chủ, và chuyển lệnh theo chiều ngược lại.

**Máy chủ** là máy tính chạy trang giám sát và phần AI dự báo. Mã của máy chủ không thuộc firmware.

```mermaid
flowchart LR
  CB["Cảm biến<br/>bụi, nhiệt, ẩm, CO"] --> NUT["Nút<br/>ESP32-S3"]
  NUT --> QUAT["Quạt"]
  NUT --> MH["Màn hình"]
  NUT <-->|"sóng LoRa"| GW["Gateway<br/>ESP32"]
  GW <-->|"Wi-Fi, MQTT"| MC["Máy chủ<br/>trang giám sát, AI"]
```

Nút tự quyết định được mức quạt mà không cần máy chủ. Mất Wi-Fi hay tắt máy tính, cột vẫn lọc bụi nếu đang ở chế độ tự động.

### Các tệp mã

| Tệp | Chứa gì |
|---|---|
| [node_idf/main/main.cpp](node_idf/main/main.cpp) | Gần như toàn bộ công việc của nút |
| [node_idf/main/tft.h](node_idf/main/tft.h) | Cách vẽ chữ và ô màu lên màn hình |
| [node_idf/main/font5x7.h](node_idf/main/font5x7.h) | Hình dạng từng chữ cái trên màn hình |
| [node_idf/main/edge_tree.h](node_idf/main/edge_tree.h) | Cây quyết định thứ nhất: gợi ý mức quạt |
| [node_idf/main/du_tree.h](node_idf/main/du_tree.h) | Cây quyết định thứ hai: đoán bụi sắp tăng |
| [include/control.h](include/control.h) | Luật chọn mức quạt và cách đọc lệnh của máy chủ |
| [include/frames.h](include/frames.h) | Cách đọc số liệu cảm biến bụi gửi về |
| [include/packet.h](include/packet.h) | Mẫu "phong bì" mà nút và gateway gửi cho nhau |
| [include/radio_cfg.h](include/radio_cfg.h) | Tần số và cài đặt sóng LoRa |
| [gateway_idf/main/main.cpp](gateway_idf/main/main.cpp) | Phần LoRa của gateway |
| [gateway_idf/main/network.cpp](gateway_idf/main/network.cpp) | Phần Wi-Fi và MQTT của gateway |
| [gateway_idf/main/protocol.h](gateway_idf/main/protocol.h) | Phiên dịch giữa gói LoRa và tin nhắn cho máy chủ |

`include/secrets.h` chứa tên và mật khẩu Wi-Fi, MQTT. Không chia sẻ tệp này và không chép nội dung của nó vào tài liệu.

### Đọc mã trong năm phút

Vài quy ước đủ để hiểu các khung mã bên dưới:

| Bạn thấy | Nghĩa là |
|---|---|
| `static void fanTick() { … }` | Một **hàm**: một việc được đặt tên. Phần trong `{ }` là các bước của việc đó |
| `fanTick();` | Làm việc đó ngay bây giờ |
| `// chữ` | Ghi chú cho người đọc, máy bỏ qua |
| `if (A) B; else C;` | Nếu A đúng thì làm B, không thì làm C |
| `A ? B : C` | Viết gọn: A đúng thì lấy B, sai thì lấy C |
| `for`, `while` | Lặp lại nhiều lần |
| `x = 5` và `x == 5` | Đặt x bằng 5; hỏi xem x có bằng 5 không |
| `&&`, `\|\|`, `!` | Và, hoặc, không |
| `NAN`, `NA16` | "Không có số", dùng khi cảm biến chưa đọc được |
| `printf("#…")` | In một dòng nhật ký ra máy tính nối cáp USB |
| `// … (lược bớt) …` | Chỗ tài liệu này cắt bớt cho dễ đọc |

Dòng `Nguồn` trên mỗi khung mã dẫn tới đúng vị trí trong tệp gốc.

---

## 2. Khởi động và nhịp làm việc

**Việc này là gì.** Khi có điện, nút làm một loạt việc chuẩn bị, rồi lặp mãi một vòng công việc. Giống người trực ca: đến nơi thì kiểm tra dụng cụ, sau đó cứ đi hết vòng tuần tra này đến vòng khác.

### 2.1. Chuẩn bị

Nguồn: [node_idf/main/main.cpp, dòng 765–766, 775–776, 789–791, 802–808](node_idf/main/main.cpp#L765) · `app_main (phần chuẩn bị)`

```cpp
extern "C" void app_main() {
  fanInit();  // trước tiên: giữ PWM = 0 để quạt không tự chạy khi khởi động
  // … (lược bớt) …
  esp_reset_reason_t rr = esp_reset_reason();
  printf("#BOOT node idf reset=%s\n", (unsigned)rr < sizeof RST / sizeof *RST ? RST[rr] : "?");
  // … (lược bớt) …
  uartInit(U_PMS, P_PMS_TX, P_PMS_RX);
  uartInit(U_BGSY, UART_PIN_NO_CHANGE, P_BGSY_RX);
  mq7Init();
  // … (lược bớt) …
  int st = RADIOLIB_ERR_CHIP_NOT_FOUND;
  for (int i = 0; i < 5 && st != RADIOLIB_ERR_NONE; i++) {  // khi cắm điện nguội SX1278 có thể chưa sẵn sàng → thử lại
    if (i) vTaskDelay(pdMS_TO_TICKS(200));
    st = radio.begin(LORA_FREQ, LORA_BW, LORA_SF, LORA_CR, LORA_SYNC, LORA_POWER, LORA_PREAMBLE);
  }
  radioOk = st == RADIOLIB_ERR_NONE;
  if (radioOk) { radio.setPacketReceivedAction(onRadio); radio.startReceive(); }
```

Từng bước:

1. `fanInit()` chạy đầu tiên để giữ quạt đứng yên. Nếu để sau, quạt có thể giật khi chip chưa kịp ra lệnh.
2. Nút in lý do vừa khởi động lại: có điện trở lại, sụt áp, chương trình bị treo và các lý do khác. Khi thiết bị tự khởi động bất thường, đây là dòng cần xem đầu tiên.
3. Mở đường nối với hai cảm biến bụi (`uartInit`) và cảm biến CO (`mq7Init`).
4. Bật bộ phát LoRa. Nếu module chưa sẵn sàng, nút thử lại tối đa 5 lần. Vẫn không được thì nút tiếp tục chạy mà không có LoRa: vẫn đo, vẫn điều khiển quạt.

Phần lược bớt chuẩn bị màn hình, nút bấm, đồng hồ và cảm biến nhiệt ẩm.

### 2.2. Vòng tuần tra

Nguồn: [node_idf/main/main.cpp, dòng 816–826, 836–839, 845–846](node_idf/main/main.cpp#L816) · `app_main (vòng lặp chính)`

```cpp
  for (;;) {
    esp_task_wdt_reset();
    uint32_t now = millis();
    readDust();
    pollSerial();
    pollButton();
    mq7Tick();
    if (now - tFan >= 100) { tFan = now; fanTick(); }
    if (now - tDht >= 2000) { tDht = now; dhtRead(); }
    if (now - tSec >= 1000) {
      tSec = now; rtcRead(); rpmTick(); autoTick(); printCsv();
      // … (lược bớt) …
      drawTft();
    }
    if (radioOk) pollDownlink();
    if (radioOk && (int32_t)(now - nextLora) >= 0) { lastLora = now; nextLora = now + loraIntervalS * 1000; loraSend(); }
    // … (lược bớt) …
    vTaskDelay(1);
  }
```

Mỗi việc có nhịp riêng:

| Nhịp | Việc |
|---|---|
| Liên tục | Đọc cảm biến bụi, nghe lệnh gõ từ máy tính, xem nút bấm, nghe lệnh qua LoRa |
| 0,1 giây | Chỉnh quạt thêm một nấc nhỏ |
| 1 giây | Xem đồng hồ, tính tốc độ quạt, **chọn mức quạt**, ghi một dòng số liệu, vẽ màn hình |
| 2 giây | Đọc nhiệt độ và độ ẩm |
| 60 giây | Gửi số đo qua LoRa, in dòng thống kê |

Câu `now - tFan >= 100` đọc là "đã qua 100 phần nghìn giây kể từ lần chỉnh quạt trước chưa". Nhờ cách hỏi giờ này, một vòng lặp duy nhất lo được nhiều việc có nhịp khác nhau.

**Người canh gác.** Dòng `esp_task_wdt_reset()` là lời báo "tôi vẫn tỉnh". Nếu 10 giây không nghe báo, một bộ phận riêng trong chip (watchdog) coi như chương trình đã treo và khởi động lại thiết bị.

**Khi phần này hỏng, bạn thấy gì.** Màn hình đứng hoặc thiết bị tự khởi động lại. Trong nhật ký, `#BOOT … reset=task-wdt` là bị treo, `reset=brownout` là nguồn điện sụt.

> **Cần nhớ khi lắp thật.** Mỗi lần có điện trở lại, nút bắt đầu ở chế độ thủ công với quạt tắt (`BOOT_MODE = MODE_MANUAL`). Đây là lựa chọn cho bàn thử. Sau một lần mất điện, quạt chỉ chạy khi có người hoặc máy chủ ra lệnh.

---

## 3. Các giác quan: cảm biến và đồng hồ

### 3.1. Đo bụi

**Việc này là gì.** Cột có hai cảm biến PMS5003 giống nhau: một ở cửa hút (không khí bẩn đi vào), một ở cửa xả (không khí sau màng lọc). So hai số sẽ biết màng lọc giữ được bao nhiêu bụi.

Cảm biến gửi số liệu theo từng "lá thư" dài 32 ký tự (gọi là byte), luôn mở đầu bằng hai ký tự đánh dấu `42 4D`. Nút phải tìm đúng chỗ bắt đầu lá thư rồi kiểm tra thư có bị nhòe không.

Nguồn: [include/frames.h, dòng 7–16](include/frames.h#L7) · `pmsParse`

```cpp
inline bool pmsParse(const uint8_t* b, uint16_t& pm1, uint16_t& pm25, uint16_t& pm10) {
  if (b[0] != 0x42 || b[1] != 0x4D || (b[2] << 8 | b[3]) != 28) return false;
  uint16_t sum = 0;
  for (int i = 0; i < 30; i++) sum += b[i];
  if (sum != (b[30] << 8 | b[31])) return false;
  pm1 = b[10] << 8 | b[11];  // giá trị "atmospheric environment"
  pm25 = b[12] << 8 | b[13];
  pm10 = b[14] << 8 | b[15];
  return true;
}
```

1. Kiểm tra hai ký tự mở đầu và độ dài. Sai thì bỏ (`return false`).
2. Cộng 30 ký tự đầu lại, so với con số cảm biến ghi ở cuối thư. Hai tổng khác nhau nghĩa là thư bị nhiễu trên đường đi, cũng bỏ.
3. Thư tốt thì lấy ra ba số: PM1, PM2.5 và PM10, đơn vị µg/m³ (phần triệu gam bụi trong một mét khối không khí).

Hàm `readDust` dùng bộ kiểm tra này cho cả hai cảm biến:

Nguồn: [node_idf/main/main.cpp, dòng 251–259, 269–271](node_idf/main/main.cpp#L251) · `readDust, pmsFresh, bgFresh`

```cpp
static void readDust() {
  uint8_t b[64]; int n;
  while ((n = uart_read_bytes(U_PMS, b, sizeof b, 0)) > 0)
    for (int i = 0; i < n; i++)
      if (pmsSync.push(b[i])) {
        uint16_t a, c, d;
        if (pmsParse(pmsSync.buf, a, c, d)) { pm1 = a; pm25 = c; pm10 = d; pmsAt = millis(); pmsOk++; }
        else pmsBad++;
      }
// … (lược bớt) …
}
static bool pmsFresh() { return pm25 != NA16 && pmsAt && millis() - pmsAt < STALE_MS; }
static bool bgFresh() { return bgAt && millis() - bgAt < STALE_MS; }
```

Mỗi lần nhận được thư tốt, nút ghi lại giờ nhận (`pmsAt`). Hàm `pmsFresh` hỏi "số này còn mới không": quá 5 giây không có thư tốt thì số cũ bị coi là không dùng được. Nhờ vậy nút không điều khiển quạt theo một con số đã chết.

**Hiệu chỉnh.** Số thô của cảm biến cao hơn trạm quan trắc, nên nút nhân PM2.5 với `PM25_K = 0,30` trước khi hiển thị và chọn mức quạt. Ví dụ số thô 100 thành 30. Hệ số này còn tạm, vì được rút ra từ ít số liệu và chưa chắc chắn. Tệp ghi và gói LoRa vẫn giữ số thô để tính lại sau.

**Nếu hỏng:** màn hình báo `Mat cam bien PMS5003` (cửa hút) hoặc `Mat cam bien sau loc` (cửa xả). Mất cảm biến cửa hút thì quạt giữ nguyên mức đang chạy.

### 3.2. Nhiệt độ và độ ẩm

**Việc này là gì.** Cảm biến DHT11 trả lời bằng các xung điện dài ngắn khác nhau, gần giống mã Morse: xung ngắn là 0, xung dài là 1.

Nguồn: [node_idf/main/main.cpp, dòng 446–462](node_idf/main/main.cpp#L446) · `dhtRead`

```cpp
static void dhtRead() {
  uint8_t d[5] = {};
  gpio_set_level(P_DHT, 0);
  vTaskDelay(pdMS_TO_TICKS(20));
  portENTER_CRITICAL(&dhtMux);  // ~5 ms không ngắt để đo xung chính xác
  gpio_set_level(P_DHT, 1);
  bool ok = dhtWait(0, 100) >= 0 && dhtWait(1, 100) >= 0 && dhtWait(0, 100) >= 0;
  for (int i = 0; i < 40 && ok; i++) {
    int hi = dhtWait(1, 80) >= 0 ? dhtWait(0, 100) : -1;
    if (hi < 0) ok = false;
    d[i / 8] = d[i / 8] << 1 | (hi > 45);
  }
  portEXIT_CRITICAL(&dhtMux);
  if (!ok || (uint8_t)(d[0] + d[1] + d[2] + d[3]) != d[4]) { tempC = rh = NAN; return; }
  rh = d[0] + d[1] * 0.1f;
  tempC = (d[2] + (d[3] & 0x7F) * 0.1f) * (d[3] & 0x80 ? -1 : 1);
}
```

1. Nút kéo dây tín hiệu xuống trong 20 phần nghìn giây, tức là "gõ cửa".
2. Nút nghe 40 xung. Xung dài hơn 45 phần triệu giây được ghi là 1, ngắn hơn là 0. Trong lúc nghe, nút tạm gác mọi việc khác để đo cho chính xác.
3. Cộng bốn phần đầu, so với phần thứ năm để kiểm tra. Sai thì ghi "không có số".

**Nếu hỏng:** màn hình báo `Loi cam bien DHT11`. Quạt vẫn chạy tự động, chỉ mất phần gợi ý của cây quyết định (mục 5.3).

### 3.3. Khí CO

**Việc này là gì.** Cảm biến MQ-7 phải được nung nóng rồi để nguội dần mới đo được. Một chu kỳ dài 150 giây: 60 giây nung mạnh, 90 giây nung nhẹ.

Nguồn: [node_idf/main/main.cpp, dòng 429–437](node_idf/main/main.cpp#L429) · `mq7Tick`

```cpp
static void mq7Tick() {  // 60 s ở 5 V, 90 s ở ~1,4 V hiệu dụng; chỉ đọc ở cuối pha thấp
  uint32_t dt = millis() - mqT0;
  if (mqHi && dt >= MQ7_T_HI) { mqHi = false; heatWrite(MQ7_DUTY_LO); mqT0 = millis(); }
  else if (!mqHi && dt >= MQ7_T_LO) {
    int mv;
    coMv = adcCali && adc_oneshot_get_calibrated_result(adc, adcCali, mqCh, &mv) == ESP_OK ? (int)(mv * DIV_MQ7) : -1;
    mqHi = true; heatWrite(255); mqT0 = millis();
  }
}
```

Nút chỉ đọc số một lần, ở cuối pha nung nhẹ, rồi bắt đầu chu kỳ mới. Vì vậy số CO đổi mỗi 2,5 phút.

Số CO hiện là **điện áp thô (mV)**, chưa đổi sang nồng độ. Nó cho thấy xu hướng tăng giảm, không dùng để kết luận không khí có an toàn hay không. Nó cũng không ảnh hưởng tới quạt.

### 3.4. Đồng hồ

**Việc này là gì.** Module DS1307 là chiếc đồng hồ có pin riêng, giữ giờ khi mất điện. Nó giúp mỗi số đo có dấu thời gian đúng.

Nguồn: [node_idf/main/main.cpp, dòng 485–491](node_idf/main/main.cpp#L485) · `rtcRead`

```cpp
static void rtcRead() {
  uint8_t r = 0, v[7];
  if (!rtcDev || i2c_master_transmit_receive(rtcDev, &r, 1, v, 7, 20) != ESP_OK) { rtcOk = false; return; }
  int y = 2000 + bcd(v[6]), mo = bcd(v[5] & 0x1F), d = bcd(v[4] & 0x3F);
  rtcOk = !(v[0] & 0x80) && !(v[2] & 0x40) && y >= 2025 && mo >= 1 && mo <= 12 && d >= 1 && d <= 31;
  if (rtcOk) rtcUnix = daysFromCivil(y, mo, d) * 86400 + bcd(v[2] & 0x3F) * 3600 + bcd(v[1] & 0x7F) * 60 + bcd(v[0] & 0x7F);
}
```

Đọc xong, nút kiểm tra giờ có hợp lý không: đồng hồ đang chạy, năm từ 2025 trở đi, tháng 1–12, ngày 1–31. Giờ vô lý thì bỏ. Đồng hồ lưu giờ quốc tế; khi hiển thị, màn hình cộng thêm 7 tiếng để ra giờ Việt Nam.

**Nếu hỏng:** màn hình hiện `--:--` và `RTC chua dat gio`. Số đo vẫn gửi đi, gateway sẽ ghi giờ thay bằng giờ lấy từ Internet.

---

## 4. Điều khiển quạt

### 4.1. Đặt mức và tăng tốc từ từ

**Việc này là gì.** Nút không đổi tốc độ quạt đột ngột mà nhích dần, giống người lái xe nhấn ga từ tốn. Cách này tránh dòng điện vọt lên lúc khởi động.

Nguồn: [node_idf/main/main.cpp, dòng 176–184](node_idf/main/main.cpp#L176) · `fanTick, fanSetPercent`

```cpp
static void fanTick() {
  fanNow += std::clamp(fanTarget - fanNow, -RAMP_STEP, RAMP_STEP);
  fanWrite(fanNow);
}
static void fanSetPercent(int pct) {
  if (stall) { printf("#ERR dang khoa do ket quat, go 's'\n"); return; }
  fanTarget = std::clamp(pct, 0, 100) * FAN_MAX / 100;  // p 100 → duty 95%
  if (fanTarget) lastOn = fanTarget;
}
```

- `fanSetPercent` chỉ ghi lại **mức muốn tới** (`fanTarget`).
- `fanTick`, chạy 10 lần mỗi giây, dịch **mức hiện tại** (`fanNow`) thêm một nấc nhỏ về phía mức muốn tới, khoảng 5 điểm phần trăm mỗi giây.

Từ đứng yên lên mức 40 % mất khoảng 8 giây, lên mức 95 % mất khoảng 19 giây. Con số 5 điểm mỗi giây là giả định, chưa chỉnh theo dòng khởi động đo thật.

**Vì sao màn hình ghi 37 % khi lệnh là 40 %?** Quạt này dừng hẳn nếu nhận tín hiệu 100 %, nên firmware nén thang lệnh 0–100 vào khoảng 0–95 % tín hiệu thật. Màn hình và số liệu gửi đi ghi tín hiệu thật:

| Mức lệnh | 40 | 60 | 80 | 95 |
|---|---|---|---|---|
| Màn hình hiện (%) | 37 | 56 | 75 | 90 |

### 4.2. Đếm vòng quay và phát hiện kẹt

**Việc này là gì.** Quạt có một dây báo tốc độ, mỗi vòng quay phát ra vài xung điện. Đếm xung trong một giây sẽ ra số vòng mỗi phút. Quạt được cấp điện mà không có xung nào thì có chuyện.

Nguồn: [node_idf/main/main.cpp, dòng 158–170](node_idf/main/main.cpp#L158) · `rpmTick`

```cpp
static void rpmTick() {  // gọi khoảng mỗi 1 s; chia cho thời gian thật để khử lệch cửa sổ
  static uint32_t t0 = 0;
  uint32_t now = millis(), dt = now - t0; t0 = now;
  fgLastN = fgTake(fgUnit); fgLastRaw = fgTake(fgRawUnit);
  rpmNow = dt ? (uint32_t)fgLastN * 60000UL / (dt * FG_PPR) : 0;
  // Bài T4: quạt đã hết dốc tăng, duty đủ lớn mà FG im lặng STALL_SEC giây liền → kẹt, mất 24 V hoặc đứt dây FG
  if (fanNow >= STALL_MIN_DUTY && fanNow == fanTarget && rpmNow == 0) {
    if (++zeroSec >= STALL_SEC && !stall) {
      stall = true; fanTarget = fanNow = 0; fanWrite(0);
      printf("#FAN_STALL quat dung, go 's' hoac bam nut de xoa\n");
    }
  } else zeroSec = 0;
}
```

1. Lấy số xung vừa đếm, chia cho thời gian đã trôi qua, ra `rpmNow` (vòng/phút).
2. Nếu quạt đang được cấp đủ mạnh, đã hết giai đoạn tăng tốc mà tốc độ bằng 0, bắt đầu đếm giây.
3. Đủ 5 giây liền như vậy thì tắt quạt và **khóa** lại (`stall = true`).

Khóa không tự mở. Phải bấm nút trên cột hoặc gõ lệnh `s`, để người vận hành có dịp kiểm tra cánh quạt trước.

Bộ đếm có thêm lớp lọc bỏ qua những xung quá ngắn (hàm `fgPcnt`). Dây báo tốc độ nằm gần dây điều khiển nên bị nhiễu; trước khi có lớp lọc, tốc độ từng hiện sai tới hàng chục nghìn vòng/phút. Số xung trên mỗi vòng (6) là giả định, nên tốc độ hiển thị cần được đối chiếu bằng máy đo ngoài.

**Nếu hỏng:** màn hình báo `KET QUAT - bam nut de xoa` trên nền đỏ. Ba nguyên nhân cho cùng triệu chứng là cánh quạt bị kẹt, mất nguồn 24 V và đứt dây báo tốc độ.

---

## 5. Bộ não: chọn mức quạt

Đây là phần quan trọng nhất. Mỗi giây một lần, nút trả lời câu hỏi "quạt nên chạy mức nào?".

### 5.1. Ba chế độ

| Chế độ | Trên màn hình | Ai quyết định |
|---|---|---|
| Thủ công | `THU CONG` | Người dùng, qua nút bấm, lệnh gõ hoặc trang giám sát |
| Tự động | `TU DONG` | Nút, dựa trên bụi đo tại chỗ |
| Theo máy chủ | `SERVER` | Nút, có tham khảo đề nghị của AI trên máy chủ |

Hàm `applyCmd` xử lý mọi lệnh đổi chế độ, dù lệnh đến từ đâu:

Nguồn: [node_idf/main/main.cpp, dòng 187–202](node_idf/main/main.cpp#L187) · `applyCmd`

```cpp
static void applyCmd(Mode m, int pct, const char* src) {
  if (m == MODE_REMOTE) remoteAt = millis();
  if (m != mode) printf("#MODE %c (%s)\n", "MAR"[m], src);
  Mode prev = mode;
  mode = m;
  if (m == MODE_AUTO) { resetAuto(); return; }
  if (m == MODE_REMOTE) {
    if (prev == MODE_MANUAL) resetAuto();
    remotePct = pct;
    // Chỉ autoTick ghi đích PWM tự động. Lệnh LoRa đến giữa hai nhịp không được
    // bật quạt thoáng qua khi PM2.5 đang tốt, kể cả lệnh lặp trong ACK.
    return;
  }
  fanSetPercent(pct);
  if (!stall) printf("#OK fan %d%% (%s)\n", pct, src);
}
```

Ở chế độ thủ công, mức quạt được áp dụng ngay. Ở chế độ theo máy chủ, nút chỉ **ghi nhớ** đề nghị (`remotePct`) rồi để bước tính mỗi giây quyết định. Nhờ vậy một lệnh từ xa không thể bật quạt thoáng qua khi không khí đang tốt.

### 5.2. Bảng mức quạt

| PM2.5 đã hiệu chỉnh (µg/m³) | Mức không khí | Quạt |
|---|---|---|
| Dưới 25 | Tốt | Tắt |
| 25 đến dưới 50 | Trung bình | 40 % |
| 50 đến dưới 80 | Kém | 60 % |
| 80 đến dưới 150 | Xấu | 80 % |
| Từ 150 | Rất xấu trở lên | 95 % |

Nguồn: [include/control.h, dòng 26, 35–41](include/control.h#L26) · `pmBand, hybridBand`

```cpp
inline int pmBand(float pm) { int i = 0; while (i < 4 && pm >= AUTO_BP[i]) i++; return i; }
// … (lược bớt) …
constexpr uint8_t HYBRID_PWM[5] = {0, 40, 60, 80, 95};
inline int hybridBand(int prev, float pm) {
  int band = pmBand(pm);
  if (!band || band >= prev) return band;  // tắt ngay khi tốt, lên ngay khi chạm ngưỡng
  int down = pmBand(pm + AUTO_HYST);
  return down < prev ? down : prev;
}
```

`pmBand` tra bảng: đếm xem số bụi đã vượt qua bao nhiêu mốc 25, 50, 80, 150. `hybridBand` thêm một quy tắc để quạt không đổi mức liên tục: **lên thì ngay, xuống thì phải chắc chắn**.

Ví dụ quạt đang chạy 60 % vì bụi ở mức 55. Bụi giảm còn 48, đã dưới mốc 50, nhưng quạt giữ nguyên. Phải xuống dưới 47 quạt mới về 40 %. Khoảng đệm 3 đơn vị này giống cách máy lạnh không bật tắt liên tục quanh nhiệt độ đã đặt. Riêng mốc 25 không có khoảng đệm khi giảm: xuống dưới 25 là tắt ngay.

Phần còn lại của luật nằm trong `HybridFan`:

Nguồn: [include/control.h, dòng 43–66](include/control.h#L43) · `HybridFan`

```cpp
struct HybridFan {
  int band = -1;
  int restartTicks = 0;

  // Gọi 1 Hz với dữ liệu hợp lệ. Gần ngưỡng bật, nếu cây chưa đề nghị 40 %,
  // đợi ba nhịp liên tiếp để tránh bật/tắt khi số đo dao động quanh 25.
  int update(float pm, int edgePct) {
    int next = hybridBand(band, pm);
    if (band == 0 && next == 1 && pm < AUTO_BP[0] + AUTO_HYST &&
        edgePct < HYBRID_PWM[1] && ++restartTicks < 3) return 0;
    restartTicks = 0;
    band = next;
    return HYBRID_PWM[band];
  }

  // boost: mức do cây du đòi (0 = không). Như server, du không được bật quạt khi hybrid đang tắt.
  int target(int remote, int boost = 0) const {
    if (band <= 0) return 0;
    // Server chỉ nâng tối đa một bậc. 95 % dành cho mức cao nhất đo tại chỗ.
    int ceiling = HYBRID_PWM[band < 3 ? band + 1 : band];
    int out = remote > ceiling ? ceiling : remote > HYBRID_PWM[band] ? remote : HYBRID_PWM[band];
    return boost > out ? boost : out;
  }
};
```

**`update`: có nên bật lại không?** Khi quạt đang tắt và bụi vừa chạm vùng 25–28, nút chờ ba lần đo liên tiếp (khoảng 3 giây) rồi mới bật, trừ khi cây quyết định đã đồng ý ngay. Từ 28 trở lên thì bật luôn.

**`target`: gộp các ý kiến.** Có ba nguồn đề nghị mức quạt:

1. Mức tính từ bụi đo tại chỗ. Đây là mức sàn, không ai hạ xuống được.
2. Đề nghị của máy chủ (`remote`). Chỉ nâng được tối đa một bậc, và không tự đưa quạt lên 95 % nếu bụi đo tại chỗ chưa tới mức đó.
3. Dự báo tại chỗ của cây `du` (`boost`). Chỉ có thể nâng.

Dòng `if (band <= 0) return 0;` đứng đầu, nên khi quạt đang tắt vì không khí tốt thì cả máy chủ lẫn cây `du` đều không bật được.

### 5.3. AI trên nút: hai cây quyết định

**Cây quyết định là gì.** Hãy nghĩ tới trò đoán vật bằng câu hỏi có/không: "Bụi có dưới 25 không?", "Độ ẩm có trên mức này không?". Mỗi câu trả lời dẫn tới câu tiếp theo, cho đến khi ra kết luận. Các câu hỏi và mốc so sánh được máy tính học từ dữ liệu quá khứ, sau đó chép vào chip dưới dạng bảng số.

Nguồn: [node_idf/main/edge_tree.h, dòng 14–18](node_idf/main/edge_tree.h#L14) · `edgePredict`

```cpp
static inline uint8_t edgePredict(const float x[EDGE_N_FEATS]) {
  int n = 0;
  while (EDGE_FEAT[n] >= 0) n = x[EDGE_FEAT[n]] <= EDGE_THR[n] ? EDGE_LEFT[n] : EDGE_RIGHT[n];
  return EDGE_VAL[n];
}
```

Đi hết một cây chỉ cần ba dòng: bắt đầu từ câu hỏi đầu, rẽ trái nếu số đo không vượt mốc, rẽ phải nếu vượt, tới khi gặp ô kết luận.

| | Cây thứ nhất (`edge`) | Cây thứ hai (`du`) |
|---|---|---|
| Câu hỏi | Nên chạy quạt mức nào? | Bụi có sắp lên một mức cao hơn trong 15 phút tới không? |
| Nhìn vào | Bụi, thay đổi trong 1 giờ, độ ẩm, nhiệt độ, giờ trong ngày, mức quạt hiện tại | Bụi, thay đổi trong 5 phút và 15 phút, khoảng cách tới mốc kế tiếp |
| Trả lời | 0, 20 hoặc 40 % | Không tăng, hoặc tăng một mức |
| Vai trò hiện nay | Chỉ dùng để quyết định bật lại sớm ở vùng 25–28 | Nâng quạt sớm khi quạt đang chạy |

Hàm `duBoost` dùng cây thứ hai:

Nguồn: [node_idf/main/main.cpp, dòng 342–351, 355–356](node_idf/main/main.cpp#L342) · `duBoost`

```cpp
static int duBoost(float pm) {  // % quạt do dự báo đòi thêm (0 = không nâng)
  if (!duOn || duN < DU_N) return 0;  // cần đủ 15 phút lịch sử (inj thì nạp sẵn)
  int b = pmBand(pm);
  float x[DU_N_FEATS] = {pm, pm - duAgo(30), pm - duAgo(90), (b < 4 ? AUTO_BP[b] : 1e9f) - pm};
  int64_t t0 = esp_timer_get_time();
  int inc = duPredict(x);
  duUs = esp_timer_get_time() - t0;
  int lvl = std::min(4, b + inc), prev = duPct;
  if (lvl > b) { duPct = HYBRID_PWM[lvl]; duUntil = millis() + 60000; }
  else if ((int32_t)(millis() - duUntil) > 0) duPct = 0;
  // … (lược bớt) …
  return duPct;
}
```

1. Cần đủ 15 phút lịch sử, chưa đủ thì không góp ý.
2. Chuẩn bị bốn con số đầu vào rồi hỏi cây (`duPredict`).
3. Nếu cây đoán bụi sẽ tăng, đề nghị mức quạt của bậc cao hơn và giữ đề nghị đó thêm 60 giây kể từ lần đoán tăng cuối.

**AI trên nút đóng góp bao nhiêu?** Mức quạt chủ yếu do bảng ở mục 5.2 quyết định. Hai cây chỉ tinh chỉnh ở một số thời điểm. Trong mô phỏng 7 ngày với luật mới, cây `du` nâng quạt ở khoảng 1 % thời gian và gần như không làm không khí sạch hơn. Dự báo của máy chủ là một mô hình khác, nằm ngoài firmware.

### 5.4. Ghép tất cả lại

Nguồn: [node_idf/main/main.cpp, dòng 359–364, 374–393, 399–401](node_idf/main/main.cpp#L359) · `autoTick`

```cpp
static void autoTick() {
  float pc = pm25 * PM25_K;  // ngưỡng QĐ 1459 áp cho PM2.5 đã hiệu chỉnh
  if (pmsFresh()) {
    pmEma = std::isnan(pmEma) ? pc : pmEma + EMA_ALPHA * (pc - pmEma);
    pmFast = std::isnan(pmFast) ? pc : pmFast + EMA_FAST * (pc - pmFast);
  }
  // … (lược bớt) …
  if (mode == MODE_REMOTE && millis() - remoteAt > REMOTE_TIMEOUT_MS) {
    printf("#MODE A (server im qua lau)\n");
    mode = MODE_AUTO; resetAuto();
  }
  if (mode == MODE_MANUAL || stall) return;
  bool inj = !std::isnan(injPm);
  if (!inj && !pmsFresh()) {
    hybrid.restartTicks = 0;
    return;  // mất cảm biến không đồng nghĩa với không khí tốt, giữ đích trước đó
  }
  float current = inj ? injPm : pc;
  int pct, out;
  if (hybridOn) {
    // Cây học từ E1 chỉ có lá 0/20/40. Dùng cây để xác nhận bật lại sát 25,
    // còn các bậc cao theo số đo thực để không bị giới hạn ở 40 %.
    int edgePct = localAutoPct(current);
    pct = hybrid.update(current, edgePct);
    int remote = mode == MODE_REMOTE ? remotePct : 0;
    out = hybrid.target(remote, duBoost(duSig));
    if (out > hybrid.target(remote)) autoSrc = "hybrid+du";
  // … (lược bớt) …
  if (pct == autoPct && fanTarget == out * FAN_MAX / 100) return;
  autoPct = pct;
  fanSetPercent(out);
```

Mỗi giây, `autoTick` làm lần lượt:

1. Nhân số bụi thô với hệ số hiệu chỉnh.
2. Cập nhật hai số trung bình: một chậm (khoảng 5 phút), một nhanh (khoảng 30 giây). Trung bình giúp bớt nhạy với một lần đo bất thường.
3. Nếu đang theo máy chủ mà 15 phút không có lệnh mới, tự chuyển sang tự động.
4. Nếu đang thủ công hoặc quạt đang bị khóa, dừng ở đây.
5. Nếu cảm biến cửa hút không có số mới, cũng dừng và **giữ nguyên mức quạt**. Không có số đo thì không thể kết luận là không khí tốt.
6. Tính mức quạt từ ba nguồn đề nghị ở mục 5.2.
7. Nếu mức thay đổi thì ra lệnh cho quạt và ghi nhật ký.

```mermaid
flowchart TD
  A["Mỗi giây"] --> B{"Thủ công hoặc quạt bị khóa?"}
  B -->|"Có"| Z["Không thay đổi"]
  B -->|"Không"| C{"Số đo bụi còn mới?"}
  C -->|"Không"| Z
  C -->|"Có"| D["Tra bảng mức quạt"]
  D --> E{"Mức là tắt?"}
  E -->|"Có"| F["Tắt quạt"]
  E -->|"Không"| G["Lấy mức cao nhất trong ba:<br/>đo tại chỗ, máy chủ (tối đa thêm một bậc), cây du"]
```

Phần lược bớt gồm việc lưu lịch sử cho hai cây và hai luật cũ (`ctl edge`, `ctl bang`) chỉ dùng khi làm thí nghiệm so sánh.

---

## 6. Liên lạc qua LoRa

**LoRa** là loại sóng vô tuyến đi xa, tốn ít điện, nhưng mỗi lần chỉ gửi được rất ít dữ liệu. Có thể coi nó như gửi điện tín: tin phải ngắn.

### 6.1. Lá thư 30 ký tự

Nguồn: [include/packet.h, dòng 20–36](include/packet.h#L20) · `Telemetry`

```cpp
struct __attribute__((packed)) Telemetry {
  uint8_t type;       // PKT_TELEMETRY
  uint8_t node;
  uint16_t seq;
  uint32_t ts;        // unix, từ RTC
  uint16_t pm1, pm25, pm10, pm25_out;  // µg/m³
  uint16_t co_mv;     // giai đoạn 1 gửi mV thô; ppm sau khi hiệu chuẩn R0
  int16_t temp_x10;   // °C × 10
  uint8_t rh;         // %
  uint8_t pwm;        // %
  uint8_t mode;       // Mode trong control.h: 0 thủ công, 1 tự động, 2 theo server
  uint16_t rpm;       // từ chân FG của motor
  uint16_t i_ma;      // NA16: chưa đo dòng motor
  int16_t eta_x1000;  // hiệu suất lọc × 1000
  uint8_t flags;
};
static_assert(sizeof(Telemetry) == 30, "gói telemetry phải 30 byte");
```

Mỗi lần gửi, nút điền các ô theo mẫu này: số thứ tự, giờ, bốn số đo bụi, CO, nhiệt độ, độ ẩm, mức quạt, chế độ, tốc độ quạt, hiệu suất lọc và một ô cảnh báo. Để tiết kiệm chỗ, nhiệt độ 28,9 °C được gửi thành số nguyên 289.

Ô `flags` chứa nhiều cảnh báo cùng lúc, mỗi cảnh báo là một công tắc bật/tắt: kẹt quạt, mất cảm biến cửa hút, mất cảm biến cửa xả, lỗi DHT11, đồng hồ sai giờ, cảm biến cửa xả bị lệch.

### 6.2. Gửi và chờ xác nhận

Nguồn: [node_idf/main/main.cpp, dòng 529–534, 540–542, 546–572](node_idf/main/main.cpp#L529) · `loraSend`

```cpp
static void loraSend() {
  Telemetry t{};
  t.type = PKT_TELEMETRY; t.node = NODE_ID; t.seq = seq++; t.ts = rtcOk ? rtcUnix : 0;
  bool pf = pmsFresh(), bf = bgFresh();
  t.pm1 = pf ? pm1 : NA16; t.pm25 = pf ? pm25 : NA16; t.pm10 = pf ? pm10 : NA16;
  t.pm25_out = bf ? pmOut : NA16;
  // … (lược bớt) …
  // η chỉ có nghĩa khi quạt đã chạy ≥ 60 s và cảm biến cửa xả không lệch; dưới 10 µg/m³ thì sai số tương đối quá lớn
  if (pf && bf && pm25 >= 10 && fanOnAt && millis() - fanOnAt >= 60000 && !bgDrift)
    t.eta_x1000 = lroundf(1000 * (1 - calNow(t.pwm) * pmOut / pm25));
  // … (lược bớt) …
  uint32_t toaMs = radio.getTimeOnAir(sizeof t) / 1000;
  uint32_t t0 = millis();
  int st = radio.transmit((uint8_t*)&t, sizeof t);
  loraSent++;
  if (st != RADIOLIB_ERR_NONE) { printf("#LORA_TX_ERR %d\n", st); radio.startReceive(); return; }

  radioFlag = false;  // DIO0 vừa báo TxDone, bỏ qua
  radio.startReceive();
  uint32_t wait = radio.getTimeOnAir(sizeof(Ack)) / 1000 + 300;
  uint32_t w0 = millis();
  while (!radioFlag && millis() - w0 < wait) vTaskDelay(1);

  bool acked = false;
  if (radioFlag) {
    Ack a{};
    if (radio.readData((uint8_t*)&a, sizeof a) == RADIOLIB_ERR_NONE && a.type == PKT_ACK && a.node == NODE_ID && a.seq == t.seq) {
      acked = true; loraAcked++; lastAckAt = millis();
      lastRssi = radio.getRSSI(); lastSnr = radio.getSNR();
      if (a.cmd_mode != CMD_NONE) applyCmd((Mode)a.cmd_mode, a.cmd_pwm, "lora");
    }
  }
  radioFlag = false;
  radio.startReceive();  // nghe liên tục giữa các lần gửi để nhận PKT_CMD ngay (nút có nguồn lưới)
  // #LORA,seq,ack,rtt_ms,toa_ms,ack_rssi,ack_snr
  printf("#LORA,%u,%d,%lu,%lu,%.1f,%.1f\n", t.seq, acked, acked ? (unsigned long)(millis() - t0) : 0UL, (unsigned long)toaMs,
         acked ? lastRssi : NAN, acked ? lastSnr : NAN);
}
```

1. Điền thư. Cảm biến nào không có số mới thì ghi "không có số", không gửi số cũ.
2. Tính **hiệu suất lọc**: bụi ra ít hơn bụi vào bao nhiêu phần. Chỉ tính khi quạt đã chạy đủ 60 giây và bụi thô từ 10 trở lên, vì trước đó số không đáng tin.
3. Phát thư, rồi chờ gateway trả lời "đã nhận" (gọi là ACK) trong chưa tới nửa giây.
4. Nếu lời xác nhận có kèm lệnh, thực hiện luôn.
5. Quay lại trạng thái nghe.

Không nhận được xác nhận thì nút **không gửi lại** lá thư đó. Một phút sau có số mới, nên một lần mất gần như không ảnh hưởng.

### 6.3. Nhận lệnh giữa chừng

Nguồn: [node_idf/main/main.cpp, dòng 581–594](node_idf/main/main.cpp#L581) · `pollDownlink`

```cpp
static void pollDownlink() {
  if (!radioFlag) return;
  radioFlag = false;
  Ack a{};
  size_t len = radio.getPacketLength();
  int st = radio.readData((uint8_t*)&a, sizeof a);
  if (st == RADIOLIB_ERR_NONE && len == sizeof a && a.type == PKT_CMD && a.node == NODE_ID && a.cmd_mode != CMD_NONE) {
    applyCmd((Mode)a.cmd_mode, a.cmd_pwm, "lora-cmd");
    printf("#CMD_RX %c %d\n", "MAR"[a.cmd_mode], a.cmd_pwm);  // mốc đo trễ lệnh trang giám sát → nút (server/cmd_latency.py)
    uint32_t earliest = lastLora + minIntervalS() * 1000;
    nextLora = (int32_t)(earliest - millis()) > 0 ? earliest : millis();  // báo trạng thái mới lên server ngay nếu được
  }
  radio.startReceive();
}
```

Giữa hai lần gửi, nút luôn nghe. Lệnh đúng loại, đúng số của nút thì được áp dụng ngay, không phải đợi tới lần gửi sau. Trong lần thử 10 lệnh ngày 14/12, từ lúc bấm trên trang giám sát tới lúc nút nhận mất khoảng 0,23 giây (trung vị), chậm nhất 0,77 giây.

Sau khi nhận lệnh, nút gửi trạng thái mới lên sớm nhất có thể nhưng vẫn cách gói trước ít nhất 23 giây. Khoảng nghỉ này do hàm `minIntervalS` tính, để thiết bị không chiếm sóng quá 1 % thời gian.

**Nếu hỏng:** màn hình báo `Loi module LoRa` (không thấy module, thường do dây lỏng) hoặc `Mat ket noi LoRa` (hơn 3 phút không có xác nhận). Quạt vẫn chạy theo chế độ hiện tại; nếu đang theo máy chủ thì sau 15 phút nút tự chuyển sang tự động.

---

## 7. Màn hình, nút bấm và lệnh gõ

### 7.1. Màn hình

Nguồn: [node_idf/main/main.cpp, dòng 695–701, 707–711](node_idf/main/main.cpp#L695) · `drawTft (hai ô số bụi)`

```cpp
  float pv[2] = {pm25 * PM25_K, pmOut * PM25_K * calNow(pctNow)};
  bool ok[2] = {pf, bf && fanNow && !bgDrift}, has[2] = {pf, bf};
  static const char* HEAD[2] = {"TRUOC LOC", "SAU LOC"};
  for (int k = 0; k < 2; k++) {
    int band = -1, x = k * HALF;
    if (ok[k]) { band = 0; while (pv[k] >= BANDS[band].max) band++; }
    uint16_t bg = band < 0 ? NOBAND_BG : BANDS[band].bg, fg = band < 0 ? tft::WHITE : BANDS[band].fg;
    // … (lược bớt) …
    snprintf(a, sizeof a, "%3ld", std::min(lroundf(pv[k]), 999L));
    tft::text(x + 4, HERO_Y + 12, 4, fg, bg, has[k] ? a : " --");
    snprintf(l, sizeof l, "%-12s", band >= 0 ? BANDS[band].name : !has[k] ? "MAT CB" : bgDrift ? "LECH" : "QUAT TAT");
    tft::text(x + 5, HERO_Y + 46, 1, fg, bg, l);
  }
```

Màn hình có hai ô lớn cạnh nhau: bụi **trước lọc** và **sau lọc**. Màu nền đổi theo mức: xanh lá (tốt), vàng (trung bình), cam (kém), đỏ (xấu), tím (rất xấu), nâu đỏ (nguy hại). Đây là số tức thời, không phải chỉ số AQI trên bản tin thời tiết.

Ô "sau lọc" chuyển xám và ghi `QUAT TAT` khi quạt đứng yên, vì lúc đó không khí không đi qua màng lọc.

Dòng dưới cùng chỉ hiện một cảnh báo, chọn theo mức nghiêm trọng:

Nguồn: [node_idf/main/main.cpp, dòng 736–739](node_idf/main/main.cpp#L736) · `drawTft (dòng cảnh báo)`

```cpp
  // cảnh báo: ưu tiên cái nặng nhất
  const char* al = stall ? "KET QUAT - bam nut de xoa" : !pf ? "Mat cam bien PMS5003" : !bf ? "Mat cam bien sau loc"
                 : radioOk && loraSent && !linkOk ? "Mat ket noi LoRa" : !radioOk ? "Loi module LoRa"
                 : bgDrift ? "PMS cua xa lech" : std::isnan(rh) ? "Loi cam bien DHT11" : !rtcOk ? "RTC chua dat gio" : "";
```

Sửa xong lỗi thứ nhất mà thấy lỗi thứ hai hiện ra là bình thường: lỗi đó có từ trước, chỉ bị che. Mọi thứ ổn thì dòng này ghi `He thong binh thuong`. Chữ trên màn hình không có dấu vì bộ chữ chỉ gồm ký tự tiếng Anh.

### 7.2. Nút bấm trên cột

Nguồn: [node_idf/main/main.cpp, dòng 229–240](node_idf/main/main.cpp#L229) · `pollButton`

```cpp
static void pollButton() {
  static int last = 1; static uint32_t changed = 0;
  int b = gpio_get_level(P_BTN);
  if (b == last || millis() - changed < 50) return;
  changed = millis(); last = b;
  if (b == 0) {
    stall = false; zeroSec = 0;
    mode = MODE_MANUAL;
    fanTarget = fanTarget ? 0 : lastOn;
    printf("#BTN fan %d%%\n", fanTarget * 100 / PWM_MAX);
  }
}
```

Bấm một lần, nút làm ba việc: mở khóa kẹt quạt, chuyển sang thủ công, và đảo trạng thái quạt (đang chạy thì tắt, đang tắt thì bật lại mức gần nhất). Điều kiện `< 50` bỏ qua các lần nảy của tiếp điểm trong 50 phần nghìn giây, để một lần bấm không bị tính thành nhiều lần.

**Chú ý an toàn:** khi quạt đang bị khóa do kẹt, bấm nút sẽ mở khóa **và cho quạt chạy lại ngay**. Hãy ngắt nguồn 24 V trước khi đưa tay vào cánh quạt.

Sau khi bấm nút, cột ở lại chế độ thủ công cho tới khi có lệnh khác.

### 7.3. Lệnh gõ từ máy tính

Khi nối cáp USB, người kỹ thuật có thể gõ lệnh. Hàm `handleCmd` so chữ gõ vào với từng lệnh đã biết:

Nguồn: [node_idf/main/main.cpp, dòng 603–606, 644–645](node_idf/main/main.cpp#L603) · `handleCmd`

```cpp
  if (!strncmp(s, "p ", 2)) applyCmd(MODE_MANUAL, std::clamp(v, 0L, 100L), "serial");
  else if (!strcmp(s, "m auto")) applyCmd(MODE_AUTO, 0, "serial");
  else if (!strcmp(s, "m manual")) applyCmd(MODE_MANUAL, fanTarget * 100 / FAN_MAX, "serial");
  else if (!strcmp(s, "s")) { stall = false; zeroSec = 0; printf("#OK clear stall\n"); }
  // … (lược bớt) …
  else printf("#CMD: inj <pm> <dpm> <gio> | inj off | du on|off|reset | du | ctl hybrid|edge|bang | mark <txt> | p <0-100> | m auto | m manual | s | probe | fg | sf <7-12> | i <giay> | raw | t <unix> | rtc | cal [<muc> <a>]\n");
}
```

| Lệnh | Tác dụng |
|---|---|
| `p 50` | Chạy quạt mức 50 %, chuyển sang thủ công |
| `m auto` | Chuyển sang tự động |
| `m manual` | Chuyển sang thủ công, giữ mức hiện tại |
| `s` | Mở khóa kẹt quạt |
| `rtc` | Xem đồng hồ |
| `cal` | Xem hệ số so hai cảm biến bụi |
| `probe` | Kiểm tra dây LoRa và dây quạt |

Các lệnh còn lại (`inj`, `ctl`, `du`, `mark`, `sf`, `i`, `raw`, `fg`, `edge`, `t`) dành cho thí nghiệm và bảo trì. Gõ một lệnh không có thật, nút sẽ in ra danh sách lệnh.

---

## 8. Gateway: người đưa thư

Gateway không đo gì và không quyết định gì. Nó nhận thư bằng sóng LoRa, dịch sang dạng máy chủ đọc được, rồi gửi qua Wi-Fi. Kênh trao đổi với máy chủ gọi là **MQTT**, hoạt động như bảng tin có nhiều mục: ai quan tâm mục nào thì đăng ký nhận mục đó.

### 8.1. Vòng làm việc

Nguồn: [gateway_idf/main/main.cpp, dòng 101–120](gateway_idf/main/main.cpp#L101) · `app_main (gateway)`

```cpp
extern "C" void app_main() {
    setvbuf(stdout, nullptr, _IONBF, 0);
    fcntl(STDIN_FILENO, F_SETFL, O_NONBLOCK);
    printf("#BOOT gateway idf\n");
    for (;;) {
        int st = radio.begin(LORA_FREQ, LORA_BW, LORA_SF, LORA_CR, LORA_SYNC, LORA_POWER, LORA_PREAMBLE);
        printf("#LORA init %d (0 = ok)\n", st);
        if (st == RADIOLIB_ERR_NONE) break;
        vTaskDelay(pdMS_TO_TICKS(5000));
    }
    startNetwork();
    listen();
    for (;;) {
        if (mod.SPIreadRegister(IRQ_FLAGS) & RX_DONE) receiveTelemetry();
        Command cmd;
        if (nextCommand(cmd)) sendCommand(cmd);
        pollSerial();
        vTaskDelay(pdMS_TO_TICKS(5));
    }
}
```

Lúc khởi động, gateway thử bật LoRa mỗi 5 giây cho tới khi được, rồi mới kết nối Wi-Fi. Sau đó nó lặp ba câu hỏi: có thư từ nút không, có lệnh từ máy chủ không, có lệnh gõ tay không.

### 8.2. Nhận số đo từ nút

Nguồn: [gateway_idf/main/main.cpp, dòng 45–64](gateway_idf/main/main.cpp#L45) · `receiveTelemetry`

```cpp
static void receiveTelemetry() {
    Telemetry t{};
    size_t len = radio.getPacketLength();
    int st = radio.readData(reinterpret_cast<uint8_t *>(&t), sizeof t);
    float rssi = radio.getRSSI(), snr = radio.getSNR();
    if (st != RADIOLIB_ERR_NONE || len != sizeof t || t.type != PKT_TELEMETRY) {
        listen();
        printf("#RX_ERR st=%d len=%u rssi=%.1f\n", st, unsigned(len), rssi);
        return;
    }
    NodeState &state = nodes[t.node];
    Ack ack = state.acknowledge(t);
    st = transmit(ack);  // ACK trước khi gửi MQTT để kịp cửa sổ nhận của nút.
    if (st != RADIOLIB_ERR_NONE) printf("#ACK_ERR st=%d\n", st);
    if (ack.cmd_mode != CMD_NONE)
        printf("#CMD_TX node %u mode %u pwm %u\n", t.node, ack.cmd_mode, ack.cmd_pwm);
    printf("#RX,%u,%u,%.1f,%.1f,%lu,%lu\n", t.node, t.seq, rssi, snr,
           (unsigned long)state.rx, (unsigned long)state.lost);
    publishTelemetry(t, state, rssi, snr);
}
```

1. Đọc thư, kiểm tra loại và độ dài. Thư lạ hoặc hỏng thì bỏ.
2. Trả lời "đã nhận" **trước**, gửi máy chủ **sau**, vì nút chỉ chờ chưa tới nửa giây.
3. Chuyển số đo lên máy chủ.

Gateway cũng đếm thư thất lạc. Thư số 12 rồi tới số 15 nghĩa là mất hai lá:

Nguồn: [gateway_idf/main/protocol.h, dòng 34–48](gateway_idf/main/protocol.h#L34) · `NodeState`

```cpp
struct NodeState {
    uint32_t rx = 0, lost = 0;
    uint16_t lastSeq = 0;
    uint8_t mode = CMD_NONE, pwm = 0;

    Ack acknowledge(const Telemetry &t) {
        if (rx && t.seq > lastSeq) lost += t.seq - lastSeq - 1;
        ++rx;
        lastSeq = t.seq;
        Ack ack{PKT_ACK, t.node, t.seq, mode, pwm};
        mode = CMD_NONE;
        pwm = 0;
        return ack;
    }
};
```

### 8.3. Chuyển lệnh xuống nút

Nguồn: [gateway_idf/main/main.cpp, dòng 66–73](gateway_idf/main/main.cpp#L66) · `sendCommand`

```cpp
static void sendCommand(const Command &cmd) {
    // Gửi ngay, đồng thời giữ lệnh mới nhất cho ACK kế tiếp nếu nút bỏ lỡ.
    nodes[cmd.node].mode = cmd.mode;
    nodes[cmd.node].pwm = cmd.pwm;
    printf("#CMD_RX node %u mode %u pwm %u\n", cmd.node, cmd.mode, cmd.pwm);
    int st = transmit({PKT_CMD, cmd.node, 0, cmd.mode, cmd.pwm});
    printf("#CMD_NOW node %u st %d\n", cmd.node, st);
}
```

Lệnh được phát đi ngay, đồng thời giữ một bản để kẹp vào lời xác nhận kế tiếp. Nếu nút lỡ lần đầu thì còn cơ hội thứ hai. Gateway chỉ giữ lệnh mới nhất cho mỗi nút, lệnh cũ bị thay thế.

Trước khi tới đây, lệnh đã qua hàm `parseCmd`:

Nguồn: [include/control.h, dòng 70–84](include/control.h#L70) · `parseCmd`

```cpp
inline bool parseCmd(const char* s, uint8_t& mode, uint8_t& pwm) {
  const char* m = strstr(s, "\"mode\"");
  if (!m || !(m = strchr(m + 6, ':'))) return false;
  do m++; while (*m == ' ');
  if (!strncmp(m, "\"auto\"", 6)) { mode = MODE_AUTO; pwm = 0; return true; }
  if (!strncmp(m, "\"manual\"", 8)) mode = MODE_MANUAL;
  else if (!strncmp(m, "\"remote\"", 8)) mode = MODE_REMOTE;
  else return false;
  const char* p = strstr(s, "\"pwm\"");
  if (!p || !(p = strchr(p, ':'))) return false;
  char* end; long v = strtol(p + 1, &end, 10);
  if (end == p + 1 || v < 0 || v > 100) return false;
  pwm = (uint8_t)v;
  return true;
}
```

Hàm này chỉ chấp nhận ba chế độ đã biết và mức quạt từ 0 đến 100. Lệnh thiếu mức quạt hoặc ghi 150 % bị từ chối.

### 8.4. Gửi lên máy chủ

Nguồn: [gateway_idf/main/network.cpp, dòng 112–118](gateway_idf/main/network.cpp#L112) · `publishTelemetry`

```cpp
void publishTelemetry(const Telemetry &t, const NodeState &state, float rssi, float snr) {
    char topic[32], json[512];
    snprintf(topic, sizeof topic, "cotloc/%u/telemetry", t.node);
    int len = formatTelemetry(json, sizeof json, t, state, rssi, snr, time(nullptr));
    if (len < 0 || !connected || esp_mqtt_client_enqueue(mqtt, topic, json, len, 0, 0, true) < 0)
        printf("#MQTT publish fail\n");
}
```

Số đo được viết thành một dòng chữ có nhãn, ví dụ `"pm25":31`, rồi đăng vào mục `cotloc/1/telemetry` của bảng tin.

**Nếu hỏng:**

- Mất Wi-Fi: gateway tự kết nối lại. Số đo đến trong lúc mất mạng **không được lưu**, nên biểu đồ sẽ có khoảng trống. Nút vẫn nhận xác nhận bình thường.
- Trang giám sát báo gateway "offline": gateway mất điện hoặc mất mạng.

---

## 9. Ví dụ trọn vẹn: một đợt bụi đi qua

Cột đang ở chế độ tự động, không khí tốt, quạt tắt. Bảng dưới chạy đúng luật trong `control.h`, với giả thiết cây quyết định thứ nhất chưa đồng ý bật sớm và cây `du` không nâng.

| PM2.5 (µg/m³) | Quạt | Lý do |
|---|---|---|
| 18 | tắt | Dưới 25, quạt tắt |
| 26 | tắt | Chạm vùng 25–28, chờ lần 1 |
| 26 | tắt | Chờ lần 2 |
| 26 | 40 % | Đủ ba lần, bật quạt |
| 35 | 40 % | Vẫn trong mức trung bình |
| 52 | 60 % | Vượt 50, tăng ngay |
| 85 | 80 % | Vượt 80, tăng ngay |
| 155 | 95 % | Vượt 150, chạy mạnh nhất |
| 148 | 95 % | Dưới 150 nhưng chưa dưới 147, giữ |
| 146 | 80 % | Dưới 147, giảm một bậc |
| 78 | 80 % | Dưới 80 nhưng chưa dưới 77, giữ |
| 76 | 60 % | Dưới 77, giảm |
| 48 | 60 % | Dưới 50 nhưng chưa dưới 47, giữ |
| 46 | 40 % | Dưới 47, giảm |
| 26 | 40 % | Vẫn từ 25 trở lên, giữ |
| 24 | tắt | Dưới 25, tắt ngay |

Cùng chuỗi việc đó nhìn theo hàm, khi số thô của cảm biến là 100:

| Bước | Hàm | Kết quả |
|---|---|---|
| 1 | `readDust` gọi `pmsParse` | Thư hợp lệ, PM2.5 thô = 100 |
| 2 | `autoTick` | Hiệu chỉnh: 100 × 0,30 = 30 |
| 3 | `HybridFan::update` | Từ 28 trở lên nên bật ngay, mức 40 % |
| 4 | `HybridFan::target` | Không có đề nghị nào khác, giữ 40 % |
| 5 | `fanSetPercent` | Ghi mức muốn tới |
| 6 | `fanTick` | Quạt tăng dần, khoảng 8 giây thì tới |
| 7 | `rpmTick` | Thấy quạt quay, không báo kẹt |
| 8 | `drawTft` | Ô trước lọc màu vàng, số 30, `TRUNG BINH` |
| 9 | `loraSend` | Trong vòng một phút, gửi số đo cho gateway |
| 10 | `receiveTelemetry`, `publishTelemetry` | Gateway xác nhận và chuyển lên máy chủ |

---

## 10. Tra cứu

### 10.1. Danh sách hàm của nút

| Hàm | Dòng | Việc |
|---|---|---|
| `millis` | [main.cpp:47](node_idf/main/main.cpp#L47) | Cho biết đã chạy bao nhiêu phần nghìn giây |
| `calIdx` | [main.cpp:80](node_idf/main/main.cpp#L80) | Chọn hệ số so hai cảm biến ứng với mức quạt gần nhất |
| `calNow` | [main.cpp:81](node_idf/main/main.cpp#L81) | Lấy hệ số so hai cảm biến cho mức quạt hiện tại |
| `resetAuto` | [main.cpp:115](node_idf/main/main.cpp#L115) | Xóa trí nhớ của bộ chọn mức quạt để tính lại từ đầu |
| `fanWrite` | [main.cpp:123](node_idf/main/main.cpp#L123) | Gửi tín hiệu công suất ra quạt |
| `fanAttach` | [main.cpp:124](node_idf/main/main.cpp#L124) | Nối tín hiệu điều khiển vào đúng chân quạt |
| `fanInit` | [main.cpp:129](node_idf/main/main.cpp#L129) | Chuẩn bị quạt, giữ quạt tắt |
| `fgPcnt` | [main.cpp:143](node_idf/main/main.cpp#L143) | Chuẩn bị bộ đếm xung tốc độ, có lọc nhiễu |
| `fgTake` | [main.cpp:157](node_idf/main/main.cpp#L157) | Lấy số xung vừa đếm rồi đếm lại từ 0 |
| `rpmTick` | [main.cpp:158](node_idf/main/main.cpp#L158) | Tính tốc độ quạt và phát hiện kẹt |
| `fgReport` | [main.cpp:172](node_idf/main/main.cpp#L172) | In số xung để kiểm tra nhiễu |
| `fanTick` | [main.cpp:176](node_idf/main/main.cpp#L176) | Dịch tốc độ quạt từng nấc nhỏ |
| `fanSetPercent` | [main.cpp:180](node_idf/main/main.cpp#L180) | Ghi mức quạt muốn tới |
| `applyCmd` | [main.cpp:187](node_idf/main/main.cpp#L187) | Đổi chế độ hoặc mức quạt theo lệnh |
| `probeLora` | [main.cpp:206](node_idf/main/main.cpp#L206) | Kiểm tra module LoRa có trả lời không |
| `probeFanPin` | [main.cpp:220](node_idf/main/main.cpp#L220) | Kiểm tra dây điều khiển quạt |
| `pollButton` | [main.cpp:229](node_idf/main/main.cpp#L229) | Xử lý nút bấm trên cột |
| `uartInit` | [main.cpp:243](node_idf/main/main.cpp#L243) | Mở đường nối tới cảm biến bụi |
| `readDust` | [main.cpp:251](node_idf/main/main.cpp#L251) | Đọc hai cảm biến bụi |
| `pmsFresh` | [main.cpp:270](node_idf/main/main.cpp#L270) | Hỏi số bụi cửa hút còn mới không |
| `bgFresh` | [main.cpp:271](node_idf/main/main.cpp#L271) | Hỏi số bụi cửa xả còn mới không |
| `localAutoPct` | [main.cpp:281](node_idf/main/main.cpp#L281) | Hỏi cây quyết định thứ nhất hoặc tra bảng dự phòng |
| `edgeReport` | [main.cpp:317](node_idf/main/main.cpp#L317) | Đo tốc độ chạy của cây thứ nhất |
| `duPush` | [main.cpp:339](node_idf/main/main.cpp#L339) | Ghi thêm một số bụi vào lịch sử 15 phút |
| `duFill` | [main.cpp:340](node_idf/main/main.cpp#L340) | Đặt toàn bộ lịch sử về một giá trị |
| `duAgo` | [main.cpp:341](node_idf/main/main.cpp#L341) | Lấy lại số bụi ở thời điểm trước |
| `duBoost` | [main.cpp:342](node_idf/main/main.cpp#L342) | Hỏi cây `du` xem có nên nâng quạt sớm |
| `autoTick` | [main.cpp:359](node_idf/main/main.cpp#L359) | Chọn mức quạt mỗi giây |
| `heatWrite` | [main.cpp:411](node_idf/main/main.cpp#L411) | Chỉnh công suất nung cảm biến CO |
| `mq7Init` | [main.cpp:412](node_idf/main/main.cpp#L412) | Chuẩn bị cảm biến CO |
| `mq7Tick` | [main.cpp:429](node_idf/main/main.cpp#L429) | Chạy chu kỳ nung và đọc cảm biến CO |
| `dhtWait` | [main.cpp:441](node_idf/main/main.cpp#L441) | Đo độ dài một xung của DHT11 |
| `dhtRead` | [main.cpp:446](node_idf/main/main.cpp#L446) | Đọc nhiệt độ và độ ẩm |
| `bcd` | [main.cpp:466](node_idf/main/main.cpp#L466) | Đổi cách viết số của đồng hồ sang số thường |
| `tobcd` | [main.cpp:467](node_idf/main/main.cpp#L467) | Đổi ngược lại |
| `daysFromCivil` | [main.cpp:468](node_idf/main/main.cpp#L468) | Đếm số ngày từ năm 1970, dùng để tính giờ |
| `rtcInit` | [main.cpp:472](node_idf/main/main.cpp#L472) | Tìm đồng hồ và mở kết nối |
| `rtcRead` | [main.cpp:485](node_idf/main/main.cpp#L485) | Đọc và kiểm tra giờ |
| `rtcSet` | [main.cpp:492](node_idf/main/main.cpp#L492) | Đặt lại giờ |
| `calLoad` | [main.cpp:503](node_idf/main/main.cpp#L503) | Đọc hệ số đã lưu khi khởi động |
| `calCmd` | [main.cpp:511](node_idf/main/main.cpp#L511) | Xem hoặc đổi hệ số rồi lưu lại |
| `onRadio` | [main.cpp:527](node_idf/main/main.cpp#L527) | Báo có sự kiện từ module LoRa |
| `loraSend` | [main.cpp:529](node_idf/main/main.cpp#L529) | Gửi số đo và chờ xác nhận |
| `minIntervalS` | [main.cpp:575](node_idf/main/main.cpp#L575) | Tính khoảng nghỉ tối thiểu giữa hai lần gửi |
| `pollDownlink` | [main.cpp:581](node_idf/main/main.cpp#L581) | Nhận lệnh giữa hai lần gửi |
| `handleCmd` | [main.cpp:597](node_idf/main/main.cpp#L597) | Hiểu và thực hiện lệnh gõ |
| `pollSerial` | [main.cpp:647](node_idf/main/main.cpp#L647) | Gom ký tự gõ vào thành một lệnh |
| `drawTft` | [main.cpp:675](node_idf/main/main.cpp#L675) | Vẽ toàn bộ màn hình |
| `printCsv` | [main.cpp:750](node_idf/main/main.cpp#L750) | In một dòng số liệu mỗi giây |
| `app_main` | [main.cpp:765](node_idf/main/main.cpp#L765) | Khởi động và chạy vòng lặp chính |

### 10.2. Hàm vẽ màn hình

| Hàm | Dòng | Việc |
|---|---|---|
| `cmd` | [tft.h:21](node_idf/main/tft.h#L21) | Gửi một chỉ thị cho màn hình |
| `blit` | [tft.h:24](node_idf/main/tft.h#L24) | Đẩy một mảng điểm ảnh lên màn hình |
| `init` | [tft.h:30](node_idf/main/tft.h#L30) | Đánh thức và cài đặt màn hình |
| `text` | [tft.h:66](node_idf/main/tft.h#L66) | Viết một dòng chữ |
| `fill` | [tft.h:87](node_idf/main/tft.h#L87) | Tô một ô màu |

### 10.3. Hàm và khối dùng chung

| Hàm | Dòng | Việc |
|---|---|---|
| `goodOff` | [control.h:23](include/control.h#L23) | Quy tắc tắt quạt khi không khí tốt, dùng cho luật cũ |
| `pmBand` | [control.h:26](include/control.h#L26) | Đổi số bụi thành bậc 0–4 |
| `autoBand` | [control.h:27](include/control.h#L27) | Chọn bậc có khoảng đệm, dùng cho luật cũ |
| `hybridBand` | [control.h:36](include/control.h#L36) | Chọn bậc: lên ngay, xuống có khoảng đệm |
| `HybridFan` | [control.h:43](include/control.h#L43) | Giữ bậc hiện tại và gộp các đề nghị mức quạt |
| `parseCmd` | [control.h:70](include/control.h#L70) | Đọc và kiểm tra lệnh của máy chủ |
| `pmsParse` | [frames.h:7](include/frames.h#L7) | Kiểm tra và đọc thư của PMS5003 |
| `bgsyParse` | [frames.h:20](include/frames.h#L20) | Đọc cảm biến đời cũ, không còn dùng trên nút |
| `FrameSync` | [frames.h:29](include/frames.h#L29) | Tìm chỗ bắt đầu và gom đủ một lá thư |
| `Telemetry` | [packet.h:20](include/packet.h#L20) | Mẫu thư số đo, 30 byte |
| `Ack` | [packet.h:40](include/packet.h#L40) | Mẫu thư xác nhận và lệnh, 6 byte |
| `edgePredict` | [edge_tree.h:14](node_idf/main/edge_tree.h#L14) | Đi hết cây quyết định thứ nhất |
| `duPredict` | [du_tree.h:13](node_idf/main/du_tree.h#L13) | Đi hết cây `du` |

### 10.4. Danh sách hàm của gateway

| Hàm | Dòng | Việc |
|---|---|---|
| `listen` | [main.cpp:21](gateway_idf/main/main.cpp#L21) | Chuyển LoRa sang trạng thái nghe |
| `transmit` | [main.cpp:27](gateway_idf/main/main.cpp#L27) | Phát một gói và chờ phát xong |
| `receiveTelemetry` | [main.cpp:45](gateway_idf/main/main.cpp#L45) | Nhận số đo, xác nhận, chuyển lên máy chủ |
| `sendCommand` | [main.cpp:66](gateway_idf/main/main.cpp#L66) | Phát lệnh xuống nút |
| `pollSerial` | [main.cpp:75](gateway_idf/main/main.cpp#L75) | Xử lý lệnh gõ tay |
| `app_main` | [main.cpp:101](gateway_idf/main/main.cpp#L101) | Khởi động và chạy vòng lặp chính |
| `mqttEvent` | [network.cpp:18](gateway_idf/main/network.cpp#L18) | Xử lý kết nối bảng tin và lệnh nhận được |
| `wifiEvent` | [network.cpp:49](gateway_idf/main/network.cpp#L49) | Kết nối lại khi mất Wi-Fi |
| `startNetwork` | [network.cpp:68](gateway_idf/main/network.cpp#L68) | Bật Wi-Fi và MQTT |
| `nextCommand` | [network.cpp:108](gateway_idf/main/network.cpp#L108) | Lấy lệnh kế tiếp trong hàng chờ |
| `publishTelemetry` | [network.cpp:112](gateway_idf/main/network.cpp#L112) | Gửi số đo lên máy chủ |
| `decodeCommand` | [protocol.h:13](gateway_idf/main/protocol.h#L13) | Xác định lệnh dành cho nút nào |
| `NodeState` | [protocol.h:34](gateway_idf/main/protocol.h#L34) | Đếm thư nhận, thư mất và giữ lệnh chờ |
| `formatTelemetry` | [protocol.h:51](gateway_idf/main/protocol.h#L51) | Viết số đo thành dòng chữ có nhãn |

### 10.5. Từ điển thuật ngữ

| Từ | Nghĩa |
|---|---|
| ACK | Lời xác nhận "đã nhận" |
| Byte | Đơn vị dữ liệu nhỏ, gần bằng một ký tự |
| Cây quyết định | Mô hình AI đơn giản, trả lời bằng một chuỗi câu hỏi có/không |
| EMA | Trung bình có ưu tiên số đo mới |
| ESP32, ESP32-S3 | Tên loại chip điều khiển trong gateway và nút |
| Hiệu suất lọc (η) | Tỉ lệ bụi bị màng lọc giữ lại |
| JSON | Cách viết dữ liệu thành chữ kèm nhãn |
| LoRa | Sóng vô tuyến đi xa, ít dữ liệu |
| MQTT | Cách trao đổi tin nhắn theo kiểu bảng tin |
| Nạp | Chép firmware vào chip |
| PM2.5 | Bụi mịn đường kính từ 2,5 phần nghìn milimét trở xuống |
| PWM | Cách chỉnh công suất bằng tắt mở điện rất nhanh |
| RPM | Số vòng quay mỗi phút |
| RSSI | Độ mạnh sóng thu được; càng gần 0 càng mạnh |
| RTC | Đồng hồ có pin riêng |
| Trễ (hysteresis) | Khoảng đệm giữa mốc lên và mốc xuống, tránh đổi mức liên tục |
| Watchdog | Bộ phận tự khởi động lại thiết bị khi chương trình treo |

Một số tên trong mã còn mang chữ `BGSY` hoặc `bg`. Đó là tên cảm biến cửa xả đời cũ. Hiện các biến này chứa số của PMS5003 thứ hai.

### 10.6. Những điểm còn hạn chế

| Điểm | Ảnh hưởng |
|---|---|
| Sau khi mất điện, nút về thủ công và quạt tắt | Cột không tự lọc lại cho tới khi có lệnh. Cần đổi `BOOT_MODE` khi lắp thật |
| Hệ số hiệu chỉnh bụi 0,30 còn tạm | Sai hệ số thì quạt bật sớm hoặc muộn hơn thực tế |
| Hệ số so hai cảm biến mặc định là 1,0, trong khi phép đo ngày 14/12 cho 1,154 | Nếu chưa đặt bằng lệnh `cal`, hiệu suất lọc trên màn hình cao hơn thực tế |
| Số CO là điện áp thô | Không dùng để đánh giá an toàn |
| Số xung mỗi vòng quạt (6) và tốc độ tăng 5 điểm mỗi giây là giả định | Tốc độ vòng/phút có thể sai tỉ lệ |
| Mất cảm biến cửa hút thì quạt giữ mức cũ không giới hạn thời gian | Quạt có thể tắt hoặc chạy mãi nếu không ai xem cảnh báo |
| Gói LoRa và kết nối MQTT không mã hóa; LoRa không kiểm tra người gửi | Người có thiết bị cùng cài đặt có thể đọc số đo hoặc gửi lệnh giả |
| Số đo không được lưu khi mất Wi-Fi | Biểu đồ có khoảng trống |
| Cây `du` bản 23/12 chưa nạp | Nút hiện vẫn có thể bật quạt sớm khi bụi dưới 25 |
