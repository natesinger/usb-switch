#!/usr/bin/env python3
"""
Enclosure and keycaps for the HSM Key Selector, built from the board as it is.

    /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd case/build_case.py
    CASE_STYLE=float /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd case/build_case.py

Board data comes from usb_switch.kicad_pcb itself (case/board_geom.py: every switch, port, LED,
hole and connector at its real body centre), so the case cannot drift from the board.

Styles (CASE_STYLE, default studio): see STYLES below.  The default style writes to case/out/,
the others to case/out/variants/<style>/:
    lid.step / lid.stl          top shell: deck, key well or plate, port openings, light funnels
    base.step / base.stl        bottom tray: standoffs and countersunk screw holes (a foot sticks over each)
    feet.step                   the four stick-on feet over the screw heads (bought; for the assembly views)
    inlay.step / inlay.stl      the lettering, as bodies sitting in 0.6 mm pockets in the lid
    liner.step                  (light-coloured styles) black light-funnel liners, multi-material
    lens_<name>.step/.stl       one light-pipe insert per LED
    keycap_<name>.step/.stl     each keycap at the origin, upright; _legend = its legend inlay
    keycaps.step                all keycaps in place on the board (legends included)
    keycap_legends.svg          1:1 legend artwork per keycap, for dye-sub / UV-print vendors
    case.3mf, keycaps.3mf       every part with its colour (multi-material printing, colour resin)
    case_lid.wrl, case_base.wrl coloured models for KiCad's 3D viewer (1 unit = 2.54 mm)
    artwork.svg                 the lid lettering as vector art, for pad/UV printing
    parts.json                  every part, its colour and material, for the spec and the checks

Coordinates: x = board x, y = board y (0 at the back edge, growing toward the user), z = height
above the board's top surface, all in mm.  FreeCAD gets them as (x, -y, z) so the model is
right-handed and matches KiCad's STEP export (which also flips y).
"""
import json
import math
import os
import sys

import FreeCAD
import Part
from FreeCAD import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
FONT = '/System/Library/Fonts/Supplemental/Arial Bold.ttf'
FONT_REG = '/System/Library/Fonts/Supplemental/Arial.ttf'
if not os.path.exists(FONT):                 # Linux: Liberation Sans has Arial's letter widths
    FONT = '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf'
    FONT_REG = '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf'

# ---------------------------------------------------------------------------
# styles: each is a set of overrides of the parameters below plus colours
# ---------------------------------------------------------------------------
NAMED = {'charcoal': (0.16, 0.17, 0.19), 'black': (0.07, 0.07, 0.08), 'offwhite': (0.93, 0.93, 0.90),
         'navy': (0.07, 0.11, 0.23), 'silver': (0.78, 0.80, 0.83), 'light': (0.88, 0.88, 0.86),
         'white': (0.95, 0.95, 0.97), 'red': (0.80, 0.07, 0.09), 'blue': (0.10, 0.28, 0.80),
         'yellow': (0.98, 0.78, 0.08), 'green': (0.10, 0.75, 0.30), 'clear': (0.92, 0.95, 0.97),
         'lightblue': (0.35, 0.62, 1.00), 'lightred': (1.00, 0.36, 0.36), 'capgrey': (0.22, 0.23, 0.25),
         'pcb_black': (0.06, 0.06, 0.07), 'pcb_blue': (0.03, 0.17, 0.48), 'pcb_white': (0.93, 0.93, 0.92),
         'pcb_green': (0.05, 0.35, 0.15)}
PED = {'CO1': 'black', 'CO2': 'black', 'CO3': 'black', 'SO': 'blue', 'Domain': 'red', 'OFF': 'yellow'}
STYLES = {
    'studio': {
        'title': 'Studio: keys sunk in a framed well, sculpted keycaps in the PED key colours',
        'FRAME_Z': 13.5, 'WELL_STYLE': 'well', 'CAP_PROFILE': 'sculpt',
        'case': 'charcoal', 'inlay': 'offwhite', 'liner': None, 'pcb': 'pcb_black',
        'caps': {k: (c, 'black' if c == 'yellow' else 'white') for k, c in PED.items()},
    },
    'slab': {
        'title': 'Slab: one flat top, keycaps sit flush in a shallow well, tall uniform keycaps',
        'FRAME_Z': 13.5, 'WELL_STYLE': 'well', 'CAP_PROFILE': 'xda',
        'case': 'navy', 'inlay': 'silver', 'liner': None, 'pcb': 'pcb_blue',
        'caps': {'CO1': ('light', 'black'), 'CO2': ('light', 'black'), 'CO3': ('light', 'black'),
                 'SO': ('light', 'blue'), 'Domain': ('light', 'red'), 'OFF': ('yellow', 'black')},
    },
    'float': {
        'title': 'Float: switches on an open plate, keys float above it; light case, black light funnels',
        'FRAME_Z': 4.9, 'WELL_STYLE': 'float', 'CAP_PROFILE': 'dsa',
        'case': 'light', 'inlay': 'charcoal', 'liner': 'black', 'pcb': 'pcb_white',
        'caps': {'CO1': ('capgrey', 'white'), 'CO2': ('capgrey', 'white'), 'CO3': ('capgrey', 'white'),
                 'SO': ('capgrey', 'lightblue'), 'Domain': ('capgrey', 'lightred'), 'OFF': ('capgrey', 'yellow')},
    },
}
DEFAULT_STYLE = 'studio'
STYLE_NAME = os.environ.get('CASE_STYLE') or getattr(sys, 'case_style', None) or DEFAULT_STYLE
STYLE = STYLES[STYLE_NAME]
OUT = os.path.join(HERE, 'out') if STYLE_NAME == DEFAULT_STYLE else os.path.join(HERE, 'out', 'variants', STYLE_NAME)

# ---------------------------------------------------------------------------
# board data
# ---------------------------------------------------------------------------
DEFAULT = {
    'board': {'w': 140.0, 'h': 66.0, 'thickness': 1.6, 'corner_r': 2.0},
    'holes': {'d': 3.2, 'at': [[3.5, 3.5], [136.5, 3.5], [3.5, 62.5], [136.5, 62.5]]},
    'usb_c': {'x': 59.0, 'z_centre': 1.63, 'width': 8.94, 'height': 3.26, 'face_y': -0.6},
    'ports': [{'name': n, 'x': x, 'y0': 30.76, 'y1': 36.54, 'x0': x - 6.61, 'x1': x + 6.61,
               'height': 13.7} for n, x in (('CO1', 15), ('CO2', 37), ('CO3', 59),
                                            ('SO', 81), ('Domain', 103))],
    'keys': [{'name': n, 'x': x, 'y': 49.2} for n, x in (('CO1', 15), ('CO2', 37), ('CO3', 59),
                                                          ('SO', 81), ('Domain', 103), ('OFF', 125))],
    'key_leds': [{'name': n, 'x': x, 'y': 61.8, 'colour': c} for n, x, c in (
        ('CO1', 15, 'white'), ('CO2', 37, 'white'), ('CO3', 59, 'white'),
        ('SO', 81, 'blue'), ('Domain', 103, 'red'), ('OFF', 125, 'yellow'))],
    'status_leds': [{'name': 'FAULT', 'x': 121.0, 'y': 26.7, 'colour': 'red'},
                    {'name': 'PWR', 'x': 129.0, 'y': 26.7, 'colour': 'green'}],
    'slot': {'x0': 118.39, 'x1': 131.61, 'y0': 30.76, 'y1': 36.54},
    'max_part_height': 2.0,
    'max_below': 4.1,
}


def load_mech():
    """Positions come from the .kicad_pcb itself (board_geom.py): it is what gets manufactured.
    out/mech.json (from tools/gen_pcb.py) is only cross-checked against it, plus a few values the
    board file does not hold (connector heights)."""
    m = json.loads(json.dumps(DEFAULT))
    pcb = os.path.join(ROOT, 'usb_switch.kicad_pcb')
    src = 'built-in defaults'
    if os.path.exists(pcb):
        import board_geom
        real = board_geom.mech(pcb)
        for k, v in real.items():
            if k in ('usb_c', 'board'):
                m[k].update(v)
            elif v:
                m[k] = v
        src = os.path.relpath(pcb, ROOT)
    path = os.path.join(ROOT, 'out', 'mech.json')
    if os.path.exists(path):
        got = json.load(open(path))
        for k in ('keys', 'key_leds', 'status_leds'):
            mine = {e['name']: e for e in m.get(k, [])}
            for e in got.get(k, []):
                c = e.get('centre') or [e.get('x', 0), e.get('y', 0)]
                me = mine.get(e.get('name'))
                if me and max(abs(me['x'] - c[0]), abs(me['y'] - c[1])) > 0.05:
                    print('note: mech.json %s %s at (%.2f, %.2f), the board file at (%.2f, %.2f)'
                          % (k, e['name'], c[0], c[1], me['x'], me['y']))
        h = (got.get('usb_c') or {}).get('height')
        if h and 2.5 < h < 5.0:
            m['usb_c']['height'] = h
            m['usb_c']['z_centre'] = h / 2
    print('board data from', src, '(%.1f x %.1f mm)' % (m['board']['w'], m['board']['h']))
    return m


M = load_mech()
BW, BH, BT = M['board']['w'], M['board']['h'], M['board']['thickness']

# ---------------------------------------------------------------------------
# case parameters (mm)
# ---------------------------------------------------------------------------
GAP = 0.3            # board edge to the inside of the walls
WALL = 2.0           # side walls
TOP = 1.8            # deck thickness
PLAN_R = 5.0         # outside corner radius seen from above
DECK_Z = 13.5        # back deck (ports): just under the USB-A receptacle tops (13.7) so plugs seat
FRAME_Z = 13.5       # key frame: ~2.5 mm above the keycap skirts at rest, like a high-profile case
TOKEN_HALF = 4.75    # deck -> key-area step sits this far in front of the port centres: clears a plugged-in
                     # key token (iKey ~8 mm thick, centred on the port)
SPLIT_Z = -3.6       # lid / base parting line
STANDOFF = 4.0       # board bottom to the base floor (THT pins reach ~4.1 below the board top)
FLOOR = 1.6          # base floor; M3 x 10 countersunk screws then reach 2.8 mm into every insert
WELL_STYLE = 'well'  # 'well': keys sunk in a framed well with a plate at the bottom;
                     # 'float': the top surface is the plate, keys float above it
CAP = 18.0           # keycap footprint (Cherry/OEM 1u)
WELL_CLR = 0.75      # keycap to well wall
WELL_R = 2.0         # well corner radius (keeps 0.4 mm to a 1 mm cap corner radius)
PLATE_TOP = 5.0      # MX standard plate height above the PCB
PLATE_T = 1.3
SW_HOLE = 16.6       # the MX switch's 15.6 mm flange + 0.5 a side: the lid goes on after the switches are
                     # soldered, so every hole must pass down over the flange (the PCB holds the switches).
                     # 0.5, not 0.3: JLC3DP full-colour resin is +-0.2 mm per dimension and +-0.3% over 100 mm,
                     # and the six switches span 110 mm, so 0.3 could close to nothing at the end keys
PORT_SHELL = (13.1, 5.75)  # shell of the vertical USB-A receptacle (JMEconn USB-2.0AFZC13.7DDL-B drawing,
                           # +-0.1; straight sides, no flange); fit_check measures it on the board model
PORT_CLR = 0.5       # opening round that shell, per side, over the top PORT_SNUG mm: holds the port upright.
                     # Worst case it closes by 0.05 (shell +0.1), 0.1 (opening printed 0.2 small) and 0.13 (the
                     # +-0.3% print scale over the 88 mm the ports span), leaving ~0.2 for a port soldered a
                     # little off centre or leaning; 0.3 left nothing for that
PORT_SNUG = 4.0      # the sleeve below that widens to PORT_CLR_LOW, so the lid drops on over ports that were
PORT_CLR_LOW = 1.0   # soldered slightly off or leaning, and guides them straight
SLEEVE_WALL = 1.4    # sleeve round each port, from the deck down to SLEEVE_Z0 above the board: clear of the
SLEEVE_Z0 = 2.0      # chips beside the ports (1.45 mm tall at most). PORT_CLR + SLEEVE_WALL stays 1.9, so the
                     # sleeve's outside is where it was when PORT_CLR was 0.3
# The board is screwed down only at its four corners, so a key pushed into a port mid-board (USB 2.0 allows
# up to 35 N) bends it: ~2 mm at 15 N for 1.6 mm FR4 over the 133 mm between the screws. The port row is held
# from both sides: ribs in the base under it, and pads under each sleeve down onto the board.
RIB_W = 1.6          # base ribs, wall to wall, under the board either side of the USB-A pin row
RIB_BACK = 0.77      # rib centre behind the shell's back face: 1.0 mm clear of the pin 1/4 pads (2 mm square)
RIB_FRONT = 1.68     # rib centre past the shell's front face: 1.0 mm clear of the shell-peg pads (3 mm round)
RIB_GAP = 0.15       # rib top to the board's underside (SLA +-0.2: a tall rib lifts the board <= 0.05)
PAD_GAP = 0.15       # sleeve pads stop this far above the board's top
PAD_FRONT = 2.68     # pad in front of each port, the sleeve's full width, to this far past the shell (the key
                     # switches start 4.9 mm past it)
PAD_BACK = 2.77      # pads behind each port, to this far behind the shell, only PAD_BACK_IN or more either
PAD_BACK_IN = 4.6    # side of its centre: a chip (+-1.45) and the port's VBUS test point (pad to -3.9) sit between
EXTRA_FEET_X = (26.0, 70.0, 114.0)   # optional stick-on feet under the port row (base unchanged): they carry
                                     # a key pushed in straight to the desk
USBC_CLR = 0.25     # back-wall opening round the USB-C receptacle shell, per side
PLUG_C = (12.35, 6.5)  # largest USB Type-C plug overmold, W x H (USB Type-C spec; GCT USB4105: 6.5 max)
PLUG_C_GAP = 1.85    # GCT USB4105 drawing: a mated plug's overmold stays >= 1.85 mm in front of the receptacle
PLUG_C_MARGIN = 0.35  # so the case face round the opening sits 1.5 mm in front of the receptacle face
PLUG_C_POCKET_R = 1.2  # pocket corner radius: small enough that a square-cornered 12.35 x 6.5 overmold clears it
PIPE_D = 3.0         # light pipe insert
PIPE_HEAD_D, PIPE_HEAD_T = 4.0, 0.8
PIPE_FIT = 0.4       # diametral clearance in the lid for the insert: JLC3DP's stated SLA/WJP
                     # tolerance is +-0.2 mm per dimension, so a bore this loose still clears
                     # the insert in the worst case (bore -0.2, insert +0.2) instead of the lens
                     # possibly printing oversized for its own hole. Drop-in + superglue, no reaming.
TUBE_D = 5.6         # tube around each pipe (stops light leaking to the neighbours)
LED_TOP = 1.1        # 0603 LED height in KiCad's 3D model (real parts are 0.55-0.8 mm)
PIPE_BOTTOM = 1.5    # pipe end above the board: 0.4 mm over the model, ~0.8 mm over a real LED
FUNNEL_Z0 = 0.25     # light funnel (the tube round each pipe) ends this far above the board
PIPE_DOME_EXTRA = 2.0  # a pipe shorter than JLC3DP's 10 mm SLA minimum grows by this much, as a dome
                       # above the lid (Float's key pipes; every other one is 12 mm and sits flush)
KEY_LABEL_CAP = 2.4  # key names, centred under each LED window
INSERT_D, INSERT_DEPTH = 4.0, 5.0      # M3 heat-set insert pilot hole (short M3 insert, <= 4.5 mm long)
PILLAR_D = 7.0
SCREW_CLR, CSK_D = 3.4, 6.9    # M3 countersunk (ISO 10642, head <= 6.72 mm) from below, flush with the bottom
SCREW_LEN = 10.0               # M3 x 10 ISO 10642 (the length includes the head)
FOOT_D, FOOT_H = 7.9, 2.2      # 3M Bumpon SJ5302 dome, stuck straight over each screw head: no other recesses
INLAY = 0.6          # lettering depth
INSERT_SKIN = 1.0    # solid material left above a heat-set insert pocket

# the style's overrides (upper-case keys are parameters)
globals().update({k: v for k, v in STYLE.items() if k.isupper()})
BASE_Z0 = -BT - STANDOFF - FLOOR           # bottom of the case
COL = {p: NAMED[STYLE[p]] if STYLE[p] else None for p in ('case', 'inlay', 'liner', 'pcb')}


def V(x, y, z=0.0):
    return Vector(x, -y, z)


# ---------------------------------------------------------------------------
# 2D helpers (board coordinates in, physical solids out)
# ---------------------------------------------------------------------------
def rrect_wire(x0, y0, x1, y1, r, z=0.0):
    """Rounded rectangle in the XY plane at height z (board coordinates)."""
    r = min(r, (x1 - x0) / 2 - 1e-3, (y1 - y0) / 2 - 1e-3)
    if r <= 0.01:
        pts = [V(x0, y0, z), V(x1, y0, z), V(x1, y1, z), V(x0, y1, z), V(x0, y0, z)]
        return Part.makePolygon(pts)
    e = []
    c = [(x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)]
    # walk clockwise in board coordinates (= counter-clockwise physically)
    segs = []
    for i, (cx, cy, a0) in enumerate(c):
        a = math.radians(a0)
        b = math.radians(a0 + 90)
        p0 = (cx + r * math.cos(a), cy + r * math.sin(a))
        pm = (cx + r * math.cos((a + b) / 2), cy + r * math.sin((a + b) / 2))
        p1 = (cx + r * math.cos(b), cy + r * math.sin(b))
        segs.append((p0, pm, p1))
    for i, (p0, pm, p1) in enumerate(segs):
        e.append(Part.Arc(V(*p0, z), V(*pm, z), V(*p1, z)).toShape())
        q0 = segs[(i + 1) % 4][0]
        e.append(Part.makeLine(V(*p1, z), V(*q0, z)))
    return Part.Wire(Part.__sortEdges__(e))


def prism(x0, y0, x1, y1, r, z0, z1):
    f = Part.Face(rrect_wire(x0, y0, x1, y1, r, z0))
    return f.extrude(Vector(0, 0, z1 - z0))


def cyl(x, y, d, z0, z1):
    return Part.makeCylinder(d / 2, z1 - z0, V(x, y, z0), Vector(0, 0, 1))


def fillet_polygon(pts, radii):
    """Closed 2D polygon (u, v) with a fillet radius per vertex -> list of (kind, data) segments
    in the same plane: ('line', p, q) or ('arc', p, mid, q)."""
    n = len(pts)
    tp = []
    for i in range(n):
        p, a, b = pts[i], pts[i - 1], pts[(i + 1) % n]
        r = radii[i]
        if r <= 0:
            tp.append((p, None, p))
            continue
        u1 = (a[0] - p[0], a[1] - p[1]); l1 = math.hypot(*u1); u1 = (u1[0] / l1, u1[1] / l1)
        u2 = (b[0] - p[0], b[1] - p[1]); l2 = math.hypot(*u2); u2 = (u2[0] / l2, u2[1] / l2)
        cosang = max(-1.0, min(1.0, u1[0] * u2[0] + u1[1] * u2[1]))
        ang = math.acos(cosang)
        d = r / math.tan(ang / 2)
        s = r / math.sin(ang / 2)
        q1 = (p[0] + u1[0] * d, p[1] + u1[1] * d)
        q2 = (p[0] + u2[0] * d, p[1] + u2[1] * d)
        bis = (u1[0] + u2[0], u1[1] + u2[1]); lb = math.hypot(*bis); bis = (bis[0] / lb, bis[1] / lb)
        c = (p[0] + bis[0] * s, p[1] + bis[1] * s)
        mid = (c[0] - bis[0] * r, c[1] - bis[1] * r)
        tp.append((q1, mid, q2))
    segs = []
    for i in range(n):
        q1, mid, q2 = tp[i]
        if mid is not None:
            segs.append(('arc', q1, mid, q2))
        nq1 = tp[(i + 1) % n][0]
        if math.hypot(nq1[0] - q2[0], nq1[1] - q2[1]) > 1e-6:
            segs.append(('line', q2, nq1))
    return segs


def side_profile_solid(pts, radii, x0, x1):
    """A (y, z) profile in board coordinates, filleted, extruded along x from x0 to x1."""
    edges = []
    to3 = lambda p: V(x0, p[0], p[1])
    for s in fillet_polygon(pts, radii):
        if s[0] == 'line':
            edges.append(Part.makeLine(to3(s[1]), to3(s[2])))
        else:
            edges.append(Part.Arc(to3(s[1]), to3(s[2]), to3(s[3])).toShape())
    f = Part.Face(Part.Wire(Part.__sortEdges__(edges)))
    return f.extrude(Vector(x1 - x0, 0, 0))


def end_profile_wire(pts, radii, y):
    """An (x, z) profile, filleted, as a closed wire in the plane at board y."""
    edges = []
    to3 = lambda p: V(p[0], y, p[1])
    for s in fillet_polygon(pts, radii):
        if s[0] == 'line':
            edges.append(Part.makeLine(to3(s[1]), to3(s[2])))
        else:
            edges.append(Part.Arc(to3(s[1]), to3(s[2]), to3(s[3])).toShape())
    return Part.Wire(Part.__sortEdges__(edges))


def end_profile_solid(pts, radii, y0, y1):
    """An (x, z) profile, filleted, extruded along y (board) from y0 to y1."""
    return Part.Face(end_profile_wire(pts, radii, y0)).extrude(Vector(0, -(y1 - y0), 0))


def loft_pocket(x0, y0, x1, y1, r, z_top, depth, flare):
    """A pocket with chamfered top edges: rounded rect at z_top - depth growing by `flare` at z_top."""
    w0 = rrect_wire(x0, y0, x1, y1, r, z_top - depth)
    w1 = rrect_wire(x0 - flare, y0 - flare, x1 + flare, y1 + flare, r + flare, z_top + 0.01)
    return Part.makeLoft([w0, w1], True)


RIM_CHAMFER = 0.6    # 45-degree chamfer round the key well's top edge, at the back and both ends only: each key
                     # LED's lens bore is 0.65 mm in front of the well, and a chamfer on the front edge too left
                     # 0.05 mm of lid between them at the top (JLC3DP's file review flagged it, 2026-12-06)


def rim_chamfer(x0, y0, x1, y1, r, z_top):
    """The key well's rim chamfer: RIM_CHAMFER wider at z_top on every side but the front (y1), fading to
    nothing round the front corners."""
    c = RIM_CHAMFER
    w0 = rrect_wire(x0, y0, x1, y1, r, z_top - c)
    w1 = rrect_wire(x0 - c, y0 - c, x1 + c, y1, r + c, z_top + 0.01)
    return Part.makeLoft([w0, w1], True)


def cone_pocket(x, y, d, z_top, depth, flare):
    c0 = Part.Wire(Part.makeCircle(d / 2, V(x, y, z_top - depth)))
    c1 = Part.Wire(Part.makeCircle(d / 2 + flare, V(x, y, z_top + 0.01)))
    return Part.makeLoft([c0, c1], True)


# ---------------------------------------------------------------------------
# lettering
# ---------------------------------------------------------------------------
def text_solid(s, x, y, z_top, cap_h, depth=INLAY, align='centre', font=FONT, max_w=None):
    """Text whose capitals are cap_h tall, left/centre/right aligned at x, vertically centred on
    y (board coordinates), as a solid from z_top - depth to z_top."""
    probe = Part.makeWireString('H', font, 10.0, 0)
    hb = Part.Compound([w for ch in probe for w in ch]).BoundBox
    size = 10.0 * cap_h / hb.YLength
    chars = Part.makeWireString(s, font, size, 0)
    faces = []
    for ch in chars:
        if ch:
            faces.append(Part.makeFace(ch, 'Part::FaceMakerBullseye'))
    comp = Part.Compound(faces)
    bb = comp.BoundBox
    if max_w and bb.XLength > max_w:
        k = max_w / bb.XLength
        comp = comp.scaled(k)
        cap_h *= k
        bb = comp.BoundBox
    dx = {'centre': -bb.XMin - bb.XLength / 2, 'left': -bb.XMin, 'right': -bb.XMax}[align]
    # vertical: centre the capital height (baseline at 0 in makeWireString)
    comp.translate(Vector(x + dx, -y - cap_h / 2, z_top - depth))
    solids = [f.extrude(Vector(0, 0, depth)) for f in comp.Faces]
    return Part.Compound(solids)


def outline_solid(x0, y0, x1, y1, z_top, border=0.5):
    box = prism(x0, y0, x1, y1, 0.8, z_top - INLAY, z_top)
    return box.cut(prism(x0 + border, y0 + border, x1 - border, y1 - border, 0.3, z_top - INLAY - 1, z_top + 1))


def hatch_solid(x0, y0, x1, y1, z_top, pitch=1.6, line=0.5, border=0.5):
    """The NO PORT slot: an outline and 45 degree hatching, as inlay solids."""
    box = prism(x0, y0, x1, y1, 0.6, z_top - INLAY, z_top)
    inner = prism(x0 + border, y0 + border, x1 - border, y1 - border, 0.2, z_top - INLAY - 1, z_top + 1)
    out = box.cut(inner)
    bars = []
    span = (x1 - x0) + (y1 - y0)
    k = 0
    while k * pitch < span:
        c = x0 - (y1 - y0) + k * pitch
        b = Part.makeBox(line, 40, INLAY, V(0, 0, z_top - INLAY))
        b.translate(Vector(-line / 2, -20, 0))
        b.rotate(Vector(0, 0, 0), Vector(0, 0, 1), 45)
        b.translate(Vector(c + (y1 - y0) / 2 + (y0 + y1) / 2 * 0, -(y0 + y1) / 2, 0))
        bars.append(b)
        k += 1
    hatch = Part.Compound(bars).common(prism(x0 + border, y0 + border, x1 - border, y1 - border, 0.2,
                                              z_top - INLAY, z_top))
    return out.fuse(hatch)


# ---------------------------------------------------------------------------
# the parts
# ---------------------------------------------------------------------------
KEYS = M['keys']
KEY_Y = KEYS[0]['y']
STEP_Y = sum((p['y0'] + p['y1']) / 2 for p in M['ports']) / len(M['ports']) + TOKEN_HALF
FRONT_R = 4.5        # the front top edge: a soft bevel under the fingers
TOP_R = 1.8
LEDS_ALL = [(l, FRAME_Z) for l in M['key_leds']] + [(l, DECK_Z) for l in M['status_leds']]


def key_label_y(led):
    """Key names sit centred under their LED window."""
    return led['y'] + PIPE_HEAD_D / 2 + 0.9 + KEY_LABEL_CAP / 2


# the front grows past the board until the key names sit on flat surface, clear of the round-over
_flat_to = max(key_label_y(l) + KEY_LABEL_CAP / 2 + 0.6 for l in M['key_leds'])
FRONT_EXT = max(0.0, _flat_to + FRONT_R - (BH + GAP + WALL))
X0, X1 = -GAP - WALL, BW + GAP + WALL          # outside of the case
Y0, Y1 = -GAP - WALL, BH + GAP + WALL + FRONT_EXT
IX0, IY0, IX1, IY1 = -GAP, -GAP, BW + GAP, BH + GAP + FRONT_EXT     # inside of the walls
WELL = (min(k['x'] for k in KEYS) - CAP / 2 - WELL_CLR, KEY_Y - CAP / 2 - WELL_CLR + 0.25,
        max(k['x'] for k in KEYS) + CAP / 2 + WELL_CLR, KEY_Y + CAP / 2 + WELL_CLR)
FLAT = abs(FRAME_Z - DECK_Z) < 0.05


def top_z(y):
    """Height of the lid's top surface at board y."""
    return DECK_Z if y < STEP_Y else FRAME_Z


def outer_shell(z_bottom):
    """The lid's outside: back deck at DECK_Z, key area at FRAME_Z (higher, lower or level), every
    top edge rounded."""
    plan = prism(X0, Y0, X1, Y1, PLAN_R, z_bottom - 1, max(FRAME_Z, DECK_Z) + 1)
    if FLAT:
        side = side_profile_solid([(Y0, z_bottom), (Y0, DECK_Z), (Y1, DECK_Z), (Y1, z_bottom)],
                                  [0, TOP_R, FRONT_R, 0], X0 - 1, X1 + 1)
        ends = end_profile_solid([(X0, z_bottom), (X0, DECK_Z), (X1, DECK_Z), (X1, z_bottom)],
                                 [0, TOP_R, TOP_R, 0], Y0 - 1, Y1 + 1)
        return plan.common(side).common(ends)
    up = FRAME_Z > DECK_Z
    r_a, r_b = (0.8, 1.0) if up else (TOP_R, 1.0)      # (STEP_Y, DECK_Z) then (STEP_Y, FRAME_Z)
    side = side_profile_solid(
        [(Y0, z_bottom), (Y0, DECK_Z), (STEP_Y, DECK_Z), (STEP_Y, FRAME_Z), (Y1, FRAME_Z), (Y1, z_bottom)],
        [0, TOP_R, r_a, r_b, FRONT_R, 0], X0 - 1, X1 + 1)
    ends_back = end_profile_solid(
        [(X0, z_bottom), (X0, DECK_Z), (X1, DECK_Z), (X1, z_bottom)], [0, TOP_R, TOP_R, 0], Y0 - 1, STEP_Y + 0.5)
    ends_front = end_profile_solid(
        [(X0, z_bottom), (X0, FRAME_Z), (X1, FRAME_Z), (X1, z_bottom)], [0, TOP_R, TOP_R, 0], STEP_Y - 0.5, Y1 + 1)
    return plan.common(side).common(ends_back.fuse(ends_front))


def funnels(shell):
    """Opaque light funnels: a tube round each light pipe from the lid's top down to FUNNEL_Z0 above
    the board, so no LED lights a neighbour's window.  Returns (tubes, liners): the liners are the
    part of each tube a light-coloured case prints in black (multi-material)."""
    tubes, liners = [], []
    for led, top in LEDS_ALL:
        x, y = led['x'], led['y']
        t = cyl(x, y, TUBE_D, FUNNEL_Z0, top - 0.5).common(shell)
        tubes.append(t)
        bore = cyl(x, y, PIPE_D + PIPE_FIT, FUNNEL_Z0 - 1, top + 1).fuse(
            cyl(x, y, PIPE_HEAD_D + PIPE_FIT, top - PIPE_HEAD_T, top + 1))
        liners.append(cyl(x, y, TUBE_D, FUNNEL_Z0, top - 0.6).cut(bore))
    return tubes, liners


def insert_depth(hy):
    return min(INSERT_DEPTH, top_z(hy) - INSERT_SKIN)


def port_rect(p, clr):
    """The receptacle's shell grown by clr per side, centred on port p."""
    cx, cy = (p['x0'] + p['x1']) / 2, (p['y0'] + p['y1']) / 2
    w, d = PORT_SHELL[0] / 2 + clr, PORT_SHELL[1] / 2 + clr
    return cx - w, cy - d, cx + w, cy + d


def sleeve_pads(p):
    """Spots under port p's sleeve where the board's top is bare: the sleeve's full width in front of the
    shell, and its two back corners. Each starts inside the bore, which is cut out of it afterwards."""
    x0, _, x1, _ = port_rect(p, PORT_CLR + SLEEVE_WALL)
    cx = (p['x0'] + p['x1']) / 2
    return [(x0, p['y1'] + 0.5, x1, p['y1'] + PAD_FRONT),
            (x0, p['y0'] - PAD_BACK, cx - PAD_BACK_IN, p['y0'] - 0.5),
            (cx + PAD_BACK_IN, p['y0'] - PAD_BACK, x1, p['y0'] - 0.5)]


def rib_lines():
    """Board y of the base ribs' centre lines."""
    y0 = min(p['y0'] for p in M['ports'])
    y1 = max(p['y1'] for p in M['ports'])
    return y0 - RIB_BACK, y1 + RIB_FRONT


def port_bore(p):
    z_snug = DECK_Z - PORT_SNUG
    top = prism(*port_rect(p, PORT_CLR), 0.6, z_snug, DECK_Z + 1)
    low = Part.makeLoft([rrect_wire(*port_rect(p, PORT_CLR_LOW), 1.1, SPLIT_Z - 1),
                         rrect_wire(*port_rect(p, PORT_CLR_LOW), 1.1, SLEEVE_Z0)], True)
    mid = Part.makeLoft([rrect_wire(*port_rect(p, PORT_CLR_LOW), 1.1, SLEEVE_Z0),
                         rrect_wire(*port_rect(p, PORT_CLR), 0.6, z_snug)], True)
    return top.fuse(mid).fuse(low)


def lid():
    shell = outer_shell(SPLIT_Z)
    # hollow it: walls WALL thick, top TOP thick
    low = min(DECK_Z, FRAME_Z) - TOP
    cav = prism(IX0, IY0, IX1, IY1, PLAN_R - WALL, SPLIT_Z - 1, low)
    if not FLAT and FRAME_Z > DECK_Z:
        cav = cav.fuse(prism(IX0, STEP_Y + TOP, IX1, IY1, PLAN_R - WALL, low - 0.5, FRAME_Z - TOP))
    elif not FLAT:
        cav = cav.fuse(prism(IX0, IY0, IX1, STEP_Y - TOP, PLAN_R - WALL, low - 0.5, DECK_Z - TOP))
    cav = cav.removeSplitter()
    body = shell.cut(cav)

    # solid features first: light funnels and the pillars over the mounting holes
    tubes, _ = funnels(shell)
    for t in tubes:
        body = body.fuse(t)
    for hx, hy in M['holes']['at']:
        body = body.fuse(cyl(hx, hy, PILLAR_D, 0.0, top_z(hy) - TOP + 0.5).common(shell))

    # a sleeve round each USB-A receptacle, so pushing a key in or out does not rock the port, with pads
    # under it down to the board so pulling a key out cannot lift the board (the bore is cut out of them below)
    for p in M['ports']:
        x0, y0, x1, y1 = port_rect(p, PORT_CLR + SLEEVE_WALL)
        body = body.fuse(prism(x0, y0, x1, y1, 1.6, SLEEVE_Z0, DECK_Z - 0.5))
        for q in sleeve_pads(p):
            body = body.fuse(prism(*q, 0.3, PAD_GAP, SLEEVE_Z0 + 0.5))

    # then every opening, so nothing added above can intrude into one
    wx0, wy0, wx1, wy1 = WELL
    if WELL_STYLE == 'well':
        # key well + plate: fill the well region, cut the well down to the plate, then the switch
        # holes through the plate
        block = prism(wx0 - 1.6, wy0 - 1.3, wx1 + 1.6, wy1 + 1.6, WELL_R + 1.6,
                      PLATE_TOP - PLATE_T, FRAME_Z - 0.2).common(shell)
        body = body.fuse(block)
        body = body.cut(loft_pocket(wx0, wy0, wx1, wy1, WELL_R, FRAME_Z, FRAME_Z - PLATE_TOP, 0.0))
        body = body.cut(rim_chamfer(wx0, wy0, wx1, wy1, WELL_R, FRAME_Z))
        hole_z0, hole_z1 = PLATE_TOP - PLATE_T - 1, PLATE_TOP + 0.5
    else:
        # float: the lid's top is the plate; each switch's flange sits on it
        hole_z0, hole_z1 = FRAME_Z - TOP - 1, FRAME_Z + 1
    for k in KEYS:
        body = body.cut(prism(k['x'] - SW_HOLE / 2, k['y'] - SW_HOLE / 2, k['x'] + SW_HOLE / 2,
                              k['y'] + SW_HOLE / 2, 0.5, hole_z0, hole_z1))
        if WELL_STYLE == 'float':
            body = body.cut(loft_pocket(k['x'] - SW_HOLE / 2, k['y'] - SW_HOLE / 2, k['x'] + SW_HOLE / 2,
                                        k['y'] + SW_HOLE / 2, 0.5, FRAME_Z, 0.4, 0.4))

    # USB-A openings: snug round the receptacle's shell at the top, wider further down, through the
    # sleeve, so the lid can be lowered over the soldered receptacles; small chamfer on top
    for p in M['ports']:
        body = body.cut(port_bore(p))
        ox0, oy0, ox1, oy1 = port_rect(p, PORT_CLR)
        body = body.cut(loft_pocket(ox0, oy0, ox1, oy1, 0.6, DECK_Z, 0.3, 0.3))

    # the bore for each light pipe and a counterbore for its head
    for led, top in LEDS_ALL:
        x, y = led['x'], led['y']
        body = body.cut(cyl(x, y, PIPE_D + PIPE_FIT, FUNNEL_Z0 - 1, top + 1))
        body = body.cut(cyl(x, y, PIPE_HEAD_D + PIPE_FIT, top - PIPE_HEAD_T, top + 1))

    # heat-set insert pockets
    for hx, hy in M['holes']['at']:
        body = body.cut(cyl(hx, hy, INSERT_D, -1, insert_depth(hy)))

    # USB-C: an opening that hugs the receptacle shell (USBC_CLR a side), in a shallow pocket the size of the
    # largest plug overmold that brings the case face to PLUG_C_GAP - PLUG_C_MARGIN in front of the
    # receptacle, so every plug seats fully
    body = body.cut(usbc_cut())
    return body.removeSplitter() if hasattr(body, 'removeSplitter') else body


def usbc_rect(cx, cz, w, h):
    return [(cx - w / 2, cz - h / 2), (cx - w / 2, cz + h / 2), (cx + w / 2, cz + h / 2), (cx + w / 2, cz - h / 2)]


def usbc_cut():
    u = M['usb_c']
    zc, face = u['z_centre'], u.get('face_y', 0.0)
    ow, oh = u['width'] + 2 * USBC_CLR, u['height'] + 2 * USBC_CLR
    floor = face - (PLUG_C_GAP - PLUG_C_MARGIN)              # case face round the opening (board y)
    pw, ph = PLUG_C[0] + 1.2, PLUG_C[1] + 1.2
    hole = end_profile_solid(usbc_rect(u['x'], zc, ow, oh), [oh / 2 - 0.02] * 4, Y0 - 1, -GAP + 0.6)
    pocket = end_profile_solid(usbc_rect(u['x'], zc, pw, ph), [PLUG_C_POCKET_R] * 4, Y0 - 1, floor)
    # 0.3 mm 45-degree lead-in round the opening at the pocket floor
    c = 0.3
    w_out = end_profile_wire(usbc_rect(u['x'], zc, ow + 2 * c, oh + 2 * c), [oh / 2 + c - 0.02] * 4, floor - 0.01)
    w_in = end_profile_wire(usbc_rect(u['x'], zc, ow, oh), [oh / 2 - 0.02] * 4, floor + c)
    lead = Part.makeLoft([w_out, w_in], True)
    return hole.fuse(pocket).fuse(lead).removeSplitter()


def liners():
    return Part.Compound(funnels(outer_shell(SPLIT_Z))[1])


def base():
    zb = BASE_Z0
    outer = prism(X0, Y0, X1, Y1, PLAN_R, zb, SPLIT_Z)
    try:
        bottom_edges = [e for e in outer.Edges if abs(e.BoundBox.ZMax - zb) < 1e-6 and abs(e.BoundBox.ZMin - zb) < 1e-6]
        outer = outer.makeFillet(1.2, bottom_edges)
    except Exception as ex:          # keep going with a sharp bottom edge
        print('base fillet skipped:', ex)
    body = outer.cut(prism(IX0, IY0, IX1, IY1, PLAN_R - WALL, zb + FLOOR, SPLIT_Z + 1))
    # locating lip inside the lid's walls
    lip = prism(IX0 + 0.15, IY0 + 0.15, IX1 - 0.15, IY1 - 0.15, PLAN_R - WALL - 0.15,
                SPLIT_Z - 0.01, SPLIT_Z + 1.4)
    lip = lip.cut(prism(IX0 + 1.35, IY0 + 1.35, IX1 - 1.35, IY1 - 1.35, PLAN_R - WALL - 1.35, SPLIT_Z - 1, SPLIT_Z + 2))
    u = M['usb_c']
    lip = lip.cut(prism(u['x'] - 7.5, -5, u['x'] + 7.5, 9, 0.5, SPLIT_Z - 1, SPLIT_Z + 2))
    body = body.fuse(lip)
    # ribs under the board either side of the USB-A pin row (see RIB_W)
    # (into the walls below the parting line, as narrow as the lip above it, clear of the lid's walls)
    for yc in rib_lines():
        body = body.fuse(prism(IX0 - 0.01, yc - RIB_W / 2, IX1 + 0.01, yc + RIB_W / 2, 0.0,
                               zb + FLOOR - 0.01, SPLIT_Z))
        body = body.fuse(prism(IX0 + 0.15, yc - RIB_W / 2, IX1 - 0.15, yc + RIB_W / 2, 0.0,
                               SPLIT_Z - 0.01, -BT - RIB_GAP))
    for hx, hy in M['holes']['at']:
        body = body.fuse(cyl(hx, hy, PILLAR_D, zb + FLOOR - 0.01, -BT))
        body = body.cut(cyl(hx, hy, SCREW_CLR, zb - 1, 1))
        # 90 degree countersink, head flush with the bottom so the foot sits flat over it
        h = CSK_D / 2 - SCREW_CLR / 2 + 0.3
        body = body.cut(Part.makeCone(CSK_D / 2 + 0.3, SCREW_CLR / 2, h, V(hx, hy, zb - 0.3), Vector(0, 0, 1)))
    return body.removeSplitter()


def feet():
    """One foot over each screw head (the mounting holes sit near the corners)."""
    return [tuple(h) for h in M['holes']['at']]


def foot_solids():
    """The stick-on dome feet (bought parts), for the assembly views."""
    r = FOOT_D / 2
    R = (r * r + FOOT_H * FOOT_H) / (2 * FOOT_H)
    out = []
    for fx, fy in feet():
        dome = Part.makeSphere(R, V(fx, fy, BASE_Z0 - FOOT_H + R))
        out.append(dome.common(cyl(fx, fy, FOOT_D + 1, BASE_Z0 - FOOT_H - 1, BASE_Z0)))
    return Part.Compound(out)


def lenses():
    out = []
    for led, top in LEDS_ALL:
        x, y = led['x'], led['y']
        extra = PIPE_DOME_EXTRA if top - PIPE_BOTTOM < 10.0 else 0.0  # only pipes under 10 mm; see PIPE_DOME_EXTRA
        s = cyl(x, y, PIPE_D, PIPE_BOTTOM, top - PIPE_HEAD_T + 0.01).fuse(
            cyl(x, y, PIPE_HEAD_D, top - PIPE_HEAD_T, top + extra))
        out.append((led['name'], led['colour'], s.removeSplitter(), top - PIPE_BOTTOM + extra))
    return out


# ---------------------------------------------------------------------------
# keycaps: MX-stem caps with an inlaid legend, three profiles
# ---------------------------------------------------------------------------
MX_STEM_TOP = 15.5     # slider top above the board at rest (KiCad's Cherry MX model, measured)
MX_CROSS_H = 3.6       # the cross above the slider shoulder; a keycap's stem seats on the shoulder
TRAVEL = 4.0
STEM_D = 5.5           # the MX standard. It leaves 0.67 mm of resin past each end of the cross socket, under the
                       # 1.0 JLC3DP asks for in full-colour resin, but the stem goes down into the switch's top
                       # housing when the key is pressed: in KiCad's MX model that opening is 6.4 mm wide, so 5.5
                       # clears it by 0.45 a side, 6.2 by 0.10 and 6.4 jams after 0.62 mm (2026-12-07)
STEM_INSET = 1.0       # stem bottom above the skirt bottom
CROSS_L, CROSS_W = 4.15, 1.35     # socket for the MX cross (4.0 x 1.17/1.31): printed-resin fit
SOCKET_DEPTH = 4.0
CAP_WALL = 1.3
CAP_TOP_T = 1.4
LEGEND_DEPTH = 0.5
LEGEND_CAP = 3.0
LEGENDS = {'CO1': 'CO1', 'CO2': 'CO2', 'CO3': 'CO3', 'SO': 'SO', 'Domain': 'DOM', 'OFF': 'OFF'}
PROFILES = {
    # base, top (w x d), top shifted toward the back by dy, height at the dish rim, dish, radii
    'sculpt': dict(base=18.0, top_w=12.6, top_d=14.2, top_dy=-0.4, h=8.4, dish='cyl', sag=0.9, r0=1.0, r1=2.2),
    'dsa': dict(base=18.0, top_w=12.7, top_d=12.7, top_dy=0.0, h=7.6, dish='sph', sag=0.8, r0=1.0, r1=2.0),
    'xda': dict(base=18.0, top_w=15.0, top_d=15.0, top_dy=0.0, h=9.0, dish='sph', sag=0.7, r0=1.2, r1=2.6),
}
CAP_PROFILE = STYLE.get('CAP_PROFILE', 'sculpt')
CAP_SKIRT_Z = MX_STEM_TOP - MX_CROSS_H - STEM_INSET      # skirt bottom above the board at rest
CAP_H = PROFILES[CAP_PROFILE]['h']


def keycap(k, profile=None):
    """(body, legend) for key k in place at rest (board coordinates)."""
    P = PROFILES[profile or CAP_PROFILE]
    x, y, z0 = k['x'], k['y'], CAP_SKIRT_Z
    half = P['base'] / 2
    tw, td, dy, s = P['top_w'] / 2, P['top_d'] / 2, P['top_dy'], P['sag']
    zt = z0 + P['h']
    outer = Part.makeLoft([rrect_wire(x - half, y - half, x + half, y + half, P['r0'], z0),
                           rrect_wire(x - tw, y + dy - td, x + tw, y + dy + td, P['r1'], zt)], True)
    if P['dish'] == 'cyl':          # cylinder along y: the dish curves left-right
        R = (tw * tw + s * s) / (2 * s)
        dish = Part.makeCylinder(R, 2 * td + 6, V(x, y + dy - td - 3, zt - s + R), Vector(0, -1, 0))
    else:                           # sphere: the corners of the top stay flat
        R = (tw * tw + s * s) / (2 * s)
        dish = Part.makeSphere(R, V(x, y + dy, zt - s + R))
        dish.rotate(V(x, y + dy, zt - s + R), Vector(1, 0, 0), 90)    # seam away from the dish
    outer = outer.cut(dish)
    # legend: the text, LEGEND_DEPTH deep under the dish surface: the region between the dish and the
    # dish moved down that far, inside the letters, so it follows the dish's curve
    itw, itd = tw - 0.8, td - 0.8
    txt = text_solid(LEGENDS.get(k['name'], k['name']), x, y + dy, zt + 1.0, LEGEND_CAP, depth=3.0 + s,
                     max_w=2 * itw - 1.0)
    legend = txt.common(dish.translated(Vector(0, 0, -LEGEND_DEPTH))).cut(dish)
    outer = outer.cut(legend)
    iw = half - CAP_WALL
    zi = zt - s - CAP_TOP_T
    inner = Part.makeLoft([rrect_wire(x - iw, y - iw, x + iw, y + iw, max(0.3, P['r0'] - 0.6), z0 - 0.01),
                           rrect_wire(x - itw, y + dy - itd, x + itw, y + dy + itd, max(0.3, P['r1'] - 0.8), zi)],
                          True)
    body = outer.cut(inner)
    sb = z0 + STEM_INSET
    stem = cyl(x, y, STEM_D, sb, zi + 0.05)
    stem = stem.cut(prism(x - CROSS_L / 2, y - CROSS_W / 2, x + CROSS_L / 2, y + CROSS_W / 2, 0, sb - 1, sb + SOCKET_DEPTH))
    stem = stem.cut(prism(x - CROSS_W / 2, y - CROSS_L / 2, x + CROSS_W / 2, y + CROSS_L / 2, 0, sb - 1, sb + SOCKET_DEPTH))
    body = body.fuse(stem)
    try:
        body = body.removeSplitter()
    except Exception:
        pass
    if not body.isValid():
        body.fix(1e-4, 1e-4, 1e-4)
    return body, legend


def keycap_set(pressed=False):
    out = []
    dz = -TRAVEL if pressed else 0.0
    for k in KEYS:
        b, l = keycap(k)
        if dz:
            b.translate(Vector(0, 0, dz))
            l.translate(Vector(0, 0, dz))
        out.append((k['name'], b, l))
    return out


def lettering():
    """Everything the board's silkscreen says that is still visible with the case closed."""
    items = []
    t = lambda *a, **k: items.append(text_solid(*a, **k))
    # key names, centred under each LED window
    for led in M['key_leds']:
        t(led['name'].upper(), led['x'], key_label_y(led), FRAME_Z, KEY_LABEL_CAP, max_w=17.0)
    # port names behind each port
    for p in M['ports']:
        t(p['name'].upper(), p['x'], p['y0'] - 3.4, DECK_Z, 2.4)
    # status LEDs
    for led in M['status_leds']:
        t(led['name'], led['x'], led['y'] - 3.4, DECK_Z, 1.6)
    # empty slot
    s = M.get('slot')
    if s:
        items.append(outline_solid(s['x0'], s['y0'], s['x1'], s['y1'], DECK_Z))
        t('NO PORT', (s['x0'] + s['x1']) / 2, (s['y0'] + s['y1']) / 2, DECK_Z, 2.0, max_w=s['x1'] - s['x0'] - 2.4)
    # name block, back left; the USB-C label right of the connector
    u = M['usb_c']
    nx = 9.0
    room = u['x'] - 8.0 - nx
    t('HSM KEY SELECTOR', nx, 7.6, DECK_Z, 3.4, align='left', max_w=room)
    t('5:1 USB 2.0 SWITCH  ·  NO FIRMWARE', nx + 0.1, 12.2, DECK_Z, 1.8, align='left', max_w=room)
    t('designed by Nate Singer in New York City', nx + 0.1, 16.2, DECK_Z, 2.0, align='left', font=FONT_REG,
      max_w=room)
    t('USB-C to HSM', u['x'] + 7.5, 4.2, DECK_Z, 2.0, align='left', max_w=max(10.0, BW - 6 - (u['x'] + 7.5)))
    return items


# ---------------------------------------------------------------------------
# export helpers
# ---------------------------------------------------------------------------
def lens_rgb(c):
    """Light pipes: the coloured ones tinted, white ones clear."""
    return NAMED['clear'] if c == 'white' else NAMED[c]


def mesh_of(shape, tol=0.05):
    pts, tris = shape.tessellate(tol)
    return [(p.x, p.y, p.z) for p in pts], tris


def write_wrl(path, parts):
    """VRML 2.0 for KiCad (1 unit = 2.54 mm), one Shape per (shape, rgb, transparency)."""
    with open(path, 'w') as f:
        f.write('#VRML V2.0 utf8\n')
        for shape, rgb, tr in parts:
            pts, tris = mesh_of(shape)
            f.write('Shape {\n appearance Appearance { material Material { diffuseColor %.3f %.3f %.3f '
                    'specularColor 0.1 0.1 0.1 shininess 0.2 transparency %.2f } }\n' % (rgb + (tr,)))
            f.write(' geometry IndexedFaceSet { creaseAngle 0.5 solid FALSE\n  coord Coordinate { point [\n')
            f.write(',\n'.join('%.4f %.4f %.4f' % (x / 2.54, y / 2.54, z / 2.54) for x, y, z in pts))
            f.write(']}\n  coordIndex [\n')
            f.write(',\n'.join('%d,%d,%d,-1' % t for t in tris))
            f.write(']\n }\n}\n')


def write_3mf(path, parts):
    """3MF with one object per part and a base material (colour) each."""
    import zipfile
    mats = []
    objs = []
    for i, (name, shape, rgb) in enumerate(parts):
        pts, tris = mesh_of(shape, 0.03)
        mats.append('<base name="%s" displaycolor="#%02X%02X%02X" />' % (
            name, int(rgb[0] * 255), int(rgb[1] * 255), int(rgb[2] * 255)))
        v = ''.join('<vertex x="%.4f" y="%.4f" z="%.4f"/>' % p for p in pts)
        t = ''.join('<triangle v1="%d" v2="%d" v3="%d"/>' % tr for tr in tris)
        objs.append('<object id="%d" name="%s" type="model" pid="1" pindex="%d"><mesh><vertices>%s</vertices>'
                    '<triangles>%s</triangles></mesh></object>' % (i + 2, name, i, v, t))
    items = ''.join('<item objectid="%d"/>' % (i + 2) for i in range(len(parts)))
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             '<resources><basematerials id="1">%s</basematerials>%s</resources><build>%s</build></model>'
             % (''.join(mats), ''.join(objs), items))
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml',
                   '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/content-types"><Default Extension="rels" ContentType="application/'
                   'vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" '
                   'ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr('_rels/.rels',
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" '
                   'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr('3D/3dmodel.model', model)


def write_svg(path, inlay):
    """Top view of the lettering (filled outlines), case coordinates in mm from the case's
    back-left corner, for pad or UV printing on the lid instead of inlays."""
    paths = []
    for sol in inlay.Solids:
        zt = sol.BoundBox.ZMax
        for f in sol.Faces:
            if f.BoundBox.ZMin < zt - 1e-3:
                continue
            d = ''
            for w in f.Wires:
                pts = w.discretize(Deflection=0.02)
                d += 'M' + ' L'.join('%.3f,%.3f' % (p.x - X0, -p.y - Y0) for p in pts) + ' Z '
            paths.append('<path d="%s"/>' % d)
    with open(path, 'w') as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" width="%.2fmm" height="%.2fmm" viewBox="0 0 %.2f %.2f">\n'
                % (X1 - X0, Y1 - Y0, X1 - X0, Y1 - Y0))
        f.write('<rect x="0" y="0" width="%.2f" height="%.2f" rx="%.1f" fill="none" stroke="#888" stroke-width="0.1"/>\n'
                % (X1 - X0, Y1 - Y0, PLAN_R))
        f.write('<g fill="#000" fill-rule="evenodd">\n%s\n</g></svg>\n' % '\n'.join(paths))


def write_keycap_svg(path, caps):
    """1:1 legend artwork, one 18 mm square per keycap (dish outline dashed), for vendors who
    dye-sublimate or UV-print legends onto blank keycaps."""
    P = PROFILES[CAP_PROFILE]
    cell = 24.0
    out = []
    for i, (name, body, legend) in enumerate(caps):
        k = KEYS[i]
        ox, oy = 3.0 + i * cell, 3.0
        out.append('<rect x="%.2f" y="%.2f" width="18" height="18" rx="1" fill="none" stroke="#999" stroke-width="0.1"/>'
                   % (ox, oy))
        out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="%.2f" fill="none" stroke="#999" '
                   'stroke-width="0.1" stroke-dasharray="0.6 0.4"/>' % (ox + 9 - P['top_w'] / 2, oy + 9 + P['top_dy']
                   - P['top_d'] / 2, P['top_w'], P['top_d'], P['r1']))
        cap_col, leg_col = STYLE['caps'].get(name, ('light', 'black'))
        rgb = NAMED[leg_col]
        # the legend's flat artwork: the same text, as planar faces
        txt = text_solid(LEGENDS.get(name, name), k['x'], k['y'] + P['top_dy'], 1.0, LEGEND_CAP, depth=1.0,
                         max_w=P['top_w'] - 2.6)
        d = ''
        for f in txt.Faces:
            if f.BoundBox.ZLength > 1e-6 or f.BoundBox.ZMax < 0.999:
                continue
            for w in f.Wires:
                pts = w.discretize(Deflection=0.02)
                d += 'M' + ' L'.join('%.3f,%.3f' % (p.x - k['x'] + 9 + ox, -p.y - k['y'] + 9 + oy) for p in pts) + ' Z '
        out.append('<path d="%s" fill="#%02X%02X%02X" fill-rule="evenodd"/>' % (d, *(int(c * 255) for c in rgb)))
        out.append('<text x="%.2f" y="%.2f" font-size="1.6" font-family="Arial" fill="#666">%s: %s cap, %s legend'
                   '</text>' % (ox, oy + 21.5, name, cap_col, leg_col))
    with open(path, 'w') as f:
        w = 6 + cell * len(caps)
        f.write('<svg xmlns="http://www.w3.org/2000/svg" width="%.1fmm" height="28mm" viewBox="0 0 %.1f 28">\n' % (w, w))
        f.write('\n'.join(out) + '\n</svg>\n')


def at_origin(shape, k):
    """A keycap moved so its skirt centre sits at the origin, for printing or ordering one cap."""
    s = shape.copy()
    s.translate(Vector(-k['x'], k['y'], -CAP_SKIRT_Z))
    return s


def main():
    os.makedirs(OUT, exist_ok=True)
    print('style', STYLE_NAME, '->', os.path.relpath(OUT, ROOT))
    print('lid ...')
    L = lid()
    print('lettering ...')
    inlay = Part.Compound([s for s in Part.Compound(lettering()).Solids])
    L = L.cut(inlay)
    print('base ...')
    Bs = base()
    print('lenses ...')
    lens = lenses()
    liner = liners() if COL['liner'] else None
    for name, shape in (('lid', L), ('base', Bs), ('inlay', inlay)):
        shape.exportStep(os.path.join(OUT, name + '.step'))
        shape.exportStl(os.path.join(OUT, name + '.stl'))
    foot_solids().exportStep(os.path.join(OUT, 'feet.step'))
    if liner:
        liner.exportStep(os.path.join(OUT, 'liner.step'))
        liner.exportStl(os.path.join(OUT, 'liner.stl'))
    parts = {'style': STYLE_NAME, 'title': STYLE['title'],
             'colours': {k: STYLE[k] for k in ('case', 'inlay', 'liner', 'pcb')},
             'rgb': {k: v for k, v in COL.items()},
             'lid': {'volume_cm3': round(L.Volume / 1000, 2)},
             'base': {'volume_cm3': round(Bs.Volume / 1000, 2)},
             'inlay': {'volume_cm3': round(inlay.Volume / 1000, 3)},
             'lenses': []}
    for name, colour, s, length in lens:
        fn = 'lens_%s' % name
        s.exportStep(os.path.join(OUT, fn + '.step'))
        s.exportStl(os.path.join(OUT, fn + '.stl'))
        parts['lenses'].append({'name': name, 'colour': colour, 'length': round(length, 2)})

    print('keycaps (%s) ...' % CAP_PROFILE)
    caps = keycap_set()
    caps_dn = keycap_set(True)
    cap_parts = []
    for (name, body, legend), k in zip(caps, KEYS):
        b0, l0 = at_origin(body, k), at_origin(legend, k)
        b0.exportStep(os.path.join(OUT, 'keycap_%s.step' % name))
        b0.exportStl(os.path.join(OUT, 'keycap_%s.stl' % name))
        l0.exportStep(os.path.join(OUT, 'keycap_%s_legend.step' % name))
        l0.exportStl(os.path.join(OUT, 'keycap_%s_legend.stl' % name))
        cc, lc = STYLE['caps'].get(name, ('light', 'black'))
        cap_parts += [('keycap_' + name, b0, NAMED[cc]), ('legend_' + name, l0, NAMED[lc])]
    Part.Compound([c[1] for c in caps] + [c[2] for c in caps]).exportStep(os.path.join(OUT, 'keycaps.step'))
    Part.Compound([c[1] for c in caps_dn] + [c[2] for c in caps_dn]).exportStep(
        os.path.join(OUT, 'keycaps_pressed.step'))
    write_3mf(os.path.join(OUT, 'keycaps.3mf'), cap_parts)
    write_keycap_svg(os.path.join(OUT, 'keycap_legends.svg'), caps)
    parts['keycaps'] = {'profile': CAP_PROFILE, 'skirt_z': round(CAP_SKIRT_Z, 2), 'height': CAP_H,
                        'legends': {k['name']: LEGENDS.get(k['name'], k['name']) for k in KEYS},
                        'colours': {k['name']: STYLE['caps'].get(k['name']) for k in KEYS},
                        'socket': [CROSS_L, CROSS_W, SOCKET_DEPTH], 'stem_inset': STEM_INSET,
                        'stem_d': STEM_D}

    lid_print = L.cut(liner) if liner else L
    case_parts = [('lid', lid_print, COL['case']), ('inlay', inlay, COL['inlay']), ('base', Bs, COL['case'])]
    if liner:
        case_parts.append(('liner', liner, COL['liner']))
    write_3mf(os.path.join(OUT, 'case.3mf'), case_parts + [('lens_' + n, s, lens_rgb(c)) for n, c, s, _ in lens])
    write_wrl(os.path.join(OUT, 'case_lid.wrl'),
              [(L, COL['case'], 0.0), (inlay, COL['inlay'], 0.0)] + [(s, lens_rgb(c), 0.15) for _, c, s, _ in lens])
    write_wrl(os.path.join(OUT, 'case_base.wrl'), [(Bs, COL['case'], 0.0)])
    write_wrl(os.path.join(OUT, 'case_keycaps.wrl'),
              [(b, NAMED[STYLE['caps'][n][0]], 0.0) for n, b, _ in caps]
              + [(l, NAMED[STYLE['caps'][n][1]], 0.0) for n, _, l in caps])
    write_svg(os.path.join(OUT, 'artwork.svg'), inlay)
    # exact bounds from the geometry (a mesh left by the WRL export is not used)
    tight = lambda sh: sh.optimalBoundingBox(False, False) if hasattr(sh, 'optimalBoundingBox') else sh.BoundBox
    bb = tight(L.fuse(Bs))
    cap_top = max(tight(Part.Compound([c[1], c[2]])).ZMax for c in caps)
    parts['outside_mm'] = [round(bb.XLength, 1), round(bb.YLength, 1), round(bb.ZLength, 1)]
    parts['height_with_keycaps'] = round(cap_top - bb.ZMin, 1)
    parts['frame_z'], parts['deck_z'], parts['bottom_z'] = FRAME_Z, DECK_Z, round(BASE_Z0, 2)
    parts['front_ext'] = round(FRONT_EXT, 2)
    parts['insert_depths'] = [round(insert_depth(hy), 2) for hx, hy in M['holes']['at']]
    parts['screw'] = {'part': 'M3 x %g ISO 10642 countersunk' % SCREW_LEN, 'tip_z': round(BASE_Z0 + SCREW_LEN, 2)}
    parts['feet'] = {'d': FOOT_D, 'h': FOOT_H, 'at': feet(),
                     'optional_at': [[x, round(sum(rib_lines()) / 2, 2)] for x in EXTRA_FEET_X]}
    parts['height_with_feet'] = round(bb.ZLength + FOOT_H, 1)
    parts['board_w_h'] = [BW, BH]
    parts['keys'] = [{'name': k['name'], 'x': k['x'], 'y': k['y']} for k in KEYS]
    parts['travel'] = TRAVEL
    parts['usb_c'] = {'x': M['usb_c']['x'], 'z': M['usb_c']['z_centre'], 'back_y': round(Y0, 2)}
    parts['ports'] = [{'x': (q['x0'] + q['x1']) / 2, 'y': (q['y0'] + q['y1']) / 2} for q in M['ports']]
    parts['caps_rgb'] = {n: [NAMED[c], NAMED[l]] for n, (c, l) in STYLE['caps'].items()}
    parts['lens_rgb'] = {l['name']: lens_rgb(l['colour']) for l in M['key_leds'] + M['status_leds']}
    json.dump(parts, open(os.path.join(OUT, 'parts.json'), 'w'), indent=1)
    print('outside %.1f x %.1f x %.1f mm (%.1f with keycaps)' % (tuple(parts['outside_mm']) + (parts['height_with_keycaps'],)))
    if len(L.Solids) != 1:
        print('WARNING: the lid is %d separate solids' % len(L.Solids))
    print('lid valid', L.isValid(), 'solids', len(L.Solids), '| base valid', Bs.isValid(), 'solids', len(Bs.Solids),
          '| caps valid', all(c[1].isValid() for c in caps))


# freecadcmd runs a script with __name__ set to its file name, so check a flag instead
if not getattr(sys, 'case_import_only', False):
    main()
