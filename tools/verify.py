#!/usr/bin/env python3
"""Compare the netlist KiCad exports from the schematic against design.py, pin by pin."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from sexp import parse, find, find_all
import design

net = parse(open(sys.argv[1]).read())[0]
got = {}          # (ref, pin) -> net name
for n in find_all(find(net, 'nets'), 'net'):
    name = find(n, 'name')[1].lstrip('/')
    for node in find_all(n, 'node'):
        got[(find(node, 'ref')[1], find(node, 'pin')[1])] = name
errors = 0
for p in design.parts:
    for pin, want in p['pins'].items():
        have = got.get((p['ref'], pin))
        if want is None:
            if have and not have.startswith('unconnected-'):
                print('NC expected', p['ref'], pin, 'got', have); errors += 1
        elif have != want:
            print('MISMATCH', p['ref'], pin, 'want', want, 'got', have); errors += 1
# every net must have >= 2 pins
by_net = {}
for (ref, pin), n in got.items():
    by_net.setdefault(n, []).append(ref + '.' + pin)
single = [n for n, v in by_net.items() if len(v) < 2 and not n.startswith('unconnected-')]
for n in single:
    print('SINGLE-PIN NET', n, by_net[n]); errors += 1
print('checked %d design pins, %d nets, %d errors' % (sum(len(p['pins']) for p in design.parts), len(by_net), errors))
sys.exit(1 if errors else 0)
