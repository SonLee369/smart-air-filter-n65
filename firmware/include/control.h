// Bộ điều khiển quạt dùng chung: chế độ, bộ điều khiển dự phòng ở nút, đọc lệnh JSON ở gateway.
// Chỉ dùng C chuẩn để kiểm thử được trên máy tính (test/test_host.cpp).
#pragma once
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum Mode : uint8_t { MODE_MANUAL = 0, MODE_AUTO = 1, MODE_REMOTE = 2 };

// Bộ điều khiển dự phòng: PM2.5 trung bình trượt (~5 phút) → mức quạt.
// Ngưỡng là nồng độ PM2.5 1 giờ của Bảng 2 QĐ 1459 (25/50/80/150 µg/m³), không phải AQI NowCast:
// đủ cho điều khiển tại chỗ khi mất server. Có trễ ±3 µg/m³ để quạt không đổi mức liên tục quanh ngưỡng.
// Mức theo đường hiệu suất lọc đo ở bài E1 (14/12/2026): bộ tối ưu chỉ chọn 20/40 % (60–80 % tạo ít khí sạch hơn 40 %);
// giữ 95 % khi ≥ 150 µg/m³ (Rất xấu) làm chế độ làm sạch tối đa. Bảng cũ theo QĐ 1459: {20, 40, 60, 80, 95}.
// Từ 15/12/2026: mức Tốt (< 25 µg/m³) tắt quạt (quy tắc vận hành của nhóm), trước đó 20 %.
constexpr float AUTO_BP[4] = {25, 50, 80, 150};
constexpr uint8_t AUTO_PWM[5] = {0, 40, 40, 40, 95};  // % theo mức: Tốt, TB, Kém, Xấu, ≥ Rất xấu
constexpr float MAX_CLEAN_PM = 150;  // từ mức này chạy 95 % kể cả khi cây chưng cất chọn thấp hơn
constexpr float AUTO_HYST = 3;

// Quy tắc mức Tốt cho cây chưng cất và bộ tối ưu: tắt quạt khi PM2.5 < AUTO_BP[0], cùng trễ ±AUTO_HYST với bảng
// (đang chạy: tắt khi < 22; đang tắt: bật lại khi ≥ 28). prevPct < 0: chưa có mức trước, so thẳng với ngưỡng.
inline bool goodOff(int prevPct, float pm) {
  return pm + (prevPct == 0 ? -AUTO_HYST : prevPct < 0 ? 0 : AUTO_HYST) < AUTO_BP[0];
}
inline int pmBand(float pm) { int i = 0; while (i < 4 && pm >= AUTO_BP[i]) i++; return i; }
inline int autoBand(int prev, float pm) {
  int up = pmBand(pm - AUTO_HYST), dn = pmBand(pm + AUTO_HYST);
  if (up > prev) return up;
  if (dn < prev) return dn;
  return prev;
}

// ESP-IDF hybrid. Nồng độ cửa hút đã hiệu chỉnh, cùng quy tắc với server/controller.py.
constexpr uint8_t HYBRID_PWM[5] = {0, 40, 60, 80, 95};
inline int hybridBand(int prev, float pm) {
  int band = pmBand(pm);
  if (!band || band >= prev) return band;  // tắt ngay khi tốt, lên ngay khi chạm ngưỡng
  int down = pmBand(pm + AUTO_HYST);
  return down < prev ? down : prev;
}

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

// Lệnh MQTT, ví dụ {"mode":"remote","pwm":60} | {"mode":"auto"} | {"mode":"manual","pwm":0}.
// Đọc tối giản bằng strstr (không kéo thêm thư viện JSON). manual/remote bắt buộc có pwm 0–100.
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
