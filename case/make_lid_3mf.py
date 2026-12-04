"""Build a lid-only 3MF (lid + inlay, which ARE meant to fuse into one printed piece)
for the WJP multi-color job. base.step stays a separate single-color SLA order -- it's
a mechanically separate part (screwed to the lid after both are printed, PCB sandwiched
between) that happens to sit touching the lid at the screw bosses in the assembled-position
export, which looks identical to a real fuse-together relationship from a pure
distance/overlap check. Combining it with lid+inlay would very likely print as one
solid fused blob with no way to open the case.
Run with: /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd case/make_lid_3mf.py
"""
import os

import FreeCAD
import Part

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')

CHARCOAL = (0.16, 0.17, 0.19)
OFFWHITE = (0.93, 0.93, 0.90)


def shape_mesh(shape, deflection=0.03):
    import MeshPart
    mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=deflection, AngularDeflection=0.5, Relative=False)
    pts = [(p.x, p.y, p.z) for p in mesh.Points]
    tris = [tuple(f) for f in mesh.Topology[1]]
    return pts, tris


def write_3mf(path, parts):
    import zipfile
    mats = []
    objs = []
    for i, (name, shape, rgb) in enumerate(parts):
        pts, tris = shape_mesh(shape)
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
