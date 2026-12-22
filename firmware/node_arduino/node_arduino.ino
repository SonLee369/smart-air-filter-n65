// ===== Bản Arduino IDE của src/node/main.cpp (cùng nội dung, chỉ thêm phần hướng dẫn này) =====
// Board: Tools → Board → esp32 → "ESP32S3 Dev Module"
//   Flash Size: 16MB | PSRAM: "OPI PSRAM" | USB CDC On Boot: "Enabled" | Partition: "16M Flash (3MB APP/9.9MB FATFS)"
// Thư viện (Library Manager): RadioLib **7.x** (bản 8.0 đổi API, không biên dịch được), DHT sensor library, Adafruit Unified Sensor, RTClib,
//   Adafruit ST7735 and ST7789 Library, Adafruit GFX Library
// frames.h, packet.h, radio_cfg.h là bản sao của firmware/include/ — sửa ở đó thì chép lại vào đây.
// Serial Monitor: 115200 baud, kết thúc dòng "Newline" để gõ lệnh (p 50, probe, scan, raw, t <unix>, sf 9, i 25).

// Firmware nút cột lọc – GIAI ĐOẠN 1 (bàn thử). ESP32-S3-DevKitC-1 N16R8.
// In CSV 1 Hz qua USB, gửi gói LoRa định kỳ và chờ ACK, điều khiển quạt bằng lệnh serial hoặc nút bấm.
// Dòng bắt đầu bằng '#' là log/trạng thái; còn lại là CSV (đọc bằng pandas với comment='#').
#include <Arduino.h>
#include <esp_task_wdt.h>
#include <algorithm>
#include <SPI.h>
#include <Wire.h>
#include <RadioLib.h>
#include <DHT.h>
#include <RTClib.h>
#include <Adafruit_ST7735.h>
#include "frames.h"
#include "packet.h"
#include "radio_cfg.h"
#include "control.h"

constexpr uint8_t NODE_ID = 1;

// ---- Chân (buoc1_ke_hoach_do_an.md, mục 4.3) ----
constexpr int P_PMS_RX = 18, P_PMS_TX = 17, P_PMS_SET = 16;
constexpr int P_BGSY_RX = 7;
constexpr int P_MQ7_AO = 4, P_MQ7_HEAT = 5;
constexpr int P_DHT = 15;
constexpr int P_FAN_PWM = 46, P_FAN_FG = 41;  // motor BLDC 24 V: PWM và FG (xung tốc độ, cực góp hở)
constexpr int FG_PPR = 6;  // xung FG mỗi vòng [CẦN KIỂM CHỨNG datasheet motor]
constexpr int P_LORA_NSS = 10, P_LORA_MOSI = 11, P_LORA_SCK = 12, P_LORA_MISO = 13, P_LORA_RST = 14, P_LORA_DIO0 = 21;
constexpr int P_TFT_SCK = 47, P_TFT_MOSI = 48, P_TFT_CS = 38, P_TFT_DC = 39, P_TFT_RST = 40;
constexpr int P_SDA = 8, P_SCL = 9;
constexpr int P_BTN = 6;

// ---- Hệ số: CẦN HIỆU CHUẨN trên phần cứng thật ----
constexpr float DIV_MQ7 = 25.0f / 15;              // chia áp 10k/15k
constexpr float CAL_A = 1.0f, CAL_B = 0.0f;        // PM2.5_PMS = A·PM2.5_BG + B, lấy từ bài T5
constexpr uint32_t MQ7_T_HI = 60000, MQ7_T_LO = 90000;
constexpr uint8_t MQ7_DUTY_LO = 23;                // (1,4/4,7)^2 × 255 ≈ 9%
constexpr int PWM_MAX = 1023, RAMP_STEP = 20;      // mỗi 50 ms → 0→100% ≈ 2,5 s
constexpr int FAN_MAX = PWM_MAX * 95 / 100;        // đo thực tế: 100% (mức cao liên tục) làm driver motor dừng; tốc độ bão hòa từ ~85%
constexpr uint32_t STALE_MS = 5000;
constexpr Mode BOOT_MODE = MODE_MANUAL;            // bàn thử: quạt đứng yên khi cấp điện; khi lắp cột đổi thành MODE_AUTO
constexpr uint32_t REMOTE_TIMEOUT_MS = 15UL * 60 * 1000;  // server im quá 15 phút → về MODE_AUTO
constexpr float EMA_ALPHA = 1.0f / 300;           // trung bình trượt mũ PM2.5, hằng số thời gian ~5 phút (cập nhật 1 Hz)
constexpr bool USE_RTC = false;  // tạm tắt DS1307; ts = 0, gateway đóng dấu giờ NTP thay

// ---- Thiết bị ----
SX1278 radio = new Module(P_LORA_NSS, P_LORA_DIO0, P_LORA_RST, RADIOLIB_NC, SPI);
SPIClass tftSPI(HSPI);
Adafruit_ST7735 tft(&tftSPI, P_TFT_CS, P_TFT_DC, P_TFT_RST);
DHT dht(P_DHT, DHT11);
RTC_DS1307 rtc;

// ---- Trạng thái ----
FrameSync<PMS_LEN> pmsSync;
FrameSync<BGSY_LEN> bgSync;
uint16_t pm1 = NA16, pm25 = NA16, pm10 = NA16, pmOut = NA16;
uint32_t pmsAt = 0, bgAt = 0, pmsOk = 0, pmsBad = 0, bgOk = 0, bgBad = 0;
bool rawBgsy = false, rtcOk = false;
float tempC = NAN, rh = NAN;
int coMv = -1; bool mqHi = true; uint32_t mqT0;
int fanTarget = 0, fanNow = 0, lastOn = PWM_MAX / 2;
bool stall = false; uint8_t zeroSec = 0;
Mode mode = BOOT_MODE; uint32_t remoteAt = 0; float pmEma = NAN; int autoLvl = 0;
constexpr int STALL_MIN_DUTY = PWM_MAX * 15 / 100;  // dưới mức này motor có thể chưa đủ lực quay
constexpr uint8_t STALL_SEC = 5;                     // đo 03/12: từ đứng yên, FG có xung sau ~2 s ở 47% duty
volatile bool radioFlag = false;
bool radioOk = false;
uint16_t seq = 0; uint32_t loraSent = 0, loraAcked = 0, loraIntervalS = 60;
float lastRssi = NAN, lastSnr = NAN;

// ---- Quạt ----
volatile uint32_t fgCount = 0, fgLast = 0, fgRaw = 0, fgIv[64]; volatile uint8_t fgI = 0;
uint32_t rpmNow = 0;
void IRAM_ATTR onFg() {
  uint32_t n = micros();
  fgIv[fgI++ & 63] = n - fgRaw; fgRaw = n;  // khoảng cách thô giữa các sườn, cho lệnh 'fg'
  if (n - fgLast > 100) { fgCount++; fgLast = n; }  // bỏ nhiễu < 100 µs (trần 100 000 rpm với 6 xung/vòng)
}
void rpmTick() {  // gọi khoảng mỗi 1 s; chia cho thời gian thật để khử lệch cửa sổ
  static uint32_t t0 = 0;
  uint32_t now = millis(), dt = now - t0; t0 = now;
  noInterrupts(); uint32_t n = fgCount; fgCount = 0; interrupts();
  rpmNow = dt ? n * 60000UL / (dt * FG_PPR) : 0;
  // Bài T4: quạt đã hết dốc tăng, duty đủ lớn mà FG im lặng STALL_SEC giây liền → kẹt, mất nguồn 24 V hoặc đứt dây FG
  if (fanNow >= STALL_MIN_DUTY && fanNow == fanTarget && rpmNow == 0) {
    if (++zeroSec >= STALL_SEC && !stall) {
      stall = true; fanTarget = fanNow = 0; ledcWrite(P_FAN_PWM, 0);
      Serial.println("#FAN_STALL quat dung, go 's' hoac bam nut de xoa");
    }
  } else zeroSec = 0;
}
// Lệnh 'fg': phân bố 64 khoảng cách sườn FG gần nhất. Tín hiệu thật → các khoảng gần bằng nhau; nhiễu → rải rác.
void fgReport() {
  uint32_t v[64];
  noInterrupts(); for (int i = 0; i < 64; i++) v[i] = fgIv[i]; interrupts();
  std::sort(v, v + 64);
  Serial.printf("#FG us min %lu p10 %lu p50 %lu p90 %lu max %lu -> %lu Hz (p50)\n",
                v[0], v[6], v[32], v[57], v[63], v[32] ? 1000000UL / v[32] : 0UL);
}
void fanTick() {
  fanNow += constrain(fanTarget - fanNow, -RAMP_STEP, RAMP_STEP);
  ledcWrite(P_FAN_PWM, fanNow);
}

void fanSetPercent(int pct) {
  if (stall) { Serial.println("#ERR dang khoa do ket quat, go 's'"); return; }
  fanTarget = constrain(pct, 0, 100) * FAN_MAX / 100;  // p 100 → duty 95%
  if (fanTarget) lastOn = fanTarget;
}

// Đổi chế độ / mức quạt từ một nguồn lệnh (serial, nút, LoRa). Lệnh mới luôn thắng lệnh cũ.
void applyCmd(Mode m, int pct, const char* src) {
  if (m == MODE_REMOTE) remoteAt = millis();
  if (m != mode) Serial.printf("#MODE %c (%s)\n", "MAR"[m], src);
  mode = m;
  if (m == MODE_AUTO) { autoLvl = -1; return; }  // autoTick đặt mức ở giây kế tiếp
  fanSetPercent(pct);
  if (!stall) Serial.printf("#OK fan %d%% (%s)\n", pct, src);
}


// Thả nổi chân PWM để xem motor có tự kéo lên không (GPIO46 không có ADC nên chỉ đọc mức logic).
// Mức 1 → motor có điện trở kéo lên bên trong; đo bằng đồng hồ xem có phải 5 V không.
void probeFanPin() {
  ledcDetach(P_FAN_PWM);
  pinMode(P_FAN_PWM, INPUT);
  delay(20);
  int lv = digitalRead(P_FAN_PWM);
  ledcAttach(P_FAN_PWM, 20000, 10); ledcWrite(P_FAN_PWM, fanNow);
  Serial.printf("#PROBE pwm pin tha noi = muc %d\n", lv);
}

// ---- Cảm biến ----
void readDust() {
  while (Serial1.available())
    if (pmsSync.push(Serial1.read())) {
      uint16_t a, b, c;
      if (pmsParse(pmsSync.buf, a, b, c)) { pm1 = a; pm25 = b; pm10 = c; pmsAt = millis(); pmsOk++; }
      else pmsBad++;
    }
  while (Serial2.available()) {
    uint8_t c = Serial2.read();
    if (rawBgsy) Serial.printf("#BG %02X\n", c);
    if (bgSync.push(c)) {
      uint16_t v;
      if (bgsyParse(bgSync.buf, v)) { pmOut = v; bgAt = millis(); bgOk++; }
      else bgBad++;
    }
  }
}
bool pmsFresh() { return pmsAt && millis() - pmsAt < STALE_MS; }
bool bgFresh() { return bgAt && millis() - bgAt < STALE_MS; }

// Gọi 1 Hz: cập nhật PM2.5 trung bình trượt; MODE_AUTO thì chọn mức quạt; MODE_REMOTE quá hạn thì về AUTO.
void autoTick() {
  if (pmsFresh()) pmEma = isnan(pmEma) ? pm25 : pmEma + EMA_ALPHA * (pm25 - pmEma);
  if (mode == MODE_REMOTE && millis() - remoteAt > REMOTE_TIMEOUT_MS) {
    Serial.println("#MODE A (server im qua lau)");
    mode = MODE_AUTO; autoLvl = -1;
  }
  if (mode != MODE_AUTO || stall || isnan(pmEma)) return;  // chưa có PM2.5: giữ nguyên quạt
  int lvl = autoLvl < 0 ? pmBand(pmEma) : autoBand(autoLvl, pmEma);
  if (lvl != autoLvl) {
    autoLvl = lvl;
    fanSetPercent(AUTO_PWM[lvl]);
    Serial.printf("#AUTO pm25_ema %.1f -> muc %d, quat %u%%\n", pmEma, lvl, AUTO_PWM[lvl]);
  }
}

void mq7Tick() {  // 60 s ở 5 V, 90 s ở ~1,4 V hiệu dụng; chỉ đọc ở cuối pha thấp
  uint32_t dt = millis() - mqT0;
  if (mqHi && dt >= MQ7_T_HI) { mqHi = false; ledcWrite(P_MQ7_HEAT, MQ7_DUTY_LO); mqT0 = millis(); }
  else if (!mqHi && dt >= MQ7_T_LO) {
    coMv = analogReadMilliVolts(P_MQ7_AO) * DIV_MQ7;
    mqHi = true; ledcWrite(P_MQ7_HEAT, 255); mqT0 = millis();
  }
}

// DS1307 có mặt, đang chạy và năm hợp lý (bus I2C lỗi thường trả về giá trị rác).
bool rtcValid() { return rtc.begin() && rtc.isrunning() && rtc.now().year() >= 2025 && rtc.now().year() < 2100; }
uint32_t nowUnix() { return rtcOk ? rtc.now().unixtime() : 0; }

// ---- LoRa ----
void IRAM_ATTR onRadio() { radioFlag = true; }

void loraSend() {
  Telemetry t{};
  t.type = PKT_TELEMETRY; t.node = NODE_ID; t.seq = seq++; t.ts = nowUnix();
  bool pf = pmsFresh(), bf = bgFresh();
  t.pm1 = pf ? pm1 : NA16; t.pm25 = pf ? pm25 : NA16; t.pm10 = pf ? pm10 : NA16;
  t.pm25_out = bf ? pmOut : NA16;
  t.co_mv = coMv < 0 ? NA16 : coMv;
  t.temp_x10 = isnan(tempC) ? NA_I16 : (int16_t)lroundf(tempC * 10);
  t.rh = isnan(rh) ? 0xFF : (uint8_t)lroundf(rh);
  t.pwm = fanNow * 100 / PWM_MAX; t.mode = mode; t.rpm = rpmNow; t.i_ma = NA16;
  t.eta_x1000 = NA_I16;
  if (pf && bf && pm25 >= 10)  // dưới 10 µg/m³ thì sai số tương đối quá lớn
    t.eta_x1000 = lroundf(1000 * (pm25 - (CAL_A * pmOut + CAL_B)) / pm25);
  t.flags = (stall ? F_FAN_STALL : 0) | (pf ? 0 : F_PMS_STALE) | (bf ? 0 : F_BGSY_STALE) |
            (isnan(rh) ? F_DHT_FAIL : 0) | (rtcOk ? 0 : F_RTC_INVALID);

  uint32_t toaMs = radio.getTimeOnAir(sizeof t) / 1000;
  uint32_t t0 = millis();
  int st = radio.transmit((uint8_t*)&t, sizeof t);
  loraSent++;
  if (st != RADIOLIB_ERR_NONE) { Serial.printf("#LORA_TX_ERR %d\n", st); return; }

  radioFlag = false;  // DIO0 vừa báo TxDone, bỏ qua
  radio.startReceive();
  uint32_t wait = radio.getTimeOnAir(sizeof(Ack)) / 1000 + 300;
  uint32_t w0 = millis();
  while (!radioFlag && millis() - w0 < wait) delay(1);

  bool acked = false;
  if (radioFlag) {
    Ack a{};
    if (radio.readData((uint8_t*)&a, sizeof a) == RADIOLIB_ERR_NONE && a.type == PKT_ACK && a.node == NODE_ID && a.seq == t.seq) {
      acked = true; loraAcked++;
      lastRssi = radio.getRSSI(); lastSnr = radio.getSNR();
      if (a.cmd_mode != CMD_NONE) applyCmd((Mode)a.cmd_mode, a.cmd_pwm, "lora");
    }
  }
  radio.standby();
  // #LORA,seq,ack,rtt_ms,toa_ms,ack_rssi,ack_snr
  Serial.printf("#LORA,%u,%d,%lu,%lu,%.1f,%.1f\n", t.seq, acked, acked ? millis() - t0 : 0UL, toaMs,
                acked ? lastRssi : NAN, acked ? lastSnr : NAN);
}

// Giới hạn chu kỳ hoạt động 1%: khoảng gửi ≥ 100 × thời gian chiếm kênh.
uint32_t minIntervalS() { return (radio.getTimeOnAir(sizeof(Telemetry)) / 1000 * 100 + 999) / 1000; }

// ---- Lệnh serial ----
void handleCmd(String s) {
  s.trim();
  long v = s.substring(s.indexOf(' ') + 1).toInt();
  if (s.startsWith("p ")) applyCmd(MODE_MANUAL, constrain(v, 0, 100), "serial");
  else if (s == "m auto") applyCmd(MODE_AUTO, 0, "serial");
  else if (s == "m manual") applyCmd(MODE_MANUAL, fanTarget * 100 / FAN_MAX, "serial");
  else if (s == "s") { stall = false; zeroSec = 0; Serial.println("#OK clear stall"); }
  else if (s == "probe") probeFanPin();
  else if (s == "fg") fgReport();
  else if (s.startsWith("t ")) {
    if (rtc.begin()) rtc.adjust(DateTime((uint32_t)v));
    rtcOk = rtcValid();
    Serial.printf("#%s rtc %ld\n", rtcOk ? "OK" : "ERR khong thay DS1307 (go 'scan')", v);
  } else if (s == "scan") {
    for (uint8_t a = 1; a < 127; a++) { Wire.beginTransmission(a); if (Wire.endTransmission() == 0) Serial.printf("#I2C 0x%02X\n", a); }
    Serial.println("#OK scan xong (DS1307 = 0x68)");
  }
  else if ((s.startsWith("sf ") || s.startsWith("i ")) && !radioOk) Serial.println("#ERR LoRa chua khoi tao (xem #LORA init luc khoi dong)");
  else if (s.startsWith("sf ")) {
    int st = radio.setSpreadingFactor(v);
    Serial.printf("#%s sf %ld, min interval %lus\n", st ? "ERR" : "OK", v, minIntervalS());
    loraIntervalS = max(loraIntervalS, minIntervalS());
  } else if (s.startsWith("i ")) {
    loraIntervalS = max((uint32_t)v, minIntervalS());
    Serial.printf("#OK interval %lus\n", loraIntervalS);
  } else if (s == "raw") { rawBgsy = !rawBgsy; Serial.printf("#OK raw bgsy %d\n", rawBgsy); }
  else Serial.println("#CMD: p <0-100> | m auto | m manual | s | probe | fg | t <unix> | sf <7-12> | i <giay> | raw | scan");
}

void pollSerial() {
  static String line;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') { handleCmd(line); line = ""; }
    else if (line.length() < 40) line += c;
  }
}

void pollButton() {
  static bool last = HIGH; static uint32_t changed = 0;
  bool b = digitalRead(P_BTN);
  if (b == last || millis() - changed < 50) return;
  changed = millis(); last = b;
  if (b == LOW) {
    stall = false; zeroSec = 0;
    mode = MODE_MANUAL;
    fanTarget = fanTarget ? 0 : lastOn;
    Serial.printf("#BTN fan %d%%\n", fanTarget * 100 / PWM_MAX);
  }
}

// ---- Hiển thị và CSV ----
String f16(uint16_t v, bool ok) { return ok ? String(v) : String(""); }

void printCsv() {
  bool pf = pmsFresh(), bf = bgFresh();
  // ts_unix,pm1,pm25,pm10,pm25_out,co_mv,mq7_phase,temp_c,rh,pwm,rpm,mode
  Serial.printf("%s,%s,%s,%s,%s,%s,%d,%s,%s,%d,%lu,%d\n",
                rtcOk ? String(nowUnix()).c_str() : "",
                f16(pm1, pf).c_str(), f16(pm25, pf).c_str(), f16(pm10, pf).c_str(), f16(pmOut, bf).c_str(),
                coMv < 0 ? "" : String(coMv).c_str(), mqHi,
                isnan(tempC) ? "" : String(tempC, 1).c_str(), isnan(rh) ? "" : String(rh, 0).c_str(),
                fanNow * 100 / PWM_MAX, rpmNow, mode);
}

void drawTft() {
  bool pf = pmsFresh(), bf = bgFresh();
  tft.setCursor(0, 0);
  tft.setTextColor(ST77XX_WHITE, ST77XX_BLACK);
  tft.setTextSize(2);
  tft.printf("PM2.5 %-4s\n", pf ? String(pm25).c_str() : "--");
  tft.setTextSize(1);
  tft.printf("\nPM1 %-4s PM10 %-4s   \n", pf ? String(pm1).c_str() : "--", pf ? String(pm10).c_str() : "--");
  tft.printf("Sau loc PM2.5 %-4s   \n", bf ? String(pmOut).c_str() : "--");
  tft.printf("CO %-5d mV  MQ7 %s \n", coMv, mqHi ? "HI" : "LO");
  tft.printf("T %-5.1f C  RH %-3.0f %% \n", tempC, rh);
  tft.printf("Quat %3d%% %-5lu rpm %c \n", fanNow * 100 / PWM_MAX, rpmNow, "MAR"[mode]);
  tft.printf("LoRa %lu/%lu RSSI %-6.1f \n", loraAcked, loraSent, lastRssi);
  tft.setTextColor(stall ? ST77XX_RED : ST77XX_WHITE, ST77XX_BLACK);
  tft.print(stall ? "KET QUAT! go 's'     " : "                    ");
}

void setup() {
  ledcAttach(P_FAN_PWM, 20000, 10); ledcWrite(P_FAN_PWM, 0);
  Serial.begin(115200);
  while (!Serial && millis() < 4000) delay(10);  // chờ máy tính mở cổng USB để không mất log khởi động
  static const char* RST[] = {"unknown", "power-on", "ext", "software", "panic", "int-wdt", "task-wdt", "wdt",
                              "deep-sleep", "brownout", "sdio", "usb", "jtag", "efuse", "pwr-glitch", "cpu-lockup"};
  esp_reset_reason_t rr = esp_reset_reason();
  Serial.printf("#BOOT node phase1 reset=%s\n", rr < sizeof RST / sizeof *RST ? RST[rr] : "?");  // brownout/panic/task-wdt = có lỗi

  pinMode(P_PMS_SET, OUTPUT); digitalWrite(P_PMS_SET, HIGH);
  Serial1.begin(9600, SERIAL_8N1, P_PMS_RX, P_PMS_TX);
  Serial2.begin(9600, SERIAL_8N1, P_BGSY_RX, -1);
  pinMode(P_BTN, INPUT_PULLUP);
  pinMode(P_FAN_FG, INPUT_PULLUP);
  attachInterrupt(P_FAN_FG, onFg, FALLING);
  ledcAttach(P_MQ7_HEAT, 1000, 8); ledcWrite(P_MQ7_HEAT, 255); mqT0 = millis();
  dht.begin();

  Wire.begin(P_SDA, P_SCL);
  rtcOk = USE_RTC && rtcValid();
  Serial.printf("#RTC %s\n", !USE_RTC ? "tat (USE_RTC=false)" : rtcOk ? "ok" : "chua chay - go 't <unix>'");

  tftSPI.begin(P_TFT_SCK, -1, P_TFT_MOSI, P_TFT_CS);
  tft.initR(INITR_BLACKTAB);  // 1.8" 128x160; nếu lệch màu/viền thử INITR_GREENTAB
  tft.setRotation(1);
  tft.fillScreen(ST77XX_BLACK);

  SPI.begin(P_LORA_SCK, P_LORA_MISO, P_LORA_MOSI, P_LORA_NSS);
  int st = RADIOLIB_ERR_CHIP_NOT_FOUND;
  for (int i = 0; i < 5 && st != RADIOLIB_ERR_NONE; i++) {  // khi cắm điện nguội SX1278 có thể chưa sẵn sàng → thử lại
    if (i) delay(200);
    st = radio.begin(LORA_FREQ, LORA_BW, LORA_SF, LORA_CR, LORA_SYNC, LORA_POWER, LORA_PREAMBLE);
  }
  radioOk = st == RADIOLIB_ERR_NONE;
  if (radioOk) radio.setPacketReceivedAction(onRadio);
  Serial.printf("#LORA init %d (0 = ok), min interval %lus\n", st, radioOk ? minIntervalS() : 0);

  Serial.println("ts_unix,pm1,pm25,pm10,pm25_out,co_mv,mq7_phase,temp_c,rh,pwm,rpm,mode");
  // Vòng loop treo > 10 s (gặp ngày 03/12) → chip tự khởi động lại thay vì đứng im; lý do hiện ở dòng #BOOT reset=task-wdt
  esp_task_wdt_config_t wdt = {10000, 0, true};
  if (esp_task_wdt_reconfigure(&wdt) != ESP_OK) esp_task_wdt_init(&wdt);
  esp_task_wdt_add(NULL);
}

void loop() {
  esp_task_wdt_reset();
  static uint32_t tFan = 0, tSec = 0, tDht = 0, tStat = 0, tLora = 0;
  uint32_t now = millis();
  readDust();
  pollSerial();
  pollButton();
  mq7Tick();
  if (now - tFan >= 50) { tFan = now; fanTick(); }
  if (now - tDht >= 2000) { tDht = now; tempC = dht.readTemperature(); rh = dht.readHumidity(); }
  if (now - tSec >= 1000) { tSec = now; rpmTick(); autoTick(); printCsv(); drawTft(); }
  if (now - tStat >= 60000) {
    tStat = now;
    Serial.printf("#STAT pms %lu/%lu bgsy %lu/%lu lora %lu/%lu\n", pmsOk, pmsOk + pmsBad, bgOk, bgOk + bgBad, loraAcked, loraSent);
  }
  if (radioOk && now - tLora >= loraIntervalS * 1000) { tLora = now; loraSend(); }
}
