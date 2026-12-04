"""Small helpers around KiCad's pcbnew API, in board coordinates (mm, origin = board top-left)."""
import math
import pcbnew

OX, OY = 40.0, 30.0            # where the board's top-left corner sits on the page


def V(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(OX + x), pcbnew.FromMM(OY + y))


def mm(v):
    """VECTOR2I -> board (x, y) in mm."""
    return (pcbnew.ToMM(v.x) - OX, pcbnew.ToMM(v.y) - OY)


LAYER = {'F': pcbnew.F_Cu, 'B': pcbnew.B_Cu, 'In1': pcbnew.In1_Cu, 'In2': pcbnew.In2_Cu}


class Board:
    def __init__(self, board):
        self.b = board
        self.nets = {}
        self.fp = {}           # tag or ref -> FOOTPRINT
        self.tracks = []

    # ---- nets ----------------------------------------------------------------
    def net(self, name):
        if name is None:
            return None
        n = self.nets.get(name)
        if n is None:
            n = pcbnew.NETINFO_ITEM(self.b, name)
            self.b.Add(n)
            self.nets[name] = n
        return n

    # ---- geometry --------------------------------------------------------------
    def pad(self, tag, num):
        pads = [p for p in self.fp[tag].Pads() if p.GetNumber() == str(num)]
        assert pads, (tag, num)
        return pads[0]

    def padxy(self, tag, num):
        return mm(self.pad(tag, num).GetPosition())

    def track(self, pts, width, layer, net, locked=True):
        out = []
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            if abs(x1 - x2) < 1e-6 and abs(y1 - y2) < 1e-6:
                continue
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(V(x1, y1)); t.SetEnd(V(x2, y2))
            t.SetWidth(pcbnew.FromMM(width)); t.SetLayer(LAYER[layer])
            t.SetNet(self.net(net)); t.SetLocked(locked)
            self.b.Add(t); out.append(t)
        self.tracks += out
        return out

    def via(self, x, y, net, size=0.45, drill=0.2, locked=True):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(V(x, y))
        v.SetWidth(pcbnew.FromMM(size)); v.SetDrill(pcbnew.FromMM(drill))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNet(self.net(net)); v.SetLocked(locked)
        self.b.Add(v)
        return v

    def line(self, pts, layer, width=0.1):
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            s = pcbnew.PCB_SHAPE(self.b)
            s.SetShape(pcbnew.SHAPE_T_SEGMENT)
            s.SetStart(V(x1, y1)); s.SetEnd(V(x2, y2))
            s.SetLayer(layer); s.SetWidth(pcbnew.FromMM(width))
            self.b.Add(s)

    def arc(self, cx, cy, r, a0, a1, layer, width=0.1):
        """Arc around (cx, cy) from angle a0 to a1 (degrees, screen coords)."""
        s = pcbnew.PCB_SHAPE(self.b)
        s.SetShape(pcbnew.SHAPE_T_ARC)
        p = lambda a: V(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
        s.SetArcGeometry(p(a0), p((a0 + a1) / 2), p(a1))
        s.SetLayer(layer); s.SetWidth(pcbnew.FromMM(width))
        self.b.Add(s)

    def text(self, s, x, y, size=1.0, layer=pcbnew.F_SilkS, rot=0, bold=False, left=False,
             right=False):
        t = pcbnew.PCB_TEXT(self.b)
        t.SetText(s); t.SetPosition(V(x, y)); t.SetLayer(layer)
        if left:                                  # x is the left end instead of the centre
            t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
        elif right:                               # x is the right end
            t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT)
        t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
        t.SetTextThickness(pcbnew.FromMM(size * (0.2 if bold else 0.15)))
        t.SetTextAngleDegrees(rot)
        self.b.Add(t)
        return t

    def zone(self, net, layer, poly, priority=0, clearance=0.2, min_width=0.2, thermal=True,
             name=None):
        z = pcbnew.ZONE(self.b)
        z.SetLayer(layer)
        z.SetNet(self.net(net))
        ol = z.Outline()
        ol.NewOutline()
        for x, y in poly:
            ol.Append(pcbnew.FromMM(OX + x), pcbnew.FromMM(OY + y))
        z.SetAssignedPriority(priority)
        z.SetLocalClearance(pcbnew.FromMM(clearance))
        z.SetMinThickness(pcbnew.FromMM(min_width))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL if thermal else pcbnew.ZONE_CONNECTION_FULL)
        z.SetThermalReliefGap(pcbnew.FromMM(0.25))
        z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.3))
        if name:
            z.SetZoneName(name)
        self.b.Add(z)
        return z


def pad_rect(pad):
    """Axis-aligned copper box of a pad: (x0, y0, x1, y1) in board mm."""
    bb = pad.GetBoundingBox()
    x0, y0 = mm(pcbnew.VECTOR2I(bb.GetLeft(), bb.GetTop()))
    x1, y1 = mm(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
    return x0, y0, x1, y1
