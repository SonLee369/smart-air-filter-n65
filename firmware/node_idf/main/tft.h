// Driver tối giản TFT ST7735 1,8" 128x160 (loại BLACKTAB) trên esp_lcd_panel_io_spi, xoay ngang 160x128.
// Chuỗi khởi tạo = initR(INITR_BLACKTAB) + setRotation(3) của Adafruit ST7735 Library (Rcmd1, Rcmd2red, Rcmd3).
// Có vẽ chữ có nền và tô hình chữ nhật (đủ cho màn trạng thái), mỗi khối gửi một lần qua DMA.
#pragma once
#include <cstring>
#include <algorithm>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_lcd_panel_io.h"
#include "font5x7.h"

namespace tft {
constexpr int W = 160, H = 128;
constexpr uint16_t rgb(int r, int g, int b) { return (r & 0xF8) << 8 | (g & 0xFC) << 3 | b >> 3; }
constexpr uint16_t WHITE = 0xFFFF, BLACK = 0x0000, RED = 0xF800, GRAY = rgb(70, 70, 70), DARK = rgb(28, 28, 28);
static esp_lcd_panel_io_handle_t io;
static uint16_t buf[W * 16];  // một dòng chữ cỡ 2 (16 px) hoặc 2 dòng cỡ 1; RAM trong nên DMA dùng được

static void cmd(uint8_t c, const uint8_t* d = nullptr, size_t n = 0) { esp_lcd_panel_io_tx_param(io, c, d, n); }

// Vùng ghi [x0,x1]x[y0,y1] rồi đẩy pixel (565, byte cao trước). tx_param kế tiếp chờ lần DMA trước xong nên buf dùng lại được.
static void blit(int x0, int y0, int w, int h, const uint16_t* px) {
  uint8_t ca[4] = {0, (uint8_t)x0, 0, (uint8_t)(x0 + w - 1)}, ra[4] = {0, (uint8_t)y0, 0, (uint8_t)(y0 + h - 1)};
  cmd(0x2A, ca, 4); cmd(0x2B, ra, 4);
  esp_lcd_panel_io_tx_color(io, 0x2C, px, w * h * 2);
}

static void init(int sck, int mosi, int cs, int dc, int rst) {
  spi_bus_config_t bus = {};
  bus.mosi_io_num = mosi; bus.sclk_io_num = sck; bus.miso_io_num = -1; bus.quadwp_io_num = -1; bus.quadhd_io_num = -1;
  bus.max_transfer_sz = sizeof buf;
  ESP_ERROR_CHECK(spi_bus_initialize(SPI3_HOST, &bus, SPI_DMA_CH_AUTO));  // SPI2 là của LoRa
  esp_lcd_panel_io_spi_config_t c = {};
  c.cs_gpio_num = (gpio_num_t)cs; c.dc_gpio_num = (gpio_num_t)dc; c.spi_mode = 0; c.pclk_hz = 20 * 1000 * 1000;
  c.trans_queue_depth = 2; c.lcd_cmd_bits = 8; c.lcd_param_bits = 8;
  ESP_ERROR_CHECK(esp_lcd_new_panel_io_spi((esp_lcd_spi_bus_handle_t)SPI3_HOST, &c, &io));

  gpio_set_direction((gpio_num_t)rst, GPIO_MODE_OUTPUT);
  gpio_set_level((gpio_num_t)rst, 0); vTaskDelay(pdMS_TO_TICKS(10));
  gpio_set_level((gpio_num_t)rst, 1); vTaskDelay(pdMS_TO_TICKS(120));

  cmd(0x01); vTaskDelay(pdMS_TO_TICKS(150));  // SWRESET
  cmd(0x11); vTaskDelay(pdMS_TO_TICKS(500));  // SLPOUT
  static const uint8_t
    frm[] = {0x01, 0x2C, 0x2D}, frm3[] = {0x01, 0x2C, 0x2D, 0x01, 0x2C, 0x2D}, inv[] = {0x07},
    pw1[] = {0xA2, 0x02, 0x84}, pw2[] = {0xC5}, pw3[] = {0x0A, 0x00}, pw4[] = {0x8A, 0x2A}, pw5[] = {0x8A, 0xEE},
    vm1[] = {0x0E}, col[] = {0x05},
    gp[] = {0x02, 0x1c, 0x07, 0x12, 0x37, 0x32, 0x29, 0x2d, 0x29, 0x25, 0x2B, 0x39, 0x00, 0x01, 0x03, 0x10},
    gn[] = {0x03, 0x1d, 0x07, 0x06, 0x2E, 0x2C, 0x29, 0x2D, 0x2E, 0x2E, 0x37, 0x3F, 0x00, 0x00, 0x02, 0x10},
    mad[] = {0x60};  // BLACKTAB xoay 3: MX | MV, thứ tự RGB (màn lắp lật 180°, 16/12)
  cmd(0xB1, frm, 3); cmd(0xB2, frm, 3); cmd(0xB3, frm3, 6); cmd(0xB4, inv, 1);
  cmd(0xC0, pw1, 3); cmd(0xC1, pw2, 1); cmd(0xC2, pw3, 2); cmd(0xC3, pw4, 2); cmd(0xC4, pw5, 2);
  cmd(0xC5, vm1, 1); cmd(0x20); cmd(0x3A, col, 1);  // INVOFF, COLMOD 16 bit
  cmd(0xE0, gp, 16); cmd(0xE1, gn, 16);
  cmd(0x13); vTaskDelay(pdMS_TO_TICKS(10));   // NORON
  cmd(0x29); vTaskDelay(pdMS_TO_TICKS(100));  // DISPON
  cmd(0x36, mad, 1);

  for (int i = 0; i < W * 16; i++) buf[i] = BLACK;
  for (int y = 0; y < H; y += 16) blit(0, y, W, 16, buf);
}

// Vẽ chuỗi tại (x, y), cỡ 1 (6x8/ký tự) hoặc 2 (12x16), ký tự có nền như setTextColor(fg, bg) của Adafruit.
static void text(int x, int y, int size, uint16_t fg, uint16_t bg, const char* s) {
  int n = std::min({(int)strlen(s), (W - x) / (6 * size), (int)(sizeof buf / 2) / (48 * size * size)});  // vừa buf: cỡ 4 tối đa 3 ký tự
  if (n <= 0) return;
  cmd(0x00);  // NOP: tx_param chờ lần DMA trước gửi xong rồi mới cho ghi đè buf
  int w = n * 6 * size, h = 8 * size;
  fg = __builtin_bswap16(fg); bg = __builtin_bswap16(bg);  // ST7735 nhận byte cao trước
  for (int i = 0; i < n; i++) {
    uint8_t c = (uint8_t)s[i];
    const uint8_t* g = FONT5X7[c >= 32 && c <= 126 ? c - 32 : '?' - 32];
    for (int col = 0; col < 6; col++)
      for (int row = 0; row < 8; row++) {
        bool on = col < 5 && (g[col] >> row & 1);
        for (int dy = 0; dy < size; dy++)
          for (int dx = 0; dx < size; dx++)
            buf[(row * size + dy) * w + (i * 6 + col) * size + dx] = on ? fg : bg;
      }
  }
  blit(x, y, w, h, buf);
}

// Tô hình chữ nhật một màu, chia thành các khối vừa buf.
static void fill(int x, int y, int w, int h, uint16_t c) {
  if (w <= 0 || h <= 0) return;
  int rows = std::min(h, (int)(sizeof buf / 2) / w);
  cmd(0x00);  // NOP: chờ DMA trước xong
  c = __builtin_bswap16(c);
  for (int i = 0; i < w * rows; i++) buf[i] = c;
  for (int yy = 0; yy < h; yy += rows) blit(x, y + yy, w, std::min(rows, h - yy), buf);
}
}  // namespace tft
