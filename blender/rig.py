"""Stage 2: build/runt_clean.blend -> build/runt_rig.blend (ready for Sollumz export).

blender -b build/runt_clean.blend --python blender/rig.py -- <out.blend>

1. images -> build/textures (shipped) or build/tex_vehshare (preview only; the game has those resident)
2. materials for new parts (generated textures, see tools/gentex.py)
3. lamps: the skull's eyes glow with the headlights; a DIY rear lamp bar (indicator, tail+brake, reverse pods each
   side) and amber front indicator pods; light ids in vertex alpha; matching light bones
4. plates: rear plate hung under the lamp bar with a plate lamp, front plate off-centre on the bumper
5. stock pieces the mod kit replaces (skull, chains, stacks, sunshade, cab guard, jerry cans, tools, fifth wheel) come off the
   chassis onto their own drawable models and misc_* bones, so a mod's turnOffBones can hide them; the sunshade and
   cab guard are rebuilt, the cans get their own hanger rails (mods.improve_stock)
6. LODs: the full mesh becomes VERY HIGH (exported to runt_hi.yft); HIGH/MED/LOW/VLOW are decimated, LOW/VLOW
   drop small loose bits and the cab interior
7. mod-kit parts (mods.py): objects mod_<id> with HIGH/MED/LOW meshes, written out by export.py
"""
import bpy, bmesh, math, os, sys
from collections import Counter, defaultdict
from mathutils import Matrix, Vector, kdtree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mods  # puts parts/lib (geo) on sys.path
import geo
from bl_ext.user_default.sollumz.sollumz_properties import LODLevel

argv = sys.argv[sys.argv.index("--") + 1:]
OUT = argv[0]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXDIRS = [os.path.join(ROOT, "build", d) for d in ("textures", "tex_vehshare")]
ARM = bpy.data.objects["runt"]
CHASSIS = bpy.data.objects["chassis.005"]
LIGHT = {"headlight_l": 1, "headlight_r": 2, "taillight_l": 3, "taillight_r": 4, "indicator_lf": 5, "indicator_rf": 6,
         "indicator_lr": 7, "indicator_rr": 8, "brakelight_l": 9, "brakelight_r": 10, "reversinglight_l": 12,
         "reversinglight_r": 13}


def log(*a):
    print("[rig]", *a, flush=True)


def tex_name(img):
    return os.path.splitext(os.path.basename(img.filepath.replace("\\", "/")))[0].lower() or img.name.lower()


# ------------------------------------------------------------------ 1. images
def find_tex(name):
    return next((os.path.join(d, name + ".dds") for d in TEXDIRS if os.path.exists(os.path.join(d, name + ".dds"))), None)


def relink_images():
    missing = []
    for img in bpy.data.images:
        name = tex_name(img)
        path = find_tex(name)
        if path:
            img.filepath = path
            img.reload()
        else:
            img.filepath_raw = "//" + name + ".dds"
            missing.append(name)
    log("images relinked; name-only:", sorted(set(missing)))


def load_img(name):
    img = bpy.data.images.get(name)
    if img is None:
        path = find_tex(name)
        img = bpy.data.images.load(path, check_existing=True) if path else bpy.data.images.new(name, 4, 4)
        img.name = name
        if not path:
            img.filepath_raw = "//" + name + ".dds"
    return img


# ------------------------------------------------------------------ 2. materials
def material(name, template, samplers, paint=None):
    """copy an existing material of the truck (keeps vanilla-like shader parameters) and point its samplers at
    our textures."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials[template].copy()
    m.name = name
    for n in m.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.name in samplers:
            n.image = load_img(samplers[n.name])
    if paint:
        m.sz_paint_layer = paint
    return m


def mesh_mat(tex):
    return material(tex, "vehicle_generic_detail2.006",
                    {"DiffuseSampler": tex, "BumpSampler": tex + "_n", "SpecSampler": tex + "_s"})


def cutout_material(tex):
    """vehicle_cutout (alpha-tested) for see-through mesh panels."""
    m = bpy.data.materials.get(tex)
    if m:
        return m
    from bl_ext.user_default.sollumz.ydr.shader_materials import create_shader
    m = create_shader("vehicle_cutout.sps")
    m.name = tex
    for n in m.node_tree.nodes:
        if n.type == "TEX_IMAGE":
            n.image = load_img({"DiffuseSampler": tex, "BumpSampler": tex + "_n", "SpecSampler": tex + "_s"}.get(n.name, "none"))
    return m


def plate_material():
    m = bpy.data.materials.get("runt_plate")
    if m:
        return m
    from bl_ext.user_default.sollumz.ydr.shader_materials import create_shader
    m = create_shader("vehicle_licenseplate.sps")
    m.name = "runt_plate"
    for n in m.node_tree.nodes:
        if n.type == "TEX_IMAGE":
            n.image = load_img({"PlateBgSampler": "plate01", "PlateBgBumpSampler": "plate01_n", "FontSampler": "vehicle_generic_plate_font",
                                "FontNormalSampler": "vehicle_generic_plate_font_n", "DirtSampler": "vehicle_genericmud_car"}.get(n.name, "none"))
    return m


# ------------------------------------------------------------------ 3/4. lamps and plates
def cell(colour):
    """unit-disc coords -> UV inside that colour's cell of runt_lamps (4 cells across)."""
    i = {"red": 0, "amber": 1, "clear": 2, "smoked": 3}[colour]
    return lambda x, y: ((i + 0.5 + 0.46 * x) / 4, 0.5 + 0.46 * y)


def skull_eyes():
    """two tiny lamp islands in the skull (id 0, never lit) -> glow with the headlights (left 1, right 2)."""
    me = CHASSIS.data
    lamp = [i for i, m in enumerate(me.materials) if m and m.shader_properties.filename == "vehicle_lightsemissive.sps"]
    col = me.color_attributes["Color 1"]
    n = 0
    for p in me.polygons:
        if p.material_index in lamp and p.center.y > 2.3:
            for li in p.loop_indices:
                c = col.data[li].color
                if round(c[3] * 255) == 0:
                    col.data[li].color = (c[0], c[1], c[2], LIGHT["headlight_l" if p.center.x < 0 else "headlight_r"] / 255)
                    n += 1
    log("skull eyes -> headlight ids:", n, "corners")


def lamp_pod(b, c, normal, r, depth, mats, lens):
    """black rubber pod on a short stalk: housing cylinder, galvanised bezel ring, lens(es) on the face."""
    c, n = Vector(c), Vector(normal).normalized()
    b.cyl(c - n * depth, c, r, mats["rubber"], segs=16, caps=True)
    b.lens(c + n * 0.0008, n, r, mats["galv"], lambda x, y: (x * r, y * r), 255, r_in=r * 0.84, segs=16)
    for colour, light, r0, r1 in lens:
        b.lens(c + n * 0.0016, n, r * r1, mats["lens"], cell(colour), light, r_in=r * r0, dome=0.006 if r0 == 0 else 0.0, segs=16)


def add_lamps_and_plates(mats):
    assert CHASSIS.matrix_world == CHASSIS.matrix_world.Identity(4), "chassis must sit at the origin"
    b = geo.Builder(CHASSIS.data, list(mats.values()))
    steel, back = mats["paint2"], Vector((0, -1, 0))
    # rear lamp bar: 12 mm flat bar bolted across the rear crossmember face (y -1.58, z 0.05..0.15)
    yb = -1.588
    b.box((0, yb, 0.10), (1.04, 0.012, 0.05), steel)
    for x in (-0.47, -0.2, 0.2, 0.47):  # bolt heads
        b.cyl((x, yb - 0.006, 0.10), (x, yb - 0.013, 0.10), 0.008, mats["galv"], segs=6)
    y = yb - 0.006
    bones = {}
    for s, sx in (("l", -1), ("r", 1)):
        ind, tail, rev = Vector((0.46 * sx, y, 0.10)), Vector((0.355 * sx, y, 0.10)), Vector((0.25 * sx, y, 0.10))
        lamp_pod(b, ind + back * 0.034, back, 0.034, 0.034, mats, [("amber", LIGHT["indicator_" + s + "r"], 0, 0.84)])
        lamp_pod(b, tail + back * 0.038, back, 0.042, 0.038, mats,
                 [("red", LIGHT["brakelight_" + s], 0, 0.42), ("red", LIGHT["taillight_" + s], 0.42, 0.84)])
        lamp_pod(b, rev + back * 0.030, back, 0.03, 0.030, mats, [("clear", LIGHT["reversinglight_" + s], 0, 0.84)])
        bones["indicator_" + s + "r"] = ind + back * 0.04
        bones["taillight_" + s] = tail + back * 0.044
        bones["brakelight_" + s] = tail + back * 0.044
        bones["reversinglight_" + s] = rev + back * 0.036
    # rear plate on two straps under the bar, with a hooded plate lamp (tail id) above it
    pz, py = -0.032, yb - 0.012
    for x in (-0.12, 0.12):
        b.box((x, yb - 0.004, 0.052), (0.025, 0.004, 0.06), mats["galv"])
    b.box((0, py + 0.002, pz), (0.33, 0.004, 0.172), steel)
    plate(b, mats["plate"], Vector((0, py - 0.0015, pz)), back)
    b.box((0, py - 0.012, 0.064), (0.09, 0.024, 0.014), steel, skip=("-z",))
    b.quad([(-0.04, py - 0.002, 0.057), (0.04, py - 0.002, 0.057), (0.04, py - 0.022, 0.057), (-0.04, py - 0.022, 0.057)],
           [cell("clear")(-0.6, -0.3), cell("clear")(0.6, -0.3), cell("clear")(0.6, 0.3), cell("clear")(-0.6, 0.3)],
           mats["lens"], LIGHT["taillight_l"])
    bones["platelight"] = Vector((0, py - 0.012, 0.05))
    bones["misc_x"] = Vector((0, py - 0.0015, pz))  # the rear plate's face: GTA's plate surrounds (build.py VANILLA)
    # front: off-centre plate on two stand-offs, amber indicator pods at the bumper ends (face y ~2.63)
    fwd, yf = Vector((0, 1, 0)), 2.638
    for x in (0.05, 0.29):
        b.box((x, yf - 0.02, -0.10), (0.03, 0.04, 0.03), steel)
    b.box((0.17, yf + 0.002, -0.10), (0.33, 0.004, 0.172), steel)
    plate(b, mats["plate"], Vector((0.17, yf + 0.0055, -0.10)), fwd)
    for s, sx in (("l", -1), ("r", 1)):
        c = Vector((0.405 * sx, yf - 0.005, -0.10))
        lamp_pod(b, c + fwd * 0.03, fwd, 0.028, 0.03, mats, [("amber", LIGHT["indicator_" + s + "f"], 0, 0.84)])
        bones["indicator_" + s + "f"] = c + fwd * 0.036
    b.close()
    return bones


def plate(b, mat, c, normal):
    """one 12x6 in (0.3048 x 0.1524 m) plate quad, UV 0..1; seen from the front +x is on the viewer's left."""
    w, h = 0.3048 / 2, 0.1524 / 2
    xs = (-w, w) if normal.y < 0 else (w, -w)
    pts = [c + Vector((xs[0], 0, -h)), c + Vector((xs[1], 0, -h)), c + Vector((xs[1], 0, h)), c + Vector((xs[0], 0, h))]
    b.quad(pts, [(0, 0), (1, 0), (1, 1), (0, 1)], mat, 255)


def add_bones(bones, template="headlight_l"):
    bpy.context.view_layer.objects.active = ARM
    ARM.hide_set(False)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = ARM.data.edit_bones
    tmpl = eb[template]
    vec, roll = tmpl.tail - tmpl.head, tmpl.roll
    for name, pos in bones.items():  # pos: a point, or a Matrix for a turned bone
        nb = eb.get(name) or eb.new(name)
        frame = pos if isinstance(pos, Matrix) else None
        pos = frame.to_translation() if frame else pos
        nb.head, nb.tail, nb.roll, nb.parent = pos, pos + vec, roll, eb["chassis"]
        if frame:
            nb.matrix = frame @ tmpl.matrix.to_quaternion().to_matrix().to_4x4()
    bpy.ops.object.mode_set(mode="OBJECT")
    flags = [f.name for f in ARM.data.bones[template].bone_properties.flags]
    for name in bones:
        bp = ARM.data.bones[name].bone_properties
        bp.flags.clear()
        for f in flags:
            bp.flags.add().name = f
    log("bones:", ", ".join(f"{k}({ARM.data.bones[k].bone_properties.calc_tag()})" for k in bones))



def drop_dead_extras():
    """the base model's extra_N bones carry nothing, so the shop listed extras that do nothing: remove them."""
    used = {vg.name for o in bpy.data.objects if o.type == "MESH" for vg in o.vertex_groups}
    used |= {o.parent_bone for o in bpy.data.objects if o.parent_bone}
    bpy.context.view_layer.objects.active = ARM
    ARM.hide_set(False)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = ARM.data.edit_bones
    dead = [b for b in eb if b.name.startswith("extra_") and b.name not in used]
    names = [b.name for b in dead]
    for b in dead:
        for c in b.children:
            c.parent = eb["chassis"]
        eb.remove(b)
    bpy.ops.object.mode_set(mode="OBJECT")
    log("dead extras dropped:", ", ".join(names) or "none")


# ------------------------------------------------------------------ 5. stock pieces -> own models / bones
# (model, bone, materials, boxes): an island goes to the model when its main material is listed and its bbox lies in
# one of the boxes (x0, x1, y0, y1, z0, z1); no boxes = anywhere. Found with probe_parts.py / probe_region.py and
# PREVIEW_PAINT renders. misc_a..c are taken (misc_c parents the exhaust smoke bones: hiding it would move them).
BEHIND_CAB = (-0.7, 0.7, -0.75, -0.12, -0.1, 1.2)
STOCK = [
    ("skull", "misc_d", {"goat_skull", "goat_skull_1", "vehicle_generic_detail2.005"}, [(-0.3, 0.3, 2.3, 2.9, -0.1, 1.0)]),
    ("chains", "misc_e", {"vehicle_generic_worn_chrome_diff.005"}, []),
    ("stacks", "misc_f", {"vehicle_generic_worn_chrome_diff.006", "vehicle_generic_worn_diff [DASHBOARD].002"},
     [(sx * a, sx * b, -0.47, -0.27, -0.4, 1.6) for sx in (1, -1) for a, b in ((0.74, 1.02),)]),
    ("visor", "misc_g", {"box5_diff.001"}, []),
    ("cage", "misc_h", {"vehicle_generic_worn_chrome_diff.004"}, [BEHIND_CAB]),
    ("cans", "misc_i", {"vehicle_generic_worn_diff [PRIMARY].002", "vehicle_generic_worn_diff [PRIMARY].003",
                        "halftrack_detail"}, [(-0.5, 0.5, -0.66, -0.24, 0.5, 1.12)]),
    ("tools", "misc_j", {"winky_engine.001", "pboat_worn_d [PRIMARY].001"}, [BEHIND_CAB]),
    ("fifth", "misc_k", {"phamtom_lock"}, []),  # the plate only: its mounting angles stay on the frame
    ("bobble", "misc_v", {"supermod_bob_mar1_d"}, [(-0.1, 0.1, 0.78, 0.96, 0.54, 0.8)]),  # dash bobblehead: dropped (GTA's own are mods)
    # the worn hood's centre hinge strip, left on the frame: a rod across the bay with the (rear-hinged) bonnet open
    ("hinge", "misc_v", {"rattruck_hd_interior", "rattruck_hd_interior.001"}, [(-0.03, 0.03, 1.0, 2.2, 0.5, 0.6)]),
    # the gear lever's knob (the rod stays) and the front plate, on bones GTA's knobs / vanity plates hide
    ("knob", "misc_w", {"details.001"}, [(-0.05, 0.04, 0.41, 0.52, 0.53, 0.70)]),
    ("plate_f", "misc_y", {"runt_plate"}, [(0.0, 0.35, 2.6, 2.7, -0.2, 0.0)]),
    # the Dominator V8 (pod filters, belts, headers) in the engine bay: ships only as the V8 Swap mod; the factory
    # engine is mods.engine_6071
    ("v8", "misc_t", {"vehicle_generic_detail2", "hustler_belt_d", "vehicle_generic_detail2.004", "kanjo_turbo",
                      "vehicle_generic_smallspecmap [PRIMARY]", "vehicle_generic_detail2.003", "smod_racedetail_d",
                      "vehicle_generic_doorshut [PRIMARY].001", "dominator_badges", "vehicle_generic_worn_chrome_diff.006",
                      "vehicle_generic_detail2.006"}, [(-0.5, 0.5, 1.15, 2.17, -0.5, 0.47)]),
    # the original grille bars, bent and gappy: ship only as the Bent Grille mod (in chrome)
    ("bentgrille", "misc_r", {"rattruck_hd_interior", "rattruck_hd_interior.001"}, [(-0.36, 0.36, 2.2, 2.38, -0.40, 0.44)]),
    # the radiator shell, a patchwork of overlapping repair sheets: mods.py draws a smooth factory one from it; it ships
    # only with the Bent Grille mod (linked model)
    ("shellworn", "misc_r", {"vehicle_generic_worn_diff [PRIMARY].003", "vehicle_generic_worn_diff [PRIMARY].005"},
     [(-0.5, 0.5, 2.0, 2.4, -0.45, 0.65)]),
    # the crumpled headlamp rims, reflector rings and buckets (the lit lenses stay): back with the Bent Grille
    ("lampworn", "misc_r", {"rattruck_hd_interior", "vehicle_generic_detail2.002"},
     [(sx * 0.37, sx * 0.62, 2.10, 2.32, 0.12, 0.44) for sx in (1, -1)]),
    # the drum tank slung as a front bumper, its filler cap, brackets and bolts: ships only as the Tank Bumper mod
    ("tank", "misc_p", {"vehicle_generic_worn_diff [PRIMARY].002", "vehicle_generic_worn_diff [DASHBOARD]",
                        "vehicle_generic_worn_chrome_diff.003"}, [(-0.62, 0.62, 2.26, 2.72, -0.3, 0.12)]),
    # off the bodyshell (5th field: the model they're cut from): the roof air horns with their mounts, the cab lights
    ("horns", "misc_l", {"vehicle_generic_worn_chrome_diff.003", "vehicle_generic_detail2.002"},
     [(sx * 0.27, sx * 0.47, -0.06, 0.6, 1.05, 1.3) for sx in (1, -1)], "bodyshell"),
    ("markers", "misc_m", {"vehicle_generic_worn_chrome_diff.003", "vehicle_generic_detail2.005"},
     [(sx * a, sx * b, 0.18, 0.52, 1.05, 1.2) for sx in (1, -1) for a, b in ((0.44, 0.56), (0.16, 0.28))] +
     [(-0.05, 0.05, 0.18, 0.52, 1.05, 1.2)], "bodyshell"),
]


NEW_STOCK = {"fenders": ("misc_n", (0, 1.68, 0.1)), "sides": ("misc_o", (0, 1.6, 0.3)), "bumper": ("misc_q", (0, 2.6, -0.1)),
             "grille": ("misc_s", (0, 2.3, 0.02)), "engine": ("misc_u", (0, 1.64, 0.0))}  # factory parts mods.py draws


# bones for GTA's generic Benny's parts (build.py VANILLA), test-fitted with their vanilla models. Knobs (knob_smod*)
# bring their own crank: from the bone 167.5 mm along X and 83 mm up, then a stem to the ball (centre 160 mm up). The
# bone sits on the stock rod's top, turned 180 deg so the crank reaches toward the driver. Bobbleheads: the body on
# bobble_base, the head 8 cm above on bobble_head (as peyote3), feet on the dash where the stock mariachi stood.
VANILLA_BONES = {"misc_w": Matrix.Translation((-0.008, 0.493, 0.55)) @ Matrix.Rotation(math.pi, 4, "Z"),
                 "bobble_base": Vector((0, 0.871, 0.601)), "bobble_head": Vector((0, 0.871, 0.681))}


def new_stock():
    """empty models on their own bones for the factory parts mods.improve_stock draws (front fenders, hood sides)."""
    bones = {}
    for name, (bone, pos) in NEW_STOCK.items():
        o = bpy.data.objects.new(name, bpy.data.meshes.new(name))
        for c in CHASSIS.users_collection:
            c.objects.link(o)
        o.parent = CHASSIS.parent
        o.sollum_type = "sollumz_drawable_model"
        o.drawable_model_properties.render_mask = CHASSIS.drawable_model_properties.render_mask
        o.vertex_groups.new(name=bone)
        bones[bone] = Vector(pos)
    return bones


def islands(bm):
    seen, out = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        st, faces = [f], []
        seen.add(f.index)
        while st:
            g = st.pop()
            faces.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        st.append(h)
        co = [v.co for g in faces for v in g.verts]
        lo = Vector((min(c.x for c in co), min(c.y for c in co), min(c.z for c in co)))
        hi = Vector((max(c.x for c in co), max(c.y for c in co), max(c.z for c in co)))
        out.append(([g.index for g in faces], Counter(g.material_index for g in faces).most_common(1)[0][0], lo, hi))
    return out


def inside(lo, hi, box):
    x0, x1, y0, y1, z0, z1 = box
    return min(x0, x1) <= lo.x and hi.x <= max(x0, x1) and y0 <= lo.y and hi.y <= y1 and z0 <= lo.z and hi.z <= z1


def submesh(src, name, keep):
    """copy of mesh `src` with only the faces in `keep` (unused verts and material slots dropped)."""
    me = src.copy()
    me.name = name
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in keep], context="FACES")
    bm.to_mesh(me)
    bm.free()
    used = {p.material_index for p in me.polygons}
    for i in reversed(range(len(me.materials))):
        if i not in used:
            me.materials.pop(index=i)
    return me


def split_stock():
    bones = {}
    for src in (CHASSIS, bpy.data.objects["bodyshell"]):
        group = src.vertex_groups[0].name
        split_from(src, group, [e for e in STOCK if (e[4] if len(e) > 4 else "chassis") == group], bones)
    return bones


def split_from(src, group, entries, bones):
    me = src.data
    bm = bmesh.new()
    bm.from_mesh(me)
    isl = islands(bm)
    bm.free()
    idx = {m.name: i for i, m in enumerate(me.materials) if m}
    taken = set()
    for name, bone, mats, boxes, *_ in entries:
        want = {idx[m] for m in mats}
        faces = set()
        for fs, dom, lo, hi in isl:
            if dom in want and (not boxes or any(inside(lo, hi, b) for b in boxes)) and not taken & set(fs[:1]):
                faces.update(fs)
        taken |= faces
        sub = submesh(me, name, faces)
        o = bpy.data.objects.new(name, sub)
        for c in src.users_collection:
            c.objects.link(o)
        o.parent = src.parent
        o.sollum_type = "sollumz_drawable_model"
        o.drawable_model_properties.render_mask = src.drawable_model_properties.render_mask
        assert [g.name for g in o.vertex_groups] == [group], list(o.vertex_groups)
        o.vertex_groups[0].name = bone  # the copied weights are all on group 0 (names live on the mesh copy)
        o.sz_lods.get_lod(LODLevel.HIGH).mesh = sub
        lo = Vector([min(v.co[k] for v in sub.vertices) for k in range(3)])
        hi = Vector([max(v.co[k] for v in sub.vertices) for k in range(3)])
        bones[bone] = (lo + hi) / 2
        log(f"stock {name:7s} -> {bone}: {len(sub.polygons)} faces, {len(sub.materials)} materials, "
            f"bbox {tuple(round(v, 2) for v in lo)} .. {tuple(round(v, 2) for v in hi)}")
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in taken], context="FACES")
    bm.to_mesh(me)
    bm.free()


# ------------------------------------------------------------------ 6. LODs
INTERIOR_SHADERS = {"vehicle_interior.sps", "vehicle_interior2.sps", "vehicle_dash_emissive.sps",
                    "vehicle_dash_emissive_opaque.sps", "vehicle_track2.sps"}
KEEP_SHADERS = {"vehicle_lightsemissive.sps", "vehicle_vehglass.sps", "vehicle_vehglass_inner.sps"}


def shader(m):
    return m.shader_properties.filename if m else ""


def tris(me):
    return sum(len(p.vertices) - 2 for p in me.polygons)


def reduced(src, name, target, drop_small=0.0, drop_interior=False):
    """copy of `src` without loose bits smaller than `drop_small` m (bbox diagonal) or interior faces, decimated to
    about `target` tris; each face then takes the vertex alpha (light id / tint) of the nearest original face."""
    me = src.copy()
    me.name = name
    bm = bmesh.new()
    bm.from_mesh(me)
    keep = {i for i, m in enumerate(me.materials) if shader(m) in KEEP_SHADERS}
    inner = {i for i, m in enumerate(me.materials) if drop_interior and (shader(m) in INTERIOR_SHADERS or (m and m.sz_paint_layer == "INTERIOR_DASH"))}
    kill = [f for f in bm.faces if f.material_index in inner]
    if drop_small:
        seen = set()
        for f in bm.faces:
            if f in seen:
                continue
            isl, stack = [], [f]
            seen.add(f)
            while stack:
                g = stack.pop()
                isl.append(g)
                for v in g.verts:
                    for h in v.link_faces:
                        if h not in seen:
                            seen.add(h)
                            stack.append(h)
            if any(g.material_index in keep for g in isl):
                continue
            co = [v.co for g in isl for v in g.verts]
            lo = Vector((min(c.x for c in co), min(c.y for c in co), min(c.z for c in co)))
            hi = Vector((max(c.x for c in co), max(c.y for c in co), max(c.z for c in co)))
            if (hi - lo).length < drop_small:
                kill.extend(isl)
    bmesh.ops.delete(bm, geom=list(set(kill)), context="FACES")
    bm.to_mesh(me)
    bm.free()
    if tris(me) > target:
        tmp = bpy.data.objects.new("tmp_lod", me)
        bpy.context.scene.collection.objects.link(tmp)
        d = tmp.modifiers.new("dec", "DECIMATE")
        d.ratio = target / tris(me)
        d.use_collapse_triangulate = True
        dg = bpy.context.evaluated_depsgraph_get()
        out = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        bpy.data.objects.remove(tmp)
        bpy.data.meshes.remove(me)
        me = out
        me.name = name
    restamp_alpha(src, me)
    return me


def restamp_alpha(src, dst):
    cs, cd = src.color_attributes.get("Color 1"), dst.color_attributes.get("Color 1")
    if not cs or not cd:
        return
    trees = {}
    by_mat = defaultdict(list)
    for p in src.polygons:
        a = Counter(round(cs.data[li].color[3] * 255) for li in p.loop_indices).most_common(1)[0][0]
        by_mat[p.material_index].append((p.center.copy(), a))
    for mi, items in by_mat.items():
        t = kdtree.KDTree(len(items))
        for i, (c, _) in enumerate(items):
            t.insert(c, i)
        t.balance()
        trees[mi] = (t, items)
    for p in dst.polygons:
        if p.material_index not in trees:
            continue
        t, items = trees[p.material_index]
        a = items[t.find(p.center)[1]][1] / 255
        for li in p.loop_indices:
            c = cd.data[li].color
            cd.data[li].color = (c[0], c[1], c[2], a)


# per model: HIGH / MED / LOW / VLOW as (target fraction of the full mesh or None = no mesh, drop_small, interior)
PLANS = {
    "chassis": [(0.30, 0, False), (0.11, 0.03, False), (0.035, 0.10, True), (0.010, 0.25, True)],
    "bodyshell": [(0.6, 0, False), (0.3, 0.02, False), (0.12, 0.06, True), (0.04, 0.15, True)],
    "steeringwheel": [(0.5, 0, False), (0.2, 0, False), None, None],
    "knob": [(0.5, 0, False), (0.2, 0, False), None, None],
    "dials": [(1.0, 0, False), None, None, None],
    "skull": [(0.4, 0, False), (0.15, 0, False), (0.05, 0, False), (0.015, 0.05, False)],
    "chains": [(0.2, 0, False), (0.06, 0, False), None, None],  # 51k tris of 4 cm links: thin detail, gone by LOW
}
GENERIC = [(1.0, 0, False), (0.5, 0, False), (0.25, 0.04, False), (0.1, 0.08, False)]
LEVELS = (LODLevel.HIGH, LODLevel.MEDIUM, LODLevel.LOW, LODLevel.VERYLOW)


def build_lods():
    for o in [o for o in bpy.data.objects if o.type == "MESH" and o.sollum_type == "sollumz_drawable_model"]:
        lods = o.sz_lods
        lods.active_lod_level = LODLevel.HIGH
        full = lods.high.mesh
        if not o.get("own_vh"):  # mods.improve_stock drew a finer VERY HIGH for this one
            lods.very_high.mesh = full
        base = o.name.split(".")[0]
        n = tris(full)
        meshes = [lods.get_lod(l).mesh for l in LEVELS]
        own = len({m.name for m in meshes if m}) > 1  # already has real LODs (wheels, hubs, suspension): keep them
        if n <= 400 and base not in PLANS:  # tiny parts (lenses, glass, hubs): the full mesh at every level
            for lvl, m in zip(LEVELS, meshes):
                if m is None:
                    lods.get_lod(lvl).mesh = full
            meshes = [lods.get_lod(l).mesh for l in LEVELS]
        if own or n <= 400 and base not in PLANS:
            log(f"{o.name:22s} keeps its LODs: " + " / ".join(str(tris(m)) if m else "-" for m in [full] + meshes))
            continue
        plan = PLANS.get(base, GENERIC)
        out = []
        for lvl, step in zip(LEVELS, plan):
            if step is None:
                lods.get_lod(lvl).mesh = None
                out.append("-")
                continue
            frac, small, inner = step
            if frac >= 1.0 and not small and not inner:
                me = full
            else:
                me = reduced(full, f"{base}_{lvl.name.lower()}", max(12, int(n * frac)), small, inner)
            lods.get_lod(lvl).mesh = me
            out.append(str(tris(me)))
        log(f"{o.name:22s} VH {n} -> " + " / ".join(out))


# the user's body budgets (tris, wheels apart: they are their own drawable). Rockstar's own sit lower: speedo
# 14.0k / 4.8k / 1.8k / 0.4k, phantom 13.1k / 6.4k / 1.6k / 0.7k.
BUDGET = {LODLevel.HIGH: 33000, LODLevel.MEDIUM: 22000, LODLevel.LOW: 8800, LODLevel.VERYLOW: 4290}
GONE_FAR = {"engine"}  # under the closed hood: no VERYLOW (vanilla drops engine detail sooner still)


def fit_budget():
    """decimate the body's bigger parts evenly until every LOD is within BUDGET. Runs last, on the shipping body."""
    body = [o for o in bpy.data.objects if o.type == "MESH" and o.sollum_type == "sollumz_drawable_model"
            and not o.name.startswith("wheel_")]
    for o in body:
        if o.name.split(".")[0] in GONE_FAR:
            o.sz_lods.get_lod(LODLevel.VERYLOW).mesh = None
    for lvl, cap in BUDGET.items():
        for _ in range(4):  # the decimator lands near, not on, its target
            n = {o: tris(o.sz_lods.get_lod(lvl).mesh) for o in body if o.sz_lods.get_lod(lvl).mesh}
            total = sum(n.values())
            if total <= cap:
                break
            big = [o for o in n if n[o] > 300 and not o.name.startswith(("window", "windscreen"))]  # glass keeps its tint
            k = (cap * 0.98 - total + sum(n[o] for o in big)) / sum(n[o] for o in big)
            for o in big:
                lod = o.sz_lods.get_lod(lvl)
                lod.mesh = reduced(lod.mesh, f"{o.name.split('.')[0]}_{lvl.name.lower()}_fit", max(12, int(n[o] * k)))
        log(f"LOD {lvl.name}: {total} tris (budget {cap})")
        assert total <= cap, f"{lvl.name} still {total} tris"


def factory_finish(misfit, paint2, black):
    """factory-new paint and chrome: no baked wear anywhere, it comes only from the liveries (gentex.livery_set). The
    body paint (vehicle_paint6_enveff) loses its worn base and patchy spec, and its rust layer (DiffuseSampler2) becomes
    livery 1, runt_sign_1, which is empty. The other worn paints (dash, cans, tank, shovels) lose their grimy base, all
    worn chrome turns clean, and the rusty Rat-Truck atlas goes: chrome outside (outside_to), painted in the bay, black
    underneath and, what is left, painted inside the cab (the Bent Grille's bars all chrome); the worn vinyl dash takes
    the dash colour. The Misfit Hood is a hood
    off another truck: the second paint colour."""
    for i, mt in enumerate(misfit.materials):
        if mt and mt.name == "vehicle_generic_worn_diff [PRIMARY].004":
            misfit.materials[i] = paint2
    swaps = {"DiffuseSampler": "runt_paint", "SpecSampler": "vehicle_generic_smallspecmap", "DiffuseSampler2": "runt_sign_1"}
    worn = [f"vehicle_generic_worn_diff [PRIMARY].00{n}" for n in (2, 3, 4, 5)] + \
           ["vehicle_generic_worn_diff [DASHBOARD]", "vehicle_generic_worn_diff [DASHBOARD].002", "pboat_worn_d [PRIMARY].001"]
    for name in worn:
        m = bpy.data.materials[name]
        for nd in m.node_tree.nodes:  # only the body paints' layer 2 is livery-mapped (UV1): the others keep theirs
            if nd.type == "TEX_IMAGE" and nd.name in swaps and (nd.name != "DiffuseSampler2" or "[PRIMARY].00" in name):
                nd.image = load_img(swaps[nd.name])
    for n in (3, 4, 5, 6, 7):
        m = bpy.data.materials[f"vehicle_generic_worn_chrome_diff.00{n}"]
        for nd in m.node_tree.nodes:
            if nd.type == "TEX_IMAGE" and nd.name in ("DiffuseSampler", "BumpSampler", "SpecSampler"):
                nd.image = load_img({"DiffuseSampler": "chrome", "BumpSampler": "chrome_n", "SpecSampler": "chrome_spec"}[nd.name])
    rusty = ("rattruck_hd_interior", "rattruck_hd_interior.001")
    chrome, shut = bpy.data.materials["vehicle_generic_worn_chrome_diff.003"], bpy.data.materials["vehicle_generic_doorshut [PRIMARY].002"]
    n, nb, nu = outside_to(rusty, chrome, shut, black)
    dash = bpy.data.materials["vehicle_generic_worn_diff [DASHBOARD].002"]
    ni = 0
    for o in [o for o in bpy.data.objects if o.type == "MESH" and getattr(o, "sollum_type", "") == "sollumz_drawable_model"]:
        for i, mt in enumerate(o.data.materials):
            if mt and mt.name in rusty:
                o.data.materials[i] = chrome if o.name == "bentgrille" else shut
            elif mt and mt.name == "bobcat_worn_ng_dash.001":  # torn, worn vinyl: a painted steel dash in the dash colour
                o.data.materials[i] = dash
            else:
                continue
            ni += 1
    log(f"factory finish: clean paints (livery 1), clean chrome, misfit hood in paint 2; rusty atlas: {n} outside faces "
        f"chromed, {nb} in the engine bay / wheel wells painted, {nu} underneath black, {ni} slots of the rest (cab inside, bent grille, worn dash) cleaned")


# the engine bay (firewall face to radiator shell, under the hood) and the front wheel wells: sheet steel, painted
BAY = [(-0.95, 0.95, 1.09, 2.13, -0.45, 0.75)] + [(sx * 0.68, sx * 1.15, 0.75, 2.2, -0.5, 0.1) for sx in (1, -1)]


def underneath(c, n):
    """under the body: facing down, below the frame line, or low behind the cab (frame, fifth wheel mounts)."""
    return n.z < -0.5 or c.z < -0.15 or (c.y < -0.3 and c.z < 0.2)


def outside_to(names, new_mat, bay_mat, under_mat):
    """faces of these materials seen from outside the truck (a ray along the normal, or one tipped 30 degrees, gets
    away; glass counts as solid) take new_mat: the rusty Rat-Truck atlas on the grille bars, headlight rims, mirror
    arms and handles goes chrome, the cab inside keeps it. In the BAY boxes they all take bay_mat (painted, as the
    hood's underside): the firewall, inner fenders and splash panels were chromed by the ray test through the gaps.
    Seen from outside but underneath() takes under_mat (black): the floor and frame underside, not chrome."""
    from mathutils.bvhtree import BVHTree
    objs = [o for o in bpy.data.objects if o.type == "MESH" and getattr(o, "sollum_type", "") == "sollumz_drawable_model"]
    trees = []
    for o in objs:
        mw = o.matrix_world
        trees.append(BVHTree.FromPolygons([mw @ v.co for v in o.data.vertices], [p.vertices for p in o.data.polygons]))

    def escapes(c, d):
        return all(t.ray_cast(c + d * 0.003, d, 3.0)[0] is None for t in trees)
    done = bay = under = 0
    for o in objs:
        if o.name == "bentgrille":  # all chrome: factory_finish
            continue
        me, mw = o.data, o.matrix_world
        idx = {i for i, m in enumerate(me.materials) if m and m.name in names}
        if not idx:
            continue
        for mt in (new_mat, bay_mat, under_mat):
            if mt.name not in [m.name for m in me.materials if m]:
                me.materials.append(mt)
        names_ = [m.name if m else None for m in me.materials]
        ni, nb, nu = names_.index(new_mat.name), names_.index(bay_mat.name), names_.index(under_mat.name)
        rot = mw.to_3x3()
        for p in me.polygons:
            if p.material_index not in idx:
                continue
            c, n = mw @ p.center, (rot @ p.normal).normalized()
            if any(inside(c, c, box) for box in BAY):
                p.material_index = nb
                bay += 1
                continue
            side = n.orthogonal().normalized()
            dirs = [n] + [(n + q * 0.58).normalized() for q in (side, -side, n.cross(side), -n.cross(side))]
            if any(escapes(c, d) for d in dirs):
                if underneath(c, n):
                    p.material_index = nu
                    under += 1
                else:
                    p.material_index = ni
                    done += 1
    return done, bay, under


# ------------------------------------------------------------------ run
relink_images()
log("chassis custom normals:", CHASSIS.data.has_custom_normals)
mats = {
    "lens": material("runt_lens", "vehicle_generic_detail2.005", {"DiffuseSampler": "runt_lamps"}),
    # the second paint colour (bars, racks, brackets, decks): clean like the body, worn only by the liveries
    "paint2": material("runt_paint2", "vehicle_generic_worn_diff [PRIMARY].003", {"DiffuseSampler": "runt_paint",
                       "SpecSampler": "vehicle_generic_smallspecmap", "DiffuseSampler2": "runt_sign_1"}, paint="SECONDARY"),
    "galv": mesh_mat("runt_galv"),
    "rubber": mesh_mat("runt_rubber"),
    "plate": plate_material(),
}
skull_eyes()
bones = add_lamps_and_plates(mats)
add_bones(bones)
stock = {**split_stock(), **new_stock()}
add_bones(stock, "misc_a")
add_bones({"misc_y": stock["misc_y"], **VANILLA_BONES}, "headlight_l")  # GTA's own parts want unturned bones: misc_a is turned 180 deg
misfit = bpy.data.objects.new("bonnet_misfit", mods.fit_hood(log))  # not linked: only the Misfit Hood mod reads it
wheel = bpy.data.objects["steeringwheel"]
chain = bpy.data.objects.new("steeringwheel_chain", wheel.data.copy())  # not linked: only the Chain Steering Wheel mod reads it
for lvl, frac in ((LODLevel.MEDIUM, 0.5), (LODLevel.LOW, 0.2)):  # as PLANS["steeringwheel"]
    chain.sz_lods.get_lod(lvl).mesh = reduced(chain.data, f"steeringwheel_chain_{lvl.name.lower()}", int(tris(chain.data) * frac))
mats.update({k: mesh_mat("runt_" + k) for k in ("wood", "canvas", "horn", "olive", "red", "blue", "tyre", "wrap", "engine")})
mats.update(mesh=cutout_material("runt_mesh"), paint=bpy.data.materials["vehicle_generic_worn_diff [PRIMARY].003"],
            bone=bpy.data.materials["goat_skull"], chrome=bpy.data.materials["vehicle_generic_worn_chrome_diff.003"],
            shut=bpy.data.materials["vehicle_generic_doorshut [PRIMARY].002"],
            badges=material("runt_badges", "ambulance_badges",
                            {"DiffuseSampler": "runt_badges", "BumpSampler": "runt_badges_n", "SpecSampler": "runt_badges"}))
factory_finish(misfit.data, mats["paint2"], mats["rubber"])
kit = mods.Kit(mats, {**{name: bpy.data.objects[name] for name in [e[0] for e in STOCK] + list(NEW_STOCK)},
                      "bonnet": bpy.data.objects["bonnet.002"], "bonnet_misfit": misfit, "steeringwheel": wheel,
                      "steeringwheel_chain": chain})
mods.improve_stock(kit, log)
build_lods()
mods.strip_door_badges(kit, log)
mods.build_mods(kit, log)
for name in ("skull", "chains", "tank", "bentgrille", "shellworn", "cage", "cans", "tools", "v8", "bobble", "hinge", "lampworn"):  # Mad Max parts: only their mods ship (they read these as base meshes)
    bpy.data.objects.remove(bpy.data.objects[name])
    log(f"stock {name} dropped: mod only")
drop_dead_extras()
fit_budget()
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True)
log("saved", OUT)
