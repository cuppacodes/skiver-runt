"""List chassis materials (faces, bbox) and loose islands, to find the pieces to split into mod parts.
blender -b build/runt_clean.blend --python blender/probe_parts.py -- [min_tris]"""
import bpy, bmesh, sys
from collections import Counter, defaultdict
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
MIN = int(argv[0]) if argv else 200
o = bpy.data.objects["chassis.005"]
me = o.data
print("[p] materials")
acc = defaultdict(lambda: [0, Vector((9, 9, 9)), Vector((-9, -9, -9))])
for p in me.polygons:
    a = acc[p.material_index]
    a[0] += 1
    for v in p.vertices:
        c = me.vertices[v].co
        a[1] = Vector(map(min, a[1], c)); a[2] = Vector(map(max, a[2], c))
for i, (n, lo, hi) in sorted(acc.items()):
    m = me.materials[i]
    imgs = sorted({nd.image.name for nd in m.node_tree.nodes if nd.type == "TEX_IMAGE" and nd.image}) if m and m.node_tree else []
    print(f"[p] {i:2d} {m.name if m else None:34s} {m.shader_properties.filename if m else '':32s} {n:6d} lo {lo.x:+.2f},{lo.y:+.2f},{lo.z:+.2f} hi {hi.x:+.2f},{hi.y:+.2f},{hi.z:+.2f} {imgs[:3]}")
bm = bmesh.new(); bm.from_mesh(me)
seen, isl = set(), []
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
    mats = Counter(me.materials[g.material_index].name for g in faces)
    isl.append((len(faces), lo, hi, mats))
print("[p] islands:", len(isl))
for n, lo, hi, mats in sorted(isl, key=lambda t: (round((t[1].y + t[2].y) / 2, 1), t[1].z)):
    if n >= MIN:
        c = (lo + hi) / 2; s = hi - lo
        print(f"[p] {n:6d} c {c.x:+.2f},{c.y:+.2f},{c.z:+.2f} s {s.x:.2f},{s.y:.2f},{s.z:.2f} {dict(mats.most_common(3))}")
