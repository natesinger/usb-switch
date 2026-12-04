#!/usr/bin/env python3
"""Functional check of design.py, evaluated from its netlist (pin -> net), not from a copy of it.

1. Select logic, every register code (0-7) x every set of held keys (2^6): at most one
   PORTn_EN is ever high; with no key held, codes 1-5 select exactly that port and everything
   else selects nothing; with any key held nothing is selected.
2. Data paths in each of those states: with a port selected, USB 2.0 D+/D- (the right way
   round) and VBUS reach that port and no other; with none selected, the upstream D+/D- reach
   no Type-A pin, no port reaches the upstream lines, every VBUS switch is off and NO_PORT
   opens the root switch.
   Key LEDs, through the 74LVC06 open-drain stage: with no key held exactly the matching one of
   P1..P5 / OFF is lit (none for the unused codes 6, 7); none while a key is held.  Each LED
   runs from VBUS through its resistor into a 74LVC06 output whose input is that key's
   PORTn_EN / OFF line; its current is in the 1.5-3.5 mA window.  The FAULT LED sits on all
   five switches' fault pins.
3. Fault check: the mux tree can't join two ports even if the SEL lines were driven to any of
   their combinations (a 2:1 mux only ever connects one input).
4. Sequences: power-up from any register contents (with or without a key held) -> OFF; each key
   from every code -> its port (OFF -> none), nothing while held; keys pressed together -> the
   highest priority (OFF > P1 > ... > P5); a key pressed while another is held is ignored;
   pressing the selected port's key again disconnects and reconnects it.
"""
import itertools
import os
import sys
sys.path.insert(0, os.path.dirname(__file__))
import design

RAILS = {'GND', '+3V3', 'VBUS'}
by_lib = lambda lib: [p for p in design.parts if p['lib'] == lib]
by_tag = {p['tag']: p for p in design.parts if p.get('tag')}


def one(lib):
    (p,) = by_lib(lib)
    return p['pins']


SCH, ENC, REG = one('74xx:74HC14'), one('74xx:74LS148'), one('74xx:74LS175')
DEC, INV = one('74xx:74HC238'), one('74xGxx:74LVC2G14')
SUP = one('Power_Supervisor:LM809')                         # reset supervisor: 1 GND, 2 RST#, 3 VCC
OR2, NOR3, DRV = one('74xGxx:74LVC2G32'), one('74xGxx:74LVC1G27'), one('74xx:74LS06')
SCH_GATES = (('1', '2'), ('3', '4'), ('5', '6'), ('9', '8'), ('11', '10'), ('13', '12'))
ENC_I = ('10', '11', '12', '13', '1', '2', '3', '4')        # 74HC148 I0..I7 (active low)
REG_DQ = (('4', '2'), ('5', '7'), ('12', '10'), ('13', '15'))   # 74HC175 D0..D3 -> Q0..Q3
DEC_Y = {'15': 0, '14': 1, '13': 2, '12': 3, '11': 4, '10': 5, '9': 6, '7': 7}


def lvl(v, net):
    return 1 if net == '+3V3' else 0 if net in ('GND', None) else v.get(net, 0)


def _keys():
    """{key name: debounced node}: switch from +3V3 to KEY_x, a resistor on to the RC node,
    which has a capacitor and a resistor to GND."""
    out = {}
    for t, p in by_tag.items():
        if not t.startswith('SW_'):
            continue
        assert p['pins']['1'] == '+3V3', t
        key = p['pins']['2']
        (r,) = [r['pins'] for r in by_lib('Device:R') if key in r['pins'].values()]
        node = r['1'] if r['2'] == key else r['2']
        assert any(set(c['pins'].values()) == {node, 'GND'} for c in by_lib('Device:C')), t
        assert any(set(q['pins'].values()) == {node, 'GND'} for q in by_lib('Device:R')), t
        out[t[3:]] = node
    return out


KRC = _keys()
KEYS = ['P1', 'P2', 'P3', 'P4', 'P5', 'OFF']
assert sorted(KRC) == sorted(KEYS), KRC
WANT = {'OFF': 0, 'P1': 1, 'P2': 2, 'P3': 3, 'P4': 4, 'P5': 5}
# KEY_N reaches the clock gate through an RC (a delay only).  The supervisor watches +3V3 and
# holds POR_N low until +3V3 is above its threshold (and its timeout has run).
(_rd,) = [r['pins'] for r in by_lib('Device:R') if INV['1'] in r['pins'].values()]
DLY_SRC = _rd['1'] if _rd['2'] == INV['1'] else _rd['2']
assert DLY_SRC == ENC['14'], 'clock delay is not fed from the encoder GS output'
assert SUP['1'] == 'GND' and SUP['3'] == '+3V3', 'supervisor supply'
assert REG['9'] == INV['6'] and REG['1'] == SUP['2'], 'register clock/clear wiring'


def logic(q, keys=(), por=False):
    """Logic levels of every select net: register holding q, `keys` held (debounced), the
    supervisor holding reset (+3V3 still coming up) or not."""
    v = {}
    for i, (_, qp) in enumerate(REG_DQ):
        if REG[qp]:
            v[REG[qp]] = (q >> i) & 1
    for k, node in KRC.items():
        v[node] = int(k in keys)
    v[SUP['2']] = 0 if por else 1                # push-pull RESET#: low while held
    for _ in range(8):                         # settle
        for a, y in SCH_GATES:
            if SCH[y]:
                v[SCH[y]] = 1 - lvl(v, SCH[a])
        low = [n for n, pin in enumerate(ENC_I) if not lvl(v, ENC[pin])]
        if lvl(v, ENC['5']):                   # EI high: disabled
            a, gs = 7, 1
        elif low:
            a, gs = 7 - max(low), 0            # active-low binary of the highest input
        else:
            a, gs = 7, 1
        for bit, pin in enumerate(('9', '7', '6')):
            v[ENC[pin]] = (a >> bit) & 1
        v[ENC['14']] = gs
        v[INV['1']] = lvl(v, DLY_SRC)          # steady state of the delay RC
        v[INV['6']] = 1 - lvl(v, INV['1'])
        if INV['4']:
            v[INV['4']] = 1 - lvl(v, INV['3'])
        en = (not lvl(v, DEC['4'])) and (not lvl(v, DEC['5'])) and lvl(v, DEC['6'])
        a = lvl(v, DEC['1']) | lvl(v, DEC['2']) << 1 | lvl(v, DEC['3']) << 2
        for pin, k in DEC_Y.items():
            if DEC[pin]:
                v[DEC[pin]] = int(bool(en) and a == k)
        v[OR2['7']] = lvl(v, OR2['1']) | lvl(v, OR2['2'])
        v[OR2['3']] = lvl(v, OR2['5']) | lvl(v, OR2['6'])
        v[NOR3['4']] = 1 - (lvl(v, NOR3['1']) | lvl(v, NOR3['3']) | lvl(v, NOR3['6']))
        for a, y in SCH_GATES:                 # 74LVC06: input high -> output sinks (0), else off
            v[DRV[y]] = 0 if lvl(v, DRV[a]) else 'Z'
    return v


def step(q, old, new, por=False):
    """Keys go from `old` to `new` (held sets).  74HC175: async clear while MR is low, else loads
    D on a rising clock.  The clock rises ~0.1 ms after the encoder has settled on `new`."""
    v0, v1 = logic(q, old, por), logic(q, new, por)
    if not lvl(v1, REG['1']):
        q = 0
    elif not lvl(v0, REG['9']) and lvl(v1, REG['9']):
        q = sum(lvl(v1, REG[d]) << i for i, (d, _) in enumerate(REG_DQ))
    return q, logic(q, new, por)


def selected(v):
    return [n for n in range(1, 6) if v.get('PORT%d_EN' % n)]


VF = {'White': 2.9, 'Blue': 3.0, 'Red': 2.0, 'Yellow': 2.0}     # typical Vf at ~2 mA
OHMS = {'560': 560, '1k': 1000}


def _led_drive():
    """{LED anode net: (74LVC06 output net it sinks into, mA)} for the key LEDs: anode through
    its resistor to VBUS, cathode on a 74LVC06 output."""
    out = {}
    assert DRV['14'] == '+3V3' and DRV['7'] == 'GND', '74LVC06 supply'
    outs = {DRV[y] for _, y in SCH_GATES}
    for d in by_lib('Device:LED'):
        a, k = d['pins']['2'], d['pins']['1']
        if k not in outs:
            continue
        (r,) = [r for r in by_lib('Device:R') if a in r['pins'].values()]
        rp = r['pins']
        assert (rp['1'] if rp['2'] == a else rp['2']) == 'VBUS', 'key LED %s not fed from VBUS' % a
        ma = (5.0 - VF[d['value']] - 0.1) / OHMS[r['value']] * 1000
        out[a] = (k, ma)
    return out


LED_DRIVE = _led_drive()


def lit(v):
    return sorted(a for a, (k, _) in LED_DRIVE.items() if v.get(k) == 0)


def want_led(port):
    return ['LED_P%d' % port] if port else ['LED_OFF']


# ---- data paths
def graph(v):
    edges = {}

    def link(a, b):
        if a in RAILS or b in RAILS or a is None or b is None:
            return
        edges.setdefault(a, set()).add(b)
        edges.setdefault(b, set()).add(a)
    for p in by_lib('usb_switch:TMUXHS221'):
        pn = p['pins']
        if lvl(v, pn['8']):                    # OEn high: both channels open
            continue
        s = lvl(v, pn['10'])
        for a, b, c in (('1', '5', '7'), ('2', '4', '6')):
            link(pn[a], pn[c] if s else pn[b])
    return edges


def reach(edges, start):
    seen, todo = {start}, [start]
    while todo:
        for n in edges.get(todo.pop(), ()):
            if n not in seen:
                seen.add(n); todo.append(n)
    return seen


PORT_NETS = lambda r: sorted(n for n in r if n[:1] == 'P' and n[1:2].isdigit())
UPSTREAM = ['USBC_DP', 'USBC_DN']


def vbus_on(v):
    return [p['pins']['1'] for p in by_lib('Power_Management:TPS2051CDBV') if lvl(v, p['pins']['4'])]


def check_state(v):
    """None if the state is consistent, else a reason."""
    sel = selected(v)
    e = graph(v)
    if len(sel) > 1:
        return 'two ports selected %s' % sel
    if not sel:
        reached = {n: PORT_NETS(reach(e, n)) for n in UPSTREAM}
        reached = {n: r for n, r in reached.items() if r}
        back = ['P%d_%s' % (k, s) for k in range(1, 6) for s in ('DP', 'DN')
                if set(UPSTREAM) & reach(e, 'P%d_%s' % (k, s))]
        if reached or back or vbus_on(v) or not lvl(v, 'NO_PORT'):
            return 'not fully off: reach %s back %s vbus %s NO_PORT %s' % (
                reached, back, vbus_on(v), lvl(v, 'NO_PORT'))
        return None
    port = sel[0]
    dp, dn = PORT_NETS(reach(e, 'USBC_DP')), PORT_NETS(reach(e, 'USBC_DN'))
    usb2 = (dp, dn) == (['P%d_DP' % port], ['P%d_DN' % port])     # never inverted
    if usb2 and vbus_on(v) == ['P%d_VBUS' % port] and not lvl(v, 'NO_PORT'):
        return None
    return 'P%d broken: usb2 %s/%s vbus %s' % (port, dp, dn, vbus_on(v))


errors = 0


def fail(msg):
    global errors
    errors += 1
    print('  BAD', msg)


# 1 + 2: every logic state
print('states: 8 codes x 64 held-key sets')
for code, n in itertools.product(range(8), range(64)):
    keys = [k for i, k in enumerate(KEYS) if n >> i & 1]
    v = logic(code, keys)
    want = [code] if 1 <= code <= 5 and not keys else []
    if selected(v) != want:
        fail('code %d keys %s selects %s, want %s' % (code, keys, selected(v), want))
    leds = [] if keys or code > 5 else want_led(code)
    if lit(v) != leds:
        fail('code %d keys %s: LEDs %s, want %s' % (code, keys, lit(v), leds))
    r = check_state(v)
    if r:
        fail('code %d keys %s: %s' % (code, keys, r))
for code in range(1, 6):
    v = logic(code)
    e = graph(v)
    print('  P%d: usb2 %s  vbus %s  LED %s' % (
        code, PORT_NETS(reach(e, 'USBC_DP')) + PORT_NETS(reach(e, 'USBC_DN')), vbus_on(v), lit(v)))

if sorted(LED_DRIVE) != sorted(want_led(c)[0] for c in range(6)):
    fail('key LEDs on the 74LVC06: %s' % sorted(LED_DRIVE))
for a, (k, ma) in sorted(LED_DRIVE.items()):
    if not 1.5 <= ma <= 3.5:
        fail('%s current %.1f mA' % (a, ma))
print('key LEDs (VBUS -> R -> LED -> 74LVC06): %s; one lit for each code 0-5 with no key held' % ', '.join(
    '%s %.1f mA' % (a[4:], ma) for a, (k, ma) in sorted(LED_DRIVE.items())))
flt = {p['pins']['3'] for p in by_lib('Power_Management:TPS2051CDBV')}
(fl,) = [d['pins'] for d in by_lib('Device:LED') if d['pins']['1'] in flt]
if len(flt) != 1 or not any(set(r['pins'].values()) == {fl['2'], '+3V3'} for r in by_lib('Device:R')):
    fail('FAULT LED wiring: fault nets %s' % flt)
print('fault LED: +3V3 -> R -> LED -> %s (all five TPS2051C FLT pins)' % flt.pop())

# 3: mux tree under arbitrary SEL faults
sels = sorted({p['pins']['10'] for p in by_lib('usb_switch:TMUXHS221')})
worst = 0
for bits in itertools.product((0, 1), repeat=len(sels)):
    v = dict(zip(sels, bits), NO_PORT=0)
    e = graph(v)
    for n in UPSTREAM:
        ports = {m[:2] for m in reach(e, n) if m[:1] == 'P' and m[1:2].isdigit()}
        worst = max(worst, len(ports))
        if len(ports) > 1:
            fail('SEL fault %s joins %s to %s' % (dict(zip(sels, bits)), n, sorted(ports)))
print('fault check: %d SEL lines, %d combinations, most ports one upstream line reaches: %d' % (
    len(sels), 2 ** len(sels), worst))

# 4: sequences
print('sequences')
for start in range(16):                        # power-up from any register contents
    q, v = step(start, (), (), por=True)
    q, v = step(q, (), ())
    if selected(v) or lit(v) != ['LED_OFF']:
        fail('power-up from %d -> %s %s' % (start, selected(v), lit(v)))
    for k in KEYS:                             # ... with a key held through power-up
        q, v = step(start, (), [k], por=True)
        q, v = step(q, [k], [k])
        q, v = step(q, [k], ())
        if selected(v):
            fail('power-up holding %s from %d -> %s' % (k, start, selected(v)))
print('  power-up from any register contents, any key held or not -> OFF')
for start in range(8):
    for k in KEYS:
        q, held = step(start, (), [k])
        q, after = step(q, [k], ())
        if selected(held) or lit(held) or not lvl(held, 'NO_PORT') or vbus_on(held):
            fail('%s held from %d: ports %s LEDs %s' % (k, start, selected(held), lit(held)))
        w = WANT[k]
        if selected(after) != ([w] if w else []) or lit(after) != want_led(w):
            fail('%s from code %d -> %s %s' % (k, start, selected(after), lit(after)))
print('  each key from every code -> its port (OFF -> none); nothing while held')
for n in range(1, 64):
    keys = [k for i, k in enumerate(KEYS) if n >> i & 1]
    q, held = step(3, (), keys)                # all pressed together, then all released
    q, after = step(q, keys, ())
    w = 0 if 'OFF' in keys else min(WANT[k] for k in keys)
    if selected(after) != ([w] if w else []):
        fail('together %s -> %s, want %s' % (keys, selected(after), w))
print('  keys pressed together: OFF > P1 > P2 > P3 > P4 > P5 (all 63 combinations)')
for a, b in itertools.permutations(KEYS, 2):
    q, _ = step(0, (), [a])
    q, _ = step(q, [a], [a, b])                # b pressed while a held
    q, _ = step(q, [a, b], [b])                # a released first
    q, v = step(q, [b], ())
    if selected(v) != ([WANT[a]] if WANT[a] else []):
        fail('%s then %s while held -> %s' % (a, b, selected(v)))
print('  a key pressed while another is held is ignored')
for k in KEYS[:5]:
    q, v = step(0, (), [k])
    q, v = step(q, [k], ())
    q, held = step(q, (), [k])
    q, v = step(q, [k], ())
    if selected(held) or selected(v) != [WANT[k]]:
        fail('re-press %s: held %s after %s' % (k, selected(held), selected(v)))
print('  pressing the connected port\'s key again disconnects it while held, then reconnects')

print('errors:', errors)
sys.exit(1 if errors else 0)
