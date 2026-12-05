"""Assembly order files from the KiCad exports: out/usb_switch-cpl.csv (placements) and
out/usb_switch-bom-expanded.csv (one row per part, with its LCSC number).  Run by export_fab.sh."""
import csv
import os
import re

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'out')


def refs(s):
    for item in s.split(','):
        m = re.match(r'([A-Z]+)(\d+)(?:-[A-Z]*(\d+))?$', item.strip())
        for n in range(int(m.group(2)), int(m.group(3) or m.group(2)) + 1):
            yield m.group(1) + str(n)


def read(name):
    return list(csv.DictReader(open(os.path.join(OUT, name), newline='')))


def write(name, rows):
    with open(os.path.join(OUT, name), 'w', newline='') as f:
        csv.writer(f, lineterminator='\n').writerows(rows)


lcsc = {r: row['LCSC'] for row in read('usb_switch_bom.csv') for r in refs(row['Reference'])}
pos = sorted(read('usb_switch-pos.csv'), key=lambda p: (re.sub(r'\d', '', p['Ref']), int(re.sub(r'\D', '', p['Ref']))))
write('usb_switch-cpl.csv', [['Designator', 'Mid X', 'Mid Y', 'Rotation', 'Layer']]
      + [[p['Ref'], p['PosX'], p['PosY'], p['Rot'], p['Side'].capitalize()] for p in pos])
write('usb_switch-bom-expanded.csv', [['Designator', 'Value', 'Footprint', 'LCSC Part #']]
      + [[p['Ref'], p['Val'], p['Package'], lcsc.get(p['Ref'], '')] for p in pos])
missing = [p['Ref'] for p in pos if not lcsc.get(p['Ref'])]
print('order files: %d parts%s' % (len(pos), ', no LCSC number: ' + ' '.join(missing) if missing else ''))
