"""Writes the KiCad 10 project: smart_air_node.kicad_sch, the project symbol library and the lib tables.

Every pin gets a short wire and a net label (or a no-connect flag), so the schematic is driven by
design.py alone. Stock symbols (R, C_Polarized, MountingHole) are copied from the KiCad library.
Run with the host python3:  python3 kicad/gen/make_sch.py
"""
import json
import os
import re
import uuid

from design import LIB, NOTES, PARTS, PROJECT

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", PROJECT)
STOCK = os.path.expanduser("~/.local/share/flatpak/runtime/org.kicad.KiCad.Library.Symbols/x86_64/stable/active/files/symbols")
NS = uuid.UUID("6f1d6c52-6a5e-4b8a-9d1e-63a1f00d0001")
FONT = "(effects (font (size 1.27 1.27)))"
FONT_HIDE = "(hide yes) (effects (font (size 1.27 1.27)))"
FONT_L = "(effects (font (size 1.27 1.27)) (justify left))"


def uid(*key):
    return str(uuid.uuid5(NS, "/".join(map(str, key))))   # stable across runs: the PCB links to these


def block(text, start):
    """Balanced (...) block starting at index start."""
    d = 0
    for j in range(start, len(text)):
        d += {"(": 1, ")": -1}.get(text[j], 0)
        if d == 0:
            return text[start:j + 1]
    raise ValueError("unbalanced")


def stock_symbol(lib_id):
    lib, name = lib_id.split(":")
    text = open(os.path.join(STOCK, lib + ".kicad_sym")).read()
    sym = block(text, text.index(f'(symbol "{name}"'))
    assert "(extends" not in sym, lib_id
    return sym.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1)


def box_symbol(name, left, right=(), ref="J", value=""):
    """Rectangle with named passive pins: left pins point left, right pins point right."""
    n = max(len(left), len(right))
    top, bottom = 2.54, -n * 2.54
    w = 12.7 if not right else 25.4
    x0, x1 = (-5.08, 7.62) if not right else (-12.7, 12.7)
    pins = []
    for side, plist, x, ang in (("L", left, x0 - 2.54, 0), ("R", right, x1 + 2.54, 180)):
        for k, (num, pname) in enumerate(plist):
            y = -k * 2.54
            pins.append(f'(pin passive line (at {x:.2f} {y:.2f} {ang}) (length 2.54) '
                        f'(name "{pname}" {FONT}) (number "{num}" {FONT}))')
    cx = (x0 + x1) / 2
    return (f'(symbol "{name}" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes) '
            f'(property "Reference" "{ref}" (at {cx:.2f} {top + 2.54:.2f} 0) {FONT}) '
            f'(property "Value" "{value}" (at {cx:.2f} {bottom - 1.27:.2f} 0) {FONT}) '
            f'(property "Footprint" "" (at 0 0 0) {FONT_HIDE}) (property "Datasheet" "" (at 0 0 0) {FONT_HIDE}) '
            f'(property "Description" "" (at 0 0 0) {FONT_HIDE}) '
            f'(symbol "{name}_0_1" (rectangle (start {x0:.2f} {top:.2f}) (end {x1:.2f} {bottom:.2f}) '
            f'(stroke (width 0.254) (type default)) (fill (type background)))) '
            f'(symbol "{name}_1_1" {" ".join(pins)}) (embedded_fonts no))')


def project_symbols():
    """lib_id -> symbol text (named 'smart_air:...'), for every part that uses the project library."""
    out = {}
    for ref, (lib_id, _, value, pins, _, _) in PARTS.items():
        if not lib_id.startswith(LIB + ":"):
            continue
        name = lib_id.split(":")[1]
        nums = sorted(pins, key=int)
        if ref == "U1":
            left = [(n, pins[n][0]) for n in nums if int(n) <= 22]
            right = [(n, pins[n][0]) for n in nums if int(n) > 22]
            sym = box_symbol(name, left, right, "U", value)
        else:
            sym = box_symbol(name, [(n, pins[n][0]) for n in nums], (), ref[0], value)
        out[lib_id] = sym.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1)   # sub-units keep the short name
    return out


PIN_RE = re.compile(r'\(pin \w+ \w+\s*\(at ([-\d.]+) ([-\d.]+) (\d+)\).*?\(number "([^"]+)"', re.S)


def pin_points(sym_text, at):
    """pin number -> (sheet x, sheet y, outward dx, outward dy) for an unrotated symbol at `at`."""
    out = {}
    for x, y, ang, num in PIN_RE.findall(sym_text):
        dx, dy = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[int(ang)]   # toward the body, lib coords
        out[num] = (round(at[0] + float(x), 2), round(at[1] - float(y), 2), -dx, dy)  # sheet y points down
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    root = uid("root")
    own = project_symbols()
    libsyms = {}
    for ref, (lib_id, *_rest) in PARTS.items():
        libsyms[lib_id] = own.get(lib_id) or stock_symbol(lib_id)

    items = []
    for ref, (lib_id, fp, value, pins, at, _) in PARTS.items():
        sym = libsyms[lib_id]
        pts = pin_points(sym, at)
        rows = 22 if ref == "U1" else max(len(pins), 1)
        ref_at, val_at = f"{at[0]} {at[1] - 5.08:.2f} 0", f"{at[0]} {at[1] + rows * 2.54 + 1.27:.2f} 0"
        if lib_id.startswith(("Device:", "Transistor_BJT:")):          # vertical R / C / Q: text to the right, clear of the labels
            dx = 6.35 if lib_id.startswith("Transistor_BJT:") else 2.54
            ref_at, val_at = f"{at[0] + dx} {at[1] - 1.27} 0", f"{at[0] + dx} {at[1] + 1.27} 0"
        elif lib_id.startswith("Mechanical:"):
            ref_at, val_at = f"{at[0]} {at[1] - 3.81} 0", f"{at[0]} {at[1] + 3.81} 0"
        pin_uuids = " ".join(f'(pin "{n}" (uuid "{uid(ref, "pin", n)}"))' for n in pts)
        items.append(
            f'(symbol (lib_id "{lib_id}") (at {at[0]} {at[1]} 0) (unit 1) (exclude_from_sim no) '
            f'(in_bom {"no" if lib_id.startswith("Mechanical:") else "yes"}) '
            f'(on_board yes) (dnp no) (uuid "{uid(ref)}") '
            f'(property "Reference" "{ref}" (at {ref_at}) {FONT_L if lib_id.startswith(("Device:", "Transistor_BJT:")) else FONT}) '
            f'(property "Value" "{value}" (at {val_at}) {FONT_L if lib_id.startswith(("Device:", "Transistor_BJT:")) else FONT}) '
            f'(property "Footprint" "{fp}" (at {at[0]} {at[1]} 0) {FONT_HIDE}) '
            f'(property "Datasheet" "" (at {at[0]} {at[1]} 0) {FONT_HIDE}) '
            f'(property "Description" "" (at {at[0]} {at[1]} 0) {FONT_HIDE}) '
            f'{pin_uuids} (instances (project "{PROJECT}" (path "/{root}" (reference "{ref}") (unit 1)))))')
        for num, (x, y, ox, oy) in pts.items():
            net = pins.get(num, ("", None))[1]
            if net is None:
                items.append(f'(no_connect (at {x} {y}) (uuid "{uid(ref, "nc", num)}"))')
                continue
            qx, qy = round(x + ox * 2.54, 2), round(y + oy * 2.54, 2)
            items.append(f'(wire (pts (xy {x} {y}) (xy {qx} {qy})) (stroke (width 0) (type default)) '
                         f'(uuid "{uid(ref, "w", num)}"))')
            ang, just = {(-1, 0): (180, "right"), (1, 0): (0, "left"), (0, -1): (90, "left"),
                         (0, 1): (270, "right")}[(ox, oy)]
            items.append(f'(label "{net}" (at {qx} {qy} {ang}) (effects (font (size 1.27 1.27)) '
                         f'(justify {just} bottom)) (uuid "{uid(ref, "l", num)}"))')
    for i, s in enumerate(NOTES):
        items.append(f'(text "{s}" (exclude_from_sim no) (at 25.4 {259.08 + i * 5.08} 0) '
                     f'(effects (font (size 1.27 1.27)) (justify left bottom)) (uuid "{uid("note", i)}"))')

    sch = (f'(kicad_sch (version 20250610) (generator "eeschema") (generator_version "10.0") (uuid "{root}") '
           f'(paper "A3") (title_block (title "Smart air filter column - node v3") (date "2026-12-13") (rev "3") '
           f'(company "Group 63") (comment 1 "Generated from kicad/gen/design.py (matches firmware/node_idf, thesis Bang 2.8)")) '
           f'(lib_symbols {" ".join(libsyms.values())}) {" ".join(items)} '
           f'(sheet_instances (path "/" (page "1"))) (embedded_fonts no))')
    open(os.path.join(OUT, PROJECT + ".kicad_sch"), "w").write(sch + "\n")

    # project symbol library (same symbols, editable in KiCad), lib tables and a minimal project file
    lib = " ".join(t.replace(f'(symbol "{LIB}:', '(symbol "', 1) for t in own.values())
    open(os.path.join(OUT, LIB + ".kicad_sym"), "w").write(
        f'(kicad_symbol_lib (version 20251024) (generator "smart_air_gen") {lib})\n')
    open(os.path.join(OUT, "sym-lib-table"), "w").write(
        f'(sym_lib_table (version 7) (lib (name "{LIB}") (type "KiCad") (uri "${{KIPRJMOD}}/{LIB}.kicad_sym") (options "") (descr "")))\n')
    open(os.path.join(OUT, "fp-lib-table"), "w").write(
        f'(fp_lib_table (version 7) (lib (name "{LIB}") (type "KiCad") (uri "${{KIPRJMOD}}/{LIB}.pretty") (options "") (descr "")))\n')
    pro = os.path.join(OUT, PROJECT + ".kicad_pro")
    if not os.path.exists(pro):
        json.dump({"meta": {"filename": PROJECT + ".kicad_pro", "version": 3}}, open(pro, "w"), indent=2)
    print("schematic:", sum(1 for i in items if i.startswith("(symbol")), "symbols,",
          sum(1 for i in items if i.startswith("(label")), "labels,",
          sum(1 for i in items if i.startswith("(no_connect")), "no-connects")


if __name__ == "__main__":
    main()
