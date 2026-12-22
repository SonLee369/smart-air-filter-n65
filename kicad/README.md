# KiCad project: node PCB (from the perfboard design)

Open `smart_air_node/smart_air_node.kicad_pro` in KiCad 10. It has a schematic (A3) and a 2-layer PCB, 100 × 80 mm.
Same circuit as [`perfboard/`](../perfboard/README.md) and the W1 wiring sheet; the 12 V motor side stays off the board.

| File | Content |
|---|---|
| [`images/smart_air_node_schematic.pdf`](images/smart_air_node_schematic.pdf) / [`.png`](images/smart_air_node_schematic.png) | Schematic export |
| `smart_air_node/` | The KiCad project, plus the project symbol library (`smart_air.kicad_sym`) and footprint library (`smart_air.pretty`, the S3 socket footprint) |
| `smart_air_node/erc.rpt`, `drc.rpt` | The last check reports |
| `gen/design.py` | **Single source**: parts, pin → net map, schematic and PCB positions |
| `gen/make_sch.py` | Writes the schematic and libraries (host Python) |
| `gen/make_pcb.py` | Places the footprints, routes with a 2-layer maze router, pours GND (KiCad's Python) |

## Board

- **U1:** ESP32-S3-DevKitC-1 in two 1×22 female headers, USB at the left edge. No copper under the S3 antenna (keep-out area).
- **On board:** U2 Ra-02 (2×4 socket), U3 DS1307 Tiny RTC (1×5 socket), R1 150 Ω + C1 220 µF (the GP2Y LED supply), 4 × M3 holes.
- **One header per off-board module, with pin names on the silkscreen:**
  - J2 PMS5003, J3 GP2Y1010, J4 MQ-7, J5 KY-003
  - J6 BTS7960 logic (R_EN and L_EN joined on the board)
  - J7 LCD 16×2
  - J8 LM2596 module, wired; J1 12 V screw terminal
- **Routing:** signals 0.3 mm, +3V3 / +5V / +12V / VLED 0.6 mm, GND 0.5 mm tracks plus a GND pour on both layers. 13 vias.

## Checks (`kicad-cli`, KiCad 10.0.7)

- **ERC:** 0 errors, 0 warnings.
- **DRC with schematic parity:** 0 violations, 0 unconnected pads, 0 footprint/schematic mismatches.

## Verify before ordering

1. **S3 header row spacing.** The footprint assumes 25.4 mm (`GAP_MM` in `gen/design.py`). Measure your DevKitC-1, or check Espressif's dimensions drawing.
2. **Ra-02 orientation.** Plug the module so its printed pin names match the silkscreen beside U2 (MISO/SCK/RST/GND on one side, DIO0/MOSI/NSS/3V3 on the other).
3. **Module header pin order.** It follows the module images in `images/`; compare each module before soldering.

## Regenerate after a change

Edit `gen/design.py`, then run:
```bash
python3 kicad/gen/make_sch.py
```
```bash
flatpak run --command=python3 --filesystem=home org.kicad.KiCad kicad/gen/make_pcb.py
```
```bash
cd kicad/smart_air_node && flatpak run --command=kicad-cli --filesystem=home org.kicad.KiCad pcb drc --schematic-parity --severity-all -o drc.rpt smart_air_node.kicad_pcb
```
