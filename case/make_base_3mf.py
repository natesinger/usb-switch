"""Build a base-only 3MF in the lid's charcoal, so the base can be ordered in the same
WJP full-colour resin as the lid and the two halves match. A STEP file carries no colour,
so JLC3DP's WJP quote needs the colour from a 3MF. The base stays its own print job: in
one file with the lid the two would fuse where they touch at the screw bosses.
Run with: freecadcmd case/make_base_3mf.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.join(HERE, 'out')

import FreeCAD  # noqa: E402
import Part  # noqa: E402

from make_lid_3mf_lib import CHARCOAL, write_3mf  # noqa: E402

doc = FreeCAD.newDocument()
Part.insert(os.path.join(OUT, 'base.step'), doc.Name)
base = Part.Compound([o.Shape.copy() for o in doc.Objects])
FreeCAD.closeDocument(doc.Name)

write_3mf(os.path.join(OUT, 'base_only.3mf'), [('base', base, CHARCOAL)])
print('wrote', os.path.join(OUT, 'base_only.3mf'), os.path.getsize(os.path.join(OUT, 'base_only.3mf')), 'bytes')
