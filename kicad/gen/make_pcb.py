"""Builds smart_air_node.kicad_pcb from design.py with KiCad's pcbnew API: places the footprints,
routes every net except GND with a small 2-layer maze router, pours GND on both layers.

Run inside the KiCad flatpak (pcbnew lives there):
  flatpak run --command=python3 --filesystem=home org.kicad.KiCad kicad/gen/make_pcb.py
"""
import heapq
import math
import os
import sys
import uuid

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from design import BOARD_H, BOARD_W, GAP_MM, LIB, PARTS, POWER_NETS, PROJECT, nets  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", PROJECT)
STOCK = "/app/extensions/Library/footprints"
NS = uuid.UUID("6f1d6c52-6a5e-4b8a-9d1e-63a1f00d0001")      # same namespace as make_sch.py: links symbols <-> footprints
OX, OY = 50.0, 50.0                                          # board origin on the page, mm
RES = 0.254                                                  # router grid, mm (2.54 / 10: pins land on cells)
CLR = 0.21                                                   # copper clearance used by the router, mm (DRC default 0.2)
W_SIG, W_PWR, W_GND = 0.3, 0.6, 0.5
VIA_D, VIA_DRILL = 0.8, 0.4
ANTENNA = (61.0, 27.0, 70.0, 58.0)                           # S3 antenna end: no copper (x0, y0, x1, y1), board mm


def mm(v):
    return pcbnew.FromMM(v)


def pt(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


# ---------------------------------------------------------------- project footprint: S3 in two socket rows
def write_s3_footprint():
    lib = os.path.join(OUT, LIB + ".pretty")
    os.makedirs(lib, exist_ok=True)
    pads = []
    for row, y in ((0, 0.0), (1, GAP_MM)):
        for i in range(22):
            n = row * 22 + i + 1
            shape = "rect" if n == 1 else "circle"
            pads.append(f'(pad "{n}" thru_hole {shape} (at {-i * 2.54:.2f} {y:.2f}) (size 1.7 1.7) (drill 1.0) '
                        f'(layers "*.Cu" "*.Mask"))')
    x0, x1, y0, y1 = -57.5, 8.5, -1.5, GAP_MM + 1.5             # DevKitC-1 outline: USB end left, antenna end right
    lines = []
    for layer, w, (a, b, c, d) in (("F.Fab", 0.1, (x0, y0, x1, y1)), ("F.SilkS", 0.12, (x0 - 0.2, y0 - 0.2, x1 + 0.2, y1 + 0.2)),
                                   ("F.CrtYd", 0.05, (x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5))):
        lines.append(f'(fp_rect (start {a} {b}) (end {c} {d}) (stroke (width {w}) (type solid)) (fill no) (layer "{layer}"))')
    text = (f'(footprint "ESP32-S3-DevKitC-1_Socket" (version 20241229) (generator "smart_air_gen") (layer "F.Cu") '
            f'(descr "ESP32-S3-DevKitC-1 in two 1x22 female headers, rows {GAP_MM} mm apart (verify)") '
            f'(property "Reference" "U" (at -24 -3 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15)))) '
            f'(property "Value" "ESP32-S3-DevKitC-1" (at -24 {GAP_MM / 2} 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15)))) '
            f'(fp_text user "USB" (at -55.5 {GAP_MM / 2} 90) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15)))) '
            f'(fp_text user "ANTENNA" (at 5.5 {GAP_MM / 2} 90) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15)))) '
            f'{" ".join(lines)} {" ".join(pads)})')
    open(os.path.join(lib, "ESP32-S3-DevKitC-1_Socket.kicad_mod"), "w").write(text + "\n")


# ---------------------------------------------------------------- board, footprints, nets
def build_board():
    board = pcbnew.BOARD()
    netinfo = {}
    for name in sorted(nets()):
        ni = pcbnew.NETINFO_ITEM(board, "/" + name)        # schematic local labels live on the root sheet "/"
        board.Add(ni)
        netinfo[name] = ni
    for ref, (_, fpid, value, pins, _, (x, y, rot)) in PARTS.items():
        lib, name = fpid.split(":")
        path = os.path.join(OUT, LIB + ".pretty") if lib == LIB else os.path.join(STOCK, lib + ".pretty")
        fp = pcbnew.FootprintLoad(path, name)
        assert fp, fpid
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(ref)
        fp.SetValue(value)
        fp.SetPath(pcbnew.KIID_PATH("/" + str(uuid.uuid5(NS, ref))))
        board.Add(fp)
        fp.SetPosition(pt(round(x / RES) * RES, round(y / RES) * RES))   # pins on router cells
        fp.SetOrientationDegrees(rot)
        if ref.startswith("H"):
            fp.Reference().SetVisible(False)                 # keeps the edge clear
        for pad in fp.Pads():
            pname, net = pins.get(pad.GetNumber(), ("", None))
            if net:
                pad.SetNet(netinfo[net])
                if net == "GND" and ref[0] in "JU" and ref != "U1":   # small header pins: solid to the pour (thermal
                    pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)   # spokes get starved between tracks)
            elif pins:                                        # same name eeschema gives an unconnected pin
                nc = pcbnew.NETINFO_ITEM(board, f"unconnected-({ref}-{pname}-Pad{pad.GetNumber()})")
                board.Add(nc)
                pad.SetNet(nc)
    # outline
    corners = [(0, 0), (BOARD_W, 0), (BOARD_W, BOARD_H), (0, BOARD_H)]
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(ax, ay))
        s.SetEnd(pt(bx, by))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)
    return board, netinfo


def add_texts(board):
    def silk(x, y, s, size=1.0, angle=0, align=pcbnew.GR_TEXT_H_ALIGN_CENTER):
        t = pcbnew.PCB_TEXT(board)
        t.SetText(s)
        t.SetPosition(pt(x, y))
        t.SetLayer(pcbnew.F_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        t.SetTextThickness(mm(size * 0.15))
        t.SetTextAngleDegrees(angle)
        t.SetHorizJustify(align)
        board.Add(t)
    for ref, (_, _, value, pins, _, _) in PARTS.items():
        if not pins or ref == "U1" or ref[0] in "RCQ":
            continue
        fp = board.FindFootprintByReference(ref)
        pads = sorted(fp.Pads(), key=lambda p: int(p.GetNumber()))
        xs = [pcbnew.ToMM(p.GetPosition().x) for p in pads]
        ys = [pcbnew.ToMM(p.GetPosition().y) for p in pads]
        vertical = max(xs) - min(xs) < max(ys) - min(ys) or ref == "U2"
        for p in pads:
            px, py = pcbnew.ToMM(p.GetPosition().x) - OX, pcbnew.ToMM(p.GetPosition().y) - OY
            name = pins[p.GetNumber()][0]
            if vertical:                                      # names beside the pins, reading left to right
                left = (ref == "U2" and px + OX < max(xs)) or ref == "J1"   # Ra-02 left column; J1 body is on the right
                silk(px + (-(6.2 if ref == "J1" else 1.9) if left else 1.9), py, name, 0.8, 0,
                     pcbnew.GR_TEXT_H_ALIGN_RIGHT if left else pcbnew.GR_TEXT_H_ALIGN_LEFT)
            else:                                             # one name under each pin, rotated
                silk(px, py + 1.9, name, 0.8, 90, pcbnew.GR_TEXT_H_ALIGN_RIGHT)
        r = fp.Reference()                                   # reference above pin 1, clear of the neighbours
        p1 = pads[0].GetPosition()
        r.SetTextAngleDegrees(0)
        r.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
        r.SetTextThickness(mm(0.12))
        r.SetPosition(pcbnew.VECTOR2I(p1.x, p1.y - mm(2.2)) if not vertical else pcbnew.VECTOR2I(p1.x, p1.y - mm(2.2)))
    silk(BOARD_W / 2, BOARD_H - 3.0, "Smart air filter node v3 - Group 63", 1.2)


# ---------------------------------------------------------------- router
# Clearance is tested against exact copper shapes (pad discs / rectangles, track capsules, vias), on a
# grid that divides the 2.54 mm pitch, so a 0.3 mm track can pass between two S3 header pins.
class Grid:
    def __init__(self):
        self.nx, self.ny = int(BOARD_W / RES) + 1, int(BOARD_H / RES) + 1
        self.prims = []                     # (net, layers, kind, geometry): every piece of copper placed so far
        self.block = set()                  # cells nothing may use (edge band, holes, antenna area)

    def xy(self, c):
        return c[0] * RES, c[1] * RES

    def add(self, net, layers, kind, geom):
        self.prims.append((net, layers, kind, geom))

    def cells_near(self, kind, geom, d):
        """Grid cells whose centre lies within distance d of the shape."""
        if kind == "disc":
            x, y, r = geom
            x0, y0, x1, y1 = x - r - d, y - r - d, x + r + d, y + r + d
            test = lambda cx, cy: math.hypot(cx - x, cy - y) <= r + d
        elif kind == "rect":
            ax, ay, bx, by = geom
            x0, y0, x1, y1 = ax - d, ay - d, bx + d, by + d
            test = lambda cx, cy: math.hypot(max(ax - cx, 0, cx - bx), max(ay - cy, 0, cy - by)) <= d
        else:                               # capsule: segment (ax, ay)-(bx, by) with half width w
            ax, ay, bx, by, w = geom
            x0, y0, x1, y1 = min(ax, bx) - w - d, min(ay, by) - w - d, max(ax, bx) + w + d, max(ay, by) + w + d
            vx, vy = bx - ax, by - ay
            ll = vx * vx + vy * vy or 1e-12

            def test(cx, cy):
                t = max(0.0, min(1.0, ((cx - ax) * vx + (cy - ay) * vy) / ll))
                return math.hypot(cx - ax - t * vx, cy - ay - t * vy) <= w + d
        out = []
        for i in range(int(math.floor(x0 / RES)), int(math.ceil(x1 / RES)) + 1):
            for j in range(int(math.floor(y0 / RES)), int(math.ceil(y1 / RES)) + 1):
                if test(i * RES, j * RES):
                    out.append((i, j))
        return out

    def masks(self, net, hw):
        """Per layer: cells where a track of half width hw would violate clearance; plus cells where a via can't go."""
        bad, via = [set(), set()], set()
        for n, layers, kind, geom in self.prims:
            if n == net:
                continue
            for c in self.cells_near(kind, geom, hw + CLR):
                for L in layers:
                    bad[L].add(c)
            for c in self.cells_near(kind, geom, VIA_D / 2 + CLR):
                via.add(c)
        return bad, via


def pads_info(board):
    out = []   # (net, x, y, half w, half h, round?, pad)
    for fp in board.GetFootprints():
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            x, y = pcbnew.ToMM(p.GetPosition().x) - OX, pcbnew.ToMM(p.GetPosition().y) - OY
            hw, hh = pcbnew.ToMM(bb.GetWidth()) / 2, pcbnew.ToMM(bb.GetHeight()) / 2
            out.append((p.GetNetname().lstrip("/") or None, x, y, hw, hh, p.GetShape() == pcbnew.PAD_SHAPE_CIRCLE, p))
    return out


def route_all(board, netinfo, first=()):
    g = Grid()
    pads = pads_info(board)
    for net, x, y, hw, hh, rnd, p in pads:
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:      # mounting holes: keep copper 0.5 mm off the hole
            g.add("__hole__", (0, 1), "disc", (x, y, hw + 0.5))
        elif rnd:
            g.add(net or "__nc__", (0, 1), "disc", (x, y, min(hw, hh)))
        else:
            g.add(net or "__nc__", (0, 1), "rect", (x - hw, y - hh, x + hw, y + hh))
    m = W_PWR / 2 + 0.3                                      # whole track stays out of the antenna area
    for i in range(g.nx):
        for j in range(g.ny):
            x, y = g.xy((i, j))
            if x < 0.6 or y < 0.6 or x > BOARD_W - 0.6 or y > BOARD_H - 0.6:
                g.block.add((i, j))
            if ANTENNA[0] - m <= x <= ANTENNA[2] + m and ANTENNA[1] - m <= y <= ANTENNA[3] + m:
                g.block.add((i, j))

    def search(sources, targets, bad, via_bad):
        """A* on (layer, i, j); sources / targets: sets of (layer, i, j)."""
        tx = sum(t[1] for t in targets) / len(targets)
        ty = sum(t[2] for t in targets) / len(targets)
        h = lambda s: abs(s[1] - tx) + abs(s[2] - ty)
        openq, came, cost = [], {}, {}
        for s in sources:
            cost[s] = 0
            heapq.heappush(openq, (h(s), 0, s, None))
        while openq:
            _, c, s, d = heapq.heappop(openq)
            if c > cost.get(s, 1e18):
                continue
            if s in targets:
                path = [s]
                while path[-1] in came:
                    path.append(came[path[-1]])
                return path[::-1]
            L, i, j = s
            nbrs = [((L, i + 1, j), 1, "x"), ((L, i - 1, j), 1, "x"), ((L, i, j + 1), 1, "y"), ((L, i, j - 1), 1, "y")]
            if (i, j) not in via_bad:
                nbrs.append(((1 - L, i, j), 25, d))
            for n, step, nd in nbrs:
                _, ni, nj = n
                if (ni, nj) in g.block or (ni, nj) in bad[n[0]]:
                    continue
                nc = c + step + (0.6 if d and nd != d else 0) + (0.3 if n[0] == 1 else 0)   # prefer straight, top layer
                if nc < cost.get(n, 1e18):
                    cost[n] = nc
                    came[n] = s
                    heapq.heappush(openq, (nc + h(n), nc, n, nd))
        return None

    def pad_cells(p):
        net, x, y, hw, hh, rnd, _ = p
        out = set()
        for L in (0, 1):
            for i in range(int(math.floor((x - hw) / RES)), int(math.ceil((x + hw) / RES)) + 1):
                for j in range(int(math.floor((y - hh) / RES)), int(math.ceil((y + hh) / RES)) + 1):
                    cx, cy = i * RES, j * RES
                    inside = math.hypot(cx - x, cy - y) <= min(hw, hh) * 0.8 if rnd else \
                        abs(cx - x) <= hw * 0.8 and abs(cy - y) <= hh * 0.8
                    if inside:
                        out.add((L, i, j))
        return out

    pads_by_net = {}
    for p in pads:
        if p[0] and not p[0].startswith("unconnected-("):
            pads_by_net.setdefault(p[0], []).append(p)
    # nets that failed before go first; then 3V3 (its S3 pins sit beside the antenna keep-out), signals,
    # power, and GND last (the GND pour covers most of it; tracks make sure no pad is left on an island)
    order = sorted(pads_by_net, key=lambda n: (list(first).index(n) if n in first else len(first), n == "GND",
                                              n != "+3V3", n in POWER_NETS, len(pads_by_net[n])))
    failed = []
    for net in order:
        plist = pads_by_net[net]
        hw = (W_PWR if net in POWER_NETS else W_GND if net == "GND" else W_SIG) / 2
        bad, via_bad = g.masks(net, hw)
        tree = pad_cells(plist[0])
        remaining = plist[1:]
        while remaining:
            tcx = [(c[1], c[2]) for c in tree]
            remaining.sort(key=lambda p: min(abs(p[1] / RES - a) + abs(p[2] / RES - b) for a, b in tcx))
            tgt = remaining.pop(0)
            path = search(tree, pad_cells(tgt), bad, via_bad)
            if not path:
                failed.append((net, tgt[6].GetParentFootprint().GetReference(), tgt[6].GetNumber()))
                continue
            emit(board, netinfo[net], path, hw * 2, g, net)
            tree |= set(path) | pad_cells(tgt)
    return failed


def emit(board, ni, path, width, g, net):
    """Turn a cell path into tracks and vias, and record the new copper for later clearance tests."""
    segs, start = [], path[0]
    for a, b in zip(path, path[1:]):
        if a[0] != b[0]:                                         # layer change: via
            v = pcbnew.PCB_VIA(board)
            x, y = g.xy((a[1], a[2]))
            v.SetPosition(pt(x, y))
            v.SetDrill(mm(VIA_DRILL))
            v.SetWidth(mm(VIA_D))
            v.SetNet(ni)
            board.Add(v)
            g.add(net, (0, 1), "disc", (x, y, VIA_D / 2))
            if start != a:
                segs.append((start, a))
            start = b
    if start != path[-1]:
        segs.append((start, path[-1]))
    for s0, s1 in segs:                                          # split each run into straight pieces
        run = path[path.index(s0):path.index(s1) + 1]
        pts, cur = [run[0]], None
        for a, b in zip(run, run[1:]):
            d = (b[1] - a[1], b[2] - a[2])
            if cur is not None and d != cur:
                pts.append(a)
            cur = d
        pts.append(run[-1])
        for a, b in zip(pts, pts[1:]):
            (ax, ay), (bx, by) = g.xy((a[1], a[2])), g.xy((b[1], b[2]))
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(pt(ax, ay))
            t.SetEnd(pt(bx, by))
            t.SetWidth(mm(width))
            t.SetLayer(pcbnew.F_Cu if a[0] == 0 else pcbnew.B_Cu)
            t.SetNet(ni)
            board.Add(t)
            g.add(net, (a[0],), "seg", (ax, ay, bx, by, width / 2))


def add_zones(board, netinfo):
    def outline(z, x0, y0, x1, y1):
        o = z.Outline()
        o.NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            o.Append(pt(x, y))
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(netinfo["GND"])
        z.SetLocalClearance(mm(0.3))
        z.SetMinThickness(mm(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        outline(z, 0.3, 0.3, BOARD_W - 0.3, BOARD_H - 0.3)
        board.Add(z)
    k = pcbnew.ZONE(board)                                       # no copper under the S3 antenna
    k.SetIsRuleArea(True)
    k.SetDoNotAllowTracks(True)
    k.SetDoNotAllowVias(True)
    k.SetDoNotAllowZoneFills(True)
    k.SetLayerSet(pcbnew.LSET.AllCuMask())
    outline(k, *ANTENNA)
    board.Add(k)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


def main():
    write_s3_footprint()
    first = []
    for attempt in range(1, 9):                      # rip-up and retry: nets that failed go first next time
        board, netinfo = build_board()
        failed = route_all(board, netinfo, first)
        print(f"attempt {attempt}: {len(failed)} unrouted", [f[0] for f in failed])
        if not failed:
            break
        first = list(dict.fromkeys([f[0] for f in failed] + first))
    add_texts(board)
    add_zones(board, netinfo)
    path = os.path.join(OUT, PROJECT + ".kicad_pcb")
    board.Save(path)
    tracks = [t for t in board.GetTracks()]
    print("saved", path, "|", sum(1 for t in tracks if isinstance(t, pcbnew.PCB_VIA)), "vias,",
          sum(1 for t in tracks if not isinstance(t, pcbnew.PCB_VIA)), "track segments")
    print("FAILED:", failed if failed else "none")


if __name__ == "__main__":
    main()
