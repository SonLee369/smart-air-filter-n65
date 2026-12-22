"""Bài R2 – cự ly LoRa: PDR, RSSI, SNR theo điểm đo, từ data/telemetry.jsonl và phiếu data/do_tay/r2_diem_do.csv.

PDR mỗi điểm = số gói gateway nhận / (seq lớn nhất − seq nhỏ nhất + 1) trong khung giờ của điểm đó.
Suy hao đo = P_t + G_t + G_r − RSSI (P_t = 14 dBm, G = 2 dBi mỗi đầu [GIẢ ĐỊNH như mục 2.6.2]), so với Okumura–Hata (h_b, h_m như 2.6.2).
Chạy: .venv/bin/python analysis/r2_range.py [--selftest] [phiếu.csv]
Ra: analysis/r2_range_results.json
"""
import json
import math
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SHEET = os.path.join(ROOT, "data", "do_tay", "r2_diem_do.csv")
PT, GT, GR, F, HB, HM = 14, 2, 2, 433.92, 10, 1.5


def hata(d_m):
    a = (1.1 * math.log10(F) - 0.7) * HM - (1.56 * math.log10(F) - 0.8)
    return 69.55 + 26.16 * math.log10(F) - 13.82 * math.log10(HB) - a + (44.9 - 6.55 * math.log10(HB)) * math.log10(d_m / 1000)


def load_tel(path=os.path.join(ROOT, "data", "telemetry.jsonl")):
    rows = []
    for line in open(path, encoding="utf-8", errors="ignore"):
        try:
            t, topic, js = line.split(" ", 2)
            if topic.endswith("/telemetry"):
                d = json.loads(js)
                rows.append({"t": pd.Timestamp(t[:19]), "seq": d["seq"], "rssi": d.get("rssi"), "snr": d.get("snr")})
        except (ValueError, KeyError):
            continue
    return pd.DataFrame(rows)


def per_point(tel, pts):
    out = []
    for _, p in pts.iterrows():
        w = tel[(tel.t >= pd.Timestamp(p.bat_dau)) & (tel.t <= pd.Timestamp(p.ket_thuc))]
        n = len(w)
        exp = int(w.seq.max() - w.seq.min() + 1) if n else 0
        rssi = float(w.rssi.median()) if n else None
        out.append({"diem": p.diem, "d_m": float(p.khoang_cach_m), "nhin_thang": p.nhin_thang, "sf": int(p.sf), "n_rx": n,
                    "pdr_pct": round(100 * n / exp, 1) if exp else 0.0, "rssi_med": rssi,
                    "snr_med": float(w.snr.median()) if n else None,
                    "path_loss_meas_dB": round(PT + GT + GR - rssi, 1) if rssi is not None else None,
                    "path_loss_hata_dB": round(hata(p.khoang_cach_m), 1)})
    return out


def selftest():
    tel = pd.DataFrame({"t": pd.date_range("2026-01-01 09:00", periods=10, freq="25s"), "seq": [1, 2, 3, 5, 6, 7, 8, 9, 10, 11],
                        "rssi": -90.0, "snr": 5.0})
    pts = pd.DataFrame([{"diem": "A", "khoang_cach_m": 1000, "nhin_thang": "co", "sf": 9,
                         "bat_dau": "2026-01-01 09:00", "ket_thuc": "2026-01-01 09:10"}])
    r = per_point(tel, pts)[0]
    assert r["n_rx"] == 10 and r["pdr_pct"] == 90.9 and abs(r["path_loss_hata_dB"] - 124.7) < 0.1
    print("selftest OK")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    pts = pd.read_csv(args[0] if args else SHEET, comment="#").dropna(subset=["bat_dau", "ket_thuc"])
    R = {"points": per_point(load_tel(), pts)}
    json.dump(R, open(os.path.join(HERE, "r2_range_results.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(R, ensure_ascii=False, indent=1))
