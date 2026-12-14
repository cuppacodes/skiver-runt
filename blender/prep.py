"""Stage 1: the source blend -> build/runt_clean.blend.

blender -b <source.blend> --python blender/prep.py -- <out.blend> <texrefs.json>

- keeps only the base vehicle's fragment ($RUNT_SOURCE_FRAG; the source blend may hold other vehicles);
- removes the doubled wheels: each wheel bone had two meshes (.006/.007, drawn on top of each other) and two
  collision discs;
- lists every texture name the materials use (texrefs.json) for tools/textures.py.
"""
import bpy, json, os, re, sys

argv = sys.argv[sys.argv.index("--") + 1:]
OUT, TEXREFS = argv[0], argv[1]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAG = os.environ["RUNT_SOURCE_FRAG"]  # the base vehicle's fragment in the source blend
MODEL = "runt"  # the game model, Skiver Runt


def tree(o):
    yield o
    for c in o.children:
        yield from tree(c)


keep = set(tree(bpy.data.objects[FRAG]))
for o in list(bpy.data.objects):
    if o not in keep:
        bpy.data.objects.remove(o, do_unlink=True)

# doubled wheels: keep the first mesh and the first disc of each wheel bone
for o in list(bpy.data.objects):
    if re.fullmatch(r"wheel_[lr][fr]\.(child|col)\.007", o.name):
        print("[prep] removed doubled", o.name)
        bpy.data.objects.remove(o, do_unlink=True)

for o in bpy.data.objects:  # <frag>, <frag>.mesh, <frag>.col ... -> runt ...
    if o.name.startswith(FRAG):
        o.name = MODEL + o.name[len(FRAG):]
        if o.type == "ARMATURE":
            o.data.name = MODEL
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)


def tex_name(img):
    return os.path.splitext(os.path.basename(img.filepath.replace("\\", "/")))[0].lower() or img.name.lower()


refs = set()
for m in bpy.data.materials:
    if not m.node_tree:
        continue
    for n in m.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image:
            refs.add(tex_name(n.image))
json.dump(sorted(refs), open(TEXREFS, "w"), indent=1)

objs = [o for o in bpy.data.objects if o.type == "MESH"]
print(f"[prep] kept {len(objs)} meshes, {len(refs)} texture names, {len(bpy.data.materials)} materials")
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True)
