"""Build one 3MF per keycap (cap + its own legend, touching at the legend pocket) for a
single multi-color WJP print per key -- 6 separate small jobs, each needs zero assembly.
A combined 6-cap 3MF fails JLC3DP's upload as an "assembly" because the 6 caps don't
touch each other; cap+legend for the SAME key do touch (the legend sits in the cap's
pocket), so each per-key file should pass as one connected part.
Run with: /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd case/make_keycap_singles_3mf.py
"""
import os
import sys

sys.case_import_only = True

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build_case as bc

for k in bc.KEYS:
    name = k['name']
    body = bc.Part.Shape()
    body.read(os.path.join(bc.OUT, 'keycap_%s.step' % name))
    legend = bc.Part.Shape()
    legend.read(os.path.join(bc.OUT, 'keycap_%s_legend.step' % name))
    cc, lc = bc.STYLE['caps'].get(name, ('light', 'black'))
    out_path = os.path.join(bc.OUT, 'keycap_%s_single.3mf' % name)
    bc.write_3mf(out_path, [('keycap_' + name, body, bc.NAMED[cc]), ('legend_' + name, legend, bc.NAMED[lc])])
    print('wrote', out_path, os.path.getsize(out_path), 'bytes')
