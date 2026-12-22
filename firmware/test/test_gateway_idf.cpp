// Từ firmware/: g++ -std=c++17 -Iinclude test/test_gateway_idf.cpp -o /tmp/test_gateway && /tmp/test_gateway
#include <cassert>
#include "../gateway_idf/main/protocol.h"

int main() {
    Command cmd{};
    constexpr auto body = R"({"mode":"remote","pwm":40})";
    assert(!decodeCommand("cotloc/256/cmd", body, cmd));
    assert(!decodeCommand("cotloc/1/other", body, cmd));
    assert(!decodeCommand("cotloc//cmd", body, cmd));
    assert(!decodeCommand("cotloc/1/cmd", R"({"mode":"manual","pwm":101})", cmd));
    assert(decodeCommand("cotloc/1/cmd", body, cmd));
    assert(cmd.node == 1 && cmd.mode == MODE_REMOTE && cmd.pwm == 40);

    NodeState state;
    state.mode = cmd.mode;
    state.pwm = cmd.pwm;
    Telemetry t{};
    t.type = PKT_TELEMETRY;
    t.node = 1;
    t.seq = 12;
    t.pm25 = 31;
    t.temp_x10 = t.eta_x1000 = NA_I16;
    t.rh = 0xff;
    t.i_ma = NA16;
    auto ack = state.acknowledge(t);
    assert(ack.type == PKT_ACK && ack.seq == 12 && ack.node == 1);
    assert(ack.cmd_mode == MODE_REMOTE && ack.cmd_pwm == 40);

    char json[512];
    assert(formatTelemetry(json, 8, t, state, -95, 7, 0) == -1);
    assert(formatTelemetry(json, sizeof json, t, state, -95, 7, 0) > 0);
    assert(strstr(json, R"("ts":null)") && strstr(json, R"("temp":null,"rh":null)"));
    assert(strstr(json, R"("i_ma":null,"eta":null)"));
    puts(json);

    t.seq = 15;
    assert(state.acknowledge(t).cmd_mode == CMD_NONE);
    assert(state.rx == 2 && state.lost == 2);
    t.temp_x10 = -17;
    t.rh = 80;
    t.eta_x1000 = 455;
    t.i_ma = 120;
    assert(formatTelemetry(json, sizeof json, t, state, -94, 6.5, 1780000000) > 0);
    assert(strstr(json, R"("ts":1780000000)") && strstr(json, R"("temp":-1.7,"rh":80)"));
    assert(strstr(json, R"("i_ma":120,"eta":0.455)"));
    puts(json);

    t.seq = 0;
    t.ts = 1780000010;
    state.acknowledge(t);
    assert(state.lost == 2 && state.rx == 3);
    assert(formatTelemetry(json, sizeof json, t, state, -92, 8, 1780000020) > 0);
    assert(strstr(json, R"("ts":1780000010)"));
    puts(json);
}
