"""Build a lid-only 3MF (lid + inlay, which ARE meant to fuse into one printed piece)
for the WJP multi-color job. The base is its own job (make_base_3mf.py, same resin and colour) -- it's
a mechanically separate part (screwed to the lid after both are printed, PCB sandwiched
between) that happens to sit touching the lid at the screw bosses in the assembled-position
export, which looks identical to a real fuse-together relationship from a pure
distance/overlap check. Combining it with lid+inlay would very likely print as one
solid fused blob with no way to open the case.
Run with: /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd case/make_lid_3mf.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD
import Part

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')

from make_lid_3mf_lib import CHARCOAL, OFFWHITE, write_3mf  # noqa: E402


def load(name):
    doc = FreeCAD.newDocument()
    Part.insert(os.path.join(OUT, name), doc.Name)
    shape = Part.Compound([o.Shape.copy() for o in doc.Objects])
    FreeCAD.closeDocument(doc.Name)
    return shape


lid = load('lid.step')
inlay = load('inlay.step')

write_3mf(os.path.join(OUT, 'lid_only.3mf'), [('lid', lid, CHARCOAL), ('inlay', inlay, OFFWHITE)])
print('wrote', os.path.join(OUT, 'lid_only.3mf'), os.path.getsize(os.path.join(OUT, 'lid_only.3mf')), 'bytes')
