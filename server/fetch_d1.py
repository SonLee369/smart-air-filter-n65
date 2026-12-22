"""D1: tải PM2.5 theo giờ của trạm Đại sứ quán Hoa Kỳ – Hà Nội (OpenAQ location 7441, nguồn AirNow DoS)
và thời tiết theo giờ của Open-Meteo tại cùng tọa độ. Chạy lại được; file đã có thì bỏ qua.

  python3 server/fetch_d1.py
Kết quả trong data/raw/ (xem data/raw/README.md).
"""
import csv, gzip, io, json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "raw")
S3 = "https://openaq-data-archive.s3.amazonaws.com"
LOC = 7441
LAT, LON = 21.021939, 105.818806  # tọa độ trạm theo OpenAQ (7 Láng Hạ)
HOURLY = "temperature_2m,relative_humidity_2m,dew_point_2m,precipitation,surface_pressure,wind_speed_10m,wind_direction_10m,cloud_cover,boundary_layer_height"


def get(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except Exception as e:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def list_keys(prefix):
    keys, token = [], None
    while True:
        q = f"{S3}/?list-type=2&prefix={prefix}" + (f"&continuation-token={urllib.parse.quote(token)}" if token else "")
        x = get(q).decode()
        keys += re.findall(r"<Key>([^<]+)</Key>", x)
        m = re.search(r"<NextContinuationToken>([^<]+)</NextContinuationToken>", x)
        if not m:
            return keys
        token = m.group(1)


def openaq():
    d = os.path.join(ROOT, f"openaq_{LOC}")
    os.makedirs(d, exist_ok=True)
    keys = list_keys(f"records/csv.gz/locationid={LOC}/")
    todo = [k for k in keys if not os.path.exists(os.path.join(d, os.path.basename(k)))]
    print(f"OpenAQ {LOC}: {len(keys)} file, cần tải {len(todo)}", flush=True)

    def one(k):
        data = get(f"{S3}/{k}")
        with open(os.path.join(d, os.path.basename(k)), "wb") as f:
            f.write(data)
    with ThreadPoolExecutor(8) as ex:
        for i, _ in enumerate(ex.map(one, todo), 1):
            if i % 500 == 0:
                print(f"  {i}/{len(todo)}", flush=True)

    # Gộp thành một CSV: datetime (giờ địa phương, có offset), parameter, value. Bỏ trùng theo (datetime, parameter).
    rows = {}
    for fn in sorted(os.listdir(d)):
        with gzip.open(os.path.join(d, fn), "rt", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                rows[(r["datetime"], r["parameter"])] = (r["datetime"], r["parameter"], r["units"], r["value"])
    out = os.path.join(ROOT, f"openaq_{LOC}_hanoi_us_embassy.csv")
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["datetime", "parameter", "units", "value"])
        w.writerows(sorted(rows.values()))
    print(f"-> {os.path.relpath(out)}: {len(rows)} dòng", flush=True)
    return min(k[0] for k in rows)[:10], max(k[0] for k in rows)[:10]


def openmeteo(start, end):
    out = os.path.join(ROOT, "openmeteo_hanoi_hourly.csv")
    header, lines = None, []
    for y in range(int(start[:4]), int(end[:4]) + 1):  # theo từng năm để mỗi yêu cầu nhỏ
        s = max(start, f"{y}-01-01"); e = min(end, f"{y}-12-31")
        url = (f"https://archive-api.open-meteo.com/v1/archive?latitude={LAT}&longitude={LON}"
               f"&start_date={s}&end_date={e}&hourly={HOURLY}&timezone=Asia%2FBangkok&format=csv")
        text = get(url).decode().splitlines()
        i = next(n for n, l in enumerate(text) if l.startswith("time,"))  # bỏ khối thông tin vị trí ở đầu
        header = text[i]
        lines += [l for l in text[i + 1:] if l]
        print(f"  Open-Meteo {y}: {len(text) - i - 1} giờ", flush=True)
        time.sleep(1)
    with open(out, "w") as f:
        f.write(header + "\n" + "\n".join(lines) + "\n")
    print(f"-> {os.path.relpath(out)}: {len(lines)} dòng", flush=True)


if __name__ == "__main__":
    import urllib.parse
    s, e = openaq()
    openmeteo(s, e)
