"""Build build/textures/<name>.dds, the textures runt.ytd ships.

usage: python tools/textures.py <texrefs.json> <outdir>

texrefs.json (written by blender/prep.py) lists every texture name runt's materials use. For each:
- skip vehshare textures (resident for every vehicle) and render targets (script_rt_*: the game draws those);
- take the shipped copy (build/tex_orig) or the one recovered from the game (build/tex_vanilla);
- anything bigger than MAX px is shrunk and re-encoded as DXT1 (opaque) or DXT5 with a full mip chain;
- the base model's cold, modern cab interior is re-graded in place (RESTYLE), so every UV still lands on the same detail;
- names with no source get a generated stand-in (SUBSTITUTES).
"""
import io, json, os, shutil, struct, sys
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = [os.path.join(ROOT, "build", "tex_orig"), os.path.join(ROOT, "build", "tex_vanilla")]
MAX = 1024
# in vehshare.ytd (checked against the game with `assetinfo game ytd vehshare`)
VEHSHARE = {
    "vehicle_generic_glasswindows2", "vehicle_generic_detail2", "vehicle_generic_doorshut",
    "vehicle_generic_doorshut_normal", "vehicle_generic_tyrewallblack", "vehicle_generic_glassdirt",
    "vehicle_generic_detail2_normal", "vehicle_generic_detail_spec", "vehicle_genericmud_car",
    "vehicle_generic_tyrewall_spec", "vehicle_generic_tyrewall_dirt", "vehicle_generic_tyrewall_normal",
    "vehicle_generic_leather2_n", "vehicle_generic_smallspecmap", "vehicle_generic_black_plastic",
}
SKIP = {"none", "givemechecker"}
# smaller caps (px) so runt.ytd stays well under FiveM's 16 MiB: small, hidden or rarely seen parts
CAPS = {"goat_skull_1": 512, "smod_racedetail_d": 256, "smod_racedetail_s": 256, "winky_engine_n": 512,
        "winky_engine_spec": 512, "rattruck_hd_interior": 512, "rattruck_hd_interior_n": 512, "details": 512}
GEN_SPEC = 256  # generated _s maps: tileable specular, low frequency


def write_dds(img: Image.Image, path: str):
    """DXT1 if the alpha is all opaque, else DXT5; every mip level down to 4 px."""
    opaque = img.mode != "RGBA" or img.getchannel("A").getextrema()[0] == 255
    img = img.convert("RGBA")
    fmt = "DXT1" if opaque else "DXT5"
    levels, header, cur = [], None, img
    while True:
        buf = io.BytesIO()
        cur.save(buf, "DDS", pixel_format=fmt)
        data = buf.getvalue()
        header = header or bytearray(data[:128])
        levels.append(data[128:])
        if min(cur.size) <= 4:
            break
        cur = img.resize((max(1, cur.size[0] // 2), max(1, cur.size[1] // 2)), Image.LANCZOS)
    struct.pack_into("<I", header, 8, struct.unpack_from("<I", header, 8)[0] | 0x20000)  # DDSD_MIPMAPCOUNT
    struct.pack_into("<I", header, 28, len(levels))
    struct.pack_into("<I", header, 108, struct.unpack_from("<I", header, 108)[0] | 0x400008)  # COMPLEX | MIPMAP
    with open(path, "wb") as f:
        f.write(header)
        for lv in levels:
            f.write(lv)
    return fmt, len(levels)


def sign_stand_in(size=256) -> Image.Image:
    """cs1_01_signs2 (a map sign texture, not in any vehicle txd): a faded yellow road sign with black chevrons."""
    import random
    rnd = random.Random(7)
    im = Image.new("RGBA", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            chevron = ((x + abs(y - size // 2)) // (size // 6)) % 2 == 0
            r, g, b = (34, 30, 26) if chevron else (196, 160, 52)
            rust = rnd.random() < 0.08 + 0.25 * (y / size) ** 3  # rust pools at the bottom
            if rust:
                r, g, b = 112 + rnd.randint(-20, 20), 58 + rnd.randint(-10, 10), 30
            n = rnd.randint(-12, 12)
            px[x, y] = (max(0, min(255, r + n)), max(0, min(255, g + n)), max(0, min(255, b + n)), 255)
    return im


SUBSTITUTES = {"cs1_01_signs2": sign_stand_in}

# brightness -> colour: deep oxblood, saddle brown, worn tan
LEATHER = [(0.0, (40, 22, 14)), (0.4, (128, 72, 42)), (1.0, (196, 142, 92))]


def leather(im, box=(0, 0, 1, 1)):
    """dark worn plastic -> brown leather by brightness, in box (fractions x0, y0, x1, y1); highlights (tears, foam)
    are squashed so they read as scuffs on the leather, not holes."""
    a = np.asarray(im).astype(np.float32)
    h, w = a.shape[:2]
    x0, y0, x1, y1 = round(box[0] * w), round(box[1] * h), round(box[2] * w), round(box[3] * h)
    t = np.clip(a[y0:y1, x0:x1, :3] @ np.float32([0.299, 0.587, 0.114]) / (255 * 0.28), 0, 1)
    t = np.where(t < 0.6, t, 0.6 + (t - 0.6) * 0.35)
    xs = [p for p, _ in LEATHER]
    a[y0:y1, x0:x1, :3] = np.stack([np.interp(t, xs, [c[i] for _, c in LEATHER]) for i in range(3)], -1)
    return Image.fromarray(a.round().astype(np.uint8), im.mode)


def warm(im, k=(1.05, 0.96, 0.80)):
    """warm grade: brushed silver -> champagne / aged brass, white print -> cream."""
    a = np.asarray(im).astype(np.float32)
    a[..., :3] = np.clip(a[..., :3] * np.float32(k), 0, 255)
    return Image.fromarray(a.round().astype(np.uint8), im.mode)


RESTYLE = {
    "bobcat_worn_ng_dash": leather,  # dash top, door tops, trim
    "bobcat_worn_ng_detail": lambda im: leather(warm(im), (0, 0.545, 0.655, 1)),  # gauge panel; the door cards below
    "rattruck_hd_interior": lambda im: warm(im, (1.06, 0.98, 0.86)),  # cab back, floor planks
}


def main():
    refs, outdir = json.load(open(sys.argv[1])), sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    for f in os.listdir(outdir):
        os.remove(os.path.join(outdir, f))
    total = 0
    for name in sorted(set(refs)):
        if name in VEHSHARE or name in SKIP or name.startswith("script_rt_"):
            continue
        dst = os.path.join(outdir, name + ".dds")
        src = next((os.path.join(d, name + ".dds") for d in SOURCES if os.path.exists(os.path.join(d, name + ".dds"))), None)
        if src is None:
            if name not in SUBSTITUTES:
                print(f"MISSING {name}: no source, not shipped")
                continue
            fmt, n = write_dds(SUBSTITUTES[name](), dst)
            print(f"{name}: generated stand-in {fmt} mips={n}")
        else:
            im = Image.open(src)
            cap = CAPS.get(name, MAX)
            if max(im.size) > cap or name in RESTYLE:
                im = im.convert("RGBA")
                if name in RESTYLE:
                    im = RESTYLE[name](im)
                scale = min(1.0, cap / max(im.size))
                im = im.resize((round(im.size[0] * scale), round(im.size[1] * scale)), Image.LANCZOS)
                fmt, n = write_dds(im, dst)
                print(f"{name}: {'restyled, ' if name in RESTYLE else ''}{im.size[0]}x{im.size[1]} {fmt} mips={n}")
            else:
                shutil.copy2(src, dst)
        total += os.path.getsize(dst)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gentex
    for name, im in gentex.build().items():
        dst = os.path.join(outdir, name + ".dds")
        if name.endswith("_s") and max(im.size) > GEN_SPEC:
            im = im.resize((GEN_SPEC, GEN_SPEC * im.size[1] // im.size[0]), Image.LANCZOS)
        write_dds(im, dst)
        total += os.path.getsize(dst)
    print(f"{len(os.listdir(outdir))} textures, {total / 1048576:.1f} MiB -> {outdir}")


if __name__ == "__main__":
    main()
