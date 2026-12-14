"""Depth maps of the truck seen from behind and ahead (nearest hit along Y per x/z cell), for placing lamps and plates.
blender -b build/runt_rig.blend --python blender/probe_geo.py -- [x0 x1 z0 z1 step]"""
import bpy, sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
x0, x1, z0, z1, st = map(float, argv) if argv else (-1.0, 1.0, -0.6, 1.0, 0.1)
dg = bpy.context.evaluated_depsgraph_get()
trees = []
for o in bpy.data.objects:
    if o.type == "MESH" and getattr(o, "sollum_type", "") == "sollumz_drawable_model" and not o.name.startswith("wheel"):
        trees.append((o.name, BVHTree.FromObject(o, dg)))  # in object space; drawable models sit at the origin


def depth(origin, d):
    best = None
    for name, t in trees:
        hit = t.ray_cast(origin, d)
        if hit[0] is not None and (best is None or hit[3] < best[1]):
            best = (name, hit[3], hit[0])
    return best


for label, oy, dy in (("REAR (hit y)", -4.0, 1.0), ("FRONT (hit y)", 5.0, -1.0)):
    print(f"[geo] {label}: rows z, cols x {x0}..{x1} step {st}")
    xs = [round(x0 + i * st, 3) for i in range(int(round((x1 - x0) / st)) + 1)]
    print("[geo]   z\\x " + " ".join(f"{x:+5.2f}" for x in xs))
    z = z1
    while z >= z0 - 1e-6:
        row = []
        for x in xs:
            h = depth(Vector((x, oy, z)), Vector((0, dy, 0)))
            row.append(f"{h[2].y:+5.2f}" if h else "  .  ")
        print(f"[geo] {z:+5.2f} " + " ".join(row))
        z -= st
