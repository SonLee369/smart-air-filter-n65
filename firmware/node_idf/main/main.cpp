// Firmware nút cột lọc – bản ESP-IDF (chuyển từ firmware/src/node/main.cpp, bản Arduino).
// Vòng lặp đơn như bản cũ. Định dạng serial giữ nguyên: dòng '#' là log/trạng thái, còn lại là CSV 1 Hz.
// Đã có: BƯỚC 1 (#BOOT, watchdog 10 s, lệnh serial, CSV), BƯỚC 2 (quạt PWM + dốc, FG/RPM, phát hiện kẹt, nút bấm),
// BƯỚC 3 (hai PMS5003 cửa hút/cửa xả, MQ-7, DHT11, chế độ tự động, #STAT), BƯỚC 4 (LoRa + ACK kèm lệnh).
// TFT ST7735 qua driver tối giản tft.h (giao diện 1 trang). DS1307 trên I2C (GPIO8/9): giờ cho màn, CSV và gói LoRa;
// không có/không hợp lệ thì ts = 0 và gateway gắn giờ NTP như trước.
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <cmath>
#include <algorithm>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_task_wdt.h"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "driver/pulse_cnt.h"
#include "driver/uart.h"
#include "driver/i2c_master.h"
#include "nvs_flash.h"
#include "nvs.h"
#include <ctime>
#include "esp_adc/adc_oneshot.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_rom_sys.h"
#include "driver/usb_serial_jtag.h"
#include "driver/usb_serial_jtag_vfs.h"
#include <fcntl.h>
#include <unistd.h>
#include <RadioLib.h>
#include "hal/ESP-IDF/EspHal.h"
#include "packet.h"
#include "radio_cfg.h"
#include "tft.h"
#include "control.h"
#ifndef EDGE_AI
#define EDGE_AI 1  // 1: mức tự động tại chỗ do cây chưng cất chọn (edge_tree.h, mục 3.4.4); 0: chỉ bảng ngưỡng control.h
#endif
#if EDGE_AI
#include "edge_tree.h"  // sinh bởi analysis/g4_edge_distill.py --header
#include "du_tree.h"    // sinh bởi analysis/g10_du_bao_bac.py --header (bài EX1)
#endif
#include "frames.h"

static uint32_t millis() { return (uint32_t)(esp_timer_get_time() / 1000); }

// ---- Chân (giống bản Arduino) ----
constexpr gpio_num_t P_FAN_PWM = GPIO_NUM_46, P_FAN_FG = GPIO_NUM_41;  // motor BLDC 24 V: PWM và FG (cực góp hở)
constexpr gpio_num_t P_BTN = GPIO_NUM_6;
constexpr int P_PMS_RX = 18, P_PMS_TX = 17, P_BGSY_RX = 7;  // P_BGSY_RX: TX của PMS5003 cửa xả (13/12, thay BGSY210)
constexpr gpio_num_t P_PMS_SET = GPIO_NUM_16, P_MQ7_AO = GPIO_NUM_4, P_MQ7_HEAT = GPIO_NUM_5, P_DHT = GPIO_NUM_15;
constexpr int P_LORA_NSS = 10, P_LORA_MOSI = 11, P_LORA_SCK = 12, P_LORA_MISO = 13, P_LORA_RST = 14, P_LORA_DIO0 = 21;
constexpr uint8_t NODE_ID = 1;
constexpr gpio_num_t P_SDA = GPIO_NUM_8, P_SCL = GPIO_NUM_9;  // DS1307 (VCC 5 V; kéo lên I2C phải về 3,3 V)
constexpr int P_TFT_SCK = 47, P_TFT_MOSI = 48, P_TFT_CS = 38, P_TFT_DC = 39, P_TFT_RST = 40;
constexpr uart_port_t U_PMS = UART_NUM_1, U_BGSY = UART_NUM_2;
constexpr int FG_PPR = 6;  // xung FG mỗi vòng [CẦN KIỂM CHỨNG datasheet motor]

// ---- Hệ số ----
constexpr int SLEW_PCT_PER_S = 5;  // giới hạn tăng/giảm lệnh quạt (mục 3.5.3) [GIẢ ĐỊNH, chỉnh khi đo dòng khởi động 24 V]
constexpr int PWM_MAX = 1023, RAMP_STEP = PWM_MAX * SLEW_PCT_PER_S / 1000;  // bước mỗi 100 ms → 0→95% ≈ 19 s
constexpr int FAN_MAX = PWM_MAX * 95 / 100;        // 100% làm driver motor dừng hẳn
constexpr Mode BOOT_MODE = MODE_MANUAL;  // bàn thử: quạt đứng yên khi cấp điện
constexpr uint32_t REMOTE_TIMEOUT_MS = 15UL * 60 * 1000;  // server im quá 15 phút → về MODE_AUTO
constexpr float EMA_ALPHA = 1.0f / 300;            // trung bình trượt mũ PM2.5, hằng số thời gian ~5 phút (1 Hz)
constexpr float EMA_FAST = 1.0f / 30;              // ~30 s: chỉ để tăng quạt nhanh khi bụi vọt lên (giảm vẫn theo EMA chậm)
constexpr uint32_t STALE_MS = 5000;
// Hiệu chỉnh sơ bộ PM2.5 theo trạm Nhân Chính (06/12/2026, analysis/calib_ref.py), cùng hằng PM25_K ở server/app.py.
// Chỉ dùng cho chế độ tự động và màn TFT; CSV và gói LoRa vẫn gửi số thô để hiệu chuẩn lại sau.
constexpr float PM25_K = 0.30f;
// Cửa xả là PMS5003 thứ hai (từ 13/12/2026, thay BGSY210): cùng loại nên mặc định a = 1 tới khi hiệu chuẩn chéo hai PMS
constexpr float CAL_XC = 1.0f;
constexpr float PM10_K = 0.66f, PM1_K = PM25_K;  // PM1: giả định chung k PM2.5
// Hệ số a = PMS(vào)/PMS(ra) theo mức quạt 0/20/40/80 % (95 % dùng của 80 %), đặt bằng lệnh 'cal <mức> <a>', lưu NVS.
// η = 1 − a(mức)·PM_ra/PM_vào.
constexpr int CAL_LV[4] = {0, 20, 40, 80};
static float calA[4] = {CAL_XC, CAL_XC, CAL_XC, CAL_XC};
static int calIdx(int pct) { int i = 0; for (int k = 1; k < 4; k++) if (abs(pct - CAL_LV[k]) < abs(pct - CAL_LV[i])) i = k; return i; }
static float calNow(int pct) { return calA[calIdx(pct)]; }
constexpr float DIV_MQ7 = 25.0f / 15;              // chia áp 10k/15k
constexpr uint32_t MQ7_T_HI = 60000, MQ7_T_LO = 90000;
constexpr uint8_t MQ7_DUTY_LO = 23;                // (1,4/4,7)^2 × 255 ≈ 9%
constexpr int STALL_MIN_DUTY = PWM_MAX * 15 / 100;  // dưới mức này motor có thể chưa đủ lực quay
constexpr uint8_t STALL_SEC = 5;                     // đo 03/12: từ đứng yên, FG có xung sau ~2 s ở 47% duty
constexpr ledc_mode_t LS = LEDC_LOW_SPEED_MODE;
constexpr ledc_channel_t CH_FAN = LEDC_CHANNEL_0, CH_HEAT = LEDC_CHANNEL_1;

// ---- Trạng thái ----
static uint16_t pm1 = NA16, pm25 = NA16, pm10 = NA16, pmOut = NA16;
static float tempC = NAN, rh = NAN;
static int coMv = -1; static bool mqHi = true; static uint32_t mqT0;
static FrameSync<PMS_LEN> pmsSync;
static FrameSync<PMS_LEN> bgSync;  // PMS5003 cửa xả trên UART2
static uint32_t pmsAt = 0, bgAt = 0, pmsOk = 0, pmsBad = 0, bgOk = 0, bgBad = 0;
static bool rawBgsy = false;
static float pmEma = NAN, pmFast = NAN;  // EMA ~5 phút và ~30 s của PM2.5 đã hiệu chỉnh
static int remotePct = 0;                // mức server/AI đặt gần nhất (chế độ R)
static uint32_t loraSent = 0, loraAcked = 0, loraIntervalS = 60;
static uint16_t seq = 0;
static float lastRssi = NAN, lastSnr = NAN;
static bool radioOk = false;
static volatile bool radioFlag = false;
static EspHal* hal = new EspHal(P_LORA_SCK, P_LORA_MISO, P_LORA_MOSI);  // SPI2_HOST, 2 MHz
static Module* loraMod = new Module(hal, P_LORA_NSS, P_LORA_DIO0, P_LORA_RST, RADIOLIB_NC);
static SX1278 radio = loraMod;
static int fanTarget = 0, fanNow = 0, lastOn = PWM_MAX / 2;
static bool stall = false; static uint8_t zeroSec = 0;
static uint32_t rpmNow = 0;
static Mode mode = BOOT_MODE; static uint32_t remoteAt = 0; static int autoLvl = -1;  // autoLvl: mức bảng ngưỡng (-1 = tính lại)
static int autoPct = -1;            // mức tự động tại chỗ (% lệnh), -1 = tính lại ở giây kế tiếp
static bool hybridOn = true;  // ctl edge và ctl bang dùng riêng khi đo đối chứng
static HybridFan hybrid;
static void resetAuto() { autoLvl = autoPct = -1; hybrid = {}; }
static const char* autoSrc = "bang";  // "edge" (cây) hoặc "bang" (bảng ngưỡng, khi đầu vào cây không hợp lệ)
static float pmHour[60]; static uint8_t pmHourN = 0, pmHourI = 0;  // EMA 5 phút lấy mỗi phút, 60 phút gần nhất → ΔPM 1 h
static uint32_t lastAckAt = 0, fanOnAt = 0, fanOffAt = 0;  // millis của ACK gần nhất; lúc quạt bắt đầu chạy / tắt (0 = không ở trạng thái đó)
static float bgRatio = NAN; static bool bgDrift = false;  // a(0)·PM_ra/PM_vào khi quạt tắt; lệch khi > 1,3 (lệch > 30 % so với hệ số)
static bool rtcOk = false; static uint32_t rtcUnix = 0;  // giờ UTC đọc từ DS1307 mỗi giây

// ---- Quạt ----
static void fanWrite(int duty) { ledc_set_duty(LS, CH_FAN, duty); ledc_update_duty(LS, CH_FAN); }
static void fanAttach() {
  ledc_channel_config_t c = {};
  c.gpio_num = P_FAN_PWM; c.speed_mode = LS; c.channel = CH_FAN; c.timer_sel = LEDC_TIMER_0; c.duty = (uint32_t)fanNow;
  ESP_ERROR_CHECK(ledc_channel_config(&c));
}
static void fanInit() {
  ledc_timer_config_t t = {};
  t.speed_mode = LS; t.duty_resolution = LEDC_TIMER_10_BIT; t.timer_num = LEDC_TIMER_0; t.freq_hz = 20000; t.clk_cfg = LEDC_AUTO_CLK;
  ESP_ERROR_CHECK(ledc_timer_config(&t));
  fanAttach();
}

// FG đếm bằng PCNT (phần cứng, không ngắt CPU). Đo 06/12: dây FG nhận nhiễu ghép từ PWM 20 kHz (~45 kHz sườn,
// cách nhau ~22 µs) → ISR cũ đếm ra 5 600–23 000 rpm. Bộ lọc glitch của PCNT bỏ xung ngắn hơn FG_GLITCH_NS;
// xung FG thật ~ms (1 600 rpm × 6 xung/vòng ≈ 160 Hz). Unit thứ hai không lọc để lệnh 'fg' cho thấy mức nhiễu.
// shortcut: lọc tối đa ~12,8 µs (1023 chu kỳ APB); nếu nhiễu rộng hơn vẫn lọt → cần RC 1 kΩ/100 nF + kéo lên 4,7 kΩ trên dây FG.
constexpr uint32_t FG_GLITCH_NS = 12000;
static pcnt_unit_handle_t fgUnit, fgRawUnit;
static int fgLastN = 0, fgLastRaw = 0;
static pcnt_unit_handle_t fgPcnt(uint32_t glitchNs) {
  pcnt_unit_config_t uc = {};
  uc.low_limit = -1; uc.high_limit = 32767; uc.flags.accum_count = 1;  // tích lũy khi tràn (nhiễu thô > 32 767 sườn/s)
  pcnt_unit_handle_t u;
  ESP_ERROR_CHECK(pcnt_new_unit(&uc, &u));
  if (glitchNs) { pcnt_glitch_filter_config_t f = {}; f.max_glitch_ns = glitchNs; ESP_ERROR_CHECK(pcnt_unit_set_glitch_filter(u, &f)); }
  pcnt_chan_config_t cc = {}; cc.edge_gpio_num = P_FAN_FG; cc.level_gpio_num = -1;
  pcnt_channel_handle_t ch;
  ESP_ERROR_CHECK(pcnt_new_channel(u, &cc, &ch));
  ESP_ERROR_CHECK(pcnt_channel_set_edge_action(ch, PCNT_CHANNEL_EDGE_ACTION_HOLD, PCNT_CHANNEL_EDGE_ACTION_INCREASE));  // đếm sườn xuống
  ESP_ERROR_CHECK(pcnt_unit_add_watch_point(u, uc.high_limit));
  ESP_ERROR_CHECK(pcnt_unit_enable(u)); ESP_ERROR_CHECK(pcnt_unit_clear_count(u)); ESP_ERROR_CHECK(pcnt_unit_start(u));
  return u;
}
static int fgTake(pcnt_unit_handle_t u) { int n = 0; pcnt_unit_get_count(u, &n); pcnt_unit_clear_count(u); return n; }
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
// Lệnh 'fg': sườn FG trong giây vừa rồi, sau lọc và thô. Thô >> sau lọc nghĩa là dây FG đang nhận nhiễu.
static void fgReport() {
  printf("#FG 1s: loc %d suon (%lu rpm), tho %d suon, loc glitch < %lu ns\n", fgLastN, (unsigned long)rpmNow, fgLastRaw,
         (unsigned long)FG_GLITCH_NS);
}
static void fanTick() {
  fanNow += std::clamp(fanTarget - fanNow, -RAMP_STEP, RAMP_STEP);
  fanWrite(fanNow);
}
static void fanSetPercent(int pct) {
  if (stall) { printf("#ERR dang khoa do ket quat, go 's'\n"); return; }
  fanTarget = std::clamp(pct, 0, 100) * FAN_MAX / 100;  // p 100 → duty 95%
  if (fanTarget) lastOn = fanTarget;
}

// Đổi chế độ / mức quạt từ một nguồn lệnh (serial, nút, LoRa). Lệnh mới luôn thắng lệnh cũ.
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

// Thả nổi chân PWM để xem motor có tự kéo lên không (GPIO46 không có ADC nên chỉ đọc mức logic).
// Chẩn đoán SX1278: 0x12 = chip trả lời; 0x00 = MISO bị kéo thấp/không nguồn; 0xFF = MISO hở hoặc NSS/SCK sai
static void probeLora() {
  if (!radioOk) {  // begin() lỗi đã term() SPI → mở lại và reset cứng
    loraMod->init();
    hal->pinMode(P_LORA_RST, hal->GpioModeOutput);
    hal->digitalWrite(P_LORA_RST, hal->GpioLevelLow); vTaskDelay(pdMS_TO_TICKS(2));
    hal->digitalWrite(P_LORA_RST, hal->GpioLevelHigh); vTaskDelay(pdMS_TO_TICKS(10));
  }
  printf("#PROBE lora ok=%d miso=%d dio0=%d rst=%d", radioOk, gpio_get_level((gpio_num_t)P_LORA_MISO),
         gpio_get_level((gpio_num_t)P_LORA_DIO0), gpio_get_level((gpio_num_t)P_LORA_RST));
  for (int i = 0; i < 3; i++) printf(" ver=0x%02X", loraMod->SPIreadRegister(0x42));
  printf(" opmode=0x%02X\n", loraMod->SPIreadRegister(0x01));
  if (!radioOk) loraMod->term();
}

static void probeFanPin() {
  gpio_reset_pin(P_FAN_PWM);
  gpio_set_direction(P_FAN_PWM, GPIO_MODE_INPUT);
  vTaskDelay(pdMS_TO_TICKS(20));
  int lv = gpio_get_level(P_FAN_PWM);
  fanAttach();
  printf("#PROBE pwm pin tha noi = muc %d\n", lv);
}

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

// ---- Cảm biến ----
static void uartInit(uart_port_t u, int tx, int rx) {
  uart_config_t c = {};
  c.baud_rate = 9600; c.data_bits = UART_DATA_8_BITS; c.parity = UART_PARITY_DISABLE; c.stop_bits = UART_STOP_BITS_1;
  c.flow_ctrl = UART_HW_FLOWCTRL_DISABLE; c.source_clk = UART_SCLK_DEFAULT;
  ESP_ERROR_CHECK(uart_driver_install(u, 512, 0, 0, NULL, 0));
  ESP_ERROR_CHECK(uart_param_config(u, &c));
  ESP_ERROR_CHECK(uart_set_pin(u, tx, rx, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));
}
static void readDust() {
  uint8_t b[64]; int n;
  while ((n = uart_read_bytes(U_PMS, b, sizeof b, 0)) > 0)
    for (int i = 0; i < n; i++)
      if (pmsSync.push(b[i])) {
        uint16_t a, c, d;
        if (pmsParse(pmsSync.buf, a, c, d)) { pm1 = a; pm25 = c; pm10 = d; pmsAt = millis(); pmsOk++; }
        else pmsBad++;
      }
  while ((n = uart_read_bytes(U_BGSY, b, sizeof b, 0)) > 0)
    for (int i = 0; i < n; i++) {
      if (rawBgsy) printf("#BG %02X\n", b[i]);
      if (bgSync.push(b[i])) {
        uint16_t v1, v, v10;
        if (pmsParse(bgSync.buf, v1, v, v10)) { pmOut = v; bgAt = millis(); bgOk++; }
        else bgBad++;
      }
    }
}
static bool pmsFresh() { return pm25 != NA16 && pmsAt && millis() - pmsAt < STALE_MS; }
static bool bgFresh() { return bgAt && millis() - bgAt < STALE_MS; }

// Mức tự động tại chỗ (% lệnh): cây chưng cất khi PMS5003 còn mới, DHT11 đọc được và RTC hợp lệ; ngược lại bảng
// ngưỡng control.h (dự phòng cuối). Cả hai có trễ ±AUTO_HYST: chỉ lên khi cả drive − 3 cũng cho mức cao hơn, chỉ xuống khi
// cả drive + 3 cũng cho mức thấp hơn.
// Phát lại có phần cứng trong vòng (bài C3, server/hil_replay.py): lệnh 'inj <pm> <dpm> <giờ>' thay đầu vào của khâu quyết định
// (PM2.5 đã hiệu chỉnh, ΔPM 1 h, giờ địa phương) bằng số liệu ghi sẵn; RH/nhiệt độ vẫn đọc thật. 'inj off' trả lại cảm biến.
static float injPm = NAN, injDpm = 0; static int injHour = 0;
static bool edgeOn = EDGE_AI;  // lệnh 'ctl hybrid|edge|bang' đổi lúc chạy để so sánh hai bộ điều khiển trên cùng phần cứng
static float edgeX[6]; static int64_t edgeUs = 0;  // đầu vào và thời gian suy luận (µs) gần nhất, cho lệnh 'edge'
static int localAutoPct(float drive) {
#if EDGE_AI
  bool inj = !std::isnan(injPm);
  if (edgeOn && !std::isnan(rh) && !std::isnan(tempC) && (inj || (pmsFresh() && rtcOk))) {
    // shortcut: chưa đủ 1 h lịch sử thì ΔPM = 0 (độ quan trọng 0,005 trong cây); khi cần thì lưu pmHour vào RTC RAM
    float dpm = inj ? injDpm : pmHourN >= 60 ? pmEma - pmHour[pmHourI] : 0;
    float hour = (float)(inj ? injHour : (rtcUnix / 3600 + 7) % 24);
    float x[EDGE_N_FEATS] = {drive, dpm, rh, tempC, hour, (float)(autoPct < 0 ? 20 : autoPct)};
    memcpy(edgeX, x, sizeof x);
    int64_t t0 = esp_timer_get_time();
    if (hybridOn) {
      int predicted = edgePredict(x);  // HybridFan xử lý trễ riêng, lấy dự đoán trực tiếp
      edgeUs = esp_timer_get_time() - t0;
      autoSrc = "hybrid+edge";
      return predicted;
    }
    x[0] = drive - AUTO_HYST; int up = edgePredict(x);
    x[0] = drive + AUTO_HYST; int dn = edgePredict(x);
    edgeUs = esp_timer_get_time() - t0;
    autoSrc = "edge"; autoLvl = -1;  // về bảng thì tính lại từ đầu
    // Chế độ làm sạch tối đa (phương án B, mục 3.7.2): cây học theo bộ tối ưu nên không tự chọn 95 %; từ MAX_CLEAN_PM
    // (Rất xấu) chạy AUTO_PWM[4], cùng vùng trễ ±AUTO_HYST như bảng ngưỡng.
    bool maxClean = drive + (autoPct == AUTO_PWM[4] ? AUTO_HYST : -AUTO_HYST) >= MAX_CLEAN_PM;
    if (maxClean) { autoSrc = "edge+max"; return AUTO_PWM[4]; }
    if (goodOff(autoPct, drive)) { autoSrc = "edge+tot"; return 0; }  // mức Tốt: tắt quạt (15/12/2026)
    if (autoPct < 0) { x[0] = drive; return edgePredict(x); }
    return up > autoPct ? up : dn < autoPct ? dn : autoPct;
  }
#endif
  if (hybridOn) { autoSrc = "hybrid"; return 0; }  // không có cây, xác nhận bật lại bằng ba nhịp
  autoSrc = "bang";
  autoLvl = autoLvl < 0 ? pmBand(drive) : autoBand(autoLvl, drive);
  return AUTO_PWM[autoLvl];
}

// Lệnh 'edge': đo thời gian suy luận trung bình (1 000 lần, đầu vào quét dải PM) và in đầu vào/đầu ra gần nhất.
static void edgeReport() {
#if EDGE_AI
  float x[EDGE_N_FEATS] = {0, 0, 70, 30, 12, 20};
  volatile int sink = 0;
  int64_t t0 = esp_timer_get_time();
  for (int i = 0; i < 1000; i++) { x[0] = (float)(i % 300); x[4] = (float)(i % 24); sink += edgePredict(x); }
  int64_t dt = esp_timer_get_time() - t0;
  printf("#EDGE %d nut, %u B hang so; suy luan %.2f us/lan (1000 lan); lan gan nhat %lld us; nguon %s, muc %d%%\n",
         EDGE_N_NODES, (unsigned)(sizeof EDGE_FEAT + sizeof EDGE_THR + sizeof EDGE_LEFT + sizeof EDGE_RIGHT + sizeof EDGE_VAL),
         dt / 1000.0, (long long)edgeUs, autoSrc, autoPct);
  printf("#EDGE x: pm %.1f dpm %.1f rh %.0f t %.1f gio %.0f muc %.0f\n", edgeX[0], edgeX[1], edgeX[2], edgeX[3], edgeX[4], edgeX[5]);
  (void)sink;
#else
  printf("#EDGE tat (EDGE_AI=0)\n");
#endif
}

// Lớp "du" (bài EX1): cây dự báo số bậc PM2.5 tăng trong 15 phút tới từ pm, ΔPM 5 và 15 phút (EMA 30 s, lấy mẫu 10 s).
// Chỉ được NÂNG quạt khi hybrid đang chạy (từ 23/12/2026 không bật quạt dưới 25 µg/m³), giữ 60 s sau lần dự báo tăng cuối để không giật; 'du on|off' để đối chứng.
constexpr int DU_N = 91;  // 15 phút × 6 mẫu/phút + 1
static float duRing[DU_N]; static int duN = 0, duI = 0, duPct = 0; static uint32_t duUntil = 0;
static bool duOn = true; static float duX[DU_N_FEATS]; static int duInc = 0; static int64_t duUs = 0;
static void duPush(float v) { duRing[duI] = v; duI = (duI + 1) % DU_N; if (duN < DU_N) duN++; }
static void duFill(float v) { duN = 0; if (!std::isnan(v)) for (int i = 0; i < DU_N; i++) duPush(v); }
static float duAgo(int k) { return duRing[(duI + DU_N - 1 - k) % DU_N]; }  // k mẫu 10 s trước mẫu mới nhất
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
  if (duPct != prev || inc != duInc)
    printf("#DU pm %.1f d5 %.1f d15 %.1f gap %.1f -> +%d bac, nang %d%%\n", x[0], x[1], x[2], x[3], inc, duPct);
  memcpy(duX, x, sizeof x); duInc = inc;
  return duPct;
}

// Hybrid dùng PM2.5 mới nhất mỗi giây. EMA vẫn dùng cho lịch sử và hai chế độ đối chứng.
static void autoTick() {
  float pc = pm25 * PM25_K;  // ngưỡng QĐ 1459 áp cho PM2.5 đã hiệu chỉnh
  if (pmsFresh()) {
    pmEma = std::isnan(pmEma) ? pc : pmEma + EMA_ALPHA * (pc - pmEma);
    pmFast = std::isnan(pmFast) ? pc : pmFast + EMA_FAST * (pc - pmFast);
  }
  static uint8_t sec = 0;
  if (!std::isnan(pmEma) && ++sec >= 60) {  // vòng 60 phút; pmHour[pmHourI] là giá trị cũ nhất (~1 h trước) khi đầy
    sec = 0; pmHour[pmHourI] = pmEma; pmHourI = (pmHourI + 1) % 60; if (pmHourN < 60) pmHourN++;
  }
  bool injOn = !std::isnan(injPm);
  float duSig = injOn ? injPm : pmFast;
  static uint8_t duSec = 0;
  // shortcut: mẫu cũ vẫn nằm trong vòng khi PMS mất khung; đủ cho bài buồng, cần thì xóa vòng khi mất PMS > 30 s
  if (!std::isnan(duSig) && (injOn || pmsFresh()) && ++duSec >= 10) { duSec = 0; duPush(duSig); }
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
  } else {
    float drive = inj ? injPm : std::max(pmEma, pmFast);
    pct = current < AUTO_BP[0] ? 0 : localAutoPct(drive);
    out = mode == MODE_REMOTE && current >= AUTO_BP[0] ? std::max(remotePct, pct > 20 ? pct : 0) : pct;
  }
  if (pct == autoPct && fanTarget == out * FAN_MAX / 100) return;
  autoPct = pct;
  fanSetPercent(out);
  if (mode == MODE_AUTO) {
    printf("#AUTO pm25 %.1f -> quat %d%% (%s)\n", current, out, autoSrc);
  } else {
    printf("#FLOOR pm25 %.1f -> san %d%% (%s), server %d%% -> quat %d%%\n", current, pct, autoSrc, remotePct, out);
  }
}

// MQ-7: gia nhiệt LEDC 1 kHz 8 bit; ADC1 có hiệu chuẩn (curve fitting) ≈ analogReadMilliVolts của Arduino
static adc_oneshot_unit_handle_t adc; static adc_cali_handle_t adcCali; static adc_channel_t mqCh;
static void heatWrite(int duty) { ledc_set_duty(LS, CH_HEAT, duty); ledc_update_duty(LS, CH_HEAT); }
static void mq7Init() {
  ledc_timer_config_t t = {};
  t.speed_mode = LS; t.duty_resolution = LEDC_TIMER_8_BIT; t.timer_num = LEDC_TIMER_1; t.freq_hz = 1000; t.clk_cfg = LEDC_AUTO_CLK;
  ESP_ERROR_CHECK(ledc_timer_config(&t));
  ledc_channel_config_t c = {};
  c.gpio_num = P_MQ7_HEAT; c.speed_mode = LS; c.channel = CH_HEAT; c.timer_sel = LEDC_TIMER_1; c.duty = 255;
  ESP_ERROR_CHECK(ledc_channel_config(&c));
  mqT0 = millis();
  adc_unit_t unit;
  ESP_ERROR_CHECK(adc_oneshot_io_to_channel(P_MQ7_AO, &unit, &mqCh));
  adc_oneshot_unit_init_cfg_t u = {}; u.unit_id = unit;
  ESP_ERROR_CHECK(adc_oneshot_new_unit(&u, &adc));
  adc_oneshot_chan_cfg_t ch = {}; ch.atten = ADC_ATTEN_DB_12; ch.bitwidth = ADC_BITWIDTH_DEFAULT;
  ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, mqCh, &ch));
  adc_cali_curve_fitting_config_t cc = {}; cc.unit_id = unit; cc.chan = mqCh; cc.atten = ADC_ATTEN_DB_12; cc.bitwidth = ADC_BITWIDTH_DEFAULT;
  if (adc_cali_create_scheme_curve_fitting(&cc, &adcCali) != ESP_OK) { adcCali = NULL; printf("#ERR ADC chua hieu chuan (eFuse)\n"); }
}
static void mq7Tick() {  // 60 s ở 5 V, 90 s ở ~1,4 V hiệu dụng; chỉ đọc ở cuối pha thấp
  uint32_t dt = millis() - mqT0;
  if (mqHi && dt >= MQ7_T_HI) { mqHi = false; heatWrite(MQ7_DUTY_LO); mqT0 = millis(); }
  else if (!mqHi && dt >= MQ7_T_LO) {
    int mv;
    coMv = adcCali && adc_oneshot_get_calibrated_result(adc, adcCali, mqCh, &mv) == ESP_OK ? (int)(mv * DIV_MQ7) : -1;
    mqHi = true; heatWrite(255); mqT0 = millis();
  }
}

// DHT11: kéo xuống 20 ms, rồi đọc 40 bit theo độ rộng mức cao (~27 µs = 0, ~70 µs = 1). NAN nếu lỗi, như thư viện Adafruit.
static portMUX_TYPE dhtMux = portMUX_INITIALIZER_UNLOCKED;
static int dhtWait(int lvl, int toUs) {  // µs chờ tới khi chân đổi sang lvl, -1 nếu quá hạn
  int64_t t0 = esp_timer_get_time();
  while (gpio_get_level(P_DHT) != lvl) if (esp_timer_get_time() - t0 > toUs) return -1;
  return (int)(esp_timer_get_time() - t0);
}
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

// ---- RTC DS1307 (I2C 0x68, BCD, lưu giờ UTC, chế độ 24 h) ----
static i2c_master_dev_handle_t rtcDev = nullptr;
static int bcd(uint8_t v) { return (v >> 4) * 10 + (v & 0x0F); }
static uint8_t tobcd(int v) { return (uint8_t)((v / 10) << 4 | v % 10); }
static uint32_t daysFromCivil(int y, int m, int d) {  // số ngày từ 1970-01-01 (thuật toán H. Hinnant)
  y -= m <= 2; int era = y / 400, yoe = y - era * 400, doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
  return (uint32_t)(era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468);
}
static void rtcInit() {
  i2c_master_bus_config_t b = {};
  b.i2c_port = I2C_NUM_0; b.sda_io_num = P_SDA; b.scl_io_num = P_SCL; b.clk_source = I2C_CLK_SRC_DEFAULT;
  b.glitch_ignore_cnt = 7; b.flags.enable_internal_pullup = 1;  // kéo lên yếu ~45 kΩ, vẫn nên có 4,7 kΩ về 3,3 V
  i2c_master_bus_handle_t bus;
  if (i2c_new_master_bus(&b, &bus) != ESP_OK || i2c_master_probe(bus, 0x68, 50) != ESP_OK) {
    printf("#RTC khong thay DS1307 (0x68) - kiem tra day SDA%d/SCL%d, nguon 5 V\n", P_SDA, P_SCL); return;
  }
  i2c_device_config_t d = {};
  d.dev_addr_length = I2C_ADDR_BIT_LEN_7; d.device_address = 0x68; d.scl_speed_hz = 100000;
  i2c_master_bus_add_device(bus, &d, &rtcDev);
}
// Đọc giờ; hợp lệ khi bộ dao động chạy (CH = 0), 24 h và năm 2025–2099 (bus lỗi thường trả rác).
static void rtcRead() {
  uint8_t r = 0, v[7];
  if (!rtcDev || i2c_master_transmit_receive(rtcDev, &r, 1, v, 7, 20) != ESP_OK) { rtcOk = false; return; }
  int y = 2000 + bcd(v[6]), mo = bcd(v[5] & 0x1F), d = bcd(v[4] & 0x3F);
  rtcOk = !(v[0] & 0x80) && !(v[2] & 0x40) && y >= 2025 && mo >= 1 && mo <= 12 && d >= 1 && d <= 31;
  if (rtcOk) rtcUnix = daysFromCivil(y, mo, d) * 86400 + bcd(v[2] & 0x3F) * 3600 + bcd(v[1] & 0x7F) * 60 + bcd(v[0] & 0x7F);
}
static void rtcSet(long unix) {
  if (!rtcDev) { printf("#ERR khong co DS1307\n"); return; }
  time_t t = unix; struct tm g; gmtime_r(&t, &g);
  uint8_t w[8] = {0, tobcd(g.tm_sec), tobcd(g.tm_min), tobcd(g.tm_hour), (uint8_t)(g.tm_wday + 1), tobcd(g.tm_mday),
                  tobcd(g.tm_mon + 1), tobcd(g.tm_year - 100)};  // giây CH = 0 → chạy; giờ bit6 = 0 → 24 h
  esp_err_t e = i2c_master_transmit(rtcDev, w, sizeof w, 50);
  rtcRead();
  printf("#%s rtc %lu\n", e == ESP_OK && rtcOk ? "OK" : "ERR", (unsigned long)rtcUnix);
}

// ---- Hệ số a lưu NVS ----
static void calLoad() {
  if (nvs_flash_init() != ESP_OK) { nvs_flash_erase(); nvs_flash_init(); }
  nvs_handle_t h; size_t n = sizeof calA; float v[4];
  if (nvs_open("cal", NVS_READONLY, &h) == ESP_OK) {
    if (nvs_get_blob(h, "pms2_a", v, &n) == ESP_OK && n == sizeof v) memcpy(calA, v, sizeof v);
    nvs_close(h);
  }
}
static void calCmd(const char* arg) {
  int lv; float a;
  if (arg && sscanf(arg, "%d %f", &lv, &a) == 2) {
    int i = 0; while (i < 4 && CAL_LV[i] != lv) i++;
    if (i == 4 || !(a > 0.2f && a < 5.0f)) { printf("#ERR cal <0|20|40|80> <a 0.2-5>\n"); return; }
    calA[i] = a;
    nvs_handle_t h;
    bool ok = nvs_open("cal", NVS_READWRITE, &h) == ESP_OK && nvs_set_blob(h, "pms2_a", calA, sizeof calA) == ESP_OK && nvs_commit(h) == ESP_OK;
    if (ok) nvs_close(h);
    if (!ok) printf("#ERR luu NVS\n");
    bgRatio = NAN; bgDrift = false;  // hệ số mới → đánh giá trôi lại từ đầu
  }
  printf("#CAL a(0)=%.3f a(20)=%.3f a(40)=%.3f a(80)=%.3f\n", calA[0], calA[1], calA[2], calA[3]);
}

// ---- LoRa ----
static void IRAM_ATTR onRadio() { radioFlag = true; }

static void loraSend() {
  Telemetry t{};
  t.type = PKT_TELEMETRY; t.node = NODE_ID; t.seq = seq++; t.ts = rtcOk ? rtcUnix : 0;
  bool pf = pmsFresh(), bf = bgFresh();
  t.pm1 = pf ? pm1 : NA16; t.pm25 = pf ? pm25 : NA16; t.pm10 = pf ? pm10 : NA16;
  t.pm25_out = bf ? pmOut : NA16;
  t.co_mv = coMv < 0 ? NA16 : coMv;
  t.temp_x10 = std::isnan(tempC) ? NA_I16 : (int16_t)lroundf(tempC * 10);
  t.rh = std::isnan(rh) ? 0xFF : (uint8_t)lroundf(rh);
  t.pwm = fanNow * 100 / PWM_MAX; t.mode = mode; t.rpm = rpmNow; t.i_ma = NA16;
  t.eta_x1000 = NA_I16;
  // η chỉ có nghĩa khi quạt đã chạy ≥ 60 s và cảm biến cửa xả không lệch; dưới 10 µg/m³ thì sai số tương đối quá lớn
  if (pf && bf && pm25 >= 10 && fanOnAt && millis() - fanOnAt >= 60000 && !bgDrift)
    t.eta_x1000 = lroundf(1000 * (1 - calNow(t.pwm) * pmOut / pm25));
  t.flags = (stall ? F_FAN_STALL : 0) | (pf ? 0 : F_PMS_STALE) | (bf ? 0 : F_BGSY_STALE) |
            (std::isnan(rh) ? F_DHT_FAIL : 0) | (rtcOk ? 0 : F_RTC_INVALID) | (bgDrift ? F_BGSY_DRIFT : 0);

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

// Giới hạn chu kỳ hoạt động 1%: khoảng gửi ≥ 100 × thời gian chiếm kênh.
static uint32_t minIntervalS() { return (radio.getTimeOnAir(sizeof(Telemetry)) / 1000 * 100 + 999) / 1000; }

// Lịch gửi: định kỳ loraIntervalS; sau lệnh từ PKT_CMD thì gửi trạng thái sớm nhất mà vẫn giữ chu kỳ hoạt động 1%.
static uint32_t lastLora = 0, nextLora = 0;

// Gói nhận được ngoài lúc chờ ACK: chỉ quan tâm PKT_CMD cho nút này.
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

// ---- Lệnh serial ----
static void handleCmd(char* s) {
  while (*s == ' ' || *s == '\r') s++;
  for (char* e = s + strlen(s); e > s && (e[-1] == ' ' || e[-1] == '\r'); ) *--e = 0;
  if (!*s) return;
  const char* sp = strchr(s, ' ');
  long v = sp ? atol(sp + 1) : 0;
  if (!strncmp(s, "p ", 2)) applyCmd(MODE_MANUAL, std::clamp(v, 0L, 100L), "serial");
  else if (!strcmp(s, "m auto")) applyCmd(MODE_AUTO, 0, "serial");
  else if (!strcmp(s, "m manual")) applyCmd(MODE_MANUAL, fanTarget * 100 / FAN_MAX, "serial");
  else if (!strcmp(s, "s")) { stall = false; zeroSec = 0; printf("#OK clear stall\n"); }
  else if (!strcmp(s, "probe")) { probeFanPin(); probeLora(); }
  else if (!strcmp(s, "edge")) edgeReport();
  else if (!strcmp(s, "fg")) fgReport();
  else if ((!strncmp(s, "sf ", 3) || !strncmp(s, "i ", 2)) && !radioOk) printf("#ERR LoRa chua khoi tao (xem #LORA init luc khoi dong)\n");
  else if (!strncmp(s, "sf ", 3)) {
    int st = radio.setSpreadingFactor(v);
    printf("#%s sf %ld, min interval %lus\n", st ? "ERR" : "OK", v, (unsigned long)minIntervalS());
    loraIntervalS = std::max(loraIntervalS, minIntervalS());
  } else if (!strncmp(s, "i ", 2)) {
    loraIntervalS = std::max((uint32_t)v, minIntervalS());
    nextLora = lastLora + loraIntervalS * 1000;
    printf("#OK interval %lus\n", (unsigned long)loraIntervalS);
  }
  else if (!strcmp(s, "raw")) { rawBgsy = !rawBgsy; printf("#OK raw bgsy %d\n", rawBgsy); }
  else if (!strncmp(s, "t ", 2)) rtcSet(v);  // giờ unix UTC, vd: t $(date +%s)
  else if (!strcmp(s, "cal") || !strncmp(s, "cal ", 4)) calCmd(sp ? sp + 1 : nullptr);
  else if (!strcmp(s, "rtc")) { rtcRead(); printf("#RTC %s %lu\n", rtcOk ? "ok" : "khong hop le", (unsigned long)rtcUnix); }
  else if (!strcmp(s, "inj off")) { injPm = NAN; duFill(pmFast); duPct = 0; printf("#INJ off\n"); }  // bỏ phần nâng du còn giữ từ dữ liệu phát lại
  else if (!strncmp(s, "inj ", 4)) {
    float a, b; int h;
    if (sscanf(s + 4, "%f %f %d", &a, &b, &h) == 3 && a >= 0 && h >= 0 && h < 24) {
      if (std::isnan(injPm)) duFill(a);  // bắt đầu phát lại: lịch sử 15 phút phẳng ở giá trị đầu, ΔPM = 0
      injPm = a; injDpm = b; injHour = h;
      printf("#INJ pm %.1f dpm %.1f h %d rh %.1f t %.1f lvl %d ctl %s\n", a, b, h, rh, tempC, autoPct, hybridOn ? "hybrid" : edgeOn ? "edge" : "bang");
    } else printf("#ERR inj <pm> <dpm> <gio 0-23> | inj off\n");
  }
  else if (!strcmp(s, "du reset")) { duFill(pmFast); duPct = 0; printf("#OK du reset %.1f\n", pmFast); }  // lịch sử phẳng = nền ổn định 15′
  else if (!strcmp(s, "du on") || !strcmp(s, "du off")) { duOn = s[4] == 'n'; duPct = 0; printf("#OK du %s\n", duOn ? "on" : "off"); }
  else if (!strcmp(s, "du"))
    printf("#DU %s, lich su %d/%d mau 10 s; x: pm %.1f d5 %.1f d15 %.1f gap %.1f -> +%d bac, nang %d%%; %lld us; %d nut\n",
           duOn ? "on" : "off", duN, DU_N, duX[0], duX[1], duX[2], duX[3], duInc, duPct, (long long)duUs, DU_N_NODES);
  else if (!strcmp(s, "ctl hybrid")) { hybridOn = true; edgeOn = EDGE_AI; resetAuto(); printf("#OK ctl hybrid\n"); }
  else if (!strcmp(s, "ctl bang")) { hybridOn = false; edgeOn = false; resetAuto(); printf("#OK ctl bang\n"); }
  else if (!strcmp(s, "ctl edge")) {
    if (EDGE_AI) { hybridOn = false; edgeOn = true; resetAuto(); printf("#OK ctl edge\n"); } else printf("#ERR EDGE_AI=0\n");
  }
  else if (!strncmp(s, "mark ", 5)) printf("#MARK %s\n", s + 5);
  else printf("#CMD: inj <pm> <dpm> <gio> | inj off | du on|off|reset | du | ctl hybrid|edge|bang | mark <txt> | p <0-100> | m auto | m manual | s | probe | fg | sf <7-12> | i <giay> | raw | t <unix> | rtc | cal [<muc> <a>]\n");
}

static void pollSerial() {
  static char line[41]; static int n = 0;
  // Nhận lệnh từ cổng "UART" (stdin = UART0 qua CH343) hoặc cổng "USB" (console phụ USB-Serial-JTAG)
  static int fl = fcntl(STDIN_FILENO, F_SETFL, O_NONBLOCK); (void)fl;
  uint8_t buf[32];
  int got = read(STDIN_FILENO, buf, sizeof buf);
  if (got <= 0) got = usb_serial_jtag_read_bytes(buf, sizeof buf, 0);
  for (int i = 0; i < got; i++) {
    char c = buf[i];
    if (c == '\n') { line[n] = 0; handleCmd(line); n = 0; }
    else if (n < 40) line[n++] = c;
  }
}

// ---- Màn hình 160x128, 1 trang ----
// Thanh trên: giờ (UTC+7), chế độ, sóng LoRa | hai ô PM2.5 lớn ngang hàng TRUOC LOC | SAU LOC, mỗi ô nền theo mức QĐ 1459
// (25/50/80/150/250, PM2.5 tức thời đã hiệu chỉnh, không phải AQI) | đơn vị + hiệu suất | quạt | nhiệt, ẩm, CO | dòng cảnh báo. Font chỉ có ASCII → không dấu.
// Mỗi giây vẽ lại chữ có nền (đè chỗ cũ); chỉ tô lại khối nền khi màu/cảnh báo đổi → không nhấp nháy.
namespace ui {
constexpr int TOP = 12, HERO_Y = 12, HERO_H = 56, HALF = 80, ALERT_Y = 114;
struct Band { float max; uint16_t bg, fg; const char* name; };
constexpr Band BANDS[] = {
  {25, tft::rgb(0, 228, 0), tft::BLACK, "TOT"},           {50, tft::rgb(255, 255, 0), tft::BLACK, "TRUNG BINH"},
  {80, tft::rgb(255, 126, 0), tft::BLACK, "KEM"},          {150, tft::rgb(255, 0, 0), tft::WHITE, "XAU"},
  {250, tft::rgb(143, 63, 151), tft::WHITE, "RAT XAU"},    {1e9f, tft::rgb(126, 0, 35), tft::WHITE, "NGUY HAI"}};
constexpr uint16_t NOBAND_BG = tft::GRAY;
static int lastBand[2] = {-2, -2}; static char lastAlert[32] = "?";
}
static void drawTft() {
  using namespace ui;
  bool pf = pmsFresh(), bf = bgFresh();
  char l[32], a[12];
  uint32_t now = millis();
  // thanh trên
  if (rtcOk) {
    time_t t = rtcUnix + 7 * 3600; struct tm g; gmtime_r(&t, &g);
    snprintf(l, sizeof l, "%02d:%02d %02d/%02d", g.tm_hour, g.tm_min, g.tm_mday, g.tm_mon + 1);
  } else snprintf(l, sizeof l, "--:-- --/--");
  tft::text(2, 2, 1, tft::WHITE, tft::DARK, l);
  static const char* MODES[] = {"THU CONG", "TU DONG ", "SERVER  "};
  tft::text(76, 2, 1, mode == MODE_AUTO ? tft::rgb(120, 220, 255) : tft::WHITE, tft::DARK, MODES[mode]);
  bool linkOk = radioOk && lastAckAt && now - lastAckAt < 180000;
  int bars = !linkOk ? 0 : lastRssi > -70 ? 4 : lastRssi > -85 ? 3 : lastRssi > -100 ? 2 : 1;
  for (int i = 0; i < 4; i++)
    tft::fill(136 + i * 6, 10 - (i + 1) * 2 - 1, 4, (i + 1) * 2 + 1, i < bars ? tft::WHITE : tft::GRAY);
  // hai ô PM2.5: trước lọc | sau lọc, cùng cỡ chữ để so nhanh. Sau lọc xám khi quạt tắt/PMS cửa xả lệch: khoang sau lọc
  // đứng gió nên số không có nghĩa (cùng quy tắc "chưa tin cậy" cũ).
  int pctNow = fanNow * 100 / PWM_MAX;
  float pv[2] = {pm25 * PM25_K, pmOut * PM25_K * calNow(pctNow)};
  bool ok[2] = {pf, bf && fanNow && !bgDrift}, has[2] = {pf, bf};
  static const char* HEAD[2] = {"TRUOC LOC", "SAU LOC"};
  for (int k = 0; k < 2; k++) {
    int band = -1, x = k * HALF;
    if (ok[k]) { band = 0; while (pv[k] >= BANDS[band].max) band++; }
    uint16_t bg = band < 0 ? NOBAND_BG : BANDS[band].bg, fg = band < 0 ? tft::WHITE : BANDS[band].fg;
    if (band != lastBand[k]) {
      tft::fill(x, HERO_Y, HALF, HERO_H, bg); lastBand[k] = band;
      tft::fill(HALF - 1, HERO_Y, 2, HERO_H, tft::BLACK);  // vạch chia hai ô
    }
    tft::text(x + 5, HERO_Y + 3, 1, fg, bg, HEAD[k]);
    snprintf(a, sizeof a, "%3ld", std::min(lroundf(pv[k]), 999L));
    tft::text(x + 4, HERO_Y + 12, 4, fg, bg, has[k] ? a : " --");
    snprintf(l, sizeof l, "%-12s", band >= 0 ? BANDS[band].name : !has[k] ? "MAT CB" : bgDrift ? "LECH" : "QUAT TAT");
    tft::text(x + 5, HERO_Y + 46, 1, fg, bg, l);
  }
  // đơn vị + hiệu suất (chỉ khi quạt đã chạy ≥ 60 s)
  tft::text(2, 71, 1, tft::rgb(160, 160, 160), tft::BLACK, "PM2.5 ug/m3");
  bool etaOk = pf && bf && pm25 >= 10 && fanOnAt && now - fanOnAt >= 60000 && !bgDrift;
  if (etaOk) snprintf(a, sizeof a, "%ld%%", std::clamp(lroundf(100 * (1 - calNow(pctNow) * pmOut / pm25)), -99L, 99L));
  snprintf(l, sizeof l, "Loc %-4s", etaOk ? a : "--");
  tft::text(106, 71, 1, tft::rgb(120, 220, 255), tft::BLACK, l);
  // quạt
  int pct = fanNow * 100 / PWM_MAX;
  tft::text(2, 82, 1, tft::WHITE, tft::BLACK, "Quat");
  tft::fill(30, 82, 52 * pct / 100, 7, stall ? tft::RED : tft::rgb(0, 200, 120));
  tft::fill(30 + 52 * pct / 100, 82, 52 - 52 * pct / 100, 7, tft::GRAY);
  snprintf(l, sizeof l, "%3d%% %4lurpm", pct, (unsigned long)std::min(rpmNow, 9999UL));
  tft::text(88, 82, 1, tft::WHITE, tft::BLACK, l);
  // môi trường
  char t[12] = "--", h[12] = "--", c[12] = "--";
  if (!std::isnan(tempC)) snprintf(t, sizeof t, "%.1f", tempC);
  if (!std::isnan(rh)) snprintf(h, sizeof h, "%.0f", rh);
  if (coMv >= 0) snprintf(c, sizeof c, "%d", coMv);
  char e[64];  // rộng để -Wformat-truncation yên; text() tự cắt theo bề rộng màn
  snprintf(e, sizeof e, "%sC  %s%%RH  CO %smV   ", t, h, c);
  tft::text(2, 94, 1, tft::WHITE, tft::BLACK, e);
  snprintf(l, sizeof l, "LoRa %lu/%lu %s       ", (unsigned long)loraAcked, (unsigned long)loraSent, linkOk ? "" : "mat ket noi");
  if (linkOk) snprintf(l, sizeof l, "LoRa %lu/%lu  %.0fdBm      ", (unsigned long)loraAcked, (unsigned long)loraSent, lastRssi);
  tft::text(2, 104, 1, tft::rgb(160, 160, 160), tft::BLACK, l);
  // cảnh báo: ưu tiên cái nặng nhất
  const char* al = stall ? "KET QUAT - bam nut de xoa" : !pf ? "Mat cam bien PMS5003" : !bf ? "Mat cam bien sau loc"
                 : radioOk && loraSent && !linkOk ? "Mat ket noi LoRa" : !radioOk ? "Loi module LoRa"
                 : bgDrift ? "PMS cua xa lech" : std::isnan(rh) ? "Loi cam bien DHT11" : !rtcOk ? "RTC chua dat gio" : "";
  if (strcmp(al, lastAlert)) {
    strncpy(lastAlert, al, sizeof lastAlert - 1);
    uint16_t abg = *al ? (stall || !pf ? tft::RED : tft::rgb(200, 110, 0)) : tft::BLACK;
    tft::fill(0, ALERT_Y, tft::W, tft::H - ALERT_Y, abg);
    if (*al) { snprintf(l, sizeof l, "! %s", al); tft::text(4, ALERT_Y + 4, 1, tft::WHITE, abg, l); }
    else tft::text(4, ALERT_Y + 4, 1, tft::rgb(0, 200, 120), tft::BLACK, "He thong binh thuong");
  }
}

// ---- CSV ----
static void printCsv() {
  bool pf = pmsFresh(), bf = bgFresh();
  char p1[8] = "", p25[8] = "", p10[8] = "", po[8] = "", co[12] = "", t[10] = "", h[8] = "";
  if (pf) { snprintf(p1, sizeof p1, "%u", pm1); snprintf(p25, sizeof p25, "%u", pm25); snprintf(p10, sizeof p10, "%u", pm10); }
  if (bf) snprintf(po, sizeof po, "%u", pmOut);
  if (coMv >= 0) snprintf(co, sizeof co, "%d", coMv);
  if (!std::isnan(tempC)) snprintf(t, sizeof t, "%.1f", tempC);
  if (!std::isnan(rh)) snprintf(h, sizeof h, "%.0f", rh);
  char ts[12] = "";
  if (rtcOk) snprintf(ts, sizeof ts, "%lu", (unsigned long)rtcUnix);
  // ts_unix,pm1,pm25,pm10,pm25_out,co_mv,mq7_phase,temp_c,rh,pwm,rpm,mode  (ts trống khi RTC không hợp lệ)
  printf("%s,%s,%s,%s,%s,%s,%d,%s,%s,%d,%lu,%d\n", ts, p1, p25, p10, po, co, mqHi, t, h,
         fanNow * 100 / PWM_MAX, (unsigned long)rpmNow, mode);
}

extern "C" void app_main() {
  fanInit();  // trước tiên: giữ PWM = 0 để quạt không tự chạy khi khởi động
  setvbuf(stdout, NULL, _IONBF, 0);
  // Không có driver thì đọc không chặn từ USB-JTAG luôn ra 0 byte; cài driver để nhận lệnh, VFS ghi cũng qua driver
  usb_serial_jtag_driver_config_t ucfg = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
  usb_serial_jtag_driver_install(&ucfg);
  usb_serial_jtag_vfs_use_driver();

  static const char* RST[] = {"unknown", "power-on", "ext", "software", "panic", "int-wdt", "task-wdt", "wdt",
                              "deep-sleep", "brownout", "sdio", "usb", "jtag", "efuse", "pwr-glitch", "cpu-lockup"};
  esp_reset_reason_t rr = esp_reset_reason();
  printf("#BOOT node idf reset=%s\n", (unsigned)rr < sizeof RST / sizeof *RST ? RST[rr] : "?");
  gpio_config_t btn = {};
  btn.pin_bit_mask = 1ULL << P_BTN; btn.mode = GPIO_MODE_INPUT; btn.pull_up_en = GPIO_PULLUP_ENABLE;
  gpio_config(&btn);
  gpio_config_t fg = {};
  fg.pin_bit_mask = 1ULL << P_FAN_FG; fg.mode = GPIO_MODE_INPUT; fg.pull_up_en = GPIO_PULLUP_ENABLE;
  gpio_config(&fg);
  gpio_config_t dht = {};
  dht.pin_bit_mask = 1ULL << P_DHT; dht.mode = GPIO_MODE_INPUT_OUTPUT_OD; dht.pull_up_en = GPIO_PULLUP_ENABLE;
  gpio_config(&dht); gpio_set_level(P_DHT, 1);
  gpio_config_t set = {};
  set.pin_bit_mask = 1ULL << P_PMS_SET; set.mode = GPIO_MODE_OUTPUT;
  gpio_config(&set); gpio_set_level(P_PMS_SET, 1);  // PMS5003 chạy (không ngủ)
  uartInit(U_PMS, P_PMS_TX, P_PMS_RX);
  uartInit(U_BGSY, UART_PIN_NO_CHANGE, P_BGSY_RX);
  mq7Init();
  gpio_install_isr_service(0);
  fgUnit = fgPcnt(FG_GLITCH_NS); fgRawUnit = fgPcnt(0);
  gpio_set_pull_mode(P_FAN_FG, GPIO_PULLUP_ONLY);  // PCNT cấu hình lại chân, giữ kéo lên

  tft::init(P_TFT_SCK, P_TFT_MOSI, P_TFT_CS, P_TFT_DC, P_TFT_RST);
  tft::fill(0, 0, tft::W, ui::TOP, tft::DARK);
  calLoad(); calCmd(nullptr);
  rtcInit(); rtcRead();
  printf("#RTC %s %lu\n", rtcOk ? "ok" : "khong hop le (go 't <unix>')", (unsigned long)rtcUnix);

  int st = RADIOLIB_ERR_CHIP_NOT_FOUND;
  for (int i = 0; i < 5 && st != RADIOLIB_ERR_NONE; i++) {  // khi cắm điện nguội SX1278 có thể chưa sẵn sàng → thử lại
    if (i) vTaskDelay(pdMS_TO_TICKS(200));
    st = radio.begin(LORA_FREQ, LORA_BW, LORA_SF, LORA_CR, LORA_SYNC, LORA_POWER, LORA_PREAMBLE);
  }
  radioOk = st == RADIOLIB_ERR_NONE;
  if (radioOk) { radio.setPacketReceivedAction(onRadio); radio.startReceive(); }
  printf("#LORA init %d (0 = ok), min interval %lus\n", st, radioOk ? (unsigned long)minIntervalS() : 0UL);

  printf("ts_unix,pm1,pm25,pm10,pm25_out,co_mv,mq7_phase,temp_c,rh,pwm,rpm,mode\n");

  esp_task_wdt_add(NULL);  // timeout 10 s + panic đặt trong sdkconfig.defaults
  uint32_t tSec = 0, tFan = 0, tDht = 0, tStat = 0;
  nextLora = millis() + loraIntervalS * 1000;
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
      if (!fanNow) { fanOnAt = 0; if (!fanOffAt) fanOffAt = now; } else { fanOffAt = 0; bgRatio = NAN; if (!fanOnAt) fanOnAt = now; }
      // Trôi BGSY: chỉ đánh giá khi quạt tắt ≥ 60 s (hai cảm biến cùng khí); quạt chạy thì giữ trạng thái cũ vì lọc làm tỉ số giảm.
      // EMA ~60 s, trễ 1,2–1,3 để không bật/tắt liên tục.
      if (fanOffAt && now - fanOffAt >= 60000 && pmsFresh() && bgFresh() && pm25 >= 10) {
        float r = calA[0] * pmOut / pm25;  // = 1 nếu BGSY khớp hệ số quạt tắt hiện hành
        bgRatio = std::isnan(bgRatio) ? r : bgRatio + (r - bgRatio) / 60;
        if (!bgDrift && bgRatio > 1.3f) { bgDrift = true; printf("#OUT_DRIFT on ratio %.2f\n", bgRatio); }
        else if (bgDrift && bgRatio < 1.2f) { bgDrift = false; printf("#OUT_DRIFT off ratio %.2f\n", bgRatio); }
      }
      drawTft();
    }
    if (radioOk) pollDownlink();
    if (radioOk && (int32_t)(now - nextLora) >= 0) { lastLora = now; nextLora = now + loraIntervalS * 1000; loraSend(); }
    if (now - tStat >= 60000) {
      tStat = now;
      printf("#STAT pms %lu/%lu pms2 %lu/%lu lora %lu/%lu\n", (unsigned long)pmsOk, (unsigned long)(pmsOk + pmsBad),
             (unsigned long)bgOk, (unsigned long)(bgOk + bgBad), (unsigned long)loraAcked, (unsigned long)loraSent);
    }
    vTaskDelay(1);
  }
}
