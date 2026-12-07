"""3D model of the black vertical USB 2.0 Type-A receptacle (JMEconn USB-2.0AFZC13.7DDL-B), from the
maker's drawing (docs/datasheets/JMEconn_USB-2.0AFZC13.7DDL-B.pdf).  No library has one.

    freecadcmd tools/make_port_model.py

Millimetres, z = 0 on the board's top surface, y up as in KiCad's 3D view (so board y is negated).
"""
import os
import re

import Part
from FreeCAD import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DST = os.path.join(ROOT, '3dmodels', 'USB2_A_Vertical_JMEconn_USB-2.0AFZC13.7DDL-B.step')
BLACK, METAL, GOLD = (0.03, 0.03, 0.035), (0.75, 0.76, 0.78), (0.85, 0.68, 0.30)

X, Y0, Y1, H = 6.55, -2.13, 3.62, 13.7       # shell, board coordinates as in the footprint
T = 0.3                                      # shell thickness
PIN_Y, LEG_Y = -0.07, 2.03


def box(x0, y0, z0, x1, y1, z1, r=0.0):
    b = Part.makeBox(x1 - x0, y1 - y0, z1 - z0, Vector(x0, -y1, z0))
    if r:
        b = b.makeFillet(r, [e for e in b.Edges if abs(e.BoundBox.ZLength - (z1 - z0)) < 1e-6])
    return b


shell = box(-X, Y0, 0, X, Y1, H, 0.6).cut(box(-X + T, Y0 + T, -1, X - T, Y1 - T, H + 1, 0.3))
for s in (-1, 1):                            # solder legs, 1.96 mm wide, in line with the shell sides
    x = sorted((s * X, s * (X - T)))
    shell = shell.fuse(box(x[0], LEG_Y - 0.98, -2.0, x[1], LEG_Y + 0.98, 0.5))
    shell = shell.fuse(box(x[0], LEG_Y - 0.5, -4.6, x[1], LEG_Y + 0.5, -1.9))
body = box(-X + T, Y0 + T, 0.3, X - T, Y1 - T, 5.0)                 # insulator
body = body.fuse(box(-5.5, Y0 + 1.0, 4.9, 5.5, Y0 + 2.9, H - 0.1))  # tongue
contacts = []
for x, w in ((-3.5, 1.0), (-1.0, 0.65), (1.0, 0.65), (3.5, 1.0)):
    contacts.append(box(x - w / 2, PIN_Y - 0.15, -2.8, x + w / 2, PIN_Y + 0.15, 0.3))
    contacts.append(box(x - w / 2, Y0 + 2.9, 5.0, x + w / 2, Y0 + 3.2, H - 1.4))

solids = [(shell.removeSplitter(), METAL), (body.removeSplitter(), BLACK)] + [(c, GOLD) for c in contacts]
Part.Compound([s for s, _ in solids]).exportStep(DST)

# colours: FreeCAD's command line writes none, so add the STEP styling per solid
t = open(DST).read()
breps = re.findall(r'(#\d+)\s*=\s*MANIFOLD_SOLID_BREP', t)
assert len(breps) == len(solids), (len(breps), len(solids))
ctx = re.search(r'SHAPE_REPRESENTATION\([^;]*,\s*(#\d+)\s*\)\s*;', t).group(1)
n = max(int(k) for k in re.findall(r'#(\d+)\s*=', t)) + 1
out, styled = [], []
for brep, (_, rgb) in zip(breps, solids):
    out += ["#%d=COLOUR_RGB('',%g,%g,%g);" % ((n,) + rgb),
            "#%d=FILL_AREA_STYLE_COLOUR('',#%d);" % (n + 1, n),
            "#%d=FILL_AREA_STYLE('',(#%d));" % (n + 2, n + 1),
            '#%d=SURFACE_STYLE_FILL_AREA(#%d);' % (n + 3, n + 2),
            "#%d=SURFACE_SIDE_STYLE('',(#%d));" % (n + 4, n + 3),
            '#%d=SURFACE_STYLE_USAGE(.BOTH.,#%d);' % (n + 5, n + 4),
            '#%d=PRESENTATION_STYLE_ASSIGNMENT((#%d));' % (n + 6, n + 5),
            "#%d=STYLED_ITEM('color',(#%d),%s);" % (n + 7, n + 6, brep)]
    styled.append('#%d' % (n + 7))
    n += 8
out.append("#%d=MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',(%s),%s);" % (n, ','.join(styled), ctx))
i = t.rindex('ENDSEC;')
open(DST, 'w').write(t[:i] + '\n'.join(out) + '\n' + t[i:])
print('wrote', os.path.relpath(DST, ROOT), len(solids), 'solids')
