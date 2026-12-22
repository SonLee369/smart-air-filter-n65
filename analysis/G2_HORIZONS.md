# G2 – So sánh theo horizon 1 / 3 / 6 / 24 h (nháp cho mục 3.3.2–3.3.3)

Tái tạo: `.venv/bin/python analysis/g2_horizons.py` (CPU, khoảng 7 phút) → `analysis/g2_horizons_results.json`, `analysis/figs/g2_2_horizons.png`. Mọi số dưới đây lấy từ file JSON đó.

## 1. Thiết lập

- Giữ nguyên quy ước của D3 và `G2_RNN.md`, chỉ đổi mục tiêu thành PM2.5(t+h). Ranh giới thời gian huấn luyện/kiểm định/kiểm tra lấy đúng từ D3 và dùng chung cho mọi horizon.
  - Với h = 1, script tự kiểm tra rằng các dòng và đặc trưng trùng hệt D3.
  - Persistence và XGBoost ở h = 1 cho đúng số liệu của D3.
- **Thời tiết chỉ đến giờ t.** Không dùng thời tiết của giờ đích, vì lúc vận hành chưa có số đo đó. Đây là giả định khó; dùng dự báo thời tiết sẽ giúp các horizon dài (mục 4).
- **Persistence:** ŷ(t+h) = PM2.5(t). **Seasonal naive:** ŷ(t+h) = PM2.5(t+h−24 h).
- **LSTM/GRU:** như `G2_RNN.md`, cộng thêm giờ/tháng của thời điểm đích đưa vào lớp đầu ra (giống đặc trưng giờ/tháng của XGBoost). Mỗi mô hình chạy 3 hạt giống; bảng dưới là dự báo trung bình của 3 lần chạy.
- **XGBoost** chọn thang mục tiêu (gốc hay log) theo tập kiểm định ở từng horizon: h = 1 chọn log, h = 3/6/24 chọn thang gốc.
- Số dòng kiểm tra: h = 1: 6 582 · h = 3: 6 563 · h = 6: 6 537 · h = 24: 6 412 (giờ đích phải có số đo thật).

## 2. Kết quả trên tập kiểm tra (09/2023 → 04/2025)

RMSE (µg/m³), MAE trong ngoặc; R² ở dòng cuối của mỗi horizon:

| Horizon | Persistence | XGBoost | LSTM | GRU |
|---|---|---|---|---|
| 1 h | 15,87 (8,90) | **14,05 (8,21)** | 14,48 (8,23) | 14,55 (8,21) |
| 3 h | 24,68 (15,58) | 19,59 (12,76) | **19,35 (12,40)** | 19,38 (12,42) |
| 6 h | 30,75 (20,40) | 22,72 (15,46) | 21,74 (14,54) | **21,53 (14,38)** |
| 24 h | 31,39 (21,47) | 25,88 (17,96) | 25,54 (17,35) | **25,22 (17,06)** |
| R² ở 1 / 3 / 6 / 24 h | 0,777 / 0,461 / 0,165 / 0,129 | 0,825 / 0,660 / 0,544 / 0,408 | 0,814 / 0,669 / 0,582 / 0,424 | 0,813 / 0,668 / 0,591 / 0,438 |

**Giảm RMSE so với Persistence:** XGBoost 11,5 / 20,6 / 26,1 / 17,6 %; GRU 8,3 / 21,5 / 30,0 / 19,7 %.

**GRU so với XGBoost**, khoảng tin cậy 95% bằng bootstrap theo khối 1 ngày (dương = GRU tốt hơn, đơn vị µg/m³):

| Horizon | Mức giảm MAE | Mức giảm RMSE | Kết luận |
|---|---|---|---|
| 1 h | [−0,15; 0,13] | [−1,54; 0,27] | Không khác biệt; XGBoost nhỉnh hơn về RMSE |
| 3 h | [0,14; 0,57] | [−0,51; 0,83] | GRU tốt hơn về MAE, RMSE chưa rõ |
| 6 h | [0,78; 1,41] | [0,60; 1,79] | **GRU tốt hơn rõ** (RMSE −5,2%) |
| 24 h | [0,45; 1,37] | [0,08; 1,26] | GRU tốt hơn (RMSE −2,5%) |

Độ lệch chuẩn RMSE giữa 3 hạt giống: 0,04–0,10 ở h ≤ 3; 0,2–0,47 ở h = 6 và 24.

## 3. Nhận xét

1. **Lợi thế của mô hình chuỗi tăng theo horizon.** Ở 1 h, XGBoost vẫn tốt nhất. Từ 3 h, GRU/LSTM bắt kịp. Ở 6 h và 24 h, GRU tốt hơn XGBoost và khoảng tin cậy không chứa 0. Đây là kết quả đúng như kỳ vọng và nên được trình bày làm điểm chính của mục 3.3.
2. Kỹ năng so với Persistence đạt **cao nhất ở 6 h** (GRU −30% RMSE). Ở 24 h kỹ năng giảm vì Persistence 24 h (= cùng giờ hôm qua) lại có ích nhờ chu kỳ ngày. Ở 24 h, Persistence và Seasonal naive trùng nhau, đúng như định nghĩa.
3. **Ở 24 h, R² chỉ 0,44.** Khi không có dự báo thời tiết, việc dự báo trước một ngày còn rất khó.
4. Hệ quả cho bộ điều khiển: horizon 1 h dùng XGBoost (đang chạy trong `server/controller.py`). Nếu muốn **chạy quạt trước khi ô nhiễm lên** (ví dụ trước 3–6 h), nên dùng GRU, chấp nhận phải có PyTorch trên server.

## 4. Hạn chế và bước tiếp theo

- Thời tiết chỉ đến giờ t. Thêm **dự báo thời tiết** (Open-Meteo có dự báo; với số liệu lịch sử thì cần dữ liệu dự báo lưu trữ, không phải tái phân tích, để tránh dùng thông tin tương lai) có thể cải thiện horizon 6–24 h.
- Không dò siêu tham số. Một trạm. Tập kiểm định rơi vào giai đoạn thiếu dữ liệu (2022).
- Horizon 15/30 phút cần dữ liệu thiết bị lấy mẫu dày (log 1 Hz của nút, bài T6 và sau khi lắp cột).
