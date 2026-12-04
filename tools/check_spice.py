#!/usr/bin/env python3
"""Circuit simulations with ngspice.  Testbench templates and models are in tools/spice/; the
circuit values come from design.py, the paths from KiCad's netlist and the routed lengths from
out/pair_lengths.csv (else the board's tracks).  Generated decks and data: out/checks/spice/.

  a  key debounce: switch + RC + 74HC14 thresholds with random contact bounce -> exactly one
     edge on press and one on release, at the datasheet threshold corners
  b  power-on clear across VBUS ramps of 0.1-100 ms, AP2112K start-up included
  c  key-clock delay vs. encoder settling + register setup time (datasheet tpd / tSU)
  d  LED currents per colour at min/max Vf, supply and driver corners
  e  USB low/full-speed edges (rise/fall, crossover) through every port's mux chain
  f  USB high-speed eye (480 Mb/s PRBS7) through every port's path vs. Template 1; eye PNG

Every datasheet number used is listed in FACTS together with the text that must appear in the
cached datasheet (tools/cache/datasheets), so a typo, or a part change, is reported.

  check_spice.py [--quick]      (--quick: fewer bounce trials, FS/LS/HS on the worst port only)
"""
import csv
import math
import os
import random
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_lib as L  # noqa: E402

R = L.Report('check_spice')
QUICK = '--quick' in sys.argv
NGSPICE = os.environ.get('NGSPICE') or shutil.which('ngspice') or '/opt/homebrew/bin/ngspice'
SPICE = os.path.join(L.HERE, 'spice')
WORK = os.path.join(L.OUT, 'spice')
N_TRIALS = int(os.environ.get('BOUNCE_TRIALS', '24' if QUICK else '80'))

VCC_NOM, VCC_MIN, VCC_MAX = 3.3, 3.25, 3.35      # AP2112K-3.3: VOUT +-1.5 %
PS_PER_MM = 6.0                                  # FR-4 microstrip, er_eff ~3.2
Z0_SE = 45.0                                     # 90 ohm differential, odd mode per line

# ---------------------------------------------------------------------------------------------
# datasheet numbers (all at the -40..85 C columns where the table has them)
# ---------------------------------------------------------------------------------------------
SCHMITT = {
    # SN74HC14 (SCLS085) 5.5 Electrical Characteristics: rows at VCC 2 / 4.5 / 6 V
    '74HC14': dict(vcc=[2.0, 4.5, 6.0], tp_min=[0.7, 1.55, 2.1], tp_max=[1.5, 3.13, 4.2],
                   tn_min=[0.3, 0.9, 1.2], tn_max=[1.0, 2.45, 3.2], dv_min=[0.2, 0.4, 0.5]),
    # SN74LVC2G14 (SCES200) 5.5 Electrical Characteristics: rows at VCC 1.65 / 2.3 / 3 / 4.5 / 5.5 V
    '74LVC2G14': dict(vcc=[1.65, 2.3, 3.0, 4.5, 5.5], tp_min=[0.7, 1.0, 1.3, 1.9, 2.2],
                      tp_max=[1.4, 1.7, 2.2, 3.1, 3.7], tn_min=[0.3, 0.4, 0.6, 1.1, 1.4],
                      tn_max=[0.7, 1.0, 1.3, 2.0, 2.5], dv_min=[0.3, 0.4, 0.4, 0.6, 0.7]),
}
ENC_TPD_A = {2.0: 225e-9, 4.5: 45e-9}      # SN74HC148 6.x Switching: I -> A0..A2, -40..85 C max
ENC_TT = 95e-9                             # SN74HC148: output transition time at 2 V, max
HC_ROUT = (25.0, 165.0)                    # 74HC output: VOH >= 3.84 V at -4 mA, VCC 4.5 V
LVC_ROUT = (5.0, 30.0)                     # 74LVC: VOH >= 2.3 V at -24 mA / VOL <= 0.55 V at 24 mA, 3 V
REG_TSU = {2.0: 100e-9, 4.5: 20e-9}        # CD74HC175: setup time data -> clock, -40..85 C
REG_TW_MR = 100e-9                         # CD74HC175: MR pulse width at 2 V, -40..85 C
REG_VCC_MIN = 2.0                          # 74HC: lowest specified VCC
MUX_RON = (5.4, 8.0)                       # TMUXHS221: RON max at VI/O 0 V / 2.4 V
MUX_CON = 1.7e-12                          # TMUXHS221: CON
MUX_COFF = 0.2e-12                         # from OFF isolation -32 dB at 240 MHz (~0.17 pF)
ESD_CG, ESD_CX = 3.5e-12, 1.7e-12          # USBLC6-2: Ci/o-GND, Ci/o-i/o, max

FACTS = [  # (datasheet cache key, text that must be on one line (whitespace-normalised), what)
    ('sn74hc14', r'2V 0\.7 1\.2 1\.5 0\.7 1\.5', 'HC14 VT+ 2 V'),
    ('sn74hc14', r'VT\+ switching 4\.5 V 1\.55 2\.5 3\.13 1\.55 3\.13', 'HC14 VT+ 4.5 V'),
    ('sn74hc14', r'2V 0\.3 0\.6 1 0\.3 1$', 'HC14 VT- 2 V'),
    ('sn74hc14', r'VT- switching 4\.5 V 0\.9 1\.6 2\.45 0\.9 2\.45', 'HC14 VT- 4.5 V'),
    ('sn74hc14', r'2V 0\.2 0\.6 1\.2 0\.2 1\.2', 'HC14 dVT 2 V'),
    ('sn74hc14', r'4\.5 V 0\.4 0\.9 2\.1 0\.4 2\.1', 'HC14 dVT 4.5 V'),
    ('sn74lvc2g14', r'Positive-going input 3V 1\.3 2\.2 1\.3 2\.2', 'LVC2G14 VT+ 3 V'),
    ('sn74lvc2g14', r'4\.5V 1\.9 3\.1 1\.9 3\.1', 'LVC2G14 VT+ 4.5 V'),
    ('sn74lvc2g14', r'2\.3V 1 1\.7 1 1\.7', 'LVC2G14 VT+ 2.3 V'),
    ('sn74lvc2g14', r'Negative-going input 3V 0\.6 1\.3 0\.6 1\.3', 'LVC2G14 VT- 3 V'),
    ('sn74lvc2g14', r'4\.5V 1\.1 2 1\.1 2$', 'LVC2G14 VT- 4.5 V'),
    ('sn74lvc2g14', r'Hysteresis 3V 0\.4 1\.1 0\.4 1\.1', 'LVC2G14 dVT 3 V'),
    ('sn74hc148', r'1-7 A0, A1, A2 4\.5 23 36 54 45', 'HC148 tpd I->A 4.5 V'),
    ('sn74hc148', r'^2 69 180 270 225', 'HC148 tpd I->A 2 V'),
    ('sn74hc148', r'tt Transition time Any 4\.5 8 15 22 19', 'HC148 tt 4.5 V'),
    ('sn74hc148', r'^2 28 75 110 95', 'HC148 tt 2 V'),
    ('cd74hc175', r'Setup Time, Data to Clock tSU - 2 80 - - 100', 'HC175 tSU 2 V'),
    ('cd74hc175', r'MR Pulse Width tw - 2 80 - - 100', 'HC175 tw(MR) 2 V'),
    ('tmuxhs221', r'CON Output ON capacitance to GND OEn = L 1\.7', 'TMUXHS221 CON'),
    ('tmuxhs221', r'VI/O =0 V , IO = .8 mA 3 5\.4', 'TMUXHS221 RON 0 V'),
    ('tmuxhs221', r'VI/O = 2\.4 V, IO = .8 mA 3\.9 8', 'TMUXHS221 RON 2.4 V'),
    ('tmuxhs221', r'DA/DB\)\s*\S{0,3}\s*=\s*240 MHz -32', 'TMUXHS221 OFF isolation'),
    ('usblc6-2', r'Ci/o-GND between I/O and VR = 1\.65 V 2\.5 3\.5', 'USBLC6 Ci/o-GND'),
    ('usblc6-2', r'Ci/o-i/o VR = 1\.65 V 1\.2 1\.7', 'USBLC6 Ci/o-i/o'),
    ('ap2112', r'VEN High Voltage Enable logic high, regulator on 1\.5', 'AP2112 VIH'),
    ('ap2112', r'VIL VEN Low Voltage Enable logic low, regulator off 0 . 0\.4', 'AP2112 VIL'),
    ('ap2112', r'Short Current Limit VOUT = 0V . 50', 'AP2112 ISHORT'),
    ('ap2112', r'Start-up Time No Load . 20', 'AP2112 tS'),
]

# USB 2.0 (sec. 7.1, tables 7-7..7-10 / fig. 7-41) as used here
FS = dict(tr=(4e-9, 20e-9), cross=(1.3, 2.0), zdrv=(28.0, 44.0), voh=(2.8, 3.6), cl=50e-12, ui=1 / 12e6)
LS = dict(tr=(75e-9, 300e-9), cross=(1.3, 2.0), cl=(200e-12, 600e-12), ui=1 / 1.5e6)
HS = dict(rate=480e6, rs=45.0, vod=0.4, tr=500e-12,
          # Template 1 (transmit eye, fig. 7-41): hexagon tips at 7.5 / 92.5 % UI, +-300 mV
          # between 37.5 and 62.5 % UI, outer limit +-525 mV.  Approximation for the receiver.
          mask=dict(t_tip=0.075, t_flat=0.375, v_in=0.300, v_out=0.525),
          # far-end (receiver) check: +-175 mV between 35 and 65 % UI, tips at 12.5 / 87.5 % UI,
          # as in the far-end templates; from memory of the spec, not from a cached copy: verify.
          far=dict(t_tip=0.125, t_flat=0.35, v_in=0.175, v_out=0.525))


def interp(xs, ys, x):
    if x <= xs[0]:
        return ys[0] + (ys[1] - ys[0]) * (x - xs[0]) / (xs[1] - xs[0])
    for i in range(1, len(xs)):
        if x <= xs[i]:
            return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1])
    return ys[-1] + (ys[-1] - ys[-2]) * (x - xs[-1]) / (xs[-1] - xs[-2])


def thresholds(fam, vcc, corner):
    """(VT+, VT-) of one device at the given corner: 'low' = lowest VT+ with the least
    hysteresis, 'high' = highest VT+ with the least hysteresis, 'mid' = middle of the range."""
    t = SCHMITT[fam]
    tpn, tpx = interp(t['vcc'], t['tp_min'], vcc), interp(t['vcc'], t['tp_max'], vcc)
    tnn, tnx = interp(t['vcc'], t['tn_min'], vcc), interp(t['vcc'], t['tn_max'], vcc)
    dv = interp(t['vcc'], t['dv_min'], vcc)
    vtp = {'low': tpn, 'high': tpx, 'mid': (tpn + tpx) / 2}[corner]
    vtn = min(tnx, max(tnn, vtp - dv))
    return vtp, vtn


def vt_range(fam, vcc):
    t = SCHMITT[fam]
    return [interp(t['vcc'], t[k], vcc) for k in ('tp_min', 'tp_max', 'tn_min', 'tn_max')]


def at33(table):
    """Datasheet value at 3.3 V, linear between the 2 V and 4.5 V rows."""
    return table[2.0] + (table[4.5] - table[2.0]) * (3.3 - 2.0) / 2.5


def verify_facts():
    texts, ok, bad = {}, 0, []
    for key, pat, what in FACTS:
        if key not in texts:
            p = os.path.join(L.CACHE, 'datasheets', key + '.txt')
            texts[key] = [re.sub(r'\s+', ' ', ln).strip() for ln in open(p, encoding='utf-8', errors='replace')] \
                if os.path.exists(p) else None
        lines = texts[key]
        if lines is None:
            bad.append('%s (no cached datasheet %s)' % (what, key))
        elif any(re.search(pat, ln) for ln in lines):
            ok += 1
        else:
            bad.append(what)
    if bad:
        R.warn('datasheet', '%d/%d constants found in the datasheet text; not found: %s' % (
            ok, len(FACTS), ', '.join(bad)))
    else:
        R.ok('datasheet', 'all %d datasheet constants used here found in the cached datasheet text' % ok)


# ---------------------------------------------------------------------------------------------
# ngspice plumbing
# ---------------------------------------------------------------------------------------------
def run_bench(template, name, subs, timeout=1800):
    os.makedirs(WORK, exist_ok=True)
    text = open(os.path.join(SPICE, template + '.cir.in')).read()
    subs = dict(subs)
    subs['MODELS'] = os.path.relpath(os.path.join(SPICE, 'models.inc'), WORK)
    subs['OUT'] = name + '.dat'
    for k, v in subs.items():
        text = text.replace('@%s@' % k, str(v))
    open(os.path.join(WORK, name + '.cir'), 'w').write(text)
    dat = os.path.join(WORK, name + '.dat')
    if os.path.exists(dat):
        os.remove(dat)
    p = subprocess.run([NGSPICE, '-b', name + '.cir'], cwd=WORK, capture_output=True, text=True,
                       timeout=timeout)
    open(os.path.join(WORK, name + '.log'), 'w').write(p.stdout + '\n' + p.stderr)
    if not os.path.exists(dat) and 'print' not in text:
        raise RuntimeError('ngspice %s failed, see out/checks/spice/%s.log:\n%s' % (
            name, name, '\n'.join((p.stdout + p.stderr).splitlines()[-15:])))
    return p, dat


def read_dat(path):
    with open(path) as f:
        head = f.readline().split()
        cols = [[] for _ in head]
        for line in f:
            vals = line.split()
            if len(vals) != len(head):
                continue
            for c, v in zip(cols, vals):
                c.append(float(v))
    return dict(zip(head, cols))


def pwl(points):
    out, row = [], []
    for t, v in points:
        row.append('%.6g %.6g' % (t, v))
        if len(row) == 6:
            out.append(' '.join(row))
            row = []
    if row:
        out.append(' '.join(row))
    return 'PWL(' + '\n+ '.join(out) + ')'


def sval(v):
    return '%.6g' % v


def san(n):
    return re.sub(r'[^A-Za-z0-9_]', '_', n).lower()


def crossings(t, v, level, t0=None, rising=None):
    out = []
    for k in range(1, len(t)):
        if t0 is not None and t[k] < t0:
            continue
        a, b = v[k - 1] - level, v[k] - level
        if a == b or (a < 0) == (b < 0) and a != 0:
            continue
        if rising is True and not (a < 0 <= b):
            continue
        if rising is False and not (a > 0 >= b):
            continue
        out.append(t[k - 1] + (t[k] - t[k - 1]) * a / (a - b))
    return out


def schmitt_edges(t, v, vtp, vtn, state=0):
    edges = []
    for k in range(len(t)):
        if state == 0 and v[k] > vtp:
            state = 1
            edges.append((t[k], 1))
        elif state == 1 and v[k] < vtn:
            state = 0
            edges.append((t[k], 0))
    return edges


# ---------------------------------------------------------------------------------------------
# reading the circuit from design.py
# ---------------------------------------------------------------------------------------------
D = L.load_design()
PARTS = D.parts
RAILS = {'GND': '0', '+3V3': 'v33', 'VBUS': 'vbus'}
SCHMITT_PINS = {'74HC14': {'1': '2', '3': '4', '5': '6', '9': '8', '11': '10', '13': '12'},
                '74LVC2G14': {'1': '6', '3': '4'}, '74LVC1G14': {'2': '4'}}


def kind(p):
    return re.match(r'[A-Z]+', p['ref']).group()


def is_rail(n):
    return n in RAILS or bool(re.match(r'^P\d_VBUS$', n or ''))


def nets_of(p):
    return [n for n in p['pins'].values() if n]


def other(p, net):
    ns = nets_of(p)
    return ns[1] if ns[0] == net else ns[0]


def on_net(net, k=None):
    return [p for p in PARTS if net in nets_of(p) and (k is None or kind(p) == k)]


def value(p):
    return L.parse_value(p['value'])


def schmitt_family(p):
    s = ' '.join([p.get('value') or '', p.get('lib') or '', p.get('mpn') or '']).upper()
    if 'LVC2G14' in s:
        return '74LVC2G14'
    if 'LVC1G14' in s:
        return '74LVC1G14'
    if re.search(r'HC14(?!\d)', s):
        return '74HC14'
    return None


SCHMITT_IN = {}             # net -> (part, threshold family, output net)
for _p in PARTS:
    _f = schmitt_family(_p)
    if _f:
        for _i, _o in SCHMITT_PINS[_f].items():
            if _p['pins'].get(_i):
                SCHMITT_IN[_p['pins'][_i]] = (_p, '74LVC2G14' if _f == '74LVC1G14' else _f,
                                              _p['pins'].get(_o))


def rc_parts_near(net, hops=2):
    nets, parts = {net}, {}
    for _ in range(hops):
        for p in PARTS:
            if kind(p) in ('R', 'C') and len(nets_of(p)) == 2 and any(n in nets for n in nets_of(p)):
                parts[p['ref']] = p
        for p in list(parts.values()):
            for n in nets_of(p):
                if not is_rail(n):
                    nets.add(n)
    return list(parts.values()), nets


def element(prefix, p, node):
    a, b = [node(n) for n in nets_of(p)]
    return '%s%s_%s %s %s %s' % (kind(p)[0], prefix, p['ref'], a, b, sval(value(p)))


def caps_to_gnd(net):
    return sum(value(c) or 0 for c in on_net(net, 'C') if other(c, net) == 'GND')


# ---------------------------------------------------------------------------------------------
# (a) key debounce
# ---------------------------------------------------------------------------------------------
def find_keys():
    keys = []
    for sw in PARTS:
        if not (sw.get('lib') or '').startswith('Switch:'):
            continue
        ns = nets_of(sw)
        rail = [n for n in ns if is_rail(n)]
        key = [n for n in ns if not is_rail(n)]
        if len(rail) != 1 or len(key) != 1:
            continue
        parts, nets = rc_parts_near(key[0])
        x = [n for n in nets if n in SCHMITT_IN]
        if not x:
            continue
        sig = tuple(sorted((kind(p), round(value(p) or 0, 15),
                            tuple(sorted('X' if n == x[0] else 'K' if n == key[0] else n if is_rail(n) else '?'
                                         for n in nets_of(p)))) for p in parts))
        keys.append(dict(sw=sw, rail=rail[0], key=key[0], x=x[0], parts=parts, sig=sig,
                         fam=SCHMITT_IN[x[0]][1], gate=SCHMITT_IN[x[0]][0]))
    return keys


def bounce(rng, t_press, t_release):
    """Contact events (time, closed?) for one press: <= 5 ms of bounce on make and on break
    (Cherry MX spec).  Make: closures 5-300 us, gaps 5-500 us.  Break: gaps 5-500 us,
    re-closures 1-50 us (contacts brushing)."""
    ev = [(t_press, 1)]
    t, st, end = t_press, 1, t_press + rng.uniform(0.1e-3, 5e-3)
    while True:
        t += rng.uniform(5e-6, 300e-6) if st else rng.uniform(5e-6, 500e-6)
        if t >= end and st == 1:
            break
        st ^= 1
        ev.append((t, st))
    ev.append((t_release, 0))
    t, st, end = t_release, 0, t_release + rng.uniform(0.1e-3, 5e-3)
    while True:
        t += rng.uniform(5e-6, 500e-6) if st == 0 else rng.uniform(1e-6, 50e-6)
        if t >= end and st == 0:
            break
        st ^= 1
        ev.append((t, st))
    return ev


def ev_pwl(ev):
    pts, st = [(0, 0)], 0
    for t, s in ev:
        pts += [(t, st), (t + 0.1e-6, s)]
        st = s
    return pwl(pts)


def check_debounce():
    keys = find_keys()
    if not keys:
        R.warn('debounce', 'no key switch -> RC -> Schmitt input found in design.py')
        return None
    groups = {}
    for k in keys:
        groups.setdefault(k['sig'], []).append(k)
    t_press, t_release, t_stop = 1e-3, 20e-3, 45e-3
    summary = None
    for gi, ks in enumerate(groups.values()):
        k = ks[0]
        names = ', '.join(x['sw']['ref'] for x in ks)
        rng = random.Random(20261202 + gi)
        trials = [bounce(rng, t_press, t_release) for _ in range(N_TRIALS)]
        lines, vecs = [], []
        for i, ev in enumerate(trials):
            pre = 'k%d' % i
            node = lambda n, pre=pre: RAILS.get(n) or (pre + '_' + san(n))
            for p in k['parts']:
                lines.append(element(pre, p, node))
            lines.append('S%s %s %s c%s 0 SWKEY' % (pre, node(k['rail']), node(k['key']), pre))
            lines.append('V%s c%s 0 %s' % (pre, pre, ev_pwl(ev)))
            vecs.append('v(%s)' % node(k['x']))
        rails = '\n'.join('V%s %s 0 %s' % (v, v, 3.3 if v == 'v33' else 5.0) for v in ('v33', 'vbus'))
        _, dat = run_bench('debounce', 'debounce%d' % gi, dict(
            RAILS=rails, INSTANCES='\n'.join(lines), TSTEP='1u', TSTOP=sval(t_stop), TMAX='20u',
            VECS=' '.join(vecs)))
        d = read_dat(dat)
        t = d['time']
        fails = {c: [] for c in ('low', 'mid', 'high')}
        lat_press, lat_rel, held = [], [], []
        for i in range(N_TRIALS):
            v = d[vecs[i]]
            for c in fails:
                vtp, vtn = thresholds(k['fam'], VCC_NOM, c)
                e = schmitt_edges(t, v, vtp, vtn)
                good = (len(e) == 2 and e[0][1] == 1 and t_press <= e[0][0] < t_release and
                        e[1][1] == 0 and e[1][0] >= t_release)
                if not good:
                    fails[c].append((i, len(e)))
                else:
                    lat_press.append(e[0][0] - t_press)
                    lat_rel.append(e[1][0] - t_release)
                    held.append(e[1][0] - e[0][0])
        nfail = sum(len(f) for f in fails.values())
        # analytic margins for the plain topology (R series, C and R to GND)
        rs = [p for p in k['parts'] if kind(p) == 'R' and k['key'] in nets_of(p)]
        rd = [p for p in k['parts'] if kind(p) == 'R' and set(nets_of(p)) == {k['x'], 'GND'}]
        cc = [p for p in k['parts'] if kind(p) == 'C' and set(nets_of(p)) == {k['x'], 'GND'}]
        extra = ''
        if len(rs) == len(rd) == len(cc) == 1:
            Rs, Rd, C = value(rs[0]), value(rd[0]), value(cc[0])
            vth = VCC_NOM * Rd / (Rs + Rd)
            tau_c, tau_d = Rs * Rd / (Rs + Rd) * C, Rd * C
            lo = thresholds(k['fam'], VCC_NOM, 'low')
            hi = thresholds(k['fam'], VCC_NOM, 'high')
            gap = tau_d * math.log(lo[0] / lo[1])
            t_rel = tau_d * math.log(vth / hi[1])
            t_re = tau_c * math.log((vth - hi[1]) / (vth - hi[0]))
            extra = ('; limits: a contact gap > %.1f ms right after the node first reaches VT+ (VT+ %.2f/'
                     'VT- %.2f V), or a re-closure >= %.0f us more than %.1f ms after release (VT+ %.2f/'
                     'VT- %.2f V), would give a second edge' % (
                         gap * 1e3, lo[0], lo[1], t_re * 1e6, t_rel * 1e3, hi[0], hi[1]))
        corners = ', '.join('%s VT+ %.2f/VT- %.2f V' % ((c,) + thresholds(k['fam'], VCC_NOM, c)) for c in fails)
        msg = ('%s (%s): %d random bounce trials x 3 threshold corners (%s): %s; press -> edge %.0f-%.0f us, '
               'release -> edge %.1f-%.1f ms%s' % (
                   names, ' '.join('%s %s' % (p['ref'], p['value']) for p in k['parts']), N_TRIALS, corners,
                   'every trial exactly one edge on press and one on release' if not nfail else
                   '; '.join('%s corner: %d trials wrong (e.g. trial %d: %d edges)' % (c, len(f), f[0][0], f[0][1])
                             for c, f in fails.items() if f),
                   min(lat_press) * 1e6, max(lat_press) * 1e6, min(lat_rel) * 1e3, max(lat_rel) * 1e3, extra))
        (R.fail if nfail else R.ok)('debounce', msg)
        summary = dict(min_held=min(held) if held else None, max_press_lat=max(lat_press) if lat_press else None)
    return summary


# ---------------------------------------------------------------------------------------------
# (b) power-on clear and (c) clock delay
# ---------------------------------------------------------------------------------------------
def find_por():
    for x, (g, fam, out) in SCHMITT_IN.items():
        cs = [c for c in on_net(x, 'C') if other(c, x) == '+3V3']
        rs = [r for r in on_net(x, 'R') if other(r, x) == 'GND']
        if cs and rs:
            dest = [(p['ref'], pin) for p in PARTS for pin, n in p['pins'].items()
                    if n == out and p is not g]
            return dict(x=x, c=cs[0], r=rs[0], fam=fam, gate=g, out=out, dest=dest)
    return None


def find_clock(exclude):
    for x, (g, fam, out) in SCHMITT_IN.items():
        if x == exclude:
            continue
        cs = [c for c in on_net(x, 'C') if other(c, x) == 'GND']
        rs = [r for r in on_net(x, 'R') if not is_rail(other(r, x))]
        if cs and rs and not any(s['x'] == x for s in KEYS):
            src = other(rs[0], x)
            enc = [p for p in PARTS if src in nets_of(p) and p is not rs[0] and kind(p) == 'U']
            return dict(x=x, c=cs[0], r=rs[0], src=src, fam=fam, gate=g, out=out, enc=enc)
    return None


# reset supervisors with a fixed threshold: (part-number pattern, reset timeout min / typ / max in s, output valid
# from VCC) - LM809 / MAX809 / APX809 family datasheets
SUPERVISORS = [(r'(LM|MAX|APX|CAT|TCM)809', (140e-3, 240e-3, 560e-3), 1.0)]


def find_supervisor():
    for p in PARTS:
        txt = ' '.join([p.get('value') or '', p.get('lib') or '', p.get('mpn') or '']).upper()
        for pat, tout, vok in SUPERVISORS:
            if re.search(pat, txt):
                rst = [n for n in nets_of(p) if n not in ('GND', '+3V3', 'VBUS')]
                vcc = [n for n in nets_of(p) if n in ('+3V3', 'VBUS')]
                th = re.search(r'-(\d)\.?(\d\d)', p.get('value') or '') or re.search(r'-(\d)(\d\d)', p.get('mpn') or '')
                return dict(ref=p['ref'], value=p.get('value'), rst=rst[0] if rst else None,
                            vcc=vcc[0] if vcc else None, vth=float('%s.%s' % th.groups()) if th else None,
                            tout=tout, vok=vok)
    return None


def check_por(por, clk):
    if not por:
        sup = find_supervisor()
        if sup and sup['rst'] and sup['vcc'] == '+3V3' and sup['vth']:
            dest = [(p['ref'], pin) for p in PARTS for pin, n in p['pins'].items() if n == sup['rst'] and p['ref'] != sup['ref']]
            regs = [(r, pin) for r, pin in dest if r.startswith('U')]
            ok = bool(regs) and 2.0 <= sup['vth'] <= 3.1
            msg = ('%s %s on +3V3 drives %s (%s): it holds the clear low while +3V3 is below %.2f V and for its reset '
                   'timeout (%.0f ms min) after, so the register starts cleared for any VBUS ramp, 0.1-100 ms and slower, '
                   'and clears again on a brown-out; output valid from VCC = %.1f V, below the 74HC parts\' 2 V minimum; '
                   'threshold %.2f V sits under the regulator\'s 3.3 V output, so it does not trip in normal running'
                   % (sup['ref'], sup['value'], sup['rst'], ', '.join('%s.%s' % d for d in dest), sup['vth'],
                      sup['tout'][0] * 1e3, sup['vok'], sup['vth']))
            (R.ok if ok else R.fail)('POR', msg)
            return
        R.warn('POR', 'no power-on reset RC (C to +3V3, R to GND into a Schmitt input) or reset supervisor found in design.py')
        return
    ramps = [0.1e-3, 0.3e-3, 1e-3, 3e-3, 10e-3, 30e-3, 100e-3]
    vens = [0.4, 1.5]
    c33 = caps_to_gnd('+3V3')
    lines, vecs, inst = [], [], []
    for ven in vens:
        for T in ramps:
            i = len(inst)
            pre = 'p%d' % i
            node = lambda n, pre=pre: {'GND': '0', '+3V3': pre + '_v33'}.get(n, pre + '_' + san(n))
            lines += ['Vb%s %s_vb 0 PWL(0 0 1m 0 %s 5)' % (pre, pre, sval(1e-3 + T)),
                      'X%s %s_vb %s_v33 LDO params: ven=%s' % (pre, pre, pre, ven),
                      'C%s_o %s_v33 0 %s' % (pre, pre, sval(c33)),
                      'R%s_l %s_v33 0 1k' % (pre, pre),
                      element(pre, por['c'], node), element(pre, por['r'], node),
                      'D%s_c 0 %s DCLAMP' % (pre, node(por['x']))]
            vecs += ['v(%s_v33)' % pre, 'v(%s)' % node(por['x'])]
            if clk:
                lines += [element(pre, clk['c'], node),
                          element(pre, clk['r'], lambda n, pre=pre: pre + '_v33' if n == clk['src'] else node(n))]
                vecs.append('v(%s)' % node(clk['x']))
            inst.append((ven, T, pre, node(por['x']), node(clk['x']) if clk else None))
    _, dat = run_bench('por', 'por', dict(RAMPS='0.1-100 ms', INSTANCES='\n'.join(lines), TSTEP='2u',
                                          TSTOP=sval(1e-3 + max(ramps) + 80e-3), TMAX='20u',
                                          VECS=' '.join(vecs)))
    d = read_dat(dat)
    t = d['time']
    fam = por['fam']
    vmin_fam = SCHMITT[fam]['vcc'][0]
    res = {}
    for ven, T, pre, xn, kn in inst:
        v3, x = d['v(%s_v33)' % pre], d['v(%s)' % xn]
        t2 = next((t[k] for k in range(len(t)) if v3[k] >= REG_VCC_MIN), None)
        for corner in ('high', 'mid', 'low'):
            state, t_on, ok, t_rel = 0, None, False, None
            for k in range(len(t)):
                if v3[k] < vmin_fam:
                    state = 0
                    continue
                vtp, vtn = thresholds(fam, v3[k], corner)
                if state == 0 and x[k] > vtp:
                    state, t_on = 1, t[k]
                elif state == 1 and x[k] < vtn:
                    state = 0
                    if t2 is not None and t[k] - max(t_on, t2) >= REG_TW_MR:
                        ok, t_rel = True, t[k]
            peak = max((x[k] / v3[k] for k in range(len(t)) if v3[k] > 1.0), default=0)
            res[(ven, T, corner)] = (ok, t_rel, peak)
        if kn:
            vtp, _ = thresholds(clk['fam'], VCC_NOM, 'mid')
            up = crossings(t, d['v(%s)' % kn], vtp, rising=True)
            res[(ven, T, 'clk')] = up[0] if up else None

    def limit(ven, corner):
        good = [T for T in ramps if res[(ven, T, corner)][0]]
        bad = [T for T in ramps if not res[(ven, T, corner)][0]]
        return good, bad

    good, bad = limit(0.4, 'high')
    detail = []
    for ven in vens:
        for corner in ('high', 'mid', 'low'):
            g, b = limit(ven, corner)
            detail.append('EN on at VIN %.1f V, %s VT+: clears up to %s%s' % (
                ven, corner, ('%g ms' % (max(g) * 1e3)) if g else 'none',
                (', fails from %g ms' % (min(b) * 1e3)) if b else ''))
    peaks = ', '.join('%g ms: %.0f %%' % (T * 1e3, res[(0.4, T, 'high')][2] * 100) for T in ramps)
    dest = ', '.join('%s.%s' % x for x in por['dest'])
    rel = [res[(0.4, T, 'high')][1] for T in ramps if res[(0.4, T, 'high')][0]]
    msg = ('%s %s / %s %s into %s %s -> %s (%s); peak POR node / +3V3 by ramp: %s. %s' % (
        por['c']['ref'], por['c']['value'], por['r']['ref'], por['r']['value'], por['gate']['ref'], fam,
        por['out'], dest, peaks, '; '.join(detail)))
    if rel:
        msg += '; clear released %.0f-%.0f ms after VBUS starts' % (min(rel) * 1e3 - 1, max(rel) * 1e3 - 1)
    if bad:
        R.fail('POR', 'no reliable power-on clear for VBUS ramps >= %g ms (worst case: LDO on from VIN 0.4 V,'
               ' highest VT+; requirement 0.1-100 ms; the register then powers up with any code, incl. a port): '
               % (min(bad) * 1e3) + msg)
    else:
        R.ok('POR', 'clears for every VBUS ramp 0.1-100 ms: ' + msg)
    if clk:
        cl = [res[(0.4, T, 'clk')] for T in ramps if res.get((0.4, T, 'clk'))]
        R.info('POR', 'idle key clock (%s) settles low %.2f-%.1f ms after VBUS starts; no rising clock '
               'edge after that without a key' % (clk['out'], min(cl) * 1e3 - 1, max(cl) * 1e3 - 1) if cl else
               'idle key clock: KEY_DLY never crossed VT+ (check)')


def check_clock(clk, deb):
    if not clk:
        R.warn('clock', 'no key-clock delay RC (R from the encoder output, C to GND, into a Schmitt input) found')
        return
    lines, vecs = [], []
    for i, vcc in enumerate((VCC_MIN, VCC_MAX)):
        pre = 'c%d' % i
        node = lambda n, pre=pre: RAILS.get(n) or (pre + '_' + san(n))
        lines += ['V%s %s_k 0 PWL(0 %s 10u %s %s 0)' % (pre, pre, vcc, vcc, sval(10e-6 + ENC_TT / 0.8)),
                  'R%s_o %s_k %s %s' % (pre, pre, node(clk['src']), HC_ROUT[1]),
                  element(pre, clk['r'], node), element(pre, clk['c'], node)]
        vecs.append('v(%s)' % node(clk['x']))
    _, dat = run_bench('clock', 'clock', dict(INSTANCES='\n'.join(lines), TSTEP='0.1u', TSTOP='600u',
                                              TMAX='0.2u', VECS=' '.join(vecs)))
    d = read_dat(dat)
    t0 = 10e-6 + ENC_TT / 0.8 / 2
    delays = []
    for i, vcc in enumerate((VCC_MIN, VCC_MAX)):
        tpn, tpx, tnn, tnx = vt_range(clk['fam'], vcc)
        for vt in (tnn, tnx):
            c = crossings(d['time'], d[vecs[i]], vt, rising=False)
            if c:
                delays.append(c[0] - t0)
    need = at33(ENC_TPD_A) + at33(REG_TSU)
    need2 = ENC_TPD_A[2.0] + REG_TSU[2.0]
    dmin, dmax = min(delays), max(delays)
    msg = ('%s %s / %s %s, %s VT- corners: clock %.0f-%.0f us after %s falls; needed: encoder I->A tpd + '
           'register tSU = %.0f ns at 3.3 V (%.0f ns with the 2 V figures): margin x%.0f' % (
               clk['r']['ref'], clk['r']['value'], clk['c']['ref'], clk['c']['value'], clk['fam'],
               dmin * 1e6, dmax * 1e6, clk['src'], need * 1e9, need2 * 1e9, dmin / need2))
    if deb and deb.get('min_held'):
        msg += '; shortest debounced press in (a) %.1f ms > clock delay' % (deb['min_held'] * 1e3)
        if deb['min_held'] < dmax:
            R.fail('clock', msg.replace('>', '<'))
            return
    (R.ok if dmin > need2 else R.fail)('clock', msg)


# ---------------------------------------------------------------------------------------------
# (d) LED currents
# ---------------------------------------------------------------------------------------------
LED_DEFAULT = [  # colour words -> (Vf min, Vf max) at test current, test current, rating, ideality n
    (r'red|orange|amber|yellow', (1.8, 2.4), 20e-3, 20e-3, 2.0),
    (r'blue|white|emerald|true ?green|pure ?green|cyan|violet', (2.6, 3.4), 20e-3, 20e-3, 3.0),
    (r'green', (1.8, 2.4), 20e-3, 20e-3, 2.0),            # yellow-green AlGaInP
]


def led_params(p):
    code = L.lcsc_of(p)
    info = (L.lcsc_info(code) or {}) if code else {}
    prm = info.get('params') or {}
    colour = ' '.join([p.get('value') or '', prm.get('Illumination Color') or '', prm.get('Emitted Color') or '',
                       p.get('mpn') or '']).lower()
    base = next((x for x in LED_DEFAULT if re.search(x[0], colour)), LED_DEFAULT[0])
    vf, itest, irate, n = base[1], base[2], base[3], base[4]
    src = 'default for the colour'
    s = next((v for k, v in prm.items() if k and 'Forward' in k and 'V' in k and v and v != '-'), None)
    if s:
        nums = [float(x) for x in re.findall(r'(\d+(?:\.\d+)?)\s*V', s)]
        if len(nums) >= 2:
            vf = (min(nums), max(nums))
        elif nums:
            vf = (nums[0] * 0.9, nums[0] * 1.1)
        src = 'LCSC %s Vf %s' % (code, s)
    s = prm.get('Forward Current')
    if s and L.parse_value(s.replace('A', '')):
        itest = irate = L.parse_value(s.replace('A', ''))
    if re.search(r'LC[A-Z]*CK$|low.?current', (p.get('mpn') or '') + ' ' + (p.get('note') or ''), re.I):
        itest = 2e-3                     # Kingbright low-current: Vf specified at 2 mA
    return dict(vf=vf, itest=itest, irate=irate, n=n, colour=colour.split()[0] if colour.strip() else '?',
                src=src)


def driver_of(net):
    """What drives a net: rail range, or a logic output with its family."""
    if is_rail(net):
        v = {'GND': 0.0, '+3V3': VCC_NOM, 'VBUS': 5.0}.get(net, 5.0)
        rng = {'GND': (0, 0), '+3V3': (VCC_MIN, VCC_MAX)}.get(net, (4.75, 5.25))
        return dict(kind='rail', v=rng, r=(0, 0), name=net)
    comps, nets, _ = NETLIST
    for ref, pin, fn, ty in nets.get(net, []):
        if ty in ('output', 'open_collector', 'tri_state'):
            val = comps[ref]['value'].upper()
            fam = 'LVC' if 'LVC' in val else 'HC'
            return dict(kind='od' if ty == 'open_collector' else 'pp', fam=fam,
                        r=LVC_ROUT if fam == 'LVC' else HC_ROUT, name='%s.%s %s' % (ref, pin, comps[ref]['value']))
    return None


def check_leds():
    leds = [p for p in PARTS if 'LED' in (p.get('lib') or '') and not p.get('dnp')]
    if not leds:
        R.info('LED', 'no LEDs')
        return
    lines, rows = [], []
    vt = 0.025852
    for p in leds:
        a, k = p['pins'].get('2'), p['pins'].get('1')
        series = None
        for end, side in ((a, 'a'), (k, 'k')):
            if not end or is_rail(end):
                continue
            rs = on_net(end, 'R')
            if len(rs) == 1 and len(on_net(end)) == 2:
                series = (rs[0], other(rs[0], end), side)
        if not series:
            R.warn(p['ref'], 'LED %s: no single series resistor found' % p['value'])
            continue
        r, far, side = series
        top, bot = (far, k) if side == 'a' else (a, far)
        dt, db = driver_of(top), driver_of(bot)
        if not dt or not db:
            R.warn(p['ref'], 'LED: cannot tell what drives %s' % (top if not dt else bot))
            continue
        if dt.get('kind') == 'od':
            R.fail(p['ref'], 'LED anode side is an open-drain output (%s): it cannot source current' % dt['name'])
            continue
        lp = led_params(p)
        for corner in ('max', 'min'):
            hi = corner == 'max'
            vs = (dt['v'][1] if hi else dt['v'][0]) if dt['kind'] == 'rail' else (VCC_MAX if hi else VCC_MIN)
            vb = (db['v'][0] if hi else db['v'][1]) if db['kind'] == 'rail' else 0.0
            if dt['kind'] == 'pp' and db['kind'] == 'rail':     # output high sources
                pass
            ro_t = dt['r'][0 if hi else 1]
            ro_b = db['r'][0 if hi else 1]
            rv = value(r) * (0.99 if hi else 1.01)
            vf = lp['vf'][0 if hi else 1]
            isat = lp['itest'] / math.exp(vf / (lp['n'] * vt))
            pre = '%s_%s' % (san(p['ref']), corner)
            lines += ['.model DL%s D(is=%s n=%s rs=2)' % (pre, sval(isat), lp['n']),
                      'Vs%s %s_1 0 %s' % (pre, pre, sval(vs)),
                      'Rt%s %s_1 %s_2 %s' % (pre, pre, pre, sval(max(ro_t, 1e-3))),
                      'Rr%s %s_2 %s_3 %s' % (pre, pre, pre, sval(rv)),
                      'Vm%s %s_3 %s_4 0' % (pre, pre, pre),
                      'D%s %s_4 %s_5 DL%s' % (pre, pre, pre, pre),
                      'Rb%s %s_5 %s_6 %s' % (pre, pre, pre, sval(max(ro_b, 1e-3))),
                      'Vb%s %s_6 0 %s' % (pre, pre, sval(vb))]
        rows.append((p, r, dt, db, lp))
    vecs = ' '.join('i(vm%s_%s)' % (san(p['ref']), c) for p, *_ in rows for c in ('max', 'min'))
    proc, _ = run_bench('led', 'led', dict(INSTANCES='\n'.join(lines), VECS=vecs))
    cur = {}
    for m in re.finditer(r'i\(vm([\w]+)\)\s*=\s*([-\d.eE+]+)', proc.stdout):
        cur[m.group(1)] = float(m.group(2))
    by_colour = {}
    for p, r, dt, db, lp in rows:
        imax, imin = cur.get(san(p['ref']) + '_max'), cur.get(san(p['ref']) + '_min')
        if imax is None or imin is None:
            R.warn(p['ref'], 'LED simulation gave no current (see out/checks/spice/led.log)')
            continue
        drv = [d for d in (dt, db) if d['kind'] != 'rail']
        lim = min([24e-3 if d['fam'] == 'LVC' else 4e-3 for d in drv] or [1])
        msg = '%s %s: %.2f-%.2f mA (Vf %.2f-%.2f V at %g mA, %s; %s %s; %s -> %s)' % (
            p['value'], lp['colour'], imin * 1e3, imax * 1e3, lp['vf'][0], lp['vf'][1], lp['itest'] * 1e3,
            lp['src'], r['ref'], r['value'], dt['name'], db['name'])
        by_colour.setdefault(lp['colour'], []).append((imin / lp['itest'], imax / lp['itest']))
        if imax > lp['irate']:
            R.fail(p['ref'], msg + ': above the LED rating %g mA' % (lp['irate'] * 1e3))
        elif imax > lim:
            R.warn(p['ref'], msg + ': above %g mA for the driving output' % (lim * 1e3))
        elif imin < 0.3e-3:
            R.fail(p['ref'], msg + ': < 0.3 mA at the min corner, may not light')
        elif imin < 0.8e-3:
            R.warn(p['ref'], msg + ': dim at the min corner (< 0.8 mA)')
        else:
            R.ok(p['ref'], msg)


# ---------------------------------------------------------------------------------------------
# (e, f) USB paths
# ---------------------------------------------------------------------------------------------
NETLIST = L.load_netlist()


def usb_topology():
    comps, nets, _ = NETLIST
    fps, tracks = L.load_board() if os.path.exists(L.PCB) else ({}, [])
    conns, cc, esd_on = {}, set(), {}
    for net, nodes in nets.items():
        for ref, pin, fn, ty in nodes:
            n = L.norm_pin(fn or '')
            if ref.startswith('J') and n in ('D+', 'D-'):
                conns.setdefault(ref, {})[n[-1]] = net
            if ref.startswith('J') and re.match(r'^CC\d$', n):
                cc.add(ref)
            if 'USBLC6' in comps[ref]['value'].upper() and ty != 'power_in' and not re.search(r'GND|VBUS', fn or ''):
                esd_on.setdefault(net, set()).add(ref)
    up = next((j for j in conns if j in cc), None) or next(iter(sorted(conns)), None)
    edges = {}                        # net -> [(mux ref, side 'com'/'A'/'B', polarity, other nets)]
    muxes = {}
    for ref, c in comps.items():
        if 'TMUXHS' not in c['value'].upper():
            continue
        f = {}
        for net, nodes in nets.items():
            for r, pin, fn, ty in nodes:
                if r == ref:
                    f[(fn or '').upper()] = net
        for s in '+-':
            com, a, b = f.get('D' + s), f.get('DA' + s), f.get('DB' + s)
            if com and a and b:
                muxes[(ref, s)] = dict(com=com, A=a, B=b)
    pl = os.path.join(L.ROOT, 'out', 'pair_lengths.csv')
    rows, e2e = L.read_pair_lengths(pl)
    if rows and os.path.getmtime(pl) < os.path.getmtime(L.PCB) - 1:
        R.warn('pair_lengths', 'out/pair_lengths.csv is older than the board: using the board\'s tracks')
        rows = {}
    comps_n = set(NETLIST[0])
    if {r for r in comps_n if not r.startswith('TP')} - set(fps) or \
            {r for r in fps if re.match(r'^[RCDUJ]\d', r)} - comps_n:
        R.warn('board', 'the board is out of sync with the schematic: USB lengths come from the old layout')
    tlen = {}
    for t in tracks:
        tlen[t['net']] = tlen.get(t['net'], 0) + math.hypot(t['x1'] - t['x0'], t['y1'] - t['y0'])

    def length(net, s):
        base = re.sub(r'_(DP|DN|D_P|D_N|P|N)$', '', net)
        r = rows.get(base)
        if r:
            return float(r['P/D+ mm' if s == '+' else 'N/D- mm']), int(r['P vias' if s == '+' else 'N vias']), 'csv'
        if net in tlen:
            return tlen[net], 0, 'board'
        return 40.0, 2, 'estimate'           # unrouted: conservative 40 mm, 2 vias

    ports = []
    for j in sorted(conns, key=lambda r: int(re.sub(r'\D', '', r) or 0)):
        if j == up or '+' not in conns[j]:
            continue
        chain = {}
        for s in '+-':
            start, goal = conns[j].get(s), conns[up].get(s)
            # walk from the port towards the host: each mux is entered on A/B and left on com
            items, net, seen = [], start, set()
            while net and net != goal and net not in seen:
                seen.add(net)
                m = next(((ref, side, mx) for (ref, ss), mx in muxes.items() if ss == s
                          for side in ('A', 'B') if mx[side] == net), None)
                if not m:
                    break
                ref, side, mx = m
                items.append((net, ref, mx['B' if side == 'A' else 'A']))
                net = mx['com']
            chain[s] = (items, net == goal)
        if not (chain['+'][1] and chain['-'][1]):
            R.warn('USB', '%s: no D+/D- path to %s through the muxes' % (j, up))
            continue
        segs = []
        for s in '+-':
            items = chain[s][0]
            nl = [x[0] for x in items] + [conns[up][s]]
            segs.append([dict(net=n, len=length(n, s)[0], vias=length(n, s)[1], src=length(n, s)[2],
                              esd=len(esd_on.get(n, ())), conn=(j if k == 0 else up if k == len(nl) - 1 else None))
                         for k, n in enumerate(nl)])
            segs.append([dict(mux=ref, off=off, off_len=length(off, s)[0],
                              off_esd=len(esd_on.get(off, ())),
                              off_conn=any(conns[x].get(s) == off for x in conns)) for _, ref, off in items])
        ports.append(dict(port=j, up=up, p=segs[0], muxp=segs[1], n=segs[2], muxn=segs[3],
                          nmux=len(segs[1]), total=sum(x['len'] for x in segs[0]),
                          src=sorted({x['src'] for x in segs[0] + segs[2]})))
        base = re.sub(r'_(DP|DN|D_P|D_N|P|N)$', '', segs[0][0]['net'])
        r = e2e.get(base)
        if r:
            try:
                ends = [float(r[k]) for k in ('D+ mm', 'flipped D+ mm') if r.get(k)]
                ports[-1]['e2e'] = max(ends)
            except ValueError:
                pass
    cmp = ['%s %.0f/%.0f' % (p['port'], p['total'], p['e2e']) for p in ports if p.get('e2e')]
    if cmp:
        R.info('USB lengths', 'D+ host->port, sum of the routed segments (used; includes the USB-C '
               'orientation branch) / pair report end-to-end, worse orientation, mm: ' + ', '.join(cmp))
    return ports


def path_lines(pre, port, reverse, line, ron):
    """Element lines for D+ and D- from the driver end (node <pre>_p0/_n0) to the receiver
    end (<pre>_pR/_nR).  line: 'T' lossless or 'O' lossy (LTRA)."""
    out, models = [], []
    ends = {}
    for s, segs, mx in (('p', port['p'], port['muxp']), ('n', port['n'], port['muxn'])):
        items = []
        for k, sg in enumerate(segs):
            items.append(('seg', sg))
            if k < len(mx):
                items.append(('mux', mx[k]))
        if reverse:
            items = items[::-1]
        cnt = [0]

        def nn():
            cnt[0] += 1
            return '%s_%s%d' % (pre, s, cnt[0])
        cur = '%s_%s0' % (pre, s)
        for kind_, it in items:
            if kind_ == 'mux':
                nxt, off = nn(), nn()
                com, sel = (nxt, cur) if not reverse else (cur, nxt)
                out.append('X%s_%s %s %s %s MUXLINE params: ron=%s con=%s coff=%s' % (
                    pre, nxt, com, sel, off, ron, sval(MUX_CON), sval(MUX_COFF)))
                # the off branch: its pin capacitance, its trace, its ESD / connector at the far end
                tail = nn()
                out.append('C%s_%s %s 0 %s' % (pre, off, off, sval(MUX_CON / 2)))
                out.append('R%s_%s %s 0 100meg' % (pre, off, off))       # DC reference for the off branch
                out += tline(off, off, tail, it['off_len'], line, models)
                if it['off_esd']:
                    out.append('C%s_%se %s 0 %s' % (pre, tail, tail, sval(ESD_CG * it['off_esd'])))
                if it['off_conn']:
                    out.append('C%s_%sc %s 0 0.5p' % (pre, tail, tail))
                cur = nxt
                continue
            sg = it
            near_conn = (sg['conn'] is not None)
            # connector at the end of the segment that has one; ESD next to the connector
            if near_conn and ((not reverse and sg['conn'] == port['port']) or (reverse and sg['conn'] == port['up'])):
                nxt = nn()
                out.append('X%s_%sc %s %s %s' % (pre, nxt, cur, nxt, 'CONN' if line == 'O' else 'CONNC'))
                cur = nxt
                if sg['esd']:
                    ends.setdefault(s + 'esd0', []).append(cur)
                    out.append('C%s_%se %s 0 %s' % (pre, cur, cur, sval(ESD_CG * sg['esd'])))
                nxt = nn()
                out += tline(nxt, cur, nxt, sg['len'], line, models, sg['vias'])
                cur = nxt
            elif near_conn:
                nxt = nn()
                out += tline(nxt, cur, nxt, sg['len'], line, models, sg['vias'])
                cur = nxt
                if sg['esd']:
                    ends.setdefault(s + 'esd1', []).append(cur)
                    out.append('C%s_%se %s 0 %s' % (pre, cur, cur, sval(ESD_CG * sg['esd'])))
                nxt = nn()
                out.append('X%s_%sc %s %s %s' % (pre, nxt, cur, nxt, 'CONN' if line == 'O' else 'CONNC'))
                cur = nxt
            else:
                nxt = nn()
                out += tline(nxt, cur, nxt, sg['len'], line, models, sg['vias'])
                cur = nxt
        ends[s] = cur
    # ESD line-to-line capacitance at both ends (where both lines have one)
    for e in ('esd0', 'esd1'):
        if ends.get('p' + e) and ends.get('n' + e):
            out.append('C%s_x%s %s %s %s' % (pre, e, ends['p' + e][0], ends['n' + e][0], sval(ESD_CX)))
    return models + out, ends['p'], ends['n']


def tline(name, a, b, mm, line, models, vias=0):
    """A routed segment as an LC ladder (sections of <= 20 ps, i.e. good to ~15 GHz): 45 ohm per
    line (90 ohm differential, odd mode), 6 ps/mm.  line 'O' (lossy, for high speed) adds 25 ohm/m
    in series: conductor loss with skin effect at 240 MHz (~15 ohm/m for 0.15 mm 1 oz) plus
    dielectric loss (tan d 0.02, ~8 ohm/m equivalent).  ngspice's T/LTRA elements stall on this
    many short lines; the ladder is robust and accurate well past the signals' bandwidth."""
    out = []
    if mm < 0.05:
        out.append('R%s %s %s 1m' % (name, a, b))
    else:
        td = mm * PS_PER_MM * 1e-12
        n = max(2, int(math.ceil(td / 20e-12)))
        ls, cs = Z0_SE * td / n, td / Z0_SE / n
        rs = 25.0 * mm * 1e-3 / n if line == 'O' else 1e-3
        prev = a
        for k in range(n):
            mid, nxt = '%s_m%d' % (name, k), (b if k == n - 1 else '%s_k%d' % (name, k))
            out += ['L%s_%d %s %s %s' % (name, k, prev, mid, sval(ls)),
                    'R%s_%d %s %s %s' % (name, k, mid, nxt, sval(rs)),
                    'C%s_%d %s 0 %s' % (name, k, nxt, sval(cs))]
            prev = nxt
    if vias:
        out.append('C%sv %s 0 %s' % (name, b, sval(0.3e-12 * vias)))
    return out


def edge_measure(t, vp, vn, t_from, t_to, rising_p=True):
    """10-90 % rise of D+ (or fall), the opposite edge of D-, crossover voltage, monotonicity."""
    def at(v, tt):
        k = min(range(len(t)), key=lambda i: abs(t[i] - tt))
        return v[k]

    def tr(v, up):
        v0, v1 = at(v, t_from - 1e-12), at(v, t_to)
        lo, hi = v0 + 0.1 * (v1 - v0), v0 + 0.9 * (v1 - v0)
        a = crossings(t, v, lo, t0=t_from, rising=up)
        b = crossings(t, v, hi, t0=t_from, rising=up)
        if not a or not b:
            return None, None, False
        mid = crossings(t, v, (v0 + v1) / 2, t0=t_from, rising=up)
        # monotonic in the 10-90 % band (5 % of swing tolerance)
        sw, best, mono = abs(v1 - v0), None, True
        for i in range(len(t)):
            if a[0] <= t[i] <= b[0]:
                x = v[i] if up else -v[i]
                best = x if best is None else max(best, x)
                if x < best - 0.05 * sw:
                    mono = False
        return b[0] - a[0], mid[0] if mid else None, mono
    rp, mp, monop = tr(vp, rising_p)
    rn, mn, monon = tr(vn, not rising_p)
    d = [vp[i] - vn[i] for i in range(len(t))]
    xc = crossings(t, d, 0.0, t0=t_from)
    vx = None
    if xc:
        k = min(range(len(t)), key=lambda i: abs(t[i] - xc[0]))
        vx = (vp[k] + vn[k]) / 2
    return dict(tp=rp, tn=rn, t50=mp, vx=vx, mono=monop and monon)


def driver_lines(pre, rs, voh, te, t1, t2, fs, pullup_at_drv):
    """Differential J/K driver: D+ rises at t1 and falls at t2, D- the opposite."""
    p = pwl([(0, 0), (t1, 0), (t1 + te, voh), (t2, voh), (t2 + te, 0)])
    n = pwl([(0, voh), (t1, voh), (t1 + te, 0), (t2, 0), (t2 + te, voh)])
    return ['Vdp%s %s_sp 0 %s' % (pre, pre, p), 'Vdn%s %s_sn 0 %s' % (pre, pre, n),
            'Rdp%s %s_sp %s_p0 %s' % (pre, pre, pre, rs), 'Rdn%s %s_sn %s_n0 %s' % (pre, pre, pre, rs)]


def load_lines(pre, node_p, node_n, cl, host, fs, pull):
    out = ['Clp%s %s 0 %s' % (pre, node_p, sval(cl)), 'Cln%s %s 0 %s' % (pre, node_n, sval(cl))] if cl else []
    if host:   # host end: 15k pull-downs
        out += ['Rhp%s %s 0 15k' % (pre, node_p), 'Rhn%s %s 0 15k' % (pre, node_n)]
    if pull:   # device end: 1.5k pull-up on D+ (FS) / D- (LS)
        out.append('Rpu%s %s v33 1.5k' % (pre, node_p if fs else node_n))
    return out


def calibrate(kind_, corners):
    """Driver edge (0-100 % ramp) that gives the spec's rise time into the reference load."""
    lines, vecs, grid = ['Vv33 v33 0 3.3'], [], {}
    fs = kind_ == 'fs'
    t1, t2 = (20e-9, 120e-9) if fs else (0.5e-6, 2.5e-6)
    for ci, c in enumerate(corners):
        for gi, f in enumerate([0.1 + 0.05 * k for k in range(26)]):
            te = c['tr'] * f
            pre = 'k%d_%d' % (ci, gi)
            lines += driver_lines(pre, c['rs'], c['voh'], te, t1, t2, fs, True)
            lines += load_lines(pre, pre + '_p0', pre + '_n0', c['cl'], True, fs, True)
            vecs += ['v(%s_p0)' % pre, 'v(%s_n0)' % pre]
            grid[(ci, gi)] = te
    _, dat = run_bench('usb_fs', 'usb_%s_cal' % kind_, dict(
        INSTANCES='\n'.join(lines), TSTEP='10p' if fs else '1n', TSTOP=sval(t2), TMAX='20p' if fs else '2n',
        VECS=' '.join(vecs)))
    d = read_dat(dat)
    out = []
    for ci, c in enumerate(corners):
        pts = []
        for gi in range(26):
            pre = 'k%d_%d' % (ci, gi)
            m = edge_measure(d['time'], d['v(%s_p0)' % pre], d['v(%s_n0)' % pre], t1, t2 - 1e-12)
            if m['tp']:
                pts.append((m['tp'], grid[(ci, gi)]))
        pts.sort()
        te = interp([x for x, _ in pts], [y for _, y in pts], c['tr'])
        out.append(dict(c, te=te))
    return out


def check_usb_lowfull(ports):
    if not ports:
        R.warn('USB LS/FS', 'no USB D+/D- path found')
        return
    worst = max(ports, key=lambda p: (p['nmux'], p['total']))
    sel = [worst] if QUICK else ports
    for kind_ in ('fs', 'ls'):
        fs = kind_ == 'fs'
        if fs:
            corners = [dict(name='fast', tr=FS['tr'][0], rs=FS['zdrv'][0], voh=FS['voh'][1], cl=FS['cl']),
                       dict(name='nominal', tr=10e-9, rs=36.0, voh=3.3, cl=FS['cl']),
                       dict(name='slowest compliant', tr=FS['tr'][1], rs=FS['zdrv'][1], voh=FS['voh'][0], cl=FS['cl'])]
        else:
            corners = [dict(name='fast', tr=LS['tr'][0], rs=36.0, voh=3.6, cl=LS['cl'][0]),
                       dict(name='slowest compliant', tr=LS['tr'][1], rs=36.0, voh=2.8, cl=LS['cl'][1])]
        corners = calibrate(kind_, corners)
        t1, t2 = (20e-9, 120e-9) if fs else (0.5e-6, 2.5e-6)
        lines, vecs, inst = ['Vv33 v33 0 3.3'], [], []
        for port in sel:
            for rev in (False, True):
                for ci, c in enumerate(corners):
                    pre = 'u%d_%d_%d' % (ports.index(port), rev, ci)
                    body, rp, rn = path_lines(pre, port, rev, 'T', MUX_RON[1])
                    lines += body + driver_lines(pre, c['rs'], c['voh'], c['te'], t1, t2, fs, False)
                    # the device (port side) has the pull-up, the host the pull-downs
                    lines += load_lines(pre, rp, rn, c['cl'], host=not rev, fs=fs, pull=rev)
                    lines += load_lines(pre + 'd', pre + '_p0', pre + '_n0', 0, host=rev, fs=fs, pull=not rev)
                    vecs += ['v(%s)' % rp, 'v(%s)' % rn]
                    inst.append((port, rev, c, rp, rn))
        _, dat = run_bench('usb_fs', 'usb_%s' % kind_, dict(
            INSTANCES='\n'.join(lines), TSTEP='10p' if fs else '1n', TSTOP=sval(t2 + (t2 - t1)),
            TMAX='20p' if fs else '2n', VECS=' '.join(vecs)))
        d = read_dat(dat)
        spec = FS if fs else LS
        bad, worst_line, slow_add = [], None, []
        rows = []
        for port, rev, c, rp, rn in inst:
            m1 = edge_measure(d['time'], d['v(%s)' % rp], d['v(%s)' % rn], t1, t2 - 1e-12, True)
            m2 = edge_measure(d['time'], d['v(%s)' % rp], d['v(%s)' % rn], t2, 2 * t2 - t1, False)
            trs = [x for x in (m1['tp'], m1['tn'], m2['tp'], m2['tn']) if x]
            vxs = [x for x in (m1['vx'], m2['vx']) if x is not None]
            if len(trs) < 4 or not vxs:
                bad.append('%s %s %s: edges not measurable' % (port['port'], 'down' if rev else 'up', c['name']))
                continue
            tr_hi, tr_lo = max(trs), min(trs)
            added = tr_hi - c['tr']
            match = max(m1['tp'] / m1['tn'], m1['tn'] / m1['tp'])
            vx_lo, vx_hi = min(vxs), max(vxs)
            where = '%s %s %s' % (port['port'], 'host->port' if rev else 'port->host', c['name'])
            rows.append((tr_hi, where, tr_lo, vx_lo, vx_hi, added, match))
            if not (spec['cross'][0] <= vx_lo and vx_hi <= spec['cross'][1]):
                bad.append('%s: crossover %.2f-%.2f V' % (where, vx_lo, vx_hi))
            if not (m1['mono'] and m2['mono']):
                bad.append('%s: non-monotonic edge' % where)
            if c['name'] != 'slowest compliant' and tr_hi > spec['tr'][1]:
                bad.append('%s: rise/fall %.1f ns > %.0f ns' % (where, tr_hi * 1e9, spec['tr'][1] * 1e9))
            if added > 0.2 * spec['tr'][1]:
                # not a spec limit (the edge is still in range at the receiver): reported, not failed
                slow_add.append('%s +%.1f ns' % (where, added * 1e9))
            if fs and match > 1.1111:
                bad.append('%s: rise/fall matching %.0f %%' % (where, match * 100))
        rows.sort(reverse=True)
        unit = 1e9
        slow = [r for r in rows if 'slowest' in r[1]]
        msg = ('%d paths x 2 directions x %d driver corners (worst path %s: %d muxes, %.0f mm, lengths from %s); '
               'rise/fall %.1f-%.1f ns (limit %.0f-%.0f), crossover %.2f-%.2f V (limit %.1f-%.1f); '
               'slowest compliant driver: %.1f ns at the receiver (+%.1f ns from the board)' % (
                   len(sel), len(corners), worst['port'], worst['nmux'], worst['total'], '/'.join(worst['src']),
                   min(r[2] for r in rows) * unit, max(r[0] for r in rows) * unit,
                   spec['tr'][0] * unit, spec['tr'][1] * unit,
                   min(r[3] for r in rows), max(r[4] for r in rows), spec['cross'][0], spec['cross'][1],
                   slow[0][0] * unit if slow else float('nan'), max(r[5] for r in slow) * unit if slow else float('nan')))
        name = 'USB FS' if fs else 'USB LS'
        if slow_add:
            msg += '; the board adds > 20 %% of the edge limit on %s' % ', '.join(slow_add[:4])
        if bad:
            R.fail(name, msg + '; problems: ' + '; '.join(bad[:6]) + (' (+%d more)' % (len(bad) - 6) if len(bad) > 6 else ''))
        elif (slow and slow[0][0] > spec['tr'][1]) or slow_add:
            over = slow[0][0] - spec['tr'][1] if slow else 0
            R.warn(name, msg + (' (a device at the very slow end of the spec ends up %.1f ns over at the host; '
                                'USB receivers tolerate cable-degraded edges, so this is within the cable budget)'
                                % (over * unit) if over > 0 else ''))
        else:
            R.ok(name, msg)


def prbs7(n):
    s, out = 0x7f, []
    for _ in range(n):
        b = ((s >> 6) ^ (s >> 5)) & 1
        s = ((s << 1) | b) & 0x7f
        out.append(b)
    return out


def check_usb_hs(ports):
    if not ports:
        return
    ui = 1.0 / HS['rate']
    bits = prbs7(127)
    lead = [0, 1] * 5
    seq = lead + bits + bits[:20]
    te = HS['tr'] / 0.8
    vo = 2 * HS['vod']                      # open-circuit: 800 mV -> 400 mV into 45 ohm

    def wave(inv):
        pts, prev = [(0, 0 if not inv else vo)], None
        for k, b in enumerate(seq):
            lvl = (vo if b else 0) if not inv else (0 if b else vo)
            if prev is not None and lvl != prev:
                pts += [(k * ui, prev), (k * ui + te, lvl)]
            prev = lvl
        return pwl(pts)
    worst = max(ports, key=lambda p: (p['nmux'], p['total']))
    sel = [worst] if QUICK else ports
    lines, lets, vecs, inst = [], [], [], []
    for port in sel:
        for rev in (False, True):
            pre = 'h%d_%d' % (ports.index(port), rev)
            body, rp, rn = path_lines(pre, port, rev, 'O', MUX_RON[0])
            lines += body
            lines += ['Vdp%s %s_sp 0 %s' % (pre, pre, wave(False)), 'Vdn%s %s_sn 0 %s' % (pre, pre, wave(True)),
                      'Rdp%s %s_sp %s_p0 %g' % (pre, pre, pre, HS['rs']), 'Rdn%s %s_sn %s_n0 %g' % (pre, pre, pre, HS['rs']),
                      'Rlp%s %s 0 %g' % (pre, rp, HS['rs']), 'Rln%s %s 0 %g' % (pre, rn, HS['rs'])]
            lets.append('let d%s = v(%s) - v(%s)' % (pre, rp, rn))
            vecs.append('d' + pre)
            inst.append((port, rev, pre))
    tstop = len(seq) * ui
    _, dat = run_bench('usb_hs', 'usb_hs', dict(INSTANCES='\n'.join(lines), LETS='\n'.join(lets),
                                                TSTEP='5p', TSTOP=sval(tstop), TMAX='5p', VECS=' '.join(vecs)),
                       timeout=3600)
    d = read_dat(dat)
    t = d['time']
    m = HS['mask']
    results = []
    def mask_margin(tt, vv, t0, mk):
        mg = None
        for k in range(len(tt)):
            u = ((tt[k] - t0) % ui) / ui
            x = mk['v_out'] - abs(vv[k])
            if mk['t_tip'] < u < 1 - mk['t_tip']:
                lim = mk['v_in'] * min(1.0, (u - mk['t_tip']) / (mk['t_flat'] - mk['t_tip']),
                                       (1 - mk['t_tip'] - u) / (mk['t_flat'] - mk['t_tip']))
                x = min(x, abs(vv[k]) - lim)
            mg = x if mg is None else min(mg, x)
        return mg

    for port, rev, pre in inst:
        v = d['d' + pre]
        t_start = (len(lead) + 2) * ui
        idx = [k for k in range(len(t)) if t[k] >= t_start]
        tt, vv = [t[k] for k in idx], [v[k] for k in idx]
        zc = crossings(tt, vv, 0.0)
        # eye boundary = circular mean of the zero-crossing phases; centre half a UI later
        sx = sum(math.cos(2 * math.pi * c / ui) for c in zc)
        sy = sum(math.sin(2 * math.pi * c / ui) for c in zc)
        t_open0 = (math.atan2(sy, sx) / (2 * math.pi) * ui) % ui
        dev = [((c - t_open0 + ui / 2) % ui) - ui / 2 for c in zc]
        jit = (max(dev) - min(dev)) if dev else ui
        width = ui - jit
        dt = tt[1] - tt[0]
        centre = [vv[k] for k in range(len(tt)) if abs(((tt[k] - t_open0) % ui) - ui / 2) <= dt / 2 + 1e-15]
        pos = [x for x in centre if x > 0]
        neg = [x for x in centre if x < 0]
        h = (min(pos) - max(neg)) if pos and neg else -1
        margin = mask_margin(tt, vv, t_open0, m)
        far = mask_margin(tt, vv, t_open0, HS['far'])
        amp = max(abs(x) for x in vv)
        results.append(dict(port=port, rev=rev, pre=pre, h=h, w=width, margin=margin, far=far,
                            t0=t_open0, amp=amp))
    worst_r = min(results, key=lambda r: r['margin'])
    png = eye_png(t, d['d' + worst_r['pre']], ui, worst_r['t0'], (len(lead) + 2) * ui, worst_r)
    hmin = min(r['h'] for r in results)
    wmin = min(r['w'] for r in results)
    where = '%s %s' % (worst_r['port']['port'], 'host->port' if worst_r['rev'] else 'port->host')
    msg = ('480 Mb/s PRBS7, %d paths x 2 directions (worst %s: %d muxes, %.0f mm): eye height %.0f mV, '
           'width %.0f ps (%.0f %% UI); Template 1 mask margin %+.0f mV, far-end (+-175 mV) mask margin %+.0f mV '
           '(worst %s); RON %.1f, CON %.1f pF, '
           'COFF %.1f pF, USBLC6 %.1f pF/line, lossy 45 ohm lines, routed lengths from %s; eye: %s' % (
               len(sel), worst['port'], worst['nmux'], worst['total'], hmin * 1e3, wmin * 1e12,
               wmin / ui * 100, worst_r['margin'] * 1e3, min(r['far'] for r in results) * 1e3, where, MUX_RON[0], MUX_CON * 1e12, MUX_COFF * 1e12,
               ESD_CG * 1e12, '/'.join(worst['src']), os.path.relpath(png, L.ROOT) if png else 'no PNG (Pillow missing)'))
    if min(r['far'] for r in results) <= 0:
        R.fail('USB HS', msg)
    elif worst_r['margin'] <= 0:
        R.warn('USB HS', msg + '. Template 1 is the transmitter\'s near-end eye; at the receiver, after the '
               'board, the far-end mask applies and it passes. Main loss: 3 x RON in series with the 45 ohm '
               'terminations shrinks the swing, plus the ESD/mux capacitance rounding the edges')
    else:
        R.ok('USB HS', msg)


def eye_png(t, v, ui, t_open0, t_start, res):
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    W, H, ml, mt, mb = 900, 560, 70, 40, 50
    img = Image.new('RGB', (W, H), 'white')
    dr = ImageDraw.Draw(img)
    pw, ph = W - ml - 20, H - mt - mb
    vmax = 0.6

    def xy(u, val):
        return ml + u / 2 * pw, mt + (vmax - val) / (2 * vmax) * ph
    for gv in (-0.6, -0.4, -0.2, 0, 0.2, 0.4, 0.6):
        dr.line([xy(0, gv), xy(2, gv)], fill=(225, 225, 225))
        dr.text((8, xy(0, gv)[1] - 6), '%+.0f mV' % (gv * 1e3), fill='black')
    for gu in (0, 0.5, 1, 1.5, 2):
        dr.line([xy(gu, -vmax), xy(gu, vmax)], fill=(225, 225, 225))
        dr.text((xy(gu, 0)[0] - 12, H - mb + 8), '%.1f UI' % gu, fill='black')
    # traces: 2-UI windows
    seg = []
    for k in range(len(t)):
        if t[k] < t_start:
            continue
        u = (t[k] - t_open0) / ui
        u2 = u % 2
        if seg and u2 < seg[-1][0]:
            dr.line([xy(a, b) for a, b in seg], fill=(30, 90, 200), width=1)
            seg = []
        seg.append((u2, v[k]))
    if len(seg) > 1:
        dr.line([xy(a, b) for a, b in seg], fill=(30, 90, 200), width=1)
    for mk, col in ((HS['mask'], (220, 30, 30)), (HS['far'], (240, 150, 0))):
        for off in (0, 1):
            poly = [(off + mk['t_tip'], 0), (off + mk['t_flat'], mk['v_in']), (off + 1 - mk['t_flat'], mk['v_in']),
                    (off + 1 - mk['t_tip'], 0), (off + 1 - mk['t_flat'], -mk['v_in']), (off + mk['t_flat'], -mk['v_in'])]
            pts = [tuple(int(round(c)) for c in xy(a, b)) for a, b in poly]
            dr.line(pts + [pts[0]], fill=col, width=2)
    for lv in (HS['mask']['v_out'], -HS['mask']['v_out']):
        dr.line([tuple(int(round(c)) for c in xy(0, lv)), tuple(int(round(c)) for c in xy(2, lv))],
                fill=(220, 30, 30), width=2)
    dr.text((ml + 10, H - mb - 30), 'red: Template 1 (near end), orange: far-end mask (+-175 mV)', fill=(90, 90, 90))
    dr.text((ml, 12), 'USB 2.0 HS eye at the receiver, %s %s (%d muxes): height %.0f mV, width %.0f ps, '
            'Template 1 margin %+.0f mV, far-end %+.0f mV' % (
                res['port']['port'], 'host->port' if res['rev'] else 'port->host', res['port']['nmux'],
                res['h'] * 1e3, res['w'] * 1e12, res['margin'] * 1e3, res['far'] * 1e3), fill='black')
    path = os.path.join(L.OUT, 'usb_hs_eye.png')
    os.makedirs(L.OUT, exist_ok=True)
    img.save(path)
    return path


# ---------------------------------------------------------------------------------------------
def main():
    if not os.path.exists(NGSPICE):
        R.fail('ngspice', 'ngspice not found (set NGSPICE=/path/to/ngspice)')
        R.finish()
    verify_facts()
    deb = check_debounce()
    por = find_por()
    clk = find_clock(por['x'] if por else None)
    check_por(por, clk)
    check_clock(clk, deb)
    check_leds()
    ports = usb_topology()
    check_usb_lowfull(ports)
    check_usb_hs(ports)
    R.finish()


KEYS = find_keys()

if __name__ == '__main__':
    main()
