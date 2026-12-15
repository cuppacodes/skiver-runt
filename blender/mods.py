"""Mod-kit parts for runt: new DIY / wasteland parts made for this truck (ideas: docs/mods_research.md).

rig.py calls, after splitting the stock pieces onto misc_* bones:
- improve_stock(kit): the stock sunshade and cab guard are rebuilt (their meshes and LODs replaced); the stock jerry
  cans get their own hanger rails so they no longer hang on the cab guard;
- build_mods(kit) (after the LODs): every CATALOGUE row becomes an object mod_<id> holding its HIGH mesh, with the
  MEDIUM / LOW meshes named in o["lods"] and slot / label / bone / turnOffBones in custom props. export.py writes each
  one as runt_<id>.yft and build.py writes the carcols kit.
Every part function draws into a geo.Builder at a detail level q (1 HIGH, 0.5 MEDIUM, 0.25 LOW, 0.15 VLOW for stock):
S(n, q) segments, small hardware only when q >= 0.5. Coordinates: vehicle space, +y forward, +x passenger side.
Measured anchors (probe_surf.py): roof z ~1.10-1.13 (x +-0.7, y -0.1..0.7), roof rear edge y -0.16, cab back wall
y -0.22..-0.27, windscreen header y ~0.86 at z 1.0, frame rails x +-0.5 z ~0.22, fifth-wheel plate x +-0.4 z 0.34
from y -0.6 back, stock stacks x +-0.93 y -0.37 with the smoke bones at z ~1.5, grille face y ~2.33.
"""
import math, os, sys
import bpy, bmesh
from mathutils import Vector as V, Matrix
from mathutils.bvhtree import BVHTree
from bl_ext.user_default.sollumz.sollumz_properties import LODLevel
sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "parts", d) for d in ("lib", "engines")]
import geo  # parts/lib/geo.py
import detroit_6071
from geo import S, bend, hull2, oface, prism, resample, superellipse

HEAD_L, HEAD_R, REV_L, REV_R = 1, 2, 12, 13  # light ids (vertex alpha): extra lamps glow with these
BODY = ("chassis", "bodyshell", "door_", "bonnet", "windscreen", "window_", "shellworn")
Q_LEVELS = {1.0: LODLevel.HIGH, 0.5: LODLevel.MEDIUM, 0.25: LODLevel.LOW}


def cell(colour):
    """unit-disc coords -> UV in that colour's cell of runt_lamps."""
    i = {"red": 0, "amber": 1, "clear": 2, "smoked": 3}[colour]
    return lambda x, y: ((i + 0.5 + 0.46 * x) / 4, 0.5 + 0.46 * y)


def circle(r, n, jag=0.0):
    return [(math.cos(2 * math.pi * i / n) * r * (1 - jag * (i % 2)), math.sin(2 * math.pi * i / n) * r * (1 - jag * (i % 2)))
            for i in range(n)]


def loop_path(corners, radius, steps):
    """closed polygon with every corner rounded; returns points for tube(closed=True)."""
    c = [V(p) for p in corners]
    mid = (c[-1] + c[0]) / 2
    return bend([mid] + c + [mid], radius, steps)[:-1]


class Kit:
    """materials (self.m), the stock body for ray casts, and the split stock objects (self.stock)."""

    def __init__(self, mats, stock):
        self.m, self.stock = mats, stock
        self.refresh()
        self._cache = {}

    def refresh(self):
        """ray-cast trees of the body as it is now (after improve_stock: the factory hood, not the stock one)."""
        dg = bpy.context.evaluated_depsgraph_get()
        self.trees = [BVHTree.FromObject(o, dg) for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(BODY)
                      and getattr(o, "sollum_type", "") == "sollumz_drawable_model"]

    def hitn(self, o, d):
        """nearest body hit along the ray: (location, normal, index, distance) or None."""
        best = None
        for t in self.trees:
            h = t.ray_cast(V(o), V(d).normalized())
            if h[0] is not None and (best is None or h[3] < best[3]):
                best = h
        return best

    def hit(self, o, d):
        h = self.hitn(o, d)
        return h[0] if h else None

    def down(self, x, y, z0=3.0):
        h = self.hit((x, y, z0), (0, 0, -1))
        return h.z if h else None

    def up(self, x, y, z0=-1.2):
        h = self.hit((x, y, z0), (0, 0, 1))
        return h.z if h else None

    def front(self, x, z, y0=4.0):
        h = self.hit((x, y0, z), (0, -1, 0))
        return h.y if h else None

    def behind(self, x, z, y0=-4.0):
        h = self.hit((x, y0, z), (0, 1, 0))
        return h.y if h else None

    def side(self, sx, y, z):
        h = self.hit((sx * 3.0, y, z), (-sx, 0, 0))
        return h.x if h else None


# ---------------------------------------------------------------------------------------------- shared hardware
def lamp(b, k, q, c, n, r, depth, colour, light, housing="paint2", bezel="galv"):
    """round lamp: housing can, bezel ring, domed lens (glows with `light`)."""
    c, n = V(c), V(n).normalized()
    sg = S(16, q, 6)
    b.cyl(c - n * depth, c, r, k.m[housing], segs=sg)
    b.lens(c + n * 0.0008, n, r, k.m[bezel], lambda x, y: (x * r, y * r), 255, r_in=r * 0.84, segs=sg)
    b.lens(c + n * 0.0016, n, r * 0.84, k.m["lens"], cell(colour), light, dome=r * 0.12, segs=sg)


def stalk_lamp(b, k, q, base, c, n, r, depth, colour, light, housing="paint2"):
    lamp(b, k, q, c, n, r, depth, colour, light, housing)
    b.cyl(V(base), V(c) - V(n).normalized() * depth * 0.5, 0.009, k.m["galv"], segs=S(6, q, 4))


def bolts(b, k, q, pts, n, mat="galv", r=0.008):
    if q >= 0.5:
        for p in pts:
            b.bolt(p, n, k.m[mat], r=r)


def foot_plate(b, k, q, x, y, z, w=0.10, d=0.12):
    """welded foot / tab plate lying on z with four bolts."""
    b.box((x, y, z + 0.005), (w, d, 0.01), k.m["paint2"])
    bolts(b, k, q, [V((x + sx * w * 0.33, y + sy * d * 0.33, z + 0.01)) for sx in (-1, 1) for sy in (-1, 1)], (0, 0, 1))


def pipe(b, k, q, pts, r, mat="paint2", cut=0.0, segs=14, bend_r=0.09, inner=0.12, soot="rubber"):
    """exhaust pipe through `pts` (corners bent), open at the end: inner sleeve, sooty bottom, rim.
    cut: slash-cut angle in degrees, the long side forward (+y)."""
    pts = bend(pts, bend_r, S(6, q, 2))
    sg = S(segs, q, 6)
    end, tan = pts[-1], (pts[-1] - pts[-2]).normalized()
    shift = None
    if cut:
        t = math.tan(math.radians(cut))
        fwd = V((0, 1, 0)) - tan * tan.y
        fwd = fwd.normalized() if fwd.length > 1e-3 else V((1, 0, 0))
        shift = lambda p: p + tan * ((p - end).dot(fwd) * t)
    outer = b.tube(pts, r, k.m[mat], segs=sg, caps=False, end_shift=shift)
    first = outer[-1][0]
    u0 = first - end - tan * (first - end).dot(tan)
    r_end = r(1.0) if callable(r) else r
    deep = end - tan * inner
    inn = b.tube([deep, end], r_end - 0.004, k.m[soot], segs=sg, caps=False, flip=True, end_shift=shift, u0=u0)
    b.lens(deep, tan, r_end - 0.004, k.m[soot], lambda x, y: (x * 0.05, y * 0.05), 255, segs=sg)
    b.bridge(outer[-1], inn[-1], k.m[mat], tan)
    r0 = r(0.0) if callable(r) else r
    b.lens(pts[0], pts[0] - pts[1], r0, k.m[mat], lambda x, y: (x * r0, y * r0), 255, segs=sg)  # closed start (hidden)


# ---------------------------------------------------------------------------------------------- sunshade (misc_g)
def visor_rows(k, q, depth, droop=12, half=0.72, flange=0.07):
    """per x: [flange on the roof, header edge, front edge] of a peak `depth` long drooping `droop` degrees."""
    n = S(14, q, 6)
    dz = math.tan(math.radians(droop))
    rows = []
    for i in range(n + 1):
        x = -half + 2 * half * i / n
        ye = k.front(x, 1.03) or 0.8
        zr = (k.down(x, ye - 0.03) or 1.1) + 0.004
        zf = (k.down(x, ye - flange) or 1.1) + 0.004
        rows.append([V((x, ye - flange, zf)), V((x, ye, zr)), V((x, ye + depth, zr - depth * dz))])
    return rows


def nearest(rows, x):
    return min(rows, key=lambda r: abs(r[0].x - x))


def peak(b, k, q, depth, top="paint", lip=0.03, stays=True, droop=12):
    m = k.m
    rows = visor_rows(k, q, depth, droop)
    b.sheet(rows, (0, 0, -0.005), m[top], m["paint2"], m["paint2"], smooth=True)
    if lip:
        b.sheet([[r[2], r[2] + V((0, 0.004, -lip))] for r in rows], (0, -0.005, 0), m[top], m["paint2"], m["paint2"], smooth=True)
    bolts(b, k, q, [r[0].lerp(r[1], 0.5) + V((0, 0, 0.0)) for r in rows[1:-1:2]], (0, 0, 1))
    if stays:
        for x in (-0.62, 0.0, 0.62):
            r = nearest(rows, x)
            ye = r[1].y
            p0 = V((r[0].x, ye - 0.22, k.down(r[0].x, ye - 0.22) + 0.003))
            p1 = r[1].lerp(r[2], 0.7) + V((0, 0, 0.003))
            b.bar(p0, p1, 0.03, 0.005, m["paint2"])
            b.box(p0 + V((0, 0, -0.001)), (0.05, 0.05, 0.004), m["paint2"])
            bolts(b, k, q, [p0 + V((0, 0, 0.003)), p1 + V((0, 0, 0.003))], (0, 0, 1))
    return rows


def sunshade(depth, top="paint", lamps=False):
    def part(b, k, q):
        rows = peak(b, k, q, depth, top)
        if lamps:
            for x, r, col in ((-0.50, 0.045, "amber"), (-0.2, 0.06, "clear"), (0.22, 0.06, "clear"), (0.52, 0.04, "amber")):
                row = nearest(rows, x)
                base = row[1].lerp(row[2], 0.5) + V((0, 0, 0.004))
                base.x = x
                stalk_lamp(b, k, q, base, base + V((0, 0.0, r + 0.03)), (0, 1, -0.08), r, 0.07, col,
                           HEAD_L if x < 0 else HEAD_R, housing="rubber" if r < 0.05 else "paint2")
    return part


def visor_stock(b, k, q):
    """the stock sunshade, rebuilt: painted steel peak over a bare flange, front lip, three stays, bolts."""
    peak(b, k, q, 0.22, droop=20)


def visor_none(b, k, q):
    """sunshade unbolted: the flange bolts and stay tabs stay on the roof."""
    rows = visor_rows(k, q, 0.2)
    for x in (-0.62, 0.0, 0.62):
        r = nearest(rows, x)
        p = V((r[0].x, r[1].y - 0.22, k.down(r[0].x, r[1].y - 0.22) + 0.002))
        b.box(p, (0.05, 0.05, 0.004), k.m["paint2"])
    bolts(b, k, max(q, 0.5), [r[0].lerp(r[1], 0.5) for r in rows[1:-1:2]], (0, 0, 1))


def louvred(b, k, q):
    m = k.m
    rows = visor_rows(k, q, 0.26, droop=6)
    b.sheet([[r[0], r[1]] for r in rows], (0, 0, -0.005), m["paint2"])
    for r in (rows[0], rows[-1]):
        b.bar(r[1] + V((0, 0, -0.012)), r[2] + V((0, 0, -0.012)), 0.035, 0.006, m["paint2"], up=(1, 0, 0))
    for a, c in zip(rows, rows[1:]):
        b.bar(a[2] + V((0, 0.003, -0.012)), c[2] + V((0, 0.003, -0.012)), 0.035, 0.006, m["paint2"], up=(0, 1, 0))
    n = S(7, q, 3)
    tilt = V((0, math.cos(math.radians(35)), -math.sin(math.radians(35))))
    for j in range(n):
        f = (j + 0.6) / (n + 0.2)
        grid = [[r[1].lerp(r[2], f) - tilt * 0.022, r[1].lerp(r[2], f) + tilt * 0.022] for r in rows[0:]]
        b.sheet(grid, (0, 0, -0.003), m["galv"], edges=q >= 0.5)
    bolts(b, k, q, [r[0].lerp(r[1], 0.5) for r in rows[1:-1:2]], (0, 0, 1))


def mesh_visor(b, k, q):
    m = k.m
    rows = visor_rows(k, q, 0.27, droop=10)
    b.sheet([[r[0], r[1]] for r in rows], (0, 0, -0.005), m["paint2"])
    b.sheet([[r[1], r[2]] for r in rows], (0, 0, -0.002), m["mesh"], m["mesh"], edges=False)
    for r in (rows[0], rows[-1]):
        b.bar(r[1] + V((0, 0, 0.004)), r[2] + V((0, 0, 0.004)), 0.03, 0.006, m["paint2"], up=(1, 0, 0))
    for a, c in zip(rows, rows[1:]):
        b.bar(a[2] + V((0, 0.003, -0.004)), c[2] + V((0, 0.003, -0.004)), 0.03, 0.006, m["paint2"], up=(0, 1, 0))
    for x in (-0.36, 0.0, 0.36):
        r = nearest(rows, x)
        b.bar(r[1] + V((0, 0, 0.004)), r[2] + V((0, 0, 0.004)), 0.02, 0.005, m["paint2"])
    bolts(b, k, q, [r[0].lerp(r[1], 0.5) for r in rows[1:-1:2]], (0, 0, 1))


def canvas_awning(b, k, q):
    m = k.m
    rows = visor_rows(k, q, 0.34, droop=14)
    sg = S(8, q, 5)
    b.tube([r[2] for r in rows], 0.012, m["galv"], segs=sg)
    b.tube([r[0] + V((0, 0, 0.012)) for r in rows], 0.012, m["galv"], segs=sg)
    for x in (-0.72, -0.24, 0.24, 0.72):
        r = nearest(rows, x)
        b.tube(bend([r[0] + V((0, 0, 0.012)), r[1] + V((0, 0, 0.03)), r[2]], 0.05, S(4, q, 2)), 0.01, m["galv"], segs=sg)
    nf = S(6, q, 3)
    grid = []
    for r in rows:
        col = []
        for j in range(nf + 1):
            f = j / nf
            p = r[0].lerp(r[1], f * 2) if f < 0.5 else r[1].lerp(r[2], f * 2 - 1)
            p = p + V((0, 0, 0.026 - 0.035 * math.sin(math.pi * max(0.0, f * 2 - 1)) * (1 - abs(r[0].x) / 0.9)))
            col.append(p)
        grid.append(col)
    b.sheet(grid, (0, 0, -0.002), m["canvas"], m["canvas"], edges=False)


def armour_visor(b, k, q):
    """short peak with a hanging plate over the top of the windscreen: three bands, two view slits."""
    m = k.m
    rows = peak(b, k, q, 0.16, top="paint2", lip=0.0, stays=True, droop=8)
    for zlo, zhi in ((0.79, 0.855), (0.885, 0.945), (0.975, None)):
        grid = []
        for r in rows:
            zt = r[2].z - 0.004
            hi = zt if zhi is None else zhi
            pt = lambda z, r=r, zt=zt: V((r[2].x, r[2].y + 0.004 + (zt - z) * 0.35, z))
            grid.append([pt(hi), pt(zlo)])
        b.sheet(grid, (0, -0.006, 0), m["paint2"], m["paint2"], m["paint2"])
    for x in (-0.5, 0.0, 0.5):
        r = nearest(rows, x)
        zt = r[2].z - 0.004
        p0 = V((r[2].x, r[2].y + 0.012, zt))
        p1 = V((r[2].x, r[2].y + 0.012 + (zt - 0.79) * 0.35, 0.79))
        b.bar(p0, p1, 0.04, 0.006, m["paint2"], up=(0, 1, -0.35))
        bolts(b, k, q, [p0.lerp(p1, f) + V((0, 0.004, 0)) for f in (0.1, 0.45, 0.85)], (0, 1, 0.3))


# ---------------------------------------------------------------------------------------------- stacks (misc_f)
STX, STY = 0.93, -0.37  # stack centreline; the smoke bones sit at x +-0.92..0.98, y -0.41..-0.44, z 1.49..1.52


def stack_base(sx):
    """from under the cab floor out to the stack position (as the stock left stack's stub)."""
    return [V((sx * 0.80, STY, -0.32)), V((sx * 0.80, STY, -0.12)), V((sx * STX, STY, 0.02))]


def stack_clamps(b, k, q, sx, zs, r, x=STX, y=STY):
    m = k.m
    for z in zs:
        b.cyl((sx * x, y, z - 0.013), (sx * x, y, z + 0.013), r + 0.004, m["galv"], segs=S(14, q, 6), caps=False)
        wall = k.behind(sx * 0.78, z) or -0.22
        p0, p1 = V((sx * (x - r), y + 0.01, z)), V((sx * 0.78, wall - 0.003, z))
        d = (p1 - p0).normalized()
        b.bar(p0, p1, 0.03, 0.005, m["galv"], up=d.cross(V((0, 0, 1))))
        bolts(b, k, q, [p1 + V((0, -0.004, 0))], (0, -1, 0))


def stacks_straight(b, k, q):
    for sx in (-1, 1):
        pipe(b, k, q, stack_base(sx) + [V((sx * STX, STY, 1.50))], 0.05, cut=38)
        stack_clamps(b, k, q, sx, (0.55, 1.05), 0.05)


def stacks_raincap(b, k, q):
    m = k.m
    for sx in (-1, 1):
        r, top = 0.05, 1.47
        pipe(b, k, q, stack_base(sx) + [V((sx * STX, STY, top))], r)
        stack_clamps(b, k, q, sx, (0.55, 1.05), r)
        a = math.radians(24)
        hinge = V((sx * STX, STY - r - 0.006, top + 0.008))
        v = V((0, math.cos(a), math.sin(a)))
        rr = r + 0.012
        b.plate(circle(rr, S(16, q, 8)), hinge + v * rr, V((1, 0, 0)), v, 0.004, m["paint2"])
        b.cyl(hinge - V((0.028, 0, 0)), hinge + V((0.028, 0, 0)), 0.006, m["galv"], segs=S(8, q, 5))
        b.box(hinge - v * 0.022 + V((0, 0, 0.004)), (0.045, 0.03, 0.014), m["paint2"], rot=Matrix.Rotation(a, 4, "X"))
        for dx in (-0.02, 0.02):
            b.box(hinge + V((dx, 0.004, -0.02)), (0.005, 0.012, 0.035), m["paint2"])


def stacks_horns(b, k, q):
    flare = lambda t: 0.045 + 0.028 * max(0.0, (t - 0.86) / 0.14) ** 2
    for sx in (-1, 1):
        pts = stack_base(sx) + [V((sx * STX, STY, 0.78)), V((sx * 1.00, STY - 0.01, 1.04)), V((sx * 1.075, STY - 0.03, 1.26)),
                                V((sx * 1.03, STY - 0.04, 1.42)), V((sx * 0.95, -0.42, 1.52))]
        pipe(b, k, q, pts, flare, bend_r=0.12)
        stack_clamps(b, k, q, sx, (0.5,), 0.045)


def stacks_shotgun(b, k, q):
    m = k.m
    for sx in (-1, 1):
        b.tube(bend(stack_base(sx) + [V((sx * STX, STY, 0.2))], 0.09, S(6, q, 2)), 0.05, m["paint2"], segs=S(14, q, 6))
        b.cyl((sx * STX, STY, 0.17), (sx * STX, STY, 0.27), 0.052, m["paint2"], segs=S(14, q, 6), r1=0.075)
        for x, top, y_end in ((0.885, 1.47, STY - 0.01), (0.975, 1.53, STY - 0.04)):
            pipe(b, k, q, [V((sx * (STX + (x - STX) * 0.4), STY, 0.25)), V((sx * x, STY, 0.42)), V((sx * x, y_end, top))], 0.031,
                 cut=40, segs=12, bend_r=0.08)
        for z in (0.62, 1.12):
            for x in (0.885, 0.975):
                b.cyl((sx * x, STY, z - 0.012), (sx * x, STY, z + 0.012), 0.035, m["galv"], segs=S(12, q, 6), caps=False)
            b.box((sx * STX, STY, z), (0.09, 0.012, 0.024), m["galv"])
        stack_clamps(b, k, q, sx, (0.9,), 0.035, x=0.885)


def stacks_wrapped(b, k, q):
    m = k.m
    for sx in (-1, 1):
        r = 0.05
        pipe(b, k, q, stack_base(sx) + [V((sx * STX, STY, 1.40)), V((sx * STX, STY, 1.50)), V((sx * 0.94, -0.47, 1.50))], r,
             bend_r=0.07)
        b.tube([V((sx * STX, STY, 0.10)), V((sx * STX, STY, 0.96))], r + 0.006, m["wrap"], segs=S(14, q, 6))
        # perforated heat shield on the outside half, two band clamps
        n, a0 = S(10, q, 5), math.atan2(-0.6, sx * 1.0)
        arc = lambda z: [V((sx * STX, STY, z)) + V((math.cos(a0 + math.pi * (i / n - 0.5)), math.sin(a0 + math.pi * (i / n - 0.5)), 0)) * (r + 0.024)
                         for i in range(n + 1)]
        grid = [[a, c] for a, c in zip(arc(1.0), arc(1.34))]
        b.sheet(grid, (0.0001, 0, 0), m["mesh"], m["mesh"], edges=False)
        for z in (1.04, 1.30):
            b.cyl((sx * STX, STY, z - 0.012), (sx * STX, STY, z + 0.012), r + 0.028, m["galv"], segs=S(14, q, 6), caps=False)
        stack_clamps(b, k, q, sx, (0.55,), r + 0.006)


def stacks_trumpet(b, k, q):
    m = k.m
    for sx in (-1, 1):
        x, y = sx * STX, STY - 0.01
        b.tube(bend(stack_base(sx) + [V((x, STY, 1.25))], 0.09, S(6, q, 2)), 0.045, m["paint2"], segs=S(14, q, 6))
        n = S(8, q, 4)
        prof = lambda t: 0.044 + 0.072 * t ** 2.2
        pts = [V((x, y, 1.22 + 0.28 * i / n)) for i in range(n + 1)]
        outer = b.tube(pts, lambda t: prof(t), m["paint2"], segs=S(16, q, 8), caps=False)
        inn = b.tube(pts[n // 3:], lambda t: prof(1 / 3 + t * 2 / 3) - 0.004, m["rubber"], segs=S(16, q, 8), caps=False, flip=True)
        b.lens(pts[n // 3], (0, 0, 1), prof(1 / 3) - 0.004, m["rubber"], lambda u, v: (u * 0.05, v * 0.05), 255, segs=S(16, q, 8))
        b.bridge(outer[-1], inn[-1], m["paint2"], (0, 0, 1))
        if q >= 0.5:
            ring = [V((x, y, 1.50)) + V((math.cos(2 * math.pi * i / 24), math.sin(2 * math.pi * i / 24), 0)) * (prof(1) + 0.004) for i in range(24)]
            b.tube(ring, 0.006, m["paint2"], segs=6, closed=True)
        stack_clamps(b, k, q, sx, (0.55, 1.05), 0.045)


# ---------------------------------------------------------------------------------------------- cab guard (misc_h)
def cage_geom(k):
    zr = k.down(0.52, -0.06) or 1.1
    zf = k.down(0.50, -0.70) or 0.22
    top, foot = V((0, -0.22, zr + 0.025)), V((0, -0.70, zf + 0.012))
    return zr, zf, top, foot


def plane_y(k, z):
    _, _, top, foot = cage_geom(k)
    return foot.y + (z - foot.z) * (top.y - foot.y) / (top.z - foot.z)


def stays(b, k, q, x=0.52, r=0.022):
    m = k.m
    zr, zf, top, foot = cage_geom(k)
    for sx in (-1, 1):
        b.tube(bend([V((sx * x, -0.02, zr + 0.025)), V((sx * x, top.y, top.z)), V((sx * x, foot.y, foot.z))], 0.09, S(6, q, 2)),
               r, m["paint2"], segs=S(12, q, 6))
        foot_plate(b, k, q, sx * x, foot.y, zf)
        b.box((sx * x, -0.02, zr + 0.002), (0.06, 0.08, 0.004), m["paint2"])
        bolts(b, k, q, [V((sx * x, -0.02 + dy, zr + 0.004)) for dy in (-0.028, 0.028)], (0, 0, 1))


def gusset(b, k, q, j, u, v, s=0.07):
    if q >= 0.5:
        b.plate([(0, 0), (s, 0), (0, s)], j, u, v, 0.005, k.m["paint2"])


def cage_stock(b, k, q):
    """the stock cab guard rebuilt: bent backstays over the roof edge down to bolted rail feet, two cross tubes the
    jerry cans lean on, gussets, roof tabs."""
    m = k.m
    _, _, top, foot = cage_geom(k)
    stays(b, k, q)
    down = (foot - top).normalized()
    for z, dv in ((0.98, down), (0.52, -down)):
        y = plane_y(k, z)
        b.tube([V((-0.52, y, z)), V((0.52, y, z))], 0.019, m["paint2"], segs=S(12, q, 6))
        for sx in (-1, 1):
            gusset(b, k, q, V((sx * 0.5, y, z)), V((-sx, 0, 0)), dv)


def cage_lighthoop(b, k, q):
    m = k.m
    cage_stock(b, k, q)
    z7 = k.down(0.70, -0.08)
    hoop = [V((-0.70, -0.08, z7)), V((-0.70, -0.08, 1.36)), V((0.70, -0.08, 1.36)), V((0.70, -0.08, z7))]
    b.tube(bend(hoop, 0.10, S(6, q, 2)), 0.022, m["paint2"], segs=S(12, q, 6))
    for sx in (-1, 1):
        b.box((sx * 0.70, -0.08, z7 + 0.002), (0.06, 0.08, 0.004), m["paint2"])
        b.tube([V((sx * 0.64, -0.08, 1.33)), V((sx * 0.52, -0.21, k.down(0.52, -0.06) + 0.04))], 0.014, m["paint2"], segs=S(8, q, 5))
    for x, r, col in ((-0.36, 0.065, "clear"), (0.0, 0.08, "clear"), (0.36, 0.065, "clear")):
        stalk_lamp(b, k, q, V((x, -0.08, 1.36)), V((x, -0.08, 1.36 + r + 0.035)), (0, 1, -0.05), r, 0.08, col,
                   HEAD_L if x <= 0 else HEAD_R, housing="red" if x == 0 else "paint2")


def cage_headache(b, k, q):
    """headache rack behind the cans: posts on the rails, mesh panel, braced to the roof, two reversing work lamps."""
    m = k.m
    zr, zf, _, _ = cage_geom(k)
    y = -0.68
    sg = S(12, q, 6)
    b.tube(bend([V((-0.52, y, zf + 0.012)), V((-0.52, y, 1.34)), V((0.52, y, 1.34)), V((0.52, y, zf + 0.012))], 0.08, S(6, q, 2)),
           0.022, m["paint2"], segs=sg)
    b.tube([V((-0.52, y, 0.72)), V((0.52, y, 0.72))], 0.019, m["paint2"], segs=sg)
    b.sheet([[V((x, y, 1.31)), V((x, y, 0.74))] for x in (-0.5, 0.5)], (0, 0.002, 0), m["mesh"], m["mesh"], edges=False)
    for x in (-0.17, 0.17):
        b.bar((x, y + 0.004, 0.72), (x, y + 0.004, 1.34), 0.03, 0.005, m["paint2"], up=(0, 1, 0))
    for sx in (-1, 1):
        foot_plate(b, k, q, sx * 0.52, y, zf)
        b.tube([V((sx * 0.52, y, 1.28)), V((sx * 0.52, -0.06, zr + 0.022))], 0.015, m["paint2"], segs=S(8, q, 5))
        b.box((sx * 0.52, -0.06, zr + 0.002), (0.06, 0.08, 0.004), m["paint2"])
        lamp(b, k, q, V((sx * 0.30, y - 0.02, 1.40)), (0, -1, -0.1), 0.05, 0.06, "clear", REV_L if sx < 0 else REV_R, housing="rubber")
        b.box((sx * 0.30, y, 1.36), (0.03, 0.03, 0.03), m["paint2"])


def cage_exo(b, k, q):
    """outside cage: rear hoop off the step plates, side rails over the roof, front hoop down the A-pillars to the
    wings, backstays to the rails, two lamps up front."""
    m = k.m
    zr, zf, _, foot = cage_geom(k)
    sg, st = S(12, q, 6), S(6, q, 2)
    zs = [k.down(sx * 0.80, -0.29) or 0.07 for sx in (-1, 1)]
    zw = [k.down(sx * 0.74, 1.12) or 0.5 for sx in (-1, 1)]
    T = 1.27
    b.tube(bend([V((-0.80, -0.29, zs[0])), V((-0.80, -0.29, T)), V((0.80, -0.29, T)), V((0.80, -0.29, zs[1]))], 0.12, st), 0.022, m["paint2"], segs=sg)
    b.tube(bend([V((-0.74, 1.12, zw[0])), V((-0.84, 0.98, 0.82)), V((-0.80, 0.72, T)), V((0.80, 0.72, T)), V((0.84, 0.98, 0.82)),
                 V((0.74, 1.12, zw[1]))], 0.12, st), 0.022, m["paint2"], segs=sg)
    for i, sx in enumerate((-1, 1)):
        b.tube([V((sx * 0.80, -0.27, T)), V((sx * 0.80, 0.70, T))], 0.022, m["paint2"], segs=sg)
        b.tube([V((sx * 0.79, -0.31, T - 0.06)), V((sx * 0.52, foot.y, foot.z))], 0.02, m["paint2"], segs=sg)
        foot_plate(b, k, q, sx * 0.52, foot.y, zf)
        foot_plate(b, k, q, sx * 0.80, -0.29, zs[i], 0.08, 0.08)
        foot_plate(b, k, q, sx * 0.74, 1.12, zw[i], 0.08, 0.08)
        stalk_lamp(b, k, q, V((sx * 0.62, 0.72, T)), V((sx * 0.62, 0.74, T + 0.1)), (0, 1, -0.06), 0.07, 0.08, "clear",
                   HEAD_L if sx < 0 else HEAD_R)
    b.tube([V((-0.80, -0.29, 0.45)), V((0.80, -0.29, 0.45))], 0.019, m["paint2"], segs=sg)
    b.tube([V((-0.80, 0.22, T)), V((0.80, 0.22, T))], 0.019, m["paint2"], segs=sg)


# ---------------------------------------------------------------------------------------------- jerry cans (misc_i)
def can_axes(k):
    """up the guard plane, and `back`: perpendicular to it, away from the cab."""
    _, _, top, foot = cage_geom(k)
    up = (top - foot).normalized()
    return up, V((0, -up.z, up.y))


RAIL_OFF = 0.02  # hanger rails sit this far behind the guard plane; the cans rest against them


def rail_point(k, x, z):
    _, back = can_axes(k)
    return V((x, plane_y(k, z), z)) + back * RAIL_OFF


def can_rails(b, k, q):
    """two flat-bar hanger rails on stand-off brackets from the cab back wall: the cans hang on these, not on the
    cab guard, so every guard option (or none) still carries them."""
    m = k.m
    _, back = can_axes(k)
    for z in (0.98, 0.52):
        b.bar(rail_point(k, -0.47, z), rail_point(k, 0.47, z), 0.04, 0.006, m["paint2"], up=back)
        for x in (-0.44, 0.44):
            p = rail_point(k, x, z) - back * 0.003
            wy = k.behind(x, z) or -0.24
            b.bar(p, V((x, wy - 0.002, z)), 0.035, 0.006, m["paint2"], up=(1, 0, 0))
            bolts(b, k, q, [rail_point(k, x, z) + back * 0.003], back)


def jerrycan(b, k, q, x, w=0.345, d=0.165, h=0.47, mat="olive", handles=3, water=False):
    """can standing in a tray hung from the lower rail, leaning against both rails (NATO pattern: pressed X, seam
    flange, three handles, spout; water: rounded, one handle)."""
    m = k.m
    up, back = can_axes(k)
    X = V((1, 0, 0))
    gap = RAIL_OFF + 0.006  # can face just touching the rails
    base = V((x, plane_y(k, 0.56), 0.56)) + back * (gap + d / 2)
    c = base + up * h / 2
    if water:
        ch, n = 0.04, S(4, q, 2)
        outline = [(cx + math.cos(math.radians(a0 + 90 * i / n)) * ch, cy + math.sin(math.radians(a0 + 90 * i / n)) * ch)
                   for cx, cy, a0 in ((d / 2 - ch, w / 2 - ch, 0), (-d / 2 + ch, w / 2 - ch, 90), (-d / 2 + ch, -w / 2 + ch, 180),
                                      (d / 2 - ch, -w / 2 + ch, 270)) for i in range(n + 1)]
    else:
        ch = 0.02
        outline = [(-d / 2 + ch, -w / 2), (d / 2 - ch, -w / 2), (d / 2, -w / 2 + ch), (d / 2, w / 2 - ch), (d / 2 - ch, w / 2),
                   (-d / 2 + ch, w / 2), (-d / 2, w / 2 - ch), (-d / 2, -w / 2 + ch)]
    b.plate(outline, c, back, X, h, m[mat])  # body: outline across (back, X), extruded up
    ct = c + up * h / 2
    if q >= 0.5:
        if water:
            b.tube(bend([ct - X * w * 0.3, ct - X * w * 0.3 + up * 0.03, ct + X * w * 0.3 + up * 0.03, ct + X * w * 0.3], 0.012, 2),
                   0.006, m[mat], segs=6)
        else:
            for xi in ((-w / 3, 0, w / 3) if handles == 3 else (-w / 4, w / 4)):
                o, hw = ct + X * xi, d * 0.3
                b.tube(bend([o - back * hw, o - back * hw + up * 0.03, o + back * hw + up * 0.03, o + back * hw], 0.012, 2), 0.006,
                       m[mat], segs=6)
            for s in (1, -1):  # pressed X on both faces
                fc = c + back * (s * (d / 2 + 0.0015))
                for t in (1, -1):
                    b.bar(fc + X * (-w * 0.36) + up * (-t * h * 0.37), fc + X * (w * 0.36) + up * (t * h * 0.37), 0.024, 0.003, m[mat],
                          up=back)
            b.plate([(-w / 2 - 0.004, -h / 2 - 0.004), (w / 2 + 0.004, -h / 2 - 0.004), (w / 2 + 0.004, h / 2 + 0.004),
                     (-w / 2 - 0.004, h / 2 + 0.004)], c, X, up, 0.006, m[mat])  # seam flange round the edge
    sp = ct + X * (-w / 2 + 0.05) + back * (-d * 0.15)
    sd = (up * 0.7 - X * 0.5).normalized()
    b.cyl(sp - sd * 0.01, sp + sd * 0.03, 0.021, m[mat], segs=S(10, q, 6))
    b.cyl(sp + sd * 0.03, sp + sd * 0.05, 0.025, m["red" if water else "rubber"], segs=S(10, q, 6))
    # tray with an outer lip, two hangers up to the lower rail, rubber strap round the can
    e = 0.012
    b.plate([(-d / 2 - e, -w / 2 - e), (d / 2 + e, -w / 2 - e), (d / 2 + e, w / 2 + e), (-d / 2 - e, w / 2 + e)],
            base - up * 0.004, back, X, 0.006, m["paint2"])
    lip = base + back * (d / 2 + e) + up * 0.02
    b.plate([(-w / 2 - e, -0.024), (w / 2 + e, -0.024), (w / 2 + e, 0.024), (-w / 2 - e, 0.024)], lip, X, up, 0.006, m["paint2"])
    for s in (-1, 1):
        p = base - back * (d / 2 + e) + X * (s * w * 0.35)
        b.bar(p, rail_point(k, p.x, 0.52), 0.03, 0.005, m["paint2"], up=(1, 0, 0))
    strap = [(px + math.copysign(0.004, px), py + math.copysign(0.004, py)) for px, py in outline]
    b.plate(strap, c + up * h * 0.18, back, X, 0.03, m["rubber"])


def cans_none(b, k, q):
    can_rails(b, k, q)


def cans_nato(b, k, q):
    can_rails(b, k, q)
    for x in (-0.215, 0.215):
        jerrycan(b, k, q, x)


def cans_small(b, k, q):
    can_rails(b, k, q)
    for x, mat in zip((-0.345, -0.115, 0.115, 0.345), ("red", "olive", "olive", "red")):
        jerrycan(b, k, q, x, w=0.2, d=0.11, h=0.33, mat=mat, handles=2)


def cans_fuelwater(b, k, q):
    can_rails(b, k, q)
    jerrycan(b, k, q, -0.215, mat="red")
    jerrycan(b, k, q, 0.215, w=0.30, d=0.16, h=0.42, mat="blue", water=True)


# ---------------------------------------------------------------------------------------------- tools (misc_j)
TY = -0.31  # tools hang flat across the cab back, z 0.03..0.37 (as the stock shovel and axe)


def shovel(b, k, q, c, axis=V((1, 0, 0)), normal=V((0, -1, 0)), blade="galv"):
    m = k.m
    c, axis, normal = V(c), V(axis).normalized(), V(normal).normalized()
    perp = normal.cross(axis).normalized()
    b.plate([(0.12, -0.11), (0.12, 0.11), (-0.06, 0.105), (-0.12, 0.06), (-0.15, 0.0), (-0.12, -0.06), (-0.06, -0.105)],
            c, axis, perp, 0.003, m[blade], edge_mat=m["paint2"])
    sg = S(10, q, 6)
    b.cyl(c + axis * 0.11, c + axis * 0.24, 0.022, m["paint2"], segs=sg, r1=0.017)
    b.cyl(c + axis * 0.24, c + axis * 0.80, 0.016, m["wood"], segs=sg)
    e = c + axis * 0.80
    b.tube(bend([e, e + axis * 0.06 + perp * 0.045, e + axis * 0.15 + perp * 0.045, e + axis * 0.15 - perp * 0.045,
                 e + axis * 0.06 - perp * 0.045, e], 0.02, S(3, q, 1)), 0.009, m["paint2"], segs=S(6, q, 4))


def pickaxe(b, k, q, c, axis=V((1, 0, 0)), normal=V((0, -1, 0))):
    m = k.m
    c, axis, normal = V(c), V(axis).normalized(), V(normal).normalized()
    perp = normal.cross(axis).normalized()
    b.cyl(c, c + axis * 0.78, 0.018, m["wood"], segs=S(10, q, 6), r1=0.015)
    h = c + axis * 0.74
    pts = [h - perp * 0.2 - axis * 0.035, h - perp * 0.1, h, h + perp * 0.1, h + perp * 0.2 - axis * 0.035]
    b.tube(pts, lambda t: 0.019 * (1 - abs(2 * t - 1) * 0.8), m["paint2"], segs=S(8, q, 5))
    b.cyl(h - axis * 0.03, h + axis * 0.03, 0.026, m["paint2"], segs=S(10, q, 6))


def tool_clamps(b, k, q, xs, zs, y=TY - 0.07):
    """brackets off the cab back wall with a rubber strap across the outside of the tools."""
    m = k.m
    for x in xs:
        wall = k.behind(x, 0.3) or -0.25
        for z in zs:
            b.bar((x, wall - 0.002, z), (x, y, z), 0.03, 0.005, m["paint2"], up=(1, 0, 0))
        b.bar((x, y, zs[0]), (x, y, zs[-1]), 0.035, 0.004, m["rubber"], up=(0, 1, 0))


def tools_pick(b, k, q):
    shovel(b, k, q, (-0.47, TY, 0.24))
    pickaxe(b, k, q, (0.48, TY - 0.045, 0.2), axis=(-1, 0, 0))
    tool_clamps(b, k, q, (-0.15, 0.22), (0.1, 0.27))


def ladder(b, k, q, c, length=0.95, width=0.26, mat="galv"):
    m = k.m
    c = V(c)
    for s in (-1, 1):
        b.box(c + V((0, 0, s * width / 2)), (length, 0.02, 0.03), m[mat])
    n = S(10, q, 4)
    for i in range(n):
        x = -length / 2 + 0.04 + (length - 0.08) * i / (n - 1)
        b.cyl(c + V((x, 0, -width / 2)), c + V((x, 0, width / 2)), 0.011, m[mat], segs=S(8, q, 4), caps=False)


def tools_ladders(b, k, q):
    ladder(b, k, q, (-0.06, TY + 0.01, 0.18))
    ladder(b, k, q, (0.05, TY - 0.03, 0.215), mat="olive")
    tool_clamps(b, k, q, (-0.36, 0.30), (0.04, 0.36))


def tools_hilift(b, k, q):
    m = k.m
    x, y = 0.64, -0.31
    b.box((x, y, 0.55), (0.05, 0.018, 1.0), m["red"])
    b.box((x, y, 0.055), (0.12, 0.09, 0.014), m["red"])
    b.box((x, y - 0.02, 0.50), (0.075, 0.05, 0.16), m["galv"])
    b.cyl((x + 0.02, y - 0.05, 0.50), (x + 0.02, y - 0.05, 0.98), 0.013, m["galv"], segs=S(8, q, 5))
    b.box((x, y, 1.06), (0.06, 0.03, 0.03), m["red"])
    for z in (0.2, 0.9):
        wall = k.behind(x, z) or -0.23
        b.bar((x, wall - 0.002, z), (x, y - 0.012, z), 0.07, 0.005, m["paint2"], up=(0, 0, 1))
        b.bar((x - 0.035, y - 0.012, z), (x + 0.035, y - 0.012, z), 0.03, 0.005, m["rubber"], up=(0, 1, 0))
    shovel(b, k, q, (-0.47, TY, 0.22))
    tool_clamps(b, k, q, (-0.15, 0.2), (0.12, 0.3))


# ---------------------------------------------------------------------------------------------- skull (misc_d)
def horn_roots(k):
    if "roots" not in k._cache:
        o = k.stock["skull"]
        me = o.sz_lods.get_lod(LODLevel.VERYHIGH).mesh or o.data
        hm = [i for i, mt in enumerate(me.materials) if mt and mt.name.startswith("goat_skull_1")]
        roots = {}
        for sx in (-1, 1):
            vs = {v for p in me.polygons if p.material_index in hm and p.center.x * sx > 0 for v in p.vertices}
            co = [me.vertices[i].co for i in vs]
            zmin = min(c.z for c in co)
            low = [c for c in co if c.z < zmin + 0.03]
            roots[sx] = sum(low, V()) / len(low)
        k._cache["roots"] = roots
    return k._cache["roots"]


def horn(b, k, q, pts, r0, r1=0.004):
    b.tube(bend(pts, 0.08, S(5, q, 2)), lambda t: r1 + (r0 - r1) * (1 - t) ** 0.85, k.m["horn"], segs=S(12, q, 6))


def skull_longhorn(b, k, q):
    for sx, R in horn_roots(k).items():
        X = V((sx, 0, 0))
        R = R - V((0, 0, 0.02))
        horn(b, k, q, [R, R + X * 0.10 + V((0, 0.02, 0.02)), R + X * 0.26 + V((0, 0.04, 0.03)), R + X * 0.42 + V((0, 0.07, 0.10)),
                       R + X * 0.52 + V((0, 0.10, 0.22)), R + X * 0.55 + V((0, 0.12, 0.31))], 0.036)


def skull_ram(b, k, q):
    for sx, R in horn_roots(k).items():
        X, F, U = V((sx, 0, 0)), V((0, 1, 0)), V((0, 0, 1))
        rho0, n, span = 0.10, S(24, q, 10), 1.6 * math.pi
        C = R - V((0, 0, 0.02)) + X * rho0
        pts = []
        for i in range(n + 1):
            th = span * i / n
            rho = rho0 * (1 - 0.35 * th / (2 * math.pi))
            pts.append(C + (X * -math.cos(th) + U * math.sin(th)) * rho + F * (0.09 * th / (2 * math.pi)) + X * (0.03 * th / span))
        b.tube(pts, lambda t: 0.042 * (1 - t) + 0.008, k.m["horn"], segs=S(12, q, 6))


def skull_broken(b, k, q):
    """stock skull, right horn snapped off: horn faces above the break deleted, the hole capped in bone."""
    bm, me = b.bm, b.me
    hm = {i for i, mt in enumerate(me.materials) if mt and mt.name.startswith("goat_skull_1")}
    R = horn_roots(k)[1]
    cut = R.z + 0.13
    kill = [f for f in bm.faces if f.material_index in hm and f.calc_center_median().x > 0 and f.calc_center_median().z > cut]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    edges = [e for e in bm.edges if e.is_boundary and all(v.co.x > 0 and v.co.z > cut - 0.06 for v in e.verts)]
    res = bmesh.ops.holes_fill(bm, edges=edges, sides=0)
    bone = b.mat_slot(k.m["bone"])
    for f in res["faces"]:
        f.material_index = bone


def skull_spikes(b, k, q):
    """a jagged cut plate behind the stock skull with rebar spikes round the top."""
    m = k.m
    yg = grille_face(0.0) + 0.023
    c = V((0, yg, 0.32))
    b.plate(circle(0.2, S(18, q, 10), jag=0.14), c, V((1, 0, 0)), V((0, 0, 1)), 0.006, m["paint2"])
    for i in range(S(9, q, 5)):
        a = math.radians(-30 + 240 * i / (S(9, q, 5) - 1))
        d = V((math.cos(a), 0, math.sin(a)))
        b.cyl(c + d * 0.15 + V((0, 0.006, 0)), c + d * 0.34 + V((0, 0.03, 0)), 0.011, m["paint2"], segs=S(6, q, 4), r1=0.002)
    bolts(b, k, q, [c + V((sx * 0.16, 0.004, -0.1)) for sx in (-1, 1)], (0, 1, 0))


def chain_paths(k):
    """the stock chain as polylines: link-island centres ordered nearest-neighbour, split where they jump."""
    if "chains" in k._cache:
        return k._cache["chains"]
    o = k.stock["chains"]
    me = o.sz_lods.get_lod(LODLevel.VERYHIGH).mesh or o.data
    bm = bmesh.new()
    bm.from_mesh(me)
    seen, cents = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        st, vs = [f], set()
        seen.add(f.index)
        while st:
            g = st.pop()
            vs.update(g.verts)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        st.append(h)
        cents.append(sum((v.co for v in vs), V()) / len(vs))
    bm.free()
    pts = []
    for c in cents:
        if all((c - p).length > 0.015 for p in pts):
            pts.append(c)
    left = set(range(len(pts)))
    cur = min(left, key=lambda i: (pts[i].x, pts[i].z))
    order = [cur]
    left.discard(cur)
    while left:
        cur = min(left, key=lambda i: (pts[i] - pts[order[-1]]).length)
        left.discard(cur)
        order.append(cur)
    paths, run = [], [pts[order[0]]]
    for i in order[1:]:
        if (pts[i] - run[-1]).length > 0.09:
            paths.append(run)
            run = []
        run.append(pts[i])
    paths.append(run)
    out = []
    for p in paths:
        if len(p) < 4:
            continue
        for _ in range(2):
            p = [p[0]] + [(p[i - 1] + p[i] * 2 + p[i + 1]) / 4 for i in range(1, len(p) - 1)] + [p[-1]]
        out.append(p)
    k._cache["chains"] = out
    return out


def frames(pts):
    """parallel-transported (tangent, normal) along a polyline."""
    tans = [(pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized() for i in range(len(pts))]
    u = geo.frame(tans[0])[0]
    out = []
    for i, t in enumerate(tans):
        if i:
            u = (tans[i - 1].rotation_difference(t) @ u).normalized()
        out.append((t, u))
    return out


def chains_heavy(b, k, q):
    for path in chain_paths(k):
        if q < 0.5:  # LOW: links don't read at that distance; a thin square tube along the chain does
            b.tube(resample(path, 0.10), 0.018, k.m["paint2"], segs=4)
            continue
        pts = resample(path, 0.052)
        for i, (p, (t, u)) in enumerate(zip(pts, frames(pts))):
            up = u if i % 2 else t.cross(u)
            b.link(p, t, up, k.m["paint2"], length=0.075, width=0.045, wire=0.0085, segs=6 if q >= 1 else 3,
                   steps=3 if q >= 1 else 2)


def chains_rope(b, k, q):
    for path in chain_paths(k):
        b.tube(resample(path, 0.035 / max(q, 0.25)), 0.014, k.m["wrap"], segs=S(8, q, 5))


def roof_top(k, y0, y1, x=0.66):
    """the roof's highest point under a rack from y0 to y1 and -x to x (horns and cab lights are off under one)."""
    return max(k.down(x * i / 4, y0 + (y1 - y0) * j / 4) or 1.12 for i in range(-4, 5) for j in range(5))


def basket(b, k, q, y0=-0.10, y1=0.64):
    """a tube roof basket on a mesh floor, 3 cm clear of the roof on four short legs. Returns its floor height."""
    m = k.m
    z = roof_top(k, y0, y1) + 0.045
    sg, st = S(10, q, 5), S(4, q, 2)
    corners = [V((-0.68, y0, z)), V((0.68, y0, z)), V((0.68, y1, z)), V((-0.68, y1, z))]
    b.tube(loop_path(corners, 0.06, st), 0.016, m["paint2"], segs=sg, closed=True)
    b.tube(loop_path([c + V((0, 0, 0.09)) for c in corners], 0.06, st), 0.013, m["paint2"], segs=sg, closed=True)
    for c in corners + [V((0, y0, z)), V((0, y1, z)), V((-0.68, (y0 + y1) / 2, z)), V((0.68, (y0 + y1) / 2, z))]:
        cc = V((max(-0.65, min(0.65, c.x)), max(y0 + 0.03, min(y1 - 0.03, c.y)), z))
        b.cyl(cc, cc + V((0, 0, 0.09)), 0.009, m["paint2"], segs=S(6, q, 4), caps=False)
    b.sheet([[V((x, y0 + 0.02, z - 0.004)), V((x, y1 - 0.02, z - 0.004))] for x in (-0.66, 0.66)], (0, 0, -0.002), m["mesh"], m["mesh"],
            edges=False)
    for x in (-0.33, 0.0, 0.33):
        b.bar((x, y0, z - 0.012), (x, y1, z - 0.012), 0.03, 0.006, m["paint2"])
    for sx in (-1, 1):
        for y in (y0 + 0.08, y1 - 0.08):
            zr = k.down(sx * 0.64, y)
            b.cyl((sx * 0.64, y, zr), (sx * 0.64, y, z - 0.01), 0.014, m["paint2"], segs=S(8, q, 5))
            b.box((sx * 0.64, y, zr + 0.002), (0.05, 0.07, 0.004), m["paint2"])
    return z


def tyre(b, k, q, c, axis, r=0.34, w=0.17, rim=0.2):
    m = k.m
    p = [(rim, -w / 2 + 0.01), (r - 0.035, -w / 2), (r, -w / 2 + 0.035), (r, w / 2 - 0.035), (r - 0.035, w / 2), (rim, w / 2 - 0.01)]
    b.revolve(p, c, axis, m["rubber"], segs=S(24, q, 10), mats=[m["rubber"], m["rubber"], m["tyre"], m["rubber"], m["rubber"]])
    a = V(axis).normalized()
    for s in (1, -1):  # dished wheel faces; the profile runs inward on both sides so the faces point out
        prof = [(rim, 0), (rim * 0.55, s * 0.02), (0.06, s * 0.03), (0.0, s * 0.03)]
        b.revolve(prof if s > 0 else prof[::-1], V(c) + a * (s * (w / 2 - 0.02)), a, m["galv"], segs=S(16, q, 8))


def roof_basket(b, k, q):
    basket(b, k, q)


def roof_spare(b, k, q):
    z = basket(b, k, q)
    tyre(b, k, q, V((0.22, 0.27, z + 0.09)), (0, 0, 1))
    up, X = V((0, 0, 1)), V((1, 0, 0))
    m = k.m
    c = V((-0.42, 0.27, z + 0.085))  # a red can lying in the basket
    b.plate([(-0.17, -0.235), (0.17, -0.235), (0.17, 0.235), (-0.17, 0.235)], c, X, V((0, 1, 0)), 0.165, m["red"])
    for s in (-1, 1):  # ratchet straps over the tyre
        b.bar((0.22 + s * 0.12, -0.08, z + 0.178), (0.22 + s * 0.12, 0.62, z + 0.178), 0.03, 0.004, m["canvas"])


def roof_searchlights(b, k, q):
    m = k.m
    y = 0.50
    z = roof_top(k, y - 0.03, y + 0.03, 0.62) + 0.05  # the bar on short posts
    for sx in (-1, 1):
        zr = k.down(sx * 0.60, y)
        b.cyl((sx * 0.60, y, zr), (sx * 0.60, y, z), 0.015, m["paint2"], segs=S(8, q, 5))
        b.box((sx * 0.60, y, zr + 0.002), (0.05, 0.07, 0.004), m["paint2"])
    b.tube([V((-0.62, y, z)), V((0.62, y, z))], 0.018, m["paint2"], segs=S(10, q, 5))
    for x, r, col, hs in ((-0.38, 0.085, "clear", "galv"), (0.02, 0.06, "amber", "paint2"), (0.38, 0.075, "clear", "red")):
        stalk_lamp(b, k, q, V((x, y, z)), V((x, y + 0.02, z + r + 0.04)), (0, 1, -0.06), r, r * 1.2, col, HEAD_L if x < 0 else HEAD_R, housing=hs)


# ---------------------------------------------------------------------------------------------- roof horns (misc_l) and cab lights (misc_m)
# The stock pair of chrome air horns (x +-.37, y .05-.56) and the five amber clearance lights (x 0, +-.22, +-.50 at
# y ~.2-.48) are split off the bodyshell onto their own bones; these replace them.
HORN_MOUNTS = [(sx * 0.37, y) for sx in (-1, 1) for y in (0.03, 0.405)]
MARKERS = [(0.0, 0.37), (-0.22, 0.36), (0.22, 0.36), (-0.50, 0.30), (0.50, 0.30)]


def trumpet(b, k, q, base, axis, L, r0, r1, mat="chrome"):
    """air-horn trumpet from `base` along `axis`: closed throat flaring (cubic) to an open bell, sooty inside."""
    n = S(8, q, 4)
    out = [(r0 + (r1 - r0) * (i / n) ** 3, L * i / n) for i in range(n + 1)]
    inn = [(r - 0.004, h) for r, h in reversed(out[n // 2:])]
    prof = [(0.0, 0.0)] + out + inn + [(0.0, inn[-1][1])]
    b.revolve(prof, base, axis, k.m[mat], segs=S(16, q, 8),
              mats=[k.m[mat]] * (n + 2) + [k.m["rubber"]] * len(inn))


def plugs(b, k, pts):
    """the holes an unbolted part leaves, welded up and painted over: flat body-colour discs 1 mm proud of the roof."""
    for x, y in pts:
        z = k.down(x, y) or 1.12
        b.cyl((x, y, z - 0.002), (x, y, z + 0.001), 0.008, k.m["paint"], segs=8)


def horns_none(b, k, q):
    """horns unbolted, their bolt holes plugged."""
    plugs(b, k, [(x + dx, y) for x, y in HORN_MOUNTS for dx in (-0.018, 0.018)])


def horns_train(b, k, q):
    """three-chime train horn: staggered bells on a manifold across the roof, two bolted stands."""
    m = k.m
    zr = k.down(0.0, 0.10) or 1.13
    zm = zr + 0.075
    b.cyl((-0.17, 0.06, zm), (0.17, 0.06, zm), 0.026, m["chrome"], segs=S(12, q, 6))  # manifold
    for x, L, r1 in ((-0.11, 0.30, 0.048), (0.0, 0.40, 0.056), (0.11, 0.24, 0.042)):
        trumpet(b, k, q, V((x, 0.06, zm)), (0, 1, 0.04), L, 0.018, r1)
    for sx in (-1, 1):
        b.bar((sx * 0.13, 0.06, zr), (sx * 0.13, 0.06, zm), 0.04, 0.006, m["paint2"], up=(1, 0, 0))
        b.box((sx * 0.13, 0.06, zr + 0.002), (0.05, 0.07, 0.004), m["paint2"])
        bolts(b, k, q, [V((sx * 0.13, 0.06 + dy, zr + 0.004)) for dy in (-0.022, 0.022)], (0, 0, 1))


def horns_ship(b, k, q):
    """one big ship's horn off a scrapyard: long throat on two saddle clamps, driver side (clear of the cab
    lights at x -.22 / -.50)."""
    m = k.m
    x, L, r1 = -0.36, 0.50, 0.082
    zr = min(k.down(x, y) or 1.1 for y in (0.0, 0.3, 0.46))
    zc = zr + r1 + 0.012
    trumpet(b, k, q, V((x, -0.04, zc)), (0, 1, 0), L, 0.022, r1, mat="paint2")
    for y in (0.06, 0.30):
        z = k.down(x, y) or zr
        b.cyl((x, y - 0.015, zc), (x, y + 0.015, zc), 0.03, m["galv"], segs=S(10, q, 6), caps=False)
        b.bar((x, y, z), (x, y, zc - 0.026), 0.04, 0.006, m["paint2"], up=(0, 1, 0))
        foot_plate(b, k, q, x, y, z, 0.07, 0.05)


def markers_none(b, k, q):
    """cab lights taken off, their holes plugged."""
    plugs(b, k, [(x + dx, y) for x, y in MARKERS for dx in (-0.02, 0.02)])


def markers_bullet(b, k, q):
    """four amber bullet lamps on posts at the outer stock positions; the middle is left clear (for the train
    horns). They glow with the headlights."""
    m = k.m
    for x, y in MARKERS[1:]:
        z = k.down(x, y) or 1.12
        foot_plate(b, k, q, x, y, z, 0.05, 0.05)
        c = V((x, y + 0.02, z + 0.06))
        stalk_lamp(b, k, q, V((x, y, z + 0.01)), c, (0, 1, 0.05), 0.026, 0.05, "amber", HEAD_L if x < 0 else HEAD_R,
                   housing="galv")


def dome_lens(b, c, n, r, h, mat, colour, light, segs, rings):
    """lens dome (half ellipsoid, radius r, height h) on a disc at c facing n; UVs in that colour's lamp cell."""
    u, v = geo.frame(V(n).normalized())
    uv = cell(colour)
    P = lambda i, a: V(c) + (u * math.cos(a) + v * math.sin(a)) * r * math.cos(math.pi / 2 * i / rings) + \
        V(n).normalized() * h * math.sin(math.pi / 2 * i / rings)
    UV = lambda i, a: uv(math.cos(a) * math.cos(math.pi / 2 * i / rings), math.sin(a) * math.cos(math.pi / 2 * i / rings))
    for i in range(rings):
        for j in range(segs):
            a0, a1 = 2 * math.pi * j / segs, 2 * math.pi * (j + 1) / segs
            if i == rings - 1:
                b.face([P(i, a0), P(i, a1), P(rings, 0)], [UV(i, a0), UV(i, a1), UV(rings, 0)], mat, light, smooth=True)
            else:
                b.face([P(i, a0), P(i, a1), P(i + 1, a1), P(i + 1, a0)], [UV(i, a0), UV(i, a1), UV(i + 1, a1), UV(i + 1, a0)],
                       mat, light, smooth=True)


def markers_beacon(b, k, q):
    """amber rescue beacon on a plate at the back of the roof, wire guard over it (flashes with the left indicator /
    hazards)."""
    m = k.m
    x, y = 0.0, -0.07
    zr = k.down(x, y) or 1.12
    b.box((x, y, zr + 0.004), (0.16, 0.16, 0.008), m["paint2"])
    bolts(b, k, q, [V((x + dx, y + dy, zr + 0.008)) for dx in (-0.06, 0.06) for dy in (-0.06, 0.06)], (0, 0, 1))
    c = V((x, y, zr + 0.008))
    b.cyl(c, c + V((0, 0, 0.035)), 0.062, m["rubber"], segs=S(16, q, 8))
    dome_lens(b, c + V((0, 0, 0.035)), (0, 0, 1), 0.055, 0.09, m["lens"], "amber", 7, S(16, q, 8), S(4, q, 2))
    if q >= 0.5:
        for a in (0, math.pi / 3, 2 * math.pi / 3):
            d = V((math.cos(a), math.sin(a), 0))
            pts = [c + d * 0.068 + V((0, 0, 0.03)), c + d * 0.068 + V((0, 0, 0.11)), c + V((0, 0, 0.145)),
                   c - d * 0.068 + V((0, 0, 0.11)), c - d * 0.068 + V((0, 0, 0.03))]
            b.tube(bend(pts, 0.03, 3), 0.004, m["galv"], segs=6)


# ---------------------------------------------------------------------------------------------- sides (VMT_SKIRT)
def saddle_tanks(b, k, q):
    m = k.m
    for sx in (-1, 1):
        zb = min(k.up(sx * 0.80, y) or -0.34 for y in (0.1, 0.5, 0.9))
        c0, L, r = V((sx * 0.80, 0.05, zb - 0.11)), 0.90, 0.10
        prof = [(0, 0), (0.09, 0.006), (r - 0.004, 0.028), (r, 0.05), (r, L - 0.05), (r - 0.004, L - 0.028), (0.09, L - 0.006), (0, L)]
        b.revolve(prof, c0, (0, 1, 0), m["galv"], segs=S(18, q, 8))
        for y in (0.22, 0.78):
            c = c0 + V((0, y, 0))
            b.cyl(c - V((0, 0.015, 0)), c + V((0, 0.015, 0)), r + 0.004, m["paint2"], segs=S(18, q, 8), caps=False)
            b.bar(c + V((-sx * 0.02, 0, r)), V((c.x - sx * 0.02, c.y, zb + 0.01)), 0.03, 0.006, m["paint2"], up=(0, 1, 0))
        cap = c0 + V((sx * r * 0.62, L * 0.3, r * 0.62))
        n = V((sx, 0, 1)).normalized()
        b.cyl(cap - n * 0.01, cap + n * 0.025, 0.035, m["galv"], segs=S(10, q, 6))
        b.cyl(cap + n * 0.025, cap + n * 0.04, 0.04, m["rubber"], segs=S(10, q, 6))


def rock_sliders(b, k, q):
    m = k.m
    for sx in (-1, 1):
        zc = min(k.up(sx * 0.80, y) or -0.34 for y in (0.1, 0.5, 0.9))
        z = zc - 0.06
        b.tube(bend([V((sx * 0.72, -0.30, z + 0.02)), V((sx * 0.93, -0.22, z)), V((sx * 0.93, 1.02, z)), V((sx * 0.72, 1.10, z + 0.02))],
                    0.08, S(5, q, 2)), 0.024, m["paint2"], segs=S(12, q, 6))
        for y in (0.05, 0.45, 0.85):
            b.cyl((sx * 0.93, y, z), (sx * 0.62, y, zc + 0.01), 0.018, m["paint2"], segs=S(8, q, 5))


def running_boards(b, k, q):
    """plank step boards under the doors: two planks on angle-iron brackets, a galvanised nosing strip."""
    m = k.m
    y0, y1 = -0.18, 0.98
    for sx in (-1, 1):
        zc = min(k.up(sx * 0.80, y) or -0.34 for y in (0.1, 0.5, 0.9))
        zb = zc - 0.07  # board top
        for x in (0.815, 0.935):
            b.box((sx * x, (y0 + y1) / 2, zb - 0.0175), (0.112, y1 - y0, 0.035), m["wood"])
        b.bar((sx * 0.995, y0, zb - 0.02), (sx * 0.995, y1, zb - 0.02), 0.045, 0.006, m["galv"], up=(1, 0, 0))
        for y in (y0 + 0.08, (y0 + y1) / 2, y1 - 0.08):
            b.bar((sx * 0.99, y, zb - 0.04), (sx * 0.74, y, zb - 0.04), 0.04, 0.006, m["paint2"], up=(0, 0, 1))
            b.bar((sx * 0.76, y, zb - 0.04), (sx * 0.62, y, zc + 0.005), 0.04, 0.006, m["paint2"], up=(0, 0, 1))
            if q >= 0.5:
                bolts(b, k, q, [V((sx * x, y, zb)) for x in (0.815, 0.935)], (0, 0, 1), r=0.007)


# ---------------------------------------------------------------------------------------------- mud flaps (VMT_BUMPER_R)
def mud_flaps(belt):
    def part(b, k, q):
        m = k.m
        for sx in (-1, 1):
            y = -1.42
            zt = -0.02
            b.tube(bend([V((sx * 0.48, y, 0.06)), V((sx * 1.12, y, 0.06)), V((sx * 1.12, y, zt))], 0.05, S(4, q, 2)), 0.016, m["paint2"],
                   segs=S(8, q, 5))
            th = 0.014 if belt else 0.008
            bot = -0.60 if belt else -0.56
            b.box((sx * 0.91, y - 0.02, (zt + bot) / 2), (0.44, th, zt - bot), m["rubber"])
            b.box((sx * 0.91, y - 0.02 - th / 2 - 0.003, zt - 0.02), (0.44, 0.006, 0.03), m["galv"])
            if belt:
                for z in (-0.18, -0.38):
                    b.box((sx * 0.91, y - 0.02 - th / 2 - 0.002, z), (0.44, 0.004, 0.012), m["rubber"])
            else:
                b.box((sx * 0.91, y - 0.02 - th / 2 - 0.004, bot + 0.025), (0.42, 0.008, 0.03), m["galv"])
            bolts(b, k, q, [V((sx * (0.91 + d), y - 0.02 - th / 2 - 0.006, zt - 0.02)) for d in (-0.15, -0.05, 0.05, 0.15)], (0, -1, 0))
    return part


# ---------------------------------------------------------------------------------------------- hood (bone bonnet)
def blower(b, k, q):
    m = k.m
    y = 1.72
    h = k.down(0.0, y)
    b.box((0, y, h + 0.012), (0.26, 0.42, 0.02), m["paint2"])
    b.box((0, y, h + 0.085), (0.21, 0.36, 0.13), m["galv"])
    if q >= 0.5:
        for i in range(6):
            for sx in (-1, 1):
                b.box((sx * 0.108, y - 0.15 + i * 0.06, h + 0.085), (0.012, 0.012, 0.12), m["galv"])
    b.box((0, y + 0.19, h + 0.09), (0.23, 0.025, 0.15), m["paint2"])
    p = V((0, y + 0.225, h + 0.10))
    b.cyl(p - V((0, 0.02, 0)), p + V((0, 0.025, 0)), 0.062, m["paint2"], segs=S(16, q, 8))
    b.bar(p + V((0, 0.003, 0.06)), V((0, y + 0.29, h + 0.005)), 0.035, 0.008, m["rubber"], up=(0, 1, 0))
    b.bar(p + V((0, 0.003, -0.06)), V((0, y + 0.30, h - 0.02)), 0.035, 0.008, m["rubber"], up=(0, 1, 0))
    # scoop with butterflies
    s = V((0, y + 0.02, h + 0.215))
    b.box(s, (0.20, 0.22, 0.10), m["paint2"], skip=("+y",))
    b.quad([s + V((-0.095, 0.09, -0.045)), s + V((0.095, 0.09, -0.045)), s + V((0.095, 0.09, 0.045)), s + V((-0.095, 0.09, 0.045))],
           [(0, 0), (1, 0), (1, 1), (0, 1)], m["rubber"])
    for sx in (-1, 1):
        b.box(s + V((sx * 0.099, 0.105, 0)), (0.006, 0.03, 0.1), m["paint2"])
    b.box(s + V((0, 0.105, 0.048)), (0.2, 0.03, 0.006), m["paint2"])
    b.box(s + V((0, 0.105, -0.048)), (0.2, 0.03, 0.006), m["paint2"])
    for z in (-0.02, 0.02):
        b.box(s + V((0, 0.095, z)), (0.19, 0.004, 0.012), m["galv"])
    bolts(b, k, q, [V((sx * 0.115, y + sy * 0.19, h + 0.022)) for sx in (-1, 1) for sy in (-1, 1)], (0, 0, 1))


def hood_scoop(b, k, q):
    m = k.m
    y0, y1 = 1.45, 1.98
    n = S(6, q, 3)
    rows = []
    for i in range(n + 1):
        x = -0.17 + 0.34 * i / n
        rows.append([V((x, y0, k.down(x, y0) + 0.004)), V((x, y1, k.down(x, y1) + 0.12))])
    b.sheet(rows, (0, 0, -0.004), m["paint"], m["paint2"], m["paint2"])
    for r in (rows[0], rows[-1]):
        x = r[0].x
        zf = k.down(x, y1) + 0.004
        b.plate([(0, 0), (y1 - y0, 0), (y1 - y0, r[1].z - zf + 0.0)], V((x, y0, r[0].z)), V((0, 1, 0)), V((0, 0, 1)), 0.004, m["paint2"])
    zf = k.down(0, y1)
    b.sheet([[V((x, y1 - 0.01, zf + 0.008)), V((x, y1 - 0.01, zf + 0.115))] for x in (-0.165, 0.165)], (0, -0.002, 0), m["mesh"],
            m["mesh"], edges=False)
    b.quad([V((-0.165, y1 - 0.08, zf + 0.006)), V((0.165, y1 - 0.08, zf + 0.006)), V((0.165, y1 - 0.08, zf + 0.10)),
            V((-0.165, y1 - 0.08, zf + 0.10))], [(0, 0), (1, 0), (1, 1), (0, 1)], m["rubber"])
    bolts(b, k, q, [r[0] + V((0, 0.03, 0.004)) for r in rows[::2]], (0, 0, 1))


# ---------------------------------------------------------------------------------------------- door armour
def door_plate(sx):
    def part(b, k, q):
        m = k.m
        ny, nz = S(8, q, 3), S(6, q, 3)
        y0, y1, z0, z1 = -0.02, 0.74, -0.28, 0.22
        grid = []
        for i in range(ny + 1):
            y = y0 + (y1 - y0) * i / ny
            col = []
            for j in range(nz + 1):
                z = z1 - (z1 - z0) * j / nz
                x = k.side(sx, y, z) or sx * 0.87
                col.append(V((x + sx * 0.006, y, z)))
            grid.append(col)
        b.sheet(grid, (-sx * 0.006, 0, 0), m["paint2"], m["paint2"], m["paint2"])
        if q >= 0.5:
            for i in (0, ny):
                for j in range(nz + 1):
                    b.bolt(grid[i][j] + V((0, 0.02 if i == 0 else -0.02, 0)), (sx, 0, 0), m["galv"])
            for j in (0, nz):
                for i in range(1, ny):
                    b.bolt(grid[i][j] + V((0, 0, -0.02 if j == 0 else 0.02)), (sx, 0, 0), m["galv"])
        if sx < 0:  # driver's side carries a patch over an old hole
            g = grid[ny // 2][nz // 2]
            b.box(g + V((sx * 0.004, -0.05, 0.02)), (0.006, 0.16, 0.12), m["olive"])
    return part


def window_bars(sx):
    """riot-guard bars over the door window: a rod frame round the opening (glass y 0.05-0.71, z 0.59-0.89, front
    top corner cut back along the A-pillar), vertical rods, a flat cross bar, bolted tabs."""
    def part(b, k, q):
        m = k.m
        y0, y1, yc, z0, z1, zc = 0.015, 0.74, 0.625, 0.56, 0.925, 0.72
        top = lambda y: z1 if y <= yc else z1 + (zc - z1) * (y - yc) / (y1 - yc)
        on = lambda y, z, off=0.022: V(((k.side(sx, y, z) or sx * 0.82) + sx * off, y, z))
        sg = S(8, q, 4)
        frame = [on(p.y, p.z) for p in loop_path([(0, y0, z0), (0, y1, z0), (0, y1, zc), (0, yc, z1), (0, y0, z1)], 0.05, S(4, q, 2))]
        b.tube(frame, 0.011, m["paint2"], segs=sg, closed=True)
        n = S(9, q, 4)
        for i in range(1, n):
            y = y0 + (y1 - y0) * i / n
            b.cyl(on(y, z0 + 0.005), on(y, top(y) - 0.005), 0.0065, m["galv"], segs=S(6, q, 4), caps=False)
        b.bar(on(y0 + 0.01, 0.74, 0.03), on(y1 - 0.01, 0.74, 0.03), 0.03, 0.006, m["paint2"], up=(sx, 0, 0))
        for y, z in ((y0 + 0.04, z0), (y1 - 0.04, z0), (y0 + 0.04, z1), (yc - 0.04, z1)):
            skin, rod = on(y, z, 0.003), on(y, z)
            b.bar(skin, rod, 0.035, 0.03, m["paint2"], up=(0, 0, 1))  # welded standoff block
            if q >= 0.5:
                b.bolt(on(y, z + (0.028 if z == z0 else -0.028), 0.0), (sx, 0, 0), m["galv"])
    return part


def plates_and_bars(sx):
    plates, bars = door_plate(sx), window_bars(sx)
    def part(b, k, q):
        plates(b, k, q)
        bars(b, k, q)
    return part


# ---------------------------------------------------------------------------------------------- front bar
def steel_beam(b, k, q):
    """DIY steel front beam in place of the chrome bar (misc_q): a C-channel with bevelled ends, its face on the old
    bar's plane (the plate and indicator pods stay on it), flat-bar brackets back to the frame horns. Every Front Bar
    stands on it. Returns (face y, centre z, half height, depth)."""
    m = k.m
    yf, zc, hh, dp = BUMPER_Y, BUMPER_Z, 0.09, 0.12
    n = S(12, q, 4)
    xs = sorted(set([-0.98 + 1.96 * i / n for i in range(n + 1)] + [-0.75, 0.75]))
    yb = lambda x: yf - 0.25 * max(abs(x) - 0.75, 0.0)
    prof = [(-dp, hh), (0.0, hh), (0.0, -hh), (-dp, -hh)]
    G = [[V((x, yb(x) + dy, zc + dz)) for dy, dz in prof] for x in xs]
    skin(b, G, m["paint2"], m["paint2"], (0, 1, 0), t=0.008, caps=(True, True))
    for sx in (-1, 1):
        b.bar((sx * 0.5, SPLASH_Y - 0.06, zc + 0.05), (sx * 0.5, yf - dp, zc), 0.06, 0.012, m["paint2"], up=(1, 0, 0))
    if q >= 0.5:
        bolts(b, k, q, [V((x, yf + 0.001, zc + dz)) for x in (-0.7, -0.45, 0.45, 0.7) for dz in (-0.05, 0.05)], (0, 1, 0))
    return yf, zc, hh, dp


def push_bar(b, k, q):
    """steel beam with a tube push hoop standing on its top."""
    m = k.m
    yf, zc, hh, dp = steel_beam(b, k, q)
    yb, zb = yf - dp / 2, zc + hh  # feet on the beam's top
    b.tube(bend([V((-0.40, yb, zb)), V((-0.40, yb + 0.12, 0.40)), V((0.40, yb + 0.12, 0.40)), V((0.40, yb, zb))], 0.08,
                S(6, q, 2)), 0.024, m["paint2"], segs=S(12, q, 6))
    b.tube([V((-0.40, yb + 0.07, 0.17)), V((0.40, yb + 0.07, 0.17))], 0.02, m["paint2"], segs=S(12, q, 6))
    for sx in (-1, 1):
        foot_plate(b, k, q, sx * 0.40, yb, zb, 0.08, 0.08)


def cow_catcher(b, k, q):
    """steel beam with a tube cow catcher pointed out in front of it, tabbed to the beam's face."""
    m = k.m
    yf, zc, hh, dp = steel_beam(b, k, q)
    sg = S(10, q, 5)
    tip_t, tip_b = V((0, 2.95, -0.06)), V((0, 2.95, -0.44))
    for sx in (-1, 1):
        at, ab = V((sx * 0.47, 2.70, 0.02)), V((sx * 0.47, 2.66, -0.38))
        b.tube([at, tip_t], 0.02, m["paint2"], segs=sg)
        b.tube([ab, tip_b], 0.02, m["paint2"], segs=sg)
        b.tube([at, ab], 0.02, m["paint2"], segs=sg)
        n = S(6, q, 3)
        for i in range(1, n):
            f = i / n
            b.cyl(at.lerp(tip_t, f), ab.lerp(tip_b, f), 0.012, m["paint2"], segs=S(6, q, 4), caps=False)
        yt = at.y + (ab.y - at.y) * (at.z - zc) / (at.z - ab.z)  # the upright's y at the beam's centre line
        b.bar(V((sx * 0.47, yf - 0.004, zc)), V((sx * 0.47, yt, zc)), 0.05, 0.008, m["paint2"], up=(1, 0, 0))
    b.tube([tip_t, tip_b], 0.02, m["paint2"], segs=sg)


def winch_bumper(b, k, q):
    """steel beam with an olive PTO winch behind it, left of the plate, cable out through a roller fairlead to a hook;
    D-ring shackles each side."""
    m = k.m
    yf, zc, hh, dp = steel_beam(b, k, q)
    for sx in (-1, 1):
        x = sx * 0.62  # shackle tab + D-ring
        b.box((x, yf + 0.02, zc), (0.016, 0.05, 0.07), m["paint2"])
        ring = bend([V((x - 0.035, yf + 0.03, zc + 0.012)), V((x - 0.035, yf + 0.085, zc + 0.012)), V((x + 0.035, yf + 0.085, zc + 0.012)),
                     V((x + 0.035, yf + 0.03, zc + 0.012))], 0.03, S(4, q, 2))
        b.tube(ring, 0.009, m["galv"], segs=S(8, q, 5))
        b.cyl(V((x - 0.045, yf + 0.03, zc + 0.012)), V((x + 0.045, yf + 0.03, zc + 0.012)), 0.008, m["galv"], segs=S(8, q, 5))
    # winch: drum between two cheek plates on a base plate behind the beam, gearbox on the outer end
    wx, wy, wz = -0.17, yf - dp - 0.055, zc + 0.01  # tucked into the channel's open back: clear of a Heavy Tow Chain
    b.box((wx - 0.02, wy, zc - hh + 0.006), (0.40, 0.13, 0.012), m["paint2"])
    for x in (wx - 0.14, wx + 0.14):
        b.plate([(-0.07, -0.08), (0.07, -0.08), (0.06, 0.07), (-0.06, 0.07)], V((x, wy, wz)), V((0, 1, 0)), V((0, 0, 1)), 0.012, m["olive"])
    b.cyl(V((wx - 0.135, wy, wz)), V((wx + 0.135, wy, wz)), 0.05, m["olive"], segs=S(14, q, 6))
    b.cyl(V((wx - 0.12, wy, wz)), V((wx + 0.12, wy, wz)), 0.062, m["galv"], segs=S(14, q, 6))  # wound cable
    b.box((wx - 0.21, wy, wz - 0.01), (0.1, 0.13, 0.15), m["olive"])
    b.cyl(V((wx - 0.26, wy, wz + 0.02)), V((wx - 0.30, wy, wz + 0.02)), 0.035, m["olive"], segs=S(10, q, 5))
    for x in (wx - 0.135, wx + 0.135):
        b.cyl(V((x, wy, wz + 0.07)), V((x, wy + 0.0, wz + 0.09)), 0.008, m["galv"], segs=6)  # tie rod nuts
    b.cyl(V((wx - 0.14, wy, wz + 0.08)), V((wx + 0.14, wy, wz + 0.08)), 0.008, m["paint2"], segs=6)
    # roller fairlead on the face, cable through it, hook pulled up to the top roller
    fx, fy = wx, yf + 0.012
    for dz in (-0.045, 0.045):
        b.box((fx, fy, zc + dz + math.copysign(0.02, dz)), (0.24, 0.024, 0.03), m["paint2"])
        b.cyl(V((fx - 0.08, fy + 0.006, zc + dz)), V((fx + 0.08, fy + 0.006, zc + dz)), 0.014, m["galv"], segs=S(8, q, 5))
    for dx in (-0.1, 0.1):
        b.box((fx + dx + math.copysign(0.01, dx), fy, zc), (0.03, 0.024, 0.15), m["paint2"])
        b.cyl(V((fx + dx, fy + 0.006, zc - 0.045)), V((fx + dx, fy + 0.006, zc + 0.045)), 0.014, m["galv"], segs=S(8, q, 5))
    b.tube([V((wx, wy + 0.03, wz - 0.05)), V((fx, yf - 0.02, zc - 0.02)), V((fx, fy + 0.03, zc - 0.02)), V((fx, fy + 0.05, zc + 0.02))], 0.006,
           m["galv"], segs=5, caps=False)
    h = V((fx, fy + 0.055, zc + 0.03))
    b.box(h, (0.03, 0.03, 0.05), m["red"])  # hook block
    b.tube(bend([h + V((0, 0, 0.02)), h + V((0, 0.03, 0.06)), h + V((0, 0.0, 0.1)), h + V((0, -0.02, 0.085))], 0.015, S(3, q, 2)),
           0.009, m["paint2"], segs=S(8, q, 5))


# ---------------------------------------------------------------------------------------------- front end
# Factory front: the hood fitted to the radiator shell (fit_hood), pontoon fenders over the front wheels (misc_n) and
# hood side panels down to them (misc_o). The old open front (no fenders / sides, the misfit hood) is now mods.
FW_Y, FW_Z = 1.679, -0.211  # front axle y, z (tyres r .44, x .76-1.06, steer 38 degrees)
# Factory fender: a crown line (side view, Hermite through CROWN), a pontoon section (superellipse, exponent SE) from
# X_IN over the crown at X_C out to X_OUT; its outside runs down to the sill line, with the wheel opening (R_OPEN round
# the axle) cut out of it; the nose rounds off in plan over its last NOSE metres; the rear end closes against the cab.
CROWN = [(1.08, -0.02), (1.17, 0.18), (1.36, 0.36), (1.66, 0.43), (1.96, 0.41), (2.20, 0.29), (2.36, 0.10), (2.44, -0.07)]
X_IN, X_C, X_OUT, D_IN, SE = 0.60, 0.88, 1.16, 0.10, 4.0
R_OPEN, NOSE = 0.53, 0.16


def fit_hood(log):
    """the stock hood stops 5 cm short of the radiator shell and its front corners overhang the shell's rounded top:
    morph its front (eased in from y 1.7) onto the shell's cross-section (radii round an arch centre, by angle) and
    forward to the shell's back edge. Returns the original mesh (the Misfit Hood mod)."""
    o, shell = bpy.data.objects["bonnet.002"], bpy.data.objects["chassis.005"]
    me = o.data
    orig = me.copy()
    orig.name, orig.use_fake_user = "bonnet_misfit", True
    dg = bpy.context.evaluated_depsgraph_get()
    th, ts = BVHTree.FromObject(o, dg), BVHTree.FromObject(shell, dg)
    C, Y0, YS = V((0.0, 0.0, 0.36)), 1.70, 2.13

    def radius(tree, y, phi):
        d = V((math.sin(phi), 0, math.cos(phi)))
        c = C + V((0, y, 0))
        h = tree.ray_cast(c + d * 1.2, -d, 1.2)
        return (h[0] - c).length if h[0] else None

    dr = []  # per degree 0..80: shell radius just behind its back edge minus the hood's (a section before its lip)
    for deg in range(81):
        rs, rh = radius(ts, 2.135, math.radians(deg)), radius(th, 2.0, math.radians(deg))
        dr.append(rs - rh if rs and rh and abs(rs - rh) < 0.06 else (dr[-1] if dr else 0.0))
    yf = max(v.co.y for v in me.vertices)
    for v in me.vertices:
        t = min(max((v.co.y - Y0) / (yf - Y0), 0.0), 1.0) ** 2
        if t <= 0:
            continue
        rel = V((v.co.x, 0, v.co.z)) - C
        a = min(math.degrees(math.atan2(abs(rel.x), rel.z)), 80.0)
        i = int(a)
        d = dr[i] + (dr[min(i + 1, 80)] - dr[i]) * (a - i)
        v.co += rel.normalized() * (d * t) + V((0, (YS - yf) * t, 0))
    if me.has_custom_normals:
        me.normals_split_custom_set([(0.0, 0.0, 0.0)] * len(me.loops))
    log(f"hood fitted to the shell: front edge {yf:.3f} -> {YS}, radius change {min(dr):+.3f}..{max(dr):+.3f}")
    return orig


def crown_z(y, pts=CROWN):
    """Hermite spline through pts (y, z) with finite-difference tangents."""
    if y <= pts[0][0]:
        return pts[0][1]
    if y >= pts[-1][0]:
        return pts[-1][1]
    i = max(j for j in range(len(pts) - 1) if pts[j][0] <= y)
    p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, len(pts) - 1)]
    h = p2[0] - p1[0]
    m1 = (p2[1] - p0[1]) / (p2[0] - p0[0]) * h
    m2 = (p3[1] - p1[1]) / (p3[0] - p1[0]) * h
    t = (y - p1[0]) / h
    return (2 * t ** 3 - 3 * t ** 2 + 1) * p1[1] + (t ** 3 - 2 * t ** 2 + t) * m1 + (-2 * t ** 3 + 3 * t ** 2) * p2[1] + \
        (t ** 3 - t ** 2) * m2


def sill_z(y):
    return -0.27 + 0.07 * (y - CROWN[0][0]) / (CROWN[-1][0] - CROWN[0][0])


def opening_z(y):
    dy = y - FW_Y
    return FW_Z + math.sqrt(R_OPEN ** 2 - dy * dy) if abs(dy) < R_OPEN else -9.0


def se_z(dx, a, d, n=SE):
    """height below the crown of a superellipse section (half-width a, depth d) at dx out from the crown."""
    u = min(abs(dx) / a, 1.0) if a > 1e-6 else 1.0
    return d * (1 - (1 - u ** n) ** (1 / n))


def fender_inner_z(y, x):
    """the factory fender's surface z at x between X_IN and X_C (its inner shoulder)."""
    return crown_z(y) - se_z(X_C - x, X_C - X_IN, D_IN)


def skin(b, G, mo, mi, outward, t=0.006, caps=(False, False), rims=(True, True)):
    """thin two-sided smooth panel from a point grid G[i][j]: outer faces (mo) look the way `outward` points at the
    grid's middle, an inner copy (mi) t behind them; rims along the first / last column; caps close the first / last
    row with a fan (True) or a rim ("rim")."""
    nI, nJ = len(G), len(G[0])

    def nrm(i, j):
        a = G[i][min(j + 1, nJ - 1)] - G[i][max(j - 1, 0)]
        c = G[min(i + 1, nI - 1)][j] - G[max(i - 1, 0)][j]
        n = c.cross(a)
        return n.normalized() if n.length > 1e-10 else V((0, 0, 1))
    N = [[nrm(i, j) for j in range(nJ)] for i in range(nI)]
    im, jm = nI // 2, nJ // 2
    sgn = 1 if N[im][jm].dot(V(outward)) > 0 else -1
    N = [[n * sgn for n in row] for row in N]
    In = [[G[i][j] - N[i][j] * t for j in range(nJ)] for i in range(nI)]
    us = [0.0]
    for i in range(1, nI):
        us.append(us[-1] + (G[i][jm] - G[i - 1][jm]).length)
    vs = [[0.0] for _ in range(nI)]
    for i in range(nI):
        for j in range(1, nJ):
            vs[i].append(vs[i][-1] + (G[i][j] - G[i][j - 1]).length)
    q = [G[im][jm], G[im + 1][jm], G[im + 1][jm + 1], G[im][jm + 1]]
    rev = (q[1] - q[0]).cross(q[3] - q[0]).dot(N[im][jm]) < 0
    for layer, L, m in ((0, G, mo), (1, In, mi)):
        for i in range(nI - 1):
            for j in range(nJ - 1):
                f = [L[i][j], L[i + 1][j], L[i + 1][j + 1], L[i][j + 1]]
                uv = [(us[i], vs[i][j]), (us[i + 1], vs[i + 1][j]), (us[i + 1], vs[i + 1][j + 1]), (us[i], vs[i][j + 1])]
                if rev != (layer == 1):
                    f, uv = f[::-1], uv[::-1]
                if (f[1] - f[0]).cross(f[3] - f[0]).length + (f[2] - f[1]).cross(f[3] - f[1]).length > 1e-12:
                    b.face(f, uv, m, smooth=True)
    for j, on in ((0, rims[0]), (nJ - 1, rims[1])):
        if on:
            jj = 1 if j == 0 else nJ - 2
            for i in range(nI - 1):
                oface(b, [G[i][j], G[i + 1][j], In[i + 1][j], In[i][j]], [(us[i], 0), (us[i + 1], 0), (us[i + 1], t), (us[i], t)], mo,
                      G[i][j] - G[i][jj], smooth=False)
    for i, on in ((0, caps[0]), (nI - 1, caps[1])):
        ii = 1 if i == 0 else nI - 2
        if on == "rim":
            for j in range(nJ - 1):
                oface(b, [G[i][j], G[i][j + 1], In[i][j + 1], In[i][j]], [(vs[i][j], 0), (vs[i][j + 1], 0), (vs[i][j + 1], t),
                      (vs[i][j], t)], mo, G[i][jm] - G[ii][jm], smooth=False)
        elif on:
            c = sum(G[i], V()) / nJ
            for j in range(nJ - 1):
                oface(b, [c, G[i][j], G[i][j + 1]], [(0, 0), (vs[i][j], 0.1), (vs[i][j + 1], 0.1)], mo, G[i][jm] - G[ii][jm],
                      smooth=False)


def fender_grid(q, sx, y0=None, y1=None, x_in=X_IN, x_out=X_OUT, d_in=D_IN, bottom=None, nose=True, skirt=False):
    """rows of section points (inner bottom -> crown -> outer bottom) of a pontoon fender on side sx. bottom(y, crown)
    gives the outer lower edge (default: the sill line, the wheel opening cut out). skirt: ahead of the axle the inner
    side drops straight down to the same bottom line, so the nose is closed from the front like a real fender."""
    y0 = CROWN[0][0] if y0 is None else y0
    y1 = CROWN[-1][0] - 0.004 if y1 is None else y1
    n, ni, no, ns = S(44, q, 12), S(6, q, 3), S(12, q, 4), (S(6, q, 3) if skirt else 0)
    rows = []
    for i in range(n + 1):
        y = y0 + (y1 - y0) * i / n
        zc = crown_z(y)
        w = 1.0
        if nose and y > CROWN[-1][0] - NOSE:
            w = math.sqrt(max(0.0, 1 - ((y - (CROWN[-1][0] - NOSE)) / NOSE) ** 2))
        a_i, a_o = (X_C - x_in) * w, (x_out - X_C) * w
        zb = bottom(y, zc) if bottom else max(sill_z(y), opening_z(y))
        d_o = zc - sill_z(y)
        rr = min(max((zc - zb) / d_o, 0.02), 1.0) if d_o > 1e-6 else 1.0
        cmax = (1 - rr) ** (SE / 2)  # cos(phi_max): the cut at the bottom line
        pmax = math.acos(min(max(cmax, 0.0), 1.0))
        row = []
        xi, zi = sx * (X_C - a_i), zc - d_in
        f = min(max((y - FW_Y - 0.22) / 0.25, 0.0), 1.0) if skirt else 0.0
        drop = max(zi - zb, 0.0) * f * f * (3 - 2 * f)  # smoothstep in from just ahead of the axle
        row += [V((xi, y, zi - drop * (1 - j / ns))) for j in range(ns)]  # inner skirt, bottom up (zero length = none)
        for j in range(ni + 1):  # inner quarter, from the bottom of the inner curl up to the crown
            ph = math.pi / 2 * (1 - j / ni)
            dx = a_i * math.sin(ph) ** (2 / SE)
            row.append(V((sx * (X_C - dx), y, zc - d_in * (1 - math.cos(ph) ** (2 / SE)))))
        for j in range(1, no + 1):  # outer side, from the crown down to the cut
            ph = pmax * j / no
            dx = a_o * math.sin(ph) ** (2 / SE)
            row.append(V((sx * (X_C + dx), y, zc - d_o * (1 - math.cos(ph) ** (2 / SE)))))
        rows.append(row)
    return rows


def front_z(y):
    """top of the factory fender's inner edge (where the apron / hood side meet it)."""
    return crown_z(y) - D_IN


def hood_edge(k):
    """the factory hood's lower side edge (right side): [(y, x, z)] every ~4 cm, cowl to shell."""
    if "hood_edge" not in k._cache:
        y0, y1, at = hood_shape(k)
        n = round((y1 - y0) / 0.04)
        k._cache["hood_edge"] = [(p.y, p.x, p.z) for p in (at(y0 + 0.004 + (y1 - y0 - 0.008) * i / n, 1.0) for i in range(n + 1))]
    return k._cache["hood_edge"]


def side_x(k, y):
    e = hood_edge(k)
    if y <= e[0][0]:
        return e[0][1]
    for (y0, x0, _), (y1, x1, _) in zip(e, e[1:]):
        if y <= y1:
            return x0 + (x1 - x0) * (y - y0) / (y1 - y0)
    return e[-1][1]


def front_fender(b, k, q, sx, top="paint", under="rubber"):
    """factory pontoon fender, the beaded wheel-opening edge, and the apron in from it to the hood side panel."""
    G = fender_grid(q, sx, skirt=True)
    skin(b, G, k.m[top], k.m[under], (0, 0, 1), caps=(True, True))
    if q >= 0.5:  # bead round the wheel opening
        pts = [r[-1] + V((sx * 0.004, 0, 0.004)) for r in G if opening_z(r[-1].y) > sill_z(r[-1].y) + 0.01]
        if len(pts) > 2:
            b.tube(pts, 0.009, k.m[top], segs=S(8, q, 5))
    apron = [[V((sx * (side_x(k, y) - 0.008), y, front_z(y) + 0.002)), V((sx * (X_IN + 0.004), y, front_z(y) + 0.002))]
             for y in [1.10 + i * 0.04 for i in range(round((SPLASH_Y0 - 1.10) / 0.04) + 1)] if side_x(k, y) < X_IN - 0.02]
    if len(apron) > 1:
        b.sheet(apron, (0, 0, -0.005), k.m[top], k.m[under], edges=False)
    splash(b, k, q, sx, top, under)


SPLASH_Y0, SPLASH_Y = 2.22, 2.30  # the apron hands over to the splash panel at y0; the panel's face (at shell and fender)


def splash(b, k, q, sx, top="paint", under="rubber"):
    """the splash apron under the headlamp: from the apron (at SPLASH_Y0) it rolls over its front edge and drops to a
    lip turned back under the frame horn, bulged 2 cm forward between the radiator shell (it starts inside it) and the
    fender's inner skirt (it ends inside that). Covers the frame block ending at 2.30."""
    x0, x1 = 0.33, X_IN + 0.004
    nx = S(8, q, 3)
    cols = []
    for j in range(nx + 1):
        u = j / nx
        x = x0 + (x1 - x0) * u
        yf = SPLASH_Y + 0.02 * math.sin(math.pi * u)  # bulged forward: covers the frame horn ending at 2.30
        zb = sill_z(yf)
        prof = bend([V((0, SPLASH_Y0, front_z(SPLASH_Y0) + 0.002)), V((0, SPLASH_Y, front_z(SPLASH_Y) + 0.002)),
                     V((0, yf + 0.012, zb + 0.06)), V((0, yf - 0.03, zb))], 0.05, S(5, q, 2))
        cols.append([V((sx * x, p.y, p.z)) for p in prof])
    G = [[cols[j][i] for j in range(nx + 1)] for i in range(len(cols[0]))]
    skin(b, G, k.m[top], k.m[under], (0, 1, 0), t=0.005)


def fender_stays(b, k, q, sx, ys, x_out=0.86, z_of=None, mat="paint2"):
    for y in ys:
        zf = k.down(sx * 0.5, y, z0=0.32) or 0.1
        b.bar((sx * 0.5, y, zf), (sx * x_out, y, (z_of or crown_z)(y) - 0.012), 0.035, 0.006, k.m[mat], up=(0, 1, 0))


def fenders_factory(b, k, q):
    for sx in (-1, 1):
        front_fender(b, k, q, sx)


def fenders_none(b, k, q):
    """fenders unbolted: their brackets left on the frame rails."""
    for sx in (-1, 1):
        for y in (1.40, 1.95):
            zf = k.down(sx * 0.5, y, z0=0.32) or 0.1
            b.box((sx * 0.56, y, zf + 0.02), (0.08, 0.04, 0.04), k.m["paint2"])
            bolts(b, k, max(q, 0.5), [V((sx * 0.6, y, zf + 0.02))], (sx, 0, 0))


def fenders_bobbed(b, k, q):
    """factory fenders cut down with a grinder to the crown over the tyre: raw cut ends, braced to the frame."""
    for sx in (-1, 1):
        G = fender_grid(q, sx, 1.34, 2.04, x_in=0.68, d_in=0.04, bottom=lambda y, zc: zc - 0.07, nose=False)
        skin(b, G, k.m["paint"], k.m["rubber"], (0, 0, 1))
        fender_stays(b, k, q, sx, (1.46, 1.92), z_of=lambda y: crown_z(y) - 0.03)


def fenders_tube(b, k, q):
    """rock-crawler tube fenders: bent tube outline over the tyre, cross tubes, a galvanised top sheet."""
    m = k.m
    sg, n = S(10, q, 6), S(16, q, 6)
    ys = [1.22 + (2.16 - 1.22) * i / n for i in range(n + 1)]
    for sx in (-1, 1):
        rails = {x: [V((sx * x, y, crown_z(y) + 0.01)) for y in ys] for x in (0.70, 1.12)}
        for pts in rails.values():
            b.tube(pts, 0.018, m["paint2"], segs=sg)
        for i in range(0, n + 1, max(1, n // 4)):
            b.tube([rails[0.70][i], rails[1.12][i]], 0.014, m["paint2"], segs=sg)
        b.sheet([[rails[0.70][i] + V((0, 0, 0.02)), rails[1.12][i] + V((0, 0, 0.02))] for i in range(n + 1)], (0, 0, -0.004),
                m["galv"], m["paint2"], m["paint2"])
        for i in (2, n - 2):
            p = rails[0.70][i]
            zf = k.down(sx * 0.5, p.y, z0=0.32) or 0.1
            b.tube([V((sx * 0.5, p.y, zf)), p], 0.014, m["paint2"], segs=sg)


def side_bottom(k, y):
    """where a hood side panel stops: on the fender's inner shoulder, or on the apron in front of / behind it."""
    x = side_x(k, y)
    return fender_inner_z(y, x) - 0.012 if x >= X_IN else front_z(y) - 0.004


def side_rows(k, sx, inset=0.008, lift=0.012):
    return [[V((sx * (x - inset), y, z + lift)), V((sx * (x - inset), y, side_bottom(k, y)))] for y, x, z in hood_edge(k)]


def engine_side(b, k, q, sx, mat="paint", inner="shut"):
    """a hood side panel: from under the hood's lower edge down onto the fender / apron, cowl to radiator shell."""
    rows = side_rows(k, sx)
    b.sheet(rows, (-sx * 0.005, 0, 0), k.m[mat], k.m[inner], k.m[mat])
    return rows


def louvres(b, k, q, sx, rows, ys, drops, mat="paint"):
    """pressed louvres on a side panel: a rounded bump over a dark slot, at (y, depth below the panel's top edge)."""
    if q < 0.5:
        return
    prof = [(-0.011, 0.0), (-0.006, 0.005), (0.0, 0.007), (0.006, 0.005), (0.011, 0.0)]  # (up, out)
    for y in ys:
        i = min(range(len(rows) - 1), key=lambda i: abs(rows[i][0].y - y))
        t = rows[i + 1][0] - rows[i][0]
        t = V((t.x, t.y, 0)).normalized()
        out = V((sx * t.y, -sx * t.x, 0))  # the panel's outward normal (it narrows towards the shell)
        for dz in drops:
            c = rows[i][0] + V((0, 0, -dz))
            if c.z < rows[i][1].z + 0.03:
                continue
            b.bar(c - t * 0.05 + out * 0.001 + V((0, 0, -0.008)), c + t * 0.05 + out * 0.001 + V((0, 0, -0.008)), 0.006, 0.002,
                  k.m["rubber"], up=out)
            b.sheet([[c + s_ * t * 0.05 + V((0, 0, u)) + out * (o + 0.001) for u, o in prof] for s_ in (-1, 1)], -out * 0.002,
                    k.m[mat], k.m["rubber"], edges=False)


def sides_factory(b, k, q):
    for sx in (-1, 1):
        rows = engine_side(b, k, q, sx)
        louvres(b, k, q, sx, rows, (1.66, 1.79, 1.92), (0.05, 0.085, 0.12, 0.155))  # forward, where the panel runs near straight


def sides_none(b, k, q):
    """side panels off: the hinge strips left under the hood edge."""
    for sx in (-1, 1):
        e = hood_edge(k)
        for y, x, z in (e[1], e[len(e) // 2], e[-2]):
            b.box((sx * (x - 0.012), y, z - 0.01), (0.012, 0.05, 0.03), k.m["paint2"])


def sides_mesh(b, k, q):
    """side panels swapped for expanded mesh in a welded flat-bar frame: the engine breathes, rocks stay out."""
    m = k.m
    for sx in (-1, 1):
        rows = side_rows(k, sx, lift=0.006)
        b.sheet(rows, (-sx * 0.002, 0, 0), m["mesh"], m["mesh"], edges=False)
        for a, c in zip(rows, rows[1:]):
            for j in (0, 1):
                b.bar(a[j], c[j], 0.02, 0.005, m["paint2"], up=(sx, 0, 0))
        for r in (rows[0], rows[len(rows) // 2], rows[-1]):
            b.bar(r[0], r[1], 0.02, 0.005, m["paint2"], up=(sx, 0, 0))


def sides_patch(b, k, q):
    """patchwork side panels riveted up from whatever was lying around."""
    m = k.m
    for sx in (-1, 1):
        rows = side_rows(k, sx)
        n = len(rows)
        for i, (a, c, mat) in enumerate(((0, n // 3 + 1, "olive"), (n // 3, 2 * n // 3 + 1, "paint2"), (2 * n // 3, n, "galv"))):
            part = [[p + V((sx * 0.002 * i, 0, 0)) for p in r] for r in rows[a:c]]
            b.sheet(part, (-sx * 0.004, 0, 0), m[mat], m["paint2"], m["paint2"])
            if q >= 0.5:
                bolts(b, k, q, [p + V((sx * 0.004 * (i + 1), 0, 0)) + V((0, 0, -0.02 if j == 0 else 0.02)) for r in (part[0], part[-1])
                                for j, p in enumerate(r)], (sx, 0, 0))


# The factory hood is designed, not sampled off the worn one: a loft from the cab's cowl section (a superellipse
# through the cab's outline at its front edge) to the radiator shell's back edge (the shell's own skin, cut where its
# shoulder turns down), so it meets both flush. In plan it tapers from the cab width, easing parallel into the shell.
HOOD_Y0 = 1.101  # rear edge, on the cowl
HOOD_R = (0.789, 0.405, 0.584, 2.4)  # rear section, the cab cowl's at its front edge: edge x, edge z, crown z, exponent
HOOD_ZF = 0.43  # front edge height on the shell (its shoulder's foot)
HOOD_P = 1.6  # plan taper: the share of the front section at t (0 cowl .. 1 shell) is 1 - (1 - t)^HOOD_P (> 1: parallel at the shell)


def arc_resample(pts, n):
    """n + 1 points evenly spaced by arc length along the polyline pts."""
    d = [0.0]
    for a, c in zip(pts, pts[1:]):
        d.append(d[-1] + (c - a).length)
    out, i = [], 0
    for j in range(n + 1):
        s_ = d[-1] * j / n
        while i < len(pts) - 2 and d[i + 1] < s_:
            i += 1
        out.append(pts[i].lerp(pts[i + 1], (s_ - d[i]) / max(d[i + 1] - d[i], 1e-9)))
    return out


def hood_shape(k):
    """(y0, y1, at): at(y, s) is the factory hood's outer point at y, s from -1 (left edge) via 0 (crown) to 1."""
    if "hood_shape" in k._cache:
        return k._cache["hood_shape"]
    shell = shell_shape(k)
    F = []
    for i in range(720):  # the shell's back edge from the crown down to HOOD_ZF, in its own section angle
        p = shell(math.radians(i * 0.25), 0.0)
        if p.z < HOOD_ZF:
            F.append(F[-1].lerp(V((p.x, 0, p.z)), (F[-1].z - HOOD_ZF) / (F[-1].z - p.z)))
            break
        F.append(V((p.x, 0, p.z)))
    xr, zr, cr, n = HOOD_R
    R = [V((xr * math.sin(a) ** (2 / n), 0, zr + (cr - zr) * math.cos(a) ** (2 / n))) for a in
         (math.pi / 2 * i / 400 for i in range(401))]
    M = 200
    F, R = arc_resample(F, M), arc_resample(R, M)
    y0, y1 = HOOD_Y0, SHELL_Y0 - 0.003  # a 3 mm shut line to the shell

    def at(y, s_):
        b_ = 1 - (1 - min(max((y - y0) / (y1 - y0), 0.0), 1.0)) ** HOOD_P
        f = min(abs(s_), 1.0) * M
        j = min(int(f), M - 1)
        p = R[j].lerp(F[j], b_).lerp(R[j + 1].lerp(F[j + 1], b_), f - j)
        return V((math.copysign(p.x, s_ or 1), y, p.z))
    k._cache["hood_shape"] = (y0, y1, at)
    return k._cache["hood_shape"]


def hood_factory(b, k, q):
    """the factory hood (hood_shape), painted outside and door-shut grey underneath, the edges rolled, a chrome hinge
    strip down the middle."""
    y0, y1, at = hood_shape(k)
    ni, nj = S(44, q, 10), S(14, q, 4)
    G = [[at(y0 + (y1 - y0) * i / ni, j / nj) for j in range(-nj, nj + 1)] for i in range(ni + 1)]
    skin(b, G, k.m["paint"], k.m["shut"], (0, 0, 1), t=0.008, caps=("rim", "rim"))
    if q >= 0.5:
        b.tube([at(y0 + 0.01 + (y1 - y0 - 0.02) * i / 12, 0.0) + V((0, 0, 0.002)) for i in range(13)], 0.006, k.m["chrome"],
               segs=S(8, q, 5))


def as_is(b, k, q):
    pass  # the base mesh as it came: an original part offered as a mod


# ---------------------------------------------------------------------------------------------- factory engine (misc_u)
# A GM Detroit 6-71 two-stroke straight six, the Runt's factory engine (it sounds like one): tall block under a long
# rocker cover, the Roots blower bolted along the left side with its air inlet and an oil-bath air cleaner, the cast
# exhaust log down the right, fan and belt at the front (crank, fan, dynamo), starter and fuel filters low down.
# GM Diesel green enamel. Bay: firewall y ~1.23, radiator core back face y 2.195 (x +-.31), hood top z ~.58.
EY0, EY1, CZ = 1.36, 1.92, -0.19  # block rear / front faces, crank centre z
BLOWER = (-0.215, 0.05, 0.075, 0.10)  # centre x, z, half width, half height


def engine_6071(b, k, q):
    """the factory engine (parts/engines/detroit_6071.py) in the bay, with the Runt's mounts, hoses and downpipe."""
    m = k.m
    detroit_6071.build(b, {key: m[key] for key in ("engine", "galv", "rubber", "chrome")}, q, Matrix.Translation((0, EY0, CZ)))
    pipe(b, k, q, [V((0.165, EY0 + 0.08, 0.1)), V((0.165, EY0 - 0.06, 0.1)), V((0.25, EY0 - 0.1, 0.0)),
                   V((0.27, EY0 - 0.1, -0.38))], 0.03, mat="engine", segs=12)  # downpipe off the log's rear end
    yf = EY1 + 0.03  # radiator hoses to the core's back face
    b.tube([V((0, EY1 + 0.02, 0.29)), V((0, 2.0, 0.29)), V((-0.06, 2.195, 0.29))], 0.022, m["rubber"], segs=S(10, q, 6))
    b.tube(bend([V((0.07, yf + 0.03, 0.0)), V((0.2, 2.0, -0.1)), V((0.22, 2.195, -0.12))], 0.04, S(4, q, 2)), 0.022,
           m["rubber"], segs=S(10, q, 6))
    for sx in (-1, 1):  # engine mounts down to the frame
        for y, x in ((EY1 - 0.03, 0.13), (EY0 + 0.03, 0.15)):
            b.box((sx * (x + 0.04), y, CZ + 0.04), (0.09, 0.05, 0.015), m["paint2"])


# ---------------------------------------------------------------------------------------------- factory steering wheel
# The stock wheel is a welded chain rim (now the Chain Steering Wheel mod). The bone `steeringwheel` sits at the rim's
# centre tilted 15 degrees: its local +Y runs up the column toward the dash, the rim lies in its XZ plane, r .172 (the
# size of GTA's generic wheels).
STEER_C, STEER_Y, STEER_Z = V((-0.415, 0.585, 0.434)), V((0, 0.966, -0.258)), V((0, 0.258, 0.966))


def wheel_factory(b, k, q):
    """a 1940s truck wheel: thin black rim, three chrome spokes dished toward the column, black hub and horn button."""
    m, C, Y, Z, X = k.m, STEER_C, STEER_Y, STEER_Z, V((1, 0, 0))
    at = lambda r, t, dy=0.0: C + (X * math.cos(t) + Z * math.sin(t)) * r + Y * dy
    n = S(32, q, 12)
    b.tube([at(0.172, 2 * math.pi * i / n) for i in range(n)], 0.011, m["rubber"], segs=S(8, q, 5), closed=True)
    for t in (0.0, math.pi, 1.5 * math.pi):  # spokes at 3, 9 and 6 o'clock
        b.bar(at(0.035, t, 0.03), at(0.165, t), 0.022, 0.004, m["chrome"], up=Y)
    b.cyl(C + Y * 0.045, C + Y * 0.012, 0.04, m["rubber"], segs=S(16, q, 8))
    if q >= 0.5:
        b.cyl(C + Y * 0.012, C + Y * 0.008, 0.034, m["chrome"], segs=S(16, q, 8))
        b.revolve([(0.028, 0.0), (0.024, 0.008), (0.0, 0.012)], C + Y * 0.008, -Y, m["rubber"], segs=S(16, q, 8))


# ---------------------------------------------------------------------------------------------- factory grille (misc_s)
def grille_face(x, lower=False):
    """y of the grille bars' centres: bowed forward in the middle like the radiator shell; the lower tier sits back."""
    return 2.345 - 0.6 * x * x - (0.045 if lower else 0.0)


# ---------------------------------------------------------------------------------------------- Skiver badges
# runt_badges (tools/gentex.py badge_set): vehicle_badges atlas, 1024 x 512, cells in px from the top left. As vanilla,
# badges are drawn at HIGH and MEDIUM only.
BADGE_ATLAS = (1024, 512)
BADGE_CELLS = {"medallion": (0, 0, 512, 256), "letters": (512, 0, 1024, 128), "script": (0, 256, 1024, 416)}


def badge_uv(cell, u, v):
    """(u, v) 0..1 across a cell, v up -> Blender UV (Sollumz flips V on export)."""
    x0, y0, x1, y1 = BADGE_CELLS[cell]
    return (x0 + (x1 - x0) * u) / BADGE_ATLAS[0], 1 - (y1 - (y1 - y0) * v) / BADGE_ATLAS[1]


def decal(b, k, cell, c, n, up, w, h, nu=1, nv=1, off=0.0015, cast=None):
    """a cell of the badge atlas as a w x h grid centred on c, facing n and upright along up (it reads left to right
    seen from outside). cast(origin, dir) -> ray hit (k.hitn, a BVHTree's ray_cast): each grid point is cast back
    along -n onto that surface and lifted off by off."""
    c, n, up = V(c), V(n).normalized(), V(up).normalized()
    r = up.cross(n)

    def pt(u, v):
        p = c + r * (u - 0.5) * w + up * (v - 0.5) * h
        hit = cast(p + n * 0.1, -n) if cast else None
        if hit is None or hit[0] is None or hit[3] > 0.3:
            return p + n * off
        return hit[0] + (hit[1] if hit[1].dot(n) > 0 else -hit[1]) * off

    G = [[pt(i / nu, j / nv) for j in range(nv + 1)] for i in range(nu + 1)]
    for i in range(nu):
        for j in range(nv):
            ij = ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))
            oface(b, [G[a][c_] for a, c_ in ij], [badge_uv(cell, a / nu, c_ / nv) for a, c_ in ij], k.m["badges"], n)


MEDALLION_Z = 0.30  # on the upper grille bars, under the top rail


def grille_badges(b, k, shell):
    """the Skiver enamel medallion on a chrome backing plate, and chrome SKIVER letters on the shell (its outer grid)
    above the grille."""
    yf = grille_face(0.0) + 0.015  # the bars' front
    w, h = 0.20, 0.10  # the medallion cell; its ellipse is 496 x 240 of the cell's 512 x 256 px
    oval = [(0.0955 * math.cos(2 * math.pi * i / 32), 0.0455 * math.sin(2 * math.pi * i / 32)) for i in range(32)]
    b.plate(oval, (0, yf + 0.005, MEDALLION_Z), (-1, 0, 0), (0, 0, 1), 0.010, k.m["chrome"])
    decal(b, k, "medallion", (0, yf + 0.010, MEDALLION_Z), (0, 1, 0), (0, 0, 1), w, h, off=0.0012)
    nI, nJ = len(shell), len(shell[0])
    tree = BVHTree.FromPolygons([p for row in shell for p in row], [(i * nJ + j, (i + 1) * nJ + j, (i + 1) * nJ + j + 1, i * nJ + j + 1)
                                                                    for i in range(nI - 1) for j in range(nJ - 1)])
    decal(b, k, "letters", (0, 2.40, 0.46), (0, 1, 0), (0, 0, 1), 0.30, 0.075, nu=30, nv=8, off=0.003, cast=tree.ray_cast)


def strip_door_badges(k, log):
    """no lettering or stickers on the doors (the user's call): the base model's stray ambulance badge on the doors and
    the yellow road-sign stickers on the cab under the door hinges go, from every LOD."""
    for name, mat in (("door_dside_f", "ambulance_badges"), ("door_pside_f", "ambulance_badges"), ("chassis.005", "cs1_01_signs2")):
        o = bpy.data.objects[name]
        lods = [o.sz_lods.get_lod(lvl).mesh for lvl in (LODLevel.VERYHIGH, LODLevel.HIGH, LODLevel.MEDIUM, LODLevel.LOW,
                                                        LODLevel.VERYLOW)] + [o.data]
        n = 0
        for me in {m.name: m for m in lods if m}.values():
            bm = bmesh.new()
            bm.from_mesh(me)
            drop = [f for f in bm.faces if me.materials[f.material_index] and me.materials[f.material_index].name == mat]
            n += len(drop)
            bmesh.ops.delete(bm, geom=drop, context="FACES")
            bm.to_mesh(me)
            bm.free()
        log(f"{name}: {n} {mat} faces removed")


# ---------------------------------------------------------------------------------------------- factory radiator shell
# The original shell is a patchwork of overlapping repair sheets (now misc_r "shellworn", back with the Bent Grille).
# The factory one is its outer skin seen from SHELL_O, a point inside the nose: rho(section angle phi, forward tilt th)
# by ray casts (both sides averaged), blurred, from the hood's front edge (SHELL_Y0) to where the old paint ended.
SHELL_O = V((0.0, 2.0, 0.10))
SHELL_Y0 = 2.13
SHELL_DP, SHELL_NP, SHELL_NT = 2.5, 65, 86  # phi 0 (top) .. 160 degrees (under the chin) by 2.5; th 0 .. 85 by 1


def shell_dir(phi, th, sx=1):
    return V((sx * math.sin(phi) * math.cos(th), math.sin(th), math.cos(phi) * math.cos(th)))


def shell_shape(k):
    """at(phi, t): the factory shell's outer point in column phi (radians, signed: + is +x) at t (0 back edge .. 1
    front edge); cached."""
    if "shell" in k._cache:
        return k._cache["shell"]
    import numpy as np
    me = k.stock["shellworn"].data
    tree = BVHTree.FromPolygons([v.co for v in me.vertices], [p.vertices for p in me.polygons])
    ph = np.radians(np.arange(SHELL_NP) * SHELL_DP)
    th = np.radians(np.arange(SHELL_NT, dtype=float))
    rho = np.full((SHELL_NP, SHELL_NT), np.nan)
    for i in range(SHELL_NP):
        for j in range(SHELL_NT):
            hits = []
            for sx in (-1, 1):
                d = shell_dir(ph[i], th[j], sx)
                h = tree.ray_cast(SHELL_O + d * 1.5, -d, 1.5)  # from outside: the outermost sheet
                if h[0] is not None:
                    hits.append((h[0] - SHELL_O).length)
            if hits:
                rho[i, j] = sum(hits) / len(hits)
    jb, jf = np.zeros(SHELL_NP), np.zeros(SHELL_NP)
    for i in range(SHELL_NP):
        col = rho[i]
        ok = np.where(~np.isnan(col))[0]
        assert len(ok) > 3, f"shell column {i} empty"
        lo = ok[0]
        hi = lo
        while hi + 1 < SHELL_NT and (not np.isnan(col[hi + 1]) or any(not np.isnan(col[hi + g]) for g in (2, 3) if hi + g < SHELL_NT)):
            hi += 1  # the run from the back, across seams up to 2 cells wide
        while np.isnan(col[hi]):
            hi -= 1
        idx = np.arange(SHELL_NT)
        good = ~np.isnan(col)
        col[:] = np.interp(idx, idx[good], col[good])  # fills seams, holds the ends
        y = SHELL_O.y + col * np.sin(th)  # rising with th (the filled ends hold their radius)
        jb[i] = float(np.interp(SHELL_Y0, y[:hi + 1], idx[:hi + 1]))
        jf[i] = hi
    for axis, sig in ((0, 1.2), (1, 1.5)):  # gaussian blur: irons out the patch steps
        g = np.exp(-0.5 * (np.arange(-4, 5) / sig) ** 2)
        g /= g.sum()
        pad = [(0, 0), (0, 0)]
        pad[axis] = (4, 4)
        rp = np.pad(rho, pad, mode="edge")
        rho = np.apply_along_axis(lambda v: np.convolve(v, g, mode="valid"), axis, rp)
    sm = np.ones(5) / 5
    jf = np.convolve(np.pad(jf, 2, mode="edge"), sm, mode="valid")

    def at(phi, t):
        fi = min(abs(math.degrees(phi)) / SHELL_DP, SHELL_NP - 1.0001)
        i, a = int(fi), fi - int(fi)
        fj = max((jb[i] * (1 - a) + jb[i + 1] * a) * (1 - t) + (jf[i] * (1 - a) + jf[i + 1] * a) * t, 0.0)
        j, c = min(int(fj), SHELL_NT - 2), fj - min(int(fj), SHELL_NT - 2)
        r = (rho[i, j] * (1 - c) + rho[i, j + 1] * c) * (1 - a) + (rho[i + 1, j] * (1 - c) + rho[i + 1, j + 1] * c) * a
        return SHELL_O + shell_dir(abs(phi), math.radians(fj), 1 if phi >= 0 else -1) * r
    k._cache["shell"] = at
    return at


def shell_factory(b, k, q):
    """the factory radiator shell: the worn one's skin, smooth and whole, from the hood's front edge (SHELL_Y0) to
    where the old paint ended. Its back edge turns 3 cm in; under the hood that lip runs ~6 cm back as a flange: no
    see-through at the shut line, nor in front of the shorter Misfit Hood. Returns its outer grid (for the badges)."""
    at = shell_shape(k)
    nC, nR = S(48, q, 10), S(22, q, 4)
    pm = math.radians(SHELL_DP * (SHELL_NP - 1))
    G = []
    phis = [-pm + 2 * pm * j / nC for j in range(nC + 1)]

    def under(ph):  # 1 well under the hood (it ends ~35 degrees off the top), 0 nearer its sides: only a lip there
        f = min(max((abs(math.degrees(ph)) - 22) / 8, 0.0), 1.0)
        return 1 - f * f * (3 - 2 * f)
    for t, tuck in [(-0.25, 0.03), (-0.03, 0.03)] + [(i / nR, 0.0) for i in range(nR + 1)]:
        row = []
        for ph in phis:
            p = at(ph, t * under(ph) if t < 0 else t)
            row.append(SHELL_O + (p - SHELL_O) * (1 - tuck / (p - SHELL_O).length))
        G.append(row)
    skin(b, G, k.m["paint"], k.m["shut"], (0, 0, 1), t=0.006, caps=("rim", "rim"))
    return G


GRILLE_TIERS = ((-0.03, 0.40, False), (-0.36, -0.05, True))  # (z0, z1, lower) of the upper tier and the one behind the bumper
GX = 0.32  # half width of the opening's rails


def grille_with(insert):
    """a whole grille (the factory shell, radiator core, headlamps and badges) round insert(b, k, q): the factory
    grille and the Grille slot's mods, which hide it (misc_s) and so bring their own shell."""
    def build(b, k, q):
        shell = shell_factory(b, k, q)
        insert(b, k, q)
        if q >= 0.5:
            grille_badges(b, k, shell)
        b.box((0, 2.215, 0.02), (0.62, 0.04, 0.76), k.m["rubber"])
        headlamps_factory(b, k, q)
    build.__doc__ = insert.__doc__
    return build


def grille_rails(b, q, mat, r=0.012):
    """top rail, divider and bottom rail, bowed with the face."""
    rail = [-GX + 2 * GX * i / 8 for i in range(9)]
    for z, lower in ((0.405, False), (-0.04, False), (-0.365, True)):
        b.tube([V((x, grille_face(x, lower) + 0.004, z)) for x in rail], r, mat, segs=S(8, q, 5))


def bars_factory(b, k, q, mat="chrome"):
    """straight chrome grille in a smooth factory radiator shell: two tiers of vertical bars on a dark radiator core,
    with a top rail, a divider and a bottom rail (the bent original bars and the patched shell are the Bent Grille
    mod)."""
    n = S(13, q, 7)
    for z0, z1, lower in GRILLE_TIERS:
        for i in range(n):
            x = -0.30 + 0.60 * i / (n - 1)
            y = grille_face(x, lower)
            b.bar((x, y, z0), (x, y, z1), 0.012, 0.03, k.m[mat], up=(0, 1, 0))
    grille_rails(b, q, k.m[mat])


def bars_painted(b, k, q):
    """the factory bars and rails in the second paint colour: the plain commercial grille."""
    bars_factory(b, k, q, "paint2")


def waterfall(b, k, q):
    """a waterfall of fine chrome bars, twice the factory's count, either side of a broad round-nosed centre spine."""
    m = k.m["chrome"]
    n = S(14, q, 5)
    for z0, z1, lower in GRILLE_TIERS:
        for sx in (-1, 1):
            for i in range(1, n + 1):
                x = sx * (0.035 + 0.265 * i / n)
                b.bar((x, grille_face(x, lower), z0), (x, grille_face(x, lower), z1), 0.006, 0.024, m, up=(0, 1, 0))
        y = grille_face(0.0, lower)
        for za, zb in ((z0, z1),) if lower else ((z0, MEDALLION_Z - 0.055), (MEDALLION_Z + 0.055, z1)):  # parts round the badge
            b.bar((0, y, za), (0, y, zb), 0.044, 0.024, m, up=(0, 1, 0))
            b.cyl((0, y + 0.012, za), (0, y + 0.012, zb), 0.022, m, segs=S(12, q, 6))
    grille_rails(b, q, m)


def flat_strip(b, mat, x0, x1, z, lower, h, depth, q, proud=0.012):
    """a flat bar across the opening at height z, bowed with the face: h tall, depth deep, its front proud of the face."""
    xs = [x0 + (x1 - x0) * i / S(12, q, 4) for i in range(S(12, q, 4) + 1)]
    b.sheet([[V((x, grille_face(x, lower) + proud, z + h / 2)), V((x, grille_face(x, lower) + proud, z - h / 2))] for x in xs],
            (0, -depth, 0), mat)


def horizontal(b, k, q):
    """horizontal chrome bars bowed with the shell, on a broad centre post and two side posts."""
    m = k.m["chrome"]
    for z0, z1, lower in GRILLE_TIERS:
        n = round((z1 - z0) / 0.043)
        for i in range(n):
            flat_strip(b, m, -0.31, 0.31, z0 + (z1 - z0) * (i + 0.5) / n, lower, 0.018, 0.026, q)
        for x, w in ((0.0, 0.034), (-0.305, 0.014), (0.305, 0.014)):
            y = grille_face(x, lower)
            b.bar((x, y + 0.006, z0), (x, y + 0.006, z1), w, 0.03, m, up=(0, 1, 0))
    grille_rails(b, q, m)


def eggcrate(b, k, q):
    """a chrome egg-crate: deep horizontal and vertical blades crossing in square cells."""
    m = k.m["chrome"]
    for z0, z1, lower in GRILLE_TIERS:
        n = round((z1 - z0) / 0.07)
        for i in range(1, n):
            flat_strip(b, m, -0.31, 0.31, z0 + (z1 - z0) * i / n, lower, 0.008, 0.045, q, proud=0.014)
        for i in range(9):
            x = -0.28 + 0.56 * i / 8
            y = grille_face(x, lower)
            b.bar((x, y - 0.008, z0), (x, y - 0.008, z1), 0.008, 0.045, m, up=(0, 1, 0))
    grille_rails(b, q, m, r=0.014)


def shutters(b, k, q):
    """thermostatic radiator shutters: painted louvre blades, set open, between two side frames, with a linkage bar
    down the right frame (both tiers)."""
    m = k.m
    a = math.radians(55)
    for z0, z1, lower in GRILLE_TIERS:
        n = max(3, round((z1 - z0) / 0.055))
        h = (z1 - z0) / n
        c = 0.45 * h / math.cos(a)  # half chord: set open, a slot of light between the blades seen from the front
        for i in range(n):
            zc = z0 + h * (i + 0.5)
            xs = [-0.30 + 0.60 * j / S(10, q, 3) for j in range(S(10, q, 3) + 1)]
            yc = lambda x: grille_face(x, lower) - 0.022  # the front edges stay behind the medallion
            b.sheet([[V((x, yc(x) - c * math.sin(a), zc + c * math.cos(a))),
                      V((x, yc(x) + c * math.sin(a), zc - c * math.cos(a)))] for x in xs], (0, -0.0025, -0.0018),
                    m["paint2"], smooth=True)
            if q >= 0.5:
                for sx in (-1, 1):
                    b.cyl((sx * 0.300, grille_face(0.3, lower), zc), (sx * 0.318, grille_face(0.3, lower), zc), 0.008,
                          m["galv"], segs=6)
        for sx in (-1, 1):
            y = grille_face(0.31, lower)
            b.bar((sx * 0.31, y, z0), (sx * 0.31, y, z1), 0.02, 0.06, m["paint2"], up=(0, 1, 0))
        y = grille_face(0.27, lower) + 0.017
        b.bar((0.27, y, z0 + 0.02), (0.27, y, z1 - 0.02), 0.012, 0.005, m["galv"], up=(0, 1, 0))
    grille_rails(b, q, m["paint2"])


def mesh_grille(b, k, q):
    """an expanded-steel mesh in a painted tube frame on each tier, with a bolted centre strap: the working lorry's
    grille."""
    m = k.m
    xs = [-GX + 2 * GX * i / S(12, q, 4) for i in range(S(12, q, 4) + 1)]
    for z0, z1, lower in GRILLE_TIERS:
        b.sheet([[V((x, grille_face(x, lower) + 0.004, z)) for z in (z1 + 0.005, z0 - 0.005)] for x in xs], (0, -0.002, 0),
                m["mesh"], m["mesh"], edges=False)
        y = grille_face(0.0, lower)
        b.bar((0, y + 0.010, z0), (0, y + 0.010, z1), 0.045, 0.006, m["paint2"], up=(0, 1, 0))
        if q >= 0.5:
            nb = round((z1 - z0) / 0.09)
            bolts(b, k, q, [V((0, y + 0.013, z0 + (z1 - z0) * (i + 0.5) / nb)) for i in range(nb)], (0, 1, 0))
        for sx in (-1, 1):
            y = grille_face(GX, lower)
            b.bar((sx * GX, y + 0.004, z0), (sx * GX, y + 0.004, z1), 0.024, 0.024, m["paint2"], up=(0, 1, 0))
    grille_rails(b, q, m["paint2"], r=0.013)


def stone_guard(b, k, q):
    """the factory bars behind a stone guard over the whole grille, down past the bumper to the bottom rail: round
    bars in a hoop standing 7 cm proud of the upper tier, straps across above and below the bumper, bolted to the shell
    on four brackets."""
    bars_factory(b, k, q)
    m = k.m["paint2"]
    yo, z0, z1 = 0.07, -0.355, 0.395
    gy = lambda p: V((p.x, grille_face(p.x) + yo, p.z))
    hoop = loop_path([(-0.305, 0, z0), (0.305, 0, z0), (0.305, 0, z1), (-0.305, 0, z1)], 0.05, S(4, q, 2))
    hoop = resample(hoop + hoop[:1], 0.06)[:-1]
    b.tube([gy(p) for p in hoop], 0.011, m, segs=S(8, q, 5), closed=True)
    for x in (-0.23, -0.14, -0.05, 0.05, 0.14, 0.23):
        b.tube([gy(V((x, 0, z))) for z in (z0, (z0 + z1) / 2, z1)], 0.007, m, segs=S(6, q, 4))
    for zs in (0.17, -0.27):
        flat_strip(b, m, -0.30, 0.30, zs, False, 0.03, 0.006, q, proud=yo + 0.012)
    for sx in (-1, 1):
        for z, lower in ((z0 + 0.04, True), (z1 - 0.04, False)):
            p = gy(V((sx * 0.305, 0, z)))
            b.bar(p, (sx * 0.335, grille_face(0.335, lower) - 0.005, z), 0.03, 0.006, m, up=(0, 0, 1))
            if q >= 0.5:
                b.bolt((sx * 0.322, (p.y + grille_face(0.335, lower)) / 2, z + 0.003), (0, 0, 1), k.m["galv"], r=0.007)


grille_factory = grille_with(bars_factory)


HEADLAMPS = ((-0.4955, 0.2855), (0.4985, 0.2855))  # (x, z) of the stock lenses (they stay: the lit glass, on the lamp bones)
HEADLAMP_Y = 2.221  # the lenses' plane


def headlamps_factory(b, k, q):
    """round factory headlamps in the valley between shell and fender: a painted bucket faired down into the apron
    and a rolled chrome bezel lapping the lens's rim (the stock crumpled rims ship with the Bent Grille)."""
    m = k.m
    bucket = [(0.0, 0.0), (0.05, 0.012), (0.078, 0.035), (0.092, 0.065), (0.094, 0.095)]  # (radius, forward) from its back
    bezel = [(0.097, 0.100), (0.098, 0.106), (0.094, 0.113), (0.086, 0.114), (0.083, 0.111)]  # lip 2 mm proud of the lens
    for x, z in HEADLAMPS:
        b.revolve(bucket + bezel, (x, HEADLAMP_Y - 0.109, z), (0, 1, 0), m["paint"], segs=S(28, q, 10),
                  mats=[m["paint"]] * (len(bucket) - 1) + [m["chrome"]] * len(bezel))


# ---------------------------------------------------------------------------------------------- factory bumper (misc_q)
BUMPER_Y, BUMPER_Z = 2.636, -0.10  # face of the bar (the front plate and indicator pods sit on it)


def bumper_factory(b, k, q):
    """a 1940s chrome bar bumper: a rolled C-section, the ends wrapped back past the fender noses, two guards,
    black flat-bar brackets back to the frame horns."""
    m = k.m
    prof = [(p.y, p.z) for p in bend([V((0, -0.05, 0.066)), V((0, -0.002, 0.077)), V((0, 0.004, 0.0)), V((0, -0.002, -0.077)),
                                      V((0, -0.05, -0.066))], 0.022, S(5, q, 2))]  # (dy, dz): top lip, crowned face, bottom lip
    XE0, XE1 = 0.97, 1.04  # the ends round off from XE0 to the tip at XE1
    n, ne = S(40, q, 10), S(6, q, 2)
    ends = [XE0 + (XE1 - XE0) * math.sin(math.pi / 2 * i / ne) for i in range(1, ne + 1)]
    xs = sorted({round(-XE0 + 2 * XE0 * i / n, 5) for i in range(n + 1)} | {round(sx * x, 5) for x in ends for sx in (-1, 1)})
    yb = lambda x: BUMPER_Y - 1.6 * max(abs(x) - 0.78, 0.0) ** 2

    def row(x):
        e = max(abs(x) - XE0, 0.0) / (XE1 - XE0)
        f = max(math.sqrt(max(1 - e * e, 0.0)), 0.45)  # quarter-ellipse in plan: a rounded end, not a cut
        return [V((x, yb(x) + (dy + 0.025) * f - 0.025, BUMPER_Z + dz * (0.55 + 0.45 * f))) for dy, dz in prof]
    skin(b, [row(x) for x in xs], m["chrome"], m["rubber"], (0, 1, 0), t=0.004, caps=(True, True), rims=(True, True))
    sg = S(10, q, 6)
    for sx in (-1, 1):
        x = sx * 0.62
        b.tube(bend([V((x, BUMPER_Y + 0.004, BUMPER_Z - 0.06)), V((x, BUMPER_Y + 0.012, BUMPER_Z + 0.07)),
                     V((x, BUMPER_Y - 0.03, BUMPER_Z + 0.12))], 0.04, S(4, q, 2)), 0.016, m["chrome"], segs=sg)
        b.bar((sx * 0.5, SPLASH_Y - 0.06, BUMPER_Z + 0.05), (sx * 0.5, BUMPER_Y - 0.04, BUMPER_Z), 0.06, 0.012, m["rubber"], up=(1, 0, 0))
        bolts(b, k, q, [V((sx * 0.5 + d, BUMPER_Y + 0.001, BUMPER_Z)) for d in (-0.02, 0.02)], (0, 1, 0), mat="chrome")


# ---------------------------------------------------------------------------------------------- rear deck (VMT_CHASSIS3)
# The fifth wheel (misc_k) comes off; its mounting angles stay on the frame. A bed also takes off the cab guard, jerry
# cans and tools (BED_OFF: the space is the bed's; client.lua clears their mods when a bed goes on). Beds sit above the
# duals (inner edge x .62, tyre top z .26 + .2 of travel): deck underside DZ, cab width, from just behind the stacks
# (heat shield back edge y -.444) to past the lamp bar, with arched DIY fenders over the outer duals (out to x 1.25).
DY0, DY1, DW, DZ, DT = -0.47, -1.74, 0.86, 0.50, 0.035  # deck front / rear y, half width, underside z, thickness
DZT = DZ + DT  # deck top
DYM, DL = (DY0 + DY1) / 2, DY0 - DY1


def frame_top(k, y):
    return max((k.down(sx * 0.49, y) or 0.24) for sx in (-1, 1))


def bed_base(b, k, q):
    """risers on the frame rails, two sills, cross-members under the deck."""
    m = k.m
    for y in (DY0 - 0.08, DYM, DY1 + 0.14):
        zf = frame_top(k, y)
        for sx in (-1, 1):
            b.box((sx * 0.49, y, (zf + DZ - 0.12) / 2), (0.07, 0.07, DZ - 0.12 - zf), m["paint2"])
            bolts(b, k, q, [V((sx * 0.525, y + dy, zf + 0.03)) for dy in (-0.02, 0.02)], (sx, 0, 0))
    for sx in (-1, 1):
        b.box((sx * 0.49, DYM, DZ - 0.09), (0.07, DL - 0.04, 0.06), m["paint2"])
    n = S(5, q, 3)
    for i in range(n):
        b.box((0, DY0 - 0.06 - (DL - 0.12) * i / (n - 1), DZ - 0.03), (2 * DW - 0.04, 0.05, 0.06), m["paint2"])


ALONG = Matrix.Rotation(math.pi / 2, 4, "Z")  # a box's local x along y: its faces' U runs along the piece (wood grain)
UPRIGHT = Matrix.Rotation(math.pi / 2, 4, "Y")  # local x along z: U up a stake


def deck(b, k, q, mat="paint2", planks=0):
    """planks laid with the grain along them on steel skid strips, or a steel floor with pressed ribs, bolted down
    over the cross-members."""
    m = k.m
    if planks:
        n = S(planks, q, 4)
        w = 2 * DW / n
        for i in range(n):
            b.box((-DW + w * (i + 0.5), DYM, DZ + DT / 2), (DL, w - 0.008, DT), m[mat], rot=ALONG)
        if q >= 0.5:
            for x in (-0.62, -0.21, 0.21, 0.62):
                b.box((x, DYM, DZT + 0.003), (0.03, DL - 0.02, 0.006), m["galv"])
    else:
        b.box((0, DYM, DZ + DT / 2), (2 * DW, DL, DT), m[mat])
        if q >= 0.5:
            for x in (-0.80, -0.525, -0.175, 0.175, 0.525, 0.80):
                b.box((x, DYM, DZT + 0.004), (0.035, DL - 0.06, 0.008), m[mat])
        n = S(5, q, 3)
        for i in range(n):  # bolt rows over the cross-members
            y = DY0 - 0.06 - (DL - 0.12) * i / (n - 1)
            bolts(b, k, q, [V((x, y, DZT)) for x in (-0.7, -0.35, 0.0, 0.35, 0.7)], (0, 0, 1), r=0.007)


def edge_rails(b, k, q, mat="paint2", h=0.06, pockets=()):
    """channel rub rails round the deck (web and two flanges turned in), stake pockets, red reflectors at the back."""
    m = k.m
    zc = DZT - h / 2 + 0.008
    for sx in (-1, 1):
        b.box((sx * (DW + 0.014), DYM, zc), (0.012, DL + 0.044, h), m[mat])
        for z in (zc + h / 2 - 0.004, zc - h / 2 + 0.004):
            b.box((sx * (DW + 0.003), DYM, z), (0.034, DL + 0.044, 0.008), m[mat])
        for y in pockets:  # stake pockets
            b.box((sx * (DW + 0.035), y, zc - 0.005), (0.03, 0.06, h + 0.01), m[mat], skip=("+z", "-z"))
    for y, sy in ((DY0 + 0.014, 1), (DY1 - 0.014, -1)):
        b.box((0, y, zc), (2 * DW + 0.044, 0.012, h), m[mat])
        for z in (zc + h / 2 - 0.004, zc - h / 2 + 0.004):
            b.box((0, y - sy * 0.011, z), (2 * DW + 0.02, 0.034, 0.008), m[mat])
    if q >= 0.5:
        for sx in (-1, 1):
            lamp(b, k, q, V((sx * 0.58, DY1 - 0.021, zc)), (0, -1, 0), min(0.022, h / 2 - 0.006), 0.008, "red", 0)


def toolboxes(b, k, q, mat="paint2"):
    """steel lockers hung under the deck's back corners, behind the fenders: a drop-down door on the outer face with a
    piano hinge along its foot and a T-handle."""
    m = k.m
    y0, y1, x0, x1, z0, z1 = -1.46, -1.72, 0.58, 0.84, 0.14, DZ - 0.06
    for sx in (-1, 1):
        c = V((sx * (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
        b.box(c, (x1 - x0, y0 - y1, z1 - z0), m[mat])
        xo = sx * (x1 + 0.003)
        b.box((xo, c.y, c.z + 0.01), (0.006, y0 - y1 - 0.04, z1 - z0 - 0.06), m[mat])  # the door, standing proud
        if q >= 0.5:
            b.cyl((xo, y0 - 0.025, z0 + 0.02), (xo, y1 + 0.025, z0 + 0.02), 0.007, m["galv"], segs=6)
            h = V((xo + sx * 0.003, c.y, z1 - 0.06))
            b.cyl(h, h + V((sx * 0.025, 0, 0)), 0.006, m["galv"], segs=6)
            b.cyl(h + V((sx * 0.025, -0.035, 0)), h + V((sx * 0.025, 0.035, 0)), 0.008, m["chrome"], segs=S(8, q, 6))


WY, WZ, FR = -0.887, -0.211, 0.72  # rear axle y and z; fender arc radius (tyre .47 + .25 for travel)


def fender_z(y):
    return WZ + math.sqrt(max(FR * FR - (y - WY) ** 2, 0.0))


def fenders(b, k, q, mat="paint2"):
    """arched fenders over the outer duals (55..125 degrees of a circle round the axle), turned-down outer lip,
    two diagonal stays under each to the deck cross-members."""
    m = k.m
    xo, n = 1.25, S(10, q, 4)
    prof = [(y, fender_z(y)) for y in (WY + FR * math.cos(math.radians(55 + 70 * i / n)) for i in range(n + 1))]
    for sx in (-1, 1):
        b.sheet([[V((x, y, z)) for x in (sx * (DW - 0.03), sx * xo)] for y, z in prof], (0, 0, -0.004), m[mat], m["paint2"], m["paint2"])
        b.sheet([[V((sx * xo, y, z)), V((sx * xo, y, z - 0.05))] for y, z in prof], (-sx * 0.004, 0, 0), m[mat], m["paint2"], m["paint2"])
        for y in (DY0 - 0.06, DYM):
            b.bar((sx * 1.1, y, fender_z(y) - 0.002), (sx * 0.8, y, DZ - 0.05), 0.035, 0.006, m["paint2"], up=(0, 1, 0))


def bed_lamps(b, k, q):
    """rear marker pods under the deck's back edge (tail ids, they glow with the lamp bar)."""
    for sx in (-1, 1):
        lamp(b, k, q, V((sx * 0.74, DY1 - 0.012, DZ - 0.02)), (0, -1, 0), 0.025, 0.025, "red", 3 if sx < 0 else 4, housing="rubber")


def stake_bed(b, k, q):
    """1940s stake bed: plank deck, stake pockets, slatted side and front racks, open back with a chain across."""
    m = k.m
    ys = [DY0 - 0.05 - (DL - 0.1) * i / 3 for i in range(4)]
    bed_base(b, k, q)
    deck(b, k, q, "wood", planks=9)
    edge_rails(b, k, q, pockets=ys)
    fenders(b, k, q)
    bed_lamps(b, k, q)
    H = 0.44
    for sx in (-1, 1):
        for y in ys:
            b.box((sx * (DW + 0.035), y, DZT + H / 2 - 0.04), (H + 0.08, 0.045, 0.026), m["wood"], rot=UPRIGHT)
        for zb in (0.09, 0.22, 0.35):
            b.box((sx * (DW + 0.006), DYM, DZT + zb), (DL + 0.03, 0.02, 0.085), m["wood"], rot=ALONG)
        if q >= 0.5:  # steel corner straps
            for y in (ys[0], ys[-1]):
                b.box((sx * (DW + 0.05), y, DZT + 0.3), (0.006, 0.05, 0.4), m["paint2"])
    for x in (-0.45, 0.0, 0.45):
        b.box((x, DY0 + 0.035, DZT + (H + 0.1) / 2 - 0.04), (H + 0.18, 0.026, 0.045), m["wood"], rot=UPRIGHT)
    for zb in (0.09, 0.22, 0.35, 0.48):
        b.box((0, DY0 + 0.012, DZT + zb), (2 * DW + 0.02, 0.02, 0.085), m["wood"])
    if q >= 0.5:  # chain across the open back
        pts = [V((-DW - 0.035, DY1 + 0.03, DZT + 0.33)) + V((2 * (DW + 0.035) * t, 0, -0.1 * math.sin(math.pi * t))) for t in
               (i / 12 for i in range(13))]
        pts = resample(pts, 0.035)
        for i, (p, (t, u)) in enumerate(zip(pts, frames(pts))):
            b.link(p, t, u if i % 2 else t.cross(u), m["paint2"], length=0.05, width=0.03, wire=0.005, segs=5, steps=2)


def flatbed(b, k, q):
    """steel flatbed: ribbed steel floor, channel rails with stake pockets and rope hooks, a ladder headboard (tube
    frame, bars and a mesh window guard), lockers under the back corners."""
    m = k.m
    bed_base(b, k, q)
    deck(b, k, q, "paint2")
    edge_rails(b, k, q, "galv", h=0.07, pockets=[DY0 - 0.1 - (DL - 0.2) * i / 3 for i in range(4)])
    fenders(b, k, q)
    bed_lamps(b, k, q)
    toolboxes(b, k, q)
    sg = S(10, q, 5)
    y = DY0 + 0.03
    b.tube(bend([V((-0.82, y, DZT)), V((-0.82, y, 1.05)), V((0.82, y, 1.05)), V((0.82, y, DZT))], 0.08, S(5, q, 2)), 0.022, m["paint2"], segs=sg)
    b.tube([V((-0.82, y, 0.72)), V((0.82, y, 0.72))], 0.018, m["paint2"], segs=sg)
    for x in (-0.54, -0.27, 0.0, 0.27, 0.54):
        b.cyl((x, y, 0.72), (x, y, 1.05), 0.011, m["paint2"], segs=S(8, q, 5), caps=False)
    b.sheet([[V((x, y - 0.004, 1.03)), V((x, y - 0.004, 0.74))] for x in (-0.8, 0.8)], (0, 0.002, 0), m["mesh"], m["mesh"], edges=False)
    b.box((0, y, DZT + 0.09), (1.64, 0.02, 0.18), m["paint2"])
    for x in (-0.6, 0.0, 0.6):  # pressed ribs on the headboard's foot
        b.box((x, y - 0.012, DZT + 0.09), (0.04, 0.006, 0.15), m["paint2"])
    if q >= 0.5:
        for sx in (-1, 1):
            for yy in [DY0 - 0.1 - 0.2 * i for i in range(6)]:
                p = V((sx * (DW + 0.02), yy, DZT - 0.02))
                b.tube(bend([p, p + V((sx * 0.035, 0, 0)), p + V((sx * 0.035, 0, -0.04))], 0.012, 2), 0.006, m["galv"], segs=6)


def side_panel(b, k, q, sx, h, mat, inner="paint2"):
    """a bed side panel on x = sx*DW, outside face `mat`, inside `inner`."""
    b.plate([(-DL / 2, 0), (DL / 2, 0), (DL / 2, h), (-DL / 2, h)], V((sx * (DW + 0.01), DYM, DZT)),
            V((0, sx, 0)), V((0, 0, 1)), 0.02, k.m[mat], back_mat=k.m[inner], edge_mat=k.m["paint2"])


def end_panel(b, k, q, y, h, facing, mat, inner="paint2", w=DW):
    b.plate([(-w, 0), (w, 0), (w, h), (-w, h)], V((0, y, DZT)), V((-facing, 0, 0)), V((0, 0, 1)), 0.02, k.m[mat],
            back_mat=k.m[inner], edge_mat=k.m["paint2"])


def dropside(b, k, q):
    """dropside tray: painted sides and tailgate hinged at the bottom, corner posts, latches, gate chains."""
    m = k.m
    H = 0.28
    bed_base(b, k, q)
    deck(b, k, q, "paint2")
    fenders(b, k, q, "paint")
    bed_lamps(b, k, q)
    toolboxes(b, k, q)
    for sx in (-1, 1):
        side_panel(b, k, q, sx, H, "paint")
        for zr in ((0.3, 0.7) if q >= 0.5 else (0.5,)):  # pressed ribs along the panel
            b.bar((sx * (DW + 0.022), DY0 - 0.06, DZT + H * zr), (sx * (DW + 0.022), DY1 + 0.06, DZT + H * zr), 0.03, 0.006, m["paint"],
                  up=(sx, 0, 0))
        if q >= 0.5:
            for y in (DY0 - DL / 3, DY0 - 2 * DL / 3):  # and two upright
                b.bar((sx * (DW + 0.023), y, DZT + 0.03), (sx * (DW + 0.023), y, DZT + H - 0.03), 0.03, 0.004, m["paint"], up=(sx, 0, 0))
        b.tube([V((sx * (DW + 0.01), DY0, DZT + H + 0.01)), V((sx * (DW + 0.01), DY1, DZT + H + 0.01))], 0.014, m["galv"], segs=S(8, q, 5))
        for y in (DY0 + 0.0, DY1 - 0.0):
            b.box((sx * (DW + 0.01), y, DZT + H / 2 + 0.02), (0.045, 0.045, H + 0.08), m["paint2"])
            b.box((sx * (DW + 0.04), y - math.copysign(0.05, y - DYM), DZT + H - 0.04), (0.02, 0.05, 0.04), m["galv"])  # latch
        for y in (DY0 - 0.2, DYM, DY1 + 0.2):  # hinge knuckles
            b.cyl((sx * (DW + 0.022), y - 0.04, DZT + 0.01), (sx * (DW + 0.022), y + 0.04, DZT + 0.01), 0.012, m["galv"], segs=S(8, q, 5))
    end_panel(b, k, q, DY1 - 0.01, H, -1, "paint", w=DW - 0.03)
    end_panel(b, k, q, DY0 + 0.01, H + 0.2, 1, "paint")
    b.sheet([[V((x, DY0 + 0.01, DZT + H + 0.21)), V((x, DY0 + 0.01, DZT + H + 0.5))] for x in (-0.8, 0.8)], (0, 0.002, 0),
            m["mesh"], m["mesh"], edges=False)
    b.tube(bend([V((-0.82, DY0 + 0.01, DZT + H + 0.2)), V((-0.82, DY0 + 0.01, DZT + H + 0.52)), V((0.82, DY0 + 0.01, DZT + H + 0.52)),
                 V((0.82, DY0 + 0.01, DZT + H + 0.2))], 0.06, S(4, q, 2)), 0.016, m["paint2"], segs=S(8, q, 5))
    if q >= 0.5:
        for sx in (-1, 1):  # gate chains
            a, c = V((sx * (DW - 0.04), DY1 - 0.02, DZT + H - 0.02)), V((sx * (DW + 0.01), DY1 + 0.06, DZT + H + 0.02))
            pts = resample([a.lerp(c, t) + V((0, 0, -0.04 * math.sin(math.pi * t))) for t in (i / 6 for i in range(7))], 0.03)
            for i, (p, (t, u)) in enumerate(zip(pts, frames(pts))):
                b.link(p, t, u if i % 2 else t.cross(u), m["galv"], length=0.04, width=0.025, wire=0.004, segs=5, steps=2)


def drum(b, k, q, c, r=0.2, h=0.55, mat="red", lying=None):
    m = k.m
    c = V(c)
    ax = V(lying).normalized() if lying else V((0, 0, 1))
    sg = S(16, q, 8)
    b.cyl(c, c + ax * h, r, m[mat], segs=sg)
    for f in (0.33, 0.66):
        b.cyl(c + ax * (h * f - 0.01), c + ax * (h * f + 0.01), r + 0.008, m[mat], segs=sg, caps=False)
    for f in (0.0, 1.0):
        b.cyl(c + ax * (h * f - 0.008), c + ax * (h * f + 0.008), r + 0.006, m[mat], segs=sg, caps=False)
    if q >= 0.5:
        e = c + ax * h
        u, w = geo.frame(ax)
        b.cyl(e + u * r * 0.55, e + u * r * 0.55 + ax * 0.012, 0.03, m["rubber"], segs=8)


def scrap_bed(b, k, q):
    """scrap hauler: tall sides patched from whatever sheet was lying around, mesh on top, a load of junk."""
    m = k.m
    bed_base(b, k, q)
    deck(b, k, q, "paint2")
    fenders(b, k, q)
    bed_lamps(b, k, q)
    patches = [(-0.03, 0.40, 0.36, "paint2"), (0.36, 0.70, 0.30, "olive"), (0.66, 0.97, 0.40, "galv")]  # (f0, f1, height)
    for sx in (-1, 1):
        for i, (f0, f1, h, mat) in enumerate(patches if sx > 0 else [(1 - b_, 1 - a, h, mt) for a, b_, h, mt in patches[::-1]]):
            y0, y1 = DY0 - DL * f0, DY0 - DL * f1
            off = 0.004 * i
            b.plate([(y1, 0), (y0, 0), (y0, h), (y1, h)] if sx > 0 else [(-y0, 0), (-y1, 0), (-y1, h), (-y0, h)],
                    V((sx * (DW + 0.01 + off), 0, DZT)), V((0, sx, 0)), V((0, 0, 1)), 0.008, m[mat], back_mat=m["paint2"])
            if q >= 0.5:
                bolts(b, k, q, [V((sx * (DW + 0.016 + off), y, DZT + z)) for y in (y0 - 0.03, y1 + 0.03) for z in (0.05, h - 0.05)], (sx, 0, 0))
        b.sheet([[V((sx * (DW + 0.01), y, DZT + 0.36)), V((sx * (DW + 0.01), y, DZT + 0.62))] for y in (DY0, DY1)], (-sx * 0.002, 0, 0),
                m["mesh"], m["mesh"], edges=False)
        for y in (DY0, DYM, DY1):
            b.box((sx * (DW + 0.025), y, DZT + 0.31), (0.03, 0.03, 0.62), m["paint2"])
        b.tube([V((sx * (DW + 0.025), DY0, DZT + 0.62)), V((sx * (DW + 0.025), DY1, DZT + 0.62))], 0.014, m["paint2"], segs=S(8, q, 5))
    end_panel(b, k, q, DY0 + 0.01, 0.55, 1, "red")
    b.plate([(-0.5, 0), (0.6, 0), (0.55, 0.3), (-0.45, 0.33)], V((0.1, DY1 - 0.012, DZT)), V((1, 0, 0)), V((0, 0, 1)), 0.008, m["olive"],
            back_mat=m["paint2"])  # half a tailgate
    drum(b, k, q, (-0.5, DYM + 0.27, DZT), mat="red")
    drum(b, k, q, (-0.47, DYM - 0.15, DZT), r=0.19, h=0.5, mat="blue")
    drum(b, k, q, (0.05, DYM + 0.22, DZT + 0.19), r=0.19, h=0.5, mat="olive", lying=(1, 0.25, 0))
    tyre(b, k, q, V((0.42, DYM - 0.18, DZT + 0.14)), (0.25, 0.05, 1), r=0.32, w=0.16, rim=0.18)
    b.box((0.45, DYM + 0.29, DZT + 0.13), (0.3, 0.26, 0.26), m["wood"])
    b.box((0.45, DYM + 0.29, DZT + 0.27), (0.31, 0.27, 0.02), m["wood"])
    # a radiator leaning on the headboard: galvanised tanks top and bottom, mesh core, a stub of hose
    lean = Matrix.Rotation(math.radians(-14), 4, "X")  # top back against the headboard
    rc = V((0.0, DY0 - 0.1, DZT + 0.24))
    for dz in (-0.21, 0.21):
        b.box(rc + lean @ V((0, 0, dz)), (0.5, 0.07, 0.06), m["galv"], rot=lean)
    b.box(rc, (0.46, 0.05, 0.36), m["rubber"], rot=lean)
    if q >= 0.5:
        b.sheet([[rc + lean @ V((x, 0.027, z)) for z in (0.18, -0.18)] for x in (-0.23, 0.23)], lean @ V((0, -0.002, 0)), m["mesh"],
                m["mesh"], edges=False)
        b.cyl(rc + lean @ V((0.15, 0, 0.24)), rc + lean @ V((0.15, 0, 0.32)), 0.022, m["rubber"], segs=8)
    # a bundle of scrap pipe along the back, lashed with wire
    for i, (x, z, r) in enumerate(((-0.2, 0.03, 0.03), (-0.135, 0.03, 0.03), (-0.07, 0.025, 0.025), (-0.17, 0.085, 0.028),
                                   (-0.105, 0.08, 0.025))):
        y0, y1 = DY1 + 0.06 + 0.02 * i, DY0 - 0.62 - 0.03 * i
        b.cyl((x, y0, DZT + 0.008 + z), (x, y1, DZT + 0.008 + z), r, m["galv" if i % 2 else "paint2"], segs=S(10, q, 6))  # on the ribs
    if q >= 0.5:
        for y in (DY1 + 0.2, DY0 - 0.75):
            b.cyl((-0.235, y, DZT + 0.068), (-0.035, y, DZT + 0.068), 0.004, m["galv"], segs=4, caps=False)


TOW_SHEAVE = V((0.0, -2.10, 1.45))  # where the live rope leaves the sheave's back: SHEAVE in resource/runt/tow.lua


def tow_rig(b, k, q):
    """gin-pole wrecker: an A-frame of box section leaning over the back on pinned feet, back-stays with turnbuckles
    to the front corners, a sheave block at the head, a geared winch on the deck feeding cable over the sheave. The hook
    and the rope below the sheave are live (resource/runt/tow.lua). Lockers under the deck, a tow bar and wheel chocks
    stowed on it, an amber beacon on the head."""
    m = k.m
    bed_base(b, k, q)
    deck(b, k, q, "paint2")
    edge_rails(b, k, q, h=0.05)
    fenders(b, k, q)
    bed_lamps(b, k, q)
    toolboxes(b, k, q)
    r = 0.075
    apex = TOW_SHEAVE + V((0, r, 0))
    sg = S(16, q, 8)
    lo = []
    for sx in (-1, 1):  # legs on pinned feet, braced across
        foot = V((sx * 0.62, DY1 + 0.14, DZT + 0.05))
        top = apex + V((sx * 0.07, 0.03, -0.05))
        b.bar(foot, top, 0.075, 0.05, m["paint2"], up=(sx, 0, 0))
        lo.append(foot.lerp(top, 0.48))
        for dx in (-0.035, 0.035):
            b.plate([(-0.05, 0), (0.05, 0), (0.03, 0.07), (-0.03, 0.07)], foot + V((dx, 0, -0.05)), V((0, 1, 0)), V((0, 0, 1)), 0.008,
                    m["paint2"])
        b.cyl(foot - V((0.05, 0, 0)), foot + V((0.05, 0, 0)), 0.014, m["galv"], segs=S(8, q, 6))
        foot_plate(b, k, q, sx * 0.62, DY1 + 0.14, DZT, 0.12, 0.12)
        b.tube([apex + V((sx * 0.06, 0.04, 0.0)), V((sx * 0.78, DY0 - 0.06, DZT + 0.02))], 0.012, m["galv"], segs=S(8, q, 5))
        mid = apex.lerp(V((sx * 0.78, DY0 - 0.06, DZT)), 0.55) + V((sx * 0.03, 0, 0))
        b.cyl(mid - (apex - mid).normalized() * 0.07, mid + (apex - mid).normalized() * 0.07, 0.02, m["galv"], segs=S(8, q, 6))
        foot_plate(b, k, q, sx * 0.78, DY0 - 0.06, DZT, 0.08, 0.08)
    b.bar(lo[0], lo[1], 0.05, 0.04, m["paint2"], up=(0, 1, 0))
    # sheave block: cheeks either side of a grooved wheel on a pin
    for sx in (-1, 1):
        cheek = [(0.11 * math.cos(t), 0.11 * math.sin(t)) for t in (2 * math.pi * i / S(16, q, 8) for i in range(S(16, q, 8)))]
        b.plate(cheek, apex + V((sx * 0.04, 0, 0)), V((0, 1, 0)), V((0, 0, 1)), 0.01, m["paint2"])
    b.cyl(apex - V((0.028, 0, 0)), apex - V((0.012, 0, 0)), r, m["galv"], segs=sg)
    b.cyl(apex - V((0.012, 0, 0)), apex + V((0.012, 0, 0)), r - 0.012, m["galv"], segs=sg)
    b.cyl(apex + V((0.012, 0, 0)), apex + V((0.028, 0, 0)), r, m["galv"], segs=sg)
    b.cyl(apex - V((0.06, 0, 0)), apex + V((0.06, 0, 0)), 0.014, m["galv"], segs=S(8, q, 6))
    # winch: drum between side frames, cable wound on, gear guard, crank
    wd, rd = V((0, DY0 - 0.26, DZT + 0.16)), 0.075
    for sx in (-1, 1):
        b.plate([(-0.13, 0), (0.13, 0), (0.08, 0.25), (-0.08, 0.25)], V((sx * 0.25, wd.y, DZT)), V((0, sx, 0)), V((0, 0, 1)), 0.014,
                m["paint2"])
    b.cyl(wd - V((0.24, 0, 0)), wd + V((0.24, 0, 0)), 0.03, m["galv"], segs=S(8, q, 6))
    b.cyl(wd - V((0.2, 0, 0)), wd - V((0.17, 0, 0)), rd + 0.035, m["paint2"], segs=sg)
    b.cyl(wd + V((0.17, 0, 0)), wd + V((0.2, 0, 0)), rd + 0.035, m["paint2"], segs=sg)
    b.cyl(wd - V((0.17, 0, 0)), wd + V((0.17, 0, 0)), rd + 0.02, m["galv"], segs=sg)  # wound cable
    gc = wd + V((0.33, 0, 0))
    b.cyl(gc - V((0.05, 0, 0)), gc + V((0.05, 0, 0)), 0.12, m["paint2"], segs=sg)  # gear guard
    if q >= 0.5:
        b.cyl(gc + V((0.05, 0, 0)), gc + V((0.09, 0, 0)), 0.014, m["galv"], segs=6)
        b.bar(gc + V((0.09, 0, 0)), gc + V((0.09, 0.0, 0.16)), 0.025, 0.012, m["paint2"], up=(1, 0, 0))
        b.cyl(gc + V((0.09, 0, 0.16)), gc + V((0.15, 0, 0.16)), 0.014, m["rubber"], segs=8)
    # cable: off the drum top, over the sheave, round its back to where the live rope takes over
    d = (apex - (wd + V((0, 0, rd + 0.02)))).normalized()
    perp = V((0, -d.z, d.y)) if d.y < 0 else V((0, d.z, -d.y))
    if perp.z < 0:
        perp = -perp
    t0 = math.atan2(perp.z, perp.y)
    arc = [apex + V((0, (r - 0.008) * math.cos(t), (r - 0.008) * math.sin(t))) for t in
           (t0 + (math.pi - t0) * i / S(6, q, 2) for i in range(S(6, q, 2) + 1))]
    b.tube([wd + V((0, 0, rd + 0.02))] + arc, 0.006, m["galv"], segs=6, caps=False)
    stalk_lamp(b, k, q, apex + V((0, 0, 0.11)), apex + V((0, 0, 0.18)), (0, 0, 1), 0.04, 0.05, "amber", 7, housing="rubber")
    if q >= 0.5:  # stowed: a tow bar along the left rail, two wheel chocks
        x = -0.68
        for dx in (-0.06, 0.06):
            b.tube([V((x + dx, DY0 - 0.5, DZT + 0.03)), V((x, DY1 + 0.35, DZT + 0.03))], 0.018, m["paint2"], segs=S(8, q, 6))
        b.cyl(V((x, DY1 + 0.35, DZT + 0.03)), V((x, DY1 + 0.25, DZT + 0.03)), 0.02, m["paint2"], segs=8)
        b.tube([V((x, DY1 + 0.25, DZT + 0.03)) + V((0.03 * math.cos(t), -0.035 - 0.035 * math.sin(t), 0)) for t in
                (2 * math.pi * i / 10 for i in range(10))], 0.008, m["galv"], segs=6, closed=True)
        for y in (DY0 - 0.62, DY0 - 0.78):
            b.plate([(-0.08, 0.0), (0.08, 0.0), (-0.06, 0.1)], V((0.55, y, DZT)), V((0, 1, 0)), V((0, 0, 1)), 0.12, m["wood"])


def water_tank(b, k, q):
    """water bowser: domed blue tank on three saddles with two straps, manhole, rear ladder and tap; lockers each side."""
    m = k.m
    bed_base(b, k, q)
    deck(b, k, q, "paint2")
    edge_rails(b, k, q, h=0.05)
    fenders(b, k, q)
    bed_lamps(b, k, q)
    R = 0.34
    zc = DZT + 0.05 + R
    y0, L = DY1 + 0.02, DL - 0.06
    prof = [(0, 0), (0.2, 0.015), (R - 0.04, 0.05), (R, 0.1), (R, L - 0.1), (R - 0.04, L - 0.05), (0.2, L - 0.015), (0, L)]
    b.revolve(prof, V((0, y0, zc)), (0, 1, 0), m["blue"], segs=S(24, q, 10))
    for y in (DY0 - 0.14, DYM, DY1 + 0.16):  # saddles
        b.box((0, y, DZT + 0.03), (0.5, 0.07, 0.06), m["paint2"])
    for y in (DY0 - 0.24, DY1 + 0.26):  # straps
        b.cyl(V((0, y - 0.02, zc)), V((0, y + 0.02, zc)), R + 0.006, m["galv"], segs=S(24, q, 10), caps=False)
    if q >= 0.5:
        for y in (y0 + 0.1, y0 + L / 2, y0 + L - 0.1):  # weld seams: the heads and the middle ring
            b.cyl(V((0, y - 0.005, zc)), V((0, y + 0.005, zc)), R + 0.003, m["blue"], segs=S(24, q, 10), caps=False)
        b.box((0, DYM + 0.1, zc + R + 0.004), (0.12, L - 0.5, 0.008), m["galv"])  # walkway strip
    top = V((0, DYM + 0.1, zc + R))
    b.cyl(top - V((0, 0, 0.02)), top + V((0, 0, 0.05)), 0.12, m["blue"], segs=S(16, q, 8))
    b.cyl(top + V((0, 0, 0.05)), top + V((0, 0, 0.07)), 0.135, m["galv"], segs=S(16, q, 8))
    for sx in (-1, 1):  # side lockers
        c = V((sx * 0.66, DYM, DZT + 0.14))
        b.box(c, (0.32, DL - 0.16, 0.28), m["olive"])
        b.box(c + V((sx * 0.162, 0, 0.1)), (0.006, DL - 0.2, 0.02), m["paint2"])
        for dy in (-0.27, 0.27):  # two doors with their seams
            b.box(c + V((sx * 0.162, dy, -0.02)), (0.004, 0.5, 0.2), m["olive"])
            if q >= 0.5:
                b.box(c + V((sx * 0.166, dy + 0.18 * (1 if dy > 0 else -1), 0.0)), (0.008, 0.03, 0.05), m["galv"])  # latch
                b.cyl(c + V((sx * 0.164, dy - 0.24, 0.085)), c + V((sx * 0.164, dy + 0.24, 0.085)), 0.006, m["galv"], segs=6)
    if q >= 0.5:
        b.cyl(top + V((-0.06, 0.13, 0.06)), top + V((0.06, 0.13, 0.06)), 0.012, m["galv"], segs=6)
        for x in (-0.16, 0.16):  # rear ladder
            b.tube([V((x, DY1 - 0.04, DZT)), V((x, DY1 - 0.04, zc + 0.08)), V((x, DY1 + 0.16, zc + R + 0.02))], 0.011, m["galv"], segs=6)
        for i in range(4):
            z = DZT + 0.1 + i * 0.12
            b.cyl(V((-0.16, DY1 - 0.04, z)), V((0.16, DY1 - 0.04, z)), 0.009, m["galv"], segs=6, caps=False)
    if q >= 0.5:  # hose reel on the back, left of the ladder: canvas hose wound on a galvanised drum
        hr = V((-0.5, DY1 - 0.12, DZT + 0.2))
        for dx in (-0.11, 0.11):
            b.cyl(hr + V((dx - 0.004, 0, 0)), hr + V((dx + 0.004, 0, 0)), 0.15, m["galv"], segs=S(16, q, 8))
        b.cyl(hr - V((0.105, 0, 0)), hr + V((0.105, 0, 0)), 0.1, m["canvas"], segs=S(16, q, 8))
        for sx in (-1, 1):
            b.bar(hr + V((sx * 0.12, 0, 0)), V((sx * 0.12 - 0.5, DY1 + 0.02, DZT)), 0.03, 0.006, m["paint2"], up=(1, 0, 0))
        b.tube(bend([hr + V((0.0, -0.06, -0.08)), hr + V((0.0, -0.1, -0.2)), hr + V((0.08, -0.06, -0.3))], 0.05, 3), 0.022,
               m["canvas"], segs=S(8, q, 6))
        b.cyl(hr + V((0.08, -0.06, -0.3)), hr + V((0.1, -0.05, -0.38)), 0.014, m["chrome"], segs=8)  # branch pipe
    tap = V((0.2, DY1 + 0.0, zc - R + 0.08))
    b.cyl(tap + V((0, 0.06, 0)), tap - V((0, 0.08, 0)), 0.024, m["galv"], segs=S(10, q, 6))
    b.cyl(tap - V((0, 0.08, 0)), tap - V((0, 0.08, 0.08)), 0.021, m["galv"], segs=S(10, q, 6))
    if q >= 0.5:
        ring = [tap - V((0, 0.03, -0.04)) + V((math.cos(a), 0, math.sin(a))) * 0.04 for a in (2 * math.pi * i / 12 for i in range(12))]
        b.tube(ring, 0.006, m["red"], segs=6, closed=True)


def tilt(b, k, q):
    """canvas tilt: the stake bed's deck with steel bows dropped into the stake pockets and a faded tarp over them,
    laced to rope hooks along the rails; a canvas front wall, the back flap rolled up over a low wooden tailboard."""
    m = k.m
    ys = [DY0 - 0.05 - (DL - 0.1) * i / 3 for i in range(4)]  # stake pockets = bows
    bed_base(b, k, q)
    deck(b, k, q, "wood", planks=9)
    edge_rails(b, k, q, pockets=ys)
    fenders(b, k, q)
    bed_lamps(b, k, q)
    xw, zb, zt = DW + 0.065, DZT - 0.03, 1.30  # tarp half width, hem, roof
    prof = bend([V((-xw, 0, zb)), V((-xw, 0, zt)), V((xw, 0, zt)), V((xw, 0, zb))], 0.22, S(5, q, 2))
    if q >= 0.5:
        prof = resample(prof, 0.08 if q >= 1 else 0.16)
    hoop = bend([V((-DW - 0.035, 0, zb - 0.02)), V((-DW - 0.035, 0, zt - 0.02)), V((DW + 0.035, 0, zt - 0.02)),
                 V((DW + 0.035, 0, zb - 0.02))], 0.2, S(5, q, 2))
    for y in ys:
        b.tube([p + V((0, y, 0)) for p in hoop], 0.013, m["galv"], segs=S(8, q, 4))
    yf, yr = DY0 - 0.005, DY1 - 0.012
    stations = [(yf, 0.0)]
    nb = S(4, q, 1)
    for a, c in zip(ys, ys[1:]):
        stations += [(a + (c - a) * i / nb, math.sin(math.pi * i / nb)) for i in range(nb)]
    stations += [(ys[-1], 0.0), (yr, 0.0)]
    nrm = []
    for j, p in enumerate(prof):
        t = prof[min(j + 1, len(prof) - 1)] - prof[max(j - 1, 0)]
        nrm.append(V((-t.z, 0, t.x)).normalized())
    G = [[V((p.x, y, p.z)) - n * (0.02 * s * min(1.0, (p.z - zb) / 0.25)) for p, n in zip(prof, nrm)] for y, s in stations]
    skin(b, G, m["canvas"], m["canvas"], (0, 0, 1), t=0.004, caps=(False, "rim"))
    b.plate([(p.x, p.z) for p in prof], V((0, yf + 0.002, 0)), V((1, 0, 0)), V((0, 0, 1)), 0.004, m["canvas"])  # front wall
    roll = zt - 0.075
    b.cyl(V((-xw + 0.06, yr - 0.03, roll)), V((xw - 0.06, yr - 0.03, roll)), 0.05, m["canvas"], segs=S(10, q, 5))
    for sx in (-1, 1):  # straps holding the roll
        x = sx * 0.55
        b.tube([V((x, yr + 0.002, zt - 0.01)), V((x, yr - 0.03, roll + 0.055)), V((x, yr - 0.085, roll)), V((x, yr - 0.03, roll - 0.055))],
               0.006, m["rubber"], segs=4, caps=False)
    end_panel(b, k, q, DY1 - 0.01, 0.3, -1, "wood", inner="wood")
    if q >= 0.5:  # lacing: hem to rope hooks under the rail
        for sx in (-1, 1):
            for y in [DY0 - 0.12 - (DL - 0.24) * i / 5 for i in range(6)]:
                h = V((sx * (DW + 0.03), y, DZT - 0.075))
                b.tube(bend([h + V((-sx * 0.012, 0, 0.012)), h, h + V((sx * 0.012, 0, 0.012))], 0.006, 2), 0.004, m["galv"], segs=4)
                b.tube([V((sx * (xw + 0.003), y, zb + 0.012)), h + V((sx * 0.004, 0, 0.004))], 0.004, m["wood"], segs=4)


def low_tray(b, k, q):
    """low tray: a steel tub dropped between the frame rails, inside the duals, no fenders (flaps are the Mud Flaps
    slot's); rolled top edge, ribbed sides, chained tailgate."""
    m = k.m
    ty0, ty1, tw, zf = -0.50, -1.68, 0.57, 0.272  # front / back y, half width, floor underside (frame top .26)
    tl, tm, H = ty0 - ty1, (ty0 + ty1) / 2, 0.24
    for y in (ty0 - 0.08, tm, ty1 + 0.1):  # bearers across the frame
        b.box((0, y, zf - 0.006), (2 * tw - 0.02, 0.06, 0.012), m["paint2"])
        bolts(b, k, q, [V((sx * 0.49, y + dy, zf)) for sx in (-1, 1) for dy in (-0.018, 0.018)], (0, 0, 1))
    zt = zf + 0.03
    b.box((0, tm, zf + 0.015), (2 * tw, tl, 0.03), m["paint2"])
    if q >= 0.5:
        for i in range(7):  # floor runners
            b.box((-tw + 0.08 + (2 * tw - 0.16) * i / 6, tm, zt + 0.006), (0.03, tl - 0.04, 0.012), m["galv"])
    for sx in (-1, 1):
        side_x = sx * (tw - 0.01)
        b.plate([(-tl / 2, 0), (tl / 2, 0), (tl / 2, H), (-tl / 2, H)], V((side_x, tm, zt)), V((0, sx, 0)), V((0, 0, 1)), 0.02, m["paint2"])
        b.tube([V((side_x, ty0, zt + H + 0.012)), V((side_x, ty1, zt + H + 0.012))], 0.015, m["galv"], segs=S(8, q, 5))
        for y in [ty0 - 0.02 - (tl - 0.04) * i / 4 for i in range(5)]:  # ribs
            b.box((sx * (tw + 0.008), y, zt + H / 2), (0.018, 0.04, H), m["paint2"])
    b.plate([(-tw, 0), (tw, 0), (tw, H + 0.12), (-tw, H + 0.12)], V((0, ty0 - 0.01, zt)), V((-1, 0, 0)), V((0, 0, 1)), 0.02, m["paint2"])
    b.tube([V((-tw, ty0 - 0.01, zt + H + 0.13)), V((tw, ty0 - 0.01, zt + H + 0.13))], 0.015, m["galv"], segs=S(8, q, 5))
    b.plate([(-tw + 0.02, 0), (tw - 0.02, 0), (tw - 0.02, H), (-tw + 0.02, H)], V((0, ty1 + 0.01, zt)), V((1, 0, 0)), V((0, 0, 1)), 0.02,
            m["paint2"])
    for sx in (-1, 1):
        lamp(b, k, q, V((sx * 0.42, ty1 - 0.012, zt + 0.1)), (0, -1, 0), 0.03, 0.025, "red", 3 if sx < 0 else 4, housing="rubber")
        if q >= 0.5:  # tailgate chains
            a, c = V((sx * (tw - 0.03), ty1 + 0.0, zt + H - 0.02)), V((sx * (tw - 0.01), ty1 + 0.08, zt + H + 0.012))
            pts = resample([a.lerp(c, t) + V((0, 0, -0.035 * math.sin(math.pi * t))) for t in (i / 6 for i in range(7))], 0.03)
            for i, (p, (t, u)) in enumerate(zip(pts, frames(pts))):
                b.link(p, t, u if i % 2 else t.cross(u), m["galv"], length=0.04, width=0.025, wire=0.004, segs=5, steps=2)


def spare_mount(b, k, q):
    """the fifth wheel swapped for a spare lying on a plate on its mounting angles, clamped down through the hub."""
    m = k.m
    zf = frame_top(k, -1.0)
    b.box((0, -1.0, zf + 0.006), (0.98, 0.72, 0.012), m["paint2"])
    bolts(b, k, q, [V((sx * 0.45, y, zf + 0.012)) for sx in (-1, 1) for y in (-0.7, -1.0, -1.3)], (0, 0, 1))
    c = V((0, -1.0, zf + 0.012 + 0.12))
    tyre(b, k, q, c, (0, 0, 1), r=0.45, w=0.24, rim=0.27)
    b.cyl(c - V((0, 0, 0.12)), c + V((0, 0, 0.2)), 0.025, m["galv"], segs=S(10, q, 6))
    b.bar(c + V((-0.3, 0, 0.14)), c + V((0.3, 0, 0.14)), 0.05, 0.012, m["paint2"])
    b.cyl(c + V((0, 0, 0.15)), c + V((0, 0, 0.19)), 0.04, m["galv"], segs=6)


def no_fifth(b, k, q):
    """fifth wheel unbolted: grease-black bolt heads left in the mounting angles."""
    zf = frame_top(k, -1.0)
    bolts(b, k, max(q, 0.5), [V((sx * 0.49, y, zf + 0.004)) for sx in (-1, 1) for y in (-0.72, -0.86, -1.14, -1.28)], (0, 0, 1),
          mat="rubber", r=0.011)


# ---------------------------------------------------------------------------------------------- catalogue
# (id, slot, slot label, shop label, attach bone, part, extras). extras: off = stock bones hidden (turnOffBones),
# links = rows (slot None) fitted with it, base = (stock part, face filter) the part starts from.
BED_OFF = {"off": ["misc_h", "misc_i", "misc_j", "misc_k"]}  # cab guard, cans, tools, fifth wheel
ROOF_OFF = {"off": ["misc_l", "misc_m"]}  # a rack sits low on the roof: the horns and cab lights come off
MISFIT = ("bonnet_misfit", lambda mat, c: True)
NO_HORNS = ("skull", lambda mat, c: not mat.startswith("goat_skull_1"))
ALL_SKULL = ("skull", lambda mat, c: True)
CATALOGUE = [
    ("goatskull", "VMT_GRILL", "Skull", "Goat Skull", "chassis", as_is, {"off": ["misc_d"], "base": ALL_SKULL}),
    ("longhorn", "VMT_GRILL", "Skull", "Longhorn Skull", "chassis", skull_longhorn, {"off": ["misc_d"], "base": NO_HORNS}),
    ("ramskull", "VMT_GRILL", "Skull", "Ram Skull", "chassis", skull_ram, {"off": ["misc_d"], "base": NO_HORNS}),
    ("brokenhorn", "VMT_GRILL", "Skull", "Broken Horn", "chassis", skull_broken, {"off": ["misc_d"], "base": ALL_SKULL}),
    ("spikecrown", "VMT_GRILL", "Skull", "Skull + Spike Crown", "chassis", skull_spikes, {"off": ["misc_d"], "base": ALL_SKULL}),
    ("grillechains", "VMT_CHASSIS5", "Grille Chains", "Grille Chains", "chassis", as_is,
     {"off": ["misc_e"], "base": ("chains", lambda mat, c: True)}),
    ("heavychain", "VMT_CHASSIS5", "Grille Chains", "Heavy Tow Chain", "chassis", chains_heavy, {"off": ["misc_e"]}),
    ("ropes", "VMT_CHASSIS5", "Grille Chains", "Rope Lashing", "chassis", chains_rope, {"off": ["misc_e"]}),
    ("straight", "VMT_EXHAUST", "Stacks", "Slash-Cut Stacks", "chassis", stacks_straight, {"off": ["misc_f"]}),
    ("raincap", "VMT_EXHAUST", "Stacks", "Rain-Cap Stacks", "chassis", stacks_raincap, {"off": ["misc_f"]}),
    ("bullhorns", "VMT_EXHAUST", "Stacks", "Bull-Horn Stacks", "chassis", stacks_horns, {"off": ["misc_f"]}),
    ("shotgun", "VMT_EXHAUST", "Stacks", "Shotgun Twins", "chassis", stacks_shotgun, {"off": ["misc_f"]}),
    ("wrapped", "VMT_EXHAUST", "Stacks", "Wrapped + Heat Shield", "chassis", stacks_wrapped, {"off": ["misc_f"]}),
    ("trumpet", "VMT_EXHAUST", "Stacks", "Trumpet Stacks", "chassis", stacks_trumpet, {"off": ["misc_f"]}),
    ("novisor", "VMT_SPOILER", "Sunshade", "No Sunshade", "chassis", visor_none, {"off": ["misc_g"]}),
    ("shortpeak", "VMT_SPOILER", "Sunshade", "Short Peak", "chassis", sunshade(0.12), {"off": ["misc_g"]}),
    ("longpeak", "VMT_SPOILER", "Sunshade", "Long Peak", "chassis", sunshade(0.36, "paint2"), {"off": ["misc_g"]}),
    ("louvred", "VMT_SPOILER", "Sunshade", "Louvred Visor", "chassis", louvred, {"off": ["misc_g"]}),
    ("meshvisor", "VMT_SPOILER", "Sunshade", "Mesh Visor", "chassis", mesh_visor, {"off": ["misc_g"]}),
    ("awning", "VMT_SPOILER", "Sunshade", "Canvas Awning", "chassis", canvas_awning, {"off": ["misc_g"]}),
    ("slitplate", "VMT_SPOILER", "Sunshade", "Slit Armour", "chassis", armour_visor, {"off": ["misc_g"]}),
    ("peaklamps", "VMT_SPOILER", "Sunshade", "Peak + Spot Lamps", "chassis", sunshade(0.22, lamps=True), {"off": ["misc_g"]}),
    ("cabguard", "VMT_CHASSIS", "Cab Guard", "Cab Guard", "chassis", cage_stock, {"off": ["misc_h"]}),
    ("headache", "VMT_CHASSIS", "Cab Guard", "Headache Rack", "chassis", cage_headache, {"off": ["misc_h"]}),
    ("lighthoop", "VMT_CHASSIS", "Cab Guard", "Light Hoop", "chassis", cage_lighthoop, {"off": ["misc_h"]}),
    ("exocage", "VMT_CHASSIS", "Cab Guard", "Exo Cage", "chassis", cage_exo, {"off": ["misc_h"]}),
    ("nocans", "VMT_TRUNK", "Jerry Cans", "Empty Rack", "chassis", cans_none, {"off": ["misc_i"]}),
    ("jerrycans", "VMT_TRUNK", "Jerry Cans", "Jerry Cans", "chassis", can_rails, {"off": ["misc_i"], "base": ("cans", lambda mat, c: True)}),
    ("natocans", "VMT_TRUNK", "Jerry Cans", "Olive Jerry Cans", "chassis", cans_nato, {"off": ["misc_i"]}),
    ("smallcans", "VMT_TRUNK", "Jerry Cans", "Four Small Cans", "chassis", cans_small, {"off": ["misc_i"]}),
    ("fuelwater", "VMT_TRUNK", "Jerry Cans", "Fuel + Water", "chassis", cans_fuelwater, {"off": ["misc_i"]}),
    ("shovels", "VMT_CHASSIS2", "Tools", "Shovels", "chassis", as_is, {"off": ["misc_j"], "base": ("tools", lambda mat, c: True)}),
    ("pickshovel", "VMT_CHASSIS2", "Tools", "Pick + Shovel", "chassis", tools_pick, {"off": ["misc_j"]}),
    ("ladders", "VMT_CHASSIS2", "Tools", "Sand Ladders", "chassis", tools_ladders, {"off": ["misc_j"]}),
    ("hilift", "VMT_CHASSIS2", "Tools", "Hi-Lift Jack + Shovel", "chassis", tools_hilift, {"off": ["misc_j"]}),
    ("basket", "VMT_ROOF", "Roof", "Roof Basket", "chassis", roof_basket, ROOF_OFF),
    ("basketspare", "VMT_ROOF", "Roof", "Basket + Spare", "chassis", roof_spare, ROOF_OFF),
    ("searchlights", "VMT_ROOF", "Roof", "Searchlight Bar", "chassis", roof_searchlights, ROOF_OFF),
    ("saddletanks", "VMT_SKIRT", "Sides", "Saddle Tanks", "chassis", saddle_tanks),
    ("sliders", "VMT_SKIRT", "Sides", "Rock Sliders", "chassis", rock_sliders),
    ("runboards", "VMT_SKIRT", "Sides", "Plank Running Boards", "chassis", running_boards),
    ("mudflaps", "VMT_BUMPER_R", "Mud Flaps", "Rubber Mud Flaps", "chassis", mud_flaps(False)),
    ("beltflaps", "VMT_BUMPER_R", "Mud Flaps", "Conveyor-Belt Flaps", "chassis", mud_flaps(True)),
    ("blower", "VMT_BONNET", "Hood", "Blower", "bonnet", blower),
    ("scoop", "VMT_BONNET", "Hood", "Box Scoop", "bonnet", hood_scoop),
    ("doorplates", "VMT_DOOR_L", "Door Armour", "Door Plates", "door_dside_f", door_plate(-1), {"links": ["doorplates_r"]}),
    ("doorplates_r", None, None, None, "door_pside_f", door_plate(1)),
    ("windowbars", "VMT_DOOR_L", "Door Armour", "Window Bars", "door_dside_f", window_bars(-1), {"links": ["windowbars_r"]}),
    ("windowbars_r", None, None, None, "door_pside_f", window_bars(1)),
    ("platesbars", "VMT_DOOR_L", "Door Armour", "Plates + Window Bars", "door_dside_f", plates_and_bars(-1),
     {"links": ["platesbars_r"]}),
    ("platesbars_r", None, None, None, "door_pside_f", plates_and_bars(1)),
    ("nohorns", "VMT_CHASSIS4", "Roof Horns", "Horns Removed", "chassis", horns_none, {"off": ["misc_l"]}),
    ("trainhorns", "VMT_CHASSIS4", "Roof Horns", "Train Horns", "chassis", horns_train, {"off": ["misc_l"]}),
    ("shiphorn", "VMT_CHASSIS4", "Roof Horns", "Ship's Horn", "chassis", horns_ship, {"off": ["misc_l"]}),
    ("nomarkers", "VMT_WING_L", "Cab Lights", "Cab Lights Removed", "chassis", markers_none, {"off": ["misc_m"]}),
    ("bullets", "VMT_WING_L", "Cab Lights", "Bullet Markers", "chassis", markers_bullet, {"off": ["misc_m"]}),
    ("beacon", "VMT_WING_L", "Cab Lights", "Amber Beacon", "chassis", markers_beacon, {"off": ["misc_m"]}),
    ("pushbar", "VMT_BUMPER_F", "Front Bar", "Push Bar", "chassis", push_bar, {"off": ["misc_q"]}),
    ("bentgrille", "VMT_ENGINEBAY3", "Grille", "Bent Grille", "chassis", as_is,
     {"off": ["misc_s"], "base": ("bentgrille", lambda mat, c: True), "links": ["shellworn", "lampworn"]}),
    ("shellworn", None, None, None, "chassis", as_is, {"base": ("shellworn", lambda mat, c: True)}),  # the patched shell
    ("lampworn", None, None, None, "chassis", as_is, {"base": ("lampworn", lambda mat, c: True)}),  # its crumpled lamp rims
    ("waterfall", "VMT_ENGINEBAY3", "Grille", "Waterfall Grille", "chassis", grille_with(waterfall), {"off": ["misc_s"]}),
    ("hbars", "VMT_ENGINEBAY3", "Grille", "Horizontal Bars", "chassis", grille_with(horizontal), {"off": ["misc_s"]}),
    ("eggcrate", "VMT_ENGINEBAY3", "Grille", "Egg-Crate Grille", "chassis", grille_with(eggcrate), {"off": ["misc_s"]}),
    ("paintedgrille", "VMT_ENGINEBAY3", "Grille", "Painted Grille", "chassis", grille_with(bars_painted), {"off": ["misc_s"]}),
    ("shutters", "VMT_ENGINEBAY3", "Grille", "Radiator Shutters", "chassis", grille_with(shutters), {"off": ["misc_s"]}),
    ("meshgrille", "VMT_ENGINEBAY3", "Grille", "Wire Mesh Grille", "chassis", grille_with(mesh_grille), {"off": ["misc_s"]}),
    ("stoneguard", "VMT_ENGINEBAY3", "Grille", "Stone Guard", "chassis", grille_with(stone_guard), {"off": ["misc_s"]}),
    ("tankbumper", "VMT_BUMPER_F", "Front Bar", "Tank Bumper", "chassis", as_is,
     {"off": ["misc_q"], "base": ("tank", lambda mat, c: True)}),
    ("cowcatcher", "VMT_BUMPER_F", "Front Bar", "Cow Catcher", "chassis", cow_catcher, {"off": ["misc_q"]}),
    ("winchbumper", "VMT_BUMPER_F", "Front Bar", "Winch Bumper", "chassis", winch_bumper, {"off": ["misc_q"]}),
    ("misfit", "VMT_BONNET", "Hood", "Misfit Hood", "bonnet", as_is, {"off": ["bonnet"], "base": MISFIT}),
    ("nofenders", "VMT_WING_R", "Front Fenders", "Fenders Removed", "chassis", fenders_none, {"off": ["misc_n"]}),
    ("bobbed", "VMT_WING_R", "Front Fenders", "Bobbed Fenders", "chassis", fenders_bobbed, {"off": ["misc_n"]}),
    ("tubefenders", "VMT_WING_R", "Front Fenders", "Tube Fenders", "chassis", fenders_tube, {"off": ["misc_n"]}),
    ("chainwheel", "VMT_STEERING", "Steering Wheel", "Chain Steering Wheel", "steeringwheel", as_is,
     {"off": ["steeringwheel"], "base": ("steeringwheel_chain", lambda mat, c: True)}),
    ("v8swap", "VMT_ENGINEBAY2", "Engine", "Dominator V8 Swap", "chassis", as_is,
     {"off": ["misc_u"], "base": ("v8", lambda mat, c: True)}),
    ("nosides", "VMT_ENGINEBAY1", "Engine Sides", "Sides Removed", "chassis", sides_none, {"off": ["misc_o"]}),
    ("meshsides", "VMT_ENGINEBAY1", "Engine Sides", "Mesh Sides", "chassis", sides_mesh, {"off": ["misc_o"]}),
    ("patchsides", "VMT_ENGINEBAY1", "Engine Sides", "Patchwork Sides", "chassis", sides_patch, {"off": ["misc_o"]}),
    ("nofifth", "VMT_CHASSIS3", "Rear Deck", "Fifth Wheel Removed", "chassis", no_fifth, {"off": ["misc_k"]}),
    ("sparemount", "VMT_CHASSIS3", "Rear Deck", "Spare Wheel Mount", "chassis", spare_mount, {"off": ["misc_k"]}),
    ("stakebed", "VMT_CHASSIS3", "Rear Deck", "Stake Bed", "chassis", stake_bed, BED_OFF),
    ("flatbed", "VMT_CHASSIS3", "Rear Deck", "Steel Flatbed", "chassis", flatbed, BED_OFF),
    ("dropside", "VMT_CHASSIS3", "Rear Deck", "Dropside Tray", "chassis", dropside, BED_OFF),
    ("scrapbed", "VMT_CHASSIS3", "Rear Deck", "Scrap Hauler", "chassis", scrap_bed, BED_OFF),
    ("towrig", "VMT_CHASSIS3", "Rear Deck", "Gin-Pole Tow Rig", "chassis", tow_rig, BED_OFF),
    ("watertank", "VMT_CHASSIS3", "Rear Deck", "Water Bowser", "chassis", water_tank, BED_OFF),
    ("tilt", "VMT_CHASSIS3", "Rear Deck", "Canvas Tilt", "chassis", tilt, BED_OFF),
    ("lowtray", "VMT_CHASSIS3", "Rear Deck", "Low Tray", "chassis", low_tray, BED_OFF),
]
STOCK_REBUILD = {"visor": visor_stock, "fenders": fenders_factory, "sides": sides_factory,
                 "bumper": bumper_factory, "grille": grille_factory, "engine": engine_6071, "steeringwheel": wheel_factory,
                 "bonnet": hood_factory}


def new_mesh(name):
    me = bpy.data.meshes.new(name)
    for n in ("UVMap 0", "UVMap 1"):
        me.uv_layers.new(name=n)
    me.color_attributes.new("Color 1", "BYTE_COLOR", "CORNER")
    return me


def base_mesh(k, base, q, name):
    """copy of a stock part's LOD mesh for detail q, keeping the faces keep(material name, centre) accepts."""
    part, keep = base
    o = k.stock[part]
    lvls = [lv for qq, lv in sorted(Q_LEVELS.items()) if qq >= q]  # this LOD, else the next more detailed one
    src = next((o.sz_lods.get_lod(lv).mesh for lv in lvls if o.sz_lods.get_lod(lv).mesh), o.data)
    me = src.copy()
    me.name = name
    bm = bmesh.new()
    bm.from_mesh(me)
    mats = [mt.name if mt else "" for mt in me.materials]
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep(mats[f.material_index], f.calc_center_median())], context="FACES")
    bm.to_mesh(me)
    bm.free()
    return me


def tris(me):
    return sum(len(p.vertices) - 2 for p in me.polygons)


VERY_HIGH = {"engine": 2.0}  # parts drawn finer still for the _hi model (seen within 15 m): detail q


def improve_stock(k, log):
    """rebuild the split stock pieces (before the main LODs are built). A part in VERY_HIGH gets its own VERY HIGH
    mesh (o["own_vh"]: rig.build_lods keeps it); the rest show their HIGH mesh there."""
    for name, fn in STOCK_REBUILD.items():
        o = k.stock[name]
        bone = o.vertex_groups[0].name
        meshes = []
        levels = ((1.0, LODLevel.HIGH), (0.5, LODLevel.MEDIUM), (0.25, LODLevel.LOW), (0.15, LODLevel.VERYLOW))
        if name in VERY_HIGH:
            levels += ((VERY_HIGH[name], LODLevel.VERYHIGH),)
            o["own_vh"] = True
        for q, lvl in levels:
            me = new_mesh(f"{name}_{lvl.name.lower()}")
            b = geo.Builder(me, [], skin=True)
            fn(b, k, q)
            b.close()
            o.sz_lods.get_lod(lvl).mesh = me
            o.data = me  # vertex group names live on the mesh: give every LOD the bone's group (index 0, weight 1)
            o.vertex_groups.new(name=bone)
            meshes.append(me)
        o.sz_lods.active_lod_level = LODLevel.HIGH
        o.data = meshes[0]
        log(f"stock {name} rebuilt: " + " / ".join(str(tris(me)) for me in meshes))
    k.refresh()  # mods on the hood (blower, scoop) sit on the factory hood


def build_mods(k, log):
    out = []
    for i, row in enumerate(CATALOGUE):
        mid, slot, sname, label, bone, fn, *ex = row
        ex = ex[0] if ex else {}
        meshes = []
        for q, lvl in ((1.0, "high"), (0.5, "med"), (0.25, "low")):
            name = f"runt_{mid}_{lvl}"
            me = base_mesh(k, ex["base"], q, name) if "base" in ex else new_mesh(name)
            b = geo.Builder(me, [], skin=False)
            fn(b, k, q)
            b.close()
            me.use_fake_user = True  # MED/LOW are only named in o["lods"]: keep them through the save
            meshes.append(me)
        o = bpy.data.objects.new("mod_" + mid, meshes[0])
        bpy.context.scene.collection.objects.link(o)
        for me in reversed(meshes):  # copies of stock meshes carry its vertex group (names live on the mesh): mods are rigid
            o.data = me
            o.vertex_groups.clear()
        o["lods"] = [me.name for me in meshes[1:]]
        o["mod_slot"], o["mod_slot_name"], o["mod_label"], o["mod_bone"] = slot or "", sname or "", label or "", bone
        o["mod_off"], o["mod_links"] = ",".join(ex.get("off", [])), ",".join(ex.get("links", []))
        o["mod_order"] = i
        out.append(o)
        log(f"mod {mid:13s} {slot or '(linked)':13s} " + " / ".join(str(tris(me)) for me in meshes))
    return out
