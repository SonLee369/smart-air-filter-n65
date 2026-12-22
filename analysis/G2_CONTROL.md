# G2 – Mô phỏng bộ điều khiển quạt trên dữ liệu lịch sử (nháp cho mục 3.4)

Tái tạo: `.venv/bin/python analysis/g2_control_sim.py` → `analysis/g2_control_results.json`, `analysis/figs/g2_3_control_sim.png`, `analysis/figs/g2_3_control_example.png`. Mọi số dưới đây lấy từ file JSON đó.

## 1. Mô hình mô phỏng

- **Dữ liệu:** tập kiểm tra của D3, PM2.5 theo giờ tại Đại sứ quán Hoa Kỳ – Hà Nội, 24/09/2023 → 09/04/2025, 6 582 giờ. PM2.5 trung bình 49,7 µg/m³; **37,8%** số giờ ≥ 50 µg/m³ (mức "Kém").
- **Thời điểm:** quyết định ở giờ t (chỉ dùng thông tin đến t) áp dụng cho giờ t+1; hiệu quả được tính theo PM2.5 đo thật ở t+1.
- **Quạt (đo thật):** lệnh % → duty = % × 0,95 → RPM theo đường cong đo trên bàn ngày 03/12/2026 (23% → 574, 47% → 1 076, 71% → 1 579, 90% → 1 629 rpm).
- **Năng lượng (giả định):** công suất ∝ RPM³ (định luật đồng dạng quạt). Báo theo **% của chế độ luôn chạy tối đa** vì chưa đo công suất `[CHÈN KẾT QUẢ T3]`.
- **Không khí quanh cột (giả định):** PM2.5 cục bộ = PM2.5 môi trường × (1 − η × RPM/RPM_max), với **η = 0,5 `[GIẢ ĐỊNH]`**. η chỉ đo được sau khi lắp cột và có màng lọc. Chỉ nên đọc kết quả như **so sánh tương đối giữa các bộ điều khiển**, không phải hiệu quả thật của cột.

**Các bộ điều khiển:**

| Bộ điều khiển | Quy tắc |
|---|---|
| Cố định 40% | Luôn 40% |
| Luôn tối đa | Luôn 100% (duty 95%) |
| Theo ngưỡng | Giống chế độ tự động của nút (`include/control.h`): mức của PM2.5(t) theo ngưỡng 25/50/80/150, trễ ±3 µg/m³ → 20/40/60/80/95% |
| Dự báo | Giống `server/controller.py`: mức của max(PM2.5(t), dự báo XGBoost cho t+1), cùng bảng và trễ |
| Mờ (Sugeno bậc 0) | Đầu vào: PM2.5(t) (4 tập Thấp/TB/Cao/Rất cao) và xu hướng = dự báo − PM2.5(t) (Giảm/Ổn/Tăng, ±15 µg/m³). 12 luật, đầu ra liên tục 15–95%. **Chưa tinh chỉnh** |
| Lý tưởng | Mức của PM2.5(t+1) thật: biết trước tương lai, là chặn trên, không thực hiện được |

## 2. Kết quả (η = 0,5)

| Bộ điều khiển | Năng lượng (% tối đa) | PM2.5 cục bộ TB | % giờ cục bộ ≥ 50 | Giờ ô nhiễm: thiếu TB (điểm %) | Giờ ô nhiễm thiếu > 10 điểm | Đổi mức/ngày |
|---|---|---|---|---|---|---|
| Cố định 40% | 16,2 | 36,18 | 22,0 | 29,0 | 100,0% | 0 |
| Luôn tối đa | 100,0 | 24,86 | 8,8 | 0,0 | 0,0% | 0 |
| Theo ngưỡng (nút) | 32,1 | 31,72 | 11,7 | 4,9 | 23,1% | 4,4 |
| **Dự báo (server)** | 32,9 | 31,54 | **11,4** | **4,3** | **20,8%** | 4,4 |
| Mờ (dự báo) | 27,0 | 32,43 | 13,2 | 9,5 | 41,8% | 8,2 |
| Lý tưởng | 32,2 | 31,39 | 9,3 | 0 | 0% | 6,2 |

"Thiếu" = mức cần cho giờ t+1 (theo bảng ngưỡng) trừ lệnh quạt, chỉ tính các giờ PM2.5 ≥ 50. Dung sai 10 điểm để không phạt bộ mờ vì đầu ra liên tục.

**Dự báo so với Theo ngưỡng** (khoảng tin cậy 95%, bootstrap theo khối 1 ngày, dương = dự báo tốt hơn):
- Giờ ô nhiễm bị thiếu > 10 điểm: giảm **1,73–3,03** điểm %.
- Giờ PM2.5 cục bộ ≥ 50: giảm **0,17–0,42** điểm %.
- Năng lượng: **tốn thêm 0,61–0,95** điểm %.

**Độ nhạy theo η** (% giờ cục bộ ≥ 50 cho Theo ngưỡng / Dự báo / Mờ / Lý tưởng):
- η = 0,3: 24,1 / 23,9 / 24,9 / 23,9
- η = 0,5: 11,7 / 11,4 / 13,2 / 9,3
- η = 0,7: 1,7 / 1,5 / 2,0 / 0,8

Thứ tự các bộ điều khiển giữ nguyên với cả ba giá trị η.

## 3. Nhận xét

1. **Điều khiển theo mức PM2.5 rất đáng giá so với chạy cố định.** "Theo ngưỡng" và "Dự báo" dùng khoảng **1/3 năng lượng** của chế độ luôn tối đa nhưng chỉ có thêm khoảng 3 điểm % giờ ô nhiễm cục bộ (11,4 so với 8,8%). So với cố định 40%, chúng giảm gần một nửa số giờ ô nhiễm (11,4 so với 22,0%).
2. **Dự báo 1 h chỉ cải thiện nhỏ so với theo ngưỡng**, nhưng cải thiện có ý nghĩa thống kê: ít phản ứng chậm hơn khi ô nhiễm tăng, đổi lại tốn thêm chưa tới 1% năng lượng. Khoảng cách với "lý tưởng" (11,4 so với 9,3%) cho thấy còn chỗ cải thiện nếu dự báo tốt hơn, ví dụ dùng GRU ở horizon dài hơn (`G2_HORIZONS.md`).
3. **Bộ mờ chưa tinh chỉnh** cho kết quả tiết kiệm năng lượng hơn (27%) nhưng phơi nhiễm cao hơn và đổi mức nhiều gấp đôi (8,2 lần/ngày). Nếu giữ trong đồ án, cần tinh chỉnh bảng đầu ra (ví dụ tối ưu trên tập kiểm định, không dùng tập kiểm tra) và thêm bộ lọc chống đổi mức liên tục.
4. Bộ chạy thật hiện tại (nút: theo ngưỡng; server: dự báo) là lựa chọn hợp lý theo mô phỏng này.

## 4. Hạn chế

- η và công suất là **giả định**; thứ tự các bộ điều khiển ổn định với η, nhưng các con số tuyệt đối thì không. Cần đo η thật (PM2.5 trước và sau lọc khi cột đã lắp) và công suất (T3).
- Mô hình bỏ qua động học của không khí quanh cột (lan truyền, gió), chỉ là hệ số giảm tức thời.
- Dữ liệu là của trạm Đại sứ quán, không phải tại vị trí đặt cột; quyết định theo giờ (nút thật quyết định mỗi giây với trung bình trượt 5 phút).
