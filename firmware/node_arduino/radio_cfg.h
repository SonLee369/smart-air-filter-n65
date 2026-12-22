// Thông số LoRa chung. Đổi SF lúc chạy bằng lệnh serial "sf N" ở CẢ HAI đầu.
#pragma once
constexpr float LORA_FREQ = 433.92;     // MHz, giữa băng 433,05–434,79
constexpr float LORA_BW = 125.0;        // kHz
constexpr uint8_t LORA_SF = 9;
constexpr uint8_t LORA_CR = 5;          // 4/5
constexpr uint8_t LORA_SYNC = 0x12;     // mạng riêng (không phải LoRaWAN 0x34)
constexpr int8_t LORA_POWER = 14;       // dBm ≈ 25 mW ERP với anten ~2 dBi [CẦN KIỂM CHỨNG quy định]
constexpr uint16_t LORA_PREAMBLE = 8;
