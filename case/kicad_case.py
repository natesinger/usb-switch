#!/usr/bin/env python3
"""
Show the case in KiCad: adds (or replaces) a board-only footprint CASE1 in usb_switch.kicad_pcb with
  * the lid (semi-transparent), base and keycaps as 3D models (case/out/*.wrl), so the 3D viewer
    shows the board inside its case
  * the case outline and the lid lettering on User.Drawings, so the PCB editor shows where every
    label lands relative to the board's parts
CASE1 has no pads and is excluded from the BOM, position files and netlist; DRC does not see it.

    python3 case/kicad_case.py [style]        # default: the style in case/out/

Run after tools/gen_pcb.py (which rewrites the board file) and case/build_case.py.
"""
import json
import os
import re
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, HERE)

PCB = os.path.join(ROOT, 'usb_switch.kicad_pcb')
LID_OPACITY = 0.45


def svg_paths(path):
    """Polylines from artwork.svg (case coordinates, mm from the case's back-left corner)."""
    txt = open(path).read()
    polys = []
    for d in re.findall(r'<path d="([^"]+)"', txt):
        for sub in d.split('Z'):
            pts = re.findall(r'(-?[\d.]+),(-?[\d.]+)', sub)
            if len(pts) >= 3:
                polys.append([(float(a), float(b)) for a, b in pts])
    m = re.search(r'<rect x="0" y="0" width="([\d.]+)" height="([\d.]+)" rx="([\d.]+)"', txt)
    return polys, (float(m.group(1)), float(m.group(2)), float(m.group(3))) if m else None


def main(style=None):
    out = os.path.join(HERE, 'out') if not style or style == 'studio' else os.path.join(HERE, 'out', 'variants', style)
    pj = json.load(open(os.path.join(out, 'parts.json')))
    src = open(PCB).read()
    # board outline's back-left corner in KiCad coordinates
    import sexp
    tree = sexp.parse(src)[0]
    xs, ys = [], []
    for it in tree:
        if isinstance(it, list) and it and str(it[0]).startswith('gr_'):
            lay = sexp.find(it, 'layer')
            if lay and str(lay[1]) == 'Edge.Cuts':
                for key in ('start', 'end', 'mid', 'center'):
                    p = sexp.find(it, key)
                    if p:
                        xs.append(float(p[1]))
                        ys.append(float(p[2]))
    ox, oy = min(xs), min(ys)
    # remove an earlier CASE1
    start = src.find('(property "Reference" "CASE1"')
    if start >= 0:
        fp0 = src.rfind('(footprint ', 0, start)
        depth, i = 0, fp0
        while True:
            c = src[i]
            if c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
                if depth == 0:
                    break
            i += 1
        src = src[:fp0].rstrip() + '\n' + src[i + 1:].lstrip('\n')

    rel = os.path.relpath(out, ROOT)
    lines = []
    # case outline (case coordinates: x from the case's left outside, y from its back outside)
    polys, rect = svg_paths(os.path.join(out, 'artwork.svg'))
    cx0 = -0.3 - 2.0          # case outside relative to the board's back-left corner (GAP + WALL)
    cy0 = -0.3 - 2.0
    W, H, R = rect
    to_b = lambda p: (cx0 + p[0], cy0 + p[1])
    lines.append('\t\t(fp_rect (start %.3f %.3f) (end %.3f %.3f) (stroke (width 0.15) (type dash)) (fill no) '
                 '(layer "Dwgs.User") (uuid "%s"))' % (cx0, cy0, cx0 + W, cy0 + H, uuid.uuid4()))
    for poly in polys:
        pts = [to_b(p) for p in poly]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            if abs(a[0] - b[0]) + abs(a[1] - b[1]) < 1e-4:
                continue
            lines.append('\t\t(fp_line (start %.3f %.3f) (end %.3f %.3f) (stroke (width 0.06) (type solid)) '
                         '(layer "Dwgs.User") (uuid "%s"))' % (a[0], a[1], b[0], b[1], uuid.uuid4()))
    models = []
    for name, opacity in (('case_lid.wrl', LID_OPACITY), ('case_base.wrl', 1.0), ('case_keycaps.wrl', 1.0)):
        if os.path.exists(os.path.join(out, name)):
            models.append('\t\t(model "${KIPRJMOD}/%s/%s" (opacity %.2f) (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) '
                          '(rotate (xyz 0 0 0)))' % (rel, name, opacity))
    fp = ('\t(footprint "usb_switch:Case_%s" (layer "F.Cu") (uuid "%s") (at %.4f %.4f)\n'
          '\t\t(property "Reference" "CASE1" (at 0 -4 0) (layer "Dwgs.User") (hide yes) (uuid "%s") '
          '(effects (font (size 1 1) (thickness 0.15))))\n'
          '\t\t(property "Value" "Enclosure (%s)" (at 0 -6 0) (layer "Dwgs.User") (hide yes) (uuid "%s") '
          '(effects (font (size 1 1) (thickness 0.15))))\n'
          '\t\t(attr board_only exclude_from_pos_files exclude_from_bom)\n%s\n%s\n\t)\n'
          % (pj['style'], uuid.uuid4(), ox, oy, uuid.uuid4(), pj['style'], uuid.uuid4(),
             '\n'.join(lines), '\n'.join(models)))
    # the same footprint in the project library, so DRC's library check finds it and it matches the board copy
    body = fp.split('\n', 1)[1].rsplit('\t)', 1)[0]
    lib = ('(footprint "Case_%s"\n\t(version 20241229)\n\t(generator "kicad_case")\n\t(layer "F.Cu")\n%s)\n'
           % (pj['style'], body.replace('\n\t\t', '\n\t')))
    open(os.path.join(ROOT, 'usb_switch.pretty', 'Case_%s.kicad_mod' % pj['style']), 'w').write(lib)
    # insert before the first top-level item after the footprints (end of file is fine)
    idx = src.rstrip().rfind(')')
    src = src[:idx].rstrip() + '\n' + fp + ')\n'
    open(PCB, 'w').write(src)
    print('CASE1 (%s) added: %d lettering segments, %d 3D models' % (pj['style'], len(lines) - 1, len(models)))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else None)
