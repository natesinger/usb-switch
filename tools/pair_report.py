"""Copper length of every differential-pair net on the board, P vs N, and vias per net.
Writes out/pair_lengths.csv and prints the worst intra-pair skew.  Lengths are per net, i.e.
one segment between two parts (connector -> ESD -> mux ...), which is how skew is budgeted.
The USB-C net's copper includes the short B6 / B7 branches that tie the two plug orientations
together, so its D+ / D- totals differ by design; the end-to-end paths that route_board.py
writes to out/pair_paths.json (each orientation measured on its own) are appended below.

    python tools/pair_report.py
"""
import collections
import csv
import fnmatch
import json
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(__file__))
from gen_pcb import PCB, OUT, run_main            # noqa: E402

PAIRS = ('*_P', '*_DP')
MM_PER_PS = 0.15          # ~6.7 ps/mm on outer-layer microstrip over 3313 prepreg


def main():
    b = pcbnew.LoadBoard(PCB)
    length, vias = collections.Counter(), collections.Counter()
    for t in b.GetTracks():
        n = t.GetNetname()
        if t.Type() == pcbnew.PCB_VIA_T:
            vias[n] += 1
        else:
            length[n] += pcbnew.ToMM(t.GetLength())
    rows = []
    for p in sorted(length):
        if not any(fnmatch.fnmatch(p, pat) for pat in PAIRS):
            continue
        n = p[:-1] + 'N' if p.endswith('_P') else p[:-2] + 'DN'
        if n not in length:
            continue
        rows.append((p[:-2] if p.endswith('_P') else p[:-3], length[p], length[n],
                     abs(length[p] - length[n]), vias[p], vias[n]))
    path = os.path.join(OUT, 'out', 'pair_lengths.csv')
    with open(path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['pair', 'P/D+ mm', 'N/D- mm', 'skew mm', 'P vias', 'N vias'])
        for r in rows:
            w.writerow([r[0], '%.2f' % r[1], '%.2f' % r[2], '%.3f' % r[3], r[4], r[5]])
        paths = os.path.join(OUT, 'out', 'pair_paths.json')
        pp = json.load(open(paths))['paths'] if os.path.exists(paths) else {}
        if pp:
            w.writerow([])
            w.writerow(['path (USB-C to port)', 'D+ mm', 'D- mm', 'skew mm', 'vias',
                        'flipped D+ mm', 'flipped D- mm', 'flipped skew mm', 'flipped vias D+/D-'])
            for k, v in sorted(pp.items()):
                f_ = v['flipped']
                w.writerow([k, '%.2f' % v['D+'], '%.2f' % v['D-'], '%.3f' % v['skew'],
                            v['vias_main_path'], '%.2f' % f_['D+'], '%.2f' % f_['D-'],
                            '%.3f' % f_['skew'], '%d/%d' % (f_['vias']['D+'], f_['vias']['D-'])])
    nets = [r for r in rows if r[0] != 'USBC'] or rows
    worst = max(nets, key=lambda r: r[3])
    print('%d pairs -> %s; worst skew %.3f mm (~%.1f ps) on %s (USB-C net: B6/B7 branch '
          'copper, see the paths)' % (len(rows), os.path.relpath(path, OUT), worst[3],
                                      worst[3] / MM_PER_PS, worst[0]))
    for k, v in sorted(pp.items()):
        f_ = v['flipped']
        print('  %s  %.2f / %.2f mm  skew %.3f  vias %d   flipped %.2f / %.2f  skew %.3f  '
              'vias D+ %d D- %d' % (k, v['D+'], v['D-'], v['skew'], v['vias_main_path'],
                                    f_['D+'], f_['D-'], f_['skew'], f_['vias']['D+'],
                                    f_['vias']['D-']))


if __name__ == '__main__':
    run_main(main)
