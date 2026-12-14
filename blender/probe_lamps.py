"""Print every connected island of lamp-shader faces (centroid, size, vertex alpha) and the armature's light bones.
blender -b build/runt_rig.blend --python blender/probe_lamps.py"""
import bpy, bmesh
from collections import Counter
from mathutils import Vector

for o in bpy.data.objects:
    if o.type != "MESH" or getattr(o, "sollum_type", "") != "sollumz_drawable_model":
        continue
    idx = [i for i, s in enumerate(o.material_slots) if s.material and "emissive" in (s.material.shader_properties.filename or "")]
    if not idx:
        continue
    bm = bmesh.new()
    bm.from_mesh(o.data)
    col = bm.loops.layers.color.get("Color 1") or bm.loops.layers.float_color.get("Color 1")
    faces = {f for f in bm.faces if f.material_index in idx}
    seen = set()
    for f in faces:
        if f in seen:
            continue
        isl, stack = [], [f]
        seen.add(f)
        while stack:
            g = stack.pop()
            isl.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h in faces and h not in seen:
                        seen.add(h)
                        stack.append(h)
        pts = [o.matrix_world @ v.co for g in isl for v in g.verts]
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        a = Counter(round(l[col][3] * 255) for g in isl for l in g.loops) if col else {}
        mat = o.material_slots[isl[0].material_index].material.name
        print(f"[lamp] {o.name:12s} {mat:32s} faces={len(isl):4d} ctr=({(lo.x+hi.x)/2:+.2f},{(lo.y+hi.y)/2:+.2f},{(lo.z+hi.z)/2:+.2f}) size=({hi.x-lo.x:.2f},{hi.y-lo.y:.2f},{hi.z-lo.z:.2f}) alpha={dict(a)}")
    bm.free()

arm = bpy.data.objects["runt"]
for b in arm.data.bones:
    if any(k in b.name for k in ("light", "indicator", "plate", "exhaust", "neon", "overheat", "engine", "dashglow")):
        print(f"[bone] {b.name:16s} head={tuple(round(v, 2) for v in (arm.matrix_world @ b.head_local))}")
