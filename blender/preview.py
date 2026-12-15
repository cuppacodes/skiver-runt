"""Preview renders, framed on the truck automatically.

blender -b file.blend --python blender/preview.py -- <outdir> [view ...]
views: fr34 fl34 rl34 rr34 front rear side top under, or name=cx,cy,cz@tx,ty,tz for a one-off camera.
env: PREVIEW_LOD=VERYHIGH|MEDIUM|LOW|VERYLOW shows that LOD (parts without one hidden, or HIGH for VERYHIGH); PREVIEW_HIDE=a,b hides objects by
name prefix; PREVIEW_MODS=all|id,id shows mod parts (objects named mod_<id>, hidden otherwise); PREVIEW_RES=w,h.
Only the left wheels are modelled (the game mirrors them): look from -x to see the tyres.
PREVIEW_CLAY=1 draws everything in one grey clay (shapes, not textures). PREVIEW_PRIMARY=r,g,b (linear) tints the body
paint, PREVIEW_SECONDARY the second paint, PREVIEW_DASH the dash; PREVIEW_LIVERY=N shows livery N.
PREVIEW_PAINT=3,17,22 (chassis material indices) paints those materials flat red/green/blue/yellow/magenta/cyan/
orange/white in that order and everything else grey, to tell which material is which piece.
PREVIEW_ZEBRA=1 makes the body paint a mirror under a striped sky: kinks and dents break the stripes (surface flow).
PREVIEW_OPEN=bonnet:50,door_dside_f:60 poses those bones open by the angle (degrees about the bone's X axis).
"""
import bpy, math, os, sys
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
outdir, want = os.path.abspath(argv[0]), argv[1:] or ["fr34", "rl34", "side", "front", "rear"]
os.makedirs(outdir, exist_ok=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
w, h = map(int, os.environ.get("PREVIEW_RES", "1280,720").split(","))
sc.render.resolution_x, sc.render.resolution_y = w, h
sc.eevee.taa_render_samples = 24
sc.view_settings.view_transform = "AgX"

if os.environ.get("PREVIEW_LOD"):
    from bl_ext.user_default.sollumz.sollumz_properties import LODLevel
    lvl = getattr(LODLevel, os.environ["PREVIEW_LOD"])
    for o in bpy.data.objects:
        if o.type == "MESH" and getattr(o, "sollum_type", "") == "sollumz_drawable_model":
            me = o.sz_lods.get_lod(lvl).mesh
            if me is None:  # no VERY HIGH (mods): the game shows their HIGH up close
                o.hide_render = lvl != LODLevel.VERYHIGH
            else:
                o.data = me
mods = set(filter(None, os.environ.get("PREVIEW_MODS", "").split(",")))
for o in bpy.data.objects:
    if o.name.startswith("mod_") and "all" not in mods and o.name[4:] not in mods:
        o.hide_render = True
    if any(o.name.startswith(p) for p in filter(None, os.environ.get("PREVIEW_HIDE", "").split(","))):
        o.hide_render = True
    if getattr(o, "sollum_type", "").startswith("sollumz_bound"):
        o.hide_render = True
# stock pieces a shown mod turns off (its mod_off bones = the stock objects' vertex group)
off = {b for o in bpy.data.objects if o.name.startswith("mod_") and not o.hide_render for b in o.get("mod_off", "").split(",") if b}
for o in bpy.data.objects:
    if o.type == "MESH" and any(vg.name in off for vg in o.vertex_groups):
        o.hide_render = True

def flat_mat(n, c, rough=0.5):
    m = bpy.data.materials.new(n)
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value, p.inputs["Roughness"].default_value = (*c, 1), rough
    return m


# the tyre shader's alpha hides the tyres in EEVEE: draw them in plain rubber
rubber = flat_mat("pv_rubber", (0.02, 0.02, 0.02), 0.8)
dials = flat_mat("pv_dials", (0.01, 0.01, 0.01), 0.2)
for o in bpy.data.objects:
    if o.type == "MESH":
        for i, m in enumerate(o.data.materials):
            if m and "tyre" in m.name:
                o.data.materials[i] = rubber
            if m and m.name.startswith("script_rt_"):  # live gauges: the game draws these render targets
                o.data.materials[i] = dials
for env, tag in (("PREVIEW_PRIMARY", "[PRIMARY]"), ("PREVIEW_SECONDARY", "[SECONDARY]"), ("PREVIEW_DASH", "[DASHBOARD]")):
    if not os.environ.get(env):  # tint a paint's base with the game's colour for that layer, linear r,g,b
        continue
    col = (*map(float, os.environ[env].split(",")), 1.0)
    for m in bpy.data.materials:
        if tag in m.name and m.node_tree and "DiffuseSampler" in m.node_tree.nodes:
            nt = m.node_tree
            src = nt.nodes["DiffuseSampler"].outputs["Color"]
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
            mix.inputs[0].default_value, mix.inputs[7].default_value = 1.0, col
            for lk in list(src.links):
                nt.links.new(mix.outputs[2], lk.to_socket)
            nt.links.new(src, mix.inputs[6])
if os.environ.get("PREVIEW_LIVERY"):  # show livery N (the game swaps runt_sign_1 for runt_sign_N)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    img = bpy.data.images.load(os.path.join(root, "build", "textures", f"runt_sign_{os.environ['PREVIEW_LIVERY']}.dds"))
    for m in bpy.data.materials:
        for nd in (m.node_tree.nodes if m.node_tree else []):
            if nd.type == "TEX_IMAGE" and nd.image and nd.image.name.startswith("runt_sign_1"):
                nd.image = img
if os.environ.get("PREVIEW_CLAY"):  # one light clay on everything: shows the shapes, not the textures
    clay = flat_mat("pv_clay", (0.6, 0.6, 0.6), 0.35)
    for o in bpy.data.objects:
        if o.type == "MESH":
            for i, m in enumerate(o.data.materials):
                if m and m.name != "pv_rubber":
                    o.data.materials[i] = clay

if os.environ.get("PREVIEW_PAINT"):
    PAL = [(1, 0, 0), (0, 1, 0), (0, 0.2, 1), (1, 1, 0), (1, 0, 1), (0, 1, 1), (1, 0.5, 0), (1, 1, 1)]
    flat = lambda n, c: (lambda m: (m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].__setattr__("default_value", (*c, 1)), m)[1])(bpy.data.materials.new(n))
    grey = flat("pv_grey", (0.12, 0.12, 0.12))
    for o in bpy.data.objects:
        if o.type == "MESH" and not o.name.startswith("chassis"):
            o.data.materials.clear(); o.data.materials.append(grey)
    ch = next(o for o in bpy.data.objects if o.name.startswith("chassis") and o.type == "MESH")
    want_idx = [int(i) for i in os.environ["PREVIEW_PAINT"].split(",")]
    for i in range(len(ch.data.materials)):
        ch.data.materials[i] = flat("pv_%d" % i, PAL[want_idx.index(i) % len(PAL)]) if i in want_idx else grey

if os.environ.get("PREVIEW_OPEN"):
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    for item in os.environ["PREVIEW_OPEN"].split(","):
        bone, deg = item.split(":")
        pb = arm.pose.bones[bone]
        pb.rotation_mode = "XYZ"
        pb.rotation_euler.x = math.radians(float(deg))
zebra = bool(os.environ.get("PREVIEW_ZEBRA"))
if zebra:
    mirror = flat_mat("pv_mirror", (0.9, 0.9, 0.9), 0.02)
    mirror.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0
    for o in bpy.data.objects:
        if o.type == "MESH":
            for i, m in enumerate(o.data.materials):
                if m and "[PRIMARY]" in m.name:
                    o.data.materials[i] = mirror

# frame on visible meshes
pts = [o.matrix_world @ Vector(c) for o in bpy.data.objects if o.type == "MESH" and not o.hide_render for c in o.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
ctr, size = (lo + hi) / 2, (hi - lo).length
print(f"[preview] bounds {tuple(round(v, 2) for v in lo)} .. {tuple(round(v, 2) for v in hi)}")

world = sc.world or bpy.data.worlds.new("w")
sc.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.45, 0.45, 0.47, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0
if zebra:  # horizontal black / white bands round the sky, by the view direction's height
    nt = world.node_tree
    tc, sep, mul, sin, gt = (nt.nodes.new(t) for t in ("ShaderNodeTexCoord", "ShaderNodeSeparateXYZ", "ShaderNodeMath",
                                                        "ShaderNodeMath", "ShaderNodeMath"))
    mul.operation, mul.inputs[1].default_value, sin.operation = "MULTIPLY", 40.0, "SINE"
    gt.operation, gt.inputs[1].default_value = "GREATER_THAN", 0.0
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], mul.inputs[0])
    nt.links.new(mul.outputs[0], sin.inputs[0])
    nt.links.new(sin.outputs[0], gt.inputs[0])
    nt.links.new(gt.outputs[0], nt.nodes["Background"].inputs[0])
bpy.ops.mesh.primitive_plane_add(size=60, location=(ctr.x, ctr.y, lo.z - 0.005))
gm = bpy.data.materials.new("ground")
gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.3, 0.29, 0.27, 1)
bpy.context.active_object.data.materials.append(gm)
if "under" in want:
    bpy.context.active_object.hide_render = True
for name, energy, rot in (("sun", 3.0, (40, 10, -35)), ("rim", 1.2, (-50, 0, 150))):
    L = bpy.data.lights.new(name, "SUN")
    L.energy = energy
    lo_ = bpy.data.objects.new(name, L)
    sc.collection.objects.link(lo_)
    lo_.rotation_euler = tuple(math.radians(a) for a in rot)

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.lens = 50
sc.collection.objects.link(cam)
sc.camera = cam
d = size * 1.45
VIEWS = {
    "fr34": (0.7, 0.75, 0.35), "fl34": (-0.7, 0.75, 0.35), "rl34": (-0.7, -0.75, 0.4), "rr34": (0.7, -0.75, 0.4),
    "front": (0.02, 1, 0.12), "rear": (0.02, -1, 0.15), "side": (1, 0.0, 0.08), "top": (0.001, 0.0, 1),
    "under": (0.5, 0.6, -0.6),
}
for v in want:
    if "=" in v:
        name, spec = v.split("=")
        c, t = spec.split("@")
        loc, tgt = Vector(map(float, c.split(","))), Vector(map(float, t.split(",")))
    else:
        name, tgt = v, ctr
        loc = ctr + Vector(VIEWS[v]).normalized() * d
    cam.location = loc
    cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = os.path.join(outdir, name + ".png")
    bpy.ops.render.render(write_still=True)
print("[preview] done", outdir)
