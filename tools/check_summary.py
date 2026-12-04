#!/usr/bin/env python3
"""Build out/checks/summary.md: one table over every check that tools/check_all.sh ran.

Inputs (all written by check_all.sh):
  out/checks/steps.tsv          name, exit code, log file of each step (ERC, verify, ...)
  out/checks/erc.rpt, drc.rpt   KiCad reports
  out/checks/check_*.json       the check_*.py reports (rows of status, item, message)
"""
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'out', 'checks')

STEP_TITLE = {
    'erc': 'Schematic ERC (kicad-cli)',
    'netlist': 'Netlist export (kicad-cli)',
    'verify': 'Netlist vs design.py, pin by pin (verify.py)',
    'simulate': 'Select logic, every state (simulate.py)',
    'drc': 'Board DRC (kicad-cli)',
    'check_parts': 'Parts: LCSC/JLC symbol + footprint, datasheet pin tables (check_parts.py)',
    'check_rules': 'Datasheet rules on netlist + board (check_rules.py)',
    'check_spice': 'SPICE: debounce, POR, clock, LEDs, USB LS/FS/HS (check_spice.py)',
    'check_power': 'Power budget and host safety (check_power.py)',
}
# check_spice / check_power rows are few and each is a headline number: list them all.
ALL_ROWS = ('check_spice', 'check_power')
ICON = {'PASS': 'PASS', 'WARN': 'WARN', 'FAIL': '**FAIL**', 'SKIP': 'SKIP', 'INFO': 'info'}


def cell(s, n=None):
    s = re.sub(r'\s+', ' ', str(s)).replace('|', '\\|').strip()
    return s if n is None or len(s) <= n else s[:n - 1] + '...'


def last_line(path, pat=None):
    if not path or not os.path.exists(path):
        return ''
    lines = [l.strip() for l in open(path, errors='replace')
             if l.strip() and not re.search(r'Fontconfig|stdpbase|^\s*Done\.?$', l)]
    if pat:
        hit = [l for l in lines if re.search(pat, l)]
        if hit:
            return hit[-1]
    return lines[-1] if lines else ''


def erc_result(code, log):
    rpt = os.path.join(OUT, 'erc.rpt')
    if not os.path.exists(rpt):
        return 'FAIL', 'no report (%s)' % last_line(log)
    t = open(rpt).read()
    m = re.findall(r'ERC messages:\s*(\d+)\s+Errors\s+(\d+)\s+Warnings\s+(\d+)', t)
    err = sum(int(e) for _, e, _ in m)
    war = sum(int(w) for _, _, w in m)
    return ('FAIL' if err else 'WARN' if war else 'PASS'), '%d errors, %d warnings' % (err, war)


def drc_result(code, log):
    rpt = os.path.join(OUT, 'drc.rpt')
    if not os.path.exists(rpt):
        return 'FAIL', 'no report (%s)' % last_line(log)
    t = open(rpt).read()
    n = {k: int(v) for v, k in re.findall(r'Found (\d+) (DRC violations|unconnected pads|Footprint errors)', t)}
    err = len(re.findall(r'; error', t))
    warn = len(re.findall(r'; warning', t))
    msg = '%d violations (%d errors, %d warnings), %d unconnected pads, %d footprint errors' % (
        n.get('DRC violations', 0), err, warn, n.get('unconnected pads', 0), n.get('Footprint errors', 0))
    bad = err or n.get('unconnected pads', 0) or n.get('Footprint errors', 0)
    return ('FAIL' if bad else 'WARN' if n.get('DRC violations') else 'PASS'), msg


def plain_result(code, log):
    if code is None:
        return 'SKIP', 'not run'
    return ('PASS' if code == 0 else 'FAIL'), last_line(log)


def main():
    steps = []
    tsv = os.path.join(OUT, 'steps.tsv')
    if os.path.exists(tsv):
        for line in open(tsv):
            parts = line.rstrip('\n').split('\t')
            if len(parts) >= 2:
                name, code = parts[0], parts[1]
                log = parts[2] if len(parts) > 2 else ''
                steps.append((name, None if code == 'skip' else int(code), log))
    rows = []              # (title, status, details)
    findings = []          # (tool, status, item, message) for FAIL/WARN
    totals = {'PASS': 0, 'WARN': 0, 'FAIL': 0}
    for name, code, log in steps:
        title = STEP_TITLE.get(name, name)
        js = os.path.join(OUT, name + '.json')
        if name == 'erc':
            st, msg = erc_result(code, log)
        elif name == 'drc':
            st, msg = drc_result(code, log)
        elif name.startswith('check_') and code is not None and os.path.exists(js) and \
                os.path.getmtime(js) >= os.path.getmtime(tsv) - 3600 * 24:
            rep = json.load(open(js))
            c = rep['counts']
            st = 'FAIL' if c['FAIL'] else 'WARN' if c['WARN'] else 'PASS'
            msg = '%d pass, %d warn, %d fail' % (c['PASS'], c['WARN'], c['FAIL'])
            if code not in (0, 1):
                st, msg = 'FAIL', 'crashed (exit %d): %s' % (code, last_line(log))
            rows.append((title, st, msg))
            totals[st] += 1
            for s, item, m in rep['rows']:
                if name in ALL_ROWS and s != 'INFO':
                    rows.append(('&nbsp;&nbsp;' + cell(item), s, cell(m)))
                if s in ('FAIL', 'WARN'):
                    findings.append((name, s, item, m))
            continue
        elif name == 'netlist' and code == 0:
            net = os.path.join(OUT, 'usb_switch.net')
            t = open(net).read() if os.path.exists(net) else ''
            st, msg = 'PASS', '%d components, %d nets exported to out/checks/usb_switch.net' % (
                len(re.findall(r'\(comp\s', t)), len(re.findall(r'\(net\s', t)))
        else:
            st, msg = plain_result(code, log)
        rows.append((title, st, cell(msg, 300)))
        if st in totals:
            totals[st] += 1
        if st in ('FAIL', 'WARN'):
            findings.append((name, st, title, msg))

    when = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    out = ['# Pre-fab checks: summary', '',
           'Generated %s by `tools/check_all.sh`. Steps: %d pass, %d warn, %d fail.' % (
               when, totals['PASS'], totals['WARN'], totals['FAIL']), '',
           '| Check | Result | Numbers / details |', '|---|---|---|']
    for title, st, msg in rows:
        out.append('| %s | %s | %s |' % (title, ICON.get(st, st), msg))
    eye = os.path.join(OUT, 'usb_hs_eye.png')
    if os.path.exists(eye):
        out += ['', 'USB 2.0 HS eye at the receiver, worst mux path: [usb_hs_eye.png](usb_hs_eye.png)']
    out += ['', '## Every FAIL and WARN', '']
    order = {'FAIL': 0, 'WARN': 1}
    for name, st, item, m in sorted(findings, key=lambda f: (order[f[1]], f[0])):
        out.append('- %s `%s` %s: %s' % (ICON[st], name, cell(item), cell(m)))
    if not findings:
        out.append('None.')
    out += ['', 'Full reports: `out/checks/check_*.json`, logs `out/checks/*.log`, SPICE decks and '
            'waveforms `out/checks/spice/`.', '']
    open(os.path.join(OUT, 'summary.md'), 'w').write('\n'.join(out))
    print('\n'.join(out[:6 + len(rows)]))
    sys.exit(1 if totals['FAIL'] else 0)


if __name__ == '__main__':
    main()
