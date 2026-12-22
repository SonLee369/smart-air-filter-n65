"""Mô phỏng Monte Carlo mạng LoRa nhiều nút trên một kênh SF9 (mục 2.11.4), đối chiếu với công thức ALOHA (mục 2.6.5).

Mô hình: N nút phát gói 30 byte (226,3 ms) mỗi τ giây, pha ngẫu nhiên và dao động ±10 % khoảng gửi
(đồng hồ các nút không đồng bộ). Gateway trả ACK 6 byte (123,9 ms) sau 13 ms cho mỗi gói thu được và
không thu được trong lúc phát (bán song công). Một gói mất khi chồng lên gói khác hoặc lên ACK của gateway.
Hai biến thể: không bắt giữ (bi quan) và có bắt giữ: gói vẫn thu được nếu mạnh hơn mọi gói chồng ≥ 6 dB
[GIẢ ĐỊNH: RSSI mỗi nút cố định, phân bố đều −120…−80 dBm; ngưỡng 6 dB theo tỉ số loại nhiễu cùng kênh của SX127x].

Chạy: .venv/bin/python analysis/lora_multinode.py [--selftest]
→ analysis/lora_multinode_results.json, analysis/figs/lora_multinode.png
"""
import json
import math
import os
import sys

import numpy as np

T_UP, T_ACK, T_TURN = 0.2263, 0.1239, 0.013
CAPTURE_DB = 6.0
HERE = os.path.dirname(os.path.abspath(__file__))


def simulate(n, tau, hours=6.0, capture=False, seed=0, ack=True, cmd_period=None):
    """Trả về PDR (tỉ lệ gói được gateway thu) của N nút.
    ack=False: gói lên không cần xác nhận; cmd_period: gateway phát thêm một gói lệnh 6 byte cho mỗi nút sau mỗi cmd_period giây."""
    rng = np.random.default_rng(seed)
    horizon = hours * 3600
    rssi = rng.uniform(-120, -80, n)
    starts, owner = [], []
    for k in range(n):
        t = rng.uniform(0, tau)
        while t < horizon:
            starts.append(t)
            owner.append(k)
            t += tau * rng.uniform(0.9, 1.1)
    order = np.argsort(starts)
    s = np.asarray(starts)[order]
    o = np.asarray(owner)[order]
    e = s + T_UP
    ok = np.zeros(len(s), bool)
    ack_busy = []  # các khoảng gateway đang phát ACK
    cmd = np.sort(np.concatenate([np.arange(rng.uniform(0, cmd_period), horizon, cmd_period) for _ in range(n)])) if cmd_period else np.array([])
    for i in range(len(s)):
        # các gói chồng lên gói i (danh sách đã sắp theo thời điểm bắt đầu)
        j0 = np.searchsorted(s, s[i] - T_UP, "right")
        j1 = np.searchsorted(s, e[i], "left")
        others = [j for j in range(j0, j1) if j != i]
        if others:
            if not capture or any(rssi[o[i]] - rssi[o[j]] < CAPTURE_DB for j in others):
                continue
        if any(a < e[i] and s[i] < b for a, b in ack_busy[-3:]):
            continue
        k = np.searchsorted(cmd, s[i] - T_ACK)
        if k < len(cmd) and cmd[k] < e[i]:  # gateway đang phát gói lệnh
            continue
        ok[i] = True
        if ack:
            ack_busy.append((e[i] + T_TURN, e[i] + T_TURN + T_ACK))
    return float(ok.mean()) if len(ok) else 1.0


def aloha(n, tau):
    return math.exp(-2 * n * (T_UP + T_ACK) / tau)


def selftest():
    assert simulate(1, 25, hours=1) == 1.0, "một nút phải có PDR 100 %"
    for n, tau in [(5, 60), (10, 120)]:
        sim, th = simulate(n, tau, hours=24), aloha(n, tau)
        assert abs(sim - th) < 0.03, (n, tau, sim, th)
    assert simulate(10, 25, capture=True, hours=6) > simulate(10, 25, hours=6)
    assert simulate(10, 25, ack=False) > simulate(10, 25), "bỏ ACK phải tăng PDR"
    assert simulate(10, 60, cmd_period=300) <= simulate(10, 60), "thêm lệnh xuống không thể tăng PDR"
    print("selftest OK")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ns = list(range(1, 21))
    res = {"model": __doc__.split("\n\n")[1], "T_up_s": T_UP, "T_ack_s": T_ACK, "capture_db": CAPTURE_DB, "runs": {}}
    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    for c, tau in zip(["C0", "C1", "C2"], [25, 60, 120]):
        r = {"aloha": [], "sim": [], "sim_capture": []}
        for n in ns:
            r["aloha"].append(round(aloha(n, tau), 4))
            r["sim"].append(round(np.mean([simulate(n, tau, seed=k) for k in range(5)]), 4))
            r["sim_capture"].append(round(np.mean([simulate(n, tau, capture=True, seed=k) for k in range(5)]), 4))
        r["n_max_95"] = {k: max([n for n, p in zip(ns, r[k]) if p >= 0.95], default=0) for k in r}
        res["runs"][f"tau_{tau}s"] = r
        ax.plot(ns, np.array(r["aloha"]) * 100, "--", color=c, lw=1)
        ax.plot(ns, np.array(r["sim"]) * 100, "o-", color=c, ms=3, label=f"τ = {tau} s, mô phỏng")
        ax.plot(ns, np.array(r["sim_capture"]) * 100, "^:", color=c, ms=3, label=f"τ = {tau} s, có bắt giữ")
    ax.axhline(95, color="k", lw=0.8)
    ax.set_xlabel("Số nút trên một kênh SF9")
    ax.set_ylabel("PDR (%)")
    ax.set_title("PDR theo số nút: mô phỏng Monte Carlo (điểm) và công thức ALOHA (nét đứt)")
    ax.legend(fontsize=7, ncol=3, loc="lower left")
    ax.grid(alpha=0.3)
    fig.savefig(os.path.join(HERE, "figs", "lora_multinode.png"), dpi=150, bbox_inches="tight")
    # Tải phát xuống (τ = 60 s): chỉ ACK / ACK + lệnh mỗi 300 s / không ACK, mô phỏng không bắt giữ
    res["downlink_tau60"] = {}
    for name, kw in (("ack", {}), ("ack_cmd300", {"cmd_period": 300}), ("no_ack", {"ack": False}), ("no_ack_cmd300", {"ack": False, "cmd_period": 300})):
        pdr = [round(np.mean([simulate(n, 60, seed=k, **kw) for k in range(5)]), 4) for n in ns]
        res["downlink_tau60"][name] = {"pdr": pdr, "n_max_95": max([n for n, p in zip(ns, pdr) if p >= 0.95], default=0)}
        print("tau60", name, "n_max_95", res["downlink_tau60"][name]["n_max_95"], "N=5:", pdr[4], "N=10:", pdr[9])
    with open(os.path.join(HERE, "lora_multinode_results.json"), "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    for k, r in res["runs"].items():
        print(k, "n_max_95", r["n_max_95"], "N=5:", r["aloha"][4], r["sim"][4], r["sim_capture"][4],
              "N=10:", r["aloha"][9], r["sim"][9], r["sim_capture"][9])


if __name__ == "__main__":
    main()
