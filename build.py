"""Full pipeline: the base model's .blend -> prep -> textures -> rig -> export (Sollumz) -> engine audio -> carcols kit +
labels -> install into the FiveM test resource.

python build.py [--from prep|textures|rig|export|audio|kit] [--source base.blend] [--install DIR | --no-install]

resource/runt (repo) holds the resource's text files; build.py writes the kit's visibleMods / linkMods / slotNames
into its carcols.meta and the labels into client.lua (from build/out/mods.json), then copies everything plus the
gen8 build (stream/) and the gen9 build (stream_enhanced/) into the install folder, with the Detroit
Diesel 6-71 engine sound (audio/make_engine.py: audioconfig/ and sfx/dlc_runt/).
"""
import argparse, glob, json, os, re, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
SOURCE = os.environ.get("RUNT_SOURCE", "base.blend")  # the base model's blend (read only); RUNT_SOURCE_FRAG names its fragment
INSTALL = os.environ.get("RUNT_INSTALL")  # a server's resources/[vehicles]/runt to install into; unset = build only
RES = os.path.join(ROOT, "resource", "runt")
BUILD = os.path.join(ROOT, "build")
STEPS = ["prep", "textures", "rig", "export", "audio", "kit"]

MOD_ITEM = """        <Item>
          <modelName>{model}</modelName>
          <modShopLabel>{key}</modShopLabel>
          {linked}
          {off}
          <type>{slot}</type>
          <bone>{bone}</bone>
          <collisionBone>chassis</collisionBone>
          <cameraPos>VMCP_DEFAULT</cameraPos>
          <audioApply value="1.000000" />
          <weight value="20" />
          <turnOffExtra value="false" />
          <disableBonnetCamera value="false" />
          <allowBonnetSlide value="true" />
        </Item>"""
SLOT_ITEM = """        <Item>
          <slot>{slot}</slot>
          <name>{key}</name>
        </Item>"""
LINK_ITEM = """        <Item>
          <modelName>{model}</modelName>
          <bone>{bone}</bone>
          <turnOffExtra value="false" />
        </Item>"""
LIVERIES = ["Factory Fresh", "Rust Bucket", "Weathered"]  # runt_sign_1..3, tools/gentex.py livery_set
LABELS = ("-- mod kit labels (written by build.py from blender/mods.py)", "-- end mod kit labels")
MOD_TYPE = {"SPOILER": 0, "BUMPER_F": 1, "BUMPER_R": 2, "SKIRT": 3, "EXHAUST": 4, "CHASSIS": 5, "GRILL": 6, "BONNET": 7,
            "WING_L": 8, "WING_R": 9, "ROOF": 10, "PLTHOLDER": 25, "PLTVANITY": 26, "INTERIOR2": 28, "STEERING": 33,
            "KNOB": 34, "TRUNK": 37, "ENGINEBAY1": 39, "ENGINEBAY2": 40, "ENGINEBAY3": 41, "CHASSIS2": 42, "CHASSIS3": 43, "CHASSIS4": 44,
            "CHASSIS5": 45, "DOOR_L": 46, "DOOR_R": 47}  # eVehicleModType: the mod type scripts use for a slot

# GTA's generic Benny's parts: self-contained models (embedded textures) any kit lists by name, as peyote3's does, on
# bones blender/rig.py places for them (VANILLA_BONES, misc_x, misc_y). Vanilla shop labels: no AddTextEntry.
# (model, slot, slot label, bone, turnOffBones, shop label, linked model on its bone or None)
BOBBLES = ("mar1 mar2 mar3 bat1 bat2 bat3 bsk1 bsk2 bsk3 bsk4 foot1 foot2 foot3 og1 og2 og3 imp imp2 pogo1 pogo2 reap brd1 "
           "brd2 brd3 slh1 slh2 slh3 zom1 zom2 zom3 gc1 gc2 gc3 frnk1 frnk2 frnk3 mum1 mum2 mum3 wolf1 wolf2 wolf3 vamp1 "
           "vamp2 vamp3").split()
VANILLA = [("chistwheel_smod%d" % i, "VMT_STEERING", "Steering Wheel", "steeringwheel", ["steeringwheel"], "SMOD_STEER%d" % i, None)
           for i in range(1, 17)] + \
          [("knob_smod%d" % i, "VMT_KNOB", "Gear Knob", "misc_w", ["misc_w"], "SMOD_KNOB%d" % i, None) for i in range(1, 16)] + \
          [("plate_smod%d" % i, "VMT_PLTHOLDER", "Plate Surround", "misc_x", [], "SMOD_PLTH%d" % i, None) for i in range(1, 14)] + \
          [("vplate_smod%d" % i, "VMT_PLTVANITY", "Vanity Plate", "misc_y", ["misc_y"], "SMOD_VPLT%d" % i, None)
           for i in range(1, 17)] + \
          [("bobble_%s_head" % b, "VMT_INTERIOR2", "Bobblehead", "bobble_head", [], "BOBBLE_" + {"imp": "IMP1"}.get(b, b.upper()),
            ("bobble_%s_body" % b, "bobble_base")) for b in BOBBLES]


def write_kit(mods):
    """mods.json (export.py) -> the carcols kit's visibleMods, linkMods, slotNames, liveryNames and client.lua's
    AddTextEntry labels."""
    links = [m for m in mods if not m["slot"]]  # models fitted with another mod (on their own bone)
    mods = [m for m in mods if m["slot"]]
    lst = lambda tag, xs: "<%s>%s\n          </%s>" % (tag, "".join("\n            <Item>%s</Item>" % x for x in xs), tag) \
        if xs else "<%s />" % tag
    pos = lambda m: (MOD_TYPE[m["slot"][4:]], sum(1 for o in mods[:mods.index(m)] if o["slot"] == m["slot"]))
    clash = {}  # mods in other slots that hide the same stock bone can't go on together (a bed vs the cab guard)
    for m in mods:
        for o in mods:
            if o["slot"] != m["slot"] and set(m["off"]) & set(o["off"]):
                t, i = pos(m)
                clash.setdefault(t, {}).setdefault(i, {}).setdefault(pos(o)[0], []).append(pos(o)[1])
    for m in mods:
        m["key"] = "RUNT_" + m["id"].upper()
        m["linked"], m["off"] = lst("linkedModels", m["links"]), lst("turnOffBones", m["off"])
    for model, slot, slot_name, bone, off, key, link in VANILLA:
        mods.append({"model": model, "key": key, "slot": slot, "slot_name": slot_name, "bone": bone, "label": None,
                     "linked": lst("linkedModels", [link[0]] if link else []), "off": lst("turnOffBones", off)})
        links += [{"model": link[0], "bone": link[1]}] if link else []
    slots = {m["slot"]: m["slot_name"] for m in mods}
    skey = lambda slot: "RUNT_S_" + slot[4:]  # VMT_ROOF -> RUNT_S_ROOF
    p = os.path.join(RES, "data", "carcols.meta")
    s = open(p, encoding="utf-8").read()
    for tag, body in (("visibleMods", "\n".join(MOD_ITEM.format(**m) for m in mods)),
                      ("linkMods", "\n".join(LINK_ITEM.format(**m) for m in links)),
                      ("slotNames", "\n".join(SLOT_ITEM.format(slot=k, key=skey(k)) for k in slots)),
                      ("liveryNames", "\n".join("        <Item>RUNT_LIV%d</Item>" % (i + 1) for i in range(len(LIVERIES))))):
        block = "<%s>\n%s\n      </%s>" % (tag, body, tag) if body else "<%s />" % tag
        s, n = re.subn(r"<%s\s*/>|<%s>.*?</%s>" % (tag, tag, tag), lambda _: block, s, count=1, flags=re.S)
        assert n == 1, tag
    open(p, "w", encoding="utf-8", newline="\n").write(s)
    p = os.path.join(RES, "client.lua")
    s = open(p, encoding="utf-8").read()
    esc = lambda t: t.replace("\\", "\\\\").replace("'", "\\'")
    lines = ["AddTextEntry('%s', '%s')" % (m["key"], esc(m["label"])) for m in mods if m["label"]] + \
            ["AddTextEntry('%s', '%s')" % (skey(k), esc(v)) for k, v in slots.items()] + \
            ["AddTextEntry('RUNT_LIV%d', '%s')" % (i + 1, esc(n)) for i, n in enumerate(LIVERIES)]
    lua = lambda d: "{ %s }" % ", ".join("[%d] = %s" % (k, lua(v) if isinstance(v, dict) else "{ %s }" % ", ".join(map(str, v)))
                                         for k, v in sorted(d.items()))
    lines += ["-- [mod type] = { [mod index] = { [mod type it clears] = { mod indices } } }", "RUNT_CLASH = {"] + \
             ["    [%d] = %s," % (t, lua(d)) for t, d in sorted(clash.items())] + ["}"]
    block = "\n".join([LABELS[0]] + lines + [LABELS[1]])
    if LABELS[0] in s:
        s = re.sub(re.escape(LABELS[0]) + ".*?" + re.escape(LABELS[1]), lambda _: block, s, flags=re.S)
    else:
        s = s.rstrip("\n") + "\n\n" + block + "\n"
    open(p, "w", encoding="utf-8", newline="\n").write(s)
    print("mod kit: %d mods (%d of them GTA's) (+%d linked) in %d slots" % (len(mods), len(VANILLA), len(links), len(slots)))


def run(cmd, log):
    print(">", " ".join(cmd), ">", os.path.relpath(log, ROOT))
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = r.stdout + r.stderr
    open(log, "w", encoding="utf-8").write(out)
    if r.returncode != 0 or "Traceback" in out:
        print(out[-4000:])
        sys.exit("step failed: see " + log)
    for l in out.splitlines():  # summaries only (mod .yft sizes are in the log)
        if (l.startswith("[export]") and not re.search(r"runt_(?!hi\.)\w+\.yft", l)) or \
                any(w in l for w in ("WARNING", "MISSING", " textures, ")):
            print("  ", l)


def install(dst):
    gens = {"stream": "gen8", "stream_enhanced": "gen9"}  # legacy game gets gen8, GTA V Enhanced gen9
    os.makedirs(dst, exist_ok=True)
    for f in ("fxmanifest.lua", "client.lua", "tow.lua", "server.lua"):
        shutil.copy2(os.path.join(RES, f), os.path.join(dst, f))
    os.makedirs(os.path.join(dst, "data"), exist_ok=True)
    for f in glob.glob(os.path.join(RES, "data", "*.meta")):
        shutil.copy2(f, os.path.join(dst, "data", os.path.basename(f)))
    for folder, gen in gens.items():
        d = os.path.join(dst, folder)
        os.makedirs(d, exist_ok=True)
        for f in glob.glob(os.path.join(glob.escape(d), "runt*")):  # a removed mod mustn't linger ([vehicles] is a glob class)
            os.remove(f)
        files = sorted(glob.glob(os.path.join(BUILD, "out", gen, "runt*")))
        for f in files:
            shutil.copy2(f, d)
        print("installed %d files -> %s" % (len(files), d))
    for folder in ("audioconfig", "sfx"):  # the engine sound (build step "audio")
        shutil.rmtree(os.path.join(dst, folder), ignore_errors=True)
        shutil.copytree(os.path.join(BUILD, "audio", "out", folder), os.path.join(dst, folder))


def release(tag):
    """publish the installable resource as GitHub release <tag> at HEAD. IAmGtaBoy's licence allows re-uploads of the
    Detroit sound only on gta5-mods.com, so the zip leaves it out and runs on the Phantom's vanilla engine sound."""
    imgs = glob.glob(os.path.join(ROOT, "docs", "img", "*.jpg"))
    if not imgs or min(map(os.path.getmtime, imgs)) < os.path.getmtime(os.path.join(BUILD, "runt_rig.blend")):
        sys.exit("release: the README previews are older than the build: python tools/shots.py, then commit docs/img")
    git = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    if git("diff", "HEAD", "--name-only") or git("rev-list", "@{u}..HEAD"):  # content, not line-ending stat noise
        sys.exit("release: commit and push first")
    git("fetch", "--tags")
    stage = os.path.join(BUILD, "release")
    shutil.rmtree(stage, ignore_errors=True)
    dst = os.path.join(stage, "runt")
    install(dst)
    for folder in ("audioconfig", "sfx"):
        shutil.rmtree(os.path.join(dst, folder))
    fx = os.path.join(dst, "fxmanifest.lua")
    lines = [l for l in open(fx, encoding="utf-8") if not re.search(r"audioconfig/|sfx/|IAmGtaBoy", l)]
    open(fx, "w", encoding="utf-8").writelines(lines)
    vm = os.path.join(dst, "data", "vehicles.meta")
    s = open(vm, encoding="utf-8").read()
    assert "<audioNameHash>runt</audioNameHash>" in s
    open(vm, "w", encoding="utf-8").write(s.replace("<audioNameHash>runt</audioNameHash>", "<audioNameHash>phantom</audioNameHash>"))
    zipf = shutil.make_archive(os.path.join(BUILD, "runt-" + tag), "zip", stage)
    prev = git("describe", "--tags", "--abbrev=0")
    log = git("log", "--format=- %s", "--invert-grep", "--grep=^docs: todo hash", prev + "..HEAD" if prev else "-30")
    notes = ("Unzip into your server's resources and `ensure runt` (spawn code `runt`).\n\n"
             "The engine runs on the vanilla Phantom sound: the Detroit 6-71 sound is IAmGtaBoy's "
             "(https://www.gta5-mods.com/vehicles/detroit-6-71-diesel-sound-mod), which may be re-uploaded only on "
             "gta5-mods.com. `python build.py` from this repo downloads it and builds it in.\n\n"
             f"Changes{' since ' + prev if prev else ''}:\n{log}\n")
    subprocess.run(["gh", "release", "create", tag, zipf, "--target", git("rev-parse", "HEAD"),
                    "--title", "Skiver Runt " + tag, "--notes", notes], check=True, cwd=ROOT)
    git("fetch", "--tags")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", choices=STEPS, default="prep")
    ap.add_argument("--source", default=SOURCE)
    ap.add_argument("--blender", default=BLENDER)
    ap.add_argument("--install", default=INSTALL)
    ap.add_argument("--no-install", action="store_true")
    ap.add_argument("--release", metavar="TAG", help="then publish the resource as GitHub release TAG (e.g. v0.2.0)")
    a = ap.parse_args()
    todo = STEPS[STEPS.index(a.start):]
    bl = lambda blend, script, *args: [a.blender, "-b", "-noaudio", blend, "--python", os.path.join(ROOT, "blender", script),
                                       "--", *args]
    os.makedirs(BUILD, exist_ok=True)
    clean, rig = os.path.join(BUILD, "runt_clean.blend"), os.path.join(BUILD, "runt_rig.blend")
    if "prep" in todo:
        run(bl(a.source, "prep.py", clean, os.path.join(BUILD, "texrefs.json")), os.path.join(BUILD, "prep.log"))
    if "textures" in todo:
        run([sys.executable, os.path.join(ROOT, "tools", "textures.py"), os.path.join(BUILD, "texrefs.json"),
             os.path.join(BUILD, "textures")], os.path.join(BUILD, "textures.log"))
    if "rig" in todo:
        run(bl(clean, "rig.py", rig), os.path.join(BUILD, "rig.log"))
    if "export" in todo:
        shutil.rmtree(os.path.join(BUILD, "out"), ignore_errors=True)  # a dropped mod's old yft mustn't ship
        run(bl(rig, "export.py", os.path.join(BUILD, "out")), os.path.join(BUILD, "export.log"))
    if "audio" in todo:
        run([sys.executable, os.path.join(ROOT, "audio", "make_engine.py")], os.path.join(BUILD, "audio.log"))
    write_kit(json.load(open(os.path.join(BUILD, "out", "mods.json"))))
    if a.install and not a.no_install:
        install(a.install)
    if a.release:
        release(a.release)


if __name__ == "__main__":
    main()
