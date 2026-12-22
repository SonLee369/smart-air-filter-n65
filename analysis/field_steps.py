"""Bậc quạt ngoài hiện trường qua LoRa (16/12/2026, nút giao): η theo mức quạt từ gói telemetry 1 phút/gói.

Lịch lệnh: data/field_steps_20261216.log (thứ tự ngẫu nhiên, 240 s/bậc). Gói: data/telemetry.jsonl.
Bỏ gói trong 60 s đầu mỗi bậc (slew 5 %/s + thay khí khoang), η = 1 − a·ra/vào với a = 1,154 (L5, qua gốc).
Gói là số đọc tức thời → η mỗi bậc = 1 − a·mean(ra)/mean(vào) (trung bình rồi mới chia, như L6).
Chạy: .venv/bin/python analysis/field_steps.py [--selftest]
"""
import json, sys
import pandas as pd

A = 1.154
SKIP_S = 60


def steps(*logs):  # nhiều log nối tiếp nhau (đo bù) → lượt đánh số tiếp
    rows = [l.split() for log in logs for l in open(log) if l[:4].isdigit() and " pwm " in l]
    s = pd.DataFrame({"t0": pd.to_datetime([r[0] for r in rows]), "pwm": [int(r[2]) for r in rows]})
    s["t1"] = s.t0.shift(-1).fillna(s.t0.iloc[-1] + pd.Timedelta(seconds=240)).clip(upper=s.t0 + pd.Timedelta(seconds=240))
    s["round"] = s.groupby("pwm").cumcount() + 1
    return s


def packets(path, t_min):
    out = []
    for l in open(path):
        t, _, j = l.split(" ", 2)
        if t[:19] < t_min: continue
        d = json.loads(j); d["t"] = pd.Timestamp(t[:19]); out.append(d)
    return pd.DataFrame(out)


def analyse(s, p):
    res = []
    for _, st in s.iterrows():
        w = p[(p.t >= st.t0 + pd.Timedelta(seconds=SKIP_S)) & (p.t < st.t1)].dropna(subset=["pm25", "pm25_out"])
        w = w[(w.pwm - st.pwm * 0.95).abs() <= 2]  # bỏ gói có mức quạt khác lệnh (nút khởi động lại → thủ công 0 %)
        cin, cout = w.pm25.mean(), w.pm25_out.mean()
        res.append({"pwm": st.pwm, "round": st["round"], "n": len(w), "in": cin, "out": cout,
                    "rpm": w.rpm.mean(), "eta": 1 - A * cout / cin if len(w) else float("nan")})
    r = pd.DataFrame(res)
    g = r.groupby("pwm").agg(eta=("eta", "mean"), eta_min=("eta", "min"), eta_max=("eta", "max"),
                             n=("n", "sum"), rpm=("rpm", "mean"), c_in=("in", "mean"))
    return r, g


def selftest():
    s = pd.DataFrame({"t0": pd.to_datetime(["2026-01-01 00:00", "2026-01-01 00:04"]), "pwm": [0, 40]})
    s["t1"] = s.t0.shift(-1).fillna(s.t0.iloc[-1] + pd.Timedelta(seconds=240)); s["round"] = 1
    t = pd.date_range("2026-01-01 00:00:30", periods=8, freq="60s")
    p = pd.DataFrame({"t": t, "pm25": 30.0, "pm25_out": [26] * 4 + [13] * 4, "rpm": 0, "pwm": [0] * 4 + [38] * 4})
    r, g = analyse(s, p)
    assert list(r.n) == [3, 3], r.n.tolist()            # gói ở 00:00:30 và 00:04:30 bị bỏ (< 60 s)
    assert abs(g.eta[40] - (1 - A * 13 / 30)) < 1e-9
    print("selftest OK")


if __name__ == "__main__":
    if "--selftest" in sys.argv: selftest(); sys.exit()
    s = steps(*(sys.argv[1:] or ["data/field_steps_20261216.log"]))
    p = packets("data/telemetry.jsonl", s.t0.min().strftime("%Y-%m-%dT%H:%M:%S"))
    r, g = analyse(s, p)
    print(r.round(3).to_string(index=False)); print(); print(g.round(3).to_string())
    json.dump({"a": A, "skip_s": SKIP_S, "steps": r.round(4).to_dict("records"), "by_pwm": g.round(4).reset_index().to_dict("records")},
              open("analysis/field_steps_results.json", "w"), ensure_ascii=False, indent=1, default=str)
