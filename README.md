# Run and test the PM2.5 fan controller

The ESP32-S3 node measures inlet PM2.5 and controls the fan. The ESP32 gateway relays telemetry and commands over LoRa and Wi-Fi. The computer runs Mosquitto, the dashboard, SQLite and the XGBoost controller for node 1.

Use Bash from `~/thesis-finally`. On a configured bench, start below. For a new installation, begin with [first-time setup](#first-time-setup). Without hardware, go straight to [offline tests](#offline-tests).

## Daily startup

1. Attach both LoRa antennas, secure the fan and keep the blades clear. Power the gateway, node and fan supply. USB is optional during normal LoRa operation.
2. Start the services and controller on the computer.

   ```bash
   cd ~/thesis-finally
   ./scripts/bench.sh controller
   ./scripts/bench.sh status
   curl -fsS http://127.0.0.1:8080/api/nodes | .venv/bin/python -m json.tool
   ```

3. Open the [dashboard](http://127.0.0.1:8080). Look for `mqtt` = `connected`, `gateway` = `online` and fresh readings from node 1. Allow about a minute for the first packet. Check that `last.seq` advances. The dashboard can display old data from disk.
4. Select node 1, set the slider to **0%** and click **Theo server**. The fan can start immediately if PM2.5 is elevated. Wait for a fresh packet with `last.mode` = **2**. Repeat this step after a node reset.
5. Check the decision and the following telemetry packet. Press **Ctrl+C** to leave the log view. Background services keep running.

   ```bash
   tail -n 2 -F data/controller.jsonl data/telemetry.jsonl
   ```

**Pass condition** — The controller logs `policy: hybrid` and `action: send` or `hold`. With sustained valid inlet PM2.5 below 25 µg/m³, look for `reason: good_off`, a target of 0%, then telemetry with `pwm: 0` and `rpm: 0`. A successful HTTP request alone only confirms that the server accepted the command.

| Dashboard button | Mode | Behavior |
|---|---|---|
| **Thủ công** | 0 | Manual slider setting. The node boots here at 0%. |
| **Tự động (dự phòng)** | 1 | The node controls the fan locally, even without the computer. |
| **Theo server** | 2 | The server can raise the local target within the hybrid limits. |

The controller waits in modes 0 and 1. In mode 2, the node returns to mode 1 after 15 minutes without a remote command.

### Stop the fan or restart the controller

To leave the fan off, run `./scripts/bench.sh controller-stop`, set the slider to **0%** and click **Thủ công**. Verify a new packet with mode 0, PWM 0 and RPM 0. Stopping the controller alone leaves local fan control active. If the radio link is down, use `p 0` on the [node console](#test-the-physical-fan).

After changing `server/controller.py`, restart the process with the commands below. Check the mode again.

```bash
./scripts/bench.sh controller-stop
./scripts/bench.sh controller
```

`./scripts/bench.sh services` starts the broker, MQTT logger and dashboard without starting a new controller. `./scripts/bench.sh stop` stops the serial and MQTT loggers and can also stop other local `mosquitto_sub` sessions. It leaves the broker, dashboard and controller running.

## First-time setup

### Computer

This bench uses Linux, Python 3.14 and ESP-IDF 6.1.1. Keep the existing `.venv` if it works. For a fresh Ubuntu installation, install the tools and Python packages used by this guide.

```bash
cd ~/thesis-finally
sudo apt install python3-venv g++ curl iproute2 procps psmisc mosquitto mosquitto-clients
python3 -m venv .venv
.venv/bin/python -m pip install 'paho-mqtt>=2,<3' pyserial numpy pandas matplotlib scikit-learn xgboost
mkdir -p data/run
```

The full research environment is listed in [requirements.lock.txt](requirements.lock.txt). Check the runtime model files before starting AI.

```bash
ls -lh analysis/g2_control_results.json analysis/models/xgb_h1{,_meta}.json
.venv/bin/python -c 'import paho.mqtt.client, serial, xgboost, numpy'
```

If model files are missing, restore them from the project backup. With the [training data](data/raw/README.md) available, `.venv/bin/python analysis/d3_baseline.py` can regenerate the two XGBoost files. It replaces existing model files, D3 results and figures. Keep a backup before retraining. Restore the G2 results file separately.

### Wi-Fi and MQTT

Use a trusted network where the gateway can reach the computer on TCP **1884**. The dashboard has no login. Keep it on its default loopback address.

```bash
ip -brief -4 address
cp -n firmware/include/secrets.example.h firmware/include/secrets.h
chmod 600 firmware/include/secrets.h
```

Edit `firmware/include/secrets.h` locally. Keep the existing macro names and spacing.

| Setting | Value |
|---|---|
| `WIFI_SSID`, `WIFI_PASS` | Gateway's 2.4 GHz Wi-Fi credentials |
| `MQTT_HOST` | Computer's LAN IPv4 address on that network |
| `MQTT_PORT` | **1884** as an integer. Change the example's 1883. |
| `MQTT_USER`, `MQTT_PASS` | Match the broker account. Use `gw1` for the command below and a password without spaces. |

Create the password file **only if it is missing**. Enter the same MQTT password at the prompt. Keep the header, password file and gateway binary private.

```bash
if [ ! -e broker/passwd ]; then
  mosquitto_passwd -c broker/passwd gw1
fi
./scripts/bench.sh services
ss -ltn | grep -E ':(1884|8080) '
```

Expect both ports to be listening. The app and MQTT logger read the header at startup. The gateway embeds the settings at build time. Rebuild and flash the gateway after changing its Wi-Fi or broker settings.

## Build and flash with ESP-IDF

Skip flashing for an already configured system. Use an ESP-IDF 6.1.1 shell. The activation path below is specific to this computer. A first build may need internet access to fetch RadioLib and ESP-MQTT.

```bash
cd ~/thesis-finally
source ~/.espressif/tools/activate_idf_v6.1.1.sh
idf.py --version
ls -l /dev/serial/by-id/
(cd firmware/gateway_idf && idf.py build)
(cd firmware/node_idf && idf.py build)
```

Both builds should print `Project build complete`. Building leaves the boards unchanged. **Confirm each port by connecting one board at a time** and checking `ls /dev/ttyUSB* /dev/ttyACM*`. Close other serial monitors before flashing. Substitute your actual port in each command.

| Board | ESP-IDF project | Example USB port |
|---|---|---|
| ESP32 DevKit gateway, 4 MB | `firmware/gateway_idf` | `/dev/ttyUSB0` |
| ESP32-S3 DevKitC-1 N16R8 node | `firmware/node_idf` | `/dev/ttyACM0` |

Flash the **gateway** and check for `#LORA init 0`, `#WIFI ok` and `#MQTT connected`. Once the node transmits, expect `#RX`. Press **Ctrl+]** to exit the monitor.

```bash
(cd firmware/gateway_idf && idf.py -p /dev/ttyUSB0 flash monitor)
```

Flash the **node** and check for `#BOOT node idf`, `#LORA init 0` and one CSV row per second. Exit with **Ctrl+]** and follow [daily startup](#daily-startup).

```bash
(cd firmware/node_idf && idf.py -p /dev/ttyACM0 flash monitor)
```

## Offline tests

These tests run without a broker, USB device or moving fan. Run the blocks from the project root in Bash. Each block stops on the first failure and cleans up its temporary files.

### Firmware, API, AQI and serial parsing

```bash
(
  set -e
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  for test in test_host test_gateway_idf; do
    g++ -std=c++17 -Wall -Wextra -Werror -Ifirmware/include "firmware/test/$test.cpp" -o "$work/$test"
    "$work/$test"
  done
  .venv/bin/python server/test_app.py
  .venv/bin/python server/test_vn_aqi.py
  .venv/bin/python server/serial_bridge.py --selftest
  echo "Basic tests passed"
)
```

Expect sample gateway JSON and a final `Basic tests passed`. The C++ checks cover sensor frames, hybrid fan thresholds, command parsing and gateway telemetry.

### Controller and model

This test requires `openaq_7441_hanoi_us_embassy.csv` and `openmeteo_hanoi_hourly.csv` under `data/raw/`. Run the copy below because `test_controller.py` retrains the model. All generated outputs stay in a temporary directory.

```bash
(
  set -e
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  mkdir -p "$work"/{analysis,server,data}
  cp server/{app,controller,test_controller,vn_aqi}.py "$work/server/"
  cp analysis/{g2_control_results.json,d3_baseline.py} "$work/analysis/"
  ln -s "$PWD/data/raw" "$work/data/raw"
  ln -s "$PWD/firmware" "$work/firmware"
  OMP_NUM_THREADS=2 MPLCONFIGDIR="$work/mpl" .venv/bin/python "$work/server/test_controller.py"
)
```

Expect `OK` followed by a sample decision. The test checks 200 feature vectors, model reload, firmware thresholds, stale readings, sensor faults and the hybrid response to a short PM2.5 spike.

### Preview one decision using existing telemetry

```bash
.venv/bin/python server/controller.py --once --dry-run --node 1
```

This reads `data/cotloc.db`, may fetch weather and appends to `data/controller.jsonl`. It sends no fan command. Expect `dry-run` for a valid sample or `skip` with a reason. A dry run can show a proposed target even in manual mode.

## Verify hybrid control

Use the latest **calibrated inlet** reading (`pm25_latest` in the controller log or `pm25_cal` in the API). The raw telemetry field `pm25` uses a provisional multiplier of **0.30**. For example, raw 83 becomes 24.9 µg/m³ and raw 172 becomes 51.6 µg/m³. The hourly AQI and outlet sensor are separate measurements.

| Rising inlet PM2.5 (µg/m³) | Base command | Highest command with forecast boost |
|---|---:|---:|
| Below 25 | 0% | 0% |
| 25 to below 50 | 40% | 60% |
| 50 to below 80 | 60% | 80% |
| 80 to below 150 | 80% | 80% |
| 150 or higher | 95% | 95% |

- **Timing.** The node checks once per second. The server polls every two seconds for new packets, usually received about once a minute. It refreshes the one-hour forecast every five minutes.
- **Forecast.** When the corrected forecast reaches the next threshold, the controller can raise 40% to 60% or 60% to 80%. Look for `forecast_boost` in the log. Only a measured high band can request 95%.
- **Boundaries.** On the way down, the upper bands drop below 147, 77 and 47. A valid reading below 25 always sets a zero target. When restarting between 25 and 28, the node may wait for three consecutive readings.
- **Feedback.** The controller's `pwm` is a target and `actual_pwm` comes from the packet before the command. The node ramps by about five percentage points per second and scales full output to 95% duty. A 40% command typically appears as 37% duty. Verify RPM in a later packet.

### Test the physical fan

This optional test turns the real fan on. It simulates the inlet reading inside the node, so no smoke or dust is needed. The dashboard continues to show real sensor readings. Use the offline controller test above to check the server response separately.

Run the first line below to stop the controller. Select **Thủ công** at **0%**, confirm mode 0, then connect the node by USB. Close any other monitor before running the second line. Opening the port can reset the node.

```bash
./scripts/bench.sh controller-stop
.venv/bin/python -m serial.tools.miniterm /dev/ttyACM0 115200 --eol LF --echo
```

Type these commands **in the serial console**, one row at a time. Press Enter after each command. Watch `#AUTO` and the last three CSV fields (`pwm,rpm,mode`). Allow up to 25 seconds per step for the fan to settle.

| Step | Serial input | Expected result |
|---|---|---|
| 1 | `p 0` then `ctl hybrid` | Manual zero and `#OK ctl hybrid` |
| 2 | `inj 20 0 12` then `m auto` | Mode 1, target 0%, RPM 0 |
| 3 | `inj 55 0 12` | Target 60%, duty around 56%, RPM rises |
| 4 | `inj 20 0 12` | Target 0%, duty and RPM fall to zero |
| 5 | `p 0` then `inj off` | Manual zero, `#INJ off`, real sensor input restored |

Always finish step 5, including after an interrupted test. Exit with **Ctrl+]**. To resume server AI, repeat [daily startup](#daily-startup).

## Troubleshooting

| Symptom | What to check |
|---|---|
| Missing USB port or access denied | Try a data cable and another USB port. Check `ls -l /dev/serial/by-id/`, `groups` and `fuser /dev/ttyACM0` for the node. If the port belongs to `dialout`, membership takes effect after signing out and back in. |
| MQTT disconnected or gateway offline | Check `data/run/broker.log`, `data/run/app.log` and gateway serial logs. Verify the computer's current LAN address, port 1884 and matching credentials. DHCP may have changed the address. |
| Gateway online but no fresh node packets | Check gateway `#RX`, node `#LORA`, both antennas and matching [radio settings](firmware/include/radio_cfg.h). Check `data/run/mqtt.log` if only the text log is missing. |
| Controller skips commands | Read `action` in `data/controller.jsonl`. Verify mode 2, receipt within 120 seconds and a sample timestamp no more than 300 seconds old or 60 seconds ahead. Compare node `rtc` with computer `date +%s`. |
| PM2.5 rises but the fan stays off | Check the calibrated inlet value and mode. In `last.flags`, mask `0x01` indicates a fan stall and `0x02` indicates stale inlet data. The server skips either fault. On missing inlet data the node holds its previous target. |
| `#FAN_STALL` or no RPM | Return to manual zero. Disconnect power before checking the fan supply, obstruction and FG feedback wiring. Clear the latch with serial `s` only after correcting the cause. |
| Forecast missing or `weather_ok` false | Check model files, network access and the amount of hourly history. Hybrid can still choose the measured level from a valid packet. |

For more detail, see the [server API](server/README.md), [node firmware](firmware/node_idf/main/main.cpp), [hybrid thresholds](firmware/include/control.h) and [bench script](scripts/bench.sh).
