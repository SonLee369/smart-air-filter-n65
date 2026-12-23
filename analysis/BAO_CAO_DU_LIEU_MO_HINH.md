# Dữ liệu, mô hình AI và ảnh hưởng của tham số

Rà soát ngày 23/12/2026 từ mã nguồn và các tệp kết quả có sẵn. Không huấn luyện lại mô hình, không sửa mã. Các phép tính bổ sung được ghi rõ là "tính lại 23/12"; mô phỏng hybrid ở mục 6.1 lấy từ `g11_hybrid_sim.py`.

Nhãn bằng chứng: **[ĐO]** đo trên phần cứng · **[DL]** đánh giá trên tập kiểm tra số liệu thật · **[MP]** mô phỏng, có giả định · **[CT]** suy từ công thức · **[LT]** theo lý thuyết, dự án chưa thử.

## 1. Kết luận chính

1. **Dự báo 1 giờ có ích nhưng mức cải thiện vừa phải.** XGBoost giảm RMSE 11,5 % so với Persistence (14,05 so với 15,87 µg/m³) [DL]. Khoảng 85 % độ quan trọng nằm ở PM2.5 của giờ hiện tại và giờ trước.
2. **Cây quyết định trên nút gần như là một ngưỡng.** Cây sâu 5 đúng 97,63 %, còn một ngưỡng PM2.5 ở 24,95 đúng 97,30 % [MP]. Phần AI thêm vào là 0,33 điểm.
3. **Tham số vật lý chi phối kết quả hơn siêu tham số AI.** Đường hiệu suất lọc η đưa mức tiết kiệm S_E từ 2 % lên 68,7 %. Đổi độ sâu cây từ 3 đến 10 chỉ làm độ đúng thay đổi khoảng 1 điểm.
4. **Chế độ đang chạy khác chế độ được đánh giá.** Mặc định hiện nay là `hybrid` với bảng 0/40/60/80/95 %. Con số S_E 17,1 % thuộc bộ tối ưu so với bảng 0/40/40/40/95 %, không áp dụng cho hybrid. Mô phỏng cho thấy hybrid tốn điện gấp 2,5 lần bảng đó; có đáng hay không tùy đường η nào đúng (mục 6.1).
5. **Hai lần đo η mâu thuẫn ở mức 95 %:** 0,37 (14/12) và 0,81 (16/12) [ĐO]. Cần đo lại trước khi bảo vệ kết luận "40 % là mức hiệu quả nhất".

## 2. Dữ liệu

### 2.1. Các bộ dữ liệu

| Bộ | Quy mô | Dùng cho | Hạn chế |
|---|---|---|---|
| PM2.5 giờ, Đại sứ quán Mỹ (OpenAQ 7441) | 11/2016–04/2025; 51 027 giờ hợp lệ; thiếu 30,8 %; lỗ dài nhất 3 216 giờ | Dự báo 1–24 giờ, mô phỏng điều khiển, nhãn cho cây trên nút | Số liệu chưa thẩm định; một trạm |
| Thời tiết giờ Open-Meteo | 73 752 giờ, không thiếu; 9 biến | Đặc trưng dự báo | Tái phân tích theo lưới, không phải đo tại chỗ |
| CAMS PM2.5 | Từ 04/08/2022 | Thử thêm đặc trưng nền | Giá trị tương lai có thể rò rỉ |
| Trạm Nhân Chính, 5 phút | Từ 06/11/2026; 10 901 giá trị lúc chạy dự báo 15/30 phút | Dự báo 15/30 phút, cây `du`, hiệu chuẩn k | Khoảng 40 ngày, một mùa, cao nhất 113 µg/m³ |
| Log của nút, 1 Hz và LoRa | Nhiều đợt từ 03/12 | η, RPM, hiệu chuẩn cảm biến | Không dùng huấn luyện mô hình nào |

PM2.5 ở trạm Đại sứ quán có trung vị 35,9, trung bình 45,1, cao nhất 555 µg/m³. Phân bố lệch phải (độ lệch 2,1) nên mã thử cả thang log. Tự tương quan 0,915 ở 1 giờ, 0,656 ở 6 giờ và 0,563 ở 24 giờ, vì thế Persistence rất khó vượt ở tầm gần.

### 2.2. Tiền xử lý và chia tập

- Giá trị âm (−999) coi là thiếu. Đặc trưng được điền tiến tối đa 3 giờ; mục tiêu luôn là số đo thật.
- Chia 70/15/15 theo thời gian, không xáo trộn:

| Tập | Số mẫu | Khoảng thời gian | Độ phủ giờ đo* |
|---|---|---|---|
| Huấn luyện | 30 714 | đến 30/12/2021 | 72,8 % |
| Kiểm định | 6 582 | đến 24/09/2023 | 47,8 % |
| Kiểm tra | 6 582 | đến 09/04/2025 | 81,2 % |

\* Tính lại 23/12: số giờ hợp lệ chia cho số giờ của khoảng.

Phân bố ba tập khá giống nhau (trung bình 44,7 / 44,7 / 46,5 µg/m³), nên kết quả kiểm tra không bị lợi do rơi vào giai đoạn sạch. Tập kiểm định lại thủng nhiều nhất, mà số cây của XGBoost, thang log/gốc và độ sâu cây đều chọn trên tập này.

### 2.3. Rò rỉ dữ liệu

Không thấy rò rỉ trong mô hình chính: đặc trưng chỉ dùng số liệu đến giờ t, chuẩn hóa RNN lấy thống kê tập huấn luyện. Có hai chỗ cần nêu khi trình bày:

- Biến thể CAMS(t+h) chỉ là biên trên lạc quan. Mã đã ghi chú điều này.
- Nhãn huấn luyện của cây trên nút lấy từ dự báo XGBoost trên chính tập huấn luyện của nó, nên mô hình "thầy" ở đó tốt hơn thực tế. Tập kiểm tra không bị ảnh hưởng.

## 3. Mô hình dự báo PM2.5

### 3.1. Cấu hình

| | XGBoost | LSTM / GRU |
|---|---|---|
| Đầu vào | 20 đặc trưng: PM trễ 0, 1, 2, 23 giờ; trung bình 6 giờ; ΔPM 1 giờ; giờ và tháng (sin/cos); thời tiết | Cửa sổ 24 giờ × 16 biến |
| Mục tiêu | log(1+PM) ở 1 giờ; thang gốc ở 3, 6, 24 giờ (chọn theo kiểm định) | Chênh lệch log so với giờ t |
| Kích thước | Sâu 6; tối đa 3 000 cây, thực dùng **181 cây** | 1 lớp 64 đơn vị, lớp 32, dropout 0,1 |
| Huấn luyện | Tốc độ học 0,03; mẫu 0,8; cột 0,8; min_child_weight 5; λ_L2 1 | Adam 1e-3; lô 256; cắt gradient 1,0; tối đa 60 vòng |
| Dừng sớm | 100 vòng | 6 vòng |
| Hạt giống | 42 | 0, 1, 2 |

### 3.2. Kết quả trên tập kiểm tra [DL]

RMSE (µg/m³); trong ngoặc là mức giảm so với Persistence. LSTM/GRU là trung bình dự báo của 3 lần chạy.

| Tầm dự báo | Persistence | XGBoost | LSTM | GRU |
|---|---|---|---|---|
| 1 giờ | 15,87 | **14,05** (11,5 %) | 14,48 (8,8 %) | 14,55 (8,3 %) |
| 3 giờ | 24,68 | 19,59 (20,6 %) | **19,35** (21,6 %) | 19,38 (21,5 %) |
| 6 giờ | 30,75 | 22,72 (26,1 %) | 21,74 (29,3 %) | **21,53** (30,0 %) |
| 24 giờ | 31,39 | 25,88 (17,6 %) | 25,54 (18,6 %) | **25,22** (19,7 %) |

Ở 1 giờ, XGBoost và GRU không khác nhau có ý nghĩa thống kê, kể cả sau khi quét 18 cấu hình LSTM/GRU: cấu hình được chọn (GRU, 64 đơn vị, cửa sổ 48 giờ) đạt 14,45, khoảng tin cậy 95 % của mức giảm RMSE so với XGBoost là −1,34 đến 0,29 (`g13_rnn_sweep.py`). Ở 6 và 24 giờ, GRU tốt hơn, khoảng tin cậy 95 % của mức giảm RMSE là 0,60–1,79 và 0,08–1,26.

**Lưu ý khi so XGBoost với GRU:** đầu vào không ngang nhau. GRU thấy đủ 24 giờ quá khứ; XGBoost chỉ có bốn độ trễ. `pm_lag23` là "cùng giờ hôm trước" khi dự báo 1 giờ, nhưng ở 6 giờ thì phải là trễ 18. Một phần lợi thế của GRU có thể đến từ chỗ này [LT].

Với số liệu 5 phút, XGBoost giảm RMSE 11,9 % (15 phút) và 8,1 % (30 phút), nhưng cả hai khoảng tin cậy đều chứa 0. Tập kiểm tra chỉ dài khoảng 6 ngày, chưa đủ để kết luận.

**Thử cải thiện (23/12, `g15_improve.py`).** Chọn bằng kiểm định cuốn chiếu 4 đoạn trên 85 % dữ liệu đầu; tập kiểm tra chỉ chấm sau khi chọn. RMSE trên tập kiểm tra [DL]:

| Tầm | XGBoost hiện tại | XGBoost cải tiến | GRU đã tinh chỉnh | Kết hợp (tỉ trọng XGBoost) | KTC 95 % mức giảm của Kết hợp |
|---|---|---|---|---|---|
| 1 giờ | 14,05 | 14,36 | 14,42 | 14,31 (0,45) | −1,08 đến 0,32 |
| 6 giờ | 22,72 | 21,72 | 21,52 | 21,23 (0,50) | 1,05 đến 1,94 |
| 24 giờ | 25,88 | 25,88 | 25,16 | 25,32 (0,70) | 0,32 đến 0,85 |

XGBoost cải tiến dùng thêm đủ 24 độ trễ, trung bình và độ lệch chuẩn 12/24 giờ, thay đổi 3 giờ của gió, áp suất, lớp biên; ở 1 giờ học mức thay đổi theo thang log, ở 6 và 24 giờ học thang gốc. Kiểm định cuốn chiếu chọn "Kết hợp" ở cả ba tầm. Ở 1 giờ, nó giảm RMSE từ 12,55 xuống 11,99 trên cuốn chiếu nhưng không giảm trên tập kiểm tra, nên mô hình đang chạy được giữ nguyên. Tham số GRU được chọn trên tập kiểm định, vốn trùng một phần với các đoạn cuốn chiếu, nên điểm cuốn chiếu của GRU hơi lạc quan.

### 3.3. Tham số ảnh hưởng thế nào

| Tham số | Bằng chứng trong dự án | Ý nghĩa |
|---|---|---|
| Tầm dự báo 1 → 24 giờ | RMSE XGBoost 14,05 → 25,88; R² 0,825 → 0,408 [DL] | Ảnh hưởng mạnh nhất trong nhóm này |
| Lượng dữ liệu 30 714 → 4 726 mẫu | RMSE 14,05 → 15,36 ở 1 giờ [DL] | Dữ liệu dài quan trọng. So sánh này có lẫn khác biệt về giai đoạn |
| Thêm CAMS(t) | RMSE 15,36 → 14,44 ở 1 giờ; không có lợi ở 24 giờ [DL] | Có ích khi ít dữ liệu; chưa hơn mô hình dùng đủ lịch sử |
| Thang log hay gốc | RMSE kiểm định 12,32 so với 12,33 [DL] | Gần như không khác |
| Hiệu chỉnh Duan (×1,0437) | Độ lệch −1,58 → +0,57; RMSE 14,05 → 14,01 [DL] | Sửa lỗi dự báo thấp, hầu như không đổi RMSE |
| Số đơn vị 32–128, cửa sổ 12–48 giờ của LSTM/GRU (1 giờ) | 18 cấu hình: RMSE kiểm định 12,25–12,36 [DL] | Ít nhạy; thêm đơn vị hay kéo dài cửa sổ gần như không giúp |
| LSTM hay GRU, hạt giống | Lệch chuẩn RMSE 0,04–0,10 ở 1–3 giờ; 0,20–0,47 ở 6–24 giờ [DL] | Ở 24 giờ, dao động hạt giống lớn hơn chênh lệch XGBoost–LSTM |
| Độ sâu 3–8, tốc độ học 0,01–0,1, min_child_weight 1–20 | 36 cấu hình: RMSE kiểm định 12,22–12,55; cấu hình đứng đầu (3; 0,03; 20) đạt 14,06 trên tập kiểm tra, cấu hình đang dùng 14,05 [DL] | Ít nhạy; cây nông hơn hơi tốt trên kiểm định (`g12_xgb_sweep.py`) |
| Tỉ lệ mẫu, tỉ lệ cột, L2 của XGBoost | **Chưa quét** | |
| Tốc độ học, số lớp, dropout của LSTM/GRU; thêm số đơn vị và cửa sổ ở 6 và 24 giờ | Quét từng bước (`g14_rnn_sweep2.py`). GRU tốt nhất so với GRU cũ trên tập kiểm tra: 1 giờ 14,42/14,46; 6 giờ 21,52/21,75; 24 giờ 25,16/25,55 [DL] | Có ích ở 6 và 24 giờ, không rõ ở 1 giờ; tham số tốt nhất khác nhau theo tầm |

## 4. Mô hình chọn mức quạt

### 4.1. Bộ tối ưu

Với mỗi mức p trong {0, 20, 40, 60, 80, 95} %, chọn mức có J nhỏ nhất:

J(p) = Ĉ·(1 − α·CADR(p)) + λ·E(p), trong đó CADR = η(p)·n/n_max và E = (n/n_max)³

| Tham số | Giá trị | Nguồn |
|---|---|---|
| λ | 2,488 | Chỉnh để tốn điện bằng bảng cũ 20/40/60/80/95 với màng lý tưởng |
| α | 0,05 | Mô hình hộp, **giả định** (chưa đo lưu lượng) |
| η ở 20/40/60/80/95 % | 0,654 / 0,707 / 0,427 / 0,355 / 0,372 | Bài E1 ngày 14/12, hai lần lặp |
| E ∝ n³ | | **Giả định**, chưa đo công suất |

Bộ tối ưu chuyển từ mức a lên mức b khi Ĉ > λ·ΔE / (α·ΔCADR). Chỉ tỉ số λ/α có tác dụng. Tính lại 23/12 [CT]:

| α | Ngưỡng 20 → 40 % (η E1) | Ngưỡng 40 → 95 % (η E1) | Ngưỡng 40 → 95 % (η 16/12) |
|---|---|---|---|
| 0,02 | 60,4 | 2 246 | 220 |
| **0,05** | **24,2** | **898** | **88** |
| 0,12 | 10,1 | 374 | 37 |

Ngưỡng 24,2 gần trùng mốc 25 µg/m³ của QĐ 1459 vì cách chọn λ và α, không phải vì mô hình tìm ra mốc đó. Cột cuối cho thấy: nếu số đo 16/12 đúng, bộ tối ưu sẽ muốn chạy 95 % từ khoảng 88 µg/m³ thay vì gần như không bao giờ. Phép tính này bỏ qua mức 60 và 80 % vì 16/12 không đo hai mức đó.

### 4.2. So sánh mô hình học theo bộ tối ưu [MP]

Đầu vào: PM2.5, ΔPM 1 giờ, độ ẩm, nhiệt độ, giờ, mức quạt hiện tại. Chạy vòng kín trên 6 582 giờ.

| Mô hình | Đúng mức | MAE (% dải) | Bộ nhớ ước tính |
|---|---|---|---|
| Luôn chọn 40 % | 79,00 % | 4,42 | 1 B |
| Một ngưỡng 24,95 µg/m³ | 97,30 % | 0,57 | 4 B |
| Hồi quy tuyến tính | 52,37 % | 10,03 | 28 B |
| Hồi quy logistic | 97,25 % | 0,58 | 132 B |
| **CART sâu 5 (trên nút)** | **97,63 %** | **0,50** | **610 B** |
| Random Forest (30 cây, sâu 8) | 97,36 % | 0,56 | 62,5 KB |
| MLP (16, 16) | 97,51 % | 0,53 | 1,8 KB |
| XGBoost (60 vòng, sâu 3) | 97,90 % | 0,44 | 23,5 KB |

CART là lựa chọn hợp lý cho ESP32-S3: suy luận 1,31 µs [ĐO], 610 B. XGBoost hơn 0,27 điểm nhưng tốn bộ nhớ gấp khoảng 38 lần. Bài toán dễ vì nhãn thực tế chỉ có hai mức (20 % chiếm 21 %, 40 % chiếm 79 %), nên không nên quảng bá con số 97,6 % mà thiếu hai dòng mốc đầu bảng.

Hồi quy tuyến tính đúng 90,78 % khi được cho sẵn mức quạt đúng, nhưng còn 52,37 % khi chạy vòng kín. Lỗi tích lũy qua đầu vào "mức hiện tại", vì vậy phải đánh giá vòng kín.

### 4.3. Tham số của cây

| Tham số | Kết quả | Ý nghĩa |
|---|---|---|
| Độ sâu 3 / 5 / 10 | Kiểm định 96,10 / 96,67 / 96,38 %; 15 / 61 / 359 nút [MP] | Sâu hơn 5 không có lợi |
| Dữ liệu huấn luyện (20 cây bootstrap) | Trùng cây đang nạp 98,4–99,6 % [MP] | Cây ổn định |
| Đặc trưng | PM2.5 chiếm 0,977; độ ẩm 0,000 | Có thể bỏ độ ẩm mà gần như không mất gì |
| Đường η dùng tạo nhãn | Lý tưởng: sâu 6, 113 nút, 92,24 %. E1: sâu 5, 61 nút, 97,63 % [MP] | Đổi η là đổi cả bài toán |
| `min_samples_leaf` = 20 | **Chưa quét** | Nhỏ hơn thì cây chi tiết hơn, dễ quá khớp [LT] |

## 5. Cây `du`: dự báo tăng bậc trong 15 phút

Cây sâu 6, 65 nút, học từ trạm Nhân Chính. Đầu vào: PM2.5, mức tăng 5 và 15 phút, khoảng cách tới ngưỡng kế tiếp (độ quan trọng 0,83). Đầu ra chỉ được nâng quạt, không được hạ.

| Trên tập kiểm tra [DL] | Bắt được / 89 lần tăng | Nâng thừa |
|---|---|---|
| Persistence | 0 | 0 |
| Ngoại suy tuyến tính | 30 (33,7 %) | 51 lần |
| Cây `du` | **36 (40,4 %)** | 47 lần |

Trong 83 lần nâng, 36 lần đúng (43 %). Cây hơn ngoại suy 6 lần và chưa có khoảng tin cậy.

- **Trọng số lớp tăng** 1 → 3 nâng F1 kiểm định từ 0,412 lên 0,563 ở độ sâu 6. Tăng tiếp lên 5 thì F1 còn 0,496.
- **Độ sâu** với trọng số 3 cho F1 từ 0,510 đến 0,563, thay đổi không đều. Mức chọn "sâu 6" vì vậy có thể chỉ do may rủi trên tập kiểm định nhỏ; 6 lại là biên của lưới quét.
- **Thử với nhang** 21/12 [ĐO]: `du` chạy đúng nhưng không bật quạt sớm hơn. Khói tăng trong vài giây, còn cây học ở thang 5–15 phút. Chưa đủ cơ sở nói nó giảm phơi nhiễm hay điện.

## 6. Tham số hệ thống

### 6.1. Chế độ hybrid

Trong `firmware/include/control.h` và `server/controller.py`, chế độ mặc định chọn mức trực tiếp từ PM2.5: dưới 25 tắt, rồi 40/60/80/95 % ở các ngưỡng 25/50/80/150. Vai trò còn lại của AI:

- **Cây chưng cất** chỉ quyết định có bật ngay hay chờ 3 giây khi PM2.5 ở 25–28 µg/m³. Tính lại 23/12: vùng này chiếm 6,1 % số giờ, và cây khác 40 % ở 10 % trong số đó, tức khoảng 0,6 % số giờ.
- **XGBoost** chỉ nâng được một bậc. Trong `data/controller.jsonl` chưa có lần nâng nào do dự báo.
- **Cây `du`** đang bật. Từ 23/12 nó chỉ nâng mức khi quạt đang chạy (đã build, chưa nạp vào nút).

**Mô phỏng theo giờ** [MP]: 6 582 giờ của tập kiểm tra, α 0,05, E ∝ n³. Mức giảm tính bằng µg/m³ trên nền 49,7.

| Bảng mức | Điện (% tối đa) | Giảm PM2.5, η E1 | Giảm PM2.5, η 16/12* | Đổi mức/ngày |
|---|---|---|---|---|
| Cũ 20/40/60/80/95 | 21,1 | 0,732 | 1,144 | 4,4 |
| V3 0/40/40/40/95 | **9,0** | **0,736** | 0,746 | 1,6 |
| Hybrid, chỉ theo số đo | 21,4 | 0,697 | 1,127 | 5,8 |
| Hybrid + XGBoost | 22,1 | 0,696 | **1,145** | 6,2 |

\* Mức 60 và 80 % không được đo ngày 16/12; η ở đó là nội suy giữa 40 và 95 %.

- **Nếu η E1 đúng**, hybrid + XGBoost tốn điện gấp 2,5 lần V3 và lọc kém hơn 0,035–0,045 µg/m³ (KTC 95 %). Bộ tối ưu đạt cùng mức giảm với ít hơn 72 % điện.
- **Nếu η 16/12 đúng**, phần điện thêm mua được 0,35–0,45 µg/m³, tức giảm nhiều hơn V3 khoảng một nửa. Hybrid khi đó gần như tối ưu: bộ tối ưu chỉ tiết kiệm thêm 1,8 %.
- **XGBoost** nâng bậc ở 183 giờ (2,8 %), đúng 60 %. Điện tăng 0,6–0,9 điểm; PM chỉ giảm thêm tối đa 0,02 µg/m³.
- **Công suất cố định** f₀ 0,3 thu hẹp khoảng cách điện: 38,9 % so với 29,7 %.

**Mô phỏng 5 phút với cây `du`** [MP]: 1 672 mẫu, 10–16/12/2026, nền 27,1 µg/m³.

| Bảng mức | Điện (% tối đa) | Giảm PM2.5, η E1 | Giảm PM2.5, η 16/12 | Đổi mức/ngày |
|---|---|---|---|---|
| V3 | 4,6 | 0,305 | 0,282 | 4,3 |
| Hybrid, chỉ theo số đo | 7,1 | 0,285 | 0,343 | 16,0 |
| Hybrid + `du`, bản cũ (bật được dưới 25) | 7,7 | 0,299 | 0,362 | 22,6 |
| Hybrid + `du`, bản 23/12 (chặn dưới 25) | 7,3 | 0,285 | 0,348 | 17,4 |

- Sau khi chặn, `du` chỉ nâng quạt ở 1,0 % thời gian. Điện tăng 0,2 điểm, đổi mức tăng 9 %. Mức giảm PM2.5 thay đổi từ −0,001 đến +0,006 µg/m³ tùy đường η, tức gần như không có lợi ích.
- Bản cũ của `du` làm thời gian tắt quạt giảm từ 52,7 xuống 48,9 %. Bản 23/12 giữ nguyên 52,7 %.
- Chỉ có 7 ngày nên các khoảng tin cậy ở phần này chưa chắc chắn.

Mô phỏng bỏ qua dốc quạt, ba nhịp chờ ở 25–28 µg/m³, và chưa ghép XGBoost với `du` vì thiếu thời tiết tháng 11–12/2026.

### 6.2. Các tham số còn lại

| Tham số | Kết quả | Ghi chú |
|---|---|---|
| **η** | S_E so với bảng cũ: lý tưởng 2,0 %; cấp thấp 10,9 %; E1 68,7 % [MP] | Quyết định kết quả chính |
| **Bảng đối chứng** | η E1: S_E 68,7 % (bảng cũ), 14,8 % (20/40/40/40/95) [MP] | Phần lớn 68,7 % đến từ bỏ mức 60 và 80 %, không từ AI |
| **Công suất cố định f₀** 0 → 0,1 → 0,3 | S_E 17,1 → 7,3 → 1,7 % [MP] | Phải đo công suất trước khi khẳng định mức tiết kiệm |
| **Dự báo AI** | So với bảng cũ: AI và Persistence cùng 68,7 %. Khi có quy tắc tắt quạt: AI 17,1 %, Persistence −1,1 % [MP] | Lợi ích của dự báo chỉ xuất hiện ở quyết định tắt quạt |
| **α** 0,02 → 0,12 | PM khi chạy tối đa, màng lý tưởng: 48,73 → 43,76 (nền 49,73) [MP] | Quyết định độ lớn lợi ích |
| **k** (hiệu chỉnh PMS) 0,30 → 0,33 | Đổi 1,4 % quyết định; k 0,625 đổi 51,8 % [phát lại log] | Rất nhạy khi k vượt khoảng 0,45 |
| **Trễ** 0 → 3 µg/m³ | Bật/tắt 5,4 → 2,7 lần/ngày; lần chạy ≤ 15 phút 36 → 4 % [DL] | Lựa chọn tốt; điện gần như không đổi |
| **Chu kỳ quyết định** 60 → 5 phút | Lợi ích tối đa của dự báo 0,0087 → 0,0014 [MP] | Đo càng dày, dự báo càng ít giá trị |
| **Dốc quạt** 5 %/giây | 0 → 95 % mất khoảng 19 giây | Giả định, chưa so với giá trị khác |

Mọi mức giảm PM2.5 đều nhỏ. Với α 0,05 và màng lý tưởng, chạy tối đa cũng chỉ giảm khoảng 5 % nồng độ cục bộ.

## 7. Điểm cần xử lý

Xếp theo mức ảnh hưởng.

1. **Hai đường η không khớp.** Ở 95 %, E1 cho 0,372 (2 bậc, 1 Hz); ngoài trời 16/12 cho 0,810 (1 bậc, 3 gói tin). Mức 20 và 40 % thì hai lần gần nhau: 0,654/0,591 và 0,707/0,655. Ở quạt 0 %, số 16/12 vẫn ra η 0,16, tức có sai lệch nền.
2. **Quyển chưa mô tả hybrid.** Tìm "hybrid" và "lai ghép" trong các bản Word ở `thesis_v2/` và `thesis-final/` không thấy kết quả. Cần thống nhất: hoặc quyển mô tả hybrid, hoặc hệ thống quay về cấu hình đã đánh giá.
3. **Hệ số k chưa tin cậy.** Lần chuẩn hóa dùng 36 cặp, tương quan với trạm khoảng 0,2. Ngày 16/12, k khớp được là 0,141 và tương quan âm (−0,785).
4. **Đầu vào lúc chạy khác lúc huấn luyện.** 182/185 dòng log có gửi hoặc giữ lệnh thiếu `pm_lag23`, trong khi mô hình chưa từng học với giá trị thiếu. `pm_lag0` khi chạy là trung bình của giờ chưa kết thúc, còn khi huấn luyện là trung bình đủ giờ. RMSE 14,05 vì thế chưa đại diện cho hệ thống thật.
5. **Hệ số giữa hai PMS5003.** Phân tích dùng 1,154 nhưng mặc định trong firmware là 1,0 (`CAL_XC`). η trên màn hình sẽ lệch nếu chưa đặt bằng lệnh `cal`.
6. **Tên mô hình ghi sai trong `g7_model_compare.py`.** Tập nhãn chỉ có 3 lớp, nên MLP là 6-16-16-**3** (435 tham số khớp cấu trúc này) và XGBoost có **180** cây, không phải 360. Độ đúng không đổi; cần sửa chữ trong quyển.
7. **`du` trái quy tắc tắt quạt: đã sửa trong mã 23/12, chưa nạp vào nút.** Nhóm chọn chặn. Hệ quả: giả thuyết H1 của bài EX1 (du bật quạt trước khi PM chạm 25) không còn áp dụng cho bản mới.
8. **`CLAUDE.md` đã cũ** ở phần chế độ mặc định: ghi `--policy optimal`, trong khi mã dùng `hybrid`.

## 8. Thử nghiệm đề xuất

| Ưu tiên | Việc | Trả lời câu hỏi | Cần phần cứng |
|---|---|---|---|
| 1 | Đo lại η ở 0/20/40/60/80/95 %, ít nhất 3 lần, thứ tự ngẫu nhiên | 40 % có thật là mức hiệu quả nhất? | Có |
| 2 | Đo công suất quạt theo mức | S_E là 17 % hay 2 %? | Có |
| – | Mô phỏng hybrid với XGBoost và với `du` | **Đã làm 23/12**, mục 6.1: tùy đường η | Không |
| 4 | Đánh giá XGBoost khi thiếu `pm_lag23` và khi giờ chưa đủ | Sai số thật lúc vận hành? | Không |
| – | Quét XGBoost 36 cấu hình | **Đã làm 23/12**, mục 3.3: cấu hình hiện tại đủ tốt | Không |
| – | Cho XGBoost đủ 24 độ trễ ở 6 và 24 giờ | **Đã làm 23/12**, mục 3.2: ở 6 giờ phần lớn khoảng cách do đầu vào; ở 24 giờ thì không | Không |
| – | Quét LSTM/GRU ở 1, 6 và 24 giờ | **Đã làm 23/12**, mục 3.3 | Không |
| 8 | Bootstrap cho `du` so với ngoại suy; thêm số liệu trạm | 36 so với 30 có ý nghĩa? | Không |

Khi quét, chọn cấu hình trên tập kiểm định và chỉ chạm tập kiểm tra một lần ở cuối. Kết quả nên ghi vào thư mục riêng vì `g2_control_sim.py` và các script gọi nó ghi đè JSON hiện có.

## 9. Nguồn

- Dữ liệu: `data/raw/README.md`, `d2_summary.json`
- Dự báo: `d3_baseline.py`, `g2_rnn.py`, `g2_horizons.py`, `g3_cams.py`, `g6_lane_b.py`
- Điều khiển: `g2_control_sim.py`, `g4_edge_distill.py`, `g7_model_compare.py`, `g8_se_current_table.py`, `g11_hybrid_sim.py`
- Độ nhạy: `g5_cycle_value.py`, `g9_hysteresis.py`, `k_sensitivity.py`
- Trên nút: `g10_du_bao_bac.py`, `firmware/include/control.h`, `firmware/node_idf/main/main.cpp`, `edge_tree.h`, `du_tree.h`
- Đo thực tế: `calib_pms2_results.json`, `calib_ref_results.json`, `field_20261216_results.json`, `field_steps_results.json`, `experiments/EX1_ket_qua.md`
