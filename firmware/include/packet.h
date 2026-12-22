// Gói LoRa dùng chung cho nút và gateway (little-endian, cả hai đầu đều là ESP32).
#pragma once
#include <stdint.h>

constexpr uint8_t PKT_TELEMETRY = 0x01;
constexpr uint8_t PKT_ACK = 0xA1;
constexpr uint8_t PKT_CMD = 0xC1;  // lệnh gateway gửi ngay khi nhận MQTT; cùng cấu trúc Ack, seq = 0
constexpr uint16_t NA16 = 0xFFFF;   // giá trị không hợp lệ (cảm biến chưa có dữ liệu)
constexpr int16_t NA_I16 = INT16_MIN;  // cho temp_x10 và eta_x1000

enum Flags : uint8_t {
  F_FAN_STALL = 1 << 0,
  F_PMS_STALE = 1 << 1,
  F_BGSY_STALE = 1 << 2,
  F_DHT_FAIL = 1 << 3,
  F_RTC_INVALID = 1 << 4,
  F_BGSY_DRIFT = 1 << 5,  // quạt tắt mà BGSY/PMS > 1,3 kéo dài → số "sau lọc" không tin được (analysis/bgsy_drift.py)
};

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

// Lệnh xuống đi kèm ACK: nút chỉ nghe ngay sau khi phát, nên gateway gửi lệnh đang chờ trong chính ACK đó.
constexpr uint8_t CMD_NONE = 0xFF;  // cmd_mode = CMD_NONE: ACK không kèm lệnh
struct __attribute__((packed)) Ack {
  uint8_t type;      // PKT_ACK
  uint8_t node;
  uint16_t seq;
  uint8_t cmd_mode;  // Mode hoặc CMD_NONE
  uint8_t cmd_pwm;   // % (0–100), dùng cho MODE_MANUAL và MODE_REMOTE
};
static_assert(sizeof(Ack) == 6, "ACK phải 6 byte");
