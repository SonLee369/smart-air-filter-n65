"""Node PCB design data, shared by make_sch.py (schematic) and make_pcb.py (board).

Node v3 (13/12/2026), matches firmware/node_idf and thesis Bảng 2.8: ESP32-S3-DevKitC-1 in sockets, Ra-02 and
DS1307 on sockets, one keyed header per off-board module. 24 V in -> LM2596 module (header) -> 5 V; the 24 V BLDC
fan (integrated driver) plugs into a 4-pin header (24 V, GND, PWM, FG). On-board parts: MQ-7 AO divider 10k/15k,
MQ-7 heater low-side switch S8050 + 180 ohm, FG pull-up 4.7k + RC 1k/100 nF, I2C pull-ups 4.7k to 3.3 V
(the TinyRTC 5 V pull-ups must be removed), DHT11 pull-up 10k. Two PMS5003: inlet on UART1, outlet TX on GPIO7
(UART2 RX); both SET pins on GPIO16.
"""

PROJECT = "smart_air_node"
LIB = "smart_air"                 # project symbol and footprint library name
GAP_MM = 25.4                     # ESP32-S3-DevKitC-1 header row spacing [verify on the real board]
BOARD_W, BOARD_H = 100.0, 80.0    # mm

# ESP32-S3-DevKitC-1 pins: 1..22 = left header J1 (pin 1 = 3V3 at the antenna end), 23..44 = right header J3
S3_LEFT = ["3V3", "3V3", "RST", "IO4", "IO5", "IO6", "IO7", "IO15", "IO16", "IO17", "IO18",
           "IO8", "IO3", "IO46", "IO9", "IO10", "IO11", "IO12", "IO13", "IO14", "5V", "GND"]
S3_RIGHT = ["GND", "IO43", "IO44", "IO1", "IO2", "IO42", "IO41", "IO40", "IO39", "IO38", "IO37",
            "IO36", "IO35", "IO0", "IO45", "IO48", "IO47", "IO21", "IO20", "IO19", "GND", "GND"]
S3_NET = {"3V3": "+3V3", "5V": "+5V", "GND": "GND"}
S3_USED = {"IO4", "IO5", "IO6", "IO7", "IO8", "IO9", "IO10", "IO11", "IO12", "IO13", "IO14", "IO15", "IO16",
           "IO17", "IO18", "IO21", "IO38", "IO39", "IO40", "IO41", "IO46", "IO47", "IO48"}


def s3_pins():
    """pin number -> (pin name, net or None for not connected)."""
    out = {}
    for i, name in enumerate(S3_LEFT + S3_RIGHT, start=1):
        net = S3_NET.get(name) or (name if name in S3_USED else None)
        out[str(i)] = (name, net)
    return out


R_FP = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"


def res(value, a, b, sch, pcb):
    return ("Device:R", R_FP, value, {"1": ("", a), "2": ("", b)}, sch, pcb)


# ref: symbol lib_id, footprint, value, {pin: (function label, net or None)}, schematic (x, y), pcb (x, y, rot)
PARTS = {
    "U1": ("smart_air:ESP32-S3-DevKitC-1", "smart_air:ESP32-S3-DevKitC-1_Socket", "ESP32-S3-DevKitC-1 N16R8",
           s3_pins(), (190.5, 111.76), (60.0, 30.0, 0)),
    "U2": ("smart_air:Ra-02_Socket", "Connector_PinSocket_2.54mm:PinSocket_2x04_P2.54mm_Vertical",
           "Ra-02 SX1278 433 MHz",
           {"1": ("MISO", "IO13"), "2": ("DIO0", "IO21"), "3": ("SCK", "IO12"), "4": ("MOSI", "IO11"),
            "5": ("RST", "IO14"), "6": ("NSS", "IO10"), "7": ("GND", "GND"), "8": ("3V3", "+3V3")},
           (309.88, 55.88), (14.0, 6.0, 0)),
    "U3": ("smart_air:DS1307_Module", "Connector_PinSocket_2.54mm:PinSocket_1x05_P2.54mm_Vertical",
           "DS1307 Tiny RTC (5 V pull-ups removed)",
           {"1": ("DS", None), "2": ("SCL", "IO9"), "3": ("SDA", "IO8"), "4": ("VCC", "+5V"), "5": ("GND", "GND")},
           (309.88, 93.98), (76.0, 30.0, 0)),
    "J1": ("smart_air:Conn_24V_In",
           "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
           "24 V in", {"1": ("+24V", "+24V"), "2": ("GND", "GND")}, (63.5, 50.8), (94.0, 62.0, 90)),
    "J8": ("smart_air:LM2596_Module", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
           "LM2596 module 24 V -> 5 V (wired)",
           {"1": ("IN+", "+24V"), "2": ("IN-", "GND"), "3": ("OUT+", "+5V"), "4": ("OUT-", "GND")},
           (63.5, 78.74), (73.0, 60.0, 0)),
    "J2": ("smart_air:PMS5003_Inlet", "Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical",
           "PMS5003 (inlet)",
           {"1": ("VCC", "+5V"), "2": ("GND", "GND"), "3": ("SET", "IO16"), "4": ("RX", "IO17"),
            "5": ("TX", "IO18"), "6": ("RESET", None)}, (63.5, 111.76), (22.0, 4.0, 90)),
    "J3": ("smart_air:PMS5003_Outlet", "Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical",
           "PMS5003 (outlet)",
           {"1": ("VCC", "+5V"), "2": ("GND", "GND"), "3": ("SET", "IO16"), "4": ("RX", None),
            "5": ("TX", "IO7"), "6": ("RESET", None)}, (63.5, 147.32), (39.0, 4.0, 90)),
    "J5": ("smart_air:DHT11_Conn", "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
           "DHT11", {"1": ("VCC", "+3V3"), "2": ("DATA", "IO15"), "3": ("GND", "GND")}, (309.88, 200.66), (56.0, 4.0, 90)),
    "J9": ("smart_air:Button_Conn", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
           "Button", {"1": ("BTN", "IO6"), "2": ("GND", "GND")}, (309.88, 226.06), (66.0, 4.0, 90)),
    "J4": ("smart_air:MQ-7_Conn", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
           "MQ-7 module (heater GND cut -> H-)",
           {"1": ("VCC", "+5V"), "2": ("GND", "GND"), "3": ("AO", "MQ_AO"), "4": ("H-", "MQ_HEAT")},
           (309.88, 165.1), (73.0, 4.0, 90)),
    "R2": res("10k", "MQ_AO", "IO4", (228.6, 172.72), (80.0, 17.0, 0)),
    "R3": res("15k", "IO4", "GND", (241.3, 172.72), (80.0, 22.0, 0)),
    "R4": res("180", "IO5", "MQ_BASE", (254.0, 172.72), (80.0, 12.0, 0)),
    "Q1": ("Transistor_BJT:Q_NPN_EBC", "Package_TO_SOT_THT:TO-92_Inline", "S8050",
           {"1": ("E", "GND"), "2": ("B", "MQ_BASE"), "3": ("C", "MQ_HEAT")}, (279.4, 172.72), (93.0, 15.0, 0)),
    "R9": res("10k", "IO15", "+3V3", (241.3, 203.2), (50.0, 14.0, 0)),
    "R7": res("4.7k", "IO8", "+3V3", (241.3, 88.9), (26.0, 14.0, 0)),
    "R8": res("4.7k", "IO9", "+3V3", (254.0, 88.9), (26.0, 19.0, 0)),
    "J6": ("smart_air:TFT_ST7735_Conn", "Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical",
           "TFT 1.8 in ST7735",
           {"1": ("GND", "GND"), "2": ("VCC", "+3V3"), "3": ("SCL", "IO47"), "4": ("SDA", "IO48"),
            "5": ("RES", "IO40"), "6": ("DC", "IO39"), "7": ("CS", "IO38"), "8": ("BLK", "+3V3")},
           (309.88, 127.0), (16.0, 70.0, 90)),
    "J7": ("smart_air:Fan_BLDC_Conn", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
           "Fan BLDC 24 V",
           {"1": ("+24V", "+24V"), "2": ("GND", "GND"), "3": ("PWM", "IO46"), "4": ("FG", "FG_RAW")},
           (63.5, 182.88), (40.0, 70.0, 90)),
    "R5": res("4.7k", "FG_RAW", "+3V3", (88.9, 190.5), (52.0, 63.0, 0)),
    "R6": res("1k", "FG_RAW", "IO41", (101.6, 190.5), (52.0, 68.0, 0)),
    "C2": ("Device:C", "Capacitor_THT:C_Disc_D3.0mm_W1.6mm_P2.50mm", "100n",
           {"1": ("", "IO41"), "2": ("", "GND")}, (114.3, 190.5), (54.0, 74.0, 0)),
    "H1": ("Mechanical:MountingHole", "MountingHole:MountingHole_3.2mm_M3", "M3", {}, (330.2, 241.3), (4.0, 22.0, 0)),
    "H2": ("Mechanical:MountingHole", "MountingHole:MountingHole_3.2mm_M3", "M3", {}, (342.9, 241.3), (96.0, 4.0, 0)),
    "H3": ("Mechanical:MountingHole", "MountingHole:MountingHole_3.2mm_M3", "M3", {}, (355.6, 241.3), (4.0, 76.0, 0)),
    "H4": ("Mechanical:MountingHole", "MountingHole:MountingHole_3.2mm_M3", "M3", {}, (368.3, 241.3), (96.0, 76.0, 0)),
}

POWER_NETS = {"+24V", "+5V", "+3V3"}      # routed wide
NOTES = [
    "Smart air filter column - node v3 (ESP32-S3), 13/12/2026. Modules plug into sockets and headers; 24 V in, fan on J7.",
    "U1 sockets: header rows assumed 25.4 mm apart - verify against the real ESP32-S3-DevKitC-1 before ordering.",
    "J8: wire the LM2596 module, set OUT to 5.0 V before plugging U1. U3: remove the TinyRTC 5 V I2C pull-ups (R7/R8 pull to 3.3 V).",
    "J4: cut the MQ-7 module heater ground and bring it out as H- (Q1 S8050, E-B-C, switches it). J7 FG: R5 pull-up, R6/C2 RC filter vs PWM coupling.",
    "J3: PMS5003 outlet sensor TX -> GPIO7 (UART2 RX); SET shared with the inlet sensor on GPIO16. U2: check the Ra-02 pin order against the silkscreen.",
]


def nets():
    """net name -> list of (ref, pin)."""
    out = {}
    for ref, (_, _, _, pins, _, _) in PARTS.items():
        for pin, (_, net) in pins.items():
            if net:
                out.setdefault(net, []).append((ref, pin))
    return out


if __name__ == "__main__":
    n = nets()
    for name in sorted(n):
        assert len(n[name]) >= 2, f"net {name} has a single pin: {n[name]}"
    print(len(PARTS), "parts,", len(n), "nets")
