"""Stage 3: export build/runt_rig.blend with Sollumz -> <outdir>/gen8 (legacy) and <outdir>/gen9 (GTA V Enhanced).

blender -b build/runt_rig.blend --python blender/export.py -- <outdir>

runt.yft (HIGH..VLOW), runt_hi.yft (VERY HIGH), runt.ytd (every texture the exported materials use that is
in build/textures, plus every runt_sign_N livery; vehshare textures and render targets are referenced by name only), and one runt_<id>.yft per
mod-shop part (objects mod_<id> from blender/mods.py) with <outdir>/mods.json for build.py's carcols kit.
"""
import bpy, json, os, shutil, sys
from mathutils import Matrix
from bl_ext.user_default.sollumz.sollumz_properties import LODLevel

argv = sys.argv[sys.argv.index("--") + 1:]
OUTDIR = os.path.abspath(argv[0])
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXDIR = os.path.normcase(os.path.join(ROOT, "build", "textures"))
ARM = bpy.data.objects["runt"]


def tree(o):
    yield o
    for c in o.children:
        yield from tree(c)


def lod_meshes(o):
    yield o.data
    if getattr(o, "sollum_type", "") == "sollumz_drawable_model":
        for lvl in LodLevels:
            me = o.sz_lods.get_lod(lvl).mesh
            if me:
                yield me
    for n in o.get("lods", []):
        yield bpy.data.meshes[n]


LodLevels = (LODLevel.VERYHIGH, LODLevel.HIGH, LODLevel.MEDIUM, LODLevel.LOW, LODLevel.VERYLOW)
objs = list(tree(ARM))
mods = sorted((o for o in bpy.data.objects if o.name.startswith("mod_")), key=lambda o: o["mod_order"])
images = set()
for o in objs + mods:
    if o.type != "MESH":
        continue
    for m in {me.materials[i] for me in lod_meshes(o) for i in {p.material_index for p in me.polygons}} - {None}:  # with faces
        if m.node_tree:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image:
                    n.texture_properties.embedded = False
                    if os.path.normcase(os.path.dirname(bpy.path.abspath(n.image.filepath))) == TEXDIR:
                        images.add(n.image)
for f in sorted(os.listdir(TEXDIR)):  # liveries: only sign_1 is on a material, the game swaps in the others by name
    if f.startswith("runt_sign_") and f.endswith(".dds"):
        images.add(bpy.data.images.load(os.path.join(TEXDIR, f), check_existing=True))
txds = bpy.context.scene.sz_txds
while len(txds.texture_dictionaries):
    txds.texture_dictionaries.remove(0)
txd = txds.new_texture_dictionary("runt")
for img in sorted(images, key=lambda i: i.name):
    txd.new_texture(img)
print(f"[export] runt.ytd: {len(images)} textures")

bpy.ops.object.select_all(action="DESELECT")
for o in objs:
    o.hide_set(False)
    o.select_set(True)
shutil.rmtree(OUTDIR, ignore_errors=True)  # a removed mod mustn't linger
os.makedirs(OUTDIR, exist_ok=True)
res = bpy.ops.sollumz.export_assets(directory=OUTDIR + os.sep, direct_export=True, use_custom_settings=True,
                                    target_formats={"NATIVE"}, target_versions={"GEN8", "GEN9"},
                                    limit_to_selected=True, apply_transforms=False, export_ytds=True,
                                    export_ytds_include="ALL")
print("[export]", res, "->", OUTDIR)


# mod-shop parts, one .yft each like the vanilla kits: a one-bone fragment (<model>_ng at the origin), rigid geometry in
# the attach bone's space, HIGH/MED/LOW, no physics, textures from runt.ytd
with open(os.path.join(OUTDIR, "mods.json"), "w") as f:
    json.dump([{"model": "runt_" + o.name[4:], "id": o.name[4:], "slot": o["mod_slot"], "slot_name": o["mod_slot_name"],
                "label": o["mod_label"], "bone": o["mod_bone"], "off": [b for b in o["mod_off"].split(",") if b],
                "links": ["runt_" + i for i in o["mod_links"].split(",") if i]} for o in mods], f, indent=1)
draw = next(c for c in ARM.children if c.sollum_type == "sollumz_drawable")
arms = []
for o in mods:
    name = "runt_" + o.name[4:]
    to_bone = ARM.data.bones[o["mod_bone"]].matrix_local.inverted() @ ARM.matrix_world.inverted() @ o.matrix_world
    meshes = [o.data] + [bpy.data.meshes[n] for n in o["lods"]]
    for me in meshes:
        me.transform(to_bone)
    sk = bpy.data.armatures.new(name + ".skel")
    ao = bpy.data.objects.new(name, sk)
    bpy.context.scene.collection.objects.link(ao)
    ao.sollum_type = "sollumz_fragment"
    bpy.context.view_layer.objects.active = ao
    bpy.ops.object.mode_set(mode="EDIT")
    eb = sk.edit_bones.new(name + "_ng")
    eb.head, eb.tail = (0, 0, 0), (0, 0.05, 0)
    bpy.ops.object.mode_set(mode="OBJECT")
    root = sk.bones[name + "_ng"]
    root.bone_properties.tag = 0
    for f in ("RotX", "RotY", "RotZ", "TransX", "TransY", "TransZ"):
        root.bone_properties.flags.add().name = f
    dr = bpy.data.objects.new(name + ".mesh", None)
    bpy.context.scene.collection.objects.link(dr)
    dr.sollum_type = "sollumz_drawable"
    dr.parent = ao
    for k in ("lod_dist_high", "lod_dist_med", "lod_dist_low", "lod_dist_vlow"):
        setattr(dr.drawable_properties, k, getattr(draw.drawable_properties, k))
    o.name = name + "_model"
    o.matrix_world = Matrix()
    o.parent = dr
    o.matrix_parent_inverse = Matrix()
    o.sollum_type = "sollumz_drawable_model"
    o.drawable_model_properties.render_mask = 255
    for lvl, me in zip((LODLevel.HIGH, LODLevel.MEDIUM, LODLevel.LOW), meshes):
        o.sz_lods.get_lod(lvl).mesh = me
    o.sz_lods.active_lod_level = LODLevel.HIGH
    arms.append(ao)
bpy.ops.object.select_all(action="DESELECT")
for ao in arms:
    for x in tree(ao):
        x.hide_set(False)
        x.select_set(True)
res = bpy.ops.sollumz.export_assets(directory=OUTDIR + os.sep, direct_export=True, use_custom_settings=True,
                                    target_formats={"NATIVE"}, target_versions={"GEN8", "GEN9"},
                                    limit_to_selected=True, apply_transforms=False, export_ytds=False)
print("[export] mods", res, len(arms))
for root, _, files in os.walk(OUTDIR):
    for f in sorted(files):
        p = os.path.join(root, f)
        print(f"[export]   {os.path.relpath(p, OUTDIR)}  {os.path.getsize(p) / 1048576:.1f} MiB")
