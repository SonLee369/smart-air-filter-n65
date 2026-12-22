# AirTwin Hà Đông

Mô phỏng cho đề tài **Ứng dụng mô hình AI để điều chỉnh, tối ưu tốc độ lọc khí của cột hút bụi thông minh**. Ứng dụng chạy trong trình duyệt với React, TypeScript, Vite, Three.js, React Three Fiber, Drei, Zustand, Tailwind, Lucide và Recharts.

## Chạy trên máy trình chiếu

Dùng Node.js 24 và Chrome có WebGL2. Từ thư mục gốc của đồ án chạy

```bash
cd 3d_simulation
npm install
npm run dev
```

Mở địa chỉ Vite in ra. Giữ hai ảnh JPEG cùng các thư mục `modules/` và `location/` trong thư mục này. Vite đóng gói ảnh, phông chữ và dữ liệu mẫu vào bản phát hành. Sau khi cài phụ thuộc có thể trình diễn ngoại tuyến bằng `npm run build` rồi `npm run preview`.

- `npm test` chạy kiểm thử mô phỏng, hình học Three.js và màn hình TFT bằng Node sau khi cài phụ thuộc, không cần trình duyệt.
- `npm run test:browser` dựng bản production, mở Chrome qua Playwright Core, kiểm tra WebGL2, lỗi console và các chế độ camera, ánh sáng, phát lại, di động. Xem ảnh trong `screenshots/`.
- Mở **Dữ liệu** để đọc FPS, số lần vẽ và số tam giác trên máy thực. DPR giới hạn trong 1–1,5. Hoạt cảnh dùng instancing và bộ đệm tối đa 5.400 hạt. Mục tiêu 60 FPS và bộ nhớ GPU dưới 4 GB cần đo lại trên máy trình chiếu.

## Kịch bản bảo vệ

1. Kéo xoay cảnh, cuộn để phóng, kéo nút phải để dịch. Chọn góc cửa hàng, vạch qua đường hoặc sát vỉa hè rồi bật biểu tượng máy ảnh để chồng ảnh thực địa. Bản đồ nhỏ mở ảnh bản đồ và chỉnh hướng Bắc. Mặc định 135° theo hướng xuống phải trong mô tả. Chọn 45° để khớp đầu đỏ chếch lên phải trong ảnh.
2. Bật lớp PM2.5 ở độ cao 1,12 m. Chọn camera **Ao Sen ↔ Đại An** và tốc độ **5×** để quan sát cả hai chiều qua nút giao, xe máy rẽ từ Trần Phú và các hàng chờ. Đồng hồ đếm ngược hiển thị hai pha đèn theo chu kỳ mô phỏng 64 giây. Thử thay đổi gió, mật độ xe và PWM.
3. Chọn chế độ toàn mạng bên trái, sau đó đặt riêng từng nút bên phải. Thử **Nhiễu LoRa** khi ở Hybrid và theo dõi đường đi trên cây CART trong **Mô hình AI**. So sánh điện năng tích lũy từng nút với PWM 100% trong **Dữ liệu**.
4. Dùng **Thêm nút** rồi nhấp vỉa hè hoặc dải phân cách. Kéo nhãn để di chuyển nút chưa khóa. NODE-01 cố định. Mở **LoRa 433 MHz** để tăng từ 6 lên 40 nút, đổi SF, chu kỳ và đặt lại bộ đếm trước mỗi phép so sánh. Giảm số nút sẽ bỏ các nút có ID cao nhất. Sync word của gateway cố định 0x12.
5. Chọn **24h** để tua 1.800×, tương ứng 48 giây ở tốc độ kết xuất bình thường. Ở tốc độ này, điều khiển và điện năng tính theo bước 10 giây, giao thông và lưới khí được lấy mẫu thưa. Dùng 1× để quan sát từng xe và gói tin.

## Đối chiếu nút giao với ảnh đường phố

Chọn **Ban ngày** rồi chọn **Hướng Co.opmart**, **Dọc Trần Phú**, **Nguyễn Văn Lộc**, **Cây xăng Đại An**, **Từ ĐH Kiến trúc** hoặc **Cầu đi bộ**. Bật nút **Ảnh thực địa** và kéo độ mờ để xem ảnh gốc tương ứng. Sáu góc này dùng trực tiếp ảnh trong [location](location/) và giữ thông tin nguồn trên ảnh. Các góc cửa hàng, vạch qua đường và sát vỉa hè vẫn dùng ảnh thí nghiệm ban đêm.

Hai mươi ảnh đường phố gồm nhiều thời điểm từ 2021 đến 2026. Mô hình lấy mặt tiền và vị trí NODE-01 theo ảnh thí nghiệm, bổ sung nhà cao tầng, bãi xe, trụ metro, cây xanh, cầu bộ hành, cửa hàng và tường trường theo ảnh đường phố. Trục cạnh cửa hàng mang tên Nguyễn Văn Lộc trên ảnh, dẫn về khu Ao Sen. Nhãn Ao Sen trong bảng điều khiển chỉ hướng này. Tỷ lệ và phối cảnh là ước lượng, ảnh chồng dùng để so sánh trực quan.

Trên Trần Phú, xe chạy bên phải và xe máy làn ngoài giảm tốc trước khi rẽ phải. Đèn nhánh điều khiển dòng xe qua khoảng trống giữa hai trụ metro. Xe máy, ô tô, xe khách nhỏ và xe buýt có kích thước và hệ số phát thải riêng. Mật độ và thời gian chờ là thông số mô phỏng.

## Kiểm tra cột lọc

Chọn nút rồi chọn camera **Cận cảnh cột** hoặc **X-quang**. Bấm biểu tượng máy ảnh và kéo thanh độ mờ để đối chiếu với [ảnh nguyên mẫu](modules/3d_node.png) hoặc [sơ đồ mặt cắt](modules/2d_node.png). Trong **Phần cứng**, xem bản phóng to của TFT và bật Zoom 1,5×. DHT11 là cấu hình theo firmware ESP-IDF, tắt công tắc để minh họa SHT31.

Thân cột cao khoảng 50 cm, đường kính 20 cm. Kích thước chi tiết và đường dây được ước lượng từ ảnh. Khi xem mặt cắt, cụm màn hình và cảm biến trước lọc được dịch sang trái để lộ lõi HEPA, quạt ly tâm BLDC 24 V và khoang nguồn. Mặt bo dùng [bản vẽ PCB](modules/pcb.png). TFT ST7735 hiển thị dữ liệu mô phỏng theo bố cục và các ngưỡng màu tức thời trong `firmware/node_idf/main/main.cpp`. Giá trị CO dùng ppm của mô phỏng.

## Phát lại NODE-01

Mở **Dữ liệu** và thả CSV UTF-8 hoặc chọn **Chạy CSV mẫu 24 giờ**. Tệp [mẫu](public/data/sample_node01_log.csv) gồm 1.440 dòng tổng hợp theo phút. Dùng **Dừng phát lại** để trở lại mô phỏng.

```csv
ts,node,pm25_in,pm25_out,pwm,rpm,power_w,temp,rh
0,1,70,14,60,2160,12.17,28,76
60,1,87,12,82,2952,28.27,28,76
```

Chỉ bắt buộc `pm25_in` hoặc `pm25` (µg/m³). Chấp nhận CSV đơn giản dùng dấu phẩy, chấm phẩy hoặc tab. Nếu có cột `node` hoặc `node_id` chỉ lấy nút 1. Thời gian hỗ trợ giây, Unix giây/mili giây, ISO có múi giờ, HH:mm:ss hoặc mặc định một giây mỗi dòng. Ứng dụng giữ giá trị đo đến mẫu tiếp theo và lặp khi hết tệp. Các đại lượng thiếu do động cơ ước tính. Dữ liệu đi vào theo đúng đơn vị trong tệp, không tự nhân hệ số hiệu chuẩn. Nút **CSV** và **JSON** xuất tối đa 120.000 bản ghi gần nhất của toàn mạng.

## Kết nối tùy chọn

Ứng dụng mặc định chạy độc lập. [server/app.py](../server/app.py) trong kho dùng HTTP và MQTT, chưa có WebSocket. Nếu có FastAPI, tạo endpoint WebSocket đọc bản tin từ subscriber MQTT `cotloc/1/telemetry`, chuyển JSON của mỗi bản tin bằng `await websocket.send_json(payload)`. Dùng hàng đợi an toàn luồng giữa callback MQTT và vòng lặp asyncio. Giữ thông tin đăng nhập MQTT ở server. Với máy chủ hiện có cũng có thể dùng một cầu nối riêng đọc `/api/nodes` và chuyển đối tượng `last` của nút 1.

Tạo `.env.local` cạnh `package.json` với `VITE_TELEMETRY_WS=ws://127.0.0.1:8080/ws/telemetry` rồi khởi động lại Vite hoặc dựng lại. Client [telemetry.ts](src/store/telemetry.ts) nhận JSON như `{"node":1,"pm25":62,"pm25_out":11,"pwm":64,"rpm":2304}`. Kết nối chỉ đọc, ngừng dùng mẫu sau 90 giây im lặng hoặc khi đóng socket. CSV được ưu tiên. Giao diện không phát lệnh xuống quạt thật.

## Phạm vi mô hình

- Kích thước đường, vị trí nhà, góc máy và hướng Bắc được ước lượng từ ảnh thí nghiệm, bản đồ và ảnh đường phố. Thứ tự nút, trục X dọc Trần Phú và tọa độ tính bằng mét nằm trong [scenarios.ts](src/sim/scenarios.ts).
- Lưới đối lưu–khuếch tán 97 × 65, hệ số nguồn thải, vùng hút, đường cong lọc, độ ồn và suy hao vô tuyến dùng để minh họa. Mô hình không thay thế đo đạc hiện trường hoặc CFD. Chỉ số η tính từ hai đầu đo. Công suất mô phỏng bằng 1,8 + 48 × (RPM/3600)³ W.
- Dự báo GRU/LSTM và XGBoost dùng hàm thay thế xác định trên 144 mẫu cách nhau 10 phút. RMSE +30 phút tính trên lịch sử mô phỏng. Kết quả không đại diện cho chất lượng mô hình đã huấn luyện của luận văn.
- Mô phỏng dùng TX 17 dBm, Class C và khung minh họa 24/30 byte có header 9 byte và CRC16-CCITT. [radio_cfg.h](../firmware/include/radio_cfg.h) thực tế dùng 433,92 MHz, 14 dBm. [packet.h](../firmware/include/packet.h) định nghĩa khung 30 byte khác và ACK 6 byte. Dùng JSON đã giải mã ở gateway cho dữ liệu thật. Các bước MQTT/TLS, FastAPI, SQLite/TimescaleDB trong sơ đồ chỉ mô phỏng luồng truyền.
