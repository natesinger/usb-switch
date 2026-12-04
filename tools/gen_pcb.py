#!/usr/bin/env python3
"""
Build usb_switch.kicad_pcb from design.py, and out/mech.json for the case design.

Run with KiCad's Python (numpy/scipy needed for the pair router):
    python tools/gen_pcb.py            # board, stackup, parts, fixed breakouts, pair routes, zones

Board: 140 x 66 mm, 4 layers (JLC04161H-3313 style, 1.6 mm):
    F.Cu   parts, GND pour
    In1.Cu solid GND
    In2.Cu +3V3 plane
    B.Cu   USB 2.0 pairs (90 ohm: 0.13 mm lines, 0.13 mm gap over In2), logic, VBUS, GND pour
USB-C (to the host) on the back (top) edge, right behind the middle port.  Six 22 mm columns
across the front: five vertical Type-A ports, each with its MX key in front of it and the key's
LED in front of that; the sixth column is the OFF key with an empty, silkscreened slot where a
port would be.  The USB 2.0 switch tree sits in a row behind the ports, the select logic in a
row along the back right, the test points between the two.
"""
import os
import json
import sys
import math

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pcbnew
import design
from sexp import parse, find, find_all
from pcblib import Board, V, mm, OX, OY
from make_footprints import MODELS

OUT = os.path.dirname(HERE)
PROJECT = 'usb_switch'
PCB = os.path.join(OUT, PROJECT + '.kicad_pcb')
FPD = os.environ.get('KICAD10_FOOTPRINT_DIR',
                     '/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints')
CX = 59.0                      # middle column (P3)
UX = CX                        # USB-C (to the host) on the back edge, right behind P3
PITCH = 22.0                   # column pitch: room for side-by-side keys up to ~21 mm
PORT_X = {n: CX + PITCH * (n - 3) for n in range(1, 6)}      # 15, 37, 59, 81, 103
SLOT_X = CX + PITCH * 3                                      # 125: OFF key, no port
COLS = [('P%d' % n, PORT_X[n]) for n in range(1, 6)] + [('OFF', SLOT_X)]
M_ROW = 20.0                   # USB 2.0 switch row (HS1..HS4)
PORT_Y = M_ROW + 12.9          # vertical Type-A footprint origin (between its two pin rows)
KEY_Y = PORT_Y + 16.3          # MX key centres; the keycap (18 mm) clears a plugged-in key
LED_Y = KEY_Y + 12.6           # each key's LED, in front of the case's key well
STATUS_Y = PORT_Y - 6.2        # FAULT and PWR LEDs, behind the empty slot
W, H = 140.0, float(round(LED_Y + 4.2, 0))                   # 140 x 66
CORNER_R = 2.0
THICKNESS = 1.6
HOLE_IN = 3.5                  # mounting hole centres, in from each edge
HOLE_D = 3.2                   # M3
HOLE_KEEP = 3.6                # no parts or copper inside this radius (case pillars)
LED_KEEP = 2.5                 # no other part within this of a key LED centre (light pipe)
TP_KEY_MIN = 10.0              # no test point this close to a key centre
USB_A_BODY = (-6.61, -2.14, 6.61, 3.64)       # receptacle housing around its footprint origin
MX_CENTRE = (-2.54, 5.08)      # key centre relative to the MX footprint origin
NAME_SIZE = 2.0               # board title text height
# silkscreen names of the columns (the schematic and nets keep P1..P5)
LABEL = {'P1': 'CO1', 'P2': 'CO2', 'P3': 'CO3', 'P4': 'SO', 'P5': 'Domain', 'OFF': 'OFF'}
HOLES = ((HOLE_IN, HOLE_IN), (W - HOLE_IN, HOLE_IN), (HOLE_IN, H - HOLE_IN), (W - HOLE_IN, H - HOLE_IN))

STACKUP = """
		(stackup
			(layer "F.SilkS" (type "Top Silk Screen"))
			(layer "F.Paste" (type "Top Solder Paste"))
			(layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))
			(layer "F.Cu" (type "copper") (thickness 0.035))
			(layer "dielectric 1" (type "prepreg") (thickness 0.0994) (material "3313") (epsilon_r 4.1) (loss_tangent 0.02))
			(layer "In1.Cu" (type "copper") (thickness 0.0152))
			(layer "dielectric 2" (type "core") (thickness 1.265) (material "FR4") (epsilon_r 4.6) (loss_tangent 0.02))
			(layer "In2.Cu" (type "copper") (thickness 0.0152))
			(layer "dielectric 3" (type "prepreg") (thickness 0.0994) (material "3313") (epsilon_r 4.1) (loss_tangent 0.02))
			(layer "B.Cu" (type "copper") (thickness 0.035))
			(layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))
			(layer "B.Paste" (type "Bottom Solder Paste"))
			(layer "B.SilkS" (type "Bottom Silk Screen"))
			(copper_finish "ENIG")
			(dielectric_constraints no)
		)"""

TEMPLATE = """(kicad_pcb
	(version 20260206)
	(generator "pcbnew")
	(generator_version "10.0")
	(general (thickness 1.6) (legacy_teardrops no))
	(paper "A4")
	(title_block
		(title "HSM key selector: 5:1 USB 2.0 key selector")
		(rev "A")
		(comment 1 "4 layers, 1.6 mm, JLC04161H-3313 stackup, ENIG")
		(comment 2 "USB 2.0 pairs: 0.13 mm line / 0.13 mm gap = 90 ohm differential")
	)
	(layers
		(0 "F.Cu" signal)
		(4 "In1.Cu" power "In1.GND")
		(6 "In2.Cu" power "In2.3V3")
		(2 "B.Cu" signal)
		(9 "F.Adhes" user "F.Adhesive")
		(11 "B.Adhes" user "B.Adhesive")
		(13 "F.Paste" user)
		(15 "B.Paste" user)
		(5 "F.SilkS" user "F.Silkscreen")
		(7 "B.SilkS" user "B.Silkscreen")
		(1 "F.Mask" user)
		(3 "B.Mask" user)
		(17 "Dwgs.User" user "User.Drawings")
		(19 "Cmts.User" user "User.Comments")
		(21 "Eco1.User" user "User.Eco1")
		(23 "Eco2.User" user "User.Eco2")
		(25 "Edge.Cuts" user)
		(27 "Margin" user)
		(31 "F.CrtYd" user "F.Courtyard")
		(29 "B.CrtYd" user "B.Courtyard")
		(35 "F.Fab" user)
		(33 "B.Fab" user)
	)
	(setup %s
		(pad_to_mask_clearance 0)
		(allow_soldermask_bridges_in_footprints no)
		(tenting (front yes) (back yes))
	)
	(embedded_fonts no)
)
""" % STACKUP


# ---------------------------------------------------------------------------
# schematic link: footprint path = "/<symbol uuid>" so Update PCB from Schematic matches
# ---------------------------------------------------------------------------
def symbol_uuids():
    sch = parse(open(os.path.join(OUT, PROJECT + '.kicad_sch')).read())[0]
    out = {}
    for s in find_all(sch, 'symbol'):
        ref = [p for p in find_all(s, 'property') if p[1] == 'Reference']
        if not ref:
            continue
        unit = int(find(s, 'unit')[1]) if find(s, 'unit') else 1
        r = ref[0][2]
        if r not in out or unit < out[r][0]:
            out[r] = (unit, find(s, 'uuid')[1])
    return {r: u for r, (_, u) in out.items()}


def new_board():
    with open(PCB, 'w') as f:
        f.write(TEMPLATE)
    b = pcbnew.LoadBoard(PCB)          # also loads usb_switch.kicad_pro (net classes)
    ds = b.GetDesignSettings()
    ds.m_MinClearance = pcbnew.FromMM(0.1)
    ds.m_TrackMinWidth = pcbnew.FromMM(0.1)
    ds.m_ViasMinSize = pcbnew.FromMM(0.4)
    ds.m_ViasMinAnnularWidth = pcbnew.FromMM(0.1)
    ds.m_MinThroughDrill = pcbnew.FromMM(0.2)
    ds.m_HoleClearance = pcbnew.FromMM(0.19)
    ds.m_HoleToHoleMin = pcbnew.FromMM(0.25)
    ds.m_CopperEdgeClearance = pcbnew.FromMM(0.3)
    ds.m_SolderMaskMinWidth = pcbnew.FromMM(0.0)
    ds.m_MinSilkTextHeight = pcbnew.FromMM(0.6)
    return b


def load_fp(fpid):
    """Footprint from KiCad's library or the project's usb_switch.pretty, with the 3D model
    from make_footprints.MODELS where KiCad's library has none."""
    lib, name = fpid.split(':')
    path = os.path.join(OUT, lib + '.pretty') if lib == PROJECT else os.path.join(FPD, lib + '.pretty')
    fp = pcbnew.FootprintLoad(path, name)
    assert fp, fpid
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    if fpid in MODELS:
        f, off, rot = MODELS[fpid]
        fp.Models().clear()
        m = pcbnew.FP_3DMODEL()
        m.m_Filename = f
        m.m_Offset = pcbnew.VECTOR3D(*off)
        m.m_Rotation = pcbnew.VECTOR3D(*rot)
        fp.Models().push_back(m)
    return fp


def add_parts(B, uuids):
    """Every part of design.py plus the mounting holes, with nets on their pads."""
    for p in design.parts:
        fp = load_fp(p['fp'])
        fp.SetReference(p['ref'])
        fp.SetValue(p['value'])
        fp.SetPath(pcbnew.KIID_PATH('/' + uuids[p['ref']]))
        fp.SetSheetname('Root')
        fp.SetSheetfile(PROJECT + '.kicad_sch')
        if p['dnp']:
            fp.SetDNP(True)
        if not p.get('bom', True):              # test points: not assembled
            fp.SetExcludedFromBOM(True)
            fp.SetExcludedFromPosFiles(True)
        for pad in fp.Pads():
            n = p['pins'].get(pad.GetNumber())
            if n:
                pad.SetNet(B.net(n))
        B.b.Add(fp)
        B.fp[p['ref']] = fp
        if p.get('tag'):
            B.fp[p['tag']] = fp
    for i in range(design.MOUNTING_HOLES):
        ref = 'H%d' % (i + 1)
        fp = load_fp('MountingHole:MountingHole_3.2mm_M3')
        fp.SetReference(ref); fp.SetValue('MountingHole')
        fp.SetPath(pcbnew.KIID_PATH('/' + uuids[ref]))
        fp.SetSheetname('Root'); fp.SetSheetfile(PROJECT + '.kicad_sch')
        B.b.Add(fp)
        B.fp[ref] = fp


def put(B, tag, x, y, rot=0):
    fp = B.fp[tag]
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(V(x, y))


# ---------------------------------------------------------------------------
# placement
# ---------------------------------------------------------------------------
# The USB 2.0 path runs on F.Cu over the solid In1 GND plane, from the USB-C to every port,
# without a via on the main path.  USB-C (mouth flush with the back edge) -> A6/A7 straight
# down (B6 joins D+ through a short B.Cu jumper, B7 joins D- in a loop just above the pad row)
# -> the pair turns left into the upstream USBLC6 (flow-through, turned 180 degrees) -> the two
# in-line test pads (the lines pass through their centres, no stub) -> the root switch HS4 ->
# a staircase of switches HS3 / HS1 to the left and HS2 to the right, each one lower than the
# one feeding it, so every pair leaves its switch toward where it goes and nothing crosses.
ESD_UP = (UX - 5.5, 12.0, 180)     # inputs (east side) face the USB-C
TP_UP = {'TP_USBC_DN': (UX - 9.0, 11.05), 'TP_USBC_DP': (UX - 11.4, 12.95)}   # on the lines
HS_POS = {'HS4': (UX - 15.0, 15.5, 270),          # D from above, L left, R45 down
          'HS3': (UX - 23.0, 18.5, 270),          # L from above, L12 left, P3 down
          'HS1': (UX - 35.0, 21.5, 270),          # L12 from above, P1 left, P2 down
          'HS2': (UX + 38.0, 19.3, 0)}            # R45 from the left, P4 down, P5 right
# Around each TMUXHS221, in its own unrotated frame (D left, DA bottom, DB right, the control
# pins on top): the vias for SEL / VCC / OEn above the control pins and the 100 nF beyond them.
MUX_VIA = {'10': (-0.95, -1.75), '9': (0.0, -1.95), '8': (0.95, -1.75)}
MUX_CAP = (0.0, -3.1)
LOGIC_Y = 7.2
LED_R_DX = 4.0                     # key LED -> its resistor, centre to centre (funnel: >= 3.7)
STATUS_R_DX = 3.9                  # FAULT / PWR LED -> resistor, beside it
FUNNEL_R = 3.2                     # no other part body inside this radius of any LED centre
TP_GRID = [('TP_GND1', 'GND'), ('TP_VBUS', 'VBUS'), ('TP_3V3', '3V3'), ('TP_GND2', 'GND'),
           ('TP_KEY_N', 'KEY_N'), ('TP_KEY_CLK', 'CLK'), ('TP_POR_N', 'POR_N'), ('TP_VBUS_FLT_N', 'FLT_N'),
           ('TP_PORT1_EN', 'EN1'), ('TP_PORT2_EN', 'EN2'), ('TP_PORT3_EN', 'EN3'), ('TP_NO_PORT', 'NOPORT'),
           ('TP_PORT4_EN', 'EN4'), ('TP_PORT5_EN', 'EN5'), ('TP_SEL_HS', 'SEL_HS'), ('TP_GND3', 'GND')]


TP_LABEL_ALL = dict(TP_GRID + [('TP_USBC_DP', 'D+'), ('TP_USBC_DN', 'D-')] +
                    [('TP_P%d_VBUS' % n, 'VBUS') for n in range(1, 6)])


def tp_grid_xy():
    """Row-major positions of the test-point block: 4 columns x 4 rows, labels under the pads."""
    xs = (UX + 16.5, UX + 20.25, UX + 24.0, UX + 27.75)
    ys = (3.6, 7.0, 10.4, 13.8)
    return [(x, y) for y in ys for x in xs]


def frame(tag, dx, dy, rot=0):
    """Point (dx, dy) of a part's unrotated frame, on the board, for the part at HS_POS."""
    x, y, r = HS_POS[tag]
    for _ in range((r // 90) % 4):              # +90 degrees in KiCad: (x, y) -> (y, -x)
        dx, dy = dy, -dx
    return x + dx, y + dy


def place(B):
    """Parts by role.  Back edge: the name block, the USB 2.0 switch staircase, the USB-C with
    its ESD and test pads, the power parts, the test-point block and the select logic.  Then
    the port ESDs, the vertical Type-A receptacles, the key row and the LED row."""
    # -- upstream
    put(B, 'J_UP', UX, 3.675, 180)               # mouth on the back edge
    put(B, 'R_CC2', UX - 1.75, 9.7, 270)         # straight below B5 / A5, CC pad on top
    put(B, 'R_CC1', UX + 1.25, 9.7, 270)
    put(B, 'ESD_UP_HS', *ESD_UP)
    for tag, (x, y) in TP_UP.items():
        put(B, tag, x, y)

    # -- USB 2.0 switch tree
    for tag, (x, y, r) in HS_POS.items():
        put(B, tag, x, y, r)
        put(B, 'C_' + tag, *frame(tag, *MUX_CAP, 0), r)

    # -- ports.  Vertical receptacle: D-/D+ run straight back between the (unused) SuperSpeed
    #    pins into the USBLC6 right behind them; the pair leaves its back pins toward the tree.
    #    The VBUS switch sits in the gap to the port's left, the VBUS test pad behind the
    #    receptacle's VBUS pin.
    for n, px in PORT_X.items():
        p = 'P%d' % n
        put(B, 'J_' + p, px, PORT_Y, 0)
        put(B, 'ESD_%s_HS' % p, px, PORT_Y - 4.8, 90)
        put(B, 'LS_' + p, px - PITCH / 2, PORT_Y + 0.5, 180)
        put(B, 'CI_' + p, px - PITCH / 2, PORT_Y - 2.1, 0)
        put(B, 'CO_' + p, px - PITCH / 2, PORT_Y + 3.5, 0)
        put(B, 'TP_%s_VBUS' % p, px - 3.15, PORT_Y - 4.6)

    # -- the key row: one Cherry MX key per column (footprint origin = pin 1, key centre at
    #    MX_CENTRE from it), its LED in front of the case's key well, the resistor beside the
    #    LED, outside the light funnel and out of the band between keycap and LED
    for name, x in COLS:
        put(B, 'SW_' + name, x - MX_CENTRE[0], KEY_Y - MX_CENTRE[1], 0)
        put(B, 'LED_' + name, x, LED_Y, 0)
        put(B, 'R_LED_' + name, x + LED_R_DX, LED_Y + 0.55, 180)
    # FAULT and PWR behind the empty slot, each resistor beside its LED (outside the funnel)
    for tag, x, s in (('FLT', SLOT_X - 4.0, -1), ('PWR', SLOT_X + 4.0, 1)):
        put(B, 'LED_' + tag, x, STATUS_Y, 0)
        put(B, 'R_LED_' + tag, x + s * STATUS_R_DX, STATUS_Y, 0)

    # -- power, right of the USB-C
    put(B, 'C_VBUS', UX + 6.4, 8.6, 90)
    put(B, 'C_VBUS_BULK', UX + 7.0, 11.4, 90)
    put(B, 'C_LDO_IN', UX + 7.0, 5.0, 90)
    put(B, 'LDO', UX + 10.5, 5.0, 0)
    put(B, 'C_LDO_OUT', UX + 14.0, 5.0, 90)

    # -- test points: one labelled block (4 x 4) between the power parts and the logic
    for (tag, _), (x, y) in zip(TP_GRID, tp_grid_xy()):
        put(B, tag, x, y)

    # -- select logic: the five logic chips in one row along the back right, in signal order
    #    from the right edge inward (74HC14 -> 74HC148 -> 74HC175 -> 74HC238 -> 74LVC06), each
    #    decoupling cap in the gap by its VCC pin; the key RCs below the 74HC14, the gates and
    #    delays in a second row
    row = (('SCHMITT', 129.0), ('ENC', 120.0), ('REG', 111.0), ('DEC', 102.0), ('LEDDRV', 93.0))
    for tag, x in row:
        put(B, tag, x, LOGIC_Y, 0)
        if tag != 'SCHMITT':
            put(B, 'C_' + tag, x + 4.5, LOGIC_Y - 3.2, 90)
    put(B, 'C_SCHMITT', 133.3, LOGIC_Y + 2.6, 90)
    for i, k in enumerate(('OFF', 'P1', 'P2', 'P3', 'P4', 'P5')):
        y = 12.5 + 2.1 * i
        put(B, 'R_KS_' + k, 126.0, y, 0)
        put(B, 'C_K_' + k, 129.0, y, 0)
        put(B, 'R_KD_' + k, 132.0, y, 0)
    put(B, 'INV', 110.5, 15.5, 0)                # clock delay
    put(B, 'C_INV', 110.5, 18.6, 0)
    put(B, 'R_DLY', 114.5, 14.0, 0)
    put(B, 'C_DLY', 114.5, 15.4, 0)
    put(B, 'SUP', 115.0, 18.6, 0)                # reset supervisor -> POR_N (74HC175 CLR#)
    put(B, 'C_SUP', 117.9, 18.6, 90)             # by its VCC pin
    put(B, 'OR', 90.0, 17.6, 0)                  # PORT12_EN, SEL_HS
    put(B, 'C_OR', 90.6, 13.9, 90)
    put(B, 'NONE', 93.4, 14.5, 0)                # NO_PORT -> HS4 OEn
    put(B, 'C_NONE', 89.4, 13.9, 90)

    # -- mounting holes
    for ref, (x, y) in zip(('H1', 'H2', 'H3', 'H4'), HOLES):
        put(B, ref, x, y)


def outline(B, r=2.0):
    L = pcbnew.Edge_Cuts
    B.line([(r, 0), (W - r, 0)], L)
    B.line([(W, r), (W, H - r)], L)
    B.line([(W - r, H), (r, H)], L)
    B.line([(0, H - r), (0, r)], L)
    B.arc(W - r, r, r, -90, 0, L)
    B.arc(W - r, H - r, r, 0, 90, L)
    B.arc(r, H - r, r, 90, 180, L)
    B.arc(r, r, r, 180, 270, L)


def silk(B):
    for name, x in COLS:                        # key label left of each LED, outside its funnel
        B.text(LABEL[name], x - 3.4, LED_Y, 1.2, bold=True, right=True)
    for n, px in PORT_X.items():                # port name behind each receptacle, left of its ESD
        B.text(LABEL['P%d' % n], px - 5.6, PORT_Y - 4.4, 1.0, bold=True, right=True)
        x, y = mm(B.fp['TP_P%d_VBUS' % n].GetPosition())
        B.text('VBUS', x, y - 1.75, 0.7)
    # the sixth column: an empty, crossed-out outline where a receptacle would stand
    x0, y0, x1, y1 = slot_rect()
    L = pcbnew.F_SilkS
    B.line([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], L, 0.15)
    for k in range(1, 12):                      # 45-degree hatch, 1.6 mm apart
        d = k * 1.6
        pts = []
        for t in (0.0, 1.0):
            pts.append((x0 + d - (y1 - y0) * t, y0 + (y1 - y0) * t))
        (ax, ay), (bx, by) = pts
        if ax > x1:
            ay += ax - x1; ax = x1
        if bx < x0:
            by -= x0 - bx; bx = x0
        if bx < x1 and ay < y1:
            B.line([(ax, ay), (bx, by)], L, 0.12)
    B.text('NO PORT', SLOT_X, y1 + 1.4, 1.0, bold=True)
    B.text('FAULT', SLOT_X - 4.0 - STATUS_R_DX - 1.4, STATUS_Y, 0.8, right=True)
    B.text('PWR', SLOT_X + 4.0 + STATUS_R_DX + 1.4, STATUS_Y, 0.8, left=True)
    B.text('USB-C to HSM', UX + 5.8, 2.0, 0.8, left=True)
    # test points: label under each pad of the block, next to the two upstream pads
    for (tag, label), (x, y) in zip(TP_GRID, tp_grid_xy()):
        B.text(label, x, y + 1.85, 0.7)
    x, y = TP_UP['TP_USBC_DN']
    B.text('D-', x, y - 1.5, 0.7)
    x, y = TP_UP['TP_USBC_DP']
    B.text('D+', x + 0.9, y + 1.35, 0.7, left=True)
    # name block, back left corner (clear of mounting hole H1): title, speed, open source
    # hardware logo, credit
    nx = 9.0
    B.text('HSM KEY SELECTOR', nx, 3.4, NAME_SIZE, bold=True, left=True)
    B.text('5:1 USB 2.0 (LS/FS/HS)', nx + 0.1, 6.0, 0.8, left=True)
    B.text('no firmware  |  rev A', nx + 0.1, 7.4, 0.8, left=True)
    logo = load_fp('Symbol:OSHW-Logo2_9.8x8mm_SilkScreen')
    logo.SetReference('LOGO1')
    logo.Reference().SetVisible(False)
    logo.Value().SetVisible(False)
    logo.SetBoardOnly(True)                     # artwork: not in the schematic, BOM or pick-and-place
    logo.SetExcludedFromBOM(True)
    logo.SetExcludedFromPosFiles(True)
    logo.SetPosition(V(nx + 4.9, 13.6))
    B.b.Add(logo)
    B.text('designed by', nx + 11.6, 11.4, 0.9, left=True)
    B.text('Nate Singer', nx + 11.6, 13.8, 1.7, bold=True, left=True)
    B.text('in New York City', nx + 11.6, 16.2, 0.9, left=True)


def slot_rect():
    x0, y0, x1, y1 = USB_A_BODY
    return SLOT_X + x0, PORT_Y + y0, SLOT_X + x1, PORT_Y + y1


def tidy_refs(B):
    """Reference designators go on the fab layer: the silkscreen carries the column, port and
    test-point labels instead."""
    for fp in B.b.GetFootprints():
        r = fp.Reference()
        r.SetLayer(pcbnew.F_Fab)
        r.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.6), pcbnew.FromMM(0.6)))
        r.SetTextThickness(pcbnew.FromMM(0.1))


def hole_keepouts(B):
    """Rule areas: no tracks, vias or zone fill within HOLE_KEEP of a mounting hole (the case
    pillars sit there)."""
    for k, (x, y) in enumerate(HOLES):
        z = pcbnew.ZONE(B.b)
        z.SetIsRuleArea(True)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(True)
        (z.SetDoNotAllowZoneFills if hasattr(z, 'SetDoNotAllowZoneFills')
         else z.SetDoNotAllowCopperPour)(True)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        z.SetLayerSet(pcbnew.LSET.AllCuMask())
        ol = z.Outline()
        ol.NewOutline()
        for i in range(48):
            a = 2 * math.pi * i / 48
            ol.Append(pcbnew.FromMM(OX + x + HOLE_KEEP * math.cos(a)),
                      pcbnew.FromMM(OY + y + HOLE_KEEP * math.sin(a)))
        z.SetZoneName('H%d keepout' % (k + 1))
        B.b.Add(z)


# ---------------------------------------------------------------------------
# geometry of the real parts: F.Fab body outline, courtyard, 3D model extents
# ---------------------------------------------------------------------------
def _bbox(items):
    xs, ys = [], []
    for x0, y0, x1, y1 in items:
        xs += [x0, x1]; ys += [y0, y1]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def fab_bbox(fp):
    """Body outline on F.Fab (shapes only, line width removed), in board mm."""
    out = []
    for g in fp.GraphicalItems():
        if g.GetLayer() != pcbnew.F_Fab or not isinstance(g, pcbnew.PCB_SHAPE):
            continue
        bb = g.GetBoundingBox()
        h = pcbnew.ToMM(g.GetWidth()) / 2
        (x0, y0), (x1, y1) = mm(pcbnew.VECTOR2I(bb.GetLeft(), bb.GetTop())), \
            mm(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
        out.append((x0 + h, y0 + h, x1 - h, y1 - h))
    return _bbox(out)


def court_bbox(fp):
    cy = fp.GetCourtyard(pcbnew.F_CrtYd)
    if not cy.OutlineCount():
        return None
    bb = cy.BBox()
    (x0, y0), (x1, y1) = mm(pcbnew.VECTOR2I(bb.GetLeft(), bb.GetTop())), \
        mm(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
    return (x0, y0, x1, y1)


def body_bbox(fp):
    return fab_bbox(fp) or court_bbox(fp)


_STEP = {}


def step_extents(path):
    """Min / max corner (mm) of a STEP part's solid: its B-rep vertices, plus the full extent
    of every circle in it (a cylinder's seam vertex alone misses its bulge).  Not every point:
    construction and B-spline control points can lie far outside the part."""
    if path not in _STEP:
        import re
        txt = open(path, errors='ignore').read()
        ents = dict(re.findall(r"#(\d+)\s*=\s*(.*?);\s*(?=#\d+\s*=|ENDSEC)", txt, re.S))
        num = r'([-+0-9.Ee]+)'
        trip = r"\(\s*'[^']*'\s*,\s*\(\s*%s\s*,\s*%s\s*,\s*%s\s*\)" % (num, num, num)
        cp, dr = {}, {}
        for k, v in ents.items():
            v = v.strip()
            m = re.match(r'CARTESIAN_POINT\s*' + trip, v)
            if m:
                cp[k] = tuple(map(float, m.groups()))
            m = re.match(r'DIRECTION\s*' + trip, v)
            if m:
                dr[k] = tuple(map(float, m.groups()))
        pts = []
        for k, v in ents.items():
            v = v.strip()
            m = re.match(r"VERTEX_POINT\s*\(\s*'[^']*'\s*,\s*#(\d+)", v)
            if m and m.group(1) in cp:
                pts.append(cp[m.group(1)])
            m = re.match(r"CIRCLE\s*\(\s*'[^']*'\s*,\s*#(\d+)\s*,\s*([-+0-9.Ee]+)", v)
            if m:
                ax = re.match(r"AXIS2_PLACEMENT_3D\s*\(\s*'[^']*'\s*,\s*#(\d+)\s*,\s*#(\d+)",
                              ents.get(m.group(1), '').strip())
                if ax and ax.group(1) in cp and ax.group(2) in dr:
                    c, d, r = cp[ax.group(1)], dr[ax.group(2)], float(m.group(2))
                    n = math.sqrt(sum(x * x for x in d)) or 1.0
                    e = [r * math.sqrt(max(0.0, 1 - (x / n) ** 2)) for x in d]
                    pts += [tuple(c[i] - e[i] for i in range(3)), tuple(c[i] + e[i] for i in range(3))]
        if not pts:
            pts = list(cp.values())
        k = 25.4 if '.INCH.' in txt.upper() else 1.0
        _STEP[path] = ([min(q[i] for q in pts) * k for i in range(3)],
                       [max(q[i] for q in pts) * k for i in range(3)])
    return _STEP[path]


def model_bbox(fp):
    """Board-space box (x0, y0, z0, x1, y1, z1) of a top-side part's 3D models: model points ->
    scale, rotate (-x, -y, -z, KiCad's order), offset (model frame, y up) -> the footprint's
    rotation and position.  z = 0 is the board's top surface."""
    env = dict(os.environ, KIPRJMOD=OUT)
    env.setdefault('KICAD10_3DMODEL_DIR', os.path.join(os.path.dirname(FPD), '3dmodels'))
    th = math.radians(fp.GetOrientationDegrees())
    fx, fy = mm(fp.GetPosition())
    corners = []
    for m in fp.Models():
        if not m.m_Show:
            continue
        f = m.m_Filename
        for k, v in env.items():
            f = f.replace('${%s}' % k, v)
        if not f.lower().endswith(('.step', '.stp')) or not os.path.exists(f):
            alt = os.path.splitext(f)[0] + '.step'
            if not os.path.exists(alt):
                continue
            f = alt
        lo, hi = step_extents(f)
        rx, ry, rz = (math.radians(-a) for a in (m.m_Rotation.x, m.m_Rotation.y, m.m_Rotation.z))
        for cx in (lo[0], hi[0]):
            for cy in (lo[1], hi[1]):
                for cz in (lo[2], hi[2]):
                    x, y, z = cx * m.m_Scale.x, cy * m.m_Scale.y, cz * m.m_Scale.z
                    y, z = y * math.cos(rx) - z * math.sin(rx), y * math.sin(rx) + z * math.cos(rx)
                    x, z = x * math.cos(ry) + z * math.sin(ry), -x * math.sin(ry) + z * math.cos(ry)
                    x, y = x * math.cos(rz) - y * math.sin(rz), x * math.sin(rz) + y * math.cos(rz)
                    x, y, z = x + m.m_Offset.x, y + m.m_Offset.y, z + m.m_Offset.z
                    x, y = x * math.cos(th) - y * math.sin(th), x * math.sin(th) + y * math.cos(th)
                    corners.append((fx + x, fy - y, z))
    if not corners:
        return None
    return tuple(min(q[i] for q in corners) for i in range(3)) + \
        tuple(max(q[i] for q in corners) for i in range(3))


def rect_dist(px, py, r):
    """Distance from a point to a rectangle (0 inside)."""
    dx = max(r[0] - px, 0, px - r[2])
    dy = max(r[1] - py, 0, py - r[3])
    return math.hypot(dx, dy)


def check_placement(B):
    """The case's rules: light funnel around every LED, the band between keycap and LED,
    the pillars at the mounting holes, test points away from the keys."""
    errs = []
    fps = [fp for fp in B.b.GetFootprints() if not fp.IsBoardOnly()]
    leds = [('LED_' + n) for n, _ in COLS] + ['LED_FLT', 'LED_PWR']
    keys = [(x, KEY_Y) for _, x in COLS]
    holes = [fp.GetReference() for fp in fps if fp.GetReference().startswith('H')]
    for tag in leds:
        led = B.fp[tag]
        lx, ly = mm(led.GetPosition())
        for fp in fps:
            if fp.GetReference() in (led.GetReference(), *holes):
                continue
            body = body_bbox(fp)
            cy = court_bbox(fp)
            if body and rect_dist(lx, ly, body) < FUNNEL_R:
                errs.append('%s body %.2f mm from %s (funnel %.1f)' % (
                    fp.GetReference(), rect_dist(lx, ly, body), tag, FUNNEL_R))
            if tag.startswith('LED_') and tag[4:] in dict(COLS) and cy and rect_dist(lx, ly, cy) < LED_KEEP:
                errs.append('%s courtyard %.2f mm from %s' % (fp.GetReference(), rect_dist(lx, ly, cy), tag))
    band = (KEY_Y + 9.0, LED_Y)
    for fp in fps:
        ref = fp.GetReference()
        cy = court_bbox(fp)
        if not cy:
            continue
        if ref in holes:
            continue
        if ref not in [B.fp[t].GetReference() for t in leds] and cy[1] < band[1] and cy[3] > band[0]:
            errs.append('%s in the band between keycap edge and LED (y %.2f..%.2f)' % (ref, cy[1], cy[3]))
        if True:
            for hx, hy in HOLES:
                if rect_dist(hx, hy, cy) < HOLE_KEEP:
                    errs.append('%s %.2f mm from hole (%.1f, %.1f)' % (ref, rect_dist(hx, hy, cy), hx, hy))
        if ref.startswith('TP'):
            x, y = mm(fp.GetPosition())
            d = min(math.hypot(x - kx, y - ky) for kx, ky in keys)
            if d < TP_KEY_MIN:
                errs.append('%s %.1f mm from a key centre' % (ref, d))
    if errs:
        raise SystemExit('placement rules:\n  ' + '\n  '.join(errs))
    print('placement rules: LED funnel %.1f mm, LED keep %.1f mm, keycap/LED band, hole keepout '
          '%.1f mm, test points >= %.0f mm from keys: ok' % (FUNNEL_R, LED_KEEP, HOLE_KEEP, TP_KEY_MIN))


def write_mech(B):
    """out/mech.json for the case: every position is the centre of the part's body outline
    (F.Fab box, courtyard where there is none) after rotation; heights from the 3D models."""
    r3 = lambda v: round(v, 3)
    R = lambda r: [r3(v) for v in r]
    ctr = lambda r: [r3((r[0] + r[2]) / 2), r3((r[1] + r[3]) / 2)]
    part = {p['tag']: p for p in design.parts if p.get('tag')}
    big = set()
    out = {'units': 'mm',
           'frame': 'origin at the board corner where the USB-C edge (back) meets the left side; '
                    'x to the right, y toward the front (key / LED side), z up from the top '
                    'surface of the board (the plane the parts sit on); a model_box is '
                    '[xmin, ymin, zmin, xmax, ymax, zmax]',
           'board': {'W': W, 'H': H, 'corner_radius': CORNER_R, 'thickness': THICKNESS},
           'constants': {'M_ROW': M_ROW, 'PORT_Y': PORT_Y, 'KEY_Y': r3(KEY_Y), 'LED_Y': r3(LED_Y),
                         'STATUS_Y': r3(STATUS_Y), 'USB_C_X': UX, 'column_pitch': PITCH,
                         'columns': {LABEL[n]: x for n, x in COLS}},
           'holes': {'diameter': HOLE_D, 'keepout_radius': HOLE_KEEP,
                     'centres': [R(h) for h in HOLES]}}
    j = B.fp['J_UP']
    fb, mb = fab_bbox(j), model_bbox(j)
    big.add(j.GetReference())
    out['usb_c'] = {'ref': j.GetReference(), 'part': 'GCT USB4105-GF-A', 'centre': ctr(fb),
                    'centre_x': ctr(fb)[0], 'body': R(fb), 'height': r3(mb[5]),
                    'back_edge_overhang': r3(max(0.0, -mb[1])),
                    'mouth': 'faces out of the back edge (y = 0)', 'model_box': R(mb)}
    out['ports'] = []
    for n, px in PORT_X.items():
        fp = B.fp['J_P%d' % n]
        fb, mb = fab_bbox(fp), model_bbox(fp)
        big.add(fp.GetReference())
        out['ports'].append({'name': LABEL['P%d' % n], 'port': 'P%d' % n, 'ref': fp.GetReference(),
                             'x': ctr(fb)[0], 'centre': ctr(fb), 'housing': R(fb),
                             'height': r3(mb[5]), 'opening': 'up', 'model_box': R(mb)})
    out['keys'], out['key_leds'] = [], []
    for name, x in COLS:
        sw = B.fp['SW_' + name]
        fb = fab_bbox(sw)
        big.add(sw.GetReference())
        o = mm(sw.GetPosition())
        out['keys'].append({'name': LABEL[name], 'ref': sw.GetReference(), 'centre': ctr(fb),
                            'footprint_origin_pin1': R(o),
                            'centre_from_origin': R((ctr(fb)[0] - o[0], ctr(fb)[1] - o[1])),
                            'body': R(fb), 'keycap': 18.0, 'height': r3(model_bbox(sw)[5]),
                            'model_box': R(model_bbox(sw))})
        led = B.fp['LED_' + name]
        out['key_leds'].append({'name': LABEL[name], 'ref': led.GetReference(),
                                'centre': ctr(fab_bbox(led)),
                                'colour': part['LED_' + name]['value'].lower(),
                                'funnel_keepout_radius': FUNNEL_R})
    out['status_leds'] = []
    for tag, name in (('LED_FLT', 'FAULT'), ('LED_PWR', 'PWR')):
        led = B.fp[tag]
        out['status_leds'].append({'name': name, 'ref': led.GetReference(),
                                   'centre': ctr(fab_bbox(led)),
                                   'colour': part[tag]['value'].lower(),
                                   'funnel_keepout_radius': FUNNEL_R})
    out['no_port_slot'] = R(slot_rect())
    out['test_points'] = []
    for fp in sorted(B.b.GetFootprints(), key=lambda f: f.GetReference()):
        tag = next((t for t, p in part.items() if p['ref'] == fp.GetReference()), '')
        if not tag.startswith('TP_'):
            continue
        pad = list(fp.Pads())[0]
        out['test_points'].append({
            'ref': fp.GetReference(), 'label': TP_LABEL_ALL.get(tag, tag[3:]), 'net': pad.GetNetname(),
            'centre': R(mm(fp.GetPosition())), 'pad_diameter': r3(pcbnew.ToMM(pad.GetSize().x)),
            'kind': 'through-hole, 1.0 mm hole' if pad.GetDrillSize().x else 'SMD pad, top'})
    hi = (0.0, '')
    lo = (0.0, '')
    for fp in B.b.GetFootprints():
        mb = model_bbox(fp)
        if not mb:
            continue
        if fp.GetReference() not in big and mb[5] > hi[0]:
            hi = (mb[5], fp.GetReference())
        below = -mb[2] - THICKNESS
        if below > lo[0]:
            lo = (below, fp.GetReference())
    at = lambda ref: ctr(body_bbox(B.fp[ref]))
    out['max_height_other_top_parts'] = {'height': r3(hi[0]), 'ref': hi[1], 'at': at(hi[1]),
                                         'excludes': 'USB-C, Type-A ports, key switches'}
    out['max_protrusion_below_board'] = {'depth': r3(lo[0]), 'ref': lo[1], 'at': at(lo[1]),
                                         'note': 'below the bottom surface (through-hole pins)'}
    path = os.path.join(OUT, 'out', 'mech.json')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(out, open(path, 'w'), indent=1)
    print('wrote', os.path.relpath(path, OUT))
    return out


def set_rules():
    """Board rules in the project file: JLC-style 4-layer limits and one thermal spoke accepted
    for small pads.  Hole clearance 0.19 mm: GCT's own USB4105 land pattern puts its A1/A12 GND
    pads 0.194 mm from the locating-peg holes."""
    pro = PCB[:-len('.kicad_pcb')] + '.kicad_pro'
    d = json.load(open(pro))
    r = d.setdefault('board', {}).setdefault('design_settings', {}).setdefault('rules', {})
    r.update(min_via_diameter=0.3, min_via_annular_width=0.075, min_through_hole_diameter=0.15,
             min_hole_to_hole=0.25, min_hole_clearance=0.19, min_clearance=0.1,
             min_copper_edge_clearance=0.3, min_resolved_spokes=1)
    for nc in d.get('net_settings', {}).get('classes', []):
        if nc['name'] == 'Power':
            nc['clearance'] = 0.15                # same values gen_sch.py writes
            nc['track_width'] = 0.5
    json.dump(d, open(pro, 'w'), indent=2)


def mech_only():
    """Rewrite out/mech.json from the board on disk (routed or not) without touching it."""
    b = pcbnew.LoadBoard(PCB)
    B = Board(b)
    by_ref = {fp.GetReference(): fp for fp in b.GetFootprints()}
    for p in design.parts:
        if p.get('ref') in by_ref:
            B.fp[p['ref']] = by_ref[p['ref']]
            if p.get('tag'):
                B.fp[p['tag']] = by_ref[p['ref']]
    for ref, fp in by_ref.items():
        B.fp.setdefault(ref, fp)
    write_mech(B)


def main():
    if '--mech-only' in sys.argv:
        return mech_only()
    b = new_board()
    B = Board(b)
    add_parts(B, symbol_uuids())
    place(B)
    outline(B)
    silk(B)
    tidy_refs(B)
    hole_keepouts(B)
    check_placement(B)
    if '--place-only' not in sys.argv:
        import route_board
        route_board.run(B, W, H, UX, HOLES, HOLE_KEEP,
                        out=os.path.join(OUT, 'out', 'pair_paths.json'))
    pcbnew.SaveBoard(PCB, b)
    set_rules()
    write_mech(B)
    print('saved', PCB, len(list(b.GetFootprints())), 'footprints', len(b.GetTracks()), 'tracks/vias')


def run_main(fn):
    """Run fn and leave with os._exit: KiCad's bundled Python can segfault in its own teardown
    after pcbnew has been used (macOS then shows a 'Python quit unexpectedly' dialog)."""
    import traceback
    code = 0
    try:
        fn()
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
            code = 1
        else:
            code = e.code or 0
    except BaseException:
        traceback.print_exc()
        code = 1
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


if __name__ == '__main__':
    run_main(main)
