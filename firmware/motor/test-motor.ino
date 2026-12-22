const int pwmPin = 46;
const int fgPin = 14;
const int PULSES_PER_REV = 6;  // TODO: chỉnh theo datasheet motor (số xung FG mỗi vòng)

volatile uint32_t fgCount = 0;

void IRAM_ATTR onFg() { fgCount++; }

void setup() {
  Serial.begin(115200);
  // Cấu hình PWM tần số 20kHz, độ phân giải 8-bit (0 - 255)
  // Dùng cho bản ESP32 Arduino Core 3.x trở lên
  ledcAttach(pwmPin, 20000, 8);

  // FG thường là open-collector -> cần pull-up
  pinMode(fgPin, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(fgPin), onFg, FALLING);
}

void loop() {
  ledcWrite(pwmPin, 100);   // Chạy tốc độ chậm (~30%)

  static uint32_t last = 0;
  if (millis() - last >= 1000) {
    last = millis();
    noInterrupts();
    uint32_t n = fgCount;
    fgCount = 0;
    interrupts();
    Serial.printf("FG: %lu Hz, %lu RPM\n", n, n * 60 / PULSES_PER_REV);
  }
}
