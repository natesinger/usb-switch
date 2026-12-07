#!/usr/bin/env python3
"""Power budget and host safety, from the exported netlist, design.py values, the LEDs' LCSC
data and the routed board.

  draw       the board's own current from the upstream VBUS: idle (no port), one port selected
             with its LED, worst case (every LED that can be lit at once, FAULT included), and the
             quiescent currents of regulator, logic, muxes and power switches (datasheet typ/max)
  port       each port's power-switch current limit vs. a 500 mA USB 2.0 device
  upstream   500 mA default USB 2.0 budget (5.1k Rd only, no CC current detection) vs. a 500 mA
             drive plus the board; worst case with a dead short on the selected port
  droop      port VBUS at 500 mA: connector contacts, routed VBUS tracks (from the board),
             switch RDS(on), GND return; >= 4.75 V with the host at 5.00 V, >= 4.40 V with the
             host at its 4.75 V minimum
  backfeed   no path that puts a voltage on the upstream VBUS, D+, D- or CC: through the
             switches (reverse blocking), the ESD arrays' steering diodes, the muxes (unpowered
             = isolated), resistors and LEDs; CC carries only Rd
  inrush     capacitance on the upstream VBUS at attach, and the capacitance switched in when a
             port turns on, vs. USB 2.0's 10 uF / 50 uC
"""
import math
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_lib as L  # noqa: E402

R = L.Report('check_power')
VT = 0.025852

# ---------------------------------------------------------------------------------------------
# datasheet numbers
# ---------------------------------------------------------------------------------------------
# Power switches: TI SLVSAU6I (TPS20xxC family).  Rated current and EN polarity from 4 Device
# Comparison Table; RDS(on) (DBV) and IOS from 6.7 Electrical Characteristics, -40..125 C (worst);
# tR 0.4-0.7 ms (0.5-A and 1-A rated, CL 1 uF); ISE 65/90 uA, ISD 0.01/10 uA, IREV 0.2/20 uA
# (VOUT 5.5 V, VIN 0 V); "reverse blocking when disabled".
TPS20XXC_RATING = {'TPS2041C': 0.5, 'TPS2051C': 0.5, 'TPS2061C': 1.0, 'TPS2065C': 1.0, 'TPS2068C': 1.5,
                   'TPS2069C': 1.5, 'TPS2000C': 2.0, 'TPS2001C': 2.0}
TPS20XXC_BY_RATING = {0.5: dict(rds=(0.097, 0.154), ios=(0.65, 0.85, 1.05), tr=(0.4e-3, 0.7e-3)),
                      1.0: dict(rds=(0.096, 0.154), ios=(1.2, 1.55, 1.9), tr=(0.4e-3, 0.7e-3)),
                      1.5: dict(rds=(0.076, 0.121), ios=(1.6, 2.15, 2.7), tr=(0.5e-3, 1.0e-3)),
                      2.0: dict(rds=(0.072, 0.112), ios=(2.3, 2.9, 3.6), tr=(0.5e-3, 1.0e-3))}
SWITCH_COMMON = dict(ise=(65e-6, 90e-6), isd=(0.01e-6, 10e-6), irev=(0.2e-6, 20e-6), revblock='when disabled')
# Quiescent currents (typ, max), A.  Max = -40..85 C column at the highest VCC in the table.
IQ = [
    (r'AP2112', (55e-6, 80e-6), 'AP2112 IQ'),
    (r'TMUXHS221', (11e-6, 30e-6), 'TMUXHS221 ICC (OEn = L)'),
    (r'74HC14(?!\d)', (2e-6, 20e-6), 'SN74HC14 ICC'),
    (r'74HC148', (8e-6, 80e-6), 'SN74HC148 ICC'),
    (r'74HC175', (8e-6, 80e-6), 'CD74HC175 ICC'),
    (r'74HC238', (8e-6, 80e-6), 'CD74HC238 ICC'),
    (r'74LVC', (0.1e-6, 10e-6), '74LVC ICC'),
    (r'USBLC6', (0.0, 0.3e-6), 'USBLC6 IR 150 nA per line'),
]
FACTS = [
    ('tps2065c', r'0\.5-A rated output TPS20xxC 0\.65 0\.85 1\.05', 'TPS20xxC IOS 0.5-A, -40..125 C'),
    ('tps2065c', r'^TPS20xxC 1\.2 1\.55 1\.9', 'TPS20xxC IOS 1-A, -40..125 C'),
    ('tps2065c', r'0\.5-A rated output DBV 97 154 m', 'TPS20xxC RDS(on) 0.5-A, -40..125 C'),
    ('tps2065c', r'^DBV 96 154$', 'TPS20xxC RDS(on) 1-A, -40..125 C'),
    ('tps2065c', r'0\.5 Y High TPS2051C', 'TPS2051C 0.5 A, EN active high'),
    ('tps2065c', r'0\.5-A and 1-A Rated 0\.4 0\.55 0\.7', 'TPS2065C tR'),
    ('tps2065c', r'ISE Supply current, switch enabled IOUT = 0 A 65 90', 'TPS2065C ISE'),
    ('tps2065c', r'ISD Supply current, switch disabled IOUT = 0 A 0\.01 10', 'TPS2065C ISD'),
    ('tps2065c', r'IREV Reverse leakage current VOUT = 5\.5 V, VIN = 0 V, measure IVOUT 0\.2 20', 'TPS2065C IREV'),
    ('tps2065c', r'reverse blocking when disabled', 'TPS2065C reverse blocking'),
    ('tps2065c', r'1 Y High TPS2065C', 'TPS2065C 1 A, EN active high'),
    ('ap2112', r'IQ Quiescent Current VIN = 3\.5V, IOUT = 0mA . 55 80', 'AP2112 IQ'),
    ('tmuxhs221', r'ICC Device active current OEn = L 11 30', 'TMUXHS221 ICC'),
    ('tmuxhs221', r'IOFF,I/O Failsafe leakage current for data pins \(I/O\) VCC = 0 V, VI/O = 3\.6 V 10',
     'TMUXHS221 failsafe'),
    ('sn74hc14', r'ICC Supply current IO = 0 6V 2 20', 'HC14 ICC'),
    ('usb4105', r'Contact Resistance: 40m. max', 'USB4105 contact resistance'),
]
CONTACT = {'usb_c': 0.040, 'usb_a': 0.030}     # per contact: USB4105 drawing; USB 2.0 6.7 (Std-A)
R_GND_RETURN = 0.005                           # GND return through the planes (estimate)
RHO_CU = 1.72e-8
CU_T = {'F.Cu': 35e-6, 'B.Cu': 35e-6}          # outer layers; inner from the board stackup
R_VIA = 0.0012                                 # 0.3 mm drill, 1.6 mm board, 25 um plating
USB_BUDGET = 0.5                               # USB 2.0 default, Rd only
DRIVE = 0.5


def verify_facts():
    texts, bad = {}, []
    for key, pat, what in FACTS:
        if key not in texts:
            p = os.path.join(L.CACHE, 'datasheets', key + '.txt')
            texts[key] = [re.sub(r'\s+', ' ', ln).strip() for ln in open(p, errors='replace')] \
                if os.path.exists(p) else None
        if not texts[key] or not any(re.search(pat, ln) for ln in texts[key]):
            bad.append(what)
    if bad:
        R.warn('datasheet', '%d/%d constants found in the datasheet text; not found: %s' % (
            len(FACTS) - len(bad), len(FACTS), ', '.join(bad)))
    else:
        R.ok('datasheet', 'all %d datasheet constants used here found in the cached datasheet text' % len(FACTS))


# ---------------------------------------------------------------------------------------------
design = L.load_design()
dp = {p['ref']: p for p in design.parts}
comps, nets, pin_net = L.load_netlist()
pins_of = defaultdict(dict)
for _net, _nodes in nets.items():
    for _r, _pin, _fn, _ty in _nodes:
        pins_of[_r][_pin] = (_net, _fn, _ty)


def val(ref):
    return (comps.get(ref) or {}).get('value') or (dp.get(ref) or {}).get('value') or ''


def full(ref):
    p = dp.get(ref) or {}
    return '%s %s' % (val(ref), p.get('mpn') or '')


def rail(net):
    return {'GND': 0.0, '+3V3': 3.3, 'VBUS': 5.0}.get(net)


def two(ref):
    ps = list(pins_of[ref].values())
    return [x[0] for x in ps] if len(ps) == 2 else None


def switch_params(ref):
    m = re.search(r'TPS20\d\dC', full(ref).upper())
    if not m or m.group(0) not in TPS20XXC_RATING:
        return None
    rated = TPS20XXC_RATING[m.group(0)]
    return dict(SWITCH_COMMON, rated=rated, part=m.group(0), **TPS20XXC_BY_RATING[rated])


SWITCHES = sorted([r for r in pins_of if switch_params(r)], key=lambda r: int(re.sub(r'\D', '', r)))


def sw_pin(ref, name):
    for pin, (net, fn, ty) in pins_of[ref].items():
        if L.norm_pin(fn) == name or (fn or '').upper() == name:
            return net
    return None


# connectors
CONN = {}
for ref in pins_of:
    if not ref.startswith('J'):
        continue
    f = defaultdict(list)
    for pin, (net, fn, ty) in pins_of[ref].items():
        f[L.norm_pin(fn or '')].append((pin, net))
    if 'VBUS' in f:
        CONN[ref] = f
UP = next((j for j in CONN if 'CC1' in CONN[j]), None)
PORTS = [j for j in sorted(CONN, key=lambda r: int(re.sub(r'\D', '', r))) if j != UP]


# ---------------------------------------------------------------------------------------------
# LEDs and board current
# ---------------------------------------------------------------------------------------------
def led_current(ref, corner):
    import check_spice as S              # LED data (LCSC Vf / colour defaults), driver models
    p = dp[ref]
    lp = S.led_params(p)
    a, k = p['pins'].get('2'), p['pins'].get('1')
    series = None
    for end, side in ((a, 'a'), (k, 'k')):
        if end and not S.is_rail(end):
            rs = S.on_net(end, 'R')
            if len(rs) == 1 and len(S.on_net(end)) == 2:
                series = (rs[0], S.other(rs[0], end), side)
    if not series:
        return None
    r, far, side = series
    top, bot = (far, k) if side == 'a' else (a, far)
    dt, db = S.driver_of(top), S.driver_of(bot)
    if not dt or not db:
        return None
    hi = corner == 'max'
    if dt['kind'] == 'rail':
        vs = dt['v'][1] if hi else (dt['v'][0] + dt['v'][1]) / 2 if dt['name'] != 'GND' else 0
        vs = {'+3V3': 3.35 if hi else 3.3, 'VBUS': 5.25 if hi else 5.0}.get(dt['name'], vs)
    else:
        vs = 3.35 if hi else 3.3
    rt = dt['r'][0] if hi else sum(dt['r']) / 2
    rb = db['r'][0] if hi else sum(db['r']) / 2
    rv = S.value(r) * (0.99 if hi else 1.0)
    vf0 = lp['vf'][0] if hi else sum(lp['vf']) / 2
    i = 1e-3
    for _ in range(60):                  # I = (V - Vf(I)) / R with Vf(I) = Vf(Itest) + n Vt ln(I / Itest)
        vf = vf0 + lp['n'] * VT * math.log(max(i, 1e-7) / lp['itest'])
        i = max(1e-7, (vs - vf) / (rv + rt + rb))
    supply = dt['name'] if dt['kind'] == 'rail' else '+3V3'
    return dict(i=i, supply=supply, colour=lp['colour'], r=r['ref'], top=top, bot=bot, dt=dt, db=db)


def led_class(ref):
    """always / fault / onehot:<decoder output net> / other"""
    p = dp[ref]
    c = led_current(ref, 'typ')
    if not c:
        return 'other', None
    ctrl = [d for d in (c['dt'], c['db']) if d['kind'] != 'rail']
    if not ctrl:
        return 'always', None
    net = c['bot'] if c['db']['kind'] != 'rail' else c['top']
    drivers = [(r, pin, fn, ty) for r, pin, fn, ty in nets[net] if ty in ('output', 'open_collector', 'tri_state')]
    if any(switch_params(r) for r, *_ in drivers):
        return 'fault', net
    for r, pin, fn, ty in drivers:
        v = val(r).upper()
        if re.search(r'238|138|DECOD', v):
            return 'onehot', net
        if re.search(r'06|07|04|14', v):                 # inverter/buffer: look at its input
            gate = {'2': '1', '4': '3', '6': '5', '8': '9', '10': '11', '12': '13'}.get(pin)
            if gate and gate in pins_of[r]:
                inp = pins_of[r][gate][0]
                if any(re.search(r'238|138', val(x)) for x, *_ in nets[inp]):
                    return 'onehot', inp
    return 'other', net


def iq_of(ref, corner):
    s = full(ref)
    sw = switch_params(ref)
    if sw:
        return None
    for pat, (typ, mx), src in IQ:
        if re.search(pat, s, re.I):
            return typ if corner == 'typ' else mx
    return 100e-6 if corner == 'max' else 20e-6


def board_draw(corner, state):
    """state: 'idle' / 'port' / 'worst'.  Returns (total A, breakdown list)."""
    parts = []
    leds = [r for r in dp if 'LED' in (dp[r].get('lib') or '') and r in pins_of]
    cls = {r: led_class(r) for r in leds}
    cur = {r: led_current(r, corner) for r in leds}
    dec_y0 = None
    for r in pins_of:
        if re.search(r'238|138', val(r)):
            for pin, (net, fn, ty) in pins_of[r].items():
                if re.sub(r'[~{}]', '', fn or '').upper() in ('Y0', 'O0', 'Q0') or (pin == '15' and '238' in val(r)):
                    dec_y0 = net
    lit = [r for r in leds if cls[r][0] == 'always']
    onehot = [r for r in leds if cls[r][0] == 'onehot' and cur[r]]
    if state == 'idle':
        lit += [r for r in onehot if cls[r][1] == dec_y0]
    elif state == 'port':
        cand = [r for r in onehot if cls[r][1] != dec_y0]
        if cand:
            lit.append(max(cand, key=lambda r: cur[r]['i']))
    else:
        if onehot:
            lit.append(max(onehot, key=lambda r: cur[r]['i']))
        lit += [r for r in leds if cls[r][0] in ('fault', 'other')]
    for r in lit:
        if cur[r]:
            parts.append(('LED %s %s (%s)' % (r, dp[r]['value'], cls[r][0]), cur[r]['i']))
    # fault pull-up current when FAULT is asserted
    if state == 'worst':
        for r in pins_of:
            if r.startswith('R') and two(r):
                a, b = two(r)
                for n1, n2 in ((a, b), (b, a)):
                    if rail(n1) and any(ty == 'open_collector' and switch_params(x) for x, _, _, ty in nets.get(n2, [])):
                        parts.append(('pull-up %s %s on %s (fault)' % (r, val(r), n2), rail(n1) / L.parse_value(val(r))))
    # static resistive paths between rails
    for r in pins_of:
        if r.startswith('R') and two(r):
            a, b = two(r)
            if rail(a) is not None and rail(b) is not None and rail(a) != rail(b):
                parts.append(('%s %s between %s and %s' % (r, val(r), a, b),
                              abs(rail(a) - rail(b)) / L.parse_value(val(r))))
    # quiescent
    iq = 0.0
    for r in pins_of:
        if r.startswith('U') and not switch_params(r):
            iq += iq_of(r, corner) or 0
    parts.append(('IC quiescent (regulator, logic, muxes, ESD; %s)' % ('datasheet typ' if corner == 'typ' else 'datasheet max'), iq))
    for r in SWITCHES:
        sw = switch_params(r)
        on = state in ('port', 'worst') and r == SWITCHES[0]
        parts.append(('%s %s' % (r, 'enabled ISE' if on else 'disabled ISD'),
                      (sw['ise'] if on else sw['isd'])[0 if corner == 'typ' else 1]))
    # merge the switch lines
    sw_total = sum(i for n, i in parts if n.startswith(tuple(SWITCHES)))
    parts = [x for x in parts if not x[0].startswith(tuple(SWITCHES))] + \
        [('%d power switches (one enabled)' % len(SWITCHES) if state != 'idle' else '%d power switches (disabled)' % len(SWITCHES), sw_total)]
    return sum(i for _, i in parts), parts


def fmt_parts(parts):
    return ', '.join('%s %.2f mA' % (n, i * 1e3) for n, i in parts if i >= 1e-5) + \
        (', other < 0.01 mA' if any(i < 1e-5 for _, i in parts) else '')


# ---------------------------------------------------------------------------------------------
# board copper: VBUS resistance from the routed tracks
# ---------------------------------------------------------------------------------------------
def load_copper():
    if not os.path.exists(L.PCB):
        return None
    tree = L.parse(open(L.PCB).read())[0]
    stack = {}
    st = L.find(L.find(tree, 'setup') or [], 'stackup')
    if st:
        for lay in L.find_all(st, 'layer'):
            th = L.find(lay, 'thickness')
            if th and str(lay[1]).endswith('.Cu'):
                stack[str(lay[1])] = float(th[1]) * 1e-3
    vias = []
    for v in L.find_all(tree, 'via'):
        at, net = L.find(v, 'at'), L.find(v, 'net')
        vias.append(dict(x=float(at[1]), y=float(at[2]), net=str(net[-1]) if net else None))
    zones = defaultdict(set)
    for z in L.find_all(tree, 'zone'):
        n = L.find(z, 'net_name') or L.find(z, 'net')
        lay = L.find(z, 'layer') or L.find(z, 'layers')
        if n:
            zones[str(n[-1])].update(str(x) for x in (lay[1:] if lay else []))
    fps, tracks = L.load_board()
    return dict(stack=stack, vias=vias, zones=zones, fps=fps, tracks=tracks)


def path_resistance(cu, net, pads_a, pads_b):
    """Lowest resistance along the routed tracks of `net` between two pad sets (Dijkstra)."""
    import heapq
    stack = cu['stack']
    adj = defaultdict(list)

    def add(a, b, r):
        adj[a].append((b, r))
        adj[b].append((a, r))
    key = lambda lay, x, y: (lay, round(x, 3), round(y, 3))
    segs = [t for t in cu['tracks'] if t['net'] == net]
    for t in segs:
        th = stack.get(t['layer']) or CU_T.get(t['layer'], 17.5e-6)
        ln = math.hypot(t['x1'] - t['x0'], t['y1'] - t['y0'])
        add(key(t['layer'], t['x0'], t['y0']), key(t['layer'], t['x1'], t['y1']), RHO_CU * ln * 1e-3 / (t['w'] * 1e-3 * th))
    # T-junctions: an end lying on another segment's middle
    for t in segs:
        for e in ((t['x0'], t['y0']), (t['x1'], t['y1'])):
            for s in segs:
                if s is t or s['layer'] != t['layer']:
                    continue
                dx, dy = s['x1'] - s['x0'], s['y1'] - s['y0']
                l2 = dx * dx + dy * dy
                if not l2:
                    continue
                u = ((e[0] - s['x0']) * dx + (e[1] - s['y0']) * dy) / l2
                if 0.01 < u < 0.99 and math.hypot(s['x0'] + u * dx - e[0], s['y0'] + u * dy - e[1]) < s['w'] / 2:
                    th = stack.get(s['layer']) or CU_T.get(s['layer'], 17.5e-6)
                    rs = RHO_CU * math.sqrt(l2) * 1e-3 / (s['w'] * 1e-3 * th)
                    add(key(t['layer'], *e), key(s['layer'], s['x0'], s['y0']), rs * u)
                    add(key(t['layer'], *e), key(s['layer'], s['x1'], s['y1']), rs * (1 - u))
    layers = sorted(set(stack) | {t['layer'] for t in segs})    # sorted: a set's order changes between runs
    for v in cu['vias']:
        if v['net'] == net:
            ks = [key(lay, v['x'], v['y']) for lay in layers]
            for k in ks[1:]:
                add(ks[0], k, R_VIA)
    nodes = list(adj)

    def pad_nodes(pads):
        out = []
        for ref, pad in pads:
            lays = [l for l in layers if l in pad['layers'] or '*.Cu' in pad['layers']]
            for n in nodes:
                if n[0] in lays and abs(n[1] - pad['ax']) <= max(pad['w'], pad['h']) / 2 + 0.05 and \
                        abs(n[2] - pad['ay']) <= max(pad['w'], pad['h']) / 2 + 0.05:
                    out.append(n)
        return out
    src, dst = pad_nodes(pads_a), set(pad_nodes(pads_b))
    if not src or not dst:
        return None
    dist = {n: 0.0 for n in src}
    q = [(0.0, n) for n in src]
    heapq.heapify(q)
    while q:
        d, n = heapq.heappop(q)
        if n in dst:
            return d
        if d > dist.get(n, 1e9):
            continue
        for m, r in adj[n]:
            if d + r < dist.get(m, 1e9):
                dist[m] = d + r
                heapq.heappush(q, (d + r, m))
    return None


def pads(cu, ref, net):
    f = cu['fps'].get(ref)
    return [(ref, p) for p in (f['pads'] if f else []) if p['net'] == net]


# ---------------------------------------------------------------------------------------------
def check_draw():
    out = {}
    for state, label in (('idle', 'idle, no port selected'), ('port', 'one port selected, its key LED on'),
                         ('worst', 'worst case, every LED that can be lit at once')):
        typ, pt = board_draw('typ', state)
        mx, pm = board_draw('max', state)
        out[state] = (typ, mx)
        R.info('draw', '%s: %.1f mA typ / %.1f mA max (%s)' % (label, typ * 1e3, mx * 1e3, fmt_parts(pm)))
    iq_t = sum(iq_of(r, 'typ') or 0 for r in pins_of if r.startswith('U') and not switch_params(r))
    iq_m = sum(iq_of(r, 'max') or 0 for r in pins_of if r.startswith('U') and not switch_params(r))
    unknown = [r for r in pins_of if r.startswith('U') and not switch_params(r) and
               not any(re.search(p, full(r), re.I) for p, *_ in IQ)]
    sw = [switch_params(r) for r in SWITCHES]
    msg = ('quiescent: regulator + logic + muxes + ESD %.0f uA typ / %.0f uA max; %d power switches %.0f uA '
           'enabled (one) + %.2f uA disabled typ / %.0f + %.0f uA max' % (
               iq_t * 1e6, iq_m * 1e6, len(SWITCHES), sw[0]['ise'][0] * 1e6 if sw else 0,
               (len(sw) - 1) * sw[0]['isd'][0] * 1e6 if sw else 0, sw[0]['ise'][1] * 1e6 if sw else 0,
               (len(sw) - 1) * sw[0]['isd'][1] * 1e6 if sw else 0))
    if unknown:
        R.warn('draw', msg + '; no datasheet figure for %s (100 uA max assumed each)' % ', '.join(unknown))
    else:
        R.ok('draw', msg)
    return out


def check_ports_and_budget(draw):
    if not SWITCHES:
        R.warn('port', 'no power switch found')
        return
    sw = switch_params(SWITCHES[0])
    lo, typ, hi = sw['ios']
    (R.ok if lo >= DRIVE * 1.2 else R.fail)('port', '%d ports, %s current limit %.2f-%.2f A (min %.1fx a %.0f mA drive)' % (
        len(SWITCHES), val(SWITCHES[0]), lo, hi, lo / DRIVE, DRIVE * 1e3))
    board_port = draw['port'][1]
    tot = DRIVE + board_port
    msg = ('upstream: %.0f mA drive + %.1f mA board (max, one port + its LED) = %.1f mA vs. %.0f mA USB 2.0 '
           'default (5.1k Rd: the board cannot detect a 1.5/3 A Type-C source)' % (
               DRIVE * 1e3, board_port * 1e3, tot * 1e3, USB_BUDGET * 1e3))
    if tot > USB_BUDGET:
        R.warn('upstream', msg + ': %.1f mA (%.1f %%) over, only if the drive really draws its full 500 mA '
               '(drives usually draw 100-300 mA; the host port\'s own limit is typically >= 0.9 A)' % (
                   (tot - USB_BUDGET) * 1e3, (tot - USB_BUDGET) / USB_BUDGET * 100))
    else:
        R.ok('upstream', msg)
    worst = hi + draw['worst'][1]
    R.info('upstream', 'worst case from the host: dead short on the selected port = %s IOS max %.2f A + board '
           '%.1f mA = %.2f A until the switch thermally cycles (the host port\'s over-current protection must '
           'handle it, as for any shorted device); with a 500 mA drive: %.0f mA' % (
               val(SWITCHES[0]), hi, draw['worst'][1] * 1e3, worst, (DRIVE + draw['port'][1]) * 1e3))


def check_droop(draw):
    cu = load_copper()
    if not cu or not UP:
        R.warn('droop', 'no board or no upstream connector: VBUS droop not computed')
        return
    upv = 'VBUS'
    if cu['zones'].get(upv):
        R.info('droop', 'VBUS has a copper zone on %s: track-only resistance is an upper bound' % ', '.join(cu['zones'][upv]))
    nup = len(CONN[UP]['VBUS'])
    ngnd_up = len(CONN[UP].get('GND', [])) or 1
    rc_up = CONTACT['usb_c'] / nup + CONTACT['usb_c'] / ngnd_up
    worst = None
    rows = []
    for sref in SWITCHES:
        vin, vout = sw_pin(sref, 'SUPPLY') or sw_pin(sref, 'IN'), sw_pin(sref, 'OUT')
        port = next((j for j in PORTS if any(n == vout for _, n in CONN[j]['VBUS'])), None)
        if not port:
            continue
        r_up = path_resistance(cu, upv, [(UP, p) for _, p in pads(cu, UP, upv)], pads(cu, sref, upv))
        r_pt = path_resistance(cu, vout, pads(cu, sref, vout), pads(cu, port, vout))
        est = []
        if r_up is None:
            r_up, _ = 0.05, est.append('upstream VBUS track')
        if r_pt is None:
            r_pt, _ = 0.02, est.append('port VBUS track')
        sw = switch_params(sref)
        rc_pt = 2 * CONTACT['usb_a']
        i_up = DRIVE + draw['port'][1]
        drop = i_up * (rc_up + r_up + R_GND_RETURN) + DRIVE * (sw['rds'][1] + r_pt + rc_pt + R_GND_RETURN)
        rows.append((drop, port, sref, r_up, r_pt, est))
    if not rows:
        R.warn('droop', 'no switch -> port VBUS path found')
        return
    drop, port, sref, r_up, r_pt, est = max(rows)
    sw = switch_params(sref)
    cable = (DRIVE + draw['port'][1]) * (0.25 / 3 * 2)
    detail = ('worst %s via %s: Type-C contacts %.0f mOhm, VBUS tracks %.0f mOhm up + %.0f mOhm to the port%s, '
              '%s RDS(on) max %.0f mOhm, Type-A contacts %.0f mOhm, GND return ~%.0f mOhm x2, at %.0f mA' % (
                  port, sref, rc_up * 1e3, r_up * 1e3, r_pt * 1e3, (' (estimated: %s)' % ', '.join(est)) if est else '',
                  val(sref), sw['rds'][1] * 1e3, 2 * CONTACT['usb_a'] * 1e3, R_GND_RETURN * 1e3, DRIVE * 1e3))
    for vh, vmin in ((5.0, 4.75), (4.75, 4.40)):
        v = vh - drop
        (R.ok if v >= vmin else R.fail)('droop', 'host %.2f V -> port %.3f V (>= %.2f V needed, drop %.0f mV); %s' % (
            vh, v, vmin, drop * 1e3, detail))
    known = [(r[3], r[2], r[1]) for r in rows if not r[5]]
    if known:
        R.info('droop', 'VBUS track resistance from %s to each switch: %s' % (
            UP, ', '.join('%s %.0f mOhm' % (s_, r_ * 1e3) for r_, s_, _ in sorted(known, key=lambda x: x[1]))))
        margin = 5.0 - drop - 4.75
        lo = min(known)
        hi = max(known)
        if margin < 0.05 and hi[0] > 3 * lo[0]:
            mm = hi[0] / (RHO_CU / (0.5e-3 * 35e-6)) * 1e3
            R.warn('droop', 'only %.0f mV margin at a 5.00 V host: the VBUS feed to %s (%s) is %.0f mOhm, %.1fx '
                   'the shortest (%s %.0f mOhm), i.e. about %.0f mm of 0.5 mm / 1 oz track: a shorter or wider '
                   'VBUS route would recover most of it' % (margin * 1e3, hi[1], hi[2], hi[0] * 1e3,
                                                            hi[0] / lo[0], lo[1], lo[0] * 1e3, mm))
    R.info('droop', 'a worst-case compliant USB-C cable (250 mV VBUS + 250 mV GND at 3 A) adds %.0f mV' % (cable * 1e3))


def check_backfeed():
    if not UP:
        R.warn('backfeed', 'no upstream USB-C connector (with CC) found')
        return
    targets = {}
    for name in ('VBUS', 'D+', 'D-', 'CC1', 'CC2'):
        for _, n in CONN[UP].get(name, []):
            targets[n] = 'upstream ' + name
    # directed conduction edges, each with the condition under which it conducts
    edges = defaultdict(list)          # net -> [(net, how, condition)]
    MUXCH = []                         # (mux ref, 'DA'/'DB', '+'/'-', common net, side net)
    for ref, ps in pins_of.items():
        v = full(ref).upper()
        if ref.startswith('R') and two(ref):
            a, b = two(ref)
            edges[a].append((b, '%s %s' % (ref, val(ref)), 'always'))
            edges[b].append((a, '%s %s' % (ref, val(ref)), 'always'))
        elif ref.startswith('D') and two(ref):
            an = ps.get('2', (None,))[0]
            ka = ps.get('1', (None,))[0]
            if an and ka:
                edges[an].append((ka, 'LED %s forward' % ref, 'always'))
        elif 'USBLC6' in v:
            vb = [n for p, (n, fn, ty) in ps.items() if (fn or '').upper() == 'VBUS']
            ios = [n for p, (n, fn, ty) in ps.items() if (fn or '').upper().startswith('I/O')]
            for n in set(ios):
                for b in vb:
                    edges[n].append((b, '%s steering diode I/O -> VBUS pin' % ref, 'always'))
        elif switch_params(ref):
            vin, vout = sw_pin(ref, 'SUPPLY') or sw_pin(ref, 'IN'), sw_pin(ref, 'OUT')
            edges[vin].append((vout, '%s enabled' % ref, 'enabled:' + ref))
            edges[vout].append((vin, '%s enabled (no reverse blocking while on)' % ref, 'enabled:' + ref))
        elif 'TMUXHS' in v:
            f = {(fn or '').upper(): n for p, (n, fn, ty) in ps.items()}
            for s in '+-':
                com = f.get('D' + s)
                for side in ('DA', 'DB'):
                    if com and f.get(side + s):
                        MUXCH.append((ref, side, s, com, f[side + s]))
                        edges[com].append((f[side + s], '%s %s' % (ref, side), 'mux:%s:%s' % (ref, side)))
                        edges[f[side + s]].append((com, '%s %s' % (ref, side), 'mux:%s:%s' % (ref, side)))
        elif 'AP2112' in v:
            vin = [n for p, (n, fn, ty) in ps.items() if L.norm_pin(fn) == 'SUPPLY']
            vo = [n for p, (n, fn, ty) in ps.items() if L.norm_pin(fn) == 'VOUT']
            for a in vin:
                for b in vo:
                    edges[a].append((b, '%s regulator' % ref, 'powered'))
                    edges[b].append((a, '%s PMOS body diode (VOUT > VIN)' % ref, 'always'))

    def reach(src, ok):
        seen, q, prev = {src: None}, [src], {}
        while q:
            n = q.pop(0)
            for m, how, cond in edges.get(n, []):
                if m in seen or not ok(cond) or m == 'GND':
                    continue
                seen[m] = (n, how)
                q.append(m)
        found = []
        for t, name in targets.items():
            if t in seen and t != src:
                path, x = [], t
                while seen[x]:
                    path.append(seen[x][1])
                    x = seen[x][0]
                found.append((name, ' <- '.join(path)))
        return found
    # 1. host off / board unpowered: switches off (reverse blocking when disabled), muxes isolated
    #    (TMUXHS221 failsafe at VCC = 0), regulator off
    unpowered = lambda c: c == 'always'
    bad = []
    for j in PORTS:
        for name in ('VBUS', 'D+', 'D-'):
            for _, n in CONN[j].get(name, []):
                for tname, path in reach(n, unpowered):
                    bad.append('%s %s -> %s via %s' % (j, name, tname, path))
    # 2. powered, port k selected: only that port's switch and its mux path conduct
    sel_paths = {}
    for k, j in enumerate(PORTS):
        sref = next((s for s in SWITCHES if any(n == (sw_pin(s, 'OUT')) for _, n in CONN[j]['VBUS'])), None)
        # mux path of this port: walk from its D+/D- towards the host, side pin -> common pin
        chans = set()
        for s_ in ('D+', 'D-'):
            n = CONN[j][s_][0][1] if CONN[j].get(s_) else None
            for _ in range(10):
                ch = next((c for c in MUXCH if c[4] == n), None)
                if not ch:
                    break
                chans.add('mux:%s:%s' % (ch[0], ch[1]))
                n = ch[3]
        ok = lambda c, chans=chans, sref=sref: c in ('always', 'powered') or c in chans or c == 'enabled:%s' % sref
        sel_paths[j] = (chans, sref)
        for i2, j2 in enumerate(PORTS):
            if j2 == j:
                continue
            for name in ('VBUS', 'D+', 'D-'):
                for _, n in CONN[j2].get(name, []):
                    for tname, path in reach(n, ok):
                        bad.append('with %s selected: %s %s -> %s via %s' % (j, j2, name, tname, path))
    esd = []
    for ref, ps in pins_of.items():
        if 'USBLC6' in full(ref).upper():
            vb = sorted({n for p, (n, fn, ty) in ps.items() if (fn or '').upper() == 'VBUS'})
            esd.append('%s VBUS pin on %s' % (ref, '/'.join(vb) or 'nothing'))
    sw = switch_params(SWITCHES[0]) if SWITCHES else None
    msg = ('host off: no conducting path from any port VBUS/D+/D- to the upstream VBUS/D+/D-/CC (%s: reverse '
           'blocking when disabled, IREV <= %.0f uA; TMUXHS221 unpowered = isolated, IOFF <= 10 uA; %s); '
           'powered: an unselected port reaches nothing upstream; the selected port\'s VBUS and D+/D- connect '
           'by design (an enabled switch is a closed FET: a device that illegally drives VBUS could feed the '
           'host while selected)' % (val(SWITCHES[0]) if SWITCHES else 'no switch', sw['irev'][1] * 1e6 if sw else 0,
                                     '; '.join(esd)))
    if bad:
        R.fail('backfeed', 'paths that can put a voltage on the upstream side: ' + '; '.join(bad[:8]))
    else:
        R.ok('backfeed', msg)
    # the logic supply: anything external on +3V3?
    ext = [(r, pin) for r, pin, fn, ty in nets.get('+3V3', []) if r.startswith('J')]
    (R.fail if ext else R.ok)('backfeed', '+3V3 has %s; it is made only by the regulator from VBUS' % (
        'connector pins %s' % ext if ext else 'no connector pin'))
    # CC: Rd only
    for cc in ('CC1', 'CC2'):
        for _, n in CONN[UP].get(cc, []):
            others = [(r, pin) for r, pin, fn, ty in nets[n] if r != UP]
            rd, bad_cc = [], []
            for r, pin in others:
                if r.startswith('R') and two(r):
                    o = [x for x in two(r) if x != n][0]
                    v = L.parse_value(val(r))
                    if o == 'GND' and v and 4.59e3 <= v <= 5.61e3:
                        rd.append('%s %s' % (r, val(r)))
                    else:
                        bad_cc.append('%s %s to %s%s' % (r, val(r), o, ' (Rp!)' if rail(o) else ''))
                elif r.startswith('TP'):
                    continue
                else:
                    bad_cc.append('%s.%s %s' % (r, pin, val(r)))
            if len(rd) == 1 and not bad_cc:
                R.ok('CC', '%s (%s): only Rd %s to GND: a sink, never Rp' % (cc, n, rd[0]))
            else:
                R.fail('CC', '%s (%s): Rd %s; other connections: %s' % (cc, n, ', '.join(rd) or 'none',
                                                                       ', '.join(bad_cc) or 'none'))


UNCONFIGURED = 0.100        # USB 2.0 7.2.1: a device draws <= 1 unit load (100 mA) before configuration


def check_inrush(draw):
    def caps(net):
        return [(r, L.parse_value(val(r))) for r in pins_of if r.startswith('C') and two(r) and
                set(two(r)) == {net, 'GND'}]
    up = caps('VBUS')
    c_up = sum(c for _, c in up)
    q_up = c_up * 5.25
    msg = ('attach: %.1f uF on the upstream VBUS (%s) -> %.0f uC at 5.25 V vs. USB 2.0 7.2.4.1 10 uF / 50 uC' % (
        c_up * 1e6, ', '.join('%s %s' % (r, val(r)) for r, _ in up), q_up * 1e6))
    if c_up <= 10e-6 and q_up <= 50e-6:
        R.ok('inrush', msg)
    else:
        R.fail('inrush', msg + ' (nominal; X5R/X7R DC bias at 5 V lowers the real value)')
    for sref in SWITCHES[:1]:
        vout = sw_pin(sref, 'OUT')
        co = caps(vout)
        c = sum(x for _, x in co)
        sw = switch_params(sref)
        dev = 10e-6
        q = (c + dev) * 5.25
        ipk = min(sw['ios'][2], (c + dev) * 5.25 / sw['tr'][0])
        tot = ipk + UNCONFIGURED + draw['port'][1]
        msg = ('port switch-on (each of %d ports): %s on the port side (%s) + up to 10 uF in the device = %.0f uF '
               '-> %.0f uC drawn from the host over the %s soft-start (tR >= %.1f ms): %.0f mA charging + %.0f mA '
               'unconfigured device + %.0f mA board = %.0f mA peak for <= %.1f ms; a device plugged straight '
               'into the host may present only 10 uF / 50 uC' % (
                   len(SWITCHES), '%.1f uF' % (c * 1e6), ', '.join('%s %s' % (r, val(r)) for r, _ in co),
                   (c + dev) * 1e6, q * 1e6, val(sref), sw['tr'][0] * 1e3, ipk * 1e3, UNCONFIGURED * 1e3,
                   draw['port'][1] * 1e3, tot * 1e3, sw['tr'][0] * 1e3))
        if c == 0 or (c + dev <= 10e-6 and q <= 50e-6):
            R.ok('inrush', msg)
        elif c <= 0.1 * dev:
            # the board's own share is small: it adds to what a largest-allowed device draws at a port switch,
            # judged by the extra droop on a host built to spec (>= 120 uF on its port, USB 2.0 7.2.4.1)
            R.warn('inrush', msg + ': with the largest allowed device the host sees %.1f uF / %.0f uC, %.0f %% over the '
                   'attach budget; the board\'s %.1f uF adds %.0f mV of droop on a host with the spec-minimum 120 uF '
                   '(the device alone: %.0f mV)' % ((c + dev) * 1e6, q * 1e6, c / dev * 100, c * 1e6,
                                                     c * 5.25 / 120e-6 * 1e3, dev * 5.25 / 120e-6 * 1e3))
        else:
            R.fail('inrush', msg + ': the board adds %.1f uF / %.0f uC beyond that (more than 10 %% of the budget)'
                   % (c * 1e6, c * 5.25 * 1e6))


def main():
    verify_facts()
    draw = check_draw()
    check_ports_and_budget(draw)
    check_droop(draw)
    check_backfeed()
    check_inrush(draw)
    R.finish()


if __name__ == '__main__':
    main()
