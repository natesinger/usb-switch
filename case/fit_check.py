#!/usr/bin/env python3
"""
Mechanical fit check: the case parts and keycaps against every solid in the board's STEP export.

    /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd case/fit_check.py
    CASE_STYLE=float /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd case/fit_check.py

Needs out/usb_switch.step (tools/export_fab.sh) and the style's case parts (case/build_case.py).
Writes fit_report.txt next to the parts and exits non-zero if any check fails:
  * the STEP is the board the case was built from (same outline)
  * alignment, measured on the STEP solids: every switch centred in its plate hole, every USB-A
    receptacle (its shell measured) centred in its deck opening, the USB-C in its back-wall
    opening, every LED under its light pipe
  * assembly: the lid lowered straight down over the soldered board clears every switch, USB-A
    receptacle and the USB-C all the way down
  * USB-C: the opening hugs the receptacle shell, and a plug with the largest overmold seats fully
  * keys reach full depth: each cap can travel past the switch's bottom-out without touching the
    switch housing or the case
  * no case part touches the board or any component (lid, base, lettering, liners, light pipes)
  * the light funnels come down to the board with nothing in their way
  * keycaps clear the case at rest and fully pressed, and seat on the switch's slider
  * USB-A receptacle tops at or above the deck so plugs seat
  * screws: thread engagement in each heat-set insert
"""
import json
import os
import sys

import FreeCAD
import Part
from FreeCAD import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.case_import_only = True
import build_case as BC       # noqa: E402  (re-uses its parameters and board data; does not rebuild)

OUT = BC.OUT
lines, fails = [], []


def log(ok, msg):
    s = ('PASS ' if ok else 'FAIL ') + msg
    lines.append(s)
    print(s)
    if not ok:
        fails.append(msg)


def note(msg):
    lines.append('     ' + msg)
    print('     ' + msg)


def board_xy(p):
    return (p.x, -p.y)


note('style %s: %s' % (BC.STYLE_NAME, BC.STYLE['title']))
T = BC.BT
step = Part.read(os.environ.get('BOARD_STEP') or os.path.join(ROOT, 'out', 'usb_switch.step'))
solids = list(step.Solids)
pcb = max(solids, key=lambda s: s.BoundBox.XLength * s.BoundBox.YLength)
pb = pcb.BoundBox
off = Vector(-pb.XMin, -pb.YMax, -(pb.ZMin + T))
for s in solids:
    s.translate(off)
pcb_bb = pcb.BoundBox
same = abs(pcb_bb.XLength - BC.BW) < 0.05 and abs(pcb_bb.YLength - BC.BH) < 0.05
log(same, 'board STEP is %.2f x %.2f mm, case built for %.2f x %.2f (from the .kicad_pcb)'
    % (pcb_bb.XLength, pcb_bb.YLength, BC.BW, BC.BH))
if not same:
    note('the STEP is stale: run tools/export_fab.sh after regenerating the board')
parts = [s for s in solids if s is not pcb]

# interference and clearance use the lid without its lettering pockets (they only remove material from
# the top surface, so they cannot cause a clash) - far fewer faces, so the booleans are quick
lid_full = Part.read(os.path.join(OUT, 'lid.step'))
lid = BC.lid()
log(abs(lid_full.BoundBox.XLength - lid.BoundBox.XLength) < 0.01 and abs(lid.Volume - lid_full.Volume) < 0.02 * lid.Volume,
    'exported lid.step matches the current parameters (%.1f vs %.1f cm3)' % (lid_full.Volume / 1000, lid.Volume / 1000))
base = Part.read(os.path.join(OUT, 'base.step'))
inlay = Part.read(os.path.join(OUT, 'inlay.step'))
caps = Part.read(os.path.join(OUT, 'keycaps.step'))
caps_dn = Part.read(os.path.join(OUT, 'keycaps_pressed.step'))
pj = json.load(open(os.path.join(OUT, 'parts.json')))
lenses = {l['name']: Part.read(os.path.join(OUT, 'lens_%s.step' % l['name'])) for l in pj['lenses']}
liner = Part.read(os.path.join(OUT, 'liner.step')) if os.path.exists(os.path.join(OUT, 'liner.step')) \
    and BC.COL['liner'] else None


def near(x, y, r, zmin=None, zmax=None):
    """STEP solids whose bounding-box centre is within r of (x, y) in board coordinates."""
    out = []
    for o in parts:
        c = o.BoundBox.Center
        if abs(c.x - x) <= r and abs(-c.y - y) <= r:
            if zmin is not None and o.BoundBox.ZMax < zmin:
                continue
            if zmax is not None and o.BoundBox.ZMax > zmax:
                continue
            out.append(o)
    return out


def union_bb(objs):
    bb = FreeCAD.BoundBox()
    for o in objs:
        bb.add(o.BoundBox)
    return bb


# 1. alignment, measured on the board's own 3D models
note('--- alignment (STEP solids vs case openings) ---')
for k in BC.KEYS:
    # the slider: the part of the switch that rises above the housing
    sl = [o for o in near(k['x'], k['y'], 6.0, zmin=13.0) if o.BoundBox.XLength < 12 and o.BoundBox.YLength < 12]
    hs = [o for o in near(k['x'], k['y'], 6.0, zmin=8.0) if 13.0 < o.BoundBox.XLength < 16.5]
    if not sl and not hs:
        log(False, 'switch %s: no MX switch model found at x %.1f y %.1f' % (k['name'], k['x'], k['y']))
        continue
    bb = union_bb(hs or sl)
    cx, cy = bb.Center.x, -bb.Center.y
    d = max(abs(cx - k['x']), abs(cy - k['y']))
    log(d < 0.3, 'switch %s centred in its plate hole and keycap: off by %.2f mm (x %.2f, y %.2f)'
        % (k['name'], d, cx - k['x'], cy - k['y']))
fw, fd = BC.PORT_SHELL
for p in BC.M['ports']:
    cxo, cyo = (p['x0'] + p['x1']) / 2, (p['y0'] + p['y1']) / 2
    rec = [o for o in near(cxo, cyo, 6.0, zmin=BC.DECK_Z - 2.0) if o.BoundBox.ZMax < 16.0]
    if not rec:
        log(False, 'USB-A %s: no receptacle model found under its opening' % p['name'])
        continue
    o = max(rec, key=lambda s: (round(s.BoundBox.XLength, 1), s.BoundBox.ZMax))      # the metal shell
    top = o.BoundBox.ZMax
    # the shell's outline over the top 0.25 mm
    bb = o.common(Part.makeBox(400, 400, 0.2, Vector(-100, -300, top - 0.25))).BoundBox
    dx, dy = bb.Center.x - cxo, -bb.Center.y - cyo
    log(abs(bb.XLength - fw) < 0.1 and abs(bb.YLength - fd) < 0.1,
        'USB-A %s shell measured %.2f x %.2f mm; the case is built for %.2f x %.2f (PORT_SHELL)'
        % (p['name'], bb.XLength, bb.YLength, fw, fd))
    gx = BC.PORT_CLR + (fw - bb.XLength) / 2 - abs(dx)
    gy = BC.PORT_CLR + (fd - bb.YLength) / 2 - abs(dy)
    log(abs(dx) < 0.2 and abs(dy) < 0.2 and min(gx, gy) >= 0.2,
        'USB-A %s centred in its opening: off by x %.2f y %.2f mm, %.2f / %.2f mm round the shell per side'
        % (p['name'], dx, dy, gx, gy))
    log(top >= BC.DECK_Z - 0.01, 'USB-A %s: receptacle top %.2f mm vs deck %.2f (a plug seats fully)'
        % (p['name'], top, BC.DECK_Z))
u = BC.M['usb_c']
# the receptacle shell can come through as one solid or as two halves: combine what sits at the back
# edge around the connector's x
usbc = [o for o in parts if o.BoundBox.YMax > -1.5 and o.BoundBox.ZMax > 2.0 and o.BoundBox.XLength < 11.0
        and abs(o.BoundBox.Center.x - u['x']) < 6.0 and o.Volume > 1.0]
if usbc and 7.5 < Part.Compound(usbc).BoundBox.XLength < 11.0:
    o = Part.Compound(usbc)
    bb = o.BoundBox
    face = -bb.YMax                                     # receptacle front face, board y
    z0, z1 = max(bb.ZMin, 0.0), bb.ZMax                 # shell above the board (its legs go through it)
    shw, shh = bb.XLength, z1 - z0
    dx, dz = bb.Center.x - u['x'], (z0 + z1) / 2 - u['z_centre']
    log(abs(dx) < 0.2 and abs(dz) < 0.2, 'USB-C centred in its opening: off by x %.2f z %.2f mm' % (dx, dz))
    # the opening, measured: the lid's section in a plane across the wall in front of the receptacle
    yp = face - (BC.PLUG_C_GAP - BC.PLUG_C_MARGIN) / 2 - 0.15
    sec = [w for w in lid.slice(Vector(0, 1, 0), -yp) if w.isClosed()]
    holes = [w for w in sec if w.BoundBox.XMin < u['x'] < w.BoundBox.XMax
             and w.BoundBox.ZMin < u['z_centre'] < w.BoundBox.ZMax and w.BoundBox.XLength < 20]
    if holes:
        hb = min(holes, key=lambda w: w.BoundBox.XLength * w.BoundBox.ZLength).BoundBox
        sides = [u['x'] - shw / 2 + dx - hb.XMin, hb.XMax - (u['x'] + shw / 2 + dx),
                 z0 - hb.ZMin, hb.ZMax - z1]
        log(min(sides) >= 0.15 and max(sides) <= 0.45,
            'USB-C opening hugs the receptacle: %.2f x %.2f mm round a %.2f x %.2f mm shell, %.2f to %.2f mm a side'
            % (hb.XLength, hb.ZLength, shw, shh, min(sides), max(sides)))
    else:
        log(False, 'USB-C: no opening found in the back wall in front of the receptacle')
    # a fully mated plug: its overmold front stays PLUG_C_GAP in front of the receptacle (GCT drawing).
    # The largest overmold must not touch the case, and the plug's metal shell must pass the opening.
    pw, ph = BC.PLUG_C
    floor = BC.M['usb_c'].get('face_y', 0.0) - (BC.PLUG_C_GAP - BC.PLUG_C_MARGIN)
    # the overmold as a square-cornered block (worst case: real ones are rounded), fully in
    env = Part.makeBox(pw, 30.0, ph, Vector(u['x'] - pw / 2, -(face - BC.PLUG_C_GAP), u['z_centre'] - ph / 2))
    d_env = min(lid.distToShape(env)[0], base.distToShape(env)[0])
    log(d_env >= 0.2, 'USB-C: the largest plug overmold (%.2f x %.2f mm, square corners) goes fully in and clears '
        'the case by %.2f mm; its front stops %.2f mm short of the case face round the opening'
        % (pw, ph, d_env, BC.PLUG_C_GAP - (face - floor)))
    # the plug's metal shell: an obround 8.25 x 2.40 mm (USB Type-C), taken 0.05 mm over size, across the
    # PLUG_C_GAP between the receptacle face and the overmold
    sw, sh = 8.30, 2.45
    plug = BC.end_profile_solid(BC.usbc_rect(u['x'], u['z_centre'], sw, sh), [sh / 2 - 0.02] * 4,
                                face - BC.PLUG_C_GAP, face)
    d_plug = lid.distToShape(plug)[0]
    log(d_plug >= 0.3, "USB-C: the plug's metal shell (%.2f x %.2f mm obround) passes the slot with %.2f mm all round"
        % (sw, sh, d_plug))
    note('USB-C receptacle face %.2f mm behind the case face round the opening, %.2f mm behind the back wall'
         % (face - floor, face - BC.Y0))
else:
    log(False, 'USB-C receptacle not found in the STEP')
for name, s in lenses.items():
    c = s.BoundBox.Center
    cand = [o for o in parts if abs(o.BoundBox.Center.x - c.x) < 1.5 and abs(o.BoundBox.Center.y - c.y) < 1.5
            and o.BoundBox.ZMax < 1.5]
    if not cand:
        log(False, 'light pipe %s: no LED found under it' % name)
        continue
    led = min(cand, key=lambda o: (o.BoundBox.Center - Vector(c.x, c.y, o.BoundBox.Center.z)).Length)
    off_c = ((led.BoundBox.Center.x - c.x) ** 2 + (led.BoundBox.Center.y - c.y) ** 2) ** 0.5
    gap = s.BoundBox.ZMin - led.BoundBox.ZMax
    log(off_c < 0.3 and 0.2 <= gap <= 1.0,
        'light pipe %s over its LED: %.2f mm above it, %.2f mm off centre' % (name, gap, off_c))

# each key LED window sits in solid lid material, clear of the key well and its rim chamfer (or the switch
# holes): measured from the lens head's bore, the widest part of the window, to the solids cut for the well
if BC.WELL_STYLE == 'well':
    wx0, wy0, wx1, wy1 = BC.WELL
    well_cut = BC.loft_pocket(wx0, wy0, wx1, wy1, BC.WELL_R, BC.FRAME_Z, BC.FRAME_Z - BC.PLATE_TOP, 0.0).fuse(
        BC.rim_chamfer(wx0, wy0, wx1, wy1, BC.WELL_R, BC.FRAME_Z))
    what = 'key well and its rim chamfer'
else:
    well_cut = Part.Compound([BC.prism(k['x'] - BC.SW_HOLE / 2, k['y'] - BC.SW_HOLE / 2, k['x'] + BC.SW_HOLE / 2,
                                       k['y'] + BC.SW_HOLE / 2, 0.5, BC.FRAME_Z - BC.TOP - 1, BC.FRAME_Z + 1)
                              for k in BC.KEYS])
    what = 'switch holes'
led_top = {l['name']: t for l, t in BC.LEDS_ALL}
for led in BC.M['key_leds']:
    x, y, top = led['x'], led['y'], led_top[led['name']]
    head = BC.cyl(x, y, BC.PIPE_HEAD_D + BC.PIPE_FIT, top - BC.PIPE_HEAD_T, top + 1)
    wall = head.distToShape(well_cut)[0] if not head.common(well_cut).Volume > 1e-6 else -1.0
    log(wall >= 0.6, 'LED window %s: %.2f mm of wall between it and the %s (>= 0.6)' % (led['name'], wall, what))

# keycap stems: the exported caps really have the stem the parameters say. Its wall past each end of the cross
# socket is thinner than JLC3DP's 1.0 mm for full-colour resin, but a wider stem hits the switch's top housing
# when pressed (the full-depth test below)
note('keycap stem %.1f mm: %.2f mm of wall past each end of the cross socket'
     % (BC.STEM_D, BC.STEM_D / 2 - BC.CROSS_L / 2))
sb = BC.CAP_SKIRT_Z + BC.STEM_INSET
for k in BC.KEYS:
    x, y = k['x'], k['y']
    ring = BC.cyl(x, y, BC.STEM_D - 0.1, sb + 0.5, sb + BC.SOCKET_DEPTH - 0.5)
    for a, b in ((BC.CROSS_L, BC.CROSS_W), (BC.CROSS_W, BC.CROSS_L)):
        ring = ring.cut(BC.prism(x - a / 2, y - b / 2, x + a / 2, y + b / 2, 0, sb, sb + BC.SOCKET_DEPTH))
    missing = ring.cut(caps).Volume
    log(missing < 0.01, 'keycap %s in keycaps.step has the full %.1f mm stem (%.3f mm3 missing)'
        % (k['name'], BC.STEM_D, missing))

# 2. nothing touches the board or its parts
def overlaps(a, others, tol=1e-3):
    hits = []
    ab = a.BoundBox
    for o in others:
        bb = o.BoundBox
        if not ab.intersect(bb):
            continue
        # quick reject: does the part's bounding box touch the shape at all?
        try:
            box = Part.makeBox(max(bb.XLength, 1e-3), max(bb.YLength, 1e-3), max(bb.ZLength, 1e-3),
                               Vector(bb.XMin, bb.YMin, bb.ZMin))
            if a.common(box).Volume <= tol:
                continue
            v = a.common(o).Volume
        except Exception:
            v = -1
        if v > tol or v < 0:
            hits.append((v, bb.Center, bb))
    return hits


def describe(hits, n=6):
    for v, c, bb in sorted(hits, key=lambda h: -h[0])[:n]:
        x, y = board_xy(c)
        note('overlap %.3f mm3 with a part at x %.1f y %.1f (%.1f x %.1f x %.1f mm, z %.1f..%.1f)'
             % (v, x, y, bb.XLength, bb.YLength, bb.ZLength, bb.ZMin, bb.ZMax))


note('--- interference ---')
for name, shape in (('lid', lid), ('base', base), ('lettering', inlay)):
    h = overlaps(shape, parts + [pcb])
    log(not h, '%s does not touch the board or any part (%d solids checked)' % (name, len(parts) + 1))
    describe(h)
for name, s in lenses.items():
    h = overlaps(s, parts + [pcb])
    log(not h, 'light pipe %s does not touch any part' % name)
    describe(h)

# light funnels: each tube's bottom ring, FUNNEL_Z0 above the board, must be free of parts
for led, top in BC.LEDS_ALL:
    x, y = led['x'], led['y']
    ring = BC.cyl(x, y, BC.TUBE_D, 0.0, BC.FUNNEL_Z0 + 0.05).cut(BC.cyl(x, y, BC.PIPE_D + BC.PIPE_FIT, -1, 1))
    h = overlaps(ring, parts, tol=1e-4)
    log(not h, 'light funnel %s reaches %.2f mm above the board with no part in its way'
        % (led['name'], BC.FUNNEL_Z0))
    describe(h, 3)

near_parts = []
for o in parts:
    bb = o.BoundBox
    if bb.ZMax > 5.0:          # receptacles, switches, USB-C shell: checked above
        continue
    if not lid.BoundBox.intersect(bb):
        continue
    near_parts.append((lid.distToShape(o)[0], o))
if near_parts:
    d, o = min(near_parts, key=lambda t: t[0])
    x, y = board_xy(o.BoundBox.Center)
    log(d >= 0.15, 'lid clears every low part by >= 0.15 mm (closest %.2f mm, at x %.1f y %.1f)' % (d, x, y))

# the USB-A row is held from both sides: base ribs under the board, pads under each sleeve over it
note('--- USB-A row support ---')
for yc in BC.rib_lines():
    sec = base.common(Part.makeBox(1.0, BC.RIB_W - 0.2, 10, Vector(69.5, -(yc + BC.RIB_W / 2 - 0.1), -T - 6)))
    gap = -T - sec.BoundBox.ZMax if sec.Volume > 0 else -1
    log(0.05 <= gap <= 0.3, 'base rib along y %.2f: %.2f mm under the board' % (yc, gap))
tails = [o for o in parts if o.BoundBox.ZMin < -T - 0.05]
ribs = Part.Compound([BC.prism(BC.IX0, yc - BC.RIB_W / 2, BC.IX1, yc + BC.RIB_W / 2, 0.0, BC.BASE_Z0 + BC.FLOOR,
                               -T - BC.RIB_GAP) for yc in BC.rib_lines()])
d, o = min(((ribs.distToShape(o)[0], o) for o in tails), key=lambda t: t[0])
x, y = board_xy(o.BoundBox.Center)
log(d >= 1.4, 'the ribs stay >= 1.4 mm from every pin tail under the board, clear of its pad and solder '
    '(closest %.2f mm, at x %.1f y %.1f)' % (d, x, y))
for p in BC.M['ports']:
    cx, cy = (p['x0'] + p['x1']) / 2, (p['y0'] + p['y1']) / 2
    low = lid.common(Part.makeBox(20, 14, 2.5, Vector(cx - 10, -(cy + 7), 0)))
    gap = low.BoundBox.ZMin if low.Volume > 0 else -1
    log(0.05 <= gap <= 0.3, 'USB-A %s: the pads under its sleeve stop %.2f mm above the board' % (p['name'], gap))

# the lid goes on last, lowered straight down over the soldered board: every part must clear the lid all the way
# down, not only where it ends up. Each tall part is swept downward (its horizontal sections extruded down);
# the lid must stay clear of that sweep.
def down_sweep(objs, z_lo=0.0, step=0.1):
    prisms = []
    for o in objs:
        bb = o.BoundBox
        env = None
        z = bb.ZMax - 0.02
        while z > max(bb.ZMin, z_lo):
            try:
                ws = [w for w in o.slice(Vector(0, 0, 1), z) if w.isClosed()]
            except Exception:
                ws = []
            if ws:
                wb = FreeCAD.BoundBox()
                for w in ws:
                    wb.add(w.BoundBox)
                if env is None or wb.XMin < env.XMin - 0.01 or wb.XMax > env.XMax + 0.01 \
                        or wb.YMin < env.YMin - 0.01 or wb.YMax > env.YMax + 0.01:
                    for w in ws:
                        try:
                            prisms.append(Part.Face(w).extrude(Vector(0, 0, z_lo - z)))
                        except Exception:
                            b = w.BoundBox
                            prisms.append(Part.makeBox(max(b.XLength, 1e-3), max(b.YLength, 1e-3), z - z_lo,
                                                       Vector(b.XMin, b.YMin, z_lo)))
                    if env is None:
                        env = FreeCAD.BoundBox(wb)
                    else:
                        env.add(wb)
            z -= step
    return Part.Compound(prisms) if prisms else None


note('--- assembly: the lid lowered over the soldered board ---')
groups = [('switch %s' % k['name'], near(k['x'], k['y'], 9.0, zmin=2.0)) for k in BC.KEYS]
groups += [('USB-A %s' % p['name'], [o for o in near((p['x0'] + p['x1']) / 2, (p['y0'] + p['y1']) / 2, 6.0,
                                                     zmin=BC.DECK_Z - 2.0) if o.BoundBox.ZMax < 16.0])
           for p in BC.M['ports']]
groups.append(('USB-C', usbc))
for name, objs in groups:
    sw = down_sweep(objs) if objs else None
    if sw is None:
        log(False, '%s: nothing found to sweep' % name)
        continue
    d = lid.distToShape(sw)[0]
    log(d >= 0.2, '%s: the lid clears it all the way down by %.2f mm (>= 0.2)' % (name, d))

# 3. keycaps
note('--- keycaps (%s profile) ---' % BC.CAP_PROFILE)
d_rest = lid.distToShape(caps)[0]
d_dn = lid.distToShape(caps_dn)[0]
log(d_rest >= 0.4, 'keycaps at rest clear the case by %.2f mm (>= 0.4)' % d_rest)
log(d_dn >= 0.4, 'keycaps fully pressed (%.0f mm) clear the case by %.2f mm (>= 0.4)' % (BC.TRAVEL, d_dn))
h = overlaps(caps, parts, tol=0.01)
# the cross of the slider sits inside each keycap's socket on purpose; anything else is a clash
real = [x for x in h if x[2].XLength > 12 or x[2].ZMax < BC.CAP_SKIRT_Z]
log(not real, 'keycaps at rest touch nothing on the board except the slider cross in their socket')
describe(real)
stem_tops = []
for k in BC.KEYS:
    sl = near(k['x'], k['y'], 5.0, zmin=13.0)
    if sl:
        stem_tops.append(max(o.BoundBox.ZMax for o in sl))
if stem_tops:
    st = max(stem_tops)
    socket_top = BC.CAP_SKIRT_Z + BC.STEM_INSET + BC.SOCKET_DEPTH
    log(socket_top >= st + 0.1, 'switch slider top %.2f mm; keycap socket reaches %.2f mm, so each cap seats on the '
        'slider shoulder' % (st, socket_top))
# full depth: push each cap down until it touches something rigid (the switch's two housings or the case;
# the slider, spring and contact leaves move with the key). The switch itself bottoms out at TRAVEL.
# The switch that was ordered (CPG151101D06) is not the model's: its datasheet gives a total travel of
# 4.0 +-0.4, and a slider top 11.0 +-0.15 (housing) + 4.0 +0.1/-0.3 (above it) over the board, against the
# model's 15.5. So it can travel 0.4 further, and sit up to 0.95 lower relative to the case.
SW_TRAVEL_MAX = 4.4
SW_LOWER = BC.MX_STEM_TOP - (11.0 - 0.15 + 4.0 - 0.3)


def free_travel(cap, obst):
    lo, hi = 0.0, 8.0
    for _ in range(12):
        mid = (lo + hi) / 2
        if cap.translated(Vector(0, 0, -mid)).distToShape(obst)[0] > 1e-3:
            lo = mid
        else:
            hi = mid
    return lo


for k in BC.KEYS:
    sw = near(k['x'], k['y'], 9.0, zmin=2.0)
    if not sw:
        continue
    slider = max(sw, key=lambda o: o.BoundBox.ZMax)
    rigid = Part.Compound(sorted([o for o in sw if o is not slider], key=lambda o: -o.Volume)[:2])
    cap = Part.Compound([o for o in caps.Solids if abs(o.BoundBox.Center.x - k['x']) < 6
                         and abs(-o.BoundBox.Center.y - k['y']) < 8])
    lid_k = lid.common(Part.makeBox(30, 30, 30, Vector(k['x'] - 15, -k['y'] - 15, -3)))
    obst = Part.Compound([rigid, lid_k])
    lo = free_travel(cap, obst)
    full = cap.translated(Vector(0, 0, -BC.TRAVEL))
    dh, dc = full.distToShape(rigid)[0], full.distToShape(lid_k)[0]
    log(lo >= BC.TRAVEL + 0.3 and min(dh, dc) >= 0.3,
        'key %s reaches full depth: the cap could go %.2f mm before touching anything (the switch stops at %.1f); '
        'fully pressed it is %.2f mm from the switch housing and %.2f mm from the case'
        % (k['name'], lo, BC.TRAVEL, dh, dc))
    # the real switch: up to SW_TRAVEL_MAX of travel, from up to SW_LOWER lower down
    lo_c = free_travel(cap.translated(Vector(0, 0, -SW_LOWER)), lid_k)
    deep = cap.translated(Vector(0, 0, -SW_TRAVEL_MAX))
    dh2, dc2 = deep.distToShape(rigid)[0], deep.translated(Vector(0, 0, -SW_LOWER)).distToShape(lid_k)[0]
    log(lo >= SW_TRAVEL_MAX + 0.3 and lo_c >= SW_TRAVEL_MAX + 0.3 and min(dh2, dc2) >= 0.3,
        'key %s on the ordered switch (travel up to %.1f, sitting up to %.2f lower): %.2f mm of travel before the '
        'switch housing and %.2f before the case; at %.1f it is %.2f mm from the housing and %.2f from the case'
        % (k['name'], SW_TRAVEL_MAX, SW_LOWER, lo, lo_c, SW_TRAVEL_MAX, dh2, dc2))
cap_top = (caps.optimalBoundingBox(False, False) if hasattr(caps, 'optimalBoundingBox') else caps.BoundBox).ZMax
note('keycap tops %.1f mm above the board, %.1f mm above the key area' % (cap_top, cap_top - BC.FRAME_Z))

# 4. screws
note('--- mounting ---')
hole_ok = all(pcb.BoundBox.isInside(Vector(hx, -hy, -T / 2)) for hx, hy in BC.M['holes']['at'])
log(hole_ok, 'mounting holes inside the board outline')
screw_len = BC.SCREW_LEN
tip = BC.BASE_Z0 + screw_len          # countersunk: the head is flush with the bottom
for hx, hy in BC.M['holes']['at']:
    depth = BC.insert_depth(hy)
    log(2.5 <= tip <= depth - 0.3,
        'M3 x %g countersunk at (%.1f, %.1f): tip %.2f mm into a %.1f mm insert pocket (insert <= %.1f mm long)'
        % (screw_len, hx, hy, tip, depth, depth - 0.3))
# feet: one straight over each screw head, on the flat of the bottom, and no other recesses
zb = BC.BASE_Z0
bottoms = [f for f in base.Faces if abs(f.BoundBox.ZMax - zb) < 1e-3 and abs(f.BoundBox.ZMin - zb) < 1e-3]
if bottoms:
    bf = max(bottoms, key=lambda f: f.Area)
    log(len(bf.Wires) - 1 == len(BC.M['holes']['at']),
        'bottom face has %d openings: the %d screw holes and nothing else' % (len(bf.Wires) - 1, len(BC.M['holes']['at'])))
    over = (BC.FOOT_D - BC.CSK_D) / 2
    for fx, fy in BC.feet():
        to_edge = Part.Vertex(Vector(fx, -fy, zb)).distToShape(bf.OuterWire)[0]
        log(to_edge >= BC.FOOT_D / 2 + 0.3 and over >= 0.4,
            'foot over the screw at (%.1f, %.1f): the %.1f mm foot covers the %.1f mm countersink (%.2f mm overlap) '
            'and stays %.2f mm inside the flat of the bottom' % (fx, fy, BC.FOOT_D, BC.CSK_D, over, to_edge - BC.FOOT_D / 2))
else:
    log(False, 'base bottom face not found')
note('board clamped between base standoffs (top z %.2f) and lid pillars (bottom z 0.00)' % (-T))

# 5. outline
_u = lid.fuse(base)
bb = _u.optimalBoundingBox(False, False) if hasattr(_u, 'optimalBoundingBox') else _u.BoundBox
note('case outside: %.1f x %.1f x %.1f mm; with keycaps %.1f mm tall' % (
    bb.XLength, bb.YLength, bb.ZLength, max(bb.ZMax, cap_top) - bb.ZMin))
with open(os.path.join(OUT, 'fit_report.txt'), 'w') as f:
    f.write('\n'.join(lines) + '\n')
print('%d checks failed' % len(fails))
sys.stdout.flush()
os._exit(1 if fails else 0)
