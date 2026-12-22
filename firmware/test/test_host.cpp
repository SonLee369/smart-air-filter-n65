// Kiểm thử trên máy tính: g++ -std=c++17 -Iinclude test/test_host.cpp -o /tmp/t && /tmp/t
#include <cassert>
#include <cstdio>
#include <cstring>
#include <climits>
#include "frames.h"
#include "packet.h"
#include "control.h"
#include "../node_idf/main/du_tree.h"

static void pmsFrame(uint8_t* b, uint16_t pm1, uint16_t pm25, uint16_t pm10) {
  memset(b, 0, PMS_LEN);
  b[0] = 0x42; b[1] = 0x4D; b[3] = 28;
  b[10] = pm1 >> 8; b[11] = pm1; b[12] = pm25 >> 8; b[13] = pm25; b[14] = pm10 >> 8; b[15] = pm10;
  uint16_t s = 0; for (int i = 0; i < 30; i++) s += b[i];
  b[30] = s >> 8; b[31] = s;
}

int main() {
  uint8_t b[PMS_LEN]; uint16_t a, c, d;
  pmsFrame(b, 12, 345, 678);
  assert(pmsParse(b, a, c, d) && a == 12 && c == 345 && d == 678);
  b[13] ^= 1;
  assert(!pmsParse(b, a, c, d));  // sai checksum

  // BGSY210: PM2.5 = 300 = 0x012C; CS = -(0x42+0x4D+0x01+0x2C) mod 256
  uint8_t g[5] = {0x42, 0x4D, 0x01, 0x2C, 0};
  g[4] = (uint8_t)(0 - (g[0] + g[1] + g[2] + g[3]));
  assert(bgsyParse(g, c) && c == 300);
  g[3] = 0x2D;
  assert(!bgsyParse(g, c));

  // Đồng bộ khung giữa luồng rác, kể cả trường hợp "42 42 4D".
  g[3] = 0x2C;
  uint8_t stream[] = {0x00, 0x42, 0x11, 0x42, 0x42, 0x4D, 0x01, 0x2C, g[4], 0x42};
  FrameSync<BGSY_LEN> fs; int frames = 0;
  for (uint8_t x : stream) if (fs.push(x)) { assert(bgsyParse(fs.buf, c) && c == 300); frames++; }
  assert(frames == 1);

  Telemetry t{}; t.type = PKT_TELEMETRY; t.seq = 513; t.temp_x10 = -15;
  uint8_t raw[sizeof t]; memcpy(raw, &t, sizeof t);
  assert(raw[0] == PKT_TELEMETRY && raw[2] == 1 && raw[3] == 2);  // little-endian seq
  // Bộ điều khiển dự phòng: mức và trễ
  assert(pmBand(0) == 0 && pmBand(24.9f) == 0 && pmBand(25) == 1 && pmBand(80) == 3 && pmBand(500) == 4);
  assert(autoBand(1, 51) == 1);   // vừa qua ngưỡng 50 nhưng chưa vượt trễ → giữ mức
  assert(autoBand(1, 53) == 2);   // vượt 50 + 3 → lên mức
  assert(autoBand(2, 49) == 2);   // xuống dưới 50 chưa đủ trễ → giữ
  assert(autoBand(2, 46) == 1);   // dưới 50 − 3 → xuống
  assert(autoBand(0, 200) == 4 && autoBand(4, 10) == 0);  // nhảy nhiều mức một lần
  assert(AUTO_PWM[autoBand(0, 45)] == 40);
  assert(AUTO_PWM[pmBand(24)] == 0 && AUTO_PWM[autoBand(1, 23)] == 40 && AUTO_PWM[autoBand(1, 21)] == 0);  // mức Tốt tắt quạt
  assert(goodOff(-1, 24.9f) && !goodOff(-1, 25) && goodOff(0, 27.9f) && !goodOff(0, 28) && goodOff(20, 21.9f) && !goodOff(40, 22));
  // Hybrid dùng trực tiếp µg/m³ đã hiệu chỉnh, kể cả khi nhận lại lệnh cũ.
  { // Cây "du" (bài EX1): khớp sklearn ở vài điểm (analysis/g10_du_bao_bac.py)
    float a[4] = {10, 0, 0, 15}, b[4] = {22, 15, 15, 3}, c[4] = {200, 150, 190, 1e9f};
    assert(duPredict(a) == 0 && duPredict(b) == 1 && duPredict(c) == 0);
  }
  HybridFan fan;
  assert(fan.update(16.5f, 40) == 0 && fan.target(95) == 0);
  assert(fan.update(51.6f, 20) == 60 && fan.target(0) == 60);
  assert(fan.update(20.7f, 40) == 0 && fan.target(60) == 0);
  assert(fan.update(25, 20) == 0 && fan.target(80) == 0);
  assert(fan.update(24.9f, 40) == 0);  // xóa đếm bật lại
  assert(fan.update(26, 20) == 0 && fan.update(26, 20) == 0 && fan.update(26, 20) == 40);
  assert(fan.target(95) == 60 && fan.target(0) == 40);
  assert(fan.update(24, 20) == 0 && fan.update(25, 40) == 40);
  assert(fan.update(50, 40) == 60 && fan.target(95) == 80);
  assert(fan.update(80, 40) == 80 && fan.target(95) == 80);
  assert(fan.update(150, 40) == 95 && fan.target(0) == 95);
  assert(fan.update(147, 0) == 95 && fan.update(146.9f, 0) == 80);
  assert(fan.update(77, 0) == 80 && fan.update(76.9f, 0) == 60);
  assert(fan.update(47, 0) == 60 && fan.update(46.9f, 0) == 40);
  for (int prev = -1; prev <= 4; ++prev) {
    for (int rawPm = 0; rawPm <= 83; ++rawPm) {
      fan.band = prev;
      assert(fan.update(rawPm * 0.30f, 40) == 0 && fan.target(100) == 0);
    }
  }
  // Cây du không bật quạt khi hybrid đang tắt, chỉ nâng khi đang chạy
  fan = HybridFan{};
  assert(fan.update(24, 40) == 0 && fan.target(0, 40) == 0 && fan.target(60, 95) == 0);
  assert(fan.update(25, 20) == 0 && fan.target(0, 60) == 0);  // đang chờ ba nhịp
  assert(fan.update(30, 20) == 40 && fan.target(0, 60) == 60 && fan.target(0, 0) == 40);
  assert(fan.target(60, 40) == 60 && fan.target(0, 95) == 95);
  // Đọc lệnh MQTT
  uint8_t mo, pw;
  assert(parseCmd("{\"mode\":\"remote\",\"pwm\":60}", mo, pw) && mo == MODE_REMOTE && pw == 60);
  assert(parseCmd("{\"pwm\": 0, \"mode\": \"manual\"}", mo, pw) && mo == MODE_MANUAL && pw == 0);
  assert(parseCmd("{\"mode\":\"auto\"}", mo, pw) && mo == MODE_AUTO);
  assert(!parseCmd("{\"mode\":\"remote\"}", mo, pw));          // thiếu pwm
  assert(!parseCmd("{\"mode\":\"remote\",\"pwm\":150}", mo, pw));  // ngoài 0–100
  assert(!parseCmd("{\"mode\":\"turbo\",\"pwm\":50}", mo, pw));
  assert(!parseCmd("{\"pwm\":50}", mo, pw));
  assert(parseCmd("{\"mode\":\"manual\",\"pwm\":30,\"note\":\"auto\"}", mo, pw) && mo == MODE_MANUAL && pw == 30);
  assert(!parseCmd("{\"mode\":\"manual\",\"pwm\":\"x\"}", mo, pw));
  puts("OK");
}
