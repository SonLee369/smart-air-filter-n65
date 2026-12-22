"""Tóm tắt nhanh một file log của log_serial.py: lỗ hổng thời gian, độ đầy dữ liệu từng cột, RPM theo mức PWM,
reset (#BOOT), LoRa và #STAT cuối. Chạy: python3 server/check_log.py data/node_....csv
"""
import csv, statistics as st, sys

f = sys.argv[1]
lines = open(f).read().splitlines()
logs = [l for l in lines if l.startswith("#")]
rows = list(csv.DictReader(l for l in lines if not l.startswith("#")))
t = [float(r["pc_unix"]) for r in rows]
gaps = [b - a for a, b in zip(t, t[1:])]
print(f"{f}: {len(rows)} dòng / {t[-1] - t[0]:.0f} s; khoảng cách max {max(gaps):.2f} s; lỗ > 2 s: {sum(g > 2 for g in gaps)}")

for c in ("pm1", "pm25", "pm10", "pm25_out", "co_mv", "temp_c", "rh"):
    v = [float(r[c]) for r in rows if r[c] != ""]
    print(f"  {c:9} {len(v):5}/{len(rows)}" + (f"  min {min(v):g}  trung vị {st.median(v):g}  max {max(v):g}" if v else ""))

print("RPM theo PWM (bỏ 10 s đầu mỗi mức cho quạt ổn định):")
level, since = None, 0
by = {}
for r in rows:
    p = int(r["pwm"])
    if p != level:
        level, since = p, float(r["pc_unix"])
    if float(r["pc_unix"]) - since >= 10:
        by.setdefault(p, []).append(int(r["rpm"]))
for p in sorted(by):
    v = by[p]
    if len(v) >= 5:
        print(f"  pwm {p:3}%: n {len(v):4}  trung vị {st.median(v):6.0f}  min {min(v):6}  max {max(v):6}  độ lệch chuẩn {st.pstdev(v):6.0f}")

boots = [l for l in logs if "#BOOT" in l]
lora = [l.split(" ", 1)[1] for l in logs if "#LORA," in l]
acked = sum(l.split(",")[2] == "1" for l in lora)
rssi = [float(l.split(",")[5]) for l in lora if l.split(",")[2] == "1"]
print(f"Reset (#BOOT): {len(boots)};  mất cổng: {sum('port lost' in l for l in logs)}")
print(f"LoRa: {acked}/{len(lora)} ACK" + (f";  RSSI {min(rssi):g}…{max(rssi):g} dBm" if rssi else ""))
stat = [l for l in logs if "#STAT" in l]
if stat:
    print("STAT cuối:", stat[-1].split(" ", 1)[1])
other = [l for l in logs if not any(k in l for k in ("#LORA,", "#STAT", "#PC cmd", "#OK fan"))]
if other:
    print("Dòng log khác:"); [print("  ", l) for l in other[:15]]
