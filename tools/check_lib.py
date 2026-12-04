"""Shared helpers for the check_*.py scripts: design data, KiCad libraries, netlist, board,
and cached second-source data (LCSC part data, EasyEDA symbols/footprints, datasheets).

Everything fetched from the network is cached under tools/cache/, so a second run works
offline and gives the same answer.  Delete a cache file to refetch it.
"""
import importlib
import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from sexp import parse, find, find_all  # noqa: E402

SHARE = os.environ.get('KICAD_SHARE', '/Applications/KiCad/KiCad.app/Contents/SharedSupport')
SYMDIR = os.environ.get('KICAD10_SYMBOL_DIR', os.path.join(SHARE, 'symbols'))
FPDIR = os.environ.get('KICAD10_FOOTPRINT_DIR', os.path.join(SHARE, 'footprints'))
CACHE = os.path.join(HERE, 'cache')
OUT = os.path.join(ROOT, 'out', 'checks')
NETLIST = os.environ.get('CHECK_NETLIST') or os.path.join(ROOT, 'out', 'usb_switch.net')
PCB = os.path.join(ROOT, 'usb_switch.kicad_pcb')
PROJECT_SYM = os.path.join(ROOT, 'usb_switch.kicad_sym')
PROJECT_FP = os.path.join(ROOT, 'usb_switch.pretty')
for d in (CACHE, OUT):
    os.makedirs(d, exist_ok=True)


# ---------------------------------------------------------------------------
# reporting
# ---------------------------------------------------------------------------
class Report:
    """PASS / WARN / FAIL / INFO lines, a summary line, a JSON copy under out/checks/."""

    def __init__(self, name):
        self.name, self.rows = name, []

    def add(self, status, item, msg):
        self.rows.append((status, item, msg))
        print('%-4s  %-22s %s' % (status, item, msg))
        sys.stdout.flush()

    def ok(self, item, msg=''):
        self.add('PASS', item, msg)

    def warn(self, item, msg):
        self.add('WARN', item, msg)

    def fail(self, item, msg):
        self.add('FAIL', item, msg)

    def info(self, item, msg):
        self.add('INFO', item, msg)

    def counts(self):
        c = {k: 0 for k in ('PASS', 'WARN', 'FAIL', 'INFO')}
        for s, _, _ in self.rows:
            c[s] += 1
        return c

    def finish(self):
        c = self.counts()
        print('\n%s: %d pass, %d warn, %d fail' % (self.name, c['PASS'], c['WARN'], c['FAIL']))
        json.dump({'name': self.name, 'counts': c, 'rows': self.rows},
                  open(os.path.join(OUT, self.name + '.json'), 'w'), indent=1)
        sys.exit(1 if c['FAIL'] else 0)


# ---------------------------------------------------------------------------
# design.py
# ---------------------------------------------------------------------------
def load_design():
    if 'design' in sys.modules:
        return importlib.reload(sys.modules['design'])
    return importlib.import_module('design')


LCSC_RE = re.compile(r'\bC\d{3,8}\b')


def lcsc_of(p):
    """The LCSC number of a design part: an explicit field, or 'LCSC Cnnnn' in mpn / note."""
    for key in ('lcsc', 'LCSC', 'lcsc_pn'):
        v = p.get(key)
        if v:
            return str(v).strip()
    for key in ('mpn', 'note'):
        m = LCSC_RE.search(p.get(key) or '')
        if m and 'LCSC' in (p.get(key) or ''):
            return m.group(0)
    return None


def assembled(p):
    """Parts the assembler places (not DNP, not test pads / holes / artwork)."""
    if p.get('dnp'):
        return False
    lib = p.get('lib', '')
    if lib.startswith('Connector:TestPoint') or lib.startswith('Mechanical:'):
        return False
    if p.get('bom') is False or p.get('exclude_bom') or p.get('no_bom'):
        return False
    return True


# ---------------------------------------------------------------------------
# KiCad symbols
# ---------------------------------------------------------------------------
_symlib_cache = {}


def _symlib(path):
    if path not in _symlib_cache:
        tree = parse(open(path).read())[0]
        _symlib_cache[path] = {s[1]: s for s in find_all(tree, 'symbol')}
    return _symlib_cache[path]


def symbol_pins(lib_id):
    """{number: (name, type, unit)} for a KiCad symbol 'Lib:Name' (handles 'extends')."""
    lib, name = lib_id.split(':', 1)
    path = PROJECT_SYM if lib == 'usb_switch' else os.path.join(SYMDIR, lib + '.kicad_sym')
    syms = _symlib(path)
    s = syms[name]
    ext = find(s, 'extends')
    base = syms[ext[1]] if ext else s
    pins = {}
    for u in [base] + find_all(base, 'symbol'):
        m = re.search(r'_(\d+)_\d+$', str(u[1])) if u is not base else None
        unit = int(m.group(1)) if m else 0
        for p in find_all(u, 'pin'):
            nm, num = find(p, 'name'), find(p, 'number')
            pins.setdefault(num[1], (nm[1], str(p[1]), unit))
    return pins


# ---------------------------------------------------------------------------
# KiCad footprints (library geometry, footprint-local coordinates)
# ---------------------------------------------------------------------------
def footprint_file(fp_id):
    lib, name = fp_id.split(':', 1)
    if lib == 'usb_switch':
        return os.path.join(PROJECT_FP, name + '.kicad_mod')
    return os.path.join(FPDIR, lib + '.pretty', name + '.kicad_mod')


def _pad_record(p):
    at = find(p, 'at')
    size = find(p, 'size')
    drill = find(p, 'drill')
    d = None
    if drill:
        nums = [float(x) for x in drill[1:] if not isinstance(x, list) and re.match(r'^-?[\d.]+$', str(x))]
        d = nums[0] if nums else None
    layers = find(p, 'layers')
    net = find(p, 'net')
    return dict(num=str(p[1]), kind=str(p[2]), shape=str(p[3]),
                x=float(at[1]), y=float(at[2]), rot=float(at[3]) if len(at) > 3 else 0.0,
                w=float(size[1]), h=float(size[2]), drill=d,
                layers=[str(x) for x in layers[1:]] if layers else [],
                net=(str(net[-1]) if net else None))


def footprint_pads(fp_id):
    """Copper pads of a library footprint: list of dicts in footprint-local mm."""
    tree = parse(open(footprint_file(fp_id)).read())[0]
    out = []
    for p in find_all(tree, 'pad'):
        r = _pad_record(p)
        if r['kind'] == 'np_thru_hole':
            continue
        if not any('Cu' in l for l in r['layers']):
            continue
        out.append(r)
    return out


def rot(x, y, deg):
    """KiCad rotation: positive angles turn counter-clockwise on screen (y down)."""
    a = math.radians(deg)
    return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)


# ---------------------------------------------------------------------------
# board
# ---------------------------------------------------------------------------
def load_board(path=PCB):
    """{ref: dict(fp, x, y, rot, layer, pads=[... absolute x/y, net ...])} and the track list."""
    tree = parse(open(path).read())[0]
    fps = {}
    for f in find_all(tree, 'footprint'):
        at = find(f, 'at')
        fx, fy = float(at[1]), float(at[2])
        fr = float(at[3]) if len(at) > 3 else 0.0
        ref = None
        for prop in find_all(f, 'property'):
            if prop[1] == 'Reference':
                ref = prop[2]
        if ref is None:
            continue
        pads = []
        for p in find_all(f, 'pad'):
            r = _pad_record(p)
            dx, dy = rot(r['x'], r['y'], fr)
            r['ax'], r['ay'] = fx + dx, fy + dy
            pads.append(r)
        layer = find(f, 'layer')
        fps[ref] = dict(fp=str(f[1]), x=fx, y=fy, rot=fr, layer=str(layer[1]), pads=pads)
    tracks = []
    for t in find_all(tree, 'segment'):
        s, e, w = find(t, 'start'), find(t, 'end'), find(t, 'width')
        net, layer = find(t, 'net'), find(t, 'layer')
        tracks.append(dict(x0=float(s[1]), y0=float(s[2]), x1=float(e[1]), y1=float(e[2]),
                           w=float(w[1]), net=str(net[-1]) if net else None, layer=str(layer[1])))
    return fps, tracks


# ---------------------------------------------------------------------------
# out/pair_lengths.csv (tools/pair_report.py)
# ---------------------------------------------------------------------------
PAIR_CSV = os.path.join(ROOT, 'out', 'pair_lengths.csv')


def read_pair_lengths(path=PAIR_CSV):
    """({pair: row} per net segment, {port: row} end-to-end paths).  The file holds one CSV
    table per block, separated by a blank line; the first column names the row."""
    import csv
    import io
    if not os.path.exists(path):
        return {}, {}
    blocks = [b for b in re.split(r'\n\s*\n', open(path).read()) if b.strip()]
    tables = [list(csv.DictReader(io.StringIO(b))) for b in blocks]
    segs, paths = {}, {}
    for i, t in enumerate(tables):
        if not t:
            continue
        key = list(t[0].keys())[0]
        d = {r[key]: r for r in t}
        if i == 0:
            segs = d
        elif key.startswith('path'):
            paths = d
    return segs, paths


# ---------------------------------------------------------------------------
# netlist (KiCad's export from the schematic)
# ---------------------------------------------------------------------------
def load_netlist(path=NETLIST):
    """comps {ref: {value, footprint, lib}}, nets {net: [(ref, pin, function, type)]},
    pin_net {(ref, pin): net}."""
    tree = parse(open(path).read())[0]
    comps = {}
    for c in find_all(find(tree, 'components'), 'comp'):
        ref = find(c, 'ref')[1]
        val = find(c, 'value')
        fpn = find(c, 'footprint')
        ls = find(c, 'libsource')
        comps[ref] = dict(value=val[1] if val else '', footprint=fpn[1] if fpn else '',
                          lib=('%s:%s' % (find(ls, 'lib')[1], find(ls, 'part')[1])) if ls else '')
    nets, pin_net = {}, {}
    for n in find_all(find(tree, 'nets'), 'net'):
        name = find(n, 'name')[1].lstrip('/')
        for node in find_all(n, 'node'):
            ref, pin = find(node, 'ref')[1], find(node, 'pin')[1]
            fn = find(node, 'pinfunction')
            ty = find(node, 'pintype')
            fn = fn[1] if fn else ''
            fn = re.sub(r'_%s$' % re.escape(pin), '', fn)      # KiCad appends _<pin> to stacked names
            nets.setdefault(name, []).append((ref, pin, fn, ty[1] if ty else ''))
            pin_net[(ref, pin)] = name
    return comps, nets, pin_net


# ---------------------------------------------------------------------------
# second sources (network, cached)
# ---------------------------------------------------------------------------
UA = {'User-Agent': 'Mozilla/5.0 (hardware-design-check)', 'Accept': '*/*'}


def http_get(url, timeout=40):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def cached_json(kind, key, fetch):
    path = os.path.join(CACHE, kind, re.sub(r'[^\w.-]', '_', key) + '.json')
    if os.path.exists(path):
        return json.load(open(path))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = fetch()
    if data is not None:
        json.dump(data, open(path, 'w'))
    return data


def lcsc_info(code):
    """LCSC product record: model, brand, package, parameters, stock, datasheet URL."""
    def fetch():
        for attempt in range(3):
            try:
                raw = http_get('https://wmsc.lcsc.com/ftps/wm/product/detail?productCode=' + code)
                d = json.loads(raw).get('result')
                if not d:
                    return None
                keep = ('productCode', 'productModel', 'productNameEn', 'brandNameEn',
                        'encapStandard', 'stockNumber', 'pdfUrl', 'catalogName', 'productIntroEn')
                out = {k: d.get(k) for k in keep}
                out['params'] = {p.get('paramNameEn'): p.get('paramValueEn')
                                 for p in (d.get('paramVOList') or [])}
                out['fetched'] = time.strftime('%Y-%m-%d')
                return out
            except Exception as e:                      # noqa: BLE001
                err = e
                time.sleep(2)
        print('  (LCSC fetch failed for %s: %s)' % (code, err))
        return None
    return cached_json('lcsc', code, fetch)


def easyeda_cad(code):
    """EasyEDA (JLC) library entry for an LCSC part: its symbol and footprint."""
    def fetch():
        from easyeda2kicad.easyeda.easyeda_api import EasyedaApi
        d = EasyedaApi().get_cad_data_of_component(lcsc_id=code)
        return d or None
    try:
        return cached_json('easyeda', code, fetch)
    except Exception as e:                              # noqa: BLE001
        print('  (EasyEDA fetch failed for %s: %s)' % (code, e))
        return None


def datasheet_text(key, urls):
    """Download a datasheet PDF (first URL that works) and return pdftotext -layout text."""
    import subprocess
    d = os.path.join(CACHE, 'datasheets')
    os.makedirs(d, exist_ok=True)
    pdf = os.path.join(d, key + '.pdf')
    txt = os.path.join(d, key + '.txt')
    if not os.path.exists(txt):
        if not os.path.exists(pdf):
            for u in urls:
                try:
                    data = http_get(u, timeout=60)
                    if data[:4] == b'%PDF':
                        open(pdf, 'wb').write(data)
                        break
                except Exception:                        # noqa: BLE001
                    continue
        if not os.path.exists(pdf):
            return None
        subprocess.run(['pdftotext', '-layout', pdf, txt], check=False)
    return open(txt, errors='replace').read() if os.path.exists(txt) else None


# ---------------------------------------------------------------------------
# names and values
# ---------------------------------------------------------------------------
SYN = [
    (r'^(VCC|VDD|VCCA|VCC33|V\+|VIN|IN)$', 'SUPPLY'),
    (r'^(GND|VSS|AGND|DGND|PGND|EP|EPAD|PAD|THERMAL|V-|GND\d*)$', 'GND'),
    (r'^(D\+|DP|DPLUS|D_P|USB_DP)$', 'D+'),
    (r'^(D-|DM|DN|DMINUS|D_N|USB_DM|USB_DN)$', 'D-'),
]


def norm_pin(name):
    """Comparable form of a pin name: overbars and n/_N/# suffixes become a leading '/',
    case and separators are dropped, a few synonyms are unified."""
    n = name.strip()
    low = False
    if '~{' in n or n.startswith('~') or n.startswith('/') or n.startswith('!'):
        low = True
    n = re.sub(r'~\{([^}]*)\}', r'\1', n).replace('~', '').lstrip('/!')
    if re.search(r'(_N|#|_B|N)$', n) and len(n) > 2 and n.upper() not in ('EN', 'IN', 'DN', 'GN'):
        if n.endswith('#') or n.upper().endswith('_N') or n.upper().endswith('_B'):
            low = True
            n = re.sub(r'(#|_[NnBb])$', '', n)
    n = n.upper().replace(' ', '').replace('_', '')
    for pat, rep in SYN:
        if re.match(pat, n):
            n = rep
            break
    return ('/' if low else '') + n


UNIT = {'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'µ': 1e-6, 'm': 1e-3, 'k': 1e3, 'K': 1e3, 'M': 1e6, 'G': 1e9}


def parse_value(s):
    """'4.7uF' -> 4.7e-6, '10k' -> 1e4, '1k5' -> 1500, '560' -> 560, '62.5mW' -> 0.0625."""
    if s is None:
        return None
    t = str(s).strip().replace('Ω', '').replace('ohm', '').replace(' ', '')
    m = re.match(r'^([\d.]+)([pnuµmkKMG]?)(\d*)', t)
    if not m:
        return None
    num, unit, frac = m.groups()
    v = float(num + ('.' + frac if frac and '.' not in num else ''))
    return v * UNIT.get(unit, 1.0)


def rel_close(a, b, tol=0.02):
    return a is not None and b is not None and abs(a - b) <= tol * max(abs(a), abs(b), 1e-30)
