#pragma once
#include "protocol.h"

void startNetwork();
bool nextCommand(Command &cmd);
void publishTelemetry(const Telemetry &t, const NodeState &state, float rssi, float snr);
