"""
Differential-pair router for the USB switch board.

A pair -- or a bundle of pairs that run side by side -- is routed as one "fat" centre line
on a 0.1 mm grid (A*, 45-degree moves, bend penalty, a minimum straight run between bends so
the offset conductors stay clean), then offset into 0.13 mm conductors 0.26 mm apart (0.13 mm
gap = 90 ohm over the adjacent ground plane). Pairs in a bundle keep 0.4 mm between them. At
each end a short breakout fans each conductor from its pad (or via) into its place.

Obstacles come from the board itself: pads, tracks and vias of other nets (kept >= 0.2 mm
away), other differential pairs (kept >= 0.4 mm, TI asks for >= 3x line width), part
courtyards on the top layer, and the board edge.
"""
import heapq
import math

import numpy as np
from scipy import ndimage
import pcbnew

from pcblib import mm, pad_rect

RES = 0.05                  # obstacle raster (mm)
STEP = 2                    # A* moves between every 2nd raster cell -> 0.1 mm grid
WIDTH = 0.13                # conductor width
GAP = 0.13                  # conductor gap
D = (WIDTH + GAP) / 2       # conductor offset from the centre line
HW = D + WIDTH / 2          # half width of the pair's copper
CLR = 0.2                   # pair copper to other copper
CLR_PAIR = 0.4              # pair copper to another pair's copper
BEND = 0.35                 # A* cost of one 45-degree bend (mm of extra length)
NEAR = 0.03                 # A* cost per step when hugging an obstacle
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
PAIR_CLASSES = ('USB_SS_90R', 'USB_HS_90R')


def unit(v):
    l = math.hypot(*v)
    return (v[0] / l, v[1] / l)


def normal(u):
    return (-u[1], u[0])


def dirindex(u):
    u = unit(u)
    best = max(range(8), key=lambda i: u[0] * unit(DIRS[i])[0] + u[1] * unit(DIRS[i])[1])
    return best


def snap(v, g=0.1):
    return round(v / g) * g


class Geo:
    """Copper/courtyard shapes per layer ('F', 'B'), kept in sync with what we add."""

    def __init__(self, board, W, H):
        self.W, self.H = W, H
        self.items = []         # (layers, net, kind, data, is_pair)
        self.courtyards = []    # (x0, y0, x1, y1, nets of the footprint)
        ns = board.GetDesignSettings().m_NetSettings
        self.pairnet = set()
        for fp in board.GetFootprints():
            nets = set()
            for p in fp.Pads():
                layers = set()
                if p.IsOnLayer(pcbnew.F_Cu):
                    layers.add('F')
                if p.IsOnLayer(pcbnew.B_Cu):
                    layers.add('B')
                if p.GetDrillSizeX() > 0:          # holes block both layers
                    layers |= {'F', 'B'}
                n = p.GetNetname() or None
                nets.add(n)
                self.items.append((layers, n, 'rect', pad_rect(p), False))
            cy = fp.GetCourtyard(pcbnew.F_CrtYd)
            if cy.OutlineCount():
                bb = cy.BBox()
                x0, y0 = mm(pcbnew.VECTOR2I(bb.GetLeft(), bb.GetTop()))
                x1, y1 = mm(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
                if fp.GetLayer() == pcbnew.F_Cu:
                    self.courtyards.append((x0, y0, x1, y1, nets, fp.GetReference()))
        for t in board.GetTracks():
            self.add_board_item(t)

    def is_pair_net(self, net):
        return net in self.pairnet

    def add_board_item(self, t):
        net = t.GetNetname() or None
        if t.Type() == pcbnew.PCB_VIA_T:
            x, y = mm(t.GetPosition())
            self.items.append(({'F', 'B'}, net, 'circ', (x, y, pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)) / 2),
                               net in self.pairnet))
        else:
            (x1, y1), (x2, y2) = mm(t.GetStart()), mm(t.GetEnd())
            lay = 'F' if t.GetLayer() == pcbnew.F_Cu else 'B'
            self.items.append(({lay}, net, 'seg', (x1, y1, x2, y2, pcbnew.ToMM(t.GetWidth()) / 2),
                               net in self.pairnet))

    def add_seg(self, layer, net, a, b, w, pair):
        self.items.append(({layer}, net, 'seg', (a[0], a[1], b[0], b[1], w / 2), pair))

    def add_via(self, x, y, d, net, pair):
        self.items.append(({'F', 'B'}, net, 'circ', (x, y, d / 2), pair))

    # ---- rasters ---------------------------------------------------------------
    def raster(self, layer, win, skip_nets, skip_courtyards=()):
        """Masks over window win=(x0, y0, nx, ny): other-net copper, other pairs, courtyards."""
        x0, y0, nx, ny = win
        cu = np.zeros((ny, nx), bool)
        pr = np.zeros((ny, nx), bool)
        cy = np.zeros((ny, nx), bool)
        xs = x0 + np.arange(nx) * RES
        ys = y0 + np.arange(ny) * RES

        def span(a, b, origin, n):
            i0 = max(0, int(math.floor((a - origin) / RES)))
            i1 = min(n, int(math.ceil((b - origin) / RES)) + 1)
            return i0, i1

        for layers, net, kind, g, is_pair in self.items:
            if layer not in layers or (net is not None and net in skip_nets):
                continue
            tgt = pr if is_pair else cu
            if kind == 'rect':
                ax0, ay0, ax1, ay1 = g
                i0, i1 = span(ax0, ax1, x0, nx); j0, j1 = span(ay0, ay1, y0, ny)
                if i0 >= i1 or j0 >= j1:
                    continue
                sx = (xs[i0:i1] >= ax0 - 1e-6) & (xs[i0:i1] <= ax1 + 1e-6)
                sy = (ys[j0:j1] >= ay0 - 1e-6) & (ys[j0:j1] <= ay1 + 1e-6)
                tgt[j0:j1, i0:i1] |= np.outer(sy, sx)
            elif kind == 'circ':
                cx, cyy, r = g
                i0, i1 = span(cx - r, cx + r, x0, nx); j0, j1 = span(cyy - r, cyy + r, y0, ny)
                if i0 >= i1 or j0 >= j1:
                    continue
                X, Y = np.meshgrid(xs[i0:i1], ys[j0:j1])
                tgt[j0:j1, i0:i1] |= (X - cx) ** 2 + (Y - cyy) ** 2 <= r * r
            else:
                ax, ay, bx, by, r = g
                i0, i1 = span(min(ax, bx) - r, max(ax, bx) + r, x0, nx)
                j0, j1 = span(min(ay, by) - r, max(ay, by) + r, y0, ny)
                if i0 >= i1 or j0 >= j1:
                    continue
                X, Y = np.meshgrid(xs[i0:i1], ys[j0:j1])
                dx, dy = bx - ax, by - ay
                L2 = dx * dx + dy * dy
                t = np.clip(((X - ax) * dx + (Y - ay) * dy) / L2, 0, 1) if L2 > 0 else 0
                tgt[j0:j1, i0:i1] |= (X - ax - t * dx) ** 2 + (Y - ay - t * dy) ** 2 <= r * r
        if layer == 'F':
            for ax0, ay0, ax1, ay1, nets, ref in self.courtyards:
                if ref in skip_courtyards or (nets & skip_nets):
                    continue
                i0, i1 = span(ax0, ax1, x0, nx); j0, j1 = span(ay0, ay1, y0, ny)
                if i0 < i1 and j0 < j1:
                    cy[j0:j1, i0:i1] = True
        # board edge: everything outside [0.4, W-0.4] is copper-forbidden
        m = 0.4
        cu[:, xs < m] = True; cu[:, xs > self.W - m] = True
        cu[ys < m, :] = True; cu[ys > self.H - m, :] = True
        return cu, pr, cy


class Term:
    """One end of a pair: two conductor start points (pad or via centres) and the
    direction u in which the pair leaves them. L is the coupled pair's start point."""

    def __init__(self, pP, pN, u, dist, lateral=None):
        self.pP, self.pN = pP, pN
        self.u = unit(u)
        n = normal(self.u)
        m = ((pP[0] + pN[0]) / 2, (pP[1] + pN[1]) / 2)
        if lateral is not None:            # shift the coupled start sideways
            m = (m[0] + n[0] * lateral, m[1] + n[1] * lateral)
        L = (m[0] + self.u[0] * dist, m[1] + self.u[1] * dist)
        self.L = (snap(L[0]), snap(L[1]))
        self.s = 1 if (pP[0] - m[0]) * n[0] + (pP[1] - m[1]) * n[1] > 0 else -1
        self.n = n

    def stub(self, c, side):
        """Conductor from c to its coupled position: straight along u, then 45 degrees."""
        T = (self.L[0] + self.n[0] * side * D, self.L[1] + self.n[1] * side * D)
        a = (T[0] - c[0]) * self.u[0] + (T[1] - c[1]) * self.u[1]
        d = (T[0] - c[0]) * self.n[0] + (T[1] - c[1]) * self.n[1]
        if abs(d) > a + 1e-6:
            raise ValueError('breakout too short: lateral %.3f > along %.3f at %s' % (d, a, c))
        k = a - abs(d)
        mid = (c[0] + self.u[0] * k, c[1] + self.u[1] * k)
        return [c, mid, T]


def stub(c, T, u):
    """Conductor from c to T: straight along u, then 45 degrees."""
    n = normal(u)
    a = (T[0] - c[0]) * u[0] + (T[1] - c[1]) * u[1]
    d = (T[0] - c[0]) * n[0] + (T[1] - c[1]) * n[1]
    if abs(d) > a + 1e-6:
        raise ValueError('breakout too short: lateral %.3f > along %.3f at (%.2f, %.2f)'
                         % (d, a, c[0], c[1]))
    k = a - abs(d)
    return [c, (c[0] + u[0] * k, c[1] + u[1] * k), T]


def dedupe(pts, eps=1e-4):
    out = [pts[0]]
    for q in pts[1:]:
        if math.hypot(q[0] - out[-1][0], q[1] - out[-1][1]) > eps:
            out.append(q)
    return out


def pair_stub(t, Tc, name=''):
    """Centre line of one pair from its pads to Tc (the coupled start of the route).
    The conductors first pull in to the coupled spacing (each its own straight + 45 degrees, in
    opposite directions), then the pair moves as one: straight along u, a 45-degree jog, so the
    gap stays GAP through the bends once offset() mitres the corners."""
    u, n = t.u, t.n
    m = ((t.pP[0] + t.pN[0]) / 2, (t.pP[1] + t.pN[1]) / 2)
    dot = lambda v, w: v[0] * w[0] + v[1] * w[1]
    q = 0.0
    for c, sd in ((t.pP, t.s), (t.pN, -t.s)):
        r = (c[0] - m[0], c[1] - m[1])
        q = max(q, dot(r, u) + abs(dot(r, n) - sd * D))
    q += 0.005                               # rounding slack for the 45-degree pull-in
    r = (Tc[0] - m[0], Tc[1] - m[1])
    A, d = dot(r, u), dot(r, n)
    # Pull in as late as the jog allows: the conductors run straight out of the pads first, so
    # nothing between two wide-spaced pads (a centre pin, its via) gets crossed.
    if abs(d) < 0.005:
        q = max(q, A - 0.06)
        path = lambda Q: [Q, Tc]
    elif abs(d) < 0.08:                      # too small for two mitred bends: a shallow skew
        q = max(q, A - 0.06 - 3 * abs(d))
        if A - q - 0.06 < abs(d) - 1e-6:
            raise ValueError('%s: breakout too short (along %.3f, lateral %.3f) at (%.2f, %.2f)'
                             % (name, A - q, d, m[0], m[1]))
        # a short square start keeps the pull-in points on the pad-row normal
        path = lambda Q: [Q, (Q[0] + u[0] * 0.06, Q[1] + u[1] * 0.06), Tc]
    else:
        q = max(q, A - abs(d) - 0.12)
        k = A - q - abs(d)
        if k < 0.06 - 1e-6:
            raise ValueError('%s: breakout too short (straight %.3f, lateral %.3f) at (%.2f, %.2f)'
                             % (name, k, d, m[0], m[1]))
        path = lambda Q: [Q, (Q[0] + u[0] * k, Q[1] + u[1] * k), Tc]
    return dedupe(path((m[0] + u[0] * q, m[1] + u[1] * q)))


def offset(pts, dd):
    """Offset a polyline by dd along each segment's normal(), mitred joins."""
    segs = []
    for a, b in zip(pts, pts[1:]):
        u = unit((b[0] - a[0], b[1] - a[1]))
        n = normal(u)
        segs.append((a, b, n))
    out = []
    for i, (a, b, n) in enumerate(segs):
        if i == 0:
            out.append((a[0] + n[0] * dd, a[1] + n[1] * dd))
        else:
            n0 = segs[i - 1][2]
            k = 1 + n0[0] * n[0] + n0[1] * n[1]
            mx, my = (n0[0] + n[0]) / k, (n0[1] + n[1]) / k
            out.append((a[0] + mx * dd, a[1] + my * dd))
    a, b, n = segs[-1]
    out.append((b[0] + n[0] * dd, b[1] + n[1] * dd))
    return out


def _seg_pt(ax, ay, bx, by, px, py):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _seg_seg(ax, ay, bx, by, cx, cy, dx, dy):
    d1 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    d2 = (bx - ax) * (dy - ay) - (by - ay) * (dx - ax)
    d3 = (dx - cx) * (ay - cy) - (dy - cy) * (ax - cx)
    d4 = (dx - cx) * (by - cy) - (dy - cy) * (bx - cx)
    if d1 * d2 < 0 and d3 * d4 < 0:
        return 0.0
    return min(_seg_pt(ax, ay, bx, by, cx, cy), _seg_pt(ax, ay, bx, by, dx, dy),
               _seg_pt(cx, cy, dx, dy, ax, ay), _seg_pt(cx, cy, dx, dy, bx, by))


def _seg_rect(ax, ay, bx, by, x0, y0, x1, y1):
    if x0 <= ax <= x1 and y0 <= ay <= y1:
        return 0.0
    return min(_seg_seg(ax, ay, bx, by, *e) for e in
               ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)))


def plen(pts):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def simplify(pts):
    out = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) < 1e-6:
            continue
        if len(out) >= 2:
            a, b = out[-2], out[-1]
            cr = (b[0] - a[0]) * (p[1] - b[1]) - (b[1] - a[1]) * (p[0] - b[0])
            dt = (b[0] - a[0]) * (p[0] - b[0]) + (b[1] - a[1]) * (p[1] - b[1])
            if abs(cr) < 1e-9 and dt > 0:
                out[-1] = p
                continue
        out.append(p)
    return out


class Router:
    def __init__(self, B, W, H):
        self.B = B
        self.geo = Geo(B.b, W, H)
        self.W, self.H = W, H
        self.report = []
        self._len = {}
        self.match = None           # mm: lengthen the shorter conductor of each pair to this

    def keepout(self, layers, rect):
        """Temporary obstacle (x0, y0, x1, y1) on the given layers; clear_keepouts() drops them."""
        self.geo.items.append((set(layers), '__keepout__', 'rect', rect, False))

    def clear_keepouts(self):
        self.geo.items = [it for it in self.geo.items if it[1] != '__keepout__']

    def mark_pair_nets(self, nets):
        self.geo.pairnet |= set(nets)
        # re-flag already-known items of these nets
        self.geo.items = [(l, n, k, g, p or (n in self.geo.pairnet)) for l, n, k, g, p in self.geo.items]

    # ---- low level copper, kept in the obstacle model --------------------------
    def track(self, pts, width, layer, net, pair=None):
        pair = (net in self.geo.pairnet) if pair is None else pair
        pts = simplify(pts)
        self._len[net] = plen(pts)
        self.B.track(pts, width, layer, net)
        for a, b in zip(pts, pts[1:]):
            self.geo.add_seg(layer, net, a, b, width, pair)

    def via(self, x, y, net, size=0.45, drill=0.2):
        for lay, n, kind, g, _ in self.geo.items:      # one via is enough where two would touch
            if kind == 'circ' and n == net and math.hypot(g[0] - x, g[1] - y) < (g[2] + size / 2 + 0.1):
                return
        self.B.via(x, y, net, size, drill)
        self.geo.add_via(x, y, size, net, net in self.geo.pairnet)

    # ---- the router --------------------------------------------------------------
    def astar(self, layer, a, da, b, db, skip_nets, skip_cy=(), margin=8.0, clr_pair=CLR_PAIR,
              clr=CLR, hw=HW, k_end=2, k_bend=2, max_exp=4_000_000):
        """Centre line from grid point a (leaving in direction da) to b (arriving in db).
        k_end: straight steps required at both ends; k_bend: between two bends."""
        x0 = snap(min(a[0], b[0]) - margin)
        y0 = snap(min(a[1], b[1]) - margin)
        x1 = max(a[0], b[0]) + margin
        y1 = max(a[1], b[1]) + margin
        x0, y0 = max(x0, -1.0), max(y0, -1.0)
        x1, y1 = min(x1, self.W + 1.0), min(y1, self.H + 1.0)
        nx = int(round((x1 - x0) / RES)) + 1
        ny = int(round((y1 - y0) / RES)) + 1
        cu, pr, cy = self.geo.raster(layer, (x0, y0, nx, ny), skip_nets, skip_cy)
        dcu = ndimage.distance_transform_edt(~cu) * RES - RES * 0.5
        dpr = ndimage.distance_transform_edt(~pr) * RES - RES * 0.5
        dcy = ndimage.distance_transform_edt(~cy) * RES - RES * 0.5
        ok = (dcu > hw + clr) & (dpr > hw + clr_pair) & (dcy > hw)
        near = (dcu < hw + clr + 0.3) | (dpr < hw + clr_pair + 0.3)
        ok = ok[::STEP, ::STEP].copy()
        near = near[::STEP, ::STEP]
        G = RES * STEP
        gi = lambda p: (int(round((p[0] - x0) / G)), int(round((p[1] - y0) / G)))
        ia, ib = gi(a), gi(b)
        H_, W_ = ok.shape
        # the coupled start/end points sit just outside the parts: force them open,
        # together with the straight run required there
        for (i, j), d, sign in ((ia, da, 1), (ib, db, -1)):
            dx, dy = DIRS[d]
            for k in range(0, k_end + 2):
                ii, jj = i + sign * dx * k, j + sign * dy * k
                if 0 <= ii < W_ and 0 <= jj < H_:
                    ok[jj, ii] = True
        K = max(k_bend, k_end)
        step_len = [G * (1.4142 if dx and dy else 1.0) for dx, dy in DIRS]
        okl = ok.tolist()
        nearl = near.tolist()

        def h(i, j):
            dx, dy = abs(i - ib[0]), abs(j - ib[1])
            return G * (max(dx, dy) + 0.4142 * min(dx, dy))

        # run r = straight steps since the last bend (capped at K); start as if k_end short of K
        r0 = K - k_end
        start = (ia[0], ia[1], da, r0)
        g = {start: 0.0}
        prev = {}
        heap = [(h(*ia), 0.0, start)]
        exp = 0
        goal = None
        while heap:
            f, gc, s = heapq.heappop(heap)
            if gc > g.get(s, 1e18) + 1e-9:
                continue
            i, j, d, r = s
            if i == ib[0] and j == ib[1] and d == db and r >= k_end:
                goal = s
                break
            exp += 1
            if exp > max_exp:
                break
            moves = [(d, 0)]
            if r >= K:
                moves += [((d + 1) % 8, 1), ((d - 1) % 8, 1)]
            for nd, turn in moves:
                dx, dy = DIRS[nd]
                ni, nj = i + dx, j + dy
                if not (0 <= ni < W_ and 0 <= nj < H_) or not okl[nj][ni]:
                    continue
                if dx and dy and not (okl[j][ni] or okl[nj][i]):
                    continue
                nr = 1 if turn else min(r + 1, K)
                c = gc + step_len[nd] + BEND * turn + (NEAR if nearl[nj][ni] else 0.0)
                ns = (ni, nj, nd, nr)
                if c < g.get(ns, 1e18) - 1e-9:
                    g[ns] = c
                    prev[ns] = s
                    heapq.heappush(heap, (c + h(ni, nj), c, ns))
        if goal is None:
            return None, exp
        path = []
        s = goal
        while s in prev:
            path.append(s)
            s = prev[s]
        path.append(start)
        path.reverse()
        pts = [(x0 + i * G, y0 + j * G) for i, j, _, _ in path]
        return simplify(pts), exp

    def route(self, name, layer, pairs, width=WIDTH, **kw):
        """Route one pair or a bundle of pairs that leave and arrive side by side.
        pairs: [(netP, netN, t0, t1), ...] with Terms at both ends (same u per end)."""
        m = len(pairs)
        u0, u1 = pairs[0][2].u, pairs[0][3].u
        n0, n1 = normal(u0), normal(u1)
        for netP, netN, t0, t1 in pairs:
            if t0.s != -t1.s:
                raise ValueError('%s %s: P/N would cross between the two ends' % (name, netP))
        proj = lambda p, n: p[0] * n[0] + p[1] * n[1]
        order0 = sorted(range(m), key=lambda k: proj(pairs[k][2].L, n0))
        order1 = sorted(range(m), key=lambda k: -proj(pairs[k][3].L, n1))
        if order0 != order1:
            raise ValueError('%s: pairs would cross (order %s vs %s)' % (name, order0, order1))
        mean = lambda ps: (snap(sum(p[0] for p in ps) / len(ps)), snap(sum(p[1] for p in ps) / len(ps)))
        B0 = mean([pairs[k][2].L for k in range(m)])
        B1 = mean([pairs[k][3].L for k in range(m)])
        PP = 2 * HW + CLR_PAIR
        offs = {k: (pos - (m - 1) / 2) * PP for pos, k in enumerate(order0)}
        maxoff = max(abs(o) for o in offs.values()) + D
        hw = (maxoff + width / 2) * 1.0824          # outer conductor at a mitred 45-degree corner
        k_bend = int(math.ceil(2 * 0.4142 * maxoff / (RES * STEP))) + 1
        k_end = int(math.ceil(0.4142 * maxoff / (RES * STEP))) + 1
        skip = {n for p in pairs for n in p[:2]}
        da = dirindex(u0)
        db = dirindex((-u1[0], -u1[1]))
        path, exp = self.astar(layer, B0, da, B1, db, skip, hw=hw, k_end=k_end, k_bend=k_bend, **kw)
        if path is None:
            raise RuntimeError('%s: no route (%d nodes expanded)' % (name, exp))
        centre = simplify([B0] + path + [B1])
        for k, (netP, netN, t0, t1) in enumerate(pairs):
            o = offs[k]
            pc0 = pair_stub(t0, (B0[0] + n0[0] * o, B0[1] + n0[1] * o), name)
            pc1 = pair_stub(t1, (B1[0] - n1[0] * o, B1[1] - n1[1] * o), name)
            pcent = dedupe(pc0[:-1] + offset(centre, o) + pc1[::-1][1:])
            cond = {}
            for net, side, c0, c1 in ((netP, t0.s, t0.pP, t1.pP), (netN, -t0.s, t0.pN, t1.pN)):
                cl = offset(pcent, side * D)
                s0 = stub(c0, cl[0], u0)[:-1]
                pts = s0 + cl + stub(c1, cl[-1], u1)[::-1][1:]
                cond[net] = (pts, side, len(s0), len(s0) + len(cl) - 1)
            if self.match is not None:
                self._match(cond, netP, netN, layer, width, name)
            for net, (pts, _, _, _) in cond.items():
                self.track(pts, width, layer, net, True)
        for k, (netP, netN, t0, t1) in enumerate(pairs):
            self.report.append((name if m == 1 else '%s %s' % (name, netP), layer,
                                self._len[netP], self._len[netN]))
        return centre

    # ---- length matching ------------------------------------------------------------
    BUMP_H = 2 * GAP            # outward height of one compensation bump (45-degree sides)
    BUMP_TOP = 0.2              # its flat top
    BUMP_GAP = 0.35             # straight run between two bumps, and to a corner

    def _clear(self, pts, net_ok, layer, width):
        """Clearance of new conductor segments to every other net's copper on the layer."""
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            if min(ax, bx) < 0.4 + width or max(ax, bx) > self.W - 0.4 - width or \
                    min(ay, by) < 0.4 + width or max(ay, by) > self.H - 0.4 - width:
                return False
            x0, x1 = min(ax, bx) - 1.5, max(ax, bx) + 1.5
            y0, y1 = min(ay, by) - 1.5, max(ay, by) + 1.5
            for lay, n, kind, g, is_pair in self.geo.items:
                if layer not in lay or n in net_ok:
                    continue
                need = (CLR_PAIR if is_pair else CLR) + width / 2
                if kind == 'rect':
                    if g[2] < x0 or g[0] > x1 or g[3] < y0 or g[1] > y1:
                        continue
                    d = _seg_rect(ax, ay, bx, by, *g)
                elif kind == 'circ':
                    if not (x0 < g[0] < x1 and y0 < g[1] < y1):
                        continue
                    d = _seg_pt(ax, ay, bx, by, g[0], g[1]) - g[2]
                else:
                    if max(g[0], g[2]) < x0 or min(g[0], g[2]) > x1 or \
                            max(g[1], g[3]) < y0 or min(g[1], g[3]) > y1:
                        continue
                    d = _seg_seg(ax, ay, bx, by, *g[:4]) - g[4]
                if d < need:
                    return False
        return True

    def _match(self, cond, netP, netN, layer, width, name):
        """Lengthen the shorter conductor with small outward bumps (45-degree sides, height
        2 x gap) on its longest clear straight runs until both are within self.match."""
        lp, ln = plen(cond[netP][0]), plen(cond[netN][0])
        if abs(lp - ln) <= self.match:
            return
        net = netP if lp < ln else netN
        pts, side, i0, i1 = cond[net]
        left = abs(lp - ln)
        per = 2 * self.BUMP_H * (math.sqrt(2) - 1)
        segs = sorted(range(i0, i1), key=lambda i: -math.hypot(pts[i + 1][0] - pts[i][0],
                                                               pts[i + 1][1] - pts[i][1]))
        ins = {}
        for i in segs:
            if left <= 0.005:
                break
            a, b = pts[i], pts[i + 1]
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            t = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            nn = normal(t)
            o = (nn[0] * side, nn[1] * side)              # away from the partner conductor
            x = self.BUMP_GAP
            new = []
            while left > 0.005:
                h = min(self.BUMP_H, left / (2 * (math.sqrt(2) - 1)))
                span = 2 * h + self.BUMP_TOP
                if x + span + self.BUMP_GAP > L:
                    break
                P = lambda u, v: (a[0] + t[0] * u + o[0] * v, a[1] + t[1] * u + o[1] * v)
                bump = [P(x, 0), P(x + h, h), P(x + h + self.BUMP_TOP, h), P(x + span, 0)]
                if self._clear(bump, {netP, netN}, layer, width):
                    new += bump
                    left -= 2 * h * (math.sqrt(2) - 1)
                    x += span + self.BUMP_GAP
                else:
                    x += 0.1
            if new:
                ins[i] = new
        out = []
        for i, q in enumerate(pts):
            out.append(q)
            out += ins.get(i, [])
        cond[net] = (out, side, i0, i1)
        if left > 0.005:
            print('  %s: %.3f mm of skew left (no room for more bumps)' % (name, left))

    def pair(self, name, netP, netN, layer, t0, t1, width=WIDTH, **kw):
        return self.route(name, layer, [(netP, netN, t0, t1)], width, **kw)

    def pair_fixed(self, name, netP, netN, layer, P, N, width=WIDTH):
        self.track(P, width, layer, netP, True)
        self.track(N, width, layer, netN, True)
        self.report.append((name, layer, plen(P), plen(N)))
