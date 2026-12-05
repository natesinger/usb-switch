#!/usr/bin/env python3
"""Project footprint library usb_switch.pretty, and the 3D models attached to library footprints.

Vertical USB 2.0 Type-A receptacle, black: JMEconn USB-2.0AFZC13.7DDL-B (LCSC C55098024), 13.7 mm
tall.  Pads from the maker's drawing (2.5/2.0/2.5 mm pin row, shell legs 13.0 mm apart and 2.1 mm in
front of it).  The drawing's side view puts the pin row 2.06 mm from the back of the 5.75 mm shell.
Seen from above with the tongue at the back, pin 1 (VBUS) is on the left: the same as the drawing's
hole pattern, the Jing receptacle used before, and the SHOU HAN 13.7 mm part (LCSC C456015).
The footprint origin sits 0.75 mm behind the shell's centre, where the Jing part had it, so the
ports and the case openings stay centred where they were.
3D models in 3dmodels/ come from the JLCEDA/EasyEDA official library (https://easyeda.com,
https://lceda.cn) -- see 3dmodels/SOURCES.md.

    python3 tools/make_footprints.py
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
LIB = os.path.join(OUT, 'usb_switch.pretty')

USB_A_V = 'USB2_A_Vertical_JMEconn_USB-2.0AFZC13.7DDL-B'

# 3D models for footprints from KiCad's library that ship without one (or name a file that
# KiCad's 3D library doesn't have).  offset is KiCad's 3D offset (y up), rotation in degrees.
MODELS = {
    'Button_Switch_Keyboard:SW_Cherry_MX_1.00u_PCB':
        ('${KIPRJMOD}/3dmodels/SW_Cherry_MX_PCB.step', (-2.54, -5.08, 0), (0, 0, 0)),
    # same package outline as KiCad's generic model
    'Package_DFN_QFN:Texas_RSW0010A_UQFN-10_1.4x1.8mm_P0.4mm':
        ('${KICAD10_3DMODEL_DIR}/Package_DFN_QFN.3dshapes/UQFN-10_1.4x1.8mm_P0.4mm.step',
         (0, 0, 0), (0, 0, 0)),
}


def usb_a_vertical():
    body = (-6.55, -2.13, 6.55, 3.62)          # 13.1 x 5.75 mm shell, 13.7 mm tall
    py, ly = -0.07, 2.03                       # pin row, shell legs
    pads = []
    # pins 1 and 4 are 1.0 mm wide, pins 2 and 3 are 0.65 mm
    for num, x, size, drill in (('1', -3.5, 2.0, 1.3), ('2', -1.0, 1.5, 1.0),
                                ('3', 1.0, 1.5, 1.0), ('4', 3.5, 2.0, 1.3)):
        shape = 'rect' if num == '1' else 'circle'
        pads.append('(pad "%s" thru_hole %s (at %g %g) (size %g %g) (drill %g) '
                    '(layers "*.Cu" "*.Mask"))' % (num, shape, x, py, size, size, drill))
    for x in (-6.5, 6.5):                      # shell legs, 1.96 mm wide
        pads.append('(pad "SH" thru_hole circle (at %g %g) (size 3 3) (drill 2.2) '
                    '(layers "*.Cu" "*.Mask"))' % (x, ly))
    x0, y0, x1, y1 = body
    s = 0.12
    sx0, sy0, sx1, sy1 = x0 - s, y0 - s, x1 + s, y1 + s
    silk = [((sx0, sy0), (sx1, sy0)), ((-5.6, sy1), (5.6, sy1)),
            ((sx0, sy0), (sx0, 0.3)), ((sx1, sy0), (sx1, 0.3))]
    g = lambda a, b, layer, w: ('(fp_line (start %g %g) (end %g %g) (stroke (width %g) (type solid)) '
                                '(layer "%s"))' % (a[0], a[1], b[0], b[1], w, layer))
    lines = [g(a, b, 'F.SilkS', 0.12) for a, b in silk]
    lines.append('(fp_rect (start %g %g) (end %g %g) (stroke (width 0.1) (type solid)) (fill no) '
                 '(layer "F.Fab"))' % body)
    lines.append('(fp_rect (start -8.25 -2.65) (end 8.25 4.15) (stroke (width 0.05) (type solid)) '
                 '(fill no) (layer "F.CrtYd"))')
    lines.append('(fp_text user "${REFERENCE}" (at 0 1.8 0) (layer "F.Fab") '
                 '(effects (font (size 1 1) (thickness 0.15))))')
    return '''(footprint "%s"
	(version 20241229)
	(generator "usb_switch_gen")
	(generator_version "10.0")
	(layer "F.Cu")
	(descr "USB 2.0 Type-A receptacle, black, vertical (180 deg), through-hole, 13.7 mm above the board, JMEconn USB-2.0AFZC13.7DDL-B, LCSC C55098024")
	(tags "USB 2.0 type A receptacle vertical THT")
	(property "Reference" "REF**" (at 0 -3.6 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
	(property "Value" "%s" (at 0 5.2 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
	(attr through_hole)
	%s
	%s
	(model "${KIPRJMOD}/3dmodels/%s.step" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))
)
''' % (USB_A_V, USB_A_V, '\n\t'.join(lines), '\n\t'.join(pads), USB_A_V)


def main():
    os.makedirs(LIB, exist_ok=True)
    with open(os.path.join(LIB, USB_A_V + '.kicad_mod'), 'w') as f:
        f.write(usb_a_vertical())
    with open(os.path.join(OUT, 'fp-lib-table'), 'w') as f:
        f.write('(fp_lib_table\n  (version 7)\n  (lib (name "usb_switch")(type "KiCad")'
                '(uri "${KIPRJMOD}/usb_switch.pretty")(options "")(descr "Project footprints"))\n)\n')
    print('wrote', os.path.relpath(LIB, OUT), USB_A_V)


if __name__ == '__main__':
    main()
