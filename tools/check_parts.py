#!/usr/bin/env python3
"""Second-source check of every part: does what we drew match what we will buy?

For every assembled part with an LCSC number in tools/design.py:
  1. LCSC record: the LCSC number really is the MPN we specified; package, value and
     rating agree with the design; enough stock for N_BOARDS boards.
  2. EasyEDA (JLC's own library, an independent drawing of the same part):
       symbol    pin count, and the name of every pin number vs. our KiCad symbol
       footprint pad count; every pad's position after the best rotation/offset (lateral
                 error across the pad is what matters: > 0.10 mm warns, > 0.15 mm fails);
                 pad sizes; drill sizes for through-hole parts (ours must not be smaller);
                 mirror test (a mirrored land pattern swaps pins); pin 1 position.
       The rotation that maps JLC's drawing onto ours is printed: that is the correction the
       assembler needs in the placement file if they use their own library orientation.
  3. Our own consistency: every symbol pin has a footprint pad and vice versa.
  4. Datasheet: for the main ICs the manufacturer PDF is downloaded and its pin table (or
     pinout drawing) is parsed from the text; every pin number -> name is compared with our
     symbol.  Where the text can't be parsed reliably it says UNPARSED, never PASS.

Run with a Python that has easyeda2kicad installed (tools/check_all.sh makes one).
"""
import math
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_lib as L  # noqa: E402

N_BOARDS = int(os.environ.get('N_BOARDS', '10'))
R = L.Report('check_parts')

# ---------------------------------------------------------------------------
# datasheets of the main ICs.  key: matched against the design part's MPN / value.
#   urls      first one that returns a PDF is used (cached under tools/cache/datasheets)
#   alias     datasheet name -> our symbol's name, where the two simply use different words
#             (checked by hand once against the datasheet's own pin description)
# ---------------------------------------------------------------------------
TI = 'https://www.ti.com/lit/ds/symlink/'
DATASHEETS = [
    (r'TPS20\d\dC', dict(key='tps2065c', urls=[TI + 'tps2065c.pdf'],
                       alias={'EN/EN': 'EN', 'EN': 'EN'})),
    (r'TMUXHS221', dict(key='tmuxhs221', urls=[TI + 'tmuxhs221.pdf'])),
    (r'74HC14(?!\d)', dict(key='sn74hc14', urls=[TI + 'sn74hc14.pdf'])),
    (r'74HC148', dict(key='sn74hc148', urls=[TI + 'sn74hc148.pdf'],     # + the LCSC copy
                      # TI: inputs 0-7 (SN) or I0-I7 (CD), outputs A0-A2.  KiCad's 74LS148 symbol
                      # calls the outputs S0-S2 and input 0 "IO" (letter O).
                      alias=dict({str(i): 'I%d' % i for i in range(1, 8)},
                                 **{'0': 'IO', 'I0': 'IO', 'A0': 'S0', 'A1': 'S1', 'A2': 'S2'}))),
    (r'74HC175', dict(key='cd74hc175', urls=[TI + 'cd74hc175.pdf'],
                      alias={'MR': 'MR', 'CP': 'CP'})),
    (r'74HC238', dict(key='cd74hc238', urls=[TI + 'cd74hc238.pdf'],
                      # TI calls the three enables G0/G1/G2 (G0, G1 active low, G2 active high)
                      alias={'G0': 'E1', 'G1': 'E2', 'G2': 'E3'})),
    (r'74LVC2G14', dict(key='sn74lvc2g14', urls=[TI + 'sn74lvc2g14.pdf'])),
    (r'74LVC1G27', dict(key='sn74lvc1g27', urls=[TI + 'sn74lvc1g27.pdf'])),
    (r'74LVC1G32', dict(key='sn74lvc1g32', urls=[TI + 'sn74lvc1g32.pdf'])),
    (r'74LVC2G32', dict(key='sn74lvc2g32', urls=[TI + 'sn74lvc2g32.pdf'])),
    (r'74LVC1G02', dict(key='sn74lvc1g02', urls=[TI + 'sn74lvc1g02.pdf'])),
    (r'74LVC06', dict(key='sn74lvc06a', urls=[TI + 'sn74lvc06a.pdf',
                                             'https://assets.nexperia.com/documents/data-sheet/74LVC06A.pdf'])),
    (r'74LVC07', dict(key='sn74lvc07a', urls=[TI + 'sn74lvc07a.pdf'])),
    (r'AP2112', dict(key='ap2112', urls=['https://www.diodes.com/assets/Datasheets/AP2112.pdf'],
                     alias={'VOUT': 'VOUT'})),
    (r'USBLC6', dict(key='usblc6-2', urls=['https://www.st.com/resource/en/datasheet/usblc6-2.pdf'])),
    (r'USB4105', dict(key='usb4105', urls=['https://gct.co/files/drawings/usb4105.pdf'],
                      # GCT's pin table calls the two D+/D- contact rows DP1/DP2, DN1/DN2
                      alias={'DP1': 'D+', 'DP2': 'D+', 'DN1': 'D-', 'DN2': 'D-'})),
]

PIN_HEAD = re.compile(r'pin configuration|pin functions|pin description|pin assignments|'
                      r'pinning|pinout|terminal functions|top view', re.I)
NAME_RE = re.compile(r'^(?=.*[A-Za-z])[A-Za-z0-9~/+\-#_.()]{1,12}$')


def NAME_OK(t):
    """Looks like a pin name: mostly capitals ('VCC', '1A', 'OEn', 'I/O1'), not a word of prose."""
    return bool(NAME_RE.match(t)) and sum(c.isupper() for c in t) >= sum(c.islower() for c in t)


PINNO_NUM = re.compile(r'^\d{1,3}$')
PINNO_AB = re.compile(r'^(?:[A-B]\d{1,2}|\d{1,3})$')         # USB-C style A1..B12
PINNO = PINNO_NUM
SKIP_NAMES = {'NO', 'NO.', 'PIN', 'NAME', 'I/O', 'TYPE', 'TOP', 'VIEW', 'DESCRIPTION', 'FIGURE',
              'TABLE', 'PACKAGE', 'FIRST', 'SECOND', 'NC', 'DNC', 'I', 'O', 'P', 'G', 'PWR'}


def ds_pairs(text, ab_numbers=False):
    """(name, number) pairs from the pin section(s) of a datasheet's text."""
    global PINNO
    PINNO = PINNO_AB if ab_numbers else PINNO_NUM
    lines = text.splitlines()
    starts = [i for i, l in enumerate(lines[:2500]) if PIN_HEAD.search(l)]
    region = []
    for s in starts[:12]:
        region.extend(lines[max(0, s - 30):s + 70])     # drawings often sit above their caption
    if not region:
        region = lines[:600]
    pairs = []
    for l in region:
        toks = l.replace(',', ' , ').split()
        # NAME n ... n NAME  (pinout drawings), NAME n[, n] (tables), n NAME (tables)
        for i, t in enumerate(toks):
            if PINNO.match(t) and i > 0 and NAME_OK(toks[i - 1]) and not PINNO.match(toks[i - 1]):
                pairs.append((toks[i - 1], t))
                j = i + 1                              # "IN 2, 3"
                while j + 1 < len(toks) and toks[j] == ',' and PINNO.match(toks[j + 1]):
                    pairs.append((toks[i - 1], toks[j + 1]))
                    j += 2
            if PINNO.match(t) and i + 1 < len(toks) and NAME_OK(toks[i + 1]) \
                    and not PINNO.match(toks[i + 1]):
                pairs.append((toks[i + 1], t))
        # "1A, 2A, 3A 1, 3, 5" (Nexperia): list of names then list of numbers
        m = re.match(r'^\s*((?:[\w/+\-]+,\s*)+[\w/+\-]+)\s{2,}((?:\d+,\s*)+\d+)\s', l)
        if m:
            ns = [x.strip() for x in m.group(1).split(',')]
            vs = [x.strip() for x in m.group(2).split(',')]
            if len(ns) == len(vs):
                pairs.extend(zip(ns, vs))
    return [(n, v) for n, v in pairs if n.upper().rstrip('.') not in SKIP_NAMES]


def bare(name):
    return L.norm_pin(name).lstrip('/')


def gate_names(sym_pins):
    """{number: name}; gate symbols draw their pins unnamed, so name them the datasheet way:
    <channel>A/B/C for inputs and <channel>Y for the output, channel = the symbol unit.  A gate
    whose pins were wired to another gate's numbers then fails like any other pin mix-up."""
    units = sorted({u for (_, _, u) in sym_pins.values() if u})
    named = {}
    for num, (name, ty, unit) in sym_pins.items():
        if not name and unit:
            ins = sorted([n for n, (nm, t, u) in sym_pins.items() if u == unit and not nm and t == 'input'],
                         key=int)
            ch = str(unit) if len(units) > 1 else ''
            if ty == 'input':
                name = ch + 'ABC'[ins.index(num)]
            elif ty in ('output', 'open_collector', 'tri_state'):
                name = ch + 'Y'
        named[num] = name
    return named


def compare_pins(named, by_num):
    """Our {number: name} against the datasheet's {number: {names}}."""
    ok, conflict, missing = [], [], []
    for num, name in sorted(named.items(), key=lambda kv: kv[0]):
        b = bare(name)
        if b in ('NC', ''):
            continue
        cands = by_num.get(num, set())
        if b in cands:
            ok.append(num)
        elif cands:
            conflict.append('%s: ours %s, datasheet %s' % (num, name, '/'.join(sorted(cands))))
        else:
            missing.append(num)
    total = len(ok) + len(conflict) + len(missing)
    if total and len(ok) / total >= 0.6 and not conflict:
        status = 'PASS'
    elif conflict and len(ok) / max(total, 1) >= 0.5:
        status = 'FAIL'
    else:
        status = 'UNPARSED'
    return status, ok, conflict, missing, total


def ds_table(cfg, sym_pins, extra_url=None):
    """Try each datasheet URL until one's text gives a readable pin table.
    Returns (key, by_num, status tuple) of the best one, or None."""
    urls = list(cfg['urls']) + ([extra_url] if extra_url else [])
    alias = {bare(k): bare(v) for k, v in cfg.get('alias', {}).items()}
    ab = any(re.match(r'^[AB]\d', n) for n in sym_pins)
    named = gate_names(sym_pins)
    best = None
    for i, u in enumerate(urls):
        key = cfg['key'] if i == 0 else '%s_alt%d' % (cfg['key'], i)
        text = L.datasheet_text(key, [u])
        if not text:
            continue
        by_num = defaultdict(set)
        for n, v in ds_pairs(text, ab):
            b = bare(n)
            by_num[v].add(alias.get(b, b))
        res = compare_pins(named, by_num)
        rank = {'PASS': 2, 'FAIL': 1, 'UNPARSED': 0}[res[0]]
        if best is None or rank > best[0]:
            best = (rank, key, by_num, res)
        if res[0] == 'PASS':
            break
    return best


SELFTEST = []      # (label, caught?) from swapping two pins of every datasheet-confirmed IC


def datasheet_check(refs, p, sym_pins):
    label = '%s (%s)' % (p['value'], refs[0])
    text_of = (p.get('mpn') or '') + ' ' + p['value']
    cfg = None
    for pat, c in DATASHEETS:
        if re.search(pat, text_of, re.I):
            cfg = c
            break
    if not cfg:
        return
    best = ds_table(cfg, sym_pins, p.get('_lcsc_pdf'))
    if not best:
        R.warn(label, 'datasheet: could not download (%s)' % cfg['urls'][0])
        return
    _, key, by_num, (status, ok, conflict, missing, total) = best
    if status == 'PASS':
        R.ok(label, 'datasheet %s: %d/%d pins confirmed by number and name%s' % (
            key, len(ok), total, (' (%d not found in the text)' % len(missing)) if missing else ''))
        # self-test: swap two differently named pins; the comparison must now fail
        named = gate_names(sym_pins)
        nums = [n for n in sorted(named) if bare(named[n]) not in ('', 'NC')]
        # swap pins of different kinds (e.g. the supply with a signal), the mix-up that matters
        kinds = {n: sym_pins[n][1] for n in nums}
        pair = next(((a, b) for a in nums for b in nums
                     if a != b and kinds[a] != kinds[b] and bare(named[a]) != bare(named[b])), None) or \
            next(((a, b) for a in nums for b in nums if a < b and bare(named[a]) != bare(named[b])), None)
        if pair:
            m = dict(named)
            m[pair[0]], m[pair[1]] = m[pair[1]], m[pair[0]]
            SELFTEST.append((label, compare_pins(m, by_num)[0] != 'PASS'))
    elif status == 'FAIL':
        R.fail(label, 'datasheet %s: pin name differs: %s' % (key, '; '.join(conflict)))
    else:
        R.warn(label, 'datasheet %s: UNPARSED, pin table not readable from the PDF text '
               '(%d/%d matched) -- check by eye' % (key, len(ok), total))


# ---------------------------------------------------------------------------
# EasyEDA symbol and footprint
# ---------------------------------------------------------------------------
def ee_parts(code):
    d = L.easyeda_cad(code)
    if not d:
        return None, None
    from easyeda2kicad.easyeda.easyeda_importer import EasyedaSymbolImporter, EasyedaFootprintImporter
    try:
        sym = EasyedaSymbolImporter(easyeda_cp_cad_data=d).get_symbol()
        spins = {str(pp.settings.spice_pin_number).strip(): pp.name.text.strip() for pp in sym.pins}
    except Exception:                                   # noqa: BLE001
        spins = None
    try:
        fp = EasyedaFootprintImporter(easyeda_cp_cad_data=d).get_footprint()
        pads = []
        for q in fp.pads:
            w, h = q.width, q.height
            if (not w or not h) and q.points:
                v = [float(x) * 0.254 for x in q.points.split()]
                xs, ys = v[0::2], v[1::2]
                w, h = max(xs) - min(xs), max(ys) - min(ys)
            pads.append(dict(num=str(q.number).strip(), x=q.center_x, y=q.center_y, w=w, h=h,
                             rot=float(q.rotation or 0), drill=2 * q.hole_radius if q.hole_radius else None,
                             tht=q.layer_id == 11))
    except Exception:                                   # noqa: BLE001
        pads = None
    return spins, pads


def extent(w, h, r):
    r = round(r) % 180
    return (h, w) if r == 90 else (w, h)


def align(ours, theirs):
    """Best rotation (0/90/180/270), optional mirror, and offset of `theirs` onto `ours`.
    Pads are matched by number where both have exactly one pad of that number; otherwise
    (and for leftovers) by nearest position.  Returns the best fit as a dict."""
    on = Counter(p['num'] for p in ours)
    tn = Counter(p['num'] for p in theirs)
    common = [n for n in on if on[n] == 1 and tn.get(n) == 1 and n]
    best = []
    for mirror in (False, True):
        for r in (0, 90, 180, 270):
            tt = []
            for p in theirs:
                x = -p['x'] if mirror else p['x']
                x2, y2 = L.rot(x, p['y'], r)
                q = dict(p)
                q.update(x=x2, y=y2, rot=(p['rot'] + r) % 360)
                tt.append(q)
            if len(common) >= 2:
                om = {p['num']: p for p in ours}
                tm = {p['num']: p for p in tt}
                dx = sum(om[n]['x'] - tm[n]['x'] for n in common) / len(common)
                dy = sum(om[n]['y'] - tm[n]['y'] for n in common) / len(common)
            else:
                dx = sum(p['x'] for p in ours) / len(ours) - sum(p['x'] for p in tt) / len(tt)
                dy = sum(p['y'] for p in ours) / len(ours) - sum(p['y'] for p in tt) / len(tt)
            for q in tt:
                q['x'] += dx
                q['y'] += dy
            # match
            pairs, used = [], set()
            tm = defaultdict(list)
            for i, q in enumerate(tt):
                tm[q['num']].append(i)
            left = []
            for p in ours:
                c = [i for i in tm.get(p['num'], []) if i not in used]
                if len(common) >= 2 and c:
                    i = min(c, key=lambda i: math.hypot(tt[i]['x'] - p['x'], tt[i]['y'] - p['y']))
                    used.add(i)
                    pairs.append((p, tt[i]))
                else:
                    left.append(p)
            for p in left:
                c = [i for i in range(len(tt)) if i not in used]
                if not c:
                    continue
                i = min(c, key=lambda i: math.hypot(tt[i]['x'] - p['x'], tt[i]['y'] - p['y']))
                if math.hypot(tt[i]['x'] - p['x'], tt[i]['y'] - p['y']) < 1.0:
                    used.add(i)
                    pairs.append((p, tt[i]))
            errs = [math.hypot(a['x'] - b['x'], a['y'] - b['y']) for a, b in pairs]
            rms = math.sqrt(sum(e * e for e in errs) / len(errs)) if errs else 1e9
            unmatched_t = [tt[i] for i in range(len(tt)) if i not in used]
            unmatched_o = [p for p in ours if not any(p is a for a, _ in pairs)]
            best.append(dict(mirror=mirror, rot=r, rms=rms, pairs=pairs, dx=dx, dy=dy,
                             only_ours=unmatched_o, only_theirs=unmatched_t,
                             n_match=len(pairs)))
    best.sort(key=lambda b: (-b['n_match'], b['rms']))
    return best


# Drill sizes the maker's own recommended layout gives, where JLC's library differs.  The regex
# must match the cached datasheet text, so the figure is read, not just typed in.
DS_DRILLS = [
    (r'USB4105', 'usb4105', {'SH': 0.60}, r'4x\s+0\.60(?s:.*?)4x\s+0\.60(?s:.*?)4x\s+1\.00',
     'GCT USB4105 Recommended PCB Layout: 4x 0.60 mm shell slots in 4x 1.00 mm pads'),
]


def ds_drill_ok(fp_id, num, drill):
    for pat, key, d, rx, cite in DS_DRILLS:
        if re.search(pat, fp_id) and num in d and abs(d[num] - drill) <= 0.05:
            text = L.datasheet_text(key, []) or ''
            if re.search(rx, text):
                return cite
    return None


def footprint_check(label, fp_id, ours, theirs, sym_pins):
    fits = align(ours, theirs)
    plain = [f for f in fits if not f['mirror']]
    mirr = [f for f in fits if f['mirror']]
    f = plain[0]
    m = mirr[0]
    if m['n_match'] >= f['n_match'] and m['rms'] < 0.5 * f['rms'] and f['rms'] > 0.1:
        R.fail(label, 'footprint %s matches JLC\'s drawing only MIRRORED (rms %.2f vs %.2f mm): '
               'pins would be swapped' % (fp_id, m['rms'], f['rms']))
        return
    worst_lat, worst_ax, worst_pad, size_notes, drill_bad = 0.0, 0.0, None, [], []
    ds_notes = set()
    for a, b in f['pairs']:
        ex, ey = b['x'] - a['x'], b['y'] - a['y']
        w, h = extent(a['w'], a['h'], a['rot'])
        # lateral = across the pad's short side (what decides whether the lead lands).  Where our
        # pad is wider than JLC's, an offset that keeps their pad inside ours is no error.
        tw0, th0 = extent(b['w'], b['h'], b['rot'])
        if w <= h:
            lat, ax = max(0.0, abs(ex) - max(0.0, (w - tw0) / 2)), abs(ey)
        else:
            lat, ax = max(0.0, abs(ey) - max(0.0, (h - th0) / 2)), abs(ex)
        lat = round(lat, 4)
        if lat > worst_lat:
            worst_lat, worst_pad = lat, a['num']
        worst_ax = max(worst_ax, ax)
        tw, th = extent(b['w'], b['h'], b['rot'])
        if b['w'] and b['h'] and (abs(tw - w) > 0.1 or abs(th - h) > 0.1):
            size_notes.append('%s %.2fx%.2f vs %.2fx%.2f' % (a['num'], w, h, tw, th))
        if b.get('drill') and a.get('drill') and a['drill'] + 0.05 < b['drill']:
            cite = ds_drill_ok(fp_id, a['num'], a['drill'])
            if cite:
                ds_notes.add('%s %.2f (JLC %.2f) follows %s' % (a['num'], a['drill'], b['drill'], cite))
            else:
                drill_bad.append('%s %.2f < %.2f' % (a['num'], a['drill'], b['drill']))
    electrical = set(sym_pins)
    miss_o = [p['num'] for p in f['only_ours']]
    miss_t = [p['num'] for p in f['only_theirs']]
    head = 'footprint %s vs JLC: %d pads matched, rot %d deg, worst lateral %.3f mm (pad %s), axial %.3f mm' % (
        fp_id.split(':')[1], f['n_match'], f['rot'], worst_lat, worst_pad, worst_ax)
    bad_missing = [n for n in miss_o if n in electrical] + [n for n in miss_t if n in electrical]
    if worst_lat > 0.15 or drill_bad or bad_missing:
        R.fail(label, head + ('; drill smaller than JLC: %s' % ', '.join(drill_bad) if drill_bad else '') +
               ('; pin pads on one side only: ours %s, JLC %s' % (miss_o, miss_t) if bad_missing else ''))
    elif worst_lat > 0.10 or worst_ax > 0.3:
        R.warn(label, head + ' (land pattern differs from JLC\'s; check)')
    else:
        R.ok(label, head)
    if (miss_o or miss_t) and not bad_missing:
        R.info(label, 'non-pin pads on one side only: ours %s, JLC %s' % (miss_o, miss_t))
    if ds_notes:
        R.info(label, 'drill smaller than JLC\'s library but per the maker\'s layout: ' + '; '.join(sorted(ds_notes)))
    if size_notes:
        R.info(label, 'pad sizes differ >0.1 mm (land pattern style): ' + '; '.join(size_notes[:6]) +
               (' ...' if len(size_notes) > 6 else ''))
    if f['rot']:
        R.info(label, 'JLC library orientation is %d deg from ours: their CPL rotation needs this '
               'correction if they place from their library' % f['rot'])


def symbol_check(label, sym_pins, ee_pins, kind):
    ours = {n: v[0] for n, v in sym_pins.items()}
    if all(not v for v in ours.values() if v is not None) or kind in ('R', 'C'):
        if len(ee_pins) != len(ours):
            R.fail(label, 'symbol pin count %d vs JLC %d' % (len(ours), len(ee_pins)))
        return
    if ee_pins and all(re.sub(r'\D', '', v) == k or not v.strip() for k, v in ee_pins.items()):
        R.info(label, 'symbol: JLC\'s symbol has no pin names (numbers only); %d vs %d pins'
               % (len(ee_pins), len(ours)))
        return
    diffs, same = [], 0
    for n in sorted(set(ours) | set(ee_pins)):
        a, b = ours.get(n), ee_pins.get(n)
        if a is None or b is None:
            diffs.append('%s: ours %s / JLC %s' % (n, a, b))
            continue
        na, nb = bare(a), bare(b)
        if na == nb or (kind == 'D' and {na, nb} <= {'K', 'A', 'CATHODE', 'ANODE', '1', '2', '-', '+'}
                        and LED_POL(n, na) == LED_POL(n, nb)):
            same += 1
        else:
            diffs.append('%s: ours %s / JLC %s' % (n, a, b))
    ak = kind == 'D' and len(ours) == 2 and all(
        {LED_POL(n, bare(ours.get(n) or '')), LED_POL(n, bare(ee_pins.get(n) or ''))} == {'A', 'K'} for n in ours)
    if not diffs:
        R.ok(label, 'symbol: %d pins, names agree with JLC\'s symbol' % same)
    elif ak:
        R.ok(label, 'symbol: A and K present on both; JLC numbers them the other way (handled by function)')
    else:
        R.warn(label, 'symbol: %d pins agree, %d differ (names only; datasheet check decides): %s'
               % (same, len(diffs), '; '.join(diffs[:8]) + (' ...' if len(diffs) > 8 else '')))


def LED_POL(num, name):
    if name in ('K', 'CATHODE', '-'):
        return 'K'
    if name in ('A', 'ANODE', '+'):
        return 'A'
    return {'1': 'K', '2': 'A'}.get(name, '?')


# ---------------------------------------------------------------------------
# LCSC record vs. design
# ---------------------------------------------------------------------------
PKG_SYN = [('SOT-25', 'SOT-23-5'), ('SOT-26', 'SOT-23-6'), ('SOP', 'SOIC'), ('SC-70', 'SOT-353'),
           ('SOT-23-5L', 'SOT-23-5'), ('SOT-23-6L', 'SOT-23-6')]


def pkg_tokens(s):
    s = (s or '').upper().replace('_', '-')
    for a, b in PKG_SYN:
        s = s.replace(a, b)
    return set(re.findall(r'\d{4}|SOT-23-\d|SOIC-\d+|SSOP-\d+|TSSOP-\d+|QFN-\d+|DFN-\d+|SOT-\d+', s))


def lcsc_check(label, p, code, refs):
    info = L.lcsc_info(code)
    if not info:
        R.fail(label, 'LCSC %s: no such part (or LCSC unreachable and not cached)' % code)
        return None
    model = (info.get('productModel') or '').upper().replace(' ', '')
    want = re.split(r'[ (,]', (p.get('mpn') or '').strip())[0].upper()
    if want and want not in ('ANY', 'CHERRY') and len(want) > 4:
        if want.replace('-', '') not in model.replace('-', '') and model.replace('-', '') not in want.replace('-', ''):
            R.fail(label, 'LCSC %s is %s (%s), design asks for %s' % (
                code, info.get('productModel'), info.get('brandNameEn'), p.get('mpn')))
        else:
            R.ok(label, 'LCSC %s = %s %s' % (code, info.get('brandNameEn'), info.get('productModel')))
    else:
        R.info(label, 'LCSC %s = %s %s (%s)' % (code, info.get('brandNameEn'), info.get('productModel'),
                                                 info.get('productNameEn')))
    pk_l, pk_f = pkg_tokens(info.get('encapStandard')), pkg_tokens(p['fp'])
    if pk_l and pk_f and not (pk_l & pk_f):
        R.warn(label, 'package: LCSC says %s, footprint is %s' % (info.get('encapStandard'), p['fp']))
    prm = info.get('params') or {}
    if p['lib'] == 'Device:R':
        v = L.parse_value(prm.get('Resistance'))
        if not L.rel_close(v, L.parse_value(p['value'])):
            R.fail(label, 'value: design %s, LCSC part is %s' % (p['value'], prm.get('Resistance')))
    if p['lib'] == 'Device:C':
        v = L.parse_value(prm.get('Capacitance'))
        if not L.rel_close(v, L.parse_value(p['value'])):
            R.fail(label, 'value: design %s, LCSC part is %s' % (p['value'], prm.get('Capacitance')))
    need = len(refs) * N_BOARDS
    stock = info.get('stockNumber') or 0
    if stock < need:
        R.warn(label, 'LCSC stock %d < %d needed for %d boards (as of %s)' % (stock, need, N_BOARDS, info.get('fetched')))
    p['_lcsc_pdf'] = info.get('pdfUrl')
    return info


# ---------------------------------------------------------------------------
def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--offline', action='store_true', help='use the cache only')
    ap.add_argument('--part', action='append', default=[], help='REF=Cnnnn override (testing)')
    a = ap.parse_args()
    if a.offline:
        L.http_get = lambda *x, **k: (_ for _ in ()).throw(IOError('offline'))
    over = dict(x.split('=') for x in a.part)
    design = L.load_design()
    groups = defaultdict(list)
    no_lcsc = []
    for p in design.parts:
        if not L.assembled(p):
            continue
        code = over.get(p['ref']) or L.lcsc_of(p)
        if not code:
            no_lcsc.append(p['ref'])
            continue
        groups[(code, p['lib'], p['fp'])].append(p)
    if no_lcsc:
        R.warn('no LCSC number', '%d assembled parts have none, so no second-source check: %s' % (
            len(no_lcsc), ' '.join(no_lcsc)))
    for (code, lib, fp_id), ps in sorted(groups.items(), key=lambda kv: kv[1][0]['ref']):
        p = ps[0]
        refs = [q['ref'] for q in ps]
        nums = [int(re.sub(r'\D', '', r) or 0) for r in refs]
        run = len(refs) > 2 and nums == list(range(nums[0], nums[0] + len(nums)))
        label = '%s %s' % (refs[0] + '..' + refs[-1] if run else ','.join(refs), p['value'])[:22]
        info = lcsc_check(label, p, code, refs)
        try:
            sym_pins = L.symbol_pins(lib)
            ours = L.footprint_pads(fp_id)
        except Exception as e:                           # noqa: BLE001
            R.fail(label, 'cannot read our symbol/footprint: %s' % e)
            continue
        # our own consistency
        pad_nums = {q['num'] for q in ours}
        lost = sorted(n for n in sym_pins if n not in pad_nums)
        if lost:
            R.fail(label, 'symbol pins with no footprint pad: %s' % lost)
        spins, epads = ee_parts(code)
        kind = re.sub(r'\d.*', '', p['ref'])
        if spins is not None:
            symbol_check(label, sym_pins, spins, kind)
        if kind == 'D' and spins and epads:
            # Diodes/LEDs: JLC often numbers anode = 1 where KiCad has cathode = 1.  Match the
            # pads by function (cathode to cathode), or the orientation note below would be 180
            # degrees wrong and could put the LED in backwards.
            pol_o = {LED_POL(n, bare(v[0])): n for n, v in sym_pins.items() if v and v[0]}
            pol_t = {LED_POL(n, bare(v)): n for n, v in spins.items() if v}
            if set(pol_o) == {'A', 'K'} == set(pol_t) and pol_o != pol_t:
                ren = {pol_t[k]: pol_o[k] for k in 'AK'}
                epads = [dict(q, num=ren.get(q['num'], q['num'])) for q in epads]
                R.info(label, 'JLC numbers this diode the other way (their pin %s = anode, ours %s); '
                       'footprint compared cathode to cathode' % (pol_t['A'], pol_o['A']))
        if epads:
            footprint_check(label, fp_id, ours, epads, sym_pins)
        elif info:
            R.warn(label, 'JLC library has no footprint for %s' % code)
        if kind in ('U', 'J'):
            datasheet_check(refs, p, sym_pins)
    if SELFTEST:
        caught = [l for l, c in SELFTEST if c]
        missed = [l for l, c in SELFTEST if not c]
        (R.ok if not missed else R.fail)('self-test', 'swapped two pins of each datasheet-confirmed IC: '
                                         '%d/%d caught%s' % (len(caught), len(SELFTEST),
                                                             ('; missed: ' + ', '.join(missed)) if missed else ''))
    R.finish()


if __name__ == '__main__':
    main()
