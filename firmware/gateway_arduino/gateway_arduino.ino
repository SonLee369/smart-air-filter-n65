// ===== Bản Arduino IDE của src/gateway/main.cpp (cùng nội dung, chỉ thêm phần hướng dẫn này) =====
// Board: Tools → Board → esp32 → "ESP32 Dev Module" (ESP32 DevKit 38 chân)
// Thư viện (Library Manager): RadioLib **7.x** (bản 8.0 đổi API, không biên dịch được), PubSubClient
// Điền Wi-Fi/MQTT trong secrets.h (mẫu: secrets.example.h). KHÔNG chia sẻ/commit secrets.h.
// packet.h, radio_cfg.h là bản sao của firmware/include/ — sửa ở đó thì chép lại vào đây (và vào node_arduino/).
// Serial Monitor: 115200 baud, "Newline"; lệnh: sf <7-12> (phải đổi cả ở nút).

// Firmware gateway – GIAI ĐOẠN 1. ESP32 DevKit 38 chân + SX1278.
// Nhận gói LoRa → gửi ACK → publish JSON lên MQTT cotloc/<node>/telemetry.
// Lệnh xuống: subscribe cotloc/<node>/cmd → phát ngay gói PKT_CMD (nút nghe liên tục, kiểu LoRaWAN Class C),
// đồng thời giữ lệnh để gửi lại kèm ACK của gói kế tiếp phòng khi nút không nghe được gói PKT_CMD.
#include <Arduino.h>
#include <SPI.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <RadioLib.h>
#include "packet.h"
#include "radio_cfg.h"
#include "control.h"
#include "secrets.h"  // sao chép từ secrets.example.h rồi điền

// VSPI mặc định. GPIO5 là chân strapping nhưng NSS ở mức cao khi khởi động nên an toàn.
constexpr int P_SCK = 18, P_MISO = 19, P_MOSI = 23, P_NSS = 5, P_RST = 14, P_DIO0 = 26;

Module* mod = new Module(P_NSS, P_DIO0, P_RST, RADIOLIB_NC, SPI);  // giữ con trỏ để đọc thanh ghi (lệnh probe)
SX1278 radio = mod;
WiFiClient net;
PubSubClient mqtt(net);
volatile bool radioFlag = false;
void IRAM_ATTR onRadio() { radioFlag = true; }

// Thống kê PDR theo nút, dựa trên khoảng trống seq.
uint16_t lastSeq[256]; bool seen[256]; uint32_t rxCount[256], lostCount[256];

// shortcut: lệnh được xóa ngay sau khi gửi một lần trong ACK; nếu ACK mất thì server phải gửi lại
// (server biết qua trường mode/pwm trong telemetry kế tiếp).
struct Pending { bool valid; uint8_t mode, pwm; } pending[256];

// Phát không dựa vào DIO0: dây DIO0 hở bắt nhiễu → transmit() tưởng TxDone sớm và cắt gói giữa chừng (vẫn trả 0).
// Đọc cờ TxDone (0x08) của SX1278, chờ tối đa 500 ms (gói ACK/CMD 6 B ở SF9 ~ 100 ms).
int txPoll(const uint8_t* d, size_t n) {
  int st = radio.startTransmit(d, n);
  if (st != RADIOLIB_ERR_NONE) return st;
  uint32_t t0 = millis();
  while (!(mod->SPIreadRegister(0x12) & 0x08)) {
    if (millis() - t0 > 500) { radio.finishTransmit(); return RADIOLIB_ERR_TX_TIMEOUT; }
    delay(1);
  }
  return radio.finishTransmit();
}

void onMqtt(char* topic, uint8_t* payload, unsigned int len) {
  int node;
  char body[128];
  if (sscanf(topic, "cotloc/%d/cmd", &node) != 1 || node < 0 || node > 255) return;
  len = len < sizeof body - 1 ? len : sizeof body - 1;
  memcpy(body, payload, len); body[len] = 0;
  uint8_t mode, pwm;
  if (!parseCmd(body, mode, pwm)) { Serial.printf("#CMD_BAD %s %s\n", topic, body); return; }
  pending[node] = {true, mode, pwm};
  Serial.printf("#CMD_RX node %d mode %u pwm %u\n", node, mode, pwm);
  Ack c{PKT_CMD, (uint8_t)node, 0, mode, pwm};
  int st = txPoll((uint8_t*)&c, sizeof c);
  radioFlag = false;  // bỏ cờ TxDone
  radio.startReceive();
  Serial.printf("#CMD_NOW node %d st %d\n", node, st);
}

void ensureMqtt() {
  static uint32_t lastTry = 0;
  if (WiFi.status() != WL_CONNECTED || mqtt.connected() || millis() - lastTry < 5000) return;
  lastTry = millis();
  if (mqtt.connect("cotloc-gw1", MQTT_USER, MQTT_PASS, "cotloc/gw/status", 1, true, "offline")) {
    mqtt.publish("cotloc/gw/status", "online", true);
    mqtt.subscribe("cotloc/+/cmd");
    Serial.println("#MQTT connected");
  } else Serial.printf("#MQTT fail rc=%d\n", mqtt.state());
}

String u16(uint16_t v) { return v == NA16 ? String("null") : String(v); }
String i16x10(int16_t v, int div) { return v == NA_I16 ? String("null") : String(v / (float)div, div == 1000 ? 3 : 1); }

void publish(const Telemetry& t, float rssi, float snr) {
  String j = "{";
  auto kv = [&](const char* k, const String& v) { j += '"'; j += k; j += "\":"; j += v; j += ','; };
  time_t gw = time(nullptr);  // giờ NTP; < 2025 nghĩa là chưa đồng bộ
  kv("node", String(t.node)); kv("seq", String(t.seq));
  kv("ts", t.ts ? String(t.ts) : gw > 1735689600 ? String((uint32_t)gw) : String("null"));  // nút không có RTC → dùng giờ gateway
  kv("pm1", u16(t.pm1)); kv("pm25", u16(t.pm25)); kv("pm10", u16(t.pm10)); kv("pm25_out", u16(t.pm25_out));
  kv("co_mv", u16(t.co_mv)); kv("temp", i16x10(t.temp_x10, 10)); kv("rh", t.rh == 0xFF ? String("null") : String(t.rh));
  kv("pwm", String(t.pwm)); kv("mode", String(t.mode)); kv("rpm", u16(t.rpm)); kv("i_ma", u16(t.i_ma));
  kv("eta", i16x10(t.eta_x1000, 1000)); kv("flags", String(t.flags));
  kv("rssi", String(rssi, 1)); kv("snr", String(snr, 1));
  kv("rx", String(rxCount[t.node])); kv("lost", String(lostCount[t.node]));
  j[j.length() - 1] = '}';
  String topic = "cotloc/" + String(t.node) + "/telemetry";
  bool ok = mqtt.connected() && mqtt.publish(topic.c_str(), j.c_str());
  if (!ok) Serial.println("#MQTT publish fail (gói chỉ có trên serial)");
}

void handleRx() {
  uint8_t buf[64];
  size_t len = radio.getPacketLength();
  int st = radio.readData(buf, min(len, sizeof buf));
  float rssi = radio.getRSSI(), snr = radio.getSNR();
  if (st != RADIOLIB_ERR_NONE || len != sizeof(Telemetry) || buf[0] != PKT_TELEMETRY) {
    static uint32_t lastPrint = 0, skipped = 0;  // DIO0 nhiễu có thể gây hàng trăm ngắt/giây → in tối đa 1 dòng/giây
    if (millis() - lastPrint < 1000) { skipped++; return; }
    Serial.printf("#RX_ERR st=%d len=%u rssi=%.1f (+%lu bo qua) op=0x%02X irq=0x%02X\n", st, len, rssi, skipped,
                  mod->SPIreadRegister(0x01), mod->SPIreadRegister(0x12));
    lastPrint = millis(); skipped = 0;
    return;
  }
  Telemetry t;
  memcpy(&t, buf, sizeof t);

  Ack a{PKT_ACK, t.node, t.seq, CMD_NONE, 0};
  Pending& c = pending[t.node];
  if (c.valid) { a.cmd_mode = c.mode; a.cmd_pwm = c.pwm; c.valid = false; }
  int ts = txPoll((uint8_t*)&a, sizeof a);  // ACK ngay, trước khi publish (nút chỉ chờ ~300 ms)
  if (ts != RADIOLIB_ERR_NONE) Serial.printf("#ACK_ERR st=%d\n", ts);
  if (a.cmd_mode != CMD_NONE) Serial.printf("#CMD_TX node %u mode %u pwm %u\n", t.node, a.cmd_mode, a.cmd_pwm);

  if (seen[t.node] && t.seq > lastSeq[t.node]) lostCount[t.node] += t.seq - lastSeq[t.node] - 1;  // seq giảm = nút khởi động lại
  seen[t.node] = true; lastSeq[t.node] = t.seq; rxCount[t.node]++;
  // #RX,node,seq,rssi,snr,rx,lost
  Serial.printf("#RX,%u,%u,%.1f,%.1f,%lu,%lu\n", t.node, t.seq, rssi, snr, rxCount[t.node], lostCount[t.node]);
  publish(t, rssi, snr);
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("#BOOT gateway phase1");
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  configTime(0, 0, "pool.ntp.org");  // UTC; tự đồng bộ khi có Wi-Fi
  mqtt.setCallback(onMqtt);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(512);

  SPI.begin(P_SCK, P_MISO, P_MOSI, P_NSS);
  int st = radio.begin(LORA_FREQ, LORA_BW, LORA_SF, LORA_CR, LORA_SYNC, LORA_POWER, LORA_PREAMBLE);
  Serial.printf("#LORA init %d (0 = ok)\n", st);
  if (st != RADIOLIB_ERR_NONE) while (true) delay(1000);
  radio.setPacketReceivedAction(onRadio);
  radio.startReceive();
}

void loop() {
  static bool wifiWas = false;
  if ((WiFi.status() == WL_CONNECTED) != wifiWas) {
    wifiWas = !wifiWas;
    if (wifiWas) Serial.printf("#WIFI ok ip %s, broker %s\n", WiFi.localIP().toString().c_str(), MQTT_HOST);
    else Serial.println("#WIFI mat ket noi");
  }
  ensureMqtt();
  mqtt.loop();
  // Không tin hẳn DIO0: dây hở bắt nhiễu lưới điện → ~100 ngắt giả/giây, mỗi lần startReceive() lại hủy gói đang thu dở.
  // Chỉ xử lý khi cờ RxDone (0x40) của SX1278 bật; đọc cờ thêm mỗi 20 ms để vẫn nhận được gói khi DIO0 đứt hẳn.
  static uint32_t lastPoll = 0;
  if (radioFlag || millis() - lastPoll >= 20) {
    radioFlag = false;
    lastPoll = millis();
    if (mod->SPIreadRegister(0x12) & 0x40) {
      handleRx();
      radioFlag = false;  // bỏ cờ TxDone của ACK
      radio.startReceive();
    }
  }
  if (Serial.available()) {
    String s = Serial.readStringUntil('\n');
    s.trim();
    if (s.startsWith("sf ")) {
      int st = radio.setSpreadingFactor(s.substring(3).toInt());
      radio.startReceive();
      Serial.printf("#%s %s\n", st ? "ERR" : "OK", s.c_str());
    } else if (s == "probe") {
      // version 0x42 = 0x12 nếu SPI tốt; opmode 0x01: 0x85 = LoRa đang thu, 0x09/0x01 = module vừa bị reset;
      // irq 0x12: 0x40 RxDone, 0x20 CRC lỗi, 0x10 ValidHeader; dio0 = mức chân hiện tại
      for (int i = 0; i < 5; i++) {
        Serial.printf("#PROBE ver=0x%02X op=0x%02X irq=0x%02X dio0=%d rst=%d\n", mod->SPIreadRegister(0x42),
                      mod->SPIreadRegister(0x01), mod->SPIreadRegister(0x12), digitalRead(P_DIO0), digitalRead(P_RST));
        delay(200);
      }
    } else Serial.println("#CMD: sf <7-12> | probe");
  }
}
