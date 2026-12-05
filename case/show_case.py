"""Open each case style with the board in FreeCAD's GUI, coloured, and save views.

    /Applications/FreeCAD.app/Contents/MacOS/FreeCAD case/show_case.py
    CASE_STYLES=float /Applications/FreeCAD.app/Contents/MacOS/FreeCAD case/show_case.py

Run case/build_case.py for each style first.  Opens one document per style (tabs in FreeCAD),
saves <style>.FCStd next to that style's parts and views to its views/ folder:
    iso, front_low, rear, side, top, bottom, bottom_iso, iso_no_lid, section_co3 (through the CO3 column),
    close-ups: usbc_closeup (the slot round the USB-C), usbc_angle, usba_closeup (the CO3 opening over the
    receptacle and its sleeve), section_co3_pressed (the CO3 key held at the bottom of its travel)
"""
import json
import os
import time

import FreeCAD
import FreeCADGui as Gui
import Part
from FreeCAD import Vector
from PySide import QtCore

HERE = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.environ.get('CASE_DIR')
ROOT = os.path.dirname(HERE)
STYLE_LIST = os.environ.get('CASE_STYLES', 'float,slab,studio').split(',')
DEFAULT_STYLE = 'studio'
BOARD_STEP = os.environ.get('BOARD_STEP') or os.path.join(ROOT, 'out', 'usb_switch.step')

board_shape = Part.read(BOARD_STEP) if os.path.exists(BOARD_STEP) else None
if board_shape:
    pcb_solid = max(board_shape.Solids, key=lambda so: so.BoundBox.XLength * so.BoundBox.YLength)
    pb = pcb_solid.BoundBox
    OFF = Vector(-pb.XMin, -pb.YMax, -(pb.ZMin + 1.6))


def settle(n=10):
    for _ in range(n):
        QtCore.QCoreApplication.processEvents()
        Gui.updateGui()
        time.sleep(0.05)


def load(out, name):
    p = os.path.join(out, name)
    return Part.read(p) if os.path.exists(p) else None


def build(style):
    out = os.path.join(HERE, 'out') if style == DEFAULT_STYLE else os.path.join(HERE, 'out', 'variants', style)
    views = os.path.join(out, 'views')
    os.makedirs(views, exist_ok=True)
    pj = json.load(open(os.path.join(out, 'parts.json')))
    rgb = pj['rgb']
    doc = FreeCAD.newDocument('HSM_' + style)
    doc.Label = 'HSM Key Selector - %s' % style

    def add(name, shape, colour, transparency=0, group=None):
        o = doc.addObject('Part::Feature', name)
        o.Shape = shape
        o.ViewObject.ShapeColor = tuple(colour)
        o.ViewObject.Transparency = transparency
        if group:
            group.addObject(o)
        return o

    case_grp = doc.addObject('App::DocumentObjectGroup', 'Case')
    add('Lid', load(out, 'lid.step'), rgb['case'], group=case_grp)
    add('Lettering_inlay', load(out, 'inlay.step'), rgb['inlay'], group=case_grp)
    add('Base', load(out, 'base.step'), rgb['case'], group=case_grp)
    if rgb.get('liner') and os.path.exists(os.path.join(out, 'liner.step')):
        add('Light_funnel_liners', load(out, 'liner.step'), rgb['liner'], group=case_grp)
    if os.path.exists(os.path.join(out, 'feet.step')):
        add('Feet_over_screws', load(out, 'feet.step'), (0.80, 0.82, 0.84), 30, group=case_grp)
    for l in pj['lenses']:
        add('Lens_' + l['name'], load(out, 'lens_%s.step' % l['name']), pj['lens_rgb'][l['name']], 25, group=case_grp)
    cap_grp = doc.addObject('App::DocumentObjectGroup', 'Keycaps')
    z = pj['keycaps']['skirt_z']
    for k in pj['keys']:
        n = k['name']
        cc, lc = pj['caps_rgb'][n]
        for suffix, colour in (('', cc), ('_legend', lc)):
            s = load(out, 'keycap_%s%s.step' % (n, suffix))
            s.translate(Vector(k['x'], -k['y'], z))
            add('Keycap_%s%s' % (n, suffix), s, colour, group=cap_grp)
    mine = [o.Name for o in doc.Objects]

    board_top = None
    if board_shape:
        import ImportGui
        before = set(o.Name for o in doc.Objects)
        ImportGui.insert(BOARD_STEP, doc.Name)
        new = [o for o in doc.Objects if o.Name not in before]
        board_top = [o for o in new if not o.InList][0]
        board_top.Placement.Base = board_top.Placement.Base + OFF
        board_top.Label = 'Board (KiCad STEP)'
        # solder mask colour for this style: the largest thin body is the PCB
        feats = [o for o in new if hasattr(o, 'Shape') and o.TypeId == 'Part::Feature' and not o.Shape.isNull()]
        if feats:
            pcb = max(feats, key=lambda o: o.Shape.BoundBox.XLength * o.Shape.BoundBox.YLength
                      if o.Shape.BoundBox.ZLength < 2.0 else 0)
            pcb.ViewObject.ShapeColor = tuple(rgb['pcb'])
            pcb.Label = 'PCB (%s mask)' % pj['colours']['pcb'].replace('pcb_', '')
    doc.recompute()
    gd = Gui.getDocument(doc.Name)
    Gui.ActiveDocument = gd
    v = gd.activeView()
    settle(30)
    try:
        v.setAnimationEnabled(False)
    except Exception:
        pass

    def shot(name, setup, hide=(), fit=True):
        for n in mine + ([board_top.Name] if board_top else []):
            o = doc.getObject(n)
            if o and o.TypeId != 'App::DocumentObjectGroup':
                o.ViewObject.Visibility = n not in hide
        setup()
        settle()
        if fit:
            v.fitAll()
            settle()
            v.fitAll()
        else:
            setup()             # again, after the redraw: a close-up sets the camera itself
        settle(4)
        v.saveImage(os.path.join(views, name + '.png'), 1800, 1100, 'White')

    def look(d):
        """Camera looking along d with z up on screen (setViewDirection keeps whatever up vector the last
        view had, which left the side and rear views rotated)."""
        def go():
            z = Vector(*d).normalize() * -1           # camera +Z points back at the viewer
            x = Vector(0, 0, 1).cross(z).normalize()  # screen right
            y = z.cross(x)                             # screen up, as close to +z as the direction allows
            m = FreeCAD.Matrix(x.x, y.x, z.x, 0, x.y, y.y, z.y, 0, x.z, y.z, z.z, 0, 0, 0, 0, 1)
            v.setCameraOrientation(FreeCAD.Rotation(m))
        return go

    def closeup(d, centre, height):
        """Orthographic close-up: look along d at centre (FreeCAD frame), height mm of the scene on screen.
        Set through an Inventor camera string (FreeCAD's Python has no pivy here)."""
        def go():
            z = Vector(*d).normalize() * -1
            x = Vector(0, 0, 1).cross(z).normalize()
            y = z.cross(x)
            m = FreeCAD.Matrix(x.x, y.x, z.x, 0, x.y, y.y, z.y, 0, x.z, y.z, z.z, 0, 0, 0, 0, 1)
            r = FreeCAD.Rotation(m)
            p = centre + z * 300
            ax = r.Axis
            v.setCamera('#Inventor V2.1 ascii\nOrthographicCamera {\n viewportMapping ADJUST_CAMERA\n'
                        ' position %f %f %f\n orientation %f %f %f %f\n nearDistance 1\n farDistance 1000\n'
                        ' aspectRatio 1\n focalDistance 300\n height %f\n}\n'
                        % (p.x, p.y, p.z, ax.x, ax.y, ax.z, r.Angle, height))
        return go

    lid_names = ('Lid', 'Lettering_inlay', 'Light_funnel_liners') + tuple('Lens_' + l['name'] for l in pj['lenses'])
    caps = tuple(n for n in mine if n.startswith('Keycap_'))
    shot('iso', v.viewIsometric)
    shot('front_low', look((0.0, 1.0, -0.35)))
    shot('rear', look((-0.55, -1.0, -0.75)))
    shot('side', look((-1.0, 0.0, -0.12)))
    shot('top', v.viewTop)
    shot('top_angle', look((0.0, 0.38, -1.0)))   # mostly top-down, a slight tilt so the
                                                  # raking light shades the inlaid lettering
    shot('bottom', v.viewBottom)
    shot('bottom_iso', look((0.45, 0.8, 0.55)))    # from below: the feet over the screws
    shot('iso_no_lid', v.viewIsometric, hide=lid_names + caps)

    # close-ups of the openings
    if pj.get('usb_c'):
        u = pj['usb_c']
        c = Vector(u['x'], -u['back_y'], u['z'])
        shot('usbc_closeup', closeup((0.0, -1.0, 0.0), c, 22), fit=False)
        shot('usbc_angle', closeup((-0.45, -1.0, -0.35), c, 26), fit=False)
    if pj.get('ports'):
        q = [p for p in pj['ports'] if abs(p['x'] - [k for k in pj['keys'] if k['name'] == 'CO3'][0]['x']) < 2]
        if q:
            shot('usba_closeup', closeup((0.25, -0.55, -0.8), Vector(q[0]['x'], -q[0]['y'], pj['deck_z']), 34),
                 hide=caps, fit=False)

    # section through the CO3 column (port, key, LED): everything left of the column's centre
    col = [k for k in pj['keys'] if k['name'] == 'CO3'][0]['x']
    cut = Part.makeBox(400, 400, 100, Vector(col, -300, -50))
    sec = doc.addObject('App::DocumentObjectGroup', 'Section_CO3')
    # distinct tones in the section so each part reads: lid light grey, base mid grey
    tone = {'Lid': (0.62, 0.64, 0.67), 'Base': (0.42, 0.44, 0.47), 'Lettering_inlay': (0.95, 0.95, 0.92)}
    for n in ('Lid', 'Base', 'Lettering_inlay', 'Light_funnel_liners', 'Keycap_CO3', 'Keycap_CO3_legend', 'Lens_CO3'):
        o = doc.getObject(n)
        if o:
            add(n + '_cut', o.Shape.cut(cut), tone.get(n, o.ViewObject.ShapeColor[:3]), group=sec)
    if board_shape:
        near = [s.translated(OFF) for s in board_shape.Solids
                if s.BoundBox.XMin + OFF.x < col + 0.5 and s.BoundBox.XMax + OFF.x > col - 12]
        bsec = Part.Compound([s.cut(cut) for s in near])
        add('Board_cut', bsec, (0.45, 0.47, 0.42), group=sec)
        board_cut = doc.getObject('Board_cut')
        board_cut.ViewObject.ShapeColor = tuple(rgb['pcb'])
    # the same section with the CO3 key held at the bottom of its travel: the pressed keycap and the switch's
    # plunger moved down by the travel (the spring is left as modelled; it compresses)
    psec = doc.addObject('App::DocumentObjectGroup', 'Section_CO3_pressed')
    k3 = [k for k in pj['keys'] if k['name'] == 'CO3'][0]
    pressed = load(out, 'keycaps_pressed.step')
    if pressed:
        near_cap = [s for s in pressed.Solids if abs(s.BoundBox.Center.x - k3['x']) < 9.5
                    and abs(s.BoundBox.Center.y + k3['y']) < 9.5]
        if near_cap:
            # a highlight colour, so the pressed cap reads against a black switch and board
            add('Keycap_CO3_pressed_cut', Part.Compound(near_cap).cut(cut), (0.93, 0.55, 0.13), group=psec)
    for n in ('Lid', 'Base', 'Lettering_inlay', 'Light_funnel_liners', 'Lens_CO3'):
        o = doc.getObject(n)
        if o:
            add(n + '_pcut', o.Shape.cut(cut), tone.get(n, o.ViewObject.ShapeColor[:3]), group=psec)
    if board_shape:
        moved = []
        for s in near:
            bb = s.BoundBox
            if bb.ZMax > 12.0 and abs(bb.Center.x - k3['x']) < 5 and abs(bb.Center.y + k3['y']) < 5:
                s = s.translated(Vector(0, 0, -pj.get('travel', 4.0)))     # the plunger
            moved.append(s.cut(cut))
        add('Board_pcut', Part.Compound(moved), (0.30, 0.34, 0.30), group=psec)
    psec_names = [o.Name for o in psec.Group]
    sec_names = [o.Name for o in sec.Group]
    all_names = mine + sec_names + psec_names
    mine[:] = all_names
    bt = (board_top.Name,) if board_top else ()
    shot('section_co3', lambda: v.viewRight(), hide=tuple(n for n in all_names if n not in sec_names) + bt)
    kc = Vector(k3['x'], -k3['y'], 8.0)
    shot('section_co3_pressed', closeup((-1.0, 0.0, 0.0), kc, 30),
         hide=tuple(n for n in all_names if n not in psec_names) + bt, fit=False)
    shot('iso', v.viewIsometric, hide=tuple(sec_names + psec_names))
    for n in sec_names + psec_names:             # the sections stay in the document, hidden
        doc.getObject(n).ViewObject.Visibility = False
    doc.saveAs(os.path.join(out, '%s.FCStd' % style))
    print('saved', style)
    return doc


ERR = os.path.join(HERE, 'out', 'show_case_error.txt')
if os.path.exists(ERR):
    os.remove(ERR)
try:
    docs = [build(s) for s in STYLE_LIST if s]
except Exception:
    import traceback
    open(ERR, 'w').write(traceback.format_exc())
    raise
if docs:
    Gui.ActiveDocument = Gui.getDocument(docs[-1].Name)
    Gui.ActiveDocument.activeView().viewIsometric()
    Gui.ActiveDocument.activeView().fitAll()
