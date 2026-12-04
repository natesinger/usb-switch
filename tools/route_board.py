"""
Copper for the USB switch board (USB 2.0 only), in the order it is laid down:

1. fixed breakouts: the USB-C (A6 / A7 straight down; B6 joins D+ through a short B.Cu jumper,
   B7 joins D- in a loop just above the pad row; CC, VBUS, GND), the upstream USBLC6 with the
   two in-line test pads, and each Type-A port (D-/D+ straight back into its USBLC6, GND, the
   VBUS test pad)
2. the switches' control pins (SEL, VCC, OEn): a via each just outside the pin row, VCC tied
   to the switch's 100 nF
3. every USB 2.0 pair on F.Cu over the solid In1 GND plane (router): no via on the main path
4. vias to the planes for the GND / +3V3 pins not connected yet
5. zones: In1 GND, In2 +3V3, GND pours on F.Cu / B.Cu (none inside the mounting-hole keepouts)

What is left (VBUS, logic, CC, LEDs) is routed by Freerouting afterwards (tools/autoroute.py).
Main-path lengths per pair net and per port path go to out/pair_paths.json.
"""
import collections
import fnmatch
import json
import math
import os
import sys
import time

import pcbnew
from pairroute import Router, Term, WIDTH, plen
from pcblib import mm, pad_rect

HS_PATTERNS = ('*_DP', '*_DN')
UP, DOWN, LEFT, RIGHT = (0, -1), (0, 1), (-1, 0), (1, 0)
PLANE = {'GND', '+3V3'}
SMALL = (0.4, 0.2)               # via for single power / control pins
VBUS_VIA = (0.5, 0.25)
# TMUXHS221 in its unrotated frame: D on the left, DA (SEL low) at the bottom, DB (SEL high)
# on the right, SEL / VCC / OEn on top.  Vias for the three control pins just above them.
MUX_DIR = {'D': (-1, 0), 'DA': (0, 1), 'DB': (1, 0)}
MUX_PINS = {'D': ('1', '2'), 'DA': ('5', '4'), 'DB': ('7', '6')}
MUX_VIA = {'10': (-0.95, -1.75), '9': (0.0, -1.95), '8': (0.95, -1.75)}
HS_TAGS = ('HS1', 'HS2', 'HS3', 'HS4')
# the tree: (net, from (switch, port), to (switch, port) or a Type-A port number)
TREE = (('L', ('HS4', 'DA'), ('HS3', 'D')),
        ('L12', ('HS3', 'DA'), ('HS1', 'D')),
        ('P1', ('HS1', 'DA'), 1),
        ('P2', ('HS1', 'DB'), 2),
        ('P3', ('HS3', 'DB'), 3),
        ('R45', ('HS4', 'DB'), ('HS2', 'D')),
        ('P4', ('HS2', 'DA'), 4),
        ('P5', ('HS2', 'DB'), 5))
PATHS = {1: ('USBC', 'L', 'L12', 'P1'), 2: ('USBC', 'L', 'L12', 'P2'), 3: ('USBC', 'L', 'P3'),
         4: ('USBC', 'R45', 'P4'), 5: ('USBC', 'R45', 'P5')}


def is_hs(n):
    return any(fnmatch.fnmatch(n, p) for p in HS_PATTERNS)


def turn(v, rot):
    """A direction / offset of a part's unrotated frame, turned by the part's rotation."""
    x, y = v
    for _ in range(int(round(rot / 90.0)) % 4):     # +90 degrees in KiCad: (x, y) -> (y, -x)
        x, y = y, -x
    return x, y


class Ctx:
    def __init__(self, B, W, H, holes=(), hole_keep=0.0):
        self.B, self.W, self.H = B, W, H
        self.R = Router(B, W, H)
        self.R.mark_pair_nets([n for n in B.nets if is_hs(n)])
        self.R.match = 0.02                 # length-match every routed pair to 0.02 mm
        for x, y in holes:                  # mounting holes: no copper of ours near the pillars
            self.R.keepout({'F', 'B'}, (x - hole_keep, y - hole_keep, x + hole_keep, y + hole_keep))
        self.main = collections.Counter()   # main-path copper length per pair net
        self.branch = collections.Counter() # USB-C B-row branches (stubs in one orientation)
        self.vias = collections.Counter()   # vias on a pair net, by where they are

    def pad(self, tag, num):
        return self.B.padxy(tag, num)

    def rect(self, tag, num):
        return pad_rect(self.B.pad(tag, num))

    def net(self, tag, num):
        return self.B.pad(tag, num).GetNetname()

    def pos(self, tag):
        return mm(self.B.fp[tag].GetPosition())

    def rot(self, tag):
        return self.B.fp[tag].GetOrientationDegrees()

    def T(self, tag, nP, nN, u, dist=0.9, **kw):
        """Terminal on two pads of one part."""
        return Term(self.pad(tag, nP), self.pad(tag, nN), u, dist, **kw)

    def t(self, pts, w, net, layer='F'):
        self.R.track(pts, w, layer, net)

    def line(self, pts, net, layer='F', branch=False):
        """A fixed USB 2.0 conductor, counted into the main path or a branch."""
        self.R.track(pts, WIDTH, layer, net, True)
        (self.branch if branch else self.main)[net] += plen(pts)

    def via(self, x, y, net, size=0.45, drill=0.2):
        self.R.via(x, y, net, size, drill)

    def pair(self, name, net, a, b, **kw):
        self.R.pair(name, net + '_DP', net + '_DN', 'F', a, b, **kw)
        _, _, lp, ln = self.R.report[-1]
        self.main[net + '_DP'] += lp
        self.main[net + '_DN'] += ln


# ---------------------------------------------------------------------------
# 1. connectors
# ---------------------------------------------------------------------------
def usb_c_breakout(c):
    """GCT USB4105 (16P, mouth on the back edge).  Returns the pair terminal below A6/A7."""
    p, J = c.pad, 'J_UP'
    a6, a7, b6, b7 = p(J, 'A6'), p(J, 'A7'), p(J, 'B6'), p(J, 'B7')
    top, bot = c.rect(J, 'A6')[1], c.rect(J, 'A6')[3]
    # A row: D- (A7) left of D+ (A6), the order the tree needs; straight down
    ye = bot + 1.07
    c.line([a6, (a6[0], ye)], 'USBC_DP')
    c.line([a7, (a7[0], ye)], 'USBC_DN')
    # B7 (D-) joins A7 in a loop just above the pad row, over A6: no via
    yl = top - 0.38
    c.line([b7, (b7[0], yl), (a7[0], yl), a7], 'USBC_DN', branch=True)
    # B6 (D+) drops through a via, passes under the A7 line on B.Cu, comes up on the A6 line.
    # The jumper is as long as the D- loop, so the pair stays matched with the plug turned over.
    yj = bot + 0.67
    c.line([b6, (b6[0], yj)], 'USBC_DP', branch=True)
    leg = (c.branch['USBC_DN'] - abs(a6[0] - b6[0])) / 2
    c.line([(b6[0], yj), (b6[0], yj + leg), (a6[0], yj + leg), (a6[0], yj)], 'USBC_DP', 'B',
           branch=True)
    c.via(b6[0], yj, 'USBC_DP', *SMALL); c.via(a6[0], yj, 'USBC_DP', *SMALL)
    c.vias['USBC_DP B-row jumper'] += 2
    # plugged the other way round, D+ comes in through B6 and joins A6's line at yj (the A6
    # line above yj is then the stub), D- through B7 and the loop
    c.b_side = {'USBC_DP': c.branch['USBC_DP'] - (yj - a6[1]), 'USBC_DN': c.branch['USBC_DN']}
    # CC1 / CC2 straight down into their 5.1k (placed right under the pads)
    for pin, r in (('A5', 'R_CC1'), ('B5', 'R_CC2')):
        a, q = p(J, pin), p(r, '1')
        c.t([a, (a[0], q[1])], 0.2, c.net(J, pin))
    # VBUS: a via below each VBUS pad, outboard of the CC resistors
    c.vbus_up = []
    for pin in ('A4', 'A9'):
        a = p(J, pin)
        s = 1 if a[0] > c.pos(J)[0] else -1
        v = (a[0] + s * 0.25, bot + 1.32)
        c.t([a, (a[0], bot + 0.6), v], 0.4, 'VBUS'); c.via(*v, 'VBUS', *VBUS_VIA)
        c.vbus_up.append(v)
    # GND pads sideways into the shell tabs (plated, so they reach every GND layer)
    for pin in ('A1', 'A12'):
        a = p(J, pin)
        s = 1 if a[0] > c.pos(J)[0] else -1
        c.t([a, (c.pos(J)[0] + s * 4.32, a[1])], 0.3, 'GND')
    return Term((a6[0], ye), (a7[0], ye), DOWN, 0.8)


def usb_up_esd(c):
    """Upstream USBLC6 (turned 180 degrees: inputs east, outputs west) and the two in-line
    test pads.  Returns the terminals at its inputs and after the test pads."""
    p, e = c.pad, 'ESD_UP_HS'
    i1, i3, o6, o4 = p(e, '1'), p(e, '3'), p(e, '6'), p(e, '4')      # D+ in/out, D- in/out
    tp, tn = p('TP_USBC_DP', '1'), p('TP_USBC_DN', '1')
    assert abs(tp[1] - o6[1]) < 1e-3 and abs(tn[1] - o4[1]) < 1e-3, 'test pads off the lines'
    xe = min(tp[0], tn[0])
    c.line([i1, o6, (xe, o6[1])], 'USBC_DP')          # through the package, then TP_USBC_DP
    c.line([i3, o4, (xe, o4[1])], 'USBC_DN')          # through the package, then TP_USBC_DN
    g = p(e, '2')                                     # GND between the inputs: via outboard
    c.t([g, (g[0] + 0.85, g[1])], 0.2, 'GND'); c.via(g[0] + 0.85, g[1], 'GND', *SMALL)
    v = p(e, '5')                                     # VBUS between the outputs
    c.t([v, (v[0] - 0.9, v[1])], 0.3, 'VBUS'); c.via(v[0] - 0.9, v[1], 'VBUS', *VBUS_VIA)
    return Term(i1, i3, RIGHT, 1.8), Term((xe, o6[1]), (xe, o4[1]), LEFT, 1.5)


def usb_a_breakout(c, n):
    """Vertical Type-A: D-/D+ (front pin row) straight back between the unused SuperSpeed pins
    into the USBLC6 (flow-through), GND into the GND drain pin, the VBUS test pad to pin 1.
    Returns the pair terminal at the USBLC6's back pins."""
    p, P = c.pad, 'P%d' % n
    J, e, tp = 'J_' + P, 'ESD_%s_HS' % P, 'TP_%s_VBUS' % P
    for cp, ep, op, net in (('2', '1', '6', P + '_DN'), ('3', '3', '4', P + '_DP')):
        a = p(J, cp)
        c.line([a, (a[0], c.rect(e, ep)[3] + 0.1), p(e, ep), p(e, op)], net)
    c.t([p(e, '2'), p(J, '7')], 0.3, 'GND')
    p5 = p(e, '5')                                    # USBLC6 VBUS (back middle): via behind it
    v = (p5[0], c.rect(e, '5')[1] - 0.45)
    c.t([p5, v], 0.3, P + '_VBUS'); c.via(*v, P + '_VBUS', *VBUS_VIA)
    t, j1 = p(tp, '1'), p(J, '1')                     # test pad -> between pins 9 and 8 -> pin 1
    xb = (p(J, '9')[0] + p(J, '8')[0]) / 2
    c.t([t, (xb, t[1] + abs(xb - t[0])), (xb, j1[1] - abs(j1[0] - xb)), j1], 0.3, P + '_VBUS')
    return c.T(e, '4', '6', UP, 2.2)


# ---------------------------------------------------------------------------
# 2. switch control pins
# ---------------------------------------------------------------------------
def mux_term(c, tag, port, dist=0.9):
    return c.T(tag, *MUX_PINS[port], turn(MUX_DIR[port], c.rot(tag)), dist)


def mux_controls(c, tag):
    x, y = c.pos(tag)
    r = c.rot(tag)
    P = lambda dx, dy: (lambda d: (x + d[0], y + d[1]))(turn((dx, dy), r))
    vias = {}
    for num, (vx, vy) in MUX_VIA.items():
        q = c.pad(tag, num)
        fx = {'10': -0.4, '9': 0.0, '8': 0.4}[num]
        v = P(vx, vy)
        c.t([q, P(fx, -1.35), v] if num != '9' else [q, v], 0.15, c.net(tag, num))
        c.via(*v, c.net(tag, num), *SMALL)
        vias[num] = v
    cap = 'C_' + tag                                  # VCC via -> the 100 nF's +3V3 pad
    k = '1' if c.net(cap, '1') == '+3V3' else '2'
    c.t([vias['9'], c.pad(cap, k)], 0.2, '+3V3')


# ---------------------------------------------------------------------------
# 3. USB 2.0 pairs
# ---------------------------------------------------------------------------
def hs_pairs(c, usbc, esd_in, esd_out, ports):
    c.pair('USB2 USB-C -> ESD', 'USBC', usbc, esd_in, margin=4)
    c.pair('USB2 ESD -> HS4', 'USBC', esd_out, mux_term(c, 'HS4', 'D'), margin=4)
    for net, (h, port), dst in TREE:
        b = ports[dst] if isinstance(dst, int) else mux_term(c, *dst)
        c.pair('USB2 ' + net, net, mux_term(c, h, port), b, margin=6)


def seg_pt(ax, ay, bx, by, px, py):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def seg_seg(ax, ay, bx, by, cx, cy, dx, dy):
    d1 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    d2 = (bx - ax) * (dy - ay) - (by - ay) * (dx - ax)
    d3 = (dx - cx) * (ay - cy) - (dy - cy) * (ax - cx)
    d4 = (dx - cx) * (by - cy) - (dy - cy) * (bx - cx)
    if d1 * d2 < 0 and d3 * d4 < 0:
        return 0.0
    return min(seg_pt(ax, ay, bx, by, cx, cy), seg_pt(ax, ay, bx, by, dx, dy),
               seg_pt(cx, cy, dx, dy, ax, ay), seg_pt(cx, cy, dx, dy, bx, by))


def seg_rect(ax, ay, bx, by, x0, y0, x1, y1):
    if x0 <= ax <= x1 and y0 <= ay <= y1:
        return 0.0
    return min(seg_seg(ax, ay, bx, by, *e) for e in
               ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)))


TRUNK_W = 1.2                    # VBUS trunk (B.Cu): about 0.4 mOhm/mm in 1 oz copper
TRUNK_VIA = (0.6, 0.3)


def vbus_trunk(c, w=TRUNK_W, clr=0.2):
    """VBUS from the USB-C to the five port switches over one wide B.Cu track: down from the
    left VBUS via, along the board behind the ports' ESD parts, and a drop + via onto each
    switch's input cap (Freerouting finishes cap -> switch IN, a few mm).  Left to Freerouting
    at 0.5 mm, VBUS took about 200 mm (~0.2 ohm) to reach P1."""
    drops = []
    for n in range(1, 6):
        tag = 'CI_P%d' % n
        k = '1' if c.net(tag, '1') == 'VBUS' else '2'
        r = c.rect(tag, k)
        drops.append((c.pad(tag, k), r))
    src = min(c.vbus_up)                                   # the left VBUS via
    ok = lambda pts, lay=('B',), ww=w: clear(c, pts, ww, 'VBUS', set(lay), clr, 0.3)
    xs = [d[0][0] for d in drops]
    frange = lambda a, b, st: [round(a + i * st, 3) for i in range(int(round((b - a) / st)) + 1)]
    for yt in frange(26.4, 29.0, 0.05):
        if not ok([(min(xs), yt), (max(xs), yt)]):
            continue
        # each drop: B.Cu down to a via above the cap's VBUS pad, F.Cu into the pad
        legs = []
        for (px_, py_), r in drops:
            yv = r[1] - TRUNK_VIA[0] / 2 - clr - 0.05
            if yv < yt or not (ok([(px_, yt), (px_, yv)]) and ok([(px_, yv)], ('F', 'B'), TRUNK_VIA[0])):
                break
            legs.append((px_, yv, py_))
        else:
            # the riser from the USB-C via: 45 degrees off the via, then straight down
            for dx in frange(0.0, 6.0, 0.05):
                xr = src[0] - dx
                pts = [src, (xr, src[1] + dx), (xr, yt)] if dx else [src, (xr, yt)]
                if ok(pts):
                    break
            else:
                continue
            c.t(pts, w, 'VBUS', layer='B')
            # the trunk in pieces that end at every junction (riser, drops): one segment per span,
            # so each junction is a shared end point, not a T onto the middle of a long track
            stops = sorted(set(xs) | {xr})
            for xa, xb in zip(stops, stops[1:]):
                c.t([(xa, yt), (xb, yt)], w, 'VBUS', layer='B')
            for px_, yv, py_ in legs:
                c.t([(px_, yt), (px_, yv)], w, 'VBUS', layer='B')
                c.via(px_, yv, 'VBUS', *TRUNK_VIA)
                c.t([(px_, yv), (px_, py_)], 0.5, 'VBUS')
            print('  VBUS trunk: %.1f mm wide on B.Cu at y %.2f, riser x %.2f, drops at %s' % (
                w, yt, xr, ' '.join('%.2f' % x for x in xs)))
            return yt
    raise SystemExit('VBUS trunk: no clear route found')


def clear(c, pts, w, net, layers, clr, clr_pair):
    """True if a track (or, for one point, a via) keeps its clearance to other copper."""
    segs = list(zip(pts, pts[1:])) if len(pts) > 1 else [(pts[0], pts[0])]
    xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
    bx0, bx1, by0, by1 = min(xs) - 2, max(xs) + 2, min(ys) - 2, max(ys) + 2
    for lay, n, kind, g, is_pair in c.R.geo.items:
        if n == net or not (lay & layers):
            continue
        if kind == 'rect':
            if g[2] < bx0 or g[0] > bx1 or g[3] < by0 or g[1] > by1:
                continue
        elif kind == 'circ':
            if not (bx0 < g[0] < bx1 and by0 < g[1] < by1):
                continue
        elif max(g[0], g[2]) < bx0 or min(g[0], g[2]) > bx1 or max(g[1], g[3]) < by0 or min(g[1], g[3]) > by1:
            continue
        need = (clr_pair if is_pair else clr) + w / 2
        for (ax, ay), (bx, by) in segs:
            if kind == 'circ':
                d = seg_pt(ax, ay, bx, by, g[0], g[1]) - g[2]
            elif kind == 'rect':
                d = seg_rect(ax, ay, bx, by, *g)
            else:
                d = seg_seg(ax, ay, bx, by, *g[:4]) - g[4]
            if d < need:
                return False
    return True


def plane_vias(c, tags=None, skip=()):
    """Every GND/+3V3 SMD pad not yet touched by its own net gets a stub + via to its plane."""
    placed, failed = 0, []
    touched = {}
    for lay, n, kind, g, _ in c.R.geo.items:
        if n in PLANE and kind in ('seg', 'circ'):
            touched.setdefault(n, []).append((kind, g))
    fps = [c.B.fp[t] for t in tags] if tags else list(c.B.b.GetFootprints())
    skip_refs = {c.B.fp[t].GetReference() for t in skip}
    for fp in fps:
        if fp.GetReference() in skip_refs:
            continue
        fx, fy = mm(fp.GetPosition())
        for pad in fp.Pads():
            net = pad.GetNetname()
            if net not in PLANE or pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            x0, y0, x1, y1 = pad_rect(pad)
            px, py = (x0 + x1) / 2, (y0 + y1) / 2
            hit = False
            for kind, g in touched.get(net, ()):
                if kind == 'circ':
                    hit = x0 - g[2] <= g[0] <= x1 + g[2] and y0 - g[2] <= g[1] <= y1 + g[2]
                else:
                    hit = any(x0 - 1e-3 <= qx <= x1 + 1e-3 and y0 - 1e-3 <= qy <= y1 + 1e-3
                              for qx, qy in ((g[0], g[1]), (g[2], g[3])))
                if hit:
                    break
            if hit:
                continue
            dx, dy = px - fx, py - fy
            if abs(dx) < 1e-3 and abs(dy) < 1e-3:
                dirs = [(0, -1), (0, 1), (-1, 0), (1, 0)]
            elif abs(dx) >= abs(dy):
                dirs = [(1 if dx > 0 else -1, 0), (0, -1), (0, 1), (-1 if dx > 0 else 1, 0)]
            else:
                dirs = [(0, 1 if dy > 0 else -1), (-1, 0), (1, 0), (0, -1 if dy > 0 else 1)]
            ok = False
            for u in dirs:
                e = (abs(u[0]) * (x1 - x0) + abs(u[1]) * (y1 - y0)) / 2
                for dist in (0.45, 0.6, 0.8, 1.0, 1.3, 1.7, 2.2):
                    for lat in (0.0, 0.3, -0.3, 0.6, -0.6, 0.9, -0.9):
                        n = (-u[1], u[0])
                        edge = (px + u[0] * e, py + u[1] * e)
                        vx = edge[0] + u[0] * dist + n[0] * lat
                        vy = edge[1] + u[1] * dist + n[1] * lat
                        if not (0.8 < vx < c.W - 0.8 and 0.8 < vy < c.H - 0.8):
                            continue
                        if not clear(c, [(vx, vy)], SMALL[0], net, {'F', 'B'}, 0.17, 0.25):
                            continue
                        stub = [(px, py), edge, (vx, vy)]
                        if not clear(c, stub[1:], 0.2, net, {'F'}, 0.17, 0.2):
                            continue
                        c.t(stub, 0.2, net)
                        c.via(vx, vy, net, *SMALL)
                        touched.setdefault(net, []).append(('circ', (vx, vy, 0.2)))
                        ok = True
                        break
                    if ok:
                        break
                if ok:
                    break
            if ok:
                placed += 1
            else:
                failed.append('%s.%s' % (fp.GetReference(), pad.GetNumber()))
    return placed, failed



# ---------------------------------------------------------------------------
# 5. zones
# ---------------------------------------------------------------------------
def solid_ground_pads(c):
    """Full zone connection for the GND pads of the fine-pitch parts: no starved spokes."""
    for tag in ('J_UP',) + HS_TAGS:
        for pad in c.B.fp[tag].Pads():
            if pad.GetNetname() == 'GND':
                pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)


def zones(c):
    B, W, H = c.B, c.W, c.H
    full = [(0.3, 0.3), (W - 0.3, 0.3), (W - 0.3, H - 0.3), (0.3, H - 0.3)]
    B.zone('GND', pcbnew.In1_Cu, full, 0, clearance=0.2, name='GND plane')
    B.zone('+3V3', pcbnew.In2_Cu, full, 0, clearance=0.2, name='3V3 plane')
    solid_ground_pads(c)
    for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = B.zone('GND', lay, full, 0, clearance=0.35, name='GND pour')
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)


def path_report(c, out):
    """Main-path length of every pair net, and per port from the USB-C, with the vias on it."""
    nets = {}
    for n in sorted({k[:-3] for k in c.main}):
        nets[n] = {'D+': round(c.main[n + '_DP'], 3), 'D-': round(c.main[n + '_DN'], 3)}
    paths = {}
    for port, chain in PATHS.items():
        dp = sum(c.main[n + '_DP'] for n in chain)
        dn = sum(c.main[n + '_DN'] for n in chain)
        paths['P%d' % port] = {'nets': list(chain), 'D+': round(dp, 3), 'D-': round(dn, 3),
                               'skew': round(abs(dp - dn), 3), 'vias_main_path': 0}
    for port, chain in PATHS.items():           # the plug turned over: B6 / B7 instead
        q = paths['P%d' % port]
        dp, dn = q['D+'] + c.b_side['USBC_DP'], q['D-'] + c.b_side['USBC_DN']
        q['flipped'] = {'D+': round(dp, 3), 'D-': round(dn, 3), 'skew': round(abs(dp - dn), 3),
                        'vias': {'D+': 2, 'D-': 0}}
    data = {'note': 'lengths in mm along the copper, pad centre to pad centre, USB-C to the '
                    'Type-A pin; main path = plug in the A orientation (no vias); flipped = '
                    'plug the other way round (B6 / B7, two vias on D+ at the USB-C)',
            'nets': nets, 'paths': paths,
            'usb_c_branches': {k: round(v, 3) for k, v in c.branch.items()}}
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(data, open(out, 'w'), indent=1)
    return data


def run(B, W, H, UX, holes=(), hole_keep=0.0, out=None):
    t0 = time.time()
    lap = lambda what: (print('%-44s %5.1fs' % (what, time.time() - t0)), sys.stdout.flush())
    c = Ctx(B, W, H, holes, hole_keep)
    usbc = usb_c_breakout(c)
    esd_in, esd_out = usb_up_esd(c)
    ports = {n: usb_a_breakout(c, n) for n in range(1, 6)}
    for h in HS_TAGS:
        mux_controls(c, h)
    lap('breakouts, switch control vias')
    hs_pairs(c, usbc, esd_in, esd_out, ports)
    lap('USB 2.0 pairs (F.Cu)')
    vbus_trunk(c)
    lap('VBUS trunk (B.Cu)')
    placed, failed = plane_vias(c)
    lap('plane vias %d (no room: %s)' % (placed, ' '.join(failed) or '-'))
    zones(c)
    lap('zones')
    if out:
        d = path_report(c, out)
        worst = max(d['paths'].items(), key=lambda kv: kv[1]['D+'])
        print('  longest path %s: D+ %.2f / D- %.2f mm' % (worst[0], worst[1]['D+'], worst[1]['D-']))
    return c
