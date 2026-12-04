"""Measure the 3D bodies in the exported STEP and write them into out/mech.json.

gen_pcb.py writes out/mech.json with model boxes worked out from each part's own STEP file
(vertex extents, which can be a few tenths of a millimetre off in x / y).  This script reads the
assembled board, out/usb_switch.step, as exported by tools/export_fab.sh, and replaces those
boxes with the exact extents of the solids KiCad placed: the USB-C, every Type-A port, every key
switch, the tallest other part on top and the deepest point below the board.

Runs in FreeCAD's headless Python (export_fab.sh calls it when FreeCAD is installed):

    freecadcmd tools/step_boxes.py           (from the project folder)

Frame as in mech.json: board corner origin, x right, y toward the front, z = 0 on the plane the
parts sit on (the top of the board), heights in mm above it; a model_box is
[xmin, ymin, zmin, xmax, ymax, zmax].
"""
import json
import os

import FreeCAD  # noqa: F401  (sets up the OCC bindings)
import Import

ROOT = os.environ.get('PROJECT', os.getcwd())
STEP = os.path.join(ROOT, 'out', 'usb_switch.step')
MECH = os.path.join(ROOT, 'out', 'mech.json')


def main():
    m = json.load(open(MECH))
    doc = FreeCAD.newDocument('board')
    Import.insert(STEP, doc.Name)
    feats = [o for o in doc.Objects if o.TypeId == 'Part::Feature' and not o.Shape.isNull()]
    board = max(feats, key=lambda o: o.Shape.BoundBox.XLength * o.Shape.BoundBox.YLength)
    bb = board.Shape.optimalBoundingBox(False, False)
    x0, y0 = bb.XMin, bb.YMax                  # board corner (STEP y is up = toward the back)
    parts = [o for o in feats if o is not board]
    seat = sorted(round(o.getGlobalPlacement().Base.z, 4) for o in parts)[len(parts) // 2]
    thick = m['board']['thickness']

    boxes = []
    for o in parts:
        sh = o.Shape.copy()
        sh.Placement = o.getGlobalPlacement()
        for s in sh.Solids or [sh]:
            b = s.optimalBoundingBox(False, False)
            boxes.append((b.XMin - x0, y0 - b.YMax, b.XMax - x0, y0 - b.YMin,
                          b.ZMin - seat, b.ZMax - seat))

    r3 = lambda v: round(v, 3)
    used = set()

    def measure(body):
        ax, ay, bx, by = body
        hit = [i for i, b in enumerate(boxes)
               if ax - 1 <= (b[0] + b[2]) / 2 <= bx + 1 and ay - 1 <= (b[1] + b[3]) / 2 <= by + 1
               and b[5] > 1.0]
        used.update(hit)
        sel = [boxes[i] for i in hit]
        return [r3(min(b[0] for b in sel)), r3(min(b[1] for b in sel)), r3(min(b[4] for b in sel)),
                r3(max(b[2] for b in sel)), r3(max(b[3] for b in sel)), r3(max(b[5] for b in sel))]

    c = m['usb_c']
    c['model_box'] = mb = measure(c['body'])
    c['height'], c['back_edge_overhang'] = mb[5], r3(max(0.0, -mb[1]))
    for p in m['ports']:
        p['model_box'] = mb = measure(p['housing'])
        p['height'] = mb[5]
    for k in m['keys']:
        k['model_box'] = mb = measure(k['body'])
        k['height'] = mb[5]
    def extreme(entry, cands, key):
        # several parts can share the extreme (identical packages): keep the one gen_pcb.py
        # named if it is among them, else drop the name and give only the location
        best = key(min(cands, key=key))
        tied = [b for b in cands if abs(key(b) - best) < 0.01]
        ctr = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        ax, ay = entry.get('at') or ctr(tied[0])
        b = min(tied, key=lambda b: (ctr(b)[0] - ax) ** 2 + (ctr(b)[1] - ay) ** 2)
        if (ctr(b)[0] - ax) ** 2 + (ctr(b)[1] - ay) ** 2 > 4.0:
            entry['ref'] = None
        entry['at'] = [r3(ctr(b)[0]), r3(ctr(b)[1])]
        if len(tied) > 1:
            entry['shared_by'] = len(tied)
        return b

    rest = [b for i, b in enumerate(boxes) if i not in used and b[4] > -0.5]
    hi = m['max_height_other_top_parts']
    tall = extreme(hi, rest, lambda b: -b[5])
    hi['height'] = r3(tall[5])
    lo = m['max_protrusion_below_board']
    low = extreme(lo, boxes, lambda b: b[4])
    lo.update({'depth': r3(-low[4] - thick),
               'note': 'below the bottom surface (through-hole pins), board taken as %.2f mm'
                       % thick})
    m['model_boxes_from'] = ('out/usb_switch.step: exact extents of the placed solids, z from the '
                             'plane the parts sit on (STEP z %.4f)' % seat)
    json.dump(m, open(MECH, 'w'), indent=1)
    print('step_boxes: usb-c z %.2f..%.2f, ports z %.2f..%.2f, keys z %.2f..%.2f, tallest other '
          '%.2f, deepest %.2f below the board -> %s' % (
              c['model_box'][2], c['model_box'][5], m['ports'][0]['model_box'][2],
              m['ports'][0]['model_box'][5], m['keys'][0]['model_box'][2],
              m['keys'][0]['model_box'][5], tall[5], -low[4] - thick, os.path.relpath(MECH, ROOT)))


main()
