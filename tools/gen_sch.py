#!/usr/bin/env python3
"""Generate the KiCad schematic + project for the USB 5:1 switch.

Usage: KICAD_SHARE=/Applications/KiCad/KiCad.app/Contents/SharedSupport python3 gen_sch.py
Every pin is connected with a short wire stub and a net label (or a no-connect flag),
so the drawing is a "label-style" schematic generated straight from design.py.
"""
import os
import sys
import json
import uuid
import math

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sexp import parse, dump, find, find_all, Sym  # noqa: E402
import design  # noqa: E402

PROJECT = 'usb_switch'
OUT = os.path.dirname(HERE)
SHARE = os.environ.get('KICAD_SHARE', '/Applications/KiCad/KiCad.app/Contents/SharedSupport')
SYMDIR = os.path.join(SHARE, 'symbols')
G = 2.54
STUB = 2.54
CHAR_W = 1.05  # approx. width of one 1.27 mm label character

_uuid_ns = uuid.UUID('6f1f4c2e-61b1-4f8e-9b0a-6c1d7f0a0b5e')
_uuid_n = [0]


def uid():
    """Deterministic UUIDs so regenerating keeps symbols stable for the PCB."""
    _uuid_n[0] += 1
    return str(uuid.uuid5(_uuid_ns, str(_uuid_n[0])))


def S(x):
    return Sym(x)


def effects(size=1.27, hide=False, justify=None):
    e = [S('effects'), [S('font'), [S('size'), size, size]]]
    if justify:
        e.append([S('justify')] + [S(j) for j in justify.split()])
    out = []
    if hide:
        out.append([S('hide'), S('yes')])
    out.append(e)
    return out


def prop(name, value, x, y, hide=False, rot=0, justify=None, size=1.27):
    return [S('property'), name, value, [S('at'), x, y, rot]] + effects(size, hide, justify)


# ---------------------------------------------------------------------------
# Custom symbols (pin tables transcribed from the TI datasheets)
# ---------------------------------------------------------------------------
def make_ic(name, desc, fp, ds, left, right, top=(), bottom=(), kw=''):
    """left/right/top/bottom: lists of (number, name, type) or None for a gap."""
    rows = max(len(left), len(right))
    longest_l = max([len(p[1]) for p in left if p] + [1])
    longest_r = max([len(p[1]) for p in right if p] + [1])
    cols = max(len(top), len(bottom))
    half_w = max(math.ceil(((longest_l + longest_r) * 1.27 * 0.75 + 4) / 2 / G) * G,
                 math.ceil((cols + 1) * G / 2 / G) * G, 5.08)
    half_h = math.ceil((rows + 1) * G / 2 / G) * G
    ext_t = math.ceil(max([len(p[1]) for p in top] + [0]) * 1.0 / G) * G
    ext_b = math.ceil(max([len(p[1]) for p in bottom] + [0]) * 1.0 / G) * G
    pins = []

    def add(p, x, y, rot):
        if p is None:
            return
        num, pname, ptype = p
        pins.append([S('pin'), S(ptype), S('line'), [S('at'), x, y, rot], [S('length'), G],
                     [S('name'), pname] + effects(),
                     [S('number'), num] + effects()])

    y0 = half_h - G
    for i, p in enumerate(left):
        add(p, -half_w - G, y0 - i * G, 0)
    for i, p in enumerate(right):
        add(p, half_w + G, y0 - i * G, 180)
    for i, p in enumerate(top):
        add(p, (i - len(top) // 2) * G, half_h + ext_t + G, 270)
    for i, p in enumerate(bottom):
        add(p, (i - len(bottom) // 2) * G, -half_h - ext_b - G, 90)
    body = [S('symbol'), name + '_0_1',
            [S('rectangle'), [S('start'), -half_w, half_h + ext_t], [S('end'), half_w, -half_h - ext_b],
             [S('stroke'), [S('width'), 0.254], [S('type'), S('default')]],
             [S('fill'), [S('type'), S('background')]]]]
    sym = [S('symbol'), name,
           [S('pin_names'), [S('offset'), 1.016]],
           [S('exclude_from_sim'), S('no')], [S('in_bom'), S('yes')], [S('on_board'), S('yes')],
           prop('Reference', 'U', -half_w, half_h + ext_t + (G * 2 if top else G), justify='left bottom'),
           prop('Value', name, -half_w + (G * len(bottom) + G if bottom else 0), -half_h - ext_b - G, justify='left top'),
           prop('Footprint', fp, 0, 0, hide=True),
           prop('Datasheet', ds, 0, 0, hide=True),
           prop('Description', desc, 0, 0, hide=True),
           prop('ki_keywords', kw, 0, 0, hide=True),
           body, [S('symbol'), name + '_1_1'] + pins]
    return sym


def custom_symbols():
    P, IO, I, O, OD, PW, NCP = 'passive', 'bidirectional', 'input', 'output', 'open_collector', 'power_in', 'no_connect'
    hs = make_ic(
        'TMUXHS221', 'USB 2.0 high-speed 2:1 mux / 1:2 demux (NKG UQFN-10)',
        'Package_DFN_QFN:Texas_RSW0010A_UQFN-10_1.4x1.8mm_P0.4mm',
        'https://www.ti.com/lit/ds/symlink/tmuxhs221.pdf',
        left=[('1', 'D+', IO), ('2', 'D-', IO), None, ('10', 'SEL', I), ('8', 'OEn', I)],
        right=[('5', 'DA+', IO), ('4', 'DA-', IO), None, ('7', 'DB+', IO), ('6', 'DB-', IO)],
        top=[('9', 'VCC', PW)], bottom=[('3', 'GND', PW)],
        kw='USB 2.0 mux')
    return {'usb_switch:TMUXHS221': hs}


# ---------------------------------------------------------------------------
# Stock library access
# ---------------------------------------------------------------------------
_libs = {}


def stock_symbol(lib_id):
    lib, name = lib_id.split(':')
    if lib not in _libs:
        tree = parse(open(os.path.join(SYMDIR, lib + '.kicad_sym')).read())[0]
        _libs[lib] = {s[1]: s for s in find_all(tree, 'symbol')}
    syms = _libs[lib]
    s = syms[name]
    ext = find(s, 'extends')
    if not ext:
        return [S('symbol'), name] + s[2:]
    parent = stock_symbol(lib + ':' + ext[1])
    pname = ext[1]
    out = [S('symbol'), name]
    child_props = {p[1]: p for p in find_all(s, 'property')}
    for x in parent[2:]:
        if isinstance(x, list) and x and x[0] == 'property':
            out.append(child_props.pop(x[1], x))
        elif isinstance(x, list) and x and x[0] == 'symbol':
            sub = [S('symbol'), x[1].replace(pname + '_', name + '_', 1)] + x[2:]
            out.append(sub)
        else:
            out.append(x)
    # child-only properties go before the unit sub-symbols
    idx = next(i for i, x in enumerate(out) if isinstance(x, list) and x and x[0] == 'symbol')
    for p in child_props.values():
        out.insert(idx, p)
        idx += 1
    return out


def lib_entry(lib_id, sym):
    return [S('symbol'), lib_id] + sym[2:]


def units_of(sym):
    """{unit: [(num, name, x, y, rot, hidden, type)]} ; unit 0 = shared."""
    units = {}
    gfx = {}
    name = sym[1]
    for sub in find_all(sym, 'symbol'):
        suffix = sub[1][len(name) + 1:]
        u, body = (int(v) for v in suffix.split('_'))
        if body not in (0, 1):
            continue
        for p in find_all(sub, 'pin'):
            at = find(p, 'at')
            hide = any(x == 'hide' for x in p) or (find(p, 'hide') is not None and find(p, 'hide')[1] == 'yes')
            units.setdefault(u, []).append((find(p, 'number')[1], find(p, 'name')[1],
                                            float(at[1]), float(at[2]), int(float(at[3])) if len(at) > 3 else 0,
                                            hide, str(p[1])))
        for g in sub[2:]:
            if not isinstance(g, list):
                continue
            pts = []
            for key in ('start', 'end', 'center', 'mid'):
                v = find(g, key)
                if v:
                    pts.append((float(v[1]), float(v[2])))
            ptsn = find(g, 'pts')
            if ptsn:
                pts += [(float(v[1]), float(v[2])) for v in find_all(ptsn, 'xy')]
            if g[0] == 'circle' and find(g, 'radius'):
                cx, cy = float(find(g, 'center')[1]), float(find(g, 'center')[2])
                r = float(find(g, 'radius')[1])
                pts += [(cx - r, cy - r), (cx + r, cy + r)]
            gfx.setdefault(u, []).extend(pts)
    nunits = max([u for u in units] + [u for u in gfx] + [1])
    out = {}
    for u in range(1, nunits + 1):
        out[u] = (units.get(0, []) + units.get(u, []), gfx.get(0, []) + gfx.get(u, []))
    return out


# ---------------------------------------------------------------------------
# Build items
# ---------------------------------------------------------------------------
DIRS = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}   # outward stub dir (screen coords)


def build():
    customs = custom_symbols()
    lib_syms = {}
    items = []   # placement items
    for p in design.parts:
        sym = customs.get(p['lib']) or stock_symbol(p['lib'])
        lib_syms[p['lib']] = lib_entry(p['lib'], sym)
        units = units_of(sym)
        used = set()
        for u, (pins, gfx) in units.items():
            conns = []
            seen = {}
            for (num, pname, x, y, rot, hidden, ptype) in pins:
                sx, sy = x, -y
                if num not in p['pins']:
                    if ptype == 'no_connect' or (hidden and (sx, sy) in seen):
                        continue
                    if hidden and ptype == 'passive':
                        continue
                    raise SystemExit('%s (%s) pin %s %s has no net in design.py' % (p['ref'], p['lib'], num, pname))
                used.add(num)
                net = p['pins'][num]
                key = (round(sx, 3), round(sy, 3))
                if key in seen:
                    if seen[key] != net:
                        raise SystemExit('%s stacked pins at %s on different nets' % (p['ref'], key))
                    continue
                seen[key] = net
                conns.append(dict(num=num, net=net, x=sx, y=sy, dir=DIRS[rot]))
            xs = [c['x'] for c in conns] + [g[0] for g in gfx]
            ys = [c['y'] for c in conns] + [-g[1] for g in gfx]
            minx, maxx, miny, maxy = min(xs + [0]), max(xs + [0]), min(ys + [0]), max(ys + [0])
            # extend for stubs + labels
            for c in conns:
                lw = STUB + (0 if c['net'] is None else len(c['net']) * CHAR_W + 1.5)
                dx, dy = c['dir']
                if dx < 0:
                    minx = min(minx, c['x'] - lw)
                elif dx > 0:
                    maxx = max(maxx, c['x'] + lw)
                elif dy < 0:
                    miny = min(miny, c['y'] - lw)
                else:
                    maxy = max(maxy, c['y'] + lw)
            items.append(dict(part=p, unit=u, sym=sym, conns=conns,
                              bbox=(minx - 2, miny - 5, maxx + 2, maxy + 5)))
        missing = set(p['pins']) - used
        if missing:
            raise SystemExit('%s: design pins not on symbol: %s' % (p['ref'], sorted(missing)))
    return items, lib_syms


def snap(v):
    return round(math.ceil(v / G) * G, 4)


def layout(items):
    blocks = []
    for it in items:
        b = it['part']['block']
        if not blocks or blocks[-1][0] != b:
            if any(bb[0] == b for bb in blocks):
                next(bb for bb in blocks if bb[0] == b)[1].append(it)
                continue
            blocks.append((b, [it]))
        else:
            blocks[-1][1].append(it)
    BW = 130 * G
    placed_blocks = []
    for title, its in blocks:
        x, y, rowh = 0.0, 12.7, 0.0
        for it in its:
            minx, miny, maxx, maxy = it['bbox']
            w, h = maxx - minx, maxy - miny
            if x + w > BW and x > 0:
                x, y, rowh = 0.0, y + rowh + G, 0.0
            it['ox'] = snap(x - minx)
            it['oy'] = snap(y - miny)
            x += w + G * 2
            rowh = max(rowh, h)
        placed_blocks.append(dict(title=title, items=its, w=BW, h=snap(y + rowh + G)))
    # two columns, greedy by height
    cols = [[0.0, []], [0.0, []]]
    for b in placed_blocks:
        c = min(cols, key=lambda c: c[0])
        b['bx'] = 25.4 + (BW + 25.4) * cols.index(c)
        b['by'] = 25.4 + c[0]
        c[0] += b['h'] + 25.4
        c[1].append(b)
    page_w = snap(25.4 * 2 + BW * 2 + 25.4)
    page_h = snap(max(c[0] for c in cols) + 25.4 + 40)
    for b in placed_blocks:
        for it in b['items']:
            it['ox'] = round(it['ox'] + b['bx'], 4)
            it['oy'] = round(it['oy'] + b['by'], 4)
    return placed_blocks, page_w, page_h


def emit(items, blocks, lib_syms, page_w, page_h):
    root = uid()
    sch = [S('kicad_sch'), [S('version'), S('20250901')], [S('generator'), 'usb_switch_gen'],
           [S('generator_version'), '10.0'], [S('uuid'), root],
           [S('paper'), S('User'), page_w, page_h],
           [S('title_block'), [S('title'), 'HSM Key Selector: 5:1 USB 2.0 key selector (firmware-free)'],
            [S('date'), '2026-12-02'], [S('rev'), 'A'],
            [S('comment'), 1, 'One key per port (P1..P5, labelled CO1 CO2 CO3 SO Domain) plus OFF; one Type-A port at a time (D+/D- and VBUS) is connected to the USB-C host port'],
            [S('comment'), 2, 'TMUXHS221 x4 (USB 2.0 LS/FS/HS) / TPS2051C x5 / 74HC148 + 74HC175 + 74HC238 / 74LVC06 LED sinks'],
            [S('comment'), 3, 'Generated from tools/design.py - edit there and re-run tools/gen_sch.py']]]
    ls = [S('lib_symbols')] + [lib_syms[k] for k in sorted(lib_syms)]
    # PWR_FLAG
    flag = lib_entry('power:PWR_FLAG', stock_symbol('power:PWR_FLAG'))
    hole = lib_entry('Mechanical:MountingHole', stock_symbol('Mechanical:MountingHole'))
    ls += [flag, hole]
    sch.append(ls)
    body = []

    def wire(x1, y1, x2, y2):
        body.append([S('wire'), [S('pts'), [S('xy'), x1, y1], [S('xy'), x2, y2]],
                     [S('stroke'), [S('width'), 0], [S('type'), S('default')]], [S('uuid'), uid()]])

    def label(net, x, y, d):
        dx, dy = d
        if dx < 0:
            rot, just = 180, 'right bottom'
        elif dy < 0:
            rot, just = 90, 'left bottom'
        elif dy > 0:
            rot, just = 270, 'right bottom'
        else:
            rot, just = 0, 'left bottom'
        body.append([S('label'), net, [S('at'), x, y, rot]] + effects(justify=just) + [[S('uuid'), uid()]])

    def place(lib_id, sym, ref, value, fp, ox, oy, unit, conns, ds='', extra_props=(), in_bom=True, on_board=True,
              dnp=False):
        node = [S('symbol'), [S('lib_id'), lib_id], [S('at'), ox, oy, 0], [S('unit'), unit],
                [S('exclude_from_sim'), S('no')], [S('in_bom'), S('yes' if in_bom else 'no')],
                [S('on_board'), S('yes' if on_board else 'no')], [S('dnp'), S('yes' if dnp else 'no')],
                [S('uuid'), uid()]]
        lp = {x[1]: x for x in find_all(sym, 'property')}
        for key, val in (('Reference', ref), ('Value', value), ('Footprint', fp),
                         ('Datasheet', ds or (lp.get('Datasheet') or [0, 0, ''])[2])):
            src = lp.get(key)
            at = find(src, 'at') if src else None
            hide = src is not None and (find(src, 'hide') is not None or key in ('Footprint', 'Datasheet'))
            ex = find(src, 'effects') if src else None
            j = find(ex, 'justify') if ex else None
            x = ox + (float(at[1]) if at else 0)
            y = oy - (float(at[2]) if at else 0)
            r = int(float(at[3])) if at and len(at) > 3 else 0
            node.append(prop(key, val, round(x, 4), round(y, 4), hide=hide, rot=r,
                             justify=' '.join(str(v) for v in j[1:]) if j else None))
        for k, v in extra_props:
            node.append(prop(k, v, ox, oy, hide=True))
        for c in conns:
            node.append([S('pin'), c['num'], [S('uuid'), uid()]])
        node.append([S('instances'), [S('project'), PROJECT, [S('path'), '/' + root,
                                                              [S('reference'), ref], [S('unit'), unit]]]])
        body.append(node)
        for c in conns:
            px, py = round(ox + c['x'], 4), round(oy + c['y'], 4)
            if c['net'] is None:
                body.append([S('no_connect'), [S('at'), px, py], [S('uuid'), uid()]])
                continue
            dx, dy = c['dir']
            ex, ey = round(px + dx * STUB, 4), round(py + dy * STUB, 4)
            wire(px, py, ex, ey)
            label(c['net'], ex, ey, c['dir'])

    for it in items:
        p = it['part']
        extra = []
        if p['mpn']:
            extra.append(('MPN', p['mpn']))
        if p.get('lcsc'):
            extra.append(('LCSC', p['lcsc']))
        if p.get('note'):
            extra.append(('Note', p['note']))
        place(p['lib'], it['sym'], p['ref'], p['value'], p['fp'], it['ox'], it['oy'], it['unit'],
              it['conns'], ds=p['ds'], extra_props=extra, dnp=p.get('dnp', False),
              in_bom=p.get('bom', True))
    for b in blocks:
        body.append([S('text'), b['title'], [S('exclude_from_sim'), S('no')],
                     [S('at'), b['bx'], b['by'] + 5.08, 0]] + effects(size=2.54, justify='left bottom') +
                    [[S('uuid'), uid()]])
        body.append([S('rectangle'), [S('start'), b['bx'] - 5.08, b['by']],
                     [S('end'), b['bx'] + b['w'] + 5.08, b['by'] + b['h']],
                     [S('stroke'), [S('width'), 0.15], [S('type'), S('dash')]],
                     [S('fill'), [S('type'), S('none')]], [S('uuid'), uid()]])
    # PWR flags + mounting holes in the power block
    pb = next(b for b in blocks if b['title'] == design.B_PWR)
    fx = pb['bx'] + 10.16
    fy = snap(pb['by'] + pb['h'] - 7.62)
    n = 0
    for net in design.FLAGS:
        n += 1
        place('power:PWR_FLAG', stock_symbol('power:PWR_FLAG'), '#FLG%02d' % n, 'PWR_FLAG', '',
              fx, fy, 1, [dict(num='1', net=net, x=0, y=0, dir=(0, 1))], in_bom=False, on_board=False)
        fx += 25.4
    for i in range(design.MOUNTING_HOLES):
        place('Mechanical:MountingHole', stock_symbol('Mechanical:MountingHole'), 'H%d' % (i + 1),
              'MountingHole', 'MountingHole:MountingHole_3.2mm_M3', fx + i * 12.7, fy, 1, [])
    pb['h'] += 0
    sch += body
    sch.append([S('sheet_instances'), [S('path'), '/', [S('page'), '1']]])
    sch.append([S('embedded_fonts'), S('no')])
    return sch


def write_project(customs):
    with open(os.path.join(OUT, PROJECT + '.kicad_sym'), 'w') as f:
        lib = [S('kicad_symbol_lib'), [S('version'), S('20241209')], [S('generator'), 'usb_switch_gen'],
               [S('generator_version'), '10.0']]
        for k in sorted(customs):
            lib.append(customs[k])
        f.write(dump(lib) + '\n')
    with open(os.path.join(OUT, 'sym-lib-table'), 'w') as f:
        f.write('(sym_lib_table\n  (version 7)\n  (lib (name "usb_switch")(type "KiCad")'
                '(uri "${KIPRJMOD}/usb_switch.kicad_sym")(options "")(descr "Project symbols"))\n)\n')
    pro = os.path.join(OUT, PROJECT + '.kicad_pro')
    d = json.load(open(pro)) if os.path.exists(pro) else {}
    d.setdefault('meta', {'filename': PROJECT + '.kicad_pro', 'version': 3})
    d['net_settings'] = {
        'classes': [
            dict(name='Default', clearance=0.15, track_width=0.2, via_diameter=0.45, via_drill=0.2,
                 diff_pair_width=0.2, diff_pair_gap=0.2, diff_pair_via_gap=0.25,
                 microvia_diameter=0.3, microvia_drill=0.1, bus_width=12, wire_width=6,
                 line_style=0, pcb_color='rgba(0, 0, 0, 0.000)', schematic_color='rgba(0, 0, 0, 0.000)',
                 priority=2147483647),
            dict(name='USB_HS_90R', clearance=0.13, track_width=0.13, via_diameter=0.45, via_drill=0.2,
                 diff_pair_width=0.13, diff_pair_gap=0.13, diff_pair_via_gap=0.25,
                 microvia_diameter=0.3, microvia_drill=0.1, bus_width=12, wire_width=6,
                 line_style=0, pcb_color='rgba(0, 0, 0, 0.000)', schematic_color='rgba(0, 0, 0, 0.000)',
                 priority=1),
            dict(name='Power', clearance=0.15, track_width=0.5, via_diameter=0.6, via_drill=0.3,
                 diff_pair_width=0.2, diff_pair_gap=0.25, diff_pair_via_gap=0.25,
                 microvia_diameter=0.3, microvia_drill=0.1, bus_width=12, wire_width=6,
                 line_style=0, pcb_color='rgba(0, 0, 0, 0.000)', schematic_color='rgba(0, 0, 0, 0.000)',
                 priority=2),
        ],
        'meta': {'version': 4},
        'net_colors': None,
        'netclass_assignments': None,
        'netclass_patterns': [
            {'netclass': 'USB_HS_90R', 'pattern': '*_DP'},
            {'netclass': 'USB_HS_90R', 'pattern': '*_DN'},
            {'netclass': 'Power', 'pattern': 'VBUS'},
            {'netclass': 'Power', 'pattern': 'P?_VBUS'},
        ],
    }
    json.dump(d, open(pro, 'w'), indent=2)


def main():
    items, lib_syms = build()
    blocks, pw, ph = layout(items)
    sch = emit(items, blocks, lib_syms, pw, ph)
    with open(os.path.join(OUT, PROJECT + '.kicad_sch'), 'w') as f:
        f.write(dump(sch) + '\n')
    write_project(custom_symbols())
    print('parts: %d, placed units: %d, page %.0f x %.0f mm' % (len(design.parts), len(items), pw, ph))


if __name__ == '__main__':
    main()
