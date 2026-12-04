"""Build a keycaps.3mf with all 6 caps laid out side by side (not stacked at the origin),
for a single multi-color WJP print job.
Run with: /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd case/make_keycaps_3mf.py
"""
import os
import sys

sys.case_import_only = True  # build_case.py skips its own main() when this is set

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build_case as bc

caps = bc.keycap_set()  # (name, body, legend), each already at its real board x/y position
cap_parts = []
for name, body, legend in caps:
    cc, lc = bc.STYLE['caps'].get(name, ('light', 'black'))
    cap_parts += [('keycap_' + name, body, bc.NAMED[cc]), ('legend_' + name, legend, bc.NAMED[lc])]

out_path = os.path.join(bc.OUT, 'keycaps_layout.3mf')
bc.write_3mf(out_path, cap_parts)
print('wrote', out_path, os.path.getsize(out_path), 'bytes')

xs = [k['x'] for k in bc.KEYS]
print('key x positions:', xs, '-> spread %.1f mm' % (max(xs) - min(xs)))
