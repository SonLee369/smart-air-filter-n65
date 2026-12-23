# Giải thích phần AI của cột hút bụi

Tài liệu này kể lại việc nhóm đã làm với dữ liệu và AI: lấy số liệu ở đâu, dạy máy ra sao, máy học được đến mức nào, và kết quả đó giúp gì cho chiếc quạt. Bạn không cần biết lập trình. Mỗi phần có đoạn mã thật kèm lời giải thích; bỏ qua khung mã bạn vẫn theo dõi được.

**Phạm vi:** các script Python trong `analysis/` và bộ điều khiển trên máy chủ trong `server/`, đọc ngày 23/12/2026. Phần mã nằm trong thiết bị có tài liệu riêng: [firmware/phan_tich_firmware.md](../firmware/phan_tich_firmware.md). Bản dành cho người có chuyên môn: [BAO_CAO_DU_LIEU_MO_HINH.md](BAO_CAO_DU_LIEU_MO_HINH.md).

**Ba loại con số.** Tài liệu dùng số từ các tệp kết quả đã lưu, không huấn luyện lại. Độ tin cậy của chúng khác nhau, nên mỗi kết quả đều ghi rõ loại:

| Loại | Nghĩa là |
|---|---|
| **Đo thật** | Đọc từ thiết bị của nhóm |
| **Số liệu quá khứ** | Cho máy đoán trên số liệu trạm đo đã có, rồi so với điều đã xảy ra |
| **Mô phỏng** | Tính trên máy tính với một số giả định. Chưa ai đo ngoài đời |

## Mục lục

1. [Bức tranh chung](#1-bức-tranh-chung)
2. [Lấy dữ liệu](#2-lấy-dữ-liệu)
3. [Phân tích dữ liệu](#3-phân-tích-dữ-liệu)
4. [Chuẩn bị bài học cho máy](#4-chuẩn-bị-bài-học-cho-máy)
5. [Dạy máy dự báo bụi](#5-dạy-máy-dự-báo-bụi)
6. [Từ dự báo đến mức quạt](#6-từ-dự-báo-đến-mức-quạt)
7. [Đưa AI vào con chip](#7-đưa-ai-vào-con-chip)
8. [Cây du: đoán bụi sắp tăng](#8-cây-du-đoán-bụi-sắp-tăng)
9. [AI khi chạy thật](#9-ai-khi-chạy-thật)
10. [Kết quả tổng hợp](#10-kết-quả-tổng-hợp)
11. [Tra cứu](#11-tra-cứu)

---

## 1. Bức tranh chung

Cột hút bụi có một chiếc quạt đẩy không khí qua màng lọc. Quạt chạy mạnh thì lọc được nhiều hơn nhưng tốn điện hơn. AI trong dự án trả lời hai câu hỏi:

1. **Sắp tới bụi nhiều hay ít?** Đây là phần dự báo.
2. **Vậy quạt nên chạy mức nào?** Đây là phần điều khiển.

Bụi được nói tới ở đây là **PM2.5**, loại hạt nhỏ hơn 2,5 phần nghìn milimét, đủ nhỏ để vào sâu trong phổi. Đơn vị là µg/m³, tức số phần triệu gam bụi trong một mét khối không khí. Dưới 25 thì hệ thống coi là tốt, trên 50 là kém.

```mermaid
flowchart TD
  A["Số liệu bụi và thời tiết<br/>2016–2025"] --> B["Làm sạch, tìm quy luật"]
  B --> C["Dạy máy dự báo bụi<br/>1 giờ tới: XGBoost"]
  C --> D["Bộ tối ưu<br/>cân giữa bụi và điện"]
  D --> E["Cây quyết định nhỏ<br/>chép vào con chip"]
  C --> F["Bộ điều khiển trên máy chủ"]
  G["Số liệu 5 phút<br/>11–12/2026"] --> H["Cây du<br/>đoán bụi tăng trong 15 phút"]
  E --> Q["Quạt"]
  F --> Q
  H --> Q
```

### "Học máy" nghĩa là gì

Cách lập trình thường là con người viết luật: "bụi quá 50 thì chạy mức 60 %". Với học máy, con người đưa ra hàng chục nghìn ví dụ gồm **đề bài** (tình hình lúc 3 giờ) và **đáp án** (bụi lúc 4 giờ), rồi máy tự tìm luật khớp với các ví dụ đó. Bộ luật tìm được gọi là **mô hình**. Quá trình tìm gọi là **huấn luyện**.

### Đọc mã trong năm phút

| Bạn thấy | Nghĩa là |
|---|---|
| `def fit(…):` | Một **hàm**: một việc được đặt tên. Các dòng thụt vào bên dưới là các bước |
| `return x` | Trả kết quả x cho nơi đã gọi hàm |
| `# chữ` | Ghi chú cho người đọc, máy bỏ qua |
| `x = 5` và `x == 5` | Đặt x bằng 5; hỏi xem x có bằng 5 không |
| `A if B else C` | B đúng thì lấy A, sai thì lấy C |
| `for … in …:` | Làm lần lượt với từng thứ trong danh sách |
| `lambda x: …` | Một hàm ngắn viết trên một dòng |
| `np`, `pd`, `xgb`, `nn` | Tên gọi tắt của các bộ công cụ có sẵn: tính toán, bảng số liệu, XGBoost, mạng nơ-ron |
| `NaN` | "Không có số" |
| `shift(1)` | Lấy giá trị của dòng trước. `shift(-1)` lấy của dòng sau |
| `# … (lược bớt) …` | Chỗ tài liệu này cắt bớt cho dễ đọc |

---

## 2. Lấy dữ liệu

Máy học từ ví dụ, nên việc đầu tiên là có đủ ví dụ. Cột của nhóm mới chạy từ tháng 12/2026, chưa đủ để học, vì vậy nhóm dùng số liệu công khai:

| Bộ số liệu | Có gì | Dùng để |
|---|---|---|
| Trạm đo tại Đại sứ quán Mỹ, Hà Nội | Bụi PM2.5 mỗi giờ, 11/2016–4/2025 | Dạy máy dự báo, thử các cách chạy quạt |
| Open-Meteo | Nhiệt độ, độ ẩm, mưa, gió, mây… mỗi giờ, cùng vị trí và thời gian | Làm manh mối thêm cho dự báo |
| Trạm Công viên Nhân Chính | Bụi mỗi 5 phút, từ 06/11/2026 | Dạy máy đoán 15–30 phút tới |

Thời tiết của Open-Meteo do mô hình khí tượng tính lại cho từng ô bản đồ, không phải do một trạm đặt tại chỗ đo.

### Tải về và không bỏ cuộc khi mạng lỗi

Nguồn: [server/fetch_d1.py, dòng 17–25](../server/fetch_d1.py#L17) · `get`

```python
def get(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except Exception as e:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))
```

Hàm này tải một địa chỉ web. Nếu lỗi, nó nghỉ 2 giây rồi thử lại, lần sau nghỉ 4 giây, rồi 6 giây. Hỏng cả bốn lần thì mới báo lỗi. Số liệu bụi nằm trong hơn 2 500 tệp nhỏ, mỗi ngày một tệp, nên thế nào cũng có vài lần mạng chập chờn.

### Gộp thành một bảng

Nguồn: [server/fetch_d1.py, dòng 56–61](../server/fetch_d1.py#L56) · `openaq`

```python
    # Gộp thành một CSV: datetime (giờ địa phương, có offset), parameter, value. Bỏ trùng theo (datetime, parameter).
    rows = {}
    for fn in sorted(os.listdir(d)):
        with gzip.open(os.path.join(d, fn), "rt", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                rows[(r["datetime"], r["parameter"])] = (r["datetime"], r["parameter"], r["units"], r["value"])
```

Mỗi dòng được cất theo "nhãn" gồm thời điểm và tên chất đo. Nếu hai tệp cùng chứa một thời điểm, dòng sau đè lên dòng trước, nhờ vậy không có giờ nào bị đếm hai lần.

---

## 3. Phân tích dữ liệu

Trước khi dạy máy, cần biết số liệu trông thế nào, hỏng chỗ nào, có quy luật gì. Toàn bộ phần này nằm trong [eda_d2.py](eda_d2.py). Mọi con số ở mục 3 là **số liệu quá khứ**, lấy từ [d2_summary.json](d2_summary.json).

### Bước đầu: loại số hỏng

Nguồn: [eda_d2.py, dòng 35–43](eda_d2.py#L35) · phần đọc và làm sạch

```python
S["raw_rows"] = int(pm.size)
S["raw_negative"] = int((pm < 0).sum())
pm = pm.where(pm >= 0)  # −999 = thiếu
full = pd.date_range(pm.index.min(), pm.index.max(), freq="h")
pm = pm.reindex(full)  # chuỗi giờ đầy đủ; giờ không có bản ghi = NaN
S["period"] = [str(full[0]), str(full[-1])]
S["hours_total"] = int(full.size)
S["hours_valid"] = int(pm.notna().sum())
S["missing_pct"] = round(100 * pm.isna().mean(), 1)
```

Khi máy đo ở trạm bị lỗi, tệp ghi −999. Bụi không thể âm, nên mọi số âm được coi là "không có số". Sau đó mã trải số liệu ra một trục thời gian đủ mọi giờ; giờ nào không có bản ghi thì để trống thay vì lặng lẽ bỏ qua.

Kết quả: **73 751 giờ**, trong đó **51 027 giờ dùng được**, thiếu 30,8 %. Phần lớn lỗ hổng ngắn (84,4 % dài không quá 3 giờ), nhưng có một lỗ dài 3 216 giờ, khoảng bốn tháng rưỡi, bắt đầu từ 19/01/2021.

![Bụi trung bình ngày và tỉ lệ giờ có số liệu theo tháng](figs/d2_1_chuoi_thoi_gian.png)

*Trên: bụi trung bình từng ngày (xám) và trung bình 30 ngày (đỏ). Dưới: mỗi tháng có bao nhiêu phần trăm số giờ đo được. Chỗ trống năm 2021–2023 là lúc trạm ngừng đo.*

### Bụi Hà Nội thường ở mức nào

- Một nửa số giờ có bụi dưới 35,9 µg/m³. Mức trung bình là 45,1, cao hơn vì bị vài đợt bụi rất nặng kéo lên. Cao nhất là 555.
- 28,5 % số giờ dưới 25, tức mức tốt.
- Tính theo ngày, 31 % số ngày vượt 50 µg/m³.

### Bụi có lịch của nó

Nguồn: [eda_d2.py, dòng 124–127, 147](eda_d2.py#L124) · phần chu kỳ

```python
df = v.to_frame("pm25")
df["hour"], df["dow"], df["month"] = df.index.hour, df.index.day_of_week, df.index.month
df["season"] = np.where(df.month.isin([11, 12, 1, 2, 3]), "Mùa khô (T11–T3)",
                        np.where(df.month.isin([5, 6, 7, 8, 9]), "Mùa mưa (T5–T9)", "Chuyển mùa"))
# … (lược bớt) …
S["monthly_median"] = {int(m): round(float(x), 1) for m, x in df.groupby("month").pm25.median().items()}
```

Đoạn này gắn cho mỗi giờ đo các nhãn: giờ trong ngày, thứ trong tuần, tháng, mùa. Sau đó gom các giờ cùng nhãn lại và lấy **trung vị**, tức giá trị đứng giữa khi xếp từ thấp đến cao. Trung vị ít bị vài con số khổng lồ làm lệch như trung bình.

![Chu kỳ bụi theo ngày, tuần và năm](figs/d2_4_chu_ky.png)

- **Theo năm:** tháng 12 trung vị 55, tháng 7 chỉ 21,8. Mùa đông bụi gấp khoảng 2,5 lần mùa hè.
- **Theo ngày:** thấp nhất lúc 15 giờ, cao nhất lúc 20 giờ, ở cả mùa khô lẫn mùa mưa.
- **Theo tuần:** gần như phẳng, 35–37 ở mọi ngày. Vì vậy "hôm nay thứ mấy" không được đưa vào mô hình.

### Bụi giờ này giống bụi giờ trước đến đâu

Nguồn: [eda_d2.py, dòng 163](eda_d2.py#L163) · phần tự tương quan

```python
S["acf"] = {f"lag{k}": round(float(pm.autocorr(k)), 3) for k in (1, 2, 3, 6, 12, 24, 48, 168)}
```

**Tương quan** là con số từ −1 đến 1 cho biết hai thứ có đi cùng nhau không; 1 là đi cùng hoàn toàn, 0 là không liên quan. Ở đây mã so bụi với chính nó vài giờ trước:

| Cách nhau | 1 giờ | 3 giờ | 6 giờ | 24 giờ |
|---|---|---|---|---|
| Tương quan | 0,915 | 0,783 | 0,656 | 0,563 |

Con số 0,915 chi phối cả dự án. Bụi giờ sau rất giống bụi giờ này, nên chỉ cần đoán "một giờ nữa vẫn thế" là đã khá đúng. AI phải làm tốt hơn cách đoán đơn giản đó thì mới đáng dùng.

### Thời tiết có liên quan không

Nguồn: [eda_d2.py, dòng 172–173](eda_d2.py#L172) · phần thời tiết

```python
sp = m[list(labels) + ["pm25"]].corr(method="spearman")["pm25"].drop("pm25")
S["spearman_vs_weather"] = {k: round(float(x), 2) for k, x in sp.items()}
```

![Quan hệ giữa bụi và thời tiết](figs/d2_6_thoi_tiet.png)

Có, nhưng không mạnh. Áp suất cao thường đi với nhiều bụi (+0,39); gió, mưa và trời ấm đi với ít bụi hơn. Khi lặng gió, trung vị khoảng 50 µg/m³; khi gió trên 10 km/h, còn khoảng 30. Có mưa trong ba giờ gần nhất thì trung vị là 25, không mưa là 39.

Cẩn thận khi diễn giải: mùa đông vừa có áp suất cao vừa nhiều bụi. Hai thứ đi cùng nhau chưa có nghĩa thứ này gây ra thứ kia.

---

## 4. Chuẩn bị bài học cho máy

### Manh mối đưa cho máy

Máy không tự biết nên nhìn vào đâu. Người làm phải chuẩn bị sẵn các **đặc trưng**, tức các manh mối cho mỗi giờ. Mô hình chính có 20 đặc trưng:

Nguồn: [d3_baseline.py, dòng 42–57](d3_baseline.py#L42) · phần dựng đặc trưng

```python
f = pd.DataFrame(index=pm.index)
x = pm.ffill(limit=3)  # điền tiến, nhân quả
for k in (0, 1, 2, 23):  # pm(t), pm(t-1), pm(t-2), pm(t-23) = cùng giờ hôm trước so với t+1
    f[f"pm_lag{k}"] = x.shift(k)
f["pm_mean6"] = x.rolling(6, min_periods=4).mean()
f["pm_d1"] = x - x.shift(1)
tt = f.index + pd.Timedelta(hours=1)  # thời điểm của mục tiêu
f["hour_sin"], f["hour_cos"] = np.sin(2 * np.pi * tt.hour / 24), np.cos(2 * np.pi * tt.hour / 24)
f["mon_sin"], f["mon_cos"] = np.sin(2 * np.pi * (tt.month - 1) / 12), np.cos(2 * np.pi * (tt.month - 1) / 12)
for c in ("temp", "rh", "dew", "pres", "wind", "cloud", "blh"):
    f[c] = w[c]
f["rain3"] = w.rain.rolling(3, min_periods=1).sum()
f["wdir_sin"], f["wdir_cos"] = np.sin(np.deg2rad(w.wdir)), np.cos(np.deg2rad(w.wdir))
f["y"] = pm.shift(-1)          # mục tiêu: giá trị đo thật ở t+1
f["snaive"] = x.shift(23)      # PM2.5 lúc (t+1) − 24 h
FEATS = [c for c in f.columns if c not in ("y", "snaive")]
```

- `pm_lag0`, `pm_lag1`, `pm_lag2`: bụi lúc này, một giờ trước, hai giờ trước.
- `pm_lag23`: bụi cùng giờ hôm qua, so với giờ cần đoán.
- `pm_mean6`: trung bình sáu giờ. `pm_d1`: bụi vừa tăng hay giảm bao nhiêu.
- Giờ và tháng được viết bằng cặp sin, cos. Hình dung mặt đồng hồ: 23 giờ và 0 giờ nằm sát nhau. Nếu viết thẳng số 23 và số 0, máy sẽ tưởng chúng cách xa nhau.
- Phần còn lại là thời tiết: nhiệt độ, độ ẩm, điểm sương, áp suất, gió, mây, mưa ba giờ và độ cao lớp biên (lớp không khí sát đất, càng mỏng thì bụi càng bị dồn lại).
- `y` là đáp án: bụi đo được một giờ sau.

`ffill(limit=3)` lấp lỗ hổng ngắn bằng số gần nhất trước đó, nhiều nhất ba giờ. Riêng đáp án thì không bao giờ lấp: chỉ chấm bài bằng số đo thật.

### Luật quan trọng nhất: không được nhìn trước tương lai

Khi đoán cho 4 giờ, máy chỉ được dùng thông tin có lúc 3 giờ. Nếu lỡ để lọt một con số của 4 giờ vào manh mối, kết quả trên giấy sẽ rất đẹp nhưng ra ngoài đời thì hỏng, vì lúc đó chưa ai biết con số ấy. Lỗi này gọi là **rò rỉ dữ liệu**. Đây là lý do mã chỉ lấp lỗ hổng bằng số ở phía trước, không lấy trung bình của hai bên.

### Chia thành bài học, bài thi thử và bài thi thật

Nguồn: [d3_baseline.py, dòng 59–62](d3_baseline.py#L59) · phần chia tập

```python
d = f.dropna(subset=FEATS + ["y"])
n = len(d)
c1, c2 = d.index[int(n * 0.70)], d.index[int(n * 0.85)]
tr, va, te = d[d.index < c1], d[(d.index >= c1) & (d.index < c2)], d[d.index >= c2]
```

| Phần | Số giờ | Thời gian | Vai trò |
|---|---|---|---|
| Huấn luyện | 30 714 | đến 30/12/2021 | Sách bài tập: máy học ở đây |
| Kiểm định | 6 582 | đến 24/09/2023 | Thi thử: để chọn cài đặt và biết lúc nào nên ngừng học |
| Kiểm tra | 6 582 | đến 09/04/2025 | Thi thật: chỉ dùng để chấm điểm |

Số liệu được chia theo thứ tự thời gian, không xáo trộn. Nếu xáo trộn, 3 giờ và 5 giờ có thể nằm trong sách bài tập còn 4 giờ nằm trong đề thi, khi đó máy gần như được xem đáp án.

---

## 5. Dạy máy dự báo bụi

### Chấm điểm thế nào

Nguồn: [d3_baseline.py, dòng 68–70](d3_baseline.py#L68) · `metrics`

```python
def metrics(y, p):
    return {"MAE": round(mean_absolute_error(y, p), 2), "RMSE": round(float(np.sqrt(mean_squared_error(y, p))), 2),
            "R2": round(r2_score(y, p), 3)}
```

- **MAE**: trung bình đoán lệch bao nhiêu µg/m³. Càng nhỏ càng tốt.
- **RMSE**: cũng là độ lệch, nhưng phạt nặng những lần đoán sai nhiều. Tài liệu này dùng RMSE để so sánh.
- **R²**: 1 là đoán đúng hoàn toàn, 0 là chỉ ngang với việc lúc nào cũng trả lời mức trung bình.

### Đối thủ phải vượt: "vẫn như bây giờ"

Nguồn: [d3_baseline.py, dòng 94–96](d3_baseline.py#L94) · phần đánh giá

```python
# ---------- Đánh giá trên tập kiểm tra ----------
P = {"Persistence": te.pm_lag0.values, "Seasonal naive 24 h": te.snaive.values, "XGBoost": pred(te[FEATS])}
R["test"] = {k: metrics(te.y, p) for k, p in P.items()}
```

**Persistence** là cách đoán "một giờ nữa bụi vẫn bằng bây giờ". Trong mã, nó chỉ là `te.pm_lag0`, không cần AI. Cách thứ hai, "bằng giờ này hôm qua", được đưa vào để so sánh.

### XGBoost: nhiều cây nhỏ sửa lỗi cho nhau

Một **cây quyết định** hỏi lần lượt các câu có/không: "Bụi hiện tại trên 47 không? Bụi có đang tăng không?" rồi đưa ra câu trả lời ở cuối nhánh. **XGBoost** ghép nhiều cây. Cây đầu đoán thô, cây thứ hai học cách sửa phần sai của cây đầu, cây thứ ba sửa phần còn sai, cứ thế tiếp.

![Một cây quyết định và cách XGBoost ghép nhiều cây](figs/ai_tree_boost.png)

*Bên trái là một cây minh họa cách hỏi, các con số trong hình không phải của mô hình dự báo.*

Nguồn: [d3_baseline.py, dòng 74–82](d3_baseline.py#L74) · `fit`

```python
def fit(log_target):
    yt = np.log1p(tr.y) if log_target else tr.y
    yv = np.log1p(va.y) if log_target else va.y
    m = xgb.XGBRegressor(n_estimators=3000, learning_rate=0.03, max_depth=6, subsample=0.8, colsample_bytree=0.8,
                         min_child_weight=5, reg_lambda=1.0, early_stopping_rounds=100, random_state=SEED,
                         n_jobs=-1, eval_metric="rmse")
    m.fit(tr[FEATS], yt, eval_set=[(va[FEATS], yv)], verbose=False)
    pred = lambda X: np.expm1(m.predict(X)) if log_target else m.predict(X)
    return m, pred
```

Những con số trong ngoặc là **siêu tham số**, tức cài đặt do người chọn trước khi học:

| Cài đặt | Ý nghĩa |
|---|---|
| `max_depth=6` | Mỗi cây hỏi tối đa 6 câu liên tiếp |
| `learning_rate=0.03` | Mỗi cây chỉ được sửa 3 % phần sai. Đi từng bước nhỏ cho chắc |
| `n_estimators=3000` | Tối đa 3 000 cây |
| `early_stopping_rounds=100` | Nếu thêm 100 cây mà điểm thi thử không khá hơn thì dừng |
| `subsample`, `colsample_bytree` = 0.8 | Mỗi cây chỉ xem 80 % ví dụ và 80 % manh mối, để các cây không giống hệt nhau |

Nhờ dừng sớm, mô hình thật chỉ dùng **181 cây**. Học quá lâu, máy sẽ thuộc lòng sách bài tập mà làm kém ở đề mới; hiện tượng này gọi là **quá khớp**. Nhóm đã thử 36 bộ cài đặt khác nhau về độ sâu, tốc độ học và cỡ nhánh tối thiểu ([g12_xgb_sweep.py](g12_xgb_sweep.py)). Điểm thi thử chỉ chênh từ 12,22 đến 12,55; bộ đứng đầu khi thi thật đạt 14,06, ngang với 14,05 của bộ đang dùng. Vì vậy cài đặt cũ được giữ nguyên.

Tham số `log_target` cho phép thử hai cách ghi đáp án: số bụi thường, hoặc logarit của nó (làm các đợt bụi cực lớn bớt lấn át). Mã thử cả hai rồi chọn theo điểm thi thử:

Nguồn: [d3_baseline.py, dòng 85–91](d3_baseline.py#L85) · phần chọn mô hình

```python
cands = {}
for log_target in (False, True):
    m, pred = fit(log_target)
    cands["log" if log_target else "raw"] = (m, pred, metrics(va.y, pred(va[FEATS])))
R["xgb_val"] = {k: {**v[2], "best_iteration": int(v[0].best_iteration)} for k, v in cands.items()}
best = min(cands, key=lambda k: cands[k][2]["RMSE"])  # chọn theo RMSE kiểm định, không nhìn tập kiểm tra
model, pred = cands[best][0], cands[best][1]
```

Hai cách gần như bằng nhau, 12,32 và 12,33. Bản logarit được chọn.

### Kết quả dự báo một giờ

*Số liệu quá khứ, 6 582 giờ của phần kiểm tra.*

| Cách đoán | MAE | RMSE | R² |
|---|---|---|---|
| Bằng giờ này hôm qua | 21,42 | 31,32 | 0,131 |
| Vẫn như bây giờ | 8,90 | 15,87 | 0,777 |
| **XGBoost** | **8,21** | **14,05** | **0,825** |

![Dự báo và số đo trong tháng 12/2024](figs/d3_2_du_bao.png)

*Đen: đo được. Cam: "vẫn như bây giờ", luôn chậm một nhịp. Xanh: XGBoost.*

XGBoost giảm RMSE 11,5 %. Có ích, nhưng ở mức vừa phải. Hai ví dụ lấy ra từ phần kiểm tra (chạy lại mô hình đã lưu ngày 23/12):

| Lúc | Bụi khi đó | XGBoost đoán giờ sau | Thật |
|---|---|---|---|
| 09/12/2024, 19 giờ | 100 | 102,3 | 107 |
| 06/12/2024, 19 giờ | 92 | 74,2 | 106 |

Lần thứ hai máy đoán bụi giảm, thực tế lại tăng. Xét từng giờ, XGBoost gần đáp án hơn "vẫn như bây giờ" ở 55 % số giờ, và mức lệch điển hình của hai cách bằng nhau, khoảng 5 µg/m³ (tính thêm 23/12). Phần hơn của AI chủ yếu nằm ở chỗ bớt được những lần sai nặng.

Máy dựa vào đâu? Khoảng 85 % sức nặng nằm ở bụi hiện tại (0,562) và bụi một giờ trước (0,291). Mỗi biến thời tiết chỉ đóng góp dưới 1 %.

![Mức quan trọng của từng manh mối](figs/d3_1_dac_trung.png)

### Hơn thật hay do may mắn?

Nguồn: [d3_baseline.py, dòng 105–115](d3_baseline.py#L105) · phần bootstrap

```python
# Bootstrap theo khối 1 ngày: khoảng tin cậy 95% của chênh lệch MAE (Persistence − XGBoost)
rng = np.random.default_rng(SEED)
err_p, err_x = np.abs(te.y - P["Persistence"]), np.abs(te.y - P["XGBoost"])
day = te.index.floor("D")
days = day.unique()
diff_by_day = pd.DataFrame({"d": err_p.values - err_x.values, "day": day}).groupby("day").d.agg(["sum", "count"])
boots = []
for _ in range(2000):
    s = diff_by_day.loc[rng.choice(days, len(days))]
    boots.append(s["sum"].sum() / s["count"].sum())
R["mae_gain_ci95"] = [round(float(np.percentile(boots, 2.5)), 2), round(float(np.percentile(boots, 97.5)), 2)]
```

Cách kiểm tra giống như xáo bài nhiều lần: bốc ngẫu nhiên các ngày trong phần kiểm tra (có thể trùng), tính lại mức hơn, làm 2 000 lần. 95 % kết quả ở giữa tạo thành **khoảng tin cậy**. Ở đây khoảng đó là 0,52 đến 0,87 µg/m³ MAE, toàn số dương, nên AI hơn thật dù bốc trúng những ngày nào.

Phải bốc theo ngày vì các giờ trong một ngày rất giống nhau; bốc từng giờ riêng lẻ sẽ khiến ta tự tin quá mức.

### LSTM và GRU: mạng nơ-ron có trí nhớ

**LSTM** và **GRU** đọc 24 giờ gần nhất theo thứ tự, như đọc một câu chuyện, và giữ lại một phần "trí nhớ" sau mỗi giờ. Trong mỗi ô có các cổng quyết định nhớ gì và quên gì.

![Bên trong ô LSTM và GRU](figs/ai_lstm_gru.png)

Nguồn: [g2_rnn.py, dòng 58–62](g2_rnn.py#L58) · `windows`

```python
def windows(rows):
    p = pos.loc[rows.index].values
    X = np.stack([A[i - WIN + 1:i + 1] for i in p])
    base = np.log1p(rows.pm_lag0.values)
    return torch.tensor(X), torch.tensor((np.log1p(rows.y.values) - base).astype(np.float32)), base
```

Hàm này cắt mỗi ví dụ thành một đoạn phim 24 giờ. Đáp án là mức thay đổi so với lúc này, nên mạng chỉ phải học phần mà "vẫn như bây giờ" chưa biết.

Nguồn: [g2_rnn.py, dòng 71–79](g2_rnn.py#L71) · `RNN`

```python
class RNN(nn.Module):
    def __init__(self, kind, nin, hidden=64):
        super().__init__()
        self.rnn = (nn.LSTM if kind == "LSTM" else nn.GRU)(nin, hidden, batch_first=True)
        self.head = nn.Sequential(nn.Dropout(0.1), nn.Linear(hidden, 32), nn.ReLU(), nn.Linear(32, 1))

    def forward(self, x):
        out, _ = self.rnn(x)
        return self.head(out[:, -1]).squeeze(-1)
```

`hidden=64` nghĩa là trí nhớ gồm 64 con số. `Dropout(0.1)` tắt ngẫu nhiên 10 % tín hiệu khi học để mạng không ỷ vào một manh mối duy nhất.

Nguồn: [g2_rnn.py, dòng 103–121](g2_rnn.py#L103) · `train`

```python
    for ep in range(1, MAX_EPOCHS + 1):
        m.train()
        perm = torch.randperm(len(Xtr))
        for i in range(0, len(perm), 256):
            j = perm[i:i + 256]
            opt.zero_grad()
            loss = nn.functional.mse_loss(m(Xtr[j]), Ytr[j])
            loss.backward()
            nn.utils.clip_grad_norm_(m.parameters(), 1.0)
            opt.step()
        r = rmse(to_ug(predict(m, Xva), bva), yva)
        if r < best - 1e-3:
            best, best_state, bad = r, {k: v.clone() for k, v in m.state_dict().items()}, 0
        else:
            bad += 1
            if bad >= PATIENCE:
                break
    m.load_state_dict(best_state)
    return m, best, ep
```

Đây là vòng học. Máy lấy 256 ví dụ, đoán thử, đo độ sai (`loss`), chỉnh khoảng hai mươi nghìn con số bên trong một chút theo hướng bớt sai, rồi lấy 256 ví dụ tiếp. Hết một lượt toàn bộ ví dụ thì thi thử một lần. Sáu lượt liền không khá hơn thì dừng và quay về bản tốt nhất.

Mạng khởi đầu bằng các con số ngẫu nhiên, nên nhóm dạy ba lần với ba điểm khởi đầu và lấy trung bình dự báo, tránh khoe một lần gặp may.

### Đoán xa hơn thì ai giỏi

*Số liệu quá khứ. RMSE, càng nhỏ càng tốt. Trong ngoặc là mức giảm so với "vẫn như bây giờ".*

| Đoán trước | Vẫn như bây giờ | XGBoost | LSTM | GRU |
|---|---|---|---|---|
| 1 giờ | 15,87 | **14,05** (11,5 %) | 14,48 (8,8 %) | 14,55 (8,3 %) |
| 3 giờ | 24,68 | 19,59 (20,6 %) | **19,35** (21,6 %) | 19,38 (21,5 %) |
| 6 giờ | 30,75 | 22,72 (26,1 %) | 21,74 (29,3 %) | **21,53** (30,0 %) |
| 24 giờ | 31,39 | 25,88 (17,6 %) | 25,54 (18,6 %) | **25,22** (19,7 %) |

![Sai số khi dự báo xa dần](figs/g2_2_horizons.png)

Ở một giờ, chưa thể nói XGBoost và GRU ai hơn ai. Nhóm đã thử thêm 18 bộ cài đặt cho LSTM và GRU ([g13_rnn_sweep.py](g13_rnn_sweep.py)); bộ đứng đầu khi thi thử đạt 14,45 khi thi thật, vẫn chưa hơn 14,05 của XGBoost. Ở 6 và 24 giờ, GRU hơn thật. Hệ thống dùng XGBoost cho dự báo một giờ, khoảng mà nó có sai số thấp nhất trong bảng. Cuộc so tài ở 6 và 24 giờ cũng chưa hẳn công bằng: GRU được xem đủ 24 giờ, còn XGBoost chỉ được xem bốn thời điểm.

Nhóm đã thử thêm hai việc để cải thiện ([g14_rnn_sweep2.py](g14_rnn_sweep2.py), [g15_improve.py](g15_improve.py)). Cho XGBoost xem đủ 24 giờ và lấy trung bình với GRU đã tinh chỉnh, sai số đổi như sau:

| Đoán trước | XGBoost đang dùng | XGBoost xem đủ 24 giờ | GRU đã tinh chỉnh | Trung bình hai mô hình |
|---|---|---|---|---|
| 1 giờ | **14,05** | 14,36 | 14,42 | 14,31 |
| 6 giờ | 22,72 | 21,72 | 21,52 | **21,23** |
| 24 giờ | 25,88 | 25,88 | **25,16** | 25,32 |

Ở 6 và 24 giờ, lấy trung bình giúp giảm sai số thật. Ở một giờ thì chưa thấy lợi, nên hệ thống giữ mô hình cũ.

### Dự báo 15 và 30 phút

Nguồn: [g6_lane_b.py, dòng 48–65](g6_lane_b.py#L48) · `features`

```python
def features(df, h):
    """Đặc trưng tại t chỉ dùng hàng ≤ t; đích là PM2.5(t + h)."""
    p = df["PM2.5"]
    X = pd.DataFrame(index=df.index)
    for i in range(LAGS):
        X[f"pm_l{i}"] = p.shift(i)
    X["pm_m1h"] = p.rolling(12, min_periods=9).mean()
    X["pm_m3h"] = p.rolling(36, min_periods=27).mean()
    X["pm_d1"] = p - p.shift(1)
    X["pm_d6"] = p - p.shift(6)
    for k in ("PM10", "NO2", "CO"):
        if k in df:
            X[k.lower()] = df[k]
    hr = df.index.hour + df.index.minute / 60
    X["h_sin"], X["h_cos"] = np.sin(2 * np.pi * hr / 24), np.cos(2 * np.pi * hr / 24)
    y = p.shift(-h)
    ok = y.notna() & X["pm_l0"].notna()
    return X[ok], y[ok]
```

Cách làm giống hệt nhưng dùng số liệu 5 phút của trạm Nhân Chính. Trong mã, `h` là 3 hoặc 6 bước 5 phút.

*Số liệu quá khứ, phần kiểm tra 08–14/12/2026.*

| Đoán trước | Vẫn như bây giờ | XGBoost | Mức giảm RMSE |
|---|---|---|---|
| 15 phút | 3,19 | 2,81 | 11,9 % |
| 30 phút | 4,49 | 4,12 | 8,1 % |

Nhìn có vẻ hơn, nhưng khoảng tin cậy của mức giảm chứa cả số 0 (−0,029 đến 0,755 và −0,067 đến 0,739). Nói cách khác, chưa loại trừ được khả năng do may. Phần kiểm tra chỉ dài gần sáu ngày, cần thêm số liệu.

### Hai thử nghiệm phụ

- **Thêm số liệu nền của châu Âu (CAMS)**, [g3_cams.py](g3_cams.py). Bộ này chỉ có từ 8/2022 nên phải học trên ít ví dụ hơn. Trong điều kiện đó, thêm CAMS giúp dự báo một giờ từ 15,36 xuống 14,44, vẫn kém 14,05 của mô hình được học đủ lịch sử. Bài học: nhiều năm số liệu đáng giá hơn một manh mối mới.
- **Đoán mức chất lượng không khí thay vì con số**, [g2_aqi_category.py](g2_aqi_category.py). XGBoost đúng mức 87,6 %, "vẫn như bây giờ" đúng 86,7 %.

---

## 6. Từ dự báo đến mức quạt

Biết bụi sắp tới là 60 rồi, quạt nên chạy mức nào? Có sáu lựa chọn: tắt, 20, 40, 60, 80 và 95 %. Dừng ở 95 % vì ở 100 % bộ điều khiển trong quạt tự ngắt.

### Mỗi mức quạt lọc được bao nhiêu và tốn bao nhiêu

Nguồn: [g2_control_sim.py, dòng 133–140](g2_control_sim.py#L133) · `cadr`

```python
def cadr(pct, filt):
    """CADR tương đối so với màng lý tưởng ở tốc độ tối đa. filt: "lý tưởng", "cấp thấp" hoặc số β."""
    r = rpm_of(pct) / RPM_MAX
    if filt == "lý tưởng":
        return r
    if filt == "đo E1":
        return r * np.interp(pct, ETA_E1_CMD, ETA_E1_VAL, left=ETA_E1_VAL[0])
    return r * eta(pct, BETA_LOW if filt == "cấp thấp" else float(filt))
```

**CADR** là lượng không khí sạch tạo ra. Nó bằng lượng gió nhân với hiệu suất lọc **η** (êta), tức phần bụi màng lọc giữ lại được. Quạt chạy nhanh thì gió nhiều hơn, nhưng màng có thể giữ bụi kém đi, nên chạy nhanh gấp đôi chưa chắc sạch gấp đôi.

| Mức quạt | Vòng/phút | η đo ngày 14/12 | Không khí sạch* | Điện* |
|---|---|---|---|---|
| 20 % | 470 | 0,654 | 0,155 | 1,3 % |
| 40 % | 901 | 0,707 | 0,322 | 9,4 % |
| 60 % | 1 306 | 0,427 | 0,282 | 28,7 % |
| 80 % | 1 709 | 0,355 | 0,306 | 64,3 % |
| 95 % | 1 980 | 0,372 | 0,372 | 100 % |

\* So với màng lọc hoàn hảo ở tốc độ tối đa, và so với điện khi chạy tối đa. Hiệu suất là số **đo thật**. Vòng/phút là số dùng trong mã, suy từ các mức đã đo. Điện là **giả định** theo quy luật chung của quạt: nhanh gấp đôi tốn điện gấp tám. Nhóm chưa đo công suất.

Nhìn bảng này, mức 40 % rất lời: gần bằng mức 95 % về lượng khí sạch mà chỉ tốn chưa đến một phần mười điện. Kết luận đó phụ thuộc vào η đo ngày 14/12, và mục 10 sẽ nói vì sao con số này còn phải đo lại.

### Bộ tối ưu: mỗi lựa chọn có một cái giá

Nguồn: [g2_control_sim.py, dòng 209–212](g2_control_sim.py#L209) · `optimal`

```python
def optimal(drive, lam, filt):
    c, e = cadr(LEVELS, filt), (rpm_of(LEVELS) / RPM_MAX) ** 3
    cost = np.asarray(drive)[:, None] * (1 - ALPHA * c)[None, :] + lam * e[None, :]
    return LEVELS[np.argmin(cost, axis=1)]
```

Với mỗi mức quạt, mã tính tổng chi phí:

> **chi phí = bụi còn lại quanh cột + λ × điện tiêu thụ**

Mức nào có tổng nhỏ nhất thì chọn. **λ** (lam-đa) là "giá điện": λ lớn thì tiếc điện, λ nhỏ thì ưu tiên sạch. Đây là phép tính trực tiếp, không phải học máy; phần AI là con số bụi dự báo đưa vào.

Ví dụ tính bằng chính mã của máy chủ. Ô in đậm là chi phí nhỏ nhất:

| Bụi dự báo | Tắt | 20 % | 40 % | 60 % | 80 % | 95 % |
|---|---|---|---|---|---|---|
| 3 | **3,000** | 3,010 | 3,186 | 3,672 | 4,555 | 5,432 |
| 15 | 15,000 | **14,917** | 14,993 | 15,503 | 16,371 | 17,209 |
| 30 | 30,000 | 29,800 | **29,752** | 30,292 | 31,141 | 31,930 |
| 100 | 100,000 | 99,257 | **98,626** | 99,306 | 100,068 | 100,628 |

Các con số trong một hàng rất gần nhau. Đó là vì mã giả định một cột đứng ngoài trời có gió chỉ giảm được tối đa 5 % lượng bụi quanh nó (`ALPHA = 0.05`, **giả định**, chưa đo).

### Giá điện λ lấy ở đâu

Nguồn: [g2_control_sim.py, dòng 219–224](g2_control_sim.py#L219) · phần tìm λ*

```python
# λ* sao cho bộ tối ưu dùng dự báo tốn đúng điện năng như bộ theo ngưỡng (so sánh ở cùng điện năng)
lo, hi = 1e-3, 1e4
for _ in range(60):
    mid = np.sqrt(lo * hi)
    lo, hi = (mid, hi) if energy(optimal(fc, mid, "lý tưởng")) > energy(thr) else (lo, mid)
LAM = float(np.sqrt(lo * hi))
```

Không ai biết sẵn "giá đúng". Mã dò λ bằng cách chia đôi khoảng tìm kiếm 60 lần, đến khi bộ tối ưu tốn đúng bằng lượng điện của bảng mức cũ. Kết quả là 2,488. Nhờ vậy hai cách được so ở cùng lượng điện, chỉ khác nhau ở độ sạch.

### Luật an toàn bọc ngoài

Nguồn: [server/controller.py, dòng 59–70](../server/controller.py#L59) · `optimal_pwm`

```python
def optimal_pwm(c_hat, prev=None):
    """Mức tối ưu, có vùng trễ ±AUTO_HYST như bảng ngưỡng và chế độ làm sạch tối đa từ MAX_CLEAN_PM."""
    best = lambda c: min(LEVELS, key=lambda p: cost(c)[p])
    if c_hat + (AUTO_HYST if prev == 95 else -AUTO_HYST) >= MAX_CLEAN_PM:
        return 95
    # Mức Tốt (< AUTO_BP[0]) tắt quạt, trễ ±AUTO_HYST như firmware goodOff (control.h)
    if c_hat + (0 if prev is None else -AUTO_HYST if prev == 0 else AUTO_HYST) < AUTO_BP[0]:
        return 0
    up, dn = best(c_hat - AUTO_HYST), best(c_hat + AUTO_HYST)
    if prev is None or prev == 95:
        return best(c_hat)
    return up if up > prev else dn if dn < prev else prev
```

Bản chạy trên máy chủ thêm ba luật do người đặt ra:

- Bụi từ 150 trở lên: chạy 95 %, không tính toán gì nữa.
- Bụi dưới 25: tắt quạt, dù phép tính nói gì. Vì vậy ở hàng "15" trong bảng trên, quạt thật sẽ tắt.
- **Khoảng đệm 3 đơn vị** (`AUTO_HYST`): quạt đang chạy chỉ tắt khi bụi xuống dưới 22, đang tắt chỉ bật khi lên đến 28. Không có khoảng đệm, bụi dao động quanh 25 sẽ làm quạt bật tắt liên tục. Thử trên số liệu trạm 5 phút, khoảng đệm này giảm số lần bật tắt từ 5,4 xuống 2,7 lần mỗi ngày ([g9_hysteresis.py](g9_hysteresis.py)).

---

## 7. Đưa AI vào con chip

XGBoost và bộ tối ưu chạy trên máy tính và cần thời tiết từ Internet. Mất mạng thì cột vẫn phải tự quyết định được. Giải pháp là **thầy dạy trò**: cho "thầy" (XGBoost và bộ tối ưu) giải hàng chục nghìn tình huống, rồi dạy một cây quyết định nhỏ bắt chước đáp án của thầy. Kỹ thuật này có tên là **chưng cất**.

![Thầy trên máy tính, trò trên con chip](figs/ai_distill.png)

*Sơ đồ vẽ theo chế độ tự động trước đây. Vai trò hiện nay của cây này hẹp hơn, xem cuối mục 7.*

### Soạn bài cho trò

Nguồn: [g4_edge_distill.py, dòng 45–51](g4_edge_distill.py#L45) · `dataset`

```python
def dataset(df, lam=LAM):
    """Đặc trưng tại chỗ + nhãn của thầy. lvl = nhãn giờ trước (DEFAULT_LVL ở đầu đoạn liên tục)."""
    y = optimal(D3["pred"](df[D3["FEATS"]]), lam, FILT)
    c = contig_of(df)
    prev = np.where(c, np.r_[DEFAULT_LVL, y[:-1]], DEFAULT_LVL)
    X = np.c_[df.pm_lag0.values, df.pm_d1.values, df.rh.values, df.temp.values, df.index.hour.values, prev]
    return X.astype(np.float32), y, c
```

Dòng `y = optimal(…)` là đáp án của thầy. Dòng `X = …` là sáu thứ mà cột tự biết: bụi hiện tại, bụi thay đổi trong một giờ, độ ẩm, nhiệt độ, giờ trong ngày và mức quạt đang chạy. Trò không được dùng dự báo thời tiết hay dữ liệu trên mạng.

### Thi như ngoài đời

Nguồn: [g4_edge_distill.py, dòng 54–60](g4_edge_distill.py#L54) · `closed_loop_fast`

```python
def closed_loop_fast(arr, X, c):
    """Chạy vòng kín: cột lvl lấy đầu ra của chính cây."""
    X, out, lvl = X.copy(), np.empty(len(X)), DEFAULT_LVL
    for i in range(len(X)):
        X[i, 5] = lvl if c[i] else DEFAULT_LVL
        lvl = out[i] = predict_arrays(arr, X[i])
    return out
```

Một trong sáu manh mối là "mức quạt đang chạy", mà mức đó lại do chính trò chọn ở bước trước. Nếu trò chọn sai một lần, cái sai đi tiếp vào câu hỏi sau. Hàm này cho trò sống với quyết định của mình suốt 6 582 giờ, gọi là **chạy vòng kín**. Cách chấm dễ dãi hơn là lần nào cũng nhắc mức quạt đúng cho trò.

Hồi quy tuyến tính cho thấy hai cách khác nhau thế nào: được nhắc thì đúng 90,8 %, tự lo thì còn 52,4 %.

### Chọn cây to hay nhỏ

Nguồn: [g4_edge_distill.py, dòng 108–116](g4_edge_distill.py#L108) · phần chọn độ sâu

```python
scan = {}
for depth in range(3, 11):
    clf = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=20, random_state=0).fit(Xtr, ytr)
    scan[depth] = {"val_acc_teacher_forced": round(100 * accuracy_score(yva, clf.predict(Xva)), 2),
                   "val_acc_closed_loop": round(100 * accuracy_score(yva, closed_loop_fast(export_arrays(clf), Xva, cva)), 2),
                   "nodes": int(clf.tree_.node_count)}
best = max(v["val_acc_closed_loop"] for v in scan.values())
DEPTH = min(d for d, v in scan.items() if v["val_acc_closed_loop"] >= best - 0.5)  # cây nhỏ nhất trong 0,5 điểm của tốt nhất
clf = DecisionTreeClassifier(max_depth=DEPTH, min_samples_leaf=20, random_state=0).fit(Xtr, ytr)
```

Mã thử cây sâu từ 3 đến 10 câu hỏi, lấy điểm thi thử cao nhất, rồi chọn cây **nhỏ nhất** kém không quá 0,5 điểm. Kết quả là cây sâu 5 với 61 nút. Cây sâu 10 có 359 nút mà điểm thi thử còn thấp hơn một chút (96,38 so với 96,67 %).

### So với các loại mô hình khác

Nguồn: [g7_model_compare.py, dòng 89–100](g7_model_compare.py#L89) · phần huấn luyện các mô hình

```python
lr = LinearRegression().fit(Xtr, ytr)
logit = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(Xtr, ytr)
# Luật đơn giản nhất có ý nghĩa: ngưỡng trên riêng PM2.5 (cây sâu 1 hoặc 2 chỉ dùng cột pm), không xét mức hiện tại
th1 = DecisionTreeClassifier(max_depth=1, random_state=0).fit(Xtr[:, :1], ytr)
th2 = DecisionTreeClassifier(max_depth=2, min_samples_leaf=20, random_state=0).fit(Xtr[:, :1], ytr)
THRESH = {"1": [round(float(t), 2) for t in th1.tree_.threshold if t != -2],
          "2": sorted(round(float(t), 2) for t in th2.tree_.threshold if t != -2)}
cart = DecisionTreeClassifier(max_depth=5, min_samples_leaf=20, random_state=0).fit(Xtr, ytr)
rf = RandomForestClassifier(n_estimators=30, max_depth=8, min_samples_leaf=20, random_state=0, n_jobs=-1).fit(Xtr, ytr)
mlp = make_pipeline(StandardScaler(), MLPClassifier((16, 16), max_iter=600, random_state=0)).fit(Xtr, ytr)
enc = {v: i for i, v in enumerate(LEVELS)}
xg = XGBClassifier(n_estimators=60, max_depth=3, learning_rate=0.2, random_state=0).fit(Xtr, np.vectorize(enc.get)(ytr))
```

*Mô phỏng, chạy vòng kín trên 6 582 giờ. "Đúng" nghĩa là chọn trùng mức với thầy, không phải trùng với một chân lý nào ngoài đời.*

| Mô hình | Đúng mức | Bộ nhớ ước tính |
|---|---|---|
| Lúc nào cũng chọn 40 % | 79,0 % | 1 byte |
| **Một câu hỏi duy nhất: "bụi trên 24,95?"** | **97,3 %** | **4 byte** |
| Hồi quy tuyến tính | 52,4 % | 28 byte |
| Hồi quy logistic | 97,3 % | 132 byte |
| **Cây quyết định sâu 5 (được chọn)** | **97,6 %** | **610 byte** |
| Rừng 30 cây | 97,4 % | 62 520 byte |
| Mạng nơ-ron nhỏ (MLP) | 97,5 % | 1 788 byte |
| XGBoost | 97,9 % | 23 500 byte |

Cây sâu 5 gọn và chạy nhanh, nên hợp với con chip. Nhưng hãy nhìn hàng thứ hai: **một câu hỏi duy nhất đã đúng 97,3 %**. Toàn bộ phần phức tạp thêm vào chỉ được 0,3 điểm. Lý do là thầy thực tế chỉ dùng hai mức, 20 % (21 % số giờ) và 40 % (79 % số giờ), và ranh giới giữa chúng gần như chỉ phụ thuộc vào lượng bụi. Ai trích con số 97,6 % thì nên trích kèm hai hàng đầu bảng.

### Chép cây vào con chip

Nguồn: [g4_edge_distill.py, dòng 72–77](g4_edge_distill.py#L72) · `predict_arrays`

```python
def predict_arrays(a, x):
    """Đúng thuật toán của hàm C: x[f] <= thr → trái. So sánh float32 như trên ESP32-S3."""
    n = 0
    while a["feat"][n] >= 0:
        n = a["left"][n] if np.float32(x[a["feat"][n]]) <= a["thr"][n] else a["right"][n]
    return a["val"][n]
```

Cây được trải thành năm hàng số. Để dùng, con chip bắt đầu ở nút 0, so một manh mối với một ngưỡng, nhảy sang trái hoặc phải, lặp lại đến khi gặp lá. Mã này là bản Python dùng để kiểm tra; script viết sẵn bản tương đương bằng ngôn ngữ C vào tệp `edge_tree.h`.

Một lượt đi thật trong cây đang nạp, với bụi 40, đang chạy 20 %:

1. Bụi ≤ 24,95? Không.
2. Bụi ≤ 25,95? Không.
3. Bụi ≤ 27,25? Không.
4. Mức đang chạy ≤ 30? Đúng.
5. Bụi ≤ 29,35? Không. Đến lá: **40 %**.

Trên con chip, một lượt như vậy mất 1,31 phần triệu giây (**đo thật**).

**Vai trò hiện nay.** Từ khi thiết bị chuyển sang chế độ `hybrid` (mục 9), cây này chỉ còn góp ý khi bụi ở khoảng 25–28: nên bật quạt ngay hay chờ thêm vài giây. Ngoài khoảng đó, mức quạt lấy thẳng từ số đo.

---

## 8. Cây du: đoán bụi sắp tăng

Cây `du` (viết tắt của "dự báo") cũng nằm trong con chip nhưng trả lời câu khác: **trong 15 phút tới, bụi có nhảy lên bậc cao hơn không?** Các bậc chia ở 25, 50, 80 và 150 µg/m³. Nếu có, quạt tăng trước. Cây chỉ được nâng quạt, không được hạ.

### Đề bài và đáp án

Nguồn: [g10_du_bao_bac.py, dòng 38–44](g10_du_bao_bac.py#L38) · `dataset`

```python
def dataset(p):
    X = pd.DataFrame({"pm": p, "d5": p - p.shift(1), "d15": p - p.shift(3)})
    y = p.shift(-H)
    ok = X.notna().all(1) & y.notna()
    X = X[ok].values
    X = np.c_[X, NEXT_BP[band(X[:, 0])] - X[:, 0]].astype(np.float32)
    return X, band(y[ok].values)  # bậc tương lai; nhãn học = clip(bậc tương lai − bậc hiện tại, 0, 2)
```

Bốn manh mối: bụi hiện tại (`pm`), bụi tăng bao nhiêu trong 5 phút (`d5`) và 15 phút (`d15`), và còn cách ngưỡng kế tiếp bao xa (`gap`). Đáp án là bậc bụi 15 phút sau.

### Dạy và chọn cài đặt

Nguồn: [g10_du_bao_bac.py, dòng 110–121](g10_du_bao_bac.py#L110) · `run`

```python
    inc = np.clip(y - now, 0, 2)
    fit = lambda w, d: DecisionTreeClassifier(max_depth=d, min_samples_leaf=20, class_weight={0: 1, 1: w, 2: w},
                                              random_state=0).fit(X[S["tr"]], inc[S["tr"]])
    v = S["va"]
    scan = {}
    for w in (1, 3, 5):
        for d in range(2, 7):
            c = fit(w, d)
            scan[f"w{w}_d{d}"] = {"val_F1": round(f1(now[v], now[v] + c.predict(X[v]), y[v]), 3), "nodes": int(c.tree_.node_count)}
    key = max(scan, key=lambda k: scan[k]["val_F1"])
    w, depth = int(key[1:key.index("_")]), int(key[key.index("_d") + 2:])
    clf = fit(w, depth)
```

Bụi nhảy bậc là chuyện hiếm: 89 lần trong 1 682 thời điểm của phần kiểm tra. Một cây lười sẽ luôn trả lời "không tăng" và vẫn đúng gần 95 %. Để tránh điều đó, `class_weight` cho mỗi lần "có tăng" nặng gấp 3 lần. Mã thử 15 tổ hợp trọng số và độ sâu, chọn theo **F1**, thước đo cân bằng giữa "bắt được nhiều" và "ít báo động nhầm".

Bản được chọn: trọng số 3, sâu 6, 65 nút. Điểm F1 lên xuống không đều giữa các độ sâu, nên việc chọn đúng số 6 có thể có phần may rủi.

### Chấm điểm

Nguồn: [g10_du_bao_bac.py, dòng 62–71](g10_du_bao_bac.py#L62) · `evaluate`

```python
def evaluate(now, pred, fut):
    out = np.maximum(now, pred)
    rise = fut > now
    boost = out > now
    tp = int((boost & rise & (out >= fut)).sum())
    return {"n": int(len(now)), "rises": int(rise.sum()), "caught": tp,
            "recall_pct": round(100 * tp / max(rise.sum(), 1), 1),
            "boosts": int(boost.sum()), "false_boosts": int((boost & ~rise).sum()),
            "false_boost_pct_of_time": round(100 * (boost & ~rise).mean(), 2),
            "E_rel_pct": round(100 * E_REL[out].mean(), 2)}
```

*Số liệu quá khứ, trạm Nhân Chính.*

| Cách đoán | Bắt được trong 89 lần tăng | Nâng thừa |
|---|---|---|
| Vẫn như bây giờ | 0 | 0 |
| Kéo dài xu hướng 15 phút qua | 30 | 51 lần |
| **Cây `du`** | **36 (40,4 %)** | 47 lần |

"Vẫn như bây giờ" không bắt được lần nào, đúng như định nghĩa của nó. Cây `du` bắt được bốn trong mười lần. Trong 83 lần nó nâng quạt, 36 lần đúng, tức chưa đến một nửa. Nó hơn cách kéo dài xu hướng 6 lần, chưa kiểm tra được chênh lệch này có phải do may không.

### Thử với khói nhang

Ngày 21/12, nhóm thắp nhang trong phòng kín dưới 10 m³, ba lượt: có `du`, không `du`, có `du` (**đo thật**).

![Bụi và mức quạt trong ba lượt thử nhang](figs/ex1_phong_R1_R3.png)

*Xanh: bụi. Đỏ: mức quạt. Đường chấm: ngưỡng 25.*

Cây chạy đúng trên thiết bị, nhưng **không bật quạt sớm hơn** cách làm thường. Khói nhang bốc lên trong vài giây, còn cây học từ bụi ngoài trời thay đổi trong 5–15 phút. Lượng bụi tích lũy ở hai lượt có `du` thấp hơn (705 và 648 so với 1 020), nhưng khói ở lượt giữa dày hơn hẳn, nên không thể ghi công cho `du`. Chi tiết: [EX1_ket_qua.md](../experiments/EX1_ket_qua.md).

---

## 9. AI khi chạy thật

Trên máy chủ, [controller.py](../server/controller.py) là chương trình nối tất cả lại.

```mermaid
flowchart TD
  A["Số đo mới từ cột"] --> B{"Số đo mới và<br/>cảm biến không lỗi?"}
  B -->|không| X["Bỏ qua, không gửi lệnh"]
  B -->|có| C["Chọn bậc theo bụi đang đo"]
  C --> D{"Dưới 25?"}
  D -->|đúng| T["Tắt quạt"]
  D -->|sai| E{"XGBoost báo giờ tới<br/>lên bậc cao hơn?"}
  E -->|có| N["Nâng thêm một bậc"]
  E -->|không| G["Giữ theo số đo"]
```

### Dựng lại manh mối từ số đo của cột

Nguồn: [server/controller.py, dòng 94–107](../server/controller.py#L94) · `build_features`

```python
def build_features(hourly_pm25, weather, t_hour):
    """hourly_pm25: [c(t), c(t-1), …, c(t-26)]; weather: dict biến tại giờ t + 'rain3'; t_hour: datetime đầu giờ t (giờ VN)."""
    x = ffill(hourly_pm25)
    nan = float("nan")
    g = lambda k: x[k] if k < len(x) and x[k] is not None else nan
    last6 = [v for v in x[:6] if v is not None]
    tt = t_hour + timedelta(hours=1)
    f = {
        "pm_lag0": g(0), "pm_lag1": g(1), "pm_lag2": g(2), "pm_lag23": g(23),
        "pm_mean6": sum(last6) / len(last6) if len(last6) >= 4 else nan,
        "pm_d1": g(0) - g(1),
        "hour_sin": math.sin(2 * math.pi * tt.hour / 24), "hour_cos": math.cos(2 * math.pi * tt.hour / 24),
        "mon_sin": math.sin(2 * math.pi * (tt.month - 1) / 12), "mon_cos": math.cos(2 * math.pi * (tt.month - 1) / 12),
    }
```

Hàm này phải tạo ra đúng 20 manh mối như lúc dạy, theo cùng một cách tính. Thiếu chỗ nào thì để `nan`.

### Hỏi mô hình đã lưu

Nguồn: [server/controller.py, dòng 145–151](../server/controller.py#L145) · `Forecaster.predict`

```python
    def predict(self, f):
        import numpy as np
        import xgboost as xgb
        assert set(f) == set(self.feats), set(f) ^ set(self.feats)
        y = float(self.model.predict(xgb.DMatrix(np.array([[f[k] for k in self.feats]]), feature_names=self.feats),
                                    iteration_range=(0, self.n_trees))[0])
        return math.expm1(y) if self.log else y
```

Dòng `assert` kiểm tra tên các manh mối có khớp với lúc dạy không; lệch là dừng ngay. Dòng cuối đổi logarit trở lại thành số bụi thường.

Việc đổi ngược từ logarit làm dự báo hơi thấp, trung bình thấp hơn thật 1,58 µg/m³. Vì vậy kết quả được nhân thêm hệ số 1,0437, tính trên phần kiểm định. Sau khi sửa, độ lệch trung bình còn +0,57.

### Quyết định

Nguồn: [server/controller.py, dòng 154–176](../server/controller.py#L154) · `hybrid_band, hybrid_decision`

```python
def hybrid_band(prev, pm):
    """Tăng ngay khi chạm ngưỡng. Trễ 3 khi giảm, riêng mức Tốt luôn tắt."""
    band = pm_band(pm)
    if band == 0 or prev is None or band >= prev:
        return band
    return min(prev, pm_band(pm + AUTO_HYST))


def hybrid_decision(last, prev, forecast, now):
    if not last or not 0 <= now - last["recv"] <= MAX_RECV_AGE or not -60 <= now - last["ts"] <= 300:
        return {"action": "skip: thiếu bản tin mới"}, None
    raw = last["pm25"]
    if int(last["flags"] or 0) & 3 or raw is None or not math.isfinite(raw) or not 0 <= raw < 65535:
        return {"action": "skip: lỗi quạt hoặc PMS cửa hút"}, None
    pm = cal(raw)
    band = hybrid_band(prev, pm)
    target = band
    # Mức 95 dành cho bụi cao tại chỗ. Dự báo không được bật quạt khi không khí tốt.
    if 0 < band < 3 and forecast is not None and forecast >= AUTO_BP[band]:
        target += 1
    return {"action": "send", "seq": last["seq"], "pm25_latest": round(pm, 1),
            "drive": round(pm, 1), "level": band, "pwm": HYBRID_PWM[target],
            "reason": "good_off" if not band else "forecast_boost" if target > band else "measured"}, band
```

Đây là chế độ **hybrid** ("lai"): số đo quyết định chính, AI góp ý.

- Bậc bụi 0–4 ứng với tắt, 40, 60, 80, 95 %. Bụi tăng thì lên bậc ngay, bụi giảm thì chờ thấp hơn ngưỡng 3 đơn vị mới xuống.
- AI chỉ được nâng **một** bậc, chỉ khi quạt đang ở bậc 1 hoặc 2. Nó không được bật quạt khi không khí đang tốt, cũng không được tự đẩy lên 95 %.
- Thiếu số đo mới hoặc cảm biến lỗi thì không gửi lệnh.

AI bị giới hạn chặt vì dự báo có thể sai. Sai theo hướng "chạy hơi mạnh" chỉ tốn chút điện.

### Chạy thật thì sao

Nhật ký của máy chủ từ 03/12 đến 20/12 có 622 dòng, phần lớn là "bỏ qua vì không có số đo mới" (430 dòng), do cột không bật liên tục. Đọc nhật ký còn thấy:

- **Ở chế độ hybrid, chưa có lần nào AI thực sự nâng quạt.** Mọi quyết định đã ghi đều theo số đo.
- **223 trên 226 lần dự báo thiếu manh mối "giờ này hôm qua"**, vì cột chưa chạy đủ một ngày liền. Lúc dạy, máy chưa bao giờ gặp trường hợp thiếu như vậy, nên sai số 14,05 chưa đại diện cho lúc chạy thật.

### Thử chế độ hybrid trên máy tính

Vì chưa có đủ thời gian chạy thật, nhóm cho hybrid "sống lại" 6 582 giờ của phần kiểm tra bằng [g11_hybrid_sim.py](g11_hybrid_sim.py). Bảng V3 (tắt/40/40/40/95 %) là cách chạy tiết kiệm mà nhóm từng chọn.

*Mô phỏng. Điện tính theo phần trăm của chạy tối đa. Mức giảm bụi tính bằng µg/m³ trên nền trung bình 49,7.*

| Cách chạy | Điện | Giảm bụi nếu η ngày 14/12 đúng | Giảm bụi nếu η ngày 16/12 đúng |
|---|---|---|---|
| Bảng cũ 20/40/60/80/95 | 21,1 % | 0,732 | 1,144 |
| Bảng V3 0/40/40/40/95 | **9,0 %** | **0,736** | 0,746 |
| Hybrid, chỉ theo số đo | 21,4 % | 0,697 | 1,127 |
| Hybrid có XGBoost | 22,1 % | 0,696 | **1,145** |

- **Hybrid có đáng tiền điện không** thì tùy lần đo màng lọc nào đúng. Theo lần 14/12, nó tốn điện gấp 2,5 lần V3 mà lọc kém hơn chút ít. Theo lần 16/12, nó lọc được nhiều hơn khoảng một nửa.
- **XGBoost** nâng quạt ở 183 giờ (2,8 %) và đoán đúng 60 % số đó. Bụi giảm thêm nhiều nhất 0,02 µg/m³, không đáng kể.
- **Cây `du`** được thử riêng trên 7 ngày số liệu 5 phút: nâng quạt ở 1 % thời gian, lợi ích cũng gần bằng không.

---

## 10. Kết quả tổng hợp

### AI đã làm được gì

| Việc | Kết quả | Loại số |
|---|---|---|
| Dự báo bụi một giờ | Sai số giảm 11,5 % so với "vẫn như bây giờ", hơn thật chứ không do may | Số liệu quá khứ |
| Dự báo 6 giờ | Sai số giảm tới 30 % (GRU) | Số liệu quá khứ |
| Thu gọn AI vào con chip | 610 byte, 1,31 phần triệu giây mỗi lần, trùng 97,6 % với thầy | Bộ nhớ ước tính, tốc độ đo thật, độ trùng mô phỏng |
| Đoán bụi nhảy bậc trong 15 phút | Bắt được 36 trên 89 lần | Số liệu quá khứ |

### Con số tiết kiệm điện: cần đọc kỹ

**S_E** là phần trăm điện bớt được khi vẫn giữ nguyên độ sạch. Cùng một bộ tối ưu, con số này thay đổi rất nhiều theo thứ đem ra so. Tất cả đều là **mô phỏng**, dùng η ngày 14/12:

| So với | Dùng dự báo AI | Dùng "vẫn như bây giờ" |
|---|---|---|
| Bảng cũ 20/40/60/80/95 | 68,7 % | 68,7 % |
| Bảng 20/40/40/40/95 | 14,8 % | 14,7 % |
| Bảng V3, cùng quy tắc tắt quạt | 17,1 % | −1,1 % |

- **68,7 % không phải công của AI.** Có AI hay không, kết quả như nhau. Phần tiết kiệm đến từ việc bỏ mức 60 và 80 %, hai mức mà theo lần đo 14/12 tốn điện nhưng lọc không hơn 40 %.
- **17,1 %** là chỗ AI tạo ra khác biệt, nhờ quyết định tắt quạt đúng lúc hơn. Nhưng nó giả định quạt không có phần điện hao cố định. Nếu phần đó bằng 10 % công suất tối đa, mức tiết kiệm còn 7,3 %; bằng 30 % thì còn 1,7 %.
- Các con số này là của **bộ tối ưu**. Thiết bị hiện chạy hybrid, nên không dùng chúng để nói về hệ thống đang chạy.

### Những điều chưa chắc

1. **Hiệu suất lọc ở mức 95 % có hai số đo trái nhau:** 0,37 (ngày 14/12) và 0,81 (ngày 16/12, chỉ dựa trên 3 bản tin). Số nào đúng sẽ quyết định nên chạy 40 % hay mạnh hơn.
2. **Chưa đo điện của quạt.** Mọi con số điện đều là giả định.
3. **Con số 5 % (α) chưa đo.** Nó quyết định độ lớn của mọi mức giảm bụi trong mô phỏng.
4. **Cảm biến của cột chưa được hiệu chỉnh chắc chắn.** Số đo thô đang được nhân 0,30, trong khi lần so ngày 16/12 cho ra 0,14.
5. **Máy học bụi ở một trạm, giờ một lần.** Cột đặt nơi khác và đo mỗi giây, nên có thể gặp tình huống máy chưa từng thấy.

### Nên làm gì tiếp

- Đo lại hiệu suất lọc ở đủ sáu mức quạt, mỗi mức ít nhất ba lần, theo thứ tự ngẫu nhiên.
- Gắn dụng cụ đo điện cho quạt.
- Cho cột chạy liền nhiều ngày, để máy có đủ manh mối và để xem AI có lần nào nâng quạt đúng lúc không.
- Chấm lại XGBoost trong điều kiện thiếu "giờ này hôm qua". Việc này làm được ngay trên máy tính.

---

## 11. Tra cứu

### Các tệp và hàm chính

| Hàm | Vị trí | Việc |
|---|---|---|
| `get` | [fetch_d1.py:17](../server/fetch_d1.py#L17) | Tải một địa chỉ web, lỗi thì thử lại |
| `openaq` | [fetch_d1.py:40](../server/fetch_d1.py#L40) | Tải và gộp số liệu bụi |
| `openmeteo` | [fetch_d1.py:71](../server/fetch_d1.py#L71) | Tải số liệu thời tiết theo từng năm |
| `metrics` | [d3_baseline.py:68](d3_baseline.py#L68) | Chấm điểm dự báo: MAE, RMSE, R² |
| `fit` | [d3_baseline.py:74](d3_baseline.py#L74) | Dạy XGBoost dự báo một giờ |
| `windows` | [g2_rnn.py:58](g2_rnn.py#L58) | Cắt số liệu thành các đoạn 24 giờ |
| `RNN` | [g2_rnn.py:71](g2_rnn.py#L71) | Khuôn của mạng LSTM và GRU |
| `train` | [g2_rnn.py:96](g2_rnn.py#L96) | Vòng học của mạng nơ-ron |
| `features` | [g2_horizons.py:44](g2_horizons.py#L44) | Dựng manh mối cho dự báo 1, 3, 6, 24 giờ |
| `fit_xgb` | [g2_horizons.py:75](g2_horizons.py#L75) | Dạy XGBoost cho từng khoảng dự báo |
| `run_rnn` | [g2_horizons.py:126](g2_horizons.py#L126) | Dạy và chấm LSTM, GRU cho từng khoảng |
| `load` | [g6_lane_b.py:29](g6_lane_b.py#L29) | Đọc số liệu 5 phút của trạm Nhân Chính |
| `features` | [g6_lane_b.py:48](g6_lane_b.py#L48) | Dựng manh mối cho dự báo 15 và 30 phút |
| `block_boot` | [g6_lane_b.py:74](g6_lane_b.py#L74) | Tính khoảng tin cậy theo ngày |
| `cadr` | [g2_control_sim.py:133](g2_control_sim.py#L133) | Tính lượng không khí sạch theo mức quạt |
| `evaluate` | [g2_control_sim.py:143](g2_control_sim.py#L143) | Chấm một cách chạy quạt: điện, độ sạch, số lần đổi mức |
| `optimal` | [g2_control_sim.py:209](g2_control_sim.py#L209) | Chọn mức quạt có chi phí nhỏ nhất |
| `dataset` | [g4_edge_distill.py:45](g4_edge_distill.py#L45) | Lấy đáp án của thầy và manh mối cho trò |
| `closed_loop_fast` | [g4_edge_distill.py:54](g4_edge_distill.py#L54) | Cho cây chạy vòng kín |
| `export_arrays` | [g4_edge_distill.py:64](g4_edge_distill.py#L64) | Trải cây thành năm hàng số |
| `predict_arrays` | [g4_edge_distill.py:72](g4_edge_distill.py#L72) | Đi trong cây đã trải |
| `header_c` | [g4_edge_distill.py:80](g4_edge_distill.py#L80) | Viết cây thành tệp cho con chip |
| `closed_loop` | [g7_model_compare.py:77](g7_model_compare.py#L77) | Cho các mô hình khác chạy vòng kín |
| `metrics` | [g7_model_compare.py:42](g7_model_compare.py#L42) | Chấm điểm chọn mức quạt |
| `dataset` | [g10_du_bao_bac.py:38](g10_du_bao_bac.py#L38) | Đề bài và đáp án của cây `du` |
| `evaluate` | [g10_du_bao_bac.py:62](g10_du_bao_bac.py#L62) | Đếm lần bắt được và lần nâng thừa |
| `run` | [g10_du_bao_bac.py:104](g10_du_bao_bac.py#L104) | Dạy, chọn cài đặt và chấm cây `du` |
| `cost` | [controller.py:50](../server/controller.py#L50) | Tính chi phí của từng mức quạt |
| `optimal_pwm` | [controller.py:59](../server/controller.py#L59) | Bộ tối ưu kèm luật an toàn, dùng để đối chứng |
| `build_features` | [controller.py:94](../server/controller.py#L94) | Dựng manh mối từ số đo của cột |
| `fetch_weather` | [controller.py:115](../server/controller.py#L115) | Lấy thời tiết hiện tại từ mạng |
| `Forecaster` | [controller.py:136](../server/controller.py#L136) | Mở mô hình XGBoost đã lưu và hỏi dự báo |
| `hybrid_band` | [controller.py:154](../server/controller.py#L154) | Chọn bậc theo số đo |
| `hybrid_decision` | [controller.py:162](../server/controller.py#L162) | Quyết định cuối cùng của chế độ hybrid |
| `send` | [controller.py:233](../server/controller.py#L233) | Gửi lệnh quạt |
| `part_a` | [g11_hybrid_sim.py:90](g11_hybrid_sim.py#L90) | Mô phỏng hybrid với XGBoost theo giờ |
| `part_b` | [g11_hybrid_sim.py:143](g11_hybrid_sim.py#L143) | Mô phỏng hybrid với cây `du` theo bước 5 phút |

Một số tệp là script chạy thẳng từ trên xuống, nên có những bước không nằm trong hàm nào.

### Từ điển nhỏ

| Từ | Nghĩa |
|---|---|
| Mô hình | Bộ luật máy tự tìm ra sau khi học |
| Đặc trưng | Manh mối đưa cho máy |
| Nhãn | Đáp án đúng đi kèm mỗi ví dụ |
| Siêu tham số | Cài đặt do người chọn trước khi máy học |
| Huấn luyện, kiểm định, kiểm tra | Học, thi thử, thi thật |
| Quá khớp | Thuộc lòng bài cũ, làm kém bài mới |
| Rò rỉ dữ liệu | Lỡ cho máy xem trước đáp án |
| Persistence | Đoán "vẫn như bây giờ" |
| RMSE, MAE | Hai cách đo độ sai của dự báo |
| Khoảng tin cậy | Vùng chứa giá trị thật với độ chắc 95 %. Nếu chứa số 0 thì chưa kết luận được là có khác biệt |
| Bootstrap | Bốc lại số liệu nhiều lần để xem kết quả có vững không |
| Chưng cất | Dạy mô hình nhỏ bắt chước mô hình lớn |
| Vòng kín | Mô hình chịu hậu quả của quyết định trước đó của chính nó |
| η | Phần bụi màng lọc giữ lại được, từ 0 đến 1 |
| CADR | Lượng không khí sạch tạo ra |
| λ | "Giá điện" trong bộ tối ưu |
| α | Phần bụi quanh cột giảm được khi chạy tối đa với màng lọc hoàn hảo |
| S_E | Phần trăm điện tiết kiệm ở cùng độ sạch |

### Chạy lại

Đứng ở thư mục gốc của dự án. Lệnh kiểm tra nhanh, không ghi đè kết quả:

```bash
.venv/bin/python analysis/g10_du_bao_bac.py --selftest
```

```bash
.venv/bin/python analysis/g11_hybrid_sim.py --selftest
```

Tính lại phần phân tích dữ liệu và mô hình dự báo:

```bash
.venv/bin/python analysis/eda_d2.py
```

```bash
.venv/bin/python analysis/d3_baseline.py
```

> **Cẩn thận:** hai lệnh cuối ghi đè tệp kết quả, hình vẽ và (với `d3_baseline.py`) cả mô hình mà máy chủ đang dùng. Các script `g2_rnn.py`, `g2_horizons.py`, `g2_control_sim.py`, `g4_edge_distill.py` và `g7_model_compare.py` đều gọi lại `d3_baseline.py`, nên cũng ghi đè. Sao lưu `analysis/` trước khi chạy.
