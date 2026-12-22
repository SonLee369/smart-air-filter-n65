# G2 – LSTM/GRU dự báo PM2.5 horizon 1 h (nháp cho mục 3.3.2)

Tái tạo: `.venv/bin/python analysis/g2_rnn.py` (CPU, khoảng 2 phút) → `analysis/g2_rnn_results.json`, `analysis/figs/g2_1_rnn_vs_baseline.png`. Mọi số dưới đây lấy từ file JSON đó.

## 1. Thiết lập

- **Cùng dữ liệu, cùng dòng, cùng ranh giới với D3** (script chạy lại `d3_baseline.py`):
  - Huấn luyện 30 714 mẫu (đến 30/12/2021).
  - Kiểm định 6 582 mẫu (đến 24/09/2023).
  - Kiểm tra 6 582 mẫu (24/09/2023 → 09/04/2025).
- **Đầu vào:** cửa sổ 24 giờ (t−23 … t). Mỗi bước có 16 kênh:
  - log(1+PM2.5) đã điền tiến tối đa 3 giờ, kèm cờ thiếu;
  - 10 biến thời tiết chuẩn hóa (chỉ dùng thống kê của tập huấn luyện);
  - giờ và tháng dạng sin/cos.

  Chỉ dùng thông tin đến giờ t.
- **Mục tiêu:** log(1+PM2.5(t+1)) − log(1+PM2.5(t)), tức mạng học phần chênh so với Persistence.
- **Mạng:** 1 lớp LSTM hoặc GRU 64 đơn vị → dropout 0,1 → 32 → 1. Adam 1e-3, lô 256, cắt gradient 1,0, dừng sớm theo RMSE kiểm định (kiên nhẫn 6, tối đa 60 vòng). Không dò siêu tham số.
- **3 hạt giống mỗi mô hình**, báo trung bình ± độ lệch chuẩn. Dừng sớm ở vòng 11–17. Mỗi lần chạy mất 11–30 s trên CPU.

## 2. Kết quả trên tập kiểm tra (6 582 giờ)

| Mô hình | MAE (µg/m³) | RMSE (µg/m³) | R² |
|---|---|---|---|
| Persistence | 8,90 | 15,87 | 0,777 |
| **XGBoost (D3)** | **8,21** | **14,05** | **0,825** |
| LSTM | 8,26 ± 0,02 | 14,56 ± 0,09 | 0,812 ± 0,002 |
| GRU | 8,24 ± 0,01 | 14,49 ± 0,09 | 0,814 ± 0,002 |

- So với XGBoost, khoảng tin cậy 95% của mức giảm MAE (bootstrap theo khối 1 ngày, dương = RNN tốt hơn) là LSTM **[−0,16; 0,11]** và GRU **[−0,11; 0,14]** µg/m³. Cả hai khoảng đều chứa 0, nghĩa là **MAE không khác biệt có ý nghĩa**.
- **RMSE của RNN kém XGBoost khoảng 0,4–0,5 µg/m³** và ổn định qua 3 hạt giống, nên đây là chênh lệch thật, không phải do ngẫu nhiên.
- Trên tập kiểm định, ba mô hình gần như bằng nhau: RNN 12,28–12,36, XGBoost 12,32. Không có dấu hiệu RNN bị quá khớp hay học hỏng.

**Theo mùa (MAE / RMSE):**

| Mùa | n | Persistence | XGBoost | LSTM | GRU |
|---|---|---|---|---|---|
| Khô (T11–T3) | 3 538 | 9,49 / 17,48 | 8,72 / **15,31** | 8,70 / 16,02 | 8,68 / 15,97 |
| Mưa (T5–T9) | 1 455 | 5,96 / 9,47 | 5,57 / 8,62 | 5,64 / 8,76 | 5,56 / 8,68 |
| Chuyển mùa | 1 589 | 10,29 / 16,74 | 9,49 / 15,09 | 9,54 / 15,12 | 9,51 / 15,08 |

Chênh lệch RMSE nằm gần hết ở **mùa khô**: RNN bám các đỉnh lớn kém hơn XGBoost.

## 3. Nhận xét

1. **Ở horizon 1 h với dữ liệu giờ, LSTM/GRU không vượt XGBoost.** Kết quả này phù hợp với D2 và D3: PM2.5 giờ sau gần như do giờ trước quyết định (ACF trễ 1 h = 0,915), nên phần còn lại cho mô hình chuỗi học rất ít. Đồ án nên viết đúng như vậy, không nên chọn số liệu thuận lợi để nói rằng học sâu tốt hơn.
2. Lợi thế của mô hình chuỗi (nhớ diễn biến nhiều giờ) dễ thấy hơn ở **horizon dài**: 3, 6, 24 h. Bước tiếp theo nên chạy cả XGBoost và RNN cho các horizon này trên cùng tập kiểm tra.
3. Horizon 15/30 phút theo đề cương cần **dữ liệu thiết bị lấy mẫu dày** (log 1 Hz của nút). Dữ liệu Đại sứ quán chỉ có theo giờ.
4. Bộ điều khiển chạy thật (`server/controller.py`) vẫn dùng XGBoost: tốt nhất ở horizon 1 h, nhẹ, không cần PyTorch trên server.

## 4. Hạn chế

- Không dò siêu tham số cho cả RNN và XGBoost. Mức chênh 0,4–0,5 µg/m³ RMSE có thể đổi nếu dò.
- Một trạm, một horizon. Tập kiểm định nằm trong giai đoạn thiếu nhiều dữ liệu (2022).
- RNN dùng đầu vào khác XGBoost (chuỗi 24 h thay cho đặc trưng thủ công), nên đây là so sánh hai cách tiếp cận, không phải so sánh "cùng đặc trưng".
