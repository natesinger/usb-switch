#!/usr/bin/env python3
"""Datasheet-style design rules, checked on the exported netlist (pin functions and types from
the symbols), the board (pad positions) and the parts' LCSC ratings (cached by check_parts.py,
fetched here if missing).

  board      the board matches the schematic (refs, footprints, every pad's net); if not, the
             placement checks below are skipped
  power      every supply pin on a rail the datasheet allows, every ground pin on GND,
             every exposed pad on GND
  inputs     no CMOS input floating: each input reaches a driver, a rail or a resistor
  outputs    no two push-pull outputs on one net
  open-drain each open-drain net has a pull-up to a rail the pin tolerates
  decoupling each IC supply pin has a capacitor to GND whose pad is within DECAP_MM of it
  ratings    capacitor voltage >= 1.5x the highest voltage it sees; resistor dissipation
             <= half its rating; LED current within rating and visible at min/max Vf
  enables    TPS20xxC EN polarity (read from the datasheet) vs. the signal driving it
  USB        CC: one 5.1 k Rd per CC pin, CC1 and CC2 separate; D+/D- routed as pairs, no
             P/N swap on any pin; VBUS capacitance at the connector <= 10 uF
"""
import csv
import math
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_lib as L  # noqa: E402

R = L.Report('check_rules')
DECAP_MM = float(os.environ.get('DECAP_MM', '3.0'))

# Highest voltage on each rail.  VBUS: USB 2.0 allows 5.25 V at the host (USB-C default
# power up to 5.5 V), +3V3: AP2112 +-1.5 % plus margin.
RAIL_V = {'GND': 0.0, '+3V3': 3.4, 'VBUS': 5.5}
RAIL_RE = [(r'^GND$', 0.0), (r'^\+3V3$', 3.4), (r'^VBUS$', 5.5), (r'^P\d_VBUS$', 5.5)]


def rail_v(net):
    for pat, v in RAIL_RE:
        if re.match(pat, net or ''):
            return v
    return None


# Supply pins: part (regex on value / MPN) -> {normalised pin name: allowed nets (regex)}.
# Source: each datasheet's Pin Functions table and Recommended Operating Conditions.
SUPPLY_RULES = [
    (r'TPS20\d\dC', {'SUPPLY': r'^VBUS$', 'OUT': r'^P\d_VBUS$'},
     'TPS20xxC SLVSAU6 sec. 5 / 6.3: IN 4.5-5.5 V, OUT to the port'),
    (r'AP2112', {'SUPPLY': r'^VBUS$', 'EN': r'^VBUS$', 'VOUT': r'^\+3V3$'},
     'AP2112 Pin Descriptions: VIN 2.5-6 V; EN high = on (tied to VIN)'),
    (r'TMUXHS221', {'SUPPLY': r'^\+3V3$'}, 'TMUXHS221 sec. 6.3: VCC 3.0-3.6 V'),
    (r'TMUXHS4212', {'SUPPLY': r'^\+3V3$'}, 'TMUXHS4212 sec. 6.3: VCC 3.0-3.6 V'),
    (r'TUSB1002', {'SUPPLY': r'^\+3V3$'}, 'TUSB1002A sec. 6.3: VCC 3.0-3.6 V'),
    (r'HD3SS3220', {'VDD5': r'^VBUS$', 'SUPPLY': r'^\+3V3$'},
     'HD3SS3220 sec. 6.3: VDD5 4.5-5.5 V, VCC33 3.0-3.6 V'),
    (r'74HC|74LVC|SN74', {'SUPPLY': r'^\+3V3$'}, '74HC: 2-6 V, 74LVC: 1.65-5.5 V'),
    (r'USBLC6', {'VBUS': r'^(VBUS|P\d_VBUS)$'}, 'USBLC6-2 fig. 1: VBUS pin to the line it protects'),
]
NO_DECAP = [r'USBLC6']                      # ESD arrays: no supply to decouple

# Required bulk capacitance per part and pin (datasheet application section).
BULK = [
    (r'AP2112', 'SUPPLY', 1e-6, 'AP2112 Application: CIN >= 1 uF ceramic'),
    (r'AP2112', 'VOUT', 1e-6, 'AP2112 Application: COUT >= 1 uF ceramic'),
    (r'TPS20\d\dC', 'SUPPLY', 0.1e-6, 'TPS20xxC pin table: >= 0.1 uF from IN to GND close to the IC'),
]

# Defaults when the LCSC record has no number for it.
LED_VF = {'red': (1.8, 2.4), 'yellow': (1.8, 2.4), 'green': (1.8, 2.4), 'orange': (1.8, 2.4),
          'blue': (2.6, 3.4), 'white': (2.6, 3.4), 'truegreen': (2.6, 3.4)}
R_POWER = {'0201': 0.05, '0402': 0.0625, '0603': 0.1, '0805': 0.125, '1206': 0.25}
DRIVER_I_MAX = 4e-3                         # 74HC/LVC outputs: datasheet IOH/IOL test current


def two_pin(ref):
    return re.match(r'^(R|C|D|L|FB)\d', ref) is not None


def main():
    design = L.load_design()
    dp = {p['ref']: p for p in design.parts}
    comps, nets, pin_net = L.load_netlist()
    fps, tracks = L.load_board()
    pins_of = defaultdict(dict)                  # ref -> {pin: (net, function, type)}
    for net, nodes in nets.items():
        for ref, pin, fn, ty in nodes:
            pins_of[ref][pin] = (net, fn, ty)

    board_ok = board_sync(comps, pin_net, fps)

    def part_value(ref):
        p = dp.get(ref, {})
        return '%s %s' % (p.get('value', comps.get(ref, {}).get('value', '')), p.get('mpn') or '')

    def info_of(ref):
        p = dp.get(ref)
        code = L.lcsc_of(p) if p else None
        return (L.lcsc_info(code) or {}) if code else {}

    # ---- passive graph: which nets reach which through one two-pin part --------------------
    links = defaultdict(list)                    # net -> [(ref, other_net)]
    for ref, ps in pins_of.items():
        if two_pin(ref) and len(ps) == 2:
            (a, _, _), (b, _, _) = list(ps.values())
            links[a].append((ref, b))
            links[b].append((ref, a))

    def reaches_rail(net, depth=2, through=('R', 'D')):
        """Rails reachable from net through up to `depth` resistors/LEDs (not through GND)."""
        out, seen, front = set(), {net}, [net]
        for _ in range(depth):
            nxt = []
            for n in front:
                for ref, o in links[n]:
                    if not ref.startswith(through) or o in seen:
                        continue
                    seen.add(o)
                    if rail_v(o) is not None:
                        out.add((o, ref))
                    else:
                        nxt.append(o)
            front = nxt
        return out

    def net_vmax(net):
        v = rail_v(net)
        if v is not None:
            return v
        best = 0.0
        for ref, pin, fn, ty in nets.get(net, []):
            if ty in ('output', 'tri_state', 'bidirectional', 'power_out') or ref.startswith('U'):
                best = max(best, RAIL_V['+3V3'])        # logic / signal level on a 3.3 V board
        for rail, _ in reaches_rail(net):
            best = max(best, rail_v(rail))
        return best

    # ---- 1. supply and ground pins ---------------------------------------------------------
    for ref in sorted(pins_of, key=lambda r: (r[0], int(re.sub(r'\D', '', r) or 0))):
        if not ref.startswith('U'):
            continue
        val = part_value(ref)
        rule = next(((d, src) for pat, d, src in SUPPLY_RULES if re.search(pat, val, re.I)), None)
        bad, checked = [], 0
        for pin, (net, fn, ty) in pins_of[ref].items():
            n = L.norm_pin(fn)
            if n == 'GND' or (ty == 'power_in' and re.match(r'^GND', fn or '')):
                checked += 1
                if net != 'GND':
                    bad.append('%s(%s) on %s' % (pin, fn, net))
                continue
            if ty in ('power_in', 'power_out') or (rule and n in rule[0]):
                checked += 1
                if not rule:
                    R.warn(ref, 'no supply rule for %s: pin %s %s on %s' % (val.strip(), pin, fn, net))
                    continue
                allowed = rule[0].get(n) or rule[0].get('SUPPLY')
                if not allowed or not re.match(allowed, net):
                    bad.append('%s(%s) on %s, allowed %s' % (pin, fn, net, allowed))
        if bad:
            R.fail(ref, '%s supply/ground pins wrong: %s' % (val.strip(), '; '.join(bad)))
        elif checked:
            R.ok(ref, '%s: %d supply/ground pins on allowed rails (%s)' % (
                val.split()[0], checked, rule[1] if rule else 'GND only'))
    # exposed pads
    for ref, f in (fps if board_ok else {}).items():
        if not ref.startswith('U'):
            continue
        for pad in f['pads']:
            if pad['w'] * pad['h'] > 0.8 and math.hypot(pad['ax'] - f['x'], pad['ay'] - f['y']) < 0.6 \
                    and pad['kind'] == 'smd':
                (R.ok if pad['net'] == 'GND' else R.fail)(ref, 'exposed pad %s on %s' % (pad['num'] or '(EP)', pad['net']))

    # ---- 2. inputs, outputs, open drain ----------------------------------------------------
    DRIVE = ('output', 'power_out', 'tri_state', 'bidirectional', 'open_collector', 'open_emitter')

    def defined(net, depth=3):
        """True if the net is a rail, has a driver, or reaches one through resistors.  A switch,
        capacitor or connector alone does not define a level (open switch = floating input)."""
        seen, front = {net}, [net]
        for _ in range(depth + 1):
            nxt = []
            for n in front:
                if rail_v(n) is not None or any(ty in DRIVE for *_, ty in nets.get(n, [])) or \
                        any(r.startswith(('J', 'P')) and not r.startswith('PS') for r, *_ in nets.get(n, [])):
                    return True
                for ref, o in links[n]:
                    if ref.startswith('R') and o not in seen:
                        seen.add(o)
                        nxt.append(o)
            front = nxt
        return False

    floating, contention = [], []
    for net, nodes in nets.items():
        types = [ty for _, _, _, ty in nodes]
        ins = [(r, p, fn) for r, p, fn, ty in nodes if ty == 'input']
        if ins and (net.startswith('unconnected-') or not defined(net)):
            floating += ['%s.%s(%s) on %s' % (r, p, fn, net) for r, p, fn in ins]
        pp = {r for r, _, _, ty in nodes if ty in ('output', 'power_out')}
        if len(pp) > 1:
            contention.append('%s: %s' % (net, ', '.join(sorted(pp))))
        if any(ty == 'open_collector' for ty in types):
            pulls = reaches_rail(net)
            pulls = {(r, x) for r, x in pulls if rail_v(r) and rail_v(r) > 0}
            od = [(r, p, fn) for r, p, fn, ty in nodes if ty == 'open_collector']
            if not pulls:
                R.fail(net, 'open-drain %s has no pull-up' % ', '.join('%s.%s' % (r, p) for r, p, _ in od))
            else:
                rails = sorted({r for r, _ in pulls})
                R.ok(net, 'open-drain %s pulled up to %s via %s' % (
                    ', '.join('%s.%s' % (r, p) for r, p, _ in od), '/'.join(rails),
                    ', '.join(sorted(x for _, x in pulls))))
    (R.fail if floating else R.ok)('inputs', ('floating: ' + '; '.join(floating)) if floating else
                                   '%d input pins: each reaches a driver, a rail or a connector (through resistors at most)' %
                                   sum(1 for ns in nets.values() for *_, ty in ns if ty == 'input'))
    (R.fail if contention else R.ok)('outputs', ('two drivers: ' + '; '.join(contention)) if contention else
                                     'no net has two push-pull outputs')

    # ---- 3. decoupling ---------------------------------------------------------------------
    def pad_xy(ref, pin):
        f = fps.get(ref)
        if not f:
            return None
        for pad in f['pads']:
            if pad['num'] == pin:
                return pad['ax'], pad['ay']
        return None

    caps_on = defaultdict(list)                  # net -> [(ref, pin on that net)] for caps to GND
    for ref, ps in pins_of.items():
        if ref.startswith('C') and len(ps) == 2:
            (p1, (n1, _, _)), (p2, (n2, _, _)) = list(ps.items())
            if n2 == 'GND':
                caps_on[n1].append((ref, p1))
            elif n1 == 'GND':
                caps_on[n2].append((ref, p2))

    def cap_value(ref):
        return L.parse_value(dp.get(ref, {}).get('value') or comps.get(ref, {}).get('value'))

    if not board_ok:
        R.warn('decoupling', 'skipped: the board is out of sync with the netlist (see BOARD), '
               'so cap distances would be wrong')
    for ref in sorted(pins_of) if board_ok else []:
        if not ref.startswith('U'):
            continue
        val = part_value(ref)
        if any(re.search(pat, val, re.I) for pat in NO_DECAP):
            continue
        for pin, (net, fn, ty) in sorted(pins_of[ref].items()):
            n = L.norm_pin(fn)
            if ty not in ('power_in', 'power_out') or n == 'GND' or rail_v(net) is None:
                continue
            here = pad_xy(ref, pin)
            cands = []
            for cref, cpin in caps_on.get(net, []):
                xy = pad_xy(cref, cpin)
                if here and xy:
                    cands.append((math.hypot(here[0] - xy[0], here[1] - xy[1]), cref))
            if not cands:
                if ty == 'power_in':
                    R.fail(ref, '%s pin %s (%s) on %s: no capacitor to GND on that net' % (val.split()[0], pin, fn, net))
                continue
            d, cref = min(cands)
            need = next((c for pat, pn, c, _ in BULK if re.search(pat, val, re.I) and pn == n), None)
            near = [c for dd, c in cands if dd <= DECAP_MM]
            msg = '%s pin %s (%s): nearest cap %s %s at %.1f mm' % (
                val.split()[0], pin, fn, cref, comps.get(cref, {}).get('value'), d)
            if need:
                big = [c for dd, c in cands if dd <= DECAP_MM * 2 and (cap_value(c) or 0) >= need * 0.99]
                msg += '; needs >= %s within %.0f mm: %s' % (fmt_c(need), DECAP_MM * 2, ', '.join(big) or 'none')
                if not big:
                    R.fail(ref, msg)
                    continue
            if d <= DECAP_MM:
                R.ok(ref, msg)
            elif ty == 'power_in':
                R.warn(ref, msg + ' (> %.1f mm)' % DECAP_MM)

    # ---- 4. ratings --------------------------------------------------------------------
    for ref in sorted(pins_of, key=lambda r: (r[0], int(re.sub(r'\D', '', r) or 0))):
        if not ref.startswith('C') or len(pins_of[ref]) != 2:
            continue
        ns = [n for n, _, _ in pins_of[ref].values()]
        v = max(net_vmax(n) for n in ns)
        info = info_of(ref)
        rating = L.parse_value((info.get('params') or {}).get('Voltage Rating'))
        if rating is None:
            R.warn(ref, 'voltage rating unknown (no LCSC number / parameter); sees up to %.1f V' % v)
        elif rating < 1.5 * v:
            R.fail(ref, '%s rated %.3g V, sees up to %.2f V (needs >= %.1f V)' % (
                comps[ref]['value'], rating, v, 1.5 * v))
        else:
            note = ''
            c = cap_value(ref) or 0
            if c >= 4.7e-6 and v >= 3:
                note = ' (class II MLCC: expect ~40-70 %% of %s at %.1f V DC bias)' % (comps[ref]['value'], v)
            R.ok(ref, '%s rated %.3g V >= 1.5 x %.2f V%s' % (comps[ref]['value'], rating, v, note))

    leds = [r for r in pins_of if r.startswith('D') and 'LED' in (dp.get(r, {}).get('lib') or comps[r]['lib'])]
    led_of_net = {}
    for d in leds:
        for pin, (net, fn, ty) in pins_of[d].items():
            led_of_net.setdefault(net, []).append((d, pin))

    def led_vf(d):
        info = info_of(d)
        prm = info.get('params') or {}
        vf = None
        for k, s in prm.items():
            if k and 'Forward Voltage' in k and s:
                nums = [float(x) for x in re.findall(r'[\d.]+(?=\s*V)', s)]
                if nums:
                    vf = (min(nums), max(nums)) if len(nums) > 1 else (nums[0] * 0.9, nums[0] * 1.25)
        colour = ' '.join([dp.get(d, {}).get('value', ''), prm.get('Emitted Color') or '',
                           prm.get('Illumination Color') or '', info.get('productNameEn') or '']).lower()
        cmax = None
        for k, s in prm.items():
            if k and re.search(r'forward current|current - test|if\b', k, re.I) and s:
                cmax = L.parse_value(re.sub(r'[^\d.mµuA]', '', s).replace('A', ''))
        if vf is None:
            for c, rng in LED_VF.items():
                if c in colour.replace(' ', ''):
                    vf = rng
                    break
        return vf or (1.8, 3.4), cmax or 0.02, colour

    worst = (0.0, None, None)
    for ref in sorted(pins_of, key=lambda r: (r[0], int(re.sub(r'\D', '', r) or 0))):
        if not ref.startswith('R') or len(pins_of[ref]) != 2:
            continue
        (n1, _, _), (n2, _, _) = list(pins_of[ref].values())
        rv = L.parse_value(comps[ref]['value'])
        if not rv:
            continue
        hi, lo = (n1, n2) if net_vmax(n1) >= net_vmax(n2) else (n2, n1)
        vacross = net_vmax(hi) - (rail_v(lo) if rail_v(lo) is not None else 0.0)
        # in series with an LED: subtract its minimum forward voltage
        for d, _ in led_of_net.get(lo, []) + led_of_net.get(hi, []):
            vacross = max(0.0, vacross - led_vf(d)[0][0])
            break
        p = vacross ** 2 / rv
        info = info_of(ref)
        rating = L.parse_value((info.get('params') or {}).get('Power(Watts)') or
                               (info.get('params') or {}).get('Power'))
        if rating is None:
            size = re.search(r'(0201|0402|0603|0805|1206)', comps[ref]['footprint'])
            rating = R_POWER.get(size.group(1)) if size else None
        if rating and p / rating > worst[0]:
            worst = (p / rating, ref, '%s %s: %.1f of %.0f mW' % (ref, comps[ref]['value'], p * 1e3, rating * 1e3))
        if rating is None:
            R.warn(ref, 'power rating unknown; dissipates up to %.1f mW' % (p * 1e3))
        elif p > rating:
            R.fail(ref, '%s dissipates up to %.1f mW, rated %.1f mW' % (comps[ref]['value'], p * 1e3, rating * 1e3))
        elif p > 0.5 * rating:
            R.warn(ref, '%s dissipates up to %.1f mW of %.1f mW (> 50 %%)' % (comps[ref]['value'], p * 1e3, rating * 1e3))
    R.ok('resistors', 'worst-case dissipation, highest share of rating: %s' % (worst[2] or 'n/a'))

    # LED currents
    for d in sorted(leds, key=lambda r: int(re.sub(r'\D', '', r))):
        ps = pins_of[d]
        a = next((net for pin, (net, fn, ty) in ps.items() if L.norm_pin(fn) in ('A', 'ANODE') or pin == '2'), None)
        k = next((net for pin, (net, fn, ty) in ps.items() if L.norm_pin(fn) in ('K', 'CATHODE') or pin == '1'), None)
        (vfmin, vfmax), imax, colour = led_vf(d)
        # the series resistor and the two ends
        series = None
        for end, other in ((a, 'a'), (k, 'k')):
            if rail_v(end) is not None:
                continue
            rs = [(ref, o) for ref, o in links[end] if ref.startswith('R')]
            if len(rs) == 1 and len(nets.get(end, [])) == 2:     # net = LED pin + resistor pin
                series = (rs[0][0], rs[0][1], other)
        if not series:
            R.warn(d, 'no series resistor found')
            continue
        rref, far, side = series
        rv = L.parse_value(comps[rref]['value'])
        tol = 0.01
        def ends(net):
            v = rail_v(net)
            if v is not None:
                return (v * 0.95 if v else 0.0, v)
            drv = [(r, p, fn, ty) for r, p, fn, ty in nets.get(net, []) if r != rref and r != d]
            if any(ty == 'open_collector' for *_, ty in drv):
                return (0.0, 0.25)           # LVC open-drain VOL at a few mA
            if any(ty in ('output', 'tri_state') for *_, ty in drv):
                return (3.1, 3.4)            # 74HC/LVC VOH at 3.3 V, a few mA
            return (0.0, 0.0)
        if side == 'a':
            vs, vk = ends(far), ends(k)
        else:
            vs, vk = ends(a), ends(far)
        i_min = max(0.0, (vs[0] - vfmax - vk[1]) / (rv * (1 + tol)))
        i_max = max(0.0, (vs[1] - vfmin - vk[0]) / (rv * (1 - tol)))
        msg = '%s (%s): %.2f-%.2f mA with %s, Vf %.1f-%.1f V' % (
            dp.get(d, {}).get('value', ''), colour.split()[0] if colour else '', i_min * 1e3, i_max * 1e3,
            comps[rref]['value'], vfmin, vfmax)
        drv_out = any(ty in ('output', 'tri_state', 'open_collector') for net in (a, k, far)
                      for *_, ty in nets.get(net, []))
        if i_max > imax:
            R.fail(d, msg + ' > rated %.0f mA' % (imax * 1e3))
        elif i_min < 0.3e-3:
            R.fail(d, msg + ' (min < 0.3 mA: may not light)')
        elif drv_out and i_max > DRIVER_I_MAX:
            R.warn(d, msg + ' (> %.0f mA from a logic output)' % (DRIVER_I_MAX * 1e3))
        elif i_min < 0.8e-3:
            R.warn(d, msg + ' (dim at min: < 0.8 mA)')
        else:
            R.ok(d, msg)

    # ---- 5. enables -------------------------------------------------------------------------
    text = L.datasheet_text('tps2065c', ['https://www.ti.com/lit/ds/symlink/tps2065c.pdf'])
    def en_polarity(dev):
        # SLVSAU6 device table rows read e.g. "0.5 Y High TPS2051C"
        for line in (text or '').splitlines():
            if re.search(re.escape(dev) + r'(?![-\w])', line) and re.search(r'\b(High|Low)\b', line):
                return re.search(r'\b(High|Low)\b', line).group(1)
        return None
    for ref in sorted(pins_of):
        m = re.search(r'TPS20\d\dC', part_value(ref))
        if not m:
            continue
        pol = en_polarity(m.group(0))
        en = next(((pin, net) for pin, (net, fn, ty) in pins_of[ref].items() if 'EN' in L.norm_pin(fn)), None)
        if not en:
            R.fail(ref, 'no EN pin found')
            continue
        drv = [(r, p, fn) for r, p, fn, ty in nets[en[1]] if ty in ('output', 'tri_state')]
        active_low_net = bool(re.search(r'(_N|_B|#)$', en[1]))
        drv_low = any(L.norm_pin(fn).startswith('/') for _, _, fn in drv)
        if pol is None:
            R.warn(ref, 'EN polarity: not found in the datasheet text; EN on %s' % en[1])
        elif (pol == 'High') == (not active_low_net and not drv_low):
            R.ok(ref, 'EN active %s (datasheet device table) on %s, driven by %s' % (
                pol.lower(), en[1], ', '.join('%s.%s %s' % x for x in drv) or 'nothing'))
        else:
            R.fail(ref, 'EN active %s per datasheet, but %s looks active-%s' % (
                pol.lower(), en[1], 'low' if pol == 'High' else 'high'))

    # ---- 6. USB ----------------------------------------------------------------------------
    for ref, ps in sorted(pins_of.items()):
        if not ref.startswith('J'):
            continue
        cc = {L.norm_pin(fn): net for pin, (net, fn, ty) in ps.items() if re.match(r'^CC\d$', fn or '')}
        if not cc:
            continue
        if cc.get('CC1') == cc.get('CC2'):
            R.fail(ref, 'CC1 and CC2 are the same net (%s): needs one Rd per pin' % cc.get('CC1'))
            continue
        for name, net in sorted(cc.items()):
            others = [(r, p, fn, ty) for r, p, fn, ty in nets[net] if r != ref]
            if any(r.startswith('U') for r, *_ in others):
                R.info(ref, '%s goes to %s (a CC controller presents Rd)' % (
                    name, ', '.join(r for r, *_ in others if r.startswith('U'))))
                continue
            rd = [r for r, o in links[net] if r.startswith('R') and o == 'GND']
            vals = [L.parse_value(comps[r]['value']) for r in rd]
            if len(rd) == 1 and vals[0] and 5.1e3 * 0.9 <= vals[0] <= 5.1e3 * 1.1:
                R.ok(ref, '%s: Rd %s = %s to GND (USB-C sink)' % (name, rd[0], comps[rd[0]]['value']))
            else:
                R.fail(ref, '%s: needs exactly one 5.1 k to GND, found %s' % (
                    name, ', '.join('%s %s' % (r, comps[r]['value']) for r in rd) or 'none'))
    # D+/D- polarity on every pin
    swaps = []
    for net, nodes in nets.items():
        m = re.search(r'_(DP|DN)$', net)
        if not m:
            continue
        want = '+' if m.group(1) == 'DP' else '-'
        for r, p, fn, ty in nodes:
            f = (fn or '').upper()
            if re.search(r'D\+|DP\b|D_P|DA\+|DB\+', f):
                got = '+'
            elif re.search(r'D-|DM\b|DN\b|D_N|DA-|DB-', f):
                got = '-'
            else:
                continue
            if got != want:
                swaps.append('%s.%s(%s) on %s' % (r, p, fn, net))
    (R.fail if swaps else R.ok)('D+/D-', ('polarity swapped: ' + '; '.join(swaps)) if swaps else
                                'every D+ pin on a _DP net and every D- pin on a _DN net')
    # routed as pairs
    pl = os.path.join(L.ROOT, 'out', 'pair_lengths.csv')
    rows, e2e = L.read_pair_lengths(pl)
    usb_pairs = sorted({re.sub(r'_(DP|DN)$', '', n) for n in nets if re.search(r'_(DP|DN)$', n)})
    tracked = defaultdict(float)
    for t in tracks:
        tracked[t['net']] += math.hypot(t['x1'] - t['x0'], t['y1'] - t['y0'])
    if rows and os.path.getmtime(pl) < os.path.getmtime(L.PCB) - 1:
        R.warn('pair_lengths', 'out/pair_lengths.csv is older than the board: rerun the pair report')
    if not board_ok:
        R.warn('USB pairs', 'routing check skipped: the board is out of sync with the netlist')
        usb_pairs = []
    for base in usb_pairs:
        lp, ln = tracked.get(base + '_DP', 0), tracked.get(base + '_DN', 0)
        row = rows.get(base)
        if not lp or not ln:
            R.fail(base, 'D+/D- not routed (%.1f / %.1f mm of track)' % (lp, ln))
        elif row:
            skew = float(row['skew mm'])
            (R.ok if skew <= 1.5 else R.warn)(base, 'pair %.1f/%.1f mm, skew %.2f mm (USB 2.0 HS budget ~ 7 mm)' % (
                float(row['P/D+ mm']), float(row['N/D- mm']), skew))
        else:
            R.warn(base, 'routed (%.1f/%.1f mm) but not in pair_lengths.csv (not pair-routed?)' % (lp, ln))
    # VBUS capacitance at the connector
    cs = [(r, cap_value(r) or 0) for r, _ in caps_on.get('VBUS', [])]
    tot = sum(c for _, c in cs)
    msg = 'VBUS: %.1f uF nominal on the connector side (%s); USB 2.0 7.2.4.1 allows 10 uF at attach' % (
        tot * 1e6, ', '.join('%s %s' % (r, comps[r]['value']) for r, _ in cs))
    (R.ok if tot <= 10.0e-6 else R.warn)('VBUS', msg + ('' if tot <= 10e-6 else
                                         ' (MLCC DC bias at 5 V roughly halves it, so it is likely OK in practice)'))
    R.finish()


BOARD_ONLY_OK = re.compile(r'^(LOGO|H|MH|FID|REF\*\*|G|CASE)\d*$')   # CASE1: case/kicad_case.py (no pads)


def board_sync(comps, pin_net, fps):
    """The board must match the schematic: same refs, footprints and pad nets.  A classic
    first-spin mistake is fabricating a board that was never updated from the schematic."""
    missing = sorted(set(comps) - set(fps), key=lambda r: (re.sub(r'\d+', '', r), int(re.sub(r'\D', '', r) or 0)))
    extra = sorted(r for r in set(fps) - set(comps)
                   if not (BOARD_ONLY_OK.match(r) and not any(p.get('net') for p in fps[r]['pads'])))
    fp_diff, net_diff = [], []
    for ref in sorted(set(comps) & set(fps)):
        want = comps[ref].get('footprint') or ''
        if want and want.split(':')[-1] != fps[ref]['fp'].split(':')[-1]:
            fp_diff.append('%s %s -> board %s' % (ref, want.split(':')[-1], fps[ref]['fp'].split(':')[-1]))
        for pad in fps[ref]['pads']:
            if not pad['num']:
                continue
            n = pin_net.get((ref, pad['num']))
            if (pad.get('net') or None) != (n or None) and not (n or '').startswith('unconnected-'):
                net_diff.append('%s.%s board %s / schematic %s' % (ref, pad['num'], pad.get('net'), n))
    bad = []
    if missing:
        bad.append('%d in the schematic but not on the board (%s)' % (len(missing), ', '.join(missing[:8]) +
                                                                      (' ...' if len(missing) > 8 else '')))
    if extra:
        bad.append('%d on the board but not in the schematic (%s)' % (len(extra), ', '.join(extra[:8]) +
                                                                      (' ...' if len(extra) > 8 else '')))
    if fp_diff:
        bad.append('%d footprints differ (%s)' % (len(fp_diff), '; '.join(fp_diff[:3]) +
                                                  (' ...' if len(fp_diff) > 3 else '')))
    if net_diff:
        bad.append('%d pad nets differ (%s)' % (len(net_diff), '; '.join(net_diff[:3]) +
                                                (' ...' if len(net_diff) > 3 else '')))
    if bad:
        R.fail('BOARD', 'board out of sync with the schematic: ' + '; '.join(bad))
        return False
    R.ok('BOARD', 'board matches the schematic: %d parts, every footprint and pad net' % len(comps))
    return True


def fmt_c(c):
    return '%g uF' % (c * 1e6) if c >= 1e-6 else '%g nF' % (c * 1e9)


if __name__ == '__main__':
    main()
