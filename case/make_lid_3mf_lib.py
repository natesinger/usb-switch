"""Colours and the 3MF writer shared by make_lid_3mf.py and make_base_3mf.py."""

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
