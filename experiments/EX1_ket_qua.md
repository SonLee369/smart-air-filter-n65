# EX1 – Kết quả thử AI tại nút bằng nhang trong phòng (21/12/2026, 02:51–04:06)

**Bố trí.**
- Phòng dưới 10 m³, đóng kín.
- KB1 rút gọn: thắp 3 nén nhang ở phút 1, 3, 5, đặt cách cửa hút khoảng 50 cm; dập ở phút 7; đo đến phút 10; sau đó thông gió 5 phút (quạt 95 %).
- Nút ở chế độ `ctl hybrid`. Mỗi lượt bắt đầu bằng `du reset`.
- Thứ tự lượt: du on → du off → du on.
- PM trong bảng là PM2.5 đã hiệu chỉnh (thô × 0,30).
- Log: `data/node_20261221_0251.csv`, `…_0320.csv`, `…_0351.csv`.
- Chỉ số: `analysis/ex1_phong_results.json`. Hình: `analysis/figs/ex1_phong_R1_R3.png`.
- Lịch lệnh: `experiments/ex1_seq.py r <k> <on|off>`. Phân tích: `analysis/ex1_analyze.py`.

| | R1 du on | R2 du off | R3 du on |
|---|---|---|---|
| Nền (µg/m³) | 9,3 | 16,2 | 16,4 |
| Đỉnh hiệu chỉnh / thô | 261 / 870 | 305 / 1 017 | 218 / 726 |
| Số giây thô ≥ 500 (≥ 1 000) | 86 (0) | 280 (5) | 91 (0) |
| AUC trên 25 (µg/m³·phút) | 705 | 1 020 | 648 |
| Nén 1 → quạt ≥ 40 % (s) | 28 | 47 | 0 (quạt đã bật lúc đặt nén) |
| Số lần đổi mức | 11 | 11 | 9 |
| Thời gian du nâng quạt (s) | 122 | 0 | 163 |
| Điện năng tương đối (rpm/1980)³ `[GIẢ ĐỊNH]` | 49,6 % | 59,3 % | 49,1 % |

## Nhận xét

1. **Du không bật quạt trước bảng hybrid khi bụi vọt lên.** Khói nhang đặt cách 50 cm làm PM tăng theo từng đợt chỉ vài giây. Bảng hybrid đọc PM mỗi giây nên đổi mức trước; du dùng EMA 30 s nên luôn đến sau.
2. **Việc du thực sự làm được.**
   - Giữ mức quạt khi PM tụt tạm thời: giữ 60 % thay vì 40 % (R1), giữ 95 % thay vì 80 % sau khi dập nhang (R1, R3).
   - R3: khi PM nhích dần quanh 22–25 (d5 ≈ 5), du giữ quạt 40 % trong lúc hybrid định tắt. Đây là trường hợp duy nhất du đón trước xu hướng tăng.
3. **AUC và điện năng thấp hơn ở hai lượt du on, nhưng KHÔNG quy được cho du.**
   - Liều nhang không đều. R2 có khói dày hơn hẳn: 280 s số thô ≥ 500 và chạm trần đo của PMS5003. Ở R2 quạt chạy 95 % suốt khoảng phút 4–9 mà PM vẫn cao.
   - Du chỉ nâng quạt thêm một bậc trong 2–3 phút, không thể giải thích mức giảm AUC khoảng 35 %.
   - Điện năng R2 cao hơn chỉ vì liều R2 cao hơn.
4. **Liều quá cao so với phòng dưới 10 m³.** Đỉnh 726–1 017 số thô vượt dải tin cậy của PMS5003 (khoảng 500). Hệ số 0,30 lại lấy từ bụi đô thị, nên giá trị "hiệu chỉnh" của khói nhang chỉ là thang để so với ngưỡng, không phải nồng độ thật.

## Có thể ghi vào quyển

- Lớp du chạy đúng trên phần cứng: suy luận khoảng 6–26 µs, cây 65 nút; lớp du chỉ nâng quạt và không gây thêm lần đổi mức nào.
- Trong thử nghiệm nhang, lớp du có tác dụng giữ mức quạt. Không thể hiện được lợi ích đón trước đỉnh, vì đường bụi của nhang tăng nhanh hơn thang thời gian mà lớp du học được (5–15 phút).
- Không đủ cơ sở để nói du làm giảm phơi nhiễm hay điện năng (n = 2 so với 1, liều không đều).

## Nếu đo lại

- Đặt nhang xa cửa hút 1,5–2 m và chỉ dùng 1–2 nén, để khói trộn đều và PM tăng dần trong nhiều phút.
- Giữ số thô < 500.
- Nghỉ đủ để buồng về nền ≤ 12 trước mỗi lượt.
- Chạy ≥ 2 lượt mỗi bên theo thứ tự on-off-off-on.
