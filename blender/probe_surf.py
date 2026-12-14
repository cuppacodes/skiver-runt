"""Height / depth maps of the stock body (chassis, bodyshell, doors, bonnet; no split stock pieces, no wheels).
blender -b build/runt_rig.blend --python blender/probe_surf.py -- top|back|side|front a0 a1 b0 b1 step
top: z of the first hit looking down, rows y (b), cols x (a); back: y looking forward from behind, rows z, cols x;
front: y looking back; side: x looking from +x, rows z, cols y."""
import bpy, sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree

a = sys.argv[sys.argv.index("--") + 1:]
mode = a[0]
a0, a1, b0, b1, st = map(float, a[1:6])
BODY = ("chassis", "bodyshell", "door_", "bonnet", "windscreen", "window_")
dg = bpy.context.evaluated_depsgraph_get()
trees = [BVHTree.FromObject(o, dg) for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(BODY)
         and getattr(o, "sollum_type", "") == "sollumz_drawable_model"]
def cast(o, d):
    best = None
    for t in trees:
        h = t.ray_cast(o, d)
        if h[0] is not None and (best is None or h[3] < best[3]):
            best = h
    return best
cols = [round(a0 + i * st, 3) for i in range(int(round((a1 - a0) / st)) + 1)]
rows = [round(b1 - i * st, 3) for i in range(int(round((b1 - b0) / st)) + 1)]
print(f"[s] {mode}  " + " ".join(f"{c:+6.2f}" for c in cols))
for r in rows:
    out = []
    for c in cols:
        if mode == "top": h = cast(Vector((c, r, 5)), Vector((0, 0, -1))); v = h[0].z if h else None
        elif mode == "back": h = cast(Vector((c, -5, r)), Vector((0, 1, 0))); v = h[0].y if h else None
        elif mode == "front": h = cast(Vector((c, 6, r)), Vector((0, -1, 0))); v = h[0].y if h else None
        else: h = cast(Vector((5, c, r)), Vector((-1, 0, 0))); v = h[0].x if h else None
        out.append(f"{v:+6.2f}" if v is not None else "   .  ")
    print(f"[s] {r:+5.2f} " + " ".join(out))
