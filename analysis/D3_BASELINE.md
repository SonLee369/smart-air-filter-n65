# D3 – Baseline dự báo PM2.5 horizon 1 h (nháp cho mục 3.3.1)

Tái tạo: `.venv/bin/python analysis/d3_baseline.py` (hạt giống cố định 42, chạy khoảng 5 s) → `analysis/d3_results.json`, `analysis/figs/d3_*.png`. Mọi số dưới đây lấy từ file JSON đó. Dữ liệu và EDA: `data/raw/README.md`, `analysis/D2_EDA.md`.

## 1. Bài toán và cách làm

- **Bài toán:** tại giờ t, dự báo PM2.5 trung bình 1 giờ của giờ t+1 tại trạm Đại sứ quán Hoa Kỳ – Hà Nội.
- **Nhân quả:** mọi đặc trưng chỉ dùng thông tin đến hết giờ t. Lỗ dữ liệu được điền tiến (giá trị gần nhất trước đó) tối đa 3 giờ; không nội suy hai phía vì sẽ dùng giá trị tương lai. Mục tiêu luôn là giá trị đo thật.
- **Thời tiết:** dùng giá trị tái phân tích tại giờ t (không dùng giờ t+1) để mô phỏng đúng lúc vận hành, khi chưa có dự báo thời tiết.
- **20 đặc trưng:** PM2.5 tại t, t−1, t−2, t−23 (cùng giờ hôm trước so với t+1); trung bình 6 giờ; chênh lệch PM(t) − PM(t−1); giờ và tháng của t+1 mã hóa sin/cos; nhiệt độ, độ ẩm, điểm sương, áp suất, tốc độ gió, hướng gió (sin/cos), mây, độ cao lớp biên, mưa tích lũy 3 giờ.
- **Chia tập theo thời gian, 70/15/15 theo số mẫu đủ đặc trưng:**

| Tập | Khoảng thời gian | Số mẫu |
|---|---|---|
| Huấn luyện | 10/11/2016 → 30/12/2021 | 30 714 |
| Kiểm định | 30/12/2021 → 24/09/2023 | 6 582 |
| Kiểm tra | 24/09/2023 → 09/04/2025 | 6 582 |

  Ranh giới lệch so với đề xuất ở D2 vì giờ nào thiếu đặc trưng lag (nhất là lag 23 h) đều bị loại. Tập kiểm tra vẫn chứa hai mùa khô: 2023–2024 và 2024–2025.
- **Baseline:**
  - *Persistence:* ŷ(t+1) = PM2.5(t).
  - *Seasonal naive 24 h:* ŷ(t+1) = PM2.5(t+1−24 h).
  - *XGBoost:* tối đa 3 000 cây, tốc độ học 0,03, độ sâu 6, subsample 0,8, colsample 0,8, dừng sớm sau 100 vòng theo RMSE trên tập kiểm định. Không dò siêu tham số.
- **Chọn thang mục tiêu trên tập kiểm định**, không nhìn tập kiểm tra: thang gốc RMSE 12,33; thang `log(1+x)` RMSE 12,32 → chọn log (gần như ngang nhau). Mô hình dừng ở vòng 180.

## 2. Kết quả trên tập kiểm tra (6 582 giờ)

| Mô hình | MAE (µg/m³) | RMSE (µg/m³) | R² |
|---|---|---|---|
| Persistence | 8,90 | 15,87 | 0,777 |
| Seasonal naive 24 h | 21,42 | 31,32 | 0,131 |
| **XGBoost** | **8,21** | **14,05** | **0,825** |

- XGBoost giảm RMSE **11,5%** so với Persistence.
- MAE giảm 0,69 µg/m³. Khoảng tin cậy 95% của mức giảm MAE là **0,52–0,87 µg/m³**, ước bằng bootstrap theo khối 1 ngày (2 000 lần). Khoảng này không chứa 0, nên mức cải thiện tuy nhỏ nhưng ổn định.
- Seasonal naive 24 h kém xa: chu kỳ ngày có thật (D2) nhưng yếu hơn nhiều so với quán tính giờ trước.

**Theo mùa (tập kiểm tra):**

| Mùa | n | Persistence MAE / RMSE | XGBoost MAE / RMSE | XGBoost R² |
|---|---|---|---|---|
| Khô (T11–T3) | 3 538 | 9,49 / 17,48 | 8,72 / 15,31 | 0,829 |
| Mưa (T5–T9) | 1 455 | 5,96 / 9,47 | 5,57 / 8,62 | 0,683 |
| Chuyển mùa (T4, T10) | 1 589 | 10,29 / 16,74 | 9,49 / 15,09 | 0,739 |

- Sai số tuyệt đối lớn nhất vào mùa khô (nồng độ cao), nhưng R² mùa mưa thấp hơn vì phương sai nồng độ nhỏ.
- XGBoost tốt hơn Persistence ở cả ba nhóm mùa.

## 3. Mức quan trọng của đặc trưng (Hình d3_1, theo gain)

PM2.5(t) 0,562 · PM2.5(t−1) 0,291 · chênh lệch PM(t) − PM(t−1) 0,031 · trung bình 6 h 0,025 · PM2.5(t−23) 0,008 · độ cao lớp biên 0,007 · … · mọi biến thời tiết đều ≤ 0,007.

Gần 91% gain nằm ở 4 đặc trưng tự hồi quy. Ở horizon 1 h, thời tiết quan sát đóng góp rất ít, phù hợp với ACF trễ 1 h = 0,915 ở D2.

## 4. Nhận xét và hệ quả cho G2

1. **Horizon 1 h gần như là bài toán quán tính.** Baseline Persistence đã đạt R² 0,777. Mọi mô hình học sâu (LSTM/GRU) ở G2 phải báo cáo **cùng tập kiểm tra, cùng đặc trưng nhân quả** và so với cả Persistence lẫn XGBoost này. Nếu không vượt rõ 14,05 µg/m³ RMSE thì không nên kết luận là tốt hơn.
2. Đóng góp của thời tiết sẽ lớn hơn ở horizon dài hơn. Nên lặp lại bài này cho 3 h, 6 h, 24 h. Khi đó cần **dự báo thời tiết** chứ không phải số quan sát, nếu muốn công bằng với lúc vận hành.
3. Horizon 15/30 phút theo đề cương cần **dữ liệu thiết bị lấy mẫu 1 phút** (D1 chỉ có dữ liệu giờ). Dữ liệu này sẽ có sau khi chạy log dài (T6 và cột đã lắp).
4. Đề xuất đánh giá thêm ở G2: độ chính xác **mức VN_AQI** suy ra từ PM dự báo, bằng `server/vn_aqi.py`. Đây là thứ người dân thấy trên màn hình.

## 5. Hạn chế

- Một trạm duy nhất; số liệu AirNow chưa thẩm định; thời tiết là tái phân tích.
- Không dò siêu tham số XGBoost. Đây là baseline, không phải mô hình tối ưu.
- Tập kiểm định nằm trong giai đoạn thiếu nhiều dữ liệu (2022): việc chọn thang mục tiêu và dừng sớm dựa trên ít dữ liệu mùa khô hơn mong muốn.
