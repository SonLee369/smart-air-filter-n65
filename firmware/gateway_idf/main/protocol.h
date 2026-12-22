#pragma once

#include <cstdio>
#include <ctime>
#include <string_view>
#include "control.h"
#include "packet.h"

struct Command {
    uint8_t node, mode, pwm;
};

inline bool decodeCommand(std::string_view topic, std::string_view payload, Command &cmd) {
    constexpr std::string_view prefix = "cotloc/", suffix = "/cmd";
    if (topic.size() <= prefix.size() + suffix.size() ||
        topic.substr(0, prefix.size()) != prefix ||
        topic.substr(topic.size() - suffix.size()) != suffix) return false;
    topic.remove_prefix(prefix.size());
    topic.remove_suffix(suffix.size());
    unsigned node = 0;
    for (char c : topic) {
        if (c < '0' || c > '9') return false;
        node = node * 10 + (c - '0');
        if (node > 255) return false;
    }
    char json[128] = {};
    if (payload.empty() || payload.size() >= sizeof(json) ||
        payload.find('\0') != std::string_view::npos) return false;
    memcpy(json, payload.data(), payload.size());
    cmd.node = node;
    return parseCmd(json, cmd.mode, cmd.pwm);
}

struct NodeState {
    uint32_t rx = 0, lost = 0;
    uint16_t lastSeq = 0;
    uint8_t mode = CMD_NONE, pwm = 0;

    Ack acknowledge(const Telemetry &t) {
        if (rx && t.seq > lastSeq) lost += t.seq - lastSeq - 1;
        ++rx;
        lastSeq = t.seq;
        Ack ack{PKT_ACK, t.node, t.seq, mode, pwm};
        mode = CMD_NONE;
        pwm = 0;
        return ack;
    }
};

// Giữ nguyên đơn vị, tên trường và giá trị null của bản PlatformIO.
inline int formatTelemetry(char *out, size_t capacity, const Telemetry &t, const NodeState &state,
                           float rssi, float snr, time_t now) {
    char ts[24] = "null", temp[16] = "null", rh[8] = "null", current[8] = "null", eta[16] = "null";
    if (t.ts || now > 1735689600)
        snprintf(ts, sizeof ts, "%lld", static_cast<long long>(t.ts ? t.ts : now));
    if (t.temp_x10 != NA_I16) snprintf(temp, sizeof temp, "%.1f", t.temp_x10 / 10.0);
    if (t.rh != 0xff) snprintf(rh, sizeof rh, "%u", t.rh);
    if (t.i_ma != NA16) snprintf(current, sizeof current, "%u", t.i_ma);
    if (t.eta_x1000 != NA_I16) snprintf(eta, sizeof eta, "%.3f", t.eta_x1000 / 1000.0);
    int n = snprintf(out, capacity,
        R"({"node":%u,"seq":%u,"ts":%s,"pm1":%u,"pm25":%u,"pm10":%u,"pm25_out":%u,)"
        R"("co_mv":%u,"temp":%s,"rh":%s,"pwm":%u,"mode":%u,"rpm":%u,"i_ma":%s,)"
        R"("eta":%s,"flags":%u,"rssi":%.1f,"snr":%.1f,"rx":%lu,"lost":%lu})",
        t.node, t.seq, ts, t.pm1, t.pm25, t.pm10, t.pm25_out, t.co_mv, temp, rh, t.pwm,
        t.mode, t.rpm, current, eta, t.flags, rssi, snr, (unsigned long)state.rx, (unsigned long)state.lost);
    return n >= 0 && static_cast<size_t>(n) < capacity ? n : -1;
}
