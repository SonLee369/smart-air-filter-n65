// Bộ giải mã khung UART của cảm biến bụi. Hàm thuần, không phụ thuộc Arduino để kiểm thử trên máy tính.
#pragma once
#include <stdint.h>

// PMS5003: 32 byte, 42 4D, len=28, 13 trường 16 bit, checksum = tổng 30 byte đầu.
constexpr int PMS_LEN = 32;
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

// BGSY210: 5 byte 42 4D H L CS, tổng 5 byte = 0 (mod 256) theo datasheet REV 4.0.
constexpr int BGSY_LEN = 5;
inline bool bgsyParse(const uint8_t* b, uint16_t& pm25) {
  if (b[0] != 0x42 || b[1] != 0x4D) return false;
  if ((uint8_t)(b[0] + b[1] + b[2] + b[3] + b[4]) != 0) return false;
  pm25 = b[2] << 8 | b[3];
  return true;
}

// Bộ đồng bộ khung theo từng byte: tìm 42 4D rồi gom đủ N byte.
template <int N>
struct FrameSync {
  uint8_t buf[N];
  int n = 0;
  // Trả về true khi buf vừa đủ một khung (chưa kiểm checksum).
  bool push(uint8_t c) {
    if (n == 0 && c != 0x42) return false;
    if (n == 1 && c != 0x4D) { n = (c == 0x42); return false; }
    buf[n++] = c;
    if (n < N) return false;
    n = 0;
    return true;
  }
};
