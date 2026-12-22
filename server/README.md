# Server (bàn thử và G2)

| File | Việc |
|---|---|
| `app.py` | Backend: MQTT → SQLite `data/cotloc.db` → API JSON + dashboard `http://127.0.0.1:8080` + gửi lệnh quạt |
| `static/index.html` | Dashboard: VN_AQI giờ (NowCast) theo màu QĐ 1459, PM2.5 đầu vào/sau lọc, quạt, LoRa, biểu đồ 1 h–7 ngày, nút điều khiển |
| `vn_aqi.py` | VN_AQI PM2.5/PM10 theo QĐ 1459 (NowCast, Bảng 2, Bảng 1) |
| `controller.py` | Hybrid kết hợp mẫu PM2.5 cửa hút mới nhất với dự báo XGBoost (D3) cho giờ tới. `--once --dry-run` để chỉ xem quyết định. Log `data/controller.jsonl` |
| `log_mqtt.sh` | Ghi thô mọi bản tin telemetry vào `data/telemetry.jsonl` (bản lưu dự phòng độc lập với CSDL) |
| `log_serial.py`, `check_log.py` | Log CSV 1 Hz của nút qua USB và tóm tắt log |
| `fetch_d1.py` | Tải dữ liệu D1 |

Bật tất cả (broker, log MQTT, dashboard), chạy nền, không phụ thuộc terminal:
```bash
scripts/bench.sh services
```

Kiểm thử (không cần broker):
```bash
.venv/bin/python server/test_app.py && python3 server/test_vn_aqi.py && .venv/bin/python server/test_controller.py
```
`test_controller.py` chạy lại D3 rồi so 200 giờ ngẫu nhiên: đặc trưng do bộ điều khiển dựng phải trùng đặc trưng lúc huấn luyện; bảng mức quạt phải trùng `firmware/include/control.h`.

## Điều khiển hybrid

Chọn **Theo server** trên dashboard với thanh trượt ở 0%. Nút khởi động lại ở chế độ thủ công. Bật bộ điều khiển bằng `scripts/bench.sh controller`, dừng bằng `scripts/bench.sh controller-stop`. Nếu đã bật từ trước khi đổi mã, dừng rồi bật lại. Hybrid chỉ gửi lệnh khi nút báo chế độ 2. Khi chuyển sang thủ công hoặc tự động tại chỗ, chương trình chờ chọn lại Theo server.

- Mỗi 2 giây kiểm tra bản tin LoRa mới trong SQLite (thường 60 giây/gói). XGBoost dự báo lại mỗi 300 giây. Gửi lệnh khi đổi mức, khi cần nhắc tắt hoặc khi cập nhật dự báo.
- Dùng `pm25_latest` = PM2.5 cửa hút × 0,30. Dưới 25 µg/m³ luôn đặt 0%, kể cả khi trung bình giờ, 10 phút hay dự báo cao. Từ 25/50/80/150 đặt 40/60/80/95%. Khi giảm, hạ bậc dưới 147/77/47, riêng ngưỡng tắt vẫn là 25.
- Dự báo sau hiệu chỉnh có thể nâng 40 lên 60 hoặc 60 lên 80 nếu đạt ngưỡng bậc kế tiếp. Dự báo không được tự bật quạt hoặc nâng lên 95%. Bậc 95% dựa trên bụi đo tại chỗ. Đây là các mức thử nghiệm, cần đo lưu lượng khí sạch và công suất để đánh giá.
- Bỏ qua bản tin nhận quá 120 giây, thời điểm đo quá 300 giây hoặc vượt giờ máy chủ hơn 60 giây, lỗi kẹt quạt và số đo đầu vào thiếu/hỏng. Sau 15 phút không có lệnh, nút tự về chế độ tại chỗ.
- Log ghi `reason` là `good_off`, `measured` hoặc `forecast_boost`. `pwm` là lệnh, `actual_pwm` là duty của bản tin trước lệnh. Dùng RPM gói sau để kiểm tra. `--policy optimal` và `--policy rule` giữ hành vi cũ để đối chứng, nên dùng với `--dry-run`.
- Hệ số 0,30 là sơ bộ. Mô hình học từ máy đo chuẩn của Đại sứ quán. Thiếu lịch sử hoặc thời tiết làm tăng bất định của dự báo. Các ngưỡng điều khiển dùng số đo tức thời, tách biệt với VN_AQI theo giờ.

## API

| Gọi | Trả về |
|---|---|
| `GET /api/nodes` | Trạng thái MQTT/gateway; mỗi nút: bản tin mới nhất, tuổi (s), `aqi`, `aqi_band`, `aqi_rgb`, `nowcast_pm25`, số giờ có số liệu trong 12 giờ, chế độ, cờ lỗi |
| `GET /api/history?node=1&hours=24` | Chuỗi `ts, pm25, pm25_out, pm10, pwm, rpm, mode` |
| `POST /api/cmd` `{"node":1,"mode":"remote","pwm":60}` | Publish `cotloc/1/cmd`. `mode`: `auto` \| `manual` \| `remote`; `pwm` 0–100 bắt buộc với manual/remote |

Mô hình AI ở G2 dùng `POST /api/cmd` với `mode: "remote"` và phải gửi lại ít nhất mỗi 10 phút.

## Lưu ý

- **VN_AQI trên dashboard là ước tính**: tính từ PMS5003 (cảm biến giá rẻ, chưa hiệu chuẩn với trạm chuẩn), giờ đồng hồ theo `ts` của gateway, c1 là giờ hiện tại chưa trọn. Không phải số liệu quan trắc chính thức.
- **Không có đăng nhập.** Mặc định chỉ nghe `127.0.0.1`. Chạy `--host 0.0.0.0` thì ai trong LAN cũng bật/tắt quạt được: chỉ dùng trên mạng tin cậy; trước khi triển khai thật cần thêm xác thực.
- Lần đầu chạy (CSDL rỗng), `app.py` nạp lại `data/telemetry.jsonl`.
