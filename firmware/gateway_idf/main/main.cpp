// ESP32 DevKit + SX1278. Chỉ app_main truy cập SPI và trạng thái từng nút.
#include <cstdio>
#include <fcntl.h>
#include <unistd.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "esp_timer.h"
#include <RadioLib.h>
#include "hal/ESP-IDF/EspHal.h"
#include "network.h"
#include "radio_cfg.h"

static constexpr int SCK = 18, MISO = 19, MOSI = 23, NSS = 5, RST = 14, DIO0 = 26;
static EspHal hal(SCK, MISO, MOSI, SPI3_HOST);
static Module mod(&hal, NSS, DIO0, RST, RADIOLIB_NC);
static SX1278 radio(&mod);
static NodeState nodes[256];

static constexpr uint8_t IRQ_FLAGS = 0x12, RX_DONE = 0x40, TX_DONE = 0x08;
static void listen() {
    int st = radio.startReceive();
    if (st != RADIOLIB_ERR_NONE) printf("#RX_START_ERR st=%d\n", st);
}

// DIO0 có thể nhiễu hoặc đứt. Chỉ kết thúc phát khi thanh ghi IRQ báo TxDone.
static int transmit(const Ack &packet) {
    int st = radio.startTransmit(reinterpret_cast<const uint8_t *>(&packet), sizeof packet);
    if (st == RADIOLIB_ERR_NONE) {
        int64_t deadline = esp_timer_get_time() + 500000;
        while (!(mod.SPIreadRegister(IRQ_FLAGS) & TX_DONE)) {
            if (esp_timer_get_time() >= deadline) {
                st = RADIOLIB_ERR_TX_TIMEOUT;
                break;
            }
            vTaskDelay(1);
        }
        int finish = radio.finishTransmit();
        if (st == RADIOLIB_ERR_NONE) st = finish;
    }
    listen();
    return st;
}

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

static void sendCommand(const Command &cmd) {
    // Gửi ngay, đồng thời giữ lệnh mới nhất cho ACK kế tiếp nếu nút bỏ lỡ.
    nodes[cmd.node].mode = cmd.mode;
    nodes[cmd.node].pwm = cmd.pwm;
    printf("#CMD_RX node %u mode %u pwm %u\n", cmd.node, cmd.mode, cmd.pwm);
    int st = transmit({PKT_CMD, cmd.node, 0, cmd.mode, cmd.pwm});
    printf("#CMD_NOW node %u st %d\n", cmd.node, st);
}

static void pollSerial() {
    static char line[40];
    static size_t used = 0;
    char buf[32];
    int len = read(STDIN_FILENO, buf, sizeof buf);
    for (int i = 0; i < len; ++i) {
        if (buf[i] != '\r' && buf[i] != '\n') {
            if (used + 1 < sizeof line) line[used++] = buf[i];
            continue;
        }
        if (!used) continue;
        line[used] = 0;
        used = 0;
        int sf;
        if (!strcmp(line, "probe")) {
            printf("#PROBE ver=0x%02X op=0x%02X irq=0x%02X dio0=%d rst=%d\n",
                   mod.SPIreadRegister(0x42), mod.SPIreadRegister(0x01), mod.SPIreadRegister(IRQ_FLAGS),
                   gpio_get_level(gpio_num_t(DIO0)), gpio_get_level(gpio_num_t(RST)));
        } else if (sscanf(line, "sf %d", &sf) == 1 && sf >= 7 && sf <= 12) {
            int st = radio.setSpreadingFactor(sf);
            listen();
            printf("#%s sf %d\n", st ? "ERR" : "OK", sf);
        } else printf("#CMD: sf <7-12> | probe\n");
    }
}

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
