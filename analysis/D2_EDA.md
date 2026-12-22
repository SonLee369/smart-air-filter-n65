# D2 – Phân tích khám phá dữ liệu PM2.5 Hà Nội (nháp cho mục 3.2.2)

Dữ liệu: PM2.5 trung bình 1 giờ, trạm Đại sứ quán Hoa Kỳ – Hà Nội (OpenAQ 7441) và thời tiết theo giờ Open-Meteo cùng tọa độ (xem `data/raw/README.md`).
Tái tạo: `.venv/bin/python analysis/eda_d2.py` → hình trong `analysis/figs/`, mọi con số trong `analysis/d2_summary.json`. Mọi số dưới đây lấy từ file JSON đó.

## 1. Độ đầy đủ của dữ liệu (Hình d2_1, d2_2)

- Giai đoạn 10/11/2016 → 09/04/2025: **73 751 giờ**, trong đó **51 027 giờ hợp lệ**, thiếu **30,8%** (gồm 8 360 bản ghi −999 và các giờ không có bản ghi).
- Có 1 636 đoạn thiếu. **84,4% đoạn thiếu dài ≤ 3 giờ** (lỗ ngắn, có thể nội suy), nhưng có 57 đoạn dài hơn 24 giờ. Đoạn dài nhất **3 216 giờ (≈ 134 ngày) bắt đầu 19/01/2021**.
- Độ phủ theo năm: 2016: 92,1% · 2017: 79,1% · 2018: 74,2% · 2019: 58,5% · 2020: 92,9% · 2021: 56,7% · **2022: 35,2%** · 2023: 64,5% · 2024: 82,2% · 2025: 95,4%.
- Năm 2022 gần như không dùng được cho đánh giá: tháng 4, 7, 8 không có dữ liệu.

## 2. Phân bố (Hình d2_3)

| min | P5 | P25 | trung vị | trung bình | P75 | P95 | P99 | max | độ lệch chuẩn |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 11,0 | 23,0 | 35,9 | 45,1 | 56,0 | 114,0 | 168,0 | 555 | 33,9 |

- Phân bố lệch phải mạnh (hệ số lệch 2,1); sau biến đổi `log(1 + x)` gần đối xứng → nên huấn luyện trên log hoặc dùng hàm mất mát chịu được đuôi dài.
- Theo ngưỡng nồng độ của Bảng 2 QĐ 1459 (áp trực tiếp lên giá trị 1 giờ, chỉ để mô tả, không phải AQI NowCast): 0–25: 28,5% · 25–50: 40,8% · 50–80: 17,9% · 80–150: 11,1% · 150–250: 1,7% · 250–350: 0,1%.
- Theo trung bình ngày (chỉ tính 2 075 ngày có ≥ 18 giờ dữ liệu): **31,0% số ngày vượt 50 µg/m³** (giới hạn 24 h của QCVN 05 `[CẦN KIỂM CHỨNG giá trị trong QCVN 05:2023/BTNMT]`); 96,0% số ngày vượt 15 µg/m³ (khuyến nghị 24 h của WHO 2021).
- Có 42 giờ bằng 0 và 97 lần nhảy > 100 µg/m³ giữa hai giờ liền kề: cần xem lại trước khi huấn luyện (có thể là gai nhiễu của máy đo).

## 3. Chu kỳ (Hình d2_4)

- **Chu kỳ năm rõ nhất.** Trung vị theo tháng: T1 53,9 · T2 41,0 · T3 39,0 · T4 38,0 · T5 29,0 · T6 25,0 · **T7 21,8** · T8 24,0 · T9 29,0 · T10 35,0 · T11 46,0 · **T12 55,0** µg/m³. Mùa đông cao gấp khoảng 2,5 lần mùa hè.
- **Chu kỳ ngày:** cả mùa khô và mùa mưa đều thấp nhất lúc **15 h** và cao nhất lúc **20 h** (mùa khô 41 → 54; mùa mưa 22 → 30 µg/m³), phù hợp với lớp biên dày lên buổi chiều và giao thông cộng lớp biên thấp buổi tối.
- **Chu kỳ tuần gần như không có:** trung vị theo thứ 35,0–36,9 µg/m³. Biến "thứ trong tuần" có thể đóng góp ít cho mô hình.

## 4. Tự tương quan (Hình d2_5)

| Trễ (giờ) | 1 | 2 | 3 | 6 | 12 | 24 | 48 | 168 |
|---|---|---|---|---|---|---|---|---|
| ACF | 0,915 | 0,842 | 0,783 | 0,656 | 0,557 | 0,563 | 0,406 | 0,196 |

- ACF trễ 1 giờ = 0,915 → **Persistence sẽ là baseline mạnh ở horizon 1 h**; mô hình mới phải vượt được nó mới có ý nghĩa.
- ACF trễ 24 h (0,563) nhỉnh hơn trễ 12 h (0,557) và có đỉnh phụ quanh 24 h, 48 h → có thành phần chu kỳ ngày.
- PACF chỉ có một cột lớn ở trễ 1, sau đó nhỏ, với một nhóm nhỏ quanh trễ 19–23 → đặc trưng lag 1–3 h và lag 24 h là quan trọng nhất; lag 4–23 h mang ít thông tin bổ sung.

## 5. Quan hệ với thời tiết (Hình d2_6, d2_7)

Tương quan hạng Spearman với PM2.5 cùng giờ (51 027 giờ):

| Áp suất | Độ ẩm | Mây | Độ cao lớp biên | Mưa | Gió | Nhiệt độ | Điểm sương |
|---|---|---|---|---|---|---|---|
| +0,39 | −0,12 | −0,23 | −0,24 | −0,27 | −0,29 | −0,32 | −0,37 |

- Mọi tương quan đều ở mức yếu đến trung bình. Áp suất cao, nhiệt độ và điểm sương thấp **đều là dấu hiệu của mùa đông**, nên các tương quan này phần lớn phản ánh chu kỳ mùa chứ chưa chắc là quan hệ nhân quả. Khi viết cần nói rõ điều này.
- **Gió:** PM2.5 trung vị giảm từ khoảng 50 µg/m³ khi gió lặng xuống khoảng 30 µg/m³ khi gió trên 10 km/h.
- **Lớp biên:** khi độ cao lớp biên dưới 100 m, trung vị khoảng 57 µg/m³; từ 300 m trở lên gần như không đổi quanh 30–34 µg/m³.
- **Mưa:** trung vị 39 µg/m³ khi không mưa trong 3 giờ trước, so với 25 µg/m³ khi mưa > 0,5 mm.
- **Hướng gió:** cao nhất khi gió thổi từ Tây Bắc (43) và Đông Bắc (40), thấp nhất khi gió Nam (32) µg/m³.

## 6. Hệ quả cho D3 (baseline horizon 1 h)

1. **Chia tập 70/15/15 theo số giờ hợp lệ**, không theo lịch, để tập kiểm tra không bị thiếu do lỗ năm 2022:
   - Huấn luyện: đến 24/12/2022 (35 719 giờ hợp lệ)
   - Kiểm định: 24/12/2022 → 20/03/2024 (7 655 giờ)
   - Kiểm tra: 20/03/2024 → 09/04/2025 (7 655 giờ), chứa trọn mùa khô 2024–2025.
2. **Đặc trưng ưu tiên:** lag 1, 2, 3, 24 h của PM2.5; giờ trong ngày và tháng (mã hóa sin/cos); gió, độ cao lớp biên, mưa tích lũy 3 h, điểm sương, áp suất. "Thứ trong tuần" có thể bỏ.
3. **Lỗ dữ liệu:** chỉ nội suy lỗ ≤ 3 giờ; mẫu nào cần lag rơi vào lỗ dài thì bỏ, không điền.
4. **Mục tiêu:** cân nhắc dự báo `log(1 + PM2.5)` rồi đổi ngược; báo cáo MAE/RMSE trên thang gốc.
5. **Đánh giá theo mùa:** báo cáo riêng mùa khô và mùa mưa, vì sai số tuyệt đối mùa khô sẽ lớn hơn nhiều.

## 7. Hạn chế cần ghi trong quyển

- Một trạm duy nhất, đặt tại khu Láng Hạ (nội đô). Không đại diện cho toàn Hà Nội.
- Số liệu AirNow là số liệu thời gian thực chưa thẩm định.
- Thời tiết là tái phân tích theo lưới (Open-Meteo), không phải trạm khí tượng tại chỗ.
- Thiếu 30,8% số giờ, phân bố không đều giữa các năm.
