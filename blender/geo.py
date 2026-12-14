"""Small bmesh builder for runt's new hardware (lamps, plates, brackets) and mod parts.

Builder(mesh, materials) opens a mesh in bmesh, adds geometry with world-scaled UVs (1 UV unit = 1 m, written to
every UV map), the vertex colour "Color 1" (RGB white, alpha = light id / 255, 255 for unlit) and, if the object has
a vertex group, full weight in group 0 (rigid skin to its bone). close() writes it back.
"""
import math
import bmesh
from mathutils import Matrix, Vector


def frame(normal: Vector):
    """two unit vectors spanning the plane facing `normal`."""
    n = normal.normalized()
    up = Vector((0, 0, 1)) if abs(n.z) < 0.9 else Vector((0, 1, 0))
    u = up.cross(n).normalized()
    return u, n.cross(u).normalized()


class Builder:
    def __init__(self, mesh, materials, skin=True):
        self.me = mesh
        self.bm = bmesh.new()
        self.bm.from_mesh(mesh)
        self.uvs = list(self.bm.loops.layers.uv.values()) or [self.bm.loops.layers.uv.new("UVMap 0")]
        self.col = self.bm.loops.layers.color.get("Color 1") or self.bm.loops.layers.color.new("Color 1")
        self.dl = self.bm.verts.layers.deform.verify() if skin else None
        self.new = []
        self.slot = {}
        for m in materials:
            if m.name not in [x.name for x in mesh.materials if x]:
                mesh.materials.append(m)
            self.slot[m.name] = [x.name if x else None for x in mesh.materials].index(m.name)

    # ------------------------------------------------------------------ low level
    def face(self, pts, uvs, mat, light=255, smooth=False):
        vs = [self.bm.verts.new(p) for p in pts]
        self.new += vs
        if self.dl is not None:
            for v in vs:
                v[self.dl][0] = 1.0
        f = self.bm.faces.new(vs)
        f.material_index = self.mat_slot(mat)
        f.smooth = smooth
        for lo, uv in zip(f.loops, uvs):
            for layer in self.uvs:
                lo[layer].uv = uv
            lo[self.col] = (1.0, 1.0, 1.0, light / 255)
        return f

    def mat_slot(self, mat):
        if mat.name not in self.slot:
            names = [x.name if x else None for x in self.me.materials]
            if mat.name not in names:
                self.me.materials.append(mat)
                names.append(mat.name)
            self.slot[mat.name] = names.index(mat.name)
        return self.slot[mat.name]

    def close(self):
        bmesh.ops.remove_doubles(self.bm, verts=[v for v in self.new if v.is_valid], dist=0.00001)  # only our verts
        self.bm.normal_update()
        self.bm.to_mesh(self.me)
        self.bm.free()
        self.me.update()

    # ------------------------------------------------------------------ shapes
    def box(self, center, size, mat, rot=None, light=255, skip=()):
        """axis box (optionally rotated). UVs: each face projected on its own plane, metres. skip: '+x','-z'..."""
        c, s = Vector(center), Vector(size) / 2
        R = rot.to_3x3() if rot is not None else Matrix.Identity(3)
        corners = lambda sx, sy, sz: c + R @ Vector((sx * s.x, sy * s.y, sz * s.z))
        quads = {
            "+x": [(1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)], "-x": [(-1, 1, -1), (-1, -1, -1), (-1, -1, 1), (-1, 1, 1)],
            "+y": [(1, 1, -1), (-1, 1, -1), (-1, 1, 1), (1, 1, 1)], "-y": [(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)],
            "+z": [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)], "-z": [(-1, 1, -1), (1, 1, -1), (1, -1, -1), (-1, -1, -1)],
        }
        for k, q in quads.items():
            if k in skip:
                continue
            pts = [corners(*p) for p in q]
            ax = {"x": (1, 2), "y": (0, 2), "z": (0, 1)}[k[1]]
            local = [Vector((p[0] * s.x, p[1] * s.y, p[2] * s.z)) for p in q]
            self.face(pts, [(lp[ax[0]] + c[ax[0]], lp[ax[1]] + c[ax[1]]) for lp in local], mat, light)

    def cyl(self, p0, p1, r, mat, segs=12, caps=True, light=255, r1=None, cap_mat=None, cap_light=None):
        """tube from p0 to p1 (radius r at p0, r1 at p1). U round the circumference, V along the length."""
        p0, p1 = Vector(p0), Vector(p1)
        axis = p1 - p0
        u, v = frame(axis)
        r1 = r if r1 is None else r1
        ring = lambda p, rr: [p + (u * math.cos(a) + v * math.sin(a)) * rr for a in (2 * math.pi * i / segs for i in range(segs))]
        a, b = ring(p0, r), ring(p1, r1)
        L, C = axis.length, 2 * math.pi * r
        for i in range(segs):
            j = (i + 1) % segs
            u0, u1 = C * i / segs, C * (i + 1) / segs
            self.face([a[i], a[j], b[j], b[i]], [(u0, 0), (u1, 0), (u1, L), (u0, L)], mat, light, smooth=True)
        if caps:
            cm = cap_mat or mat
            cl = light if cap_light is None else cap_light
            self.face(list(reversed(a)), [(math.cos(2 * math.pi * i / segs) * r, math.sin(2 * math.pi * i / segs) * r) for i in reversed(range(segs))], cm, cl)
            self.face(b, [(math.cos(2 * math.pi * i / segs) * r1, math.sin(2 * math.pi * i / segs) * r1) for i in range(segs)], cm, cl)

    def lens(self, center, normal, r, mat, cell_uv, light, r_in=0.0, dome=0.0, segs=16):
        """round lens facing `normal` (disc, or ring r_in..r). cell_uv(x, y) maps the unit disc (-1..1) to the atlas."""
        c, n = Vector(center), Vector(normal).normalized()
        u, v = frame(n)
        pt = lambda rr, a: c + (u * math.cos(a) + v * math.sin(a)) * rr + n * dome * (1 - (rr / r) ** 2)
        for i in range(segs):
            a0, a1 = 2 * math.pi * i / segs, 2 * math.pi * (i + 1) / segs
            uv = lambda rr, a: cell_uv(math.cos(a) * rr / r, math.sin(a) * rr / r)
            if r_in <= 0:
                self.face([c + n * dome, pt(r, a0), pt(r, a1)], [cell_uv(0, 0), uv(r, a0), uv(r, a1)], mat, light, smooth=dome > 0)
            else:
                self.face([pt(r_in, a0), pt(r, a0), pt(r, a1), pt(r_in, a1)], [uv(r_in, a0), uv(r, a0), uv(r, a1), uv(r_in, a1)], mat, light)

    def pipe(self, pts, r, mat, segs=10, light=255):
        """bent pipe through `pts` (straight runs, mitred corners), capped."""
        pts = [Vector(p) for p in pts]
        rings, length = [], 0.0
        for k, p in enumerate(pts):
            d_in = (p - pts[k - 1]).normalized() if k > 0 else (pts[1] - p).normalized()
            d_out = (pts[k + 1] - p).normalized() if k < len(pts) - 1 else d_in
            d = (d_in + d_out).normalized()
            scale = 1 / max(0.3, d_in.dot(d))  # mitre: widen the ring at the corner
            u, v = frame(d)
            if k > 0:
                length += (p - pts[k - 1]).length
            rings.append(([p + (u * math.cos(a) + v * math.sin(a)) * r * scale for a in (2 * math.pi * i / segs for i in range(segs))], length))
        C = 2 * math.pi * r
        for (a, la), (b, lb) in zip(rings, rings[1:]):
            # pair each vertex with the closest one of the next ring (frames can twist at corners)
            off = min(range(segs), key=lambda o: sum((a[i] - b[(i + o) % segs]).length for i in range(segs)))
            for i in range(segs):
                j = (i + 1) % segs
                u0, u1 = C * i / segs, C * (i + 1) / segs
                self.face([a[i], a[j], b[(j + off) % segs], b[(i + off) % segs]], [(u0, la), (u1, la), (u1, lb), (u0, lb)], mat, light, smooth=True)
        self.face(list(reversed(rings[0][0])), [(0, 0)] * segs, mat, light)
        self.face(rings[-1][0], [(0, 0)] * segs, mat, light)

    def quad(self, corners, uvs, mat, light=255):
        return self.face([Vector(p) for p in corners], uvs, mat, light)

    # ------------------------------------------------------------------ swept / extruded shapes (mod parts)
    def tube(self, pts, r, mat, segs=12, caps=True, light=255, closed=False, cap_mat=None, u0=None, flip=False,
             end_shift=None):
        """smooth tube along `pts` (use bend() for rounded corners). r: radius, or a function of t in 0..1 (taper).
        Frames are parallel-transported, so the tube doesn't twist. U round the circumference, V along (metres).
        flip: faces point inward (the inside of an open pipe end). end_shift(p) -> p moves the last ring (slash cuts).
        u0: the first ring's reference direction (to line up with another tube's ring).
        Returns the rings (lists of points)."""
        pts = [Vector(p) for p in pts]
        n = len(pts)
        rad = r if callable(r) else (lambda t: r)
        if closed:
            tan = [(pts[(i + 1) % n] - pts[i - 1]).normalized() for i in range(n)]
        else:
            tan = [((pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)])).normalized() for i in range(n)]
        u = (Vector(u0) - tan[0] * Vector(u0).dot(tan[0]) if u0 is not None else frame(tan[0])[0]).normalized()
        rings, lens, L = [], [], 0.0
        for i, p in enumerate(pts):
            if i:
                u = (tan[i - 1].rotation_difference(tan[i]) @ u).normalized()
                L += (p - pts[i - 1]).length
            w = tan[i].cross(u)
            rr = rad(i / max(1, n - 1))
            rings.append([p + (u * math.cos(a) + w * math.sin(a)) * rr for a in (2 * math.pi * k / segs for k in range(segs))])
            lens.append(L)
        if end_shift:
            rings[-1] = [end_shift(p) for p in rings[-1]]
        C = 2 * math.pi * (r if not callable(r) else max(rad(0), 1e-3))
        pairs = list(zip(range(n - 1), range(1, n))) + ([(n - 1, 0)] if closed else [])
        for i0, i1 in pairs:
            a, b = rings[i0], rings[i1]
            la, lb = lens[i0], lens[i1] if i1 else L + (pts[0] - pts[-1]).length
            off = 0 if not (closed and i1 == 0) else min(range(segs), key=lambda o: sum((a[k] - b[(k + o) % segs]).length for k in range(segs)))
            for k in range(segs):
                j = (k + 1) % segs
                u0, u1 = C * k / segs, C * (k + 1) / segs
                q, uv = [a[k], a[j], b[(j + off) % segs], b[(k + off) % segs]], [(u0, la), (u1, la), (u1, lb), (u0, lb)]
                if flip:
                    q, uv = q[::-1], uv[::-1]
                self.face(q, uv, mat, light, smooth=True)
        if caps and not closed:
            cm = cap_mat or mat
            r0, r1 = rad(0), rad(1)
            self.face(list(reversed(rings[0])), [(math.cos(2 * math.pi * k / segs) * r0, math.sin(2 * math.pi * k / segs) * r0) for k in reversed(range(segs))], cm, light)
            self.face(rings[-1], [(math.cos(2 * math.pi * k / segs) * r1, math.sin(2 * math.pi * k / segs) * r1) for k in range(segs)], cm, light)
        return rings

    def plate(self, outline, origin, u, v, thick, mat, edge_mat=None, back_mat=None, light=255):
        """flat plate: 2D `outline` (x, y in metres, counter-clockwise seen from +n) on the plane origin + u*x + v*y,
        extruded `thick` along n = u x v (front face at +n). UVs planar in metres."""
        o, u, v = Vector(origin), Vector(u).normalized(), Vector(v).normalized()
        n = u.cross(v).normalized()
        if sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(outline, outline[1:] + outline[:1])) < 0:
            outline = outline[::-1]  # clockwise given: flip so the top face looks along +n
        top = [o + u * x + v * y + n * thick / 2 for x, y in outline]
        bot = [o + u * x + v * y - n * thick / 2 for x, y in outline]
        self.face(top, [tuple(p) for p in outline], mat, light)
        self.face(list(reversed(bot)), [tuple(p) for p in reversed(outline)], back_mat or mat, light)
        em = edge_mat or mat
        L = 0.0
        for i in range(len(outline)):
            j = (i + 1) % len(outline)
            d = (Vector(outline[j]) - Vector(outline[i])).length
            self.face([bot[i], bot[j], top[j], top[i]], [(L, 0), (L + d, 0), (L + d, thick), (L, thick)], em, light)
            L += d

    def revolve(self, profile, base, axis, mat, segs=16, light=255, mats=None, smooth=True):
        """surface of revolution: profile [(radius, height)] around `axis` from `base`. mats: per profile segment."""
        b, ax = Vector(base), Vector(axis).normalized()
        u, w = frame(ax)
        rings, L, lens = [], 0.0, []
        for i, (rr, h) in enumerate(profile):
            if i:
                L += math.hypot(rr - profile[i - 1][0], h - profile[i - 1][1])
            rings.append([b + ax * h + (u * math.cos(a) + w * math.sin(a)) * rr for a in (2 * math.pi * k / segs for k in range(segs))])
            lens.append(L)
        rmax = max(p[0] for p in profile)
        for i in range(len(profile) - 1):
            m = mats[i] if mats else mat
            for k in range(segs):
                j = (k + 1) % segs
                u0, u1 = 2 * math.pi * rmax * k / segs, 2 * math.pi * rmax * (k + 1) / segs
                pts = [rings[i][k], rings[i][j], rings[i + 1][j], rings[i + 1][k]]
                if profile[i][0] < 1e-6:
                    pts = [rings[i][k], rings[i + 1][j], rings[i + 1][k]]
                    self.face(pts, [(u0, lens[i]), (u1, lens[i + 1]), (u0, lens[i + 1])], m, light, smooth=smooth)
                elif profile[i + 1][0] < 1e-6:
                    pts = [rings[i][k], rings[i][j], rings[i + 1][k]]
                    self.face(pts, [(u0, lens[i]), (u1, lens[i]), (u0, lens[i + 1])], m, light, smooth=smooth)
                else:
                    self.face(pts, [(u0, lens[i]), (u1, lens[i]), (u1, lens[i + 1]), (u0, lens[i + 1])], m, light, smooth=smooth)

    def bridge(self, a, b, mat, facing, light=255, closed=True):
        """quads between two point rings/rows of equal length, wound so they face along `facing` (a vector, or a
        function of the quad centre returning one)."""
        n = len(a)
        for k in range(n if closed else n - 1):
            j = (k + 1) % n
            q = [a[k], a[j], b[j], b[k]]
            nrm = (q[1] - q[0]).cross(q[3] - q[0])
            c = sum(q, Vector()) / 4
            f = facing(c) if callable(facing) else facing
            if nrm.dot(f) < 0:
                q = q[::-1]
            L = (a[k] - a[j]).length
            self.face(q, [(0, 0), (L, 0), (L, (b[k] - a[k]).length), (0, (b[k] - a[k]).length)], mat, light)

    def sheet(self, grid, off, top, bottom=None, edge=None, light=255, edges=True, smooth=False):
        """a thin sheet from a grid of points grid[i][j] (rows i, columns j): the top surface on the grid faces away
        from `off`, the bottom copy sits at grid + off. UVs in metres (U across rows, V along columns). smooth: shade
        both faces smooth (curved painted panels; the rims stay flat, so they keep a hard edge)."""
        G = [[Vector(p) for p in row] for row in grid]
        off = Vector(off)
        nI, nJ = len(G), len(G[0])
        us = [0.0]
        for i in range(1, nI):
            us.append(us[-1] + (G[i][0] - G[i - 1][0]).length)
        vs = [[0.0] for _ in range(nI)]
        for i in range(nI):
            for j in range(1, nJ):
                vs[i].append(vs[i][-1] + (G[i][j] - G[i][j - 1]).length)
        q0 = [G[0][0], G[1][0], G[1][1], G[0][1]]
        rev = (q0[1] - q0[0]).cross(q0[3] - q0[0]).dot(-off) < 0
        for layer, m, sgn in ((0, top, 1), (1, bottom or top, -1)):
            for i in range(nI - 1):
                for j in range(nJ - 1):
                    q = [G[i][j], G[i + 1][j], G[i + 1][j + 1], G[i][j + 1]]
                    uv = [(us[i], vs[i][j]), (us[i + 1], vs[i + 1][j]), (us[i + 1], vs[i + 1][j + 1]), (us[i], vs[i][j + 1])]
                    if layer:
                        q = [p + off for p in q]
                    if rev != (layer == 1):
                        q, uv = q[::-1], uv[::-1]
                    self.face(q, uv, m, light, smooth=smooth)
        if not edges:
            return
        em = edge or bottom or top
        c = sum((p for row in G for p in row), Vector()) / (nI * nJ) + off / 2
        rims = [[G[i][0] for i in range(nI)], [G[i][-1] for i in range(nI)], G[0], G[-1]]
        for rim in rims:
            self.bridge(rim, [p + off for p in rim], em, lambda m: m - c, light, closed=False)

    def bar(self, p0, p1, w, t, mat, up=(0, 0, 1), light=255):
        """flat bar / box beam from p0 to p1: width w across (perpendicular to `up`), thickness t along `up`."""
        p0, p1 = Vector(p0), Vector(p1)
        d = (p1 - p0).normalized()
        s = d.cross(Vector(up))
        if s.length < 1e-6:
            s = d.cross(Vector((1, 0, 0)))
        s.normalize()
        n = s.cross(d)
        R = Matrix((s, d, n)).transposed().to_4x4()
        self.box((p0 + p1) / 2, (w, (p1 - p0).length, t), mat, rot=R, light=light)

    def bolt(self, p, n, mat, r=0.008, h=0.006):
        """hex bolt head standing on point p along normal n."""
        p, n = Vector(p), Vector(n).normalized()
        self.cyl(p, p + n * h, r, mat, segs=6)

    def link(self, c, d, up, mat, length=0.05, width=0.03, wire=0.006, segs=6, steps=4):
        """one chain link (stadium loop) centred at c, long axis d, loop plane spanned by d and up."""
        c, d, up = Vector(c), Vector(d).normalized(), Vector(up)
        s = (up - d * up.dot(d)).normalized()
        R, half = width / 2 - wire, max(0.0, length / 2 - width / 2)
        pts = []
        for end, sign in ((half, 1), (-half, -1)):
            for k in range(steps + 1):
                a = -math.pi / 2 + math.pi * k / steps
                pts.append(c + d * (end + sign * R * math.cos(a)) + s * (sign * R * math.sin(a)))
        self.tube(pts, wire, mat, segs=segs, closed=True)


def bend(corners, radius, steps=6):
    """polyline through `corners` with every inside corner rounded (quadratic arc of about `radius`), like a bent tube."""
    P = [Vector(c) for c in corners]
    out = [P[0]]
    for i in range(1, len(P) - 1):
        a, b = (P[i] - P[i - 1]), (P[i + 1] - P[i])
        la, lb = a.length, b.length
        a.normalize(); b.normalize()
        ang = a.angle(b, 0.0)
        if ang < 1e-3:
            out.append(P[i])
            continue
        d = min(radius * math.tan(ang / 2), la * 0.45, lb * 0.45)
        s, e = P[i] - a * d, P[i] + b * d
        for k in range(steps + 1):
            t = k / steps
            out.append(s * (1 - t) ** 2 + P[i] * 2 * t * (1 - t) + e * t * t)
    out.append(P[-1])
    return out


def resample(pts, step):
    """points every `step` metres along a polyline (ends kept)."""
    P = [Vector(p) for p in pts]
    out, carry = [P[0]], 0.0
    for a, b in zip(P, P[1:]):
        L = (b - a).length
        t = step - carry
        while t < L:
            out.append(a.lerp(b, t / L))
            t += step
        carry = L - (t - step)
    if (out[-1] - P[-1]).length > step * 0.3:
        out.append(P[-1])
    else:
        out[-1] = P[-1]
    return out
