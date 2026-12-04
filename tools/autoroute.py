"""Second routing stage: everything gen_pcb.py left unrouted (key/encoder logic, port enables,
redriver straps, LEDs, CC lines, VBUS) goes through Freerouting, then the outer GND pours go back.

    JAVA=/path/to/java FREEROUTING_JAR=/path/to/freerouting-2.6.0.jar python tools/autoroute.py

Needs Java 25+ (Freerouting 2.6).  The USB data pairs are locked, so they are exported as
protected wires and Freerouting routes around them.  In1/In2 are exported as power layers:
Freerouting does not route on them, and the GND/+3V3 planes there count as connections.
"""
import collections
import faulthandler
import math
import os
import re
import subprocess
import sys
import time

import pcbnew

sys.path.insert(0, os.path.dirname(__file__))
from gen_pcb import PCB, set_rules, run_main    # noqa: E402

faulthandler.enable()            # a native crash still prints the Python stack
JAVA = os.environ.get('JAVA', 'java')
JAR = os.environ.get('FREEROUTING_JAR', 'freerouting.jar')
PASSES = int(os.environ.get('FR_PASSES', '40'))
OUTER = (pcbnew.F_Cu, pcbnew.B_Cu)


def load():
    b = pcbnew.LoadBoard(PCB)
    for lay in (pcbnew.In1_Cu, pcbnew.In2_Cu):
        b.SetLayerType(lay, pcbnew.LT_POWER)
    return b


NO_NEW = ('Via[0-3]_300:150_um', 'Via[0-3]_400:200_um')


def limit_vias(dsn):
    """Freerouting picks freely from the structure's via list (the class use_via is only a
    preference), so new vias may only be the 0.45/0.2 signal via or bigger.  The 0.3/0.15 via
    is for between the USB-C pad rows only; existing vias keep their padstacks."""
    s = open(dsn).read()
    i = s.index('(via "Via')
    j = s.index(')', i)
    names = re.findall(r'"([^"]+)"', s[i:j])
    keep = [n for n in names if n not in NO_NEW]
    s = s[:i] + '(via ' + ' '.join('"%s"' % n for n in keep) + s[j:]
    open(dsn, 'w').write(s)


def detach(board, item):
    """Take an item off the board.  Not board.Remove(): that hands the C++ object to its
    Python wrapper, which frees it when the wrapper is collected while KiCad may still point at
    it (heap corruption, then a segfault in a later pcbnew call).  RemoveNative leaves ownership
    alone; the object leaks until the process ends, which is moments later."""
    board.RemoveNative(item)


def _seg_dist(p, a, b):
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def drop_unused_vias(b):
    """Freerouting may reach a net another way than through a via or stub gen_pcb.py prepared
    for it (USB-C VBUS/CC drops, the RD_EN escape).  Remove vias with copper on one layer only
    and track ends that touch nothing, until none are left.  Plane nets are left alone: their
    vias connect to the inner layers.  Geometry is read once into plain Python: thousands of
    pcbnew hit-test calls can corrupt KiCad's SWIG type table."""
    OUTER = (pcbnew.F_Cu, pcbnew.B_Cu)
    items = collections.defaultdict(list)       # net -> [obj, kind, layer, a, b, half-width]
    for t in b.GetTracks():
        net = t.GetNetname()
        if net in ('GND', '+3V3', ''):
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            q = t.GetPosition()
            items[net].append([t, 'via', None, (q.x, q.y), (q.x, q.y), t.GetWidth(pcbnew.F_Cu) / 2])
        else:
            a, e = t.GetStart(), t.GetEnd()
            items[net].append([t, 'seg', t.GetLayer(), (a.x, a.y), (e.x, e.y), t.GetWidth() / 2])
    pads = collections.defaultdict(list)        # net -> [(layers, x0, y0, x1, y1)]
    for fp in b.GetFootprints():
        for pd in fp.Pads():
            if pd.GetNetname() in items:
                bb = pd.GetBoundingBox()
                pads[pd.GetNetname()].append(({l for l in OUTER if pd.IsOnLayer(l)},
                                              bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()))

    def layers_at(net, p, skip):
        out = set()
        for it in items[net]:
            if it is skip or _seg_dist(p, it[3], it[4]) > it[5] + 1:
                continue
            out |= set(OUTER) if it[1] == 'via' else {it[2]}
        for ls, x0, y0, x1, y1 in pads[net]:
            if x0 - 1 <= p[0] <= x1 + 1 and y0 - 1 <= p[1] <= y1 + 1:
                out |= ls
        return out
    def junction(net, it, free):
        """Where other copper of the net joins segment `it` partway along (Freerouting may
        T into a stub instead of meeting its end): the joint nearest the free end, or None."""
        best = None
        for o in items[net]:
            if o is it or (o[1] == 'seg' and o[2] != it[2]):
                continue
            for q in ((o[3],) if o[1] == 'via' else (o[3], o[4])):
                fixed = it[4] if free is it[3] else it[3]
                if _seg_dist(q, it[3], it[4]) > it[5] or math.dist(q, free) < 1 \
                        or math.dist(q, fixed) < 1:      # a joint at the kept end holds nothing
                    continue
                if best is None or math.dist(q, free) < math.dist(best, free):
                    best = q
        return best

    removed = trimmed = 0
    while True:
        gone = []
        for net, its in items.items():
            for it in its:
                if it[1] == 'via':
                    if len(layers_at(net, it[3], it)) < 2:
                        gone.append((net, it))
                    continue
                free = [k for k in (3, 4) if it[2] not in layers_at(net, it[k], it)]
                j = junction(net, it, it[free[0]]) if len(free) == 1 else None
                if j:                            # cut the stub back to the joint
                    it[free[0]] = j
                    (it[0].SetStart if free[0] == 3 else it[0].SetEnd)(pcbnew.VECTOR2I(*map(int, j)))
                    trimmed += 1
                elif free:
                    gone.append((net, it))
        if not gone:
            if trimmed:
                print('trimmed %d stubs back to where Freerouting joined them' % trimmed)
            return removed
        for net, it in gone:
            items[net].remove(it)
            detach(b, it[0])
        removed += len(gone)


def main():
    base = PCB[:-len('.kicad_pcb')]
    dsn, ses = base + '.dsn', base + '.ses'
    if '--import-only' not in sys.argv:
        b = load()
        for z in list(b.Zones()):                # outer pours would read as copper obstacles
            if z.GetLayer() in OUTER:
                detach(b, z)
        assert pcbnew.ExportSpecctraDSN(b, dsn), 'DSN export failed'
        limit_vias(dsn)
        t0 = time.time()
        cmd = [JAVA, '-jar', JAR, '-de', dsn, '-do', ses, '-mp', str(PASSES),
               '--gui.enabled=false',
               '--usage_and_diagnostic_data.disable_analytics=true',
               '--profile.allow_telemetry=false']
        r = subprocess.run(cmd, capture_output=True, text=True)
        for line in (r.stdout + r.stderr).splitlines():
            if any(k in line for k in ('ERROR', 'stage completed', 'Saving')):
                print('  fr:', line[24:220])
        if r.returncode != 0 or not os.path.exists(ses):
            sys.exit('freerouting failed (exit %d)' % r.returncode)
        print('freerouting %.0fs' % (time.time() - t0))
        os.remove(dsn)
        # Import in a new process: a second LoadBoard in this one returns an unusable object.
        sys.exit(subprocess.run([sys.executable, __file__, '--import-only']).returncode)
    # Import into a fresh copy of the saved board: it still has its outer pours.  The import
    # keeps locked copper (all of gen_pcb.py's routing) and adds Freerouting's wires and vias.
    b = load()
    n0 = len(b.GetTracks())
    assert pcbnew.ImportSpecctraSES(b, ses), 'SES import failed'
    print('removed %d unused vias/stubs' % drop_unused_vias(b))
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    set_rules()
    print('saved', PCB, '%d -> %d tracks/vias' % (n0, len(b.GetTracks())))


if __name__ == '__main__':
    run_main(main)
