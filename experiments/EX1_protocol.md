# EX1 – Kiểm thử AI tại nút trong buồng kín (quy trình đã chốt 21/12/2026)

Thay cho phần "kỳ vọng" của `EX1.md`; viết lại theo đúng những gì firmware đang chạy.

## 1. AI trên nút làm gì (và không làm gì)

| Lớp | Đầu vào | Việc | Ghi chú |
|---|---|---|---|
| Bảng hybrid | PM2.5 hiệu chỉnh tức thời (thô × 0,30) | bậc 0/40/60/80/95 % theo ngưỡng 25/50/80/150, trễ ±3 | không phải AI |
| Cây chưng cất (`edge_tree.h`) | pm, ΔPM 1 h, RH, T, giờ, mức | chỉ xác nhận bật lại quanh 25 | ΔPM 1 h = 0 trong 1 giờ đầu sau khởi động |
| **Lớp du (`du_tree.h`, mới 21/12)** | pm (EMA 30 s), ΔPM 5′, ΔPM 15′, khoảng cách tới ngưỡng kế | dự báo số bậc sẽ tăng trong 15′; quạt = max(hybrid, bậc dự báo), giữ 60 s | chỉ được **nâng** |

Cây du học từ số liệu 5 phút trạm Nhân Chính (`analysis/g10_du_bao_bac.py`, kết quả `g10_du_bao_bac_results.json`).
Tập kiểm tra 1 682 mẫu, 89 lần bậc tăng: cây bắt sớm 36 lần (40 %), nâng thừa 2,8 % thời gian. Ngoại suy tuyến tính bắt 30 lần, nâng thừa 3,0 %.
Persistence không bắt được lần nào. Điện năng tương đối: 7,17 % so với 6,59 %.

**Giới hạn cần ghi vào quyển.** Số liệu trạm không có xung > 113 µg/m³ và ΔPM 5′ lớn nhất là 76. Vì vậy cây chủ yếu học được một việc: bật 40 % sớm khi PM khoảng 22 và đang tăng.
Cây **không** đẩy quạt lên 95 % trước đỉnh xung. Trong buồng, lợi ích chỉ có thể nằm ở pha khởi đầu.
Các câu trong `EX1.md` như "AI phát hiện đạo hàm vọt lên … đẩy quạt 100 %" và "đỉnh thấp hơn rõ rệt" **không được** đưa vào quyển nếu số đo không cho thấy.

## 2. Giả thuyết kiểm thử

- H1 (phần A, `inj`): khi PM tăng dần, du on bật quạt trước lúc PM chạm 25, còn du off chỉ bật sau mốc đó.
- H2 (phần B, buồng): du on có AUC trên 25 và đỉnh PM không cao hơn du off, số lần đổi mức không nhiều hơn, điện năng tăng không quá vài điểm %.
- Với 3 lượt (n = 2 on, 1 off), kết quả là **minh họa cơ chế**, không có kết luận thống kê.

## 3. Phần A – phát lại tại bàn (đã chạy 21/12)

```bash
eval ".venv/bin/python server/log_serial.py /dev/ttyACM0 3395 $(.venv/bin/python experiments/ex1_seq.py a)"
```

Phân tích: `.venv/bin/python analysis/ex1_analyze.py data/node_<log>.csv --plot`.

## 4. Phần B – buồng kín (1 giờ người vận hành + 16 phút làm nóng)

**Bố trí.**
- Cả cột (quạt, màng lọc, hai PMS5003) đặt trong buồng; cửa hút và cửa xả cùng nằm trong buồng, tạo thành vòng kín.
- Nguồn 24 V cắm riêng.
- Nút nối USB với máy tính.
- Đặt nguồn bụi cách cửa hút cố định, ví dụ 30 cm, giữ nguyên vị trí cả 3 lượt.

**Liều bụi (theo PM đã hiệu chỉnh).**
- Mục tiêu đỉnh **thô 400–500 µg/m³** trên PMS cửa hút, tương ứng 120–150 sau hiệu chỉnh. Không vượt khoảng 500 thô vì PMS5003 kém tin cậy ở vùng đó.
- Ba lượt dùng **cùng một công thức**: cùng thiết bị, cùng số giây bơm (ví dụ máy khói 8 s, hoặc túi khói nhang bóp hết), cùng vị trí.
- Ghi công thức này vào phiếu.

**Kiểm tra trước khi chạy.**
- PMS cửa hút có số; DHT11 có số; lệnh `rtc` báo ok.
- Buồng ở nền ≤ 15 µg/m³ hiệu chỉnh (≤ 50 thô).
- Không chạy `bench.sh bridge` hay `log_serial` nào khác cùng lúc.

**Lệnh chạy** (khởi động trước giờ buồng 16 phút; mở cổng có thể reset nút nên phải làm nóng sau khi mở):

```bash
eval ".venv/bin/python server/log_serial.py /dev/ttyACM0 4565 $(.venv/bin/python experiments/ex1_seq.py b)"
```

Bấm đồng hồ bấm giờ đúng lúc lệnh bắt đầu.

| Đồng hồ | Lượt | Lệnh tự gửi | Người vận hành |
|---|---|---|---|
| 0:00–16:00 | làm nóng | `t`, `m auto`, `ctl hybrid` | buồng đóng kín, để yên |
| 16:00 | B1 du on | `du on`, `mark B1_duon_batdau` | — |
| 18:00 | | `mark B1_duon_bom` | **bơm khói theo công thức** |
| 28:00 | | `mark B1_duon_ket`, `p 95` | mở nắp, thông gió |
| 34:30 | | — | đóng nắp |
| 35:00 | | `m auto` | — |
| 36:00 | B2 du off | `du off`, `mark B2_duoff_batdau` | — |
| 38:00 | | `mark B2_duoff_bom` | **bơm khói** |
| 48:00 | | `mark B2_duoff_ket`, `p 95` | mở nắp, thông gió |
| 54:30 / 55:00 | | `m auto` | đóng nắp |
| 56:00 | B3 du on | `du on`, `mark B3_duon_batdau` | — |
| 58:00 | | `mark B3_duon_bom` | **bơm khói** |
| 68:00 | | `mark B3_duon_ket`, `p 95` | mở nắp, thông gió; log dừng ở 76:05 |

Nếu bơm lệch mốc quá 5 s, ghi giờ thật vào phiếu.
Nếu buồng chưa về nền trước lượt sau, ghi lại; không kéo dài thời gian vì lịch đã cố định.

**Chỉ số** (từ `analysis/ex1_analyze.py`):
- đỉnh PM và AUC trên 25 (µg/m³·phút);
- thời gian về < 25 sau đỉnh;
- trễ từ mốc bơm tới quạt ≥ 40 % và tới mức cao nhất;
- trễ từ mốc bơm tới đỉnh PM;
- quạt bật sớm hay trễ so với lúc PM chạm 25;
- số lần đổi mức; số giây do lớp du nâng;
- điện năng tương đối (rpm/1980)³, ghi `[GIẢ ĐỊNH]` vì chưa có INA.

## 5. An toàn và sai số

- Khói nhang sinh CO: thông gió ra ngoài phòng, không đứng sát buồng khi mở nắp, để lửa xa màng lọc và dây điện.
- Liều không lặp lại hoàn toàn. Lượt du off nằm giữa hai lượt du on (thứ tự A-B-A) để phát hiện trôi.
- Lịch sử 15 phút của lớp du có chứa pha thông gió (ΔPM âm) của lượt trước. Cả ba lượt đều như vậy nên vẫn công bằng, nhưng phải nêu trong quyển.
- Hệ số 0,30 lấy từ bụi đô thị, không đúng cho khói nhang. Ở đây nó chỉ là thang để đối chiếu với ngưỡng, không phải nồng độ thật.
