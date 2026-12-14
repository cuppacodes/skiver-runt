"""Islands of chassis.005 whose centre lies in a box, grouped by material (count, tris, union bbox).
blender -b build/runt_clean.blend --python blender/probe_region.py -- x0 x1 y0 y1 z0 z1 [list]"""
import bpy, bmesh, os, sys
from collections import defaultdict
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
x0, x1, y0, y1, z0, z1 = map(float, a[:6])
LIST = len(a) > 6
me = bpy.data.objects[os.environ.get("PROBE_OBJ", "chassis.005")].data  # PROBE_OBJ=bodyshell ...
bm = bmesh.new(); bm.from_mesh(me)
seen = set()
groups = defaultdict(lambda: [0, 0, Vector((9, 9, 9)), Vector((-9, -9, -9)), []])
for f in bm.faces:
    if f.index in seen: continue
    st, faces = [f], []
    seen.add(f.index)
    while st:
        g = st.pop(); faces.append(g)
        for e in g.edges:
            for h in e.link_faces:
                if h.index not in seen:
                    seen.add(h.index); st.append(h)
    co = [v.co for g in faces for v in g.verts]
    lo = Vector((min(c.x for c in co), min(c.y for c in co), min(c.z for c in co)))
    hi = Vector((max(c.x for c in co), max(c.y for c in co), max(c.z for c in co)))
    c = (lo + hi) / 2
    if not (x0 <= c.x <= x1 and y0 <= c.y <= y1 and z0 <= c.z <= z1): continue
    mi = max(set(g.material_index for g in faces), key=lambda i: sum(1 for g in faces if g.material_index == i))
    gr = groups[mi]
    gr[0] += 1; gr[1] += len(faces)
    gr[2] = Vector(map(min, gr[2], lo)); gr[3] = Vector(map(max, gr[3], hi))
    gr[4].append((len(faces), c, hi - lo))
for mi, (n, t, lo, hi, items) in sorted(groups.items(), key=lambda kv: -kv[1][1]):
    print(f"[r] {mi:2d} {me.materials[mi].name:40s} islands {n:5d} faces {t:6d} lo {lo.x:+.2f},{lo.y:+.2f},{lo.z:+.2f} hi {hi.x:+.2f},{hi.y:+.2f},{hi.z:+.2f}")
    if LIST:
        for k, c, s in sorted(items, key=lambda i: -i[0])[:12]:
            print(f"[r]      {k:5d} c {c.x:+.2f},{c.y:+.2f},{c.z:+.2f} s {s.x:.2f},{s.y:.2f},{s.z:.2f}")
