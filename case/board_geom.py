#!/usr/bin/env python3
"""
Read the case-relevant geometry straight out of usb_switch.kicad_pcb (plain text parse, no
pcbnew), so the case always follows the board as it is, not as it was planned.

Every position is a body centre taken from the footprint's F.Fab drawing (falling back to the
courtyard, then the pads), after the footprint's rotation: a footprint's origin is often not its
body centre (the MX switch origin is pin 1, the vertical USB-A origin sits between its pin rows).

Coordinates: mm from the board outline's back-left corner, y toward the user.

    python3 case/board_geom.py            # prints what it found
"""
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import sexp  # noqa: E402

KEY_NAMES = ['CO1', 'CO2', 'CO3', 'SO', 'Domain', 'OFF']
KEY_LED_COLOURS = {'CO1': 'white', 'CO2': 'white', 'CO3': 'white', 'SO': 'blue', 'Domain': 'red', 'OFF': 'yellow'}


def _num(node, key, n=2):
    x = sexp.find(node, key)
    if not x:
        return None
    return [float(v) for v in x[1:1 + n]]


def _layer(node):
    x = sexp.find(node, 'layer')
    return str(x[1]) if x else ''


def _shape_points(g):
    """Points that bound a graphic item (local coordinates)."""
    kind = g[0]
    pts = []
    if kind in ('fp_line', 'gr_line', 'fp_rect', 'gr_rect'):
        pts = [_num(g, 'start'), _num(g, 'end')]
    elif kind in ('fp_arc', 'gr_arc'):
        pts = [_num(g, 'start'), _num(g, 'mid'), _num(g, 'end')]
    elif kind in ('fp_circle', 'gr_circle'):
        c, e = _num(g, 'center'), _num(g, 'end')
        r = math.hypot(e[0] - c[0], e[1] - c[1])
        pts = [[c[0] - r, c[1] - r], [c[0] + r, c[1] + r]]
    elif kind in ('fp_poly', 'gr_poly'):
        p = sexp.find(g, 'pts')
        pts = [[float(v) for v in xy[1:3]] for xy in sexp.find_all(p, 'xy')] if p else []
    return [q for q in pts if q]


def _rot(p, at):
    """Footprint-local -> board (KiCad: positive angle turns counter-clockwise on screen, y down)."""
    a = math.radians(at[2] if len(at) > 2 else 0.0)
    x, y = p
    return (at[0] + x * math.cos(a) + y * math.sin(a), at[1] - x * math.sin(a) + y * math.cos(a))


def _bbox(pts):
    if not pts:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return [min(xs), min(ys), max(xs), max(ys)]


def read(pcb_path=None):
    pcb_path = pcb_path or os.path.join(ROOT, 'usb_switch.kicad_pcb')
    tree = sexp.parse(open(pcb_path).read())[0]
    # board outline
    edge = []
    for g in tree:
        if isinstance(g, list) and g and str(g[0]).startswith('gr_') and _layer(g) == 'Edge.Cuts':
            edge += _shape_points(g)
    ob = _bbox(edge)
    ox, oy = ob[0], ob[1]
    fps = []
    for fp in sexp.find_all(tree, 'footprint'):
        lib = str(fp[1])
        at = _num(fp, 'at', 3)
        at = at + [0.0] * (3 - len(at))
        ref = ''
        for pr in sexp.find_all(fp, 'property'):
            if str(pr[1]) == 'Reference':
                ref = str(pr[2])
        fp_ref = sexp.find(fp, 'fp_text')
        if not ref and fp_ref and str(fp_ref[1]) == 'reference':
            ref = str(fp_ref[2])
        boxes = {}
        for want in ('F.Fab', 'F.CrtYd', 'B.Fab', 'B.CrtYd'):
            pts = []
            for g in fp:
                if isinstance(g, list) and g and str(g[0]).startswith('fp_') and _layer(g) == want:
                    pts += [_rot(p, at) for p in _shape_points(g)]
            boxes[want] = _bbox(pts)
        pad_pts = []
        for pad in sexp.find_all(fp, 'pad'):
            pa = _num(pad, 'at', 3) or [0, 0]
            sz = _num(pad, 'size') or [0, 0]
            pa = pa + [0.0] * (3 - len(pa))
            # a pad's angle in the file is absolute (it includes the footprint's), its position local
            a = math.radians(pa[2] - at[2])
            for dx in (-sz[0] / 2, sz[0] / 2):
                for dy in (-sz[1] / 2, sz[1] / 2):
                    lx = pa[0] + dx * math.cos(a) + dy * math.sin(a)
                    ly = pa[1] - dx * math.sin(a) + dy * math.cos(a)
                    pad_pts.append(_rot((lx, ly), at))
        boxes['pads'] = _bbox(pad_pts)
        body = boxes['F.Fab'] or boxes['F.CrtYd'] or boxes['B.Fab'] or boxes['pads'] or [at[0], at[1], at[0], at[1]]
        body = [body[0] - ox, body[1] - oy, body[2] - ox, body[3] - oy]
        fps.append({'ref': ref, 'lib': lib, 'at': [at[0] - ox, at[1] - oy, at[2]], 'body': body,
                    'crtyd': None if not boxes['F.CrtYd'] else [boxes['F.CrtYd'][0] - ox, boxes['F.CrtYd'][1] - oy,
                                                                 boxes['F.CrtYd'][2] - ox, boxes['F.CrtYd'][3] - oy],
                    'side': 'B' if _layer(fp).startswith('B.') else 'F'})
    return {'outline': [0.0, 0.0, ob[2] - ox, ob[3] - oy], 'footprints': fps}


def centre(b):
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def mech(pcb_path=None):
    """The board data the case needs, in the same layout as tools/gen_pcb.py's out/mech.json."""
    g = read(pcb_path)
    fps = g['footprints']
    w, h = g['outline'][2], g['outline'][3]
    lib = lambda f: f['lib'].lower()
    sws = sorted([f for f in fps if 'cherry_mx' in lib(f) or 'kailh' in lib(f) or re.search(r'sw_.*mx', lib(f))],
                 key=lambda f: centre(f['body'])[0])
    keys = []
    for i, f in enumerate(sws):
        cx, cy = centre(f['body'])
        keys.append({'name': KEY_NAMES[i] if i < len(KEY_NAMES) else 'K%d' % (i + 1), 'x': round(cx, 3),
                     'y': round(cy, 3), 'ref': f['ref']})
    porta = sorted([f for f in fps if 'usb' in lib(f) and 'usb_c' not in lib(f) and 'type-c' not in lib(f)
                    and ('_a_' in lib(f) or 'usb_a' in lib(f) or 'usb3_a' in lib(f) or 'usb2_a' in lib(f))],
                   key=lambda f: centre(f['body'])[0])
    ports = []
    for i, f in enumerate(porta):
        b = f['body']
        ports.append({'name': KEY_NAMES[i], 'x': round(centre(b)[0], 3), 'x0': round(b[0], 3), 'x1': round(b[2], 3),
                      'y0': round(b[1], 3), 'y1': round(b[3], 3), 'height': 11.5, 'ref': f['ref']})
    usbc = [f for f in fps if 'usb_c' in lib(f) or 'type-c' in lib(f) or 'usb4105' in lib(f)]
    out = {'board': {'w': round(w, 3), 'h': round(h, 3), 'thickness': 1.6, 'corner_r': 2.0}}
    if usbc:
        b = usbc[0]['body']
        out['usb_c'] = {'x': round(centre(b)[0], 3), 'face_y': round(b[1], 3), 'width': round(b[2] - b[0], 3),
                        'ref': usbc[0]['ref']}
    holes = [f for f in fps if 'mountinghole' in lib(f)]
    if holes:
        out['holes'] = {'d': 3.2, 'at': [[round(f['at'][0], 3), round(f['at'][1], 3)] for f in holes]}
    leds = [f for f in fps if 'led' in lib(f) and 'ws2812' not in lib(f)]
    key_leds, status = [], []
    for f in leds:
        cx, cy = centre(f['body'])
        near = [k for k in keys if abs(k['x'] - cx) < 4.0 and 0 < cy - k['y'] < 20.0]
        if near:
            k = near[0]
            key_leds.append({'name': k['name'], 'x': round(cx, 3), 'y': round(cy, 3),
                             'colour': KEY_LED_COLOURS.get(k['name'], 'white'), 'ref': f['ref']})
        else:
            status.append((cx, cy, f['ref']))
    status.sort()
    names = [('FAULT', 'red'), ('PWR', 'green')]
    out['status_leds'] = [{'name': names[i][0] if i < 2 else 'LED%d' % i, 'colour': names[i][1] if i < 2 else 'white',
                           'x': round(x, 3), 'y': round(y, 3), 'ref': r} for i, (x, y, r) in enumerate(status)]
    out['keys'] = keys
    out['ports'] = ports
    out['key_leds'] = sorted(key_leds, key=lambda l: l['x'])
    if ports and len(keys) > len(ports):
        pw = sum(p['x1'] - p['x0'] for p in ports) / len(ports)
        y0 = sum(p['y0'] for p in ports) / len(ports)
        y1 = sum(p['y1'] for p in ports) / len(ports)
        sx = keys[len(ports)]['x']
        out['slot'] = {'x0': round(sx - pw / 2, 3), 'x1': round(sx + pw / 2, 3), 'y0': round(y0, 3), 'y1': round(y1, 3)}
    # every top-side part, for keep-out checks
    out['parts'] = [{'ref': f['ref'], 'lib': f['lib'].split(':')[-1], 'body': [round(v, 3) for v in f['body']]}
                    for f in fps if f['side'] == 'F']
    return out


if __name__ == '__main__':
    import json
    m = mech()
    for k in ('board', 'usb_c', 'holes', 'keys', 'ports', 'key_leds', 'status_leds', 'slot'):
        print(k, json.dumps(m.get(k)))
