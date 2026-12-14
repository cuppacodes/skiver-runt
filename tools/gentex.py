"""Generated textures for runt's new parts (lamps, brackets, plates and mod parts).

Each entry of TEXTURES makes one PIL image; tools/textures.py writes them as DDS into build/textures with the shipped
ones. Materials (all tileable, 1 UV unit = 1 m on the parts unless noted):
  runt_lamps      256x64: lens cells red | amber | clear | smoked (UV atlas, see LENS_CELLS)
  runt_rust       rusty bare steel: dark mill scale, orange rust blooms, bright scrapes   (+ _n, _s)
  runt_galv       galvanised steel: spangled grey with white oxide and rust spots          (+ _n, _s)
  runt_rubber     worn black rubber / conveyor belting                                     (+ _n, _s)
  runt_wood       sun-greyed planks along U                                                (+ _n, _s)
  runt_canvas     faded olive tarp weave with stains                                       (+ _n, _s)
  runt_horn       keratin: growth rings across V (tube V runs along the horn), dark with pale streaks (+ _n, _s)
  runt_mesh       expanded-metal diamonds, RGBA (alpha = holes) for vehicle_cutout             (+ _n, _s)
  runt_olive      army-olive paint on steel, chipped to rust at the edges of the chips       (+ _n, _s)
  runt_red        faded red paint, chipped (fuel cans, extinguishers)                       (+ _n, _s)
  runt_blue       faded blue paint, chipped (water cans)                                    (+ _n, _s)
  runt_engine     GM Diesel green enamel, fresh (the factory Detroit 6-71)                   (+ _n, _s)
  runt_tyre       tread blocks along U (round the tyre), plain sidewall band at V 0.5..1  (+ _n, _s)
  runt_wrap       exhaust heat wrap: tan woven glass fibre in a diagonal spiral, sooty     (+ _n, _s)
  runt_badges     1024x512 RGBA atlas for vehicle_badges (alpha = shape, R = spec mask): medallion | letters | script   (+ _n)
                     cells (x0, y0, x1, y1): medallion (0,0,512,256), SKIVER letters (512,0,1024,128), door script (0,256,1024,416)
  runt_paint      plain white base under the body paint (the game tints it the paint colour)
  runt_sign_N     body liveries, RGBA over the paint (alpha = coverage), same UVs as the old rust layer:
                     1 factory clean (empty), 2 rust bucket (the original rust and grime), 3 weathered
"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

LENS_CELLS = {"red": 0, "amber": 1, "clear": 2, "smoked": 3}  # cell index along U; each cell is 1/4 of the width
_rng = np.random.default_rng(1977)


def _noise(size, scale, octaves=5, seed=0):
    """tileable value noise in 0..1 (sum of wrapped bilinear octaves)."""
    rng = np.random.default_rng(seed)
    out = np.zeros((size, size))
    amp, total = 1.0, 0.0
    for o in range(octaves):
        cells = max(2, int(scale * 2 ** o))
        grid = rng.random((cells, cells))
        idx = np.arange(size) * cells / size
        i0 = idx.astype(int) % cells
        i1 = (i0 + 1) % cells
        f = idx - idx.astype(int)
        f = f * f * (3 - 2 * f)
        a = grid[i0][:, i0] * (1 - f)[None, :] + grid[i0][:, i1] * f[None, :]
        b = grid[i1][:, i0] * (1 - f)[None, :] + grid[i1][:, i1] * f[None, :]
        out += amp * (a * (1 - f)[:, None] + b * f[:, None])
        total += amp
        amp *= 0.5
    return out / total


def _img(rgb):
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")


def _normal(height, strength=2.0):
    gy, gx = np.gradient(height)
    n = np.dstack((-gx * strength * height.shape[0] / 64, -gy * strength * height.shape[0] / 64, np.ones_like(height)))
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return _img((n * 0.5 + 0.5) * 255)


def _spec(mask):
    v = np.clip(mask, 0, 1) * 255
    return _img(np.dstack((v, v, v)))


def lamps():
    w, h = 256, 64
    y, x = np.mgrid[0:h, 0:w]
    cx = (x % 64) - 31.5
    cy = y - 31.5
    r = np.sqrt(cx * cx + cy * cy) / 32
    rings = 0.88 + 0.12 * np.cos(r * 26)  # fresnel rings
    centre = 1.0 + 0.25 * np.exp(-(r / 0.25) ** 2)  # bulb hot spot
    edge = np.clip(1.2 - r, 0.55, 1.0)
    shade = rings * centre * edge
    base = np.array([(205, 18, 12), (255, 135, 10), (236, 236, 228), (70, 66, 60)], float)
    cell = (x // 64).clip(0, 3)
    rgb = base[cell] * shade[..., None]
    return _img(rgb)


def rust_set(size=512):
    hgt = _noise(size, 4, 6, seed=11)
    blooms = _noise(size, 3, 5, seed=12)
    pits = _noise(size, 32, 2, seed=13)
    scrape = (_noise(size, 18, 3, seed=14) > 0.72).astype(float)
    rust = np.clip((blooms - 0.42) * 4, 0, 1)
    steel = np.array([58, 56, 54]) * (0.8 + 0.4 * hgt[..., None])
    orange = np.array([122, 58, 26]) * (0.75 + 0.5 * pits[..., None])
    rgb = steel * (1 - rust[..., None]) + orange * rust[..., None]
    rgb = rgb * (1 - 0.6 * scrape[..., None]) + np.array([150, 146, 140]) * 0.6 * scrape[..., None]
    return {"runt_rust": _img(rgb), "runt_rust_n": _normal(hgt * 0.6 + pits * rust * 0.8),
            "runt_rust_s": _spec(0.35 * (1 - rust) + 0.6 * scrape)}


def galv_set(size=512):
    spangle = _noise(size, 24, 2, seed=21)
    oxide = np.clip((_noise(size, 5, 5, seed=22) - 0.55) * 3, 0, 1)
    spots = np.clip((_noise(size, 9, 4, seed=23) - 0.68) * 5, 0, 1)
    g = 150 + 40 * spangle
    rgb = np.dstack((g, g + 2, g + 6))
    rgb = rgb * (1 - oxide[..., None] * 0.5) + np.array([205, 205, 198]) * oxide[..., None] * 0.5
    rgb = rgb * (1 - spots[..., None]) + np.array([118, 62, 30]) * spots[..., None]
    return {"runt_galv": _img(rgb), "runt_galv_n": _normal(spangle * 0.3 + spots * 0.5),
            "runt_galv_s": _spec(0.55 - 0.35 * oxide - 0.4 * spots)}


def rubber_set(size=256):
    hgt = _noise(size, 10, 4, seed=31)
    cracks = (_noise(size, 40, 2, seed=32) > 0.8).astype(float)
    g = 26 + 16 * hgt - 10 * cracks
    rgb = np.dstack((g, g, g + 1))
    return {"runt_rubber": _img(rgb), "runt_rubber_n": _normal(hgt * 0.4 - cracks * 0.3),
            "runt_rubber_s": _spec(0.08 + 0.05 * hgt)}


def wood_set(size=512):
    y, x = np.mgrid[0:size, 0:size] / size
    grain = _noise(size, 3, 4, seed=41)
    lines = 0.5 + 0.5 * np.sin((y * 40 + grain * 6) * np.pi)  # grain runs along U
    planks = (np.abs(((y * 4) % 1) - 0.5) > 0.485).astype(float)  # 4 planks per metre, dark gaps
    base = np.array([128, 122, 110]) * (0.75 + 0.3 * lines[..., None]) * (1 - 0.7 * planks[..., None])
    return {"runt_wood": _img(base), "runt_wood_n": _normal(lines * 0.3 - planks * 0.8),
            "runt_wood_s": _spec(0.06 + 0.04 * lines)}


def canvas_set(size=512):
    y, x = np.mgrid[0:size, 0:size]
    weave = (np.sin(x * np.pi / 2) * np.sin(y * np.pi / 2)) * 0.5 + 0.5
    fade = _noise(size, 3, 5, seed=51)
    stain = np.clip((_noise(size, 6, 4, seed=52) - 0.6) * 3, 0, 1)
    rgb = np.array([104, 102, 70]) * (0.8 + 0.35 * fade[..., None]) * (0.92 + 0.08 * weave[..., None])
    rgb = rgb * (1 - 0.45 * stain[..., None])
    return {"runt_canvas": _img(rgb), "runt_canvas_n": _normal(weave * 0.25),
            "runt_canvas_s": _spec(0.05 + 0.0 * weave)}


def horn_set(size=256):
    y, x = np.mgrid[0:size, 0:size] / size
    streak = _noise(size, 2, 4, seed=61)
    streak = np.repeat(_noise(size, 12, 3, seed=62).mean(axis=0, keepdims=True), size, 0) * 0.6 + streak * 0.4
    rings = 0.5 + 0.5 * np.sin((y * 64 + _noise(size, 3, 2, seed=63) * 3) * np.pi * 2)  # 64 growth rings per metre
    base = np.array([46, 38, 30]) * (0.7 + 0.6 * streak[..., None]) * (0.85 + 0.2 * rings[..., None])
    pale = np.clip((streak - 0.55) * 4, 0, 1)
    rgb = base * (1 - pale[..., None] * 0.6) + np.array([170, 150, 118]) * pale[..., None] * 0.6
    return {"runt_horn": _img(rgb), "runt_horn_n": _normal(rings * 0.5 + streak * 0.2),
            "runt_horn_s": _spec(0.25 + 0.15 * rings)}


def mesh_set(size=512):
    """expanded metal, 12 diamonds across a metre-wide tile (U) and 24 along V, strands about 18% of a cell."""
    y, x = np.mgrid[0:size, 0:size] / size
    du, dv = (x * 12) % 1, (y * 24 + 0.5 * ((x * 12).astype(int) % 2)) % 1
    d = np.abs(du - 0.5) * 2 + np.abs(dv - 0.5) * 2  # diamond distance, 1 = cell edge
    strand = np.clip((d - 0.80) * 12, 0, 1)
    rust = np.clip((_noise(size, 5, 4, seed=71) - 0.5) * 3, 0, 1)
    g = 120 + 50 * _noise(size, 30, 2, seed=72)
    rgb = np.dstack((g, g, g + 4)) * (1 - rust[..., None] * 0.7) + np.array([110, 56, 28]) * rust[..., None] * 0.7
    a = (strand > 0.5) * 255
    im = Image.fromarray(np.dstack((np.clip(rgb, 0, 255), a)).astype(np.uint8), "RGBA")
    return {"runt_mesh": im, "runt_mesh_n": _normal(strand * 0.6), "runt_mesh_s": _spec(0.3 * (1 - rust) * strand)}


def paint_set(name, colour, size=512, seed=80, wear=1.0):
    """old enamel on steel: colour with fade and dirt, chips showing primer-grey then rust, fine scratches.
    wear 0: fresh enamel (no chips or scratches, a little fade and grime)."""
    fade = _noise(size, 3, 5, seed=seed)
    chips_n = _noise(size, 14, 4, seed=seed + 1)
    chips = np.clip((chips_n - 0.70) * 14, 0, 1) * wear
    halo = (np.clip((chips_n - 0.64) * 14, 0, 1) - chips) * wear  # primer ring round each chip
    scratch = (_noise(size, 60, 2, seed=seed + 2) > 0.78).astype(float) * 0.5 * wear
    grime = _noise(size, 6, 4, seed=seed + 3)
    paint = np.array(colour, float) * (0.72 + 0.4 * fade[..., None]) * (0.85 + 0.15 * grime[..., None])
    rust = np.array([96, 50, 26]) * (0.8 + 0.4 * _noise(size, 20, 3, seed=seed + 4)[..., None])
    rgb = paint * (1 - halo[..., None] * 0.6) + np.array([120, 118, 112]) * halo[..., None] * 0.6
    rgb = rgb * (1 - chips[..., None]) + rust * chips[..., None]
    rgb = rgb * (1 - scratch[..., None] * 0.35) + np.array([150, 146, 138]) * scratch[..., None] * 0.35
    return {name: _img(rgb), name + "_n": _normal(-chips * 0.5 + fade * 0.1),
            name + "_s": _spec(0.35 * (1 - chips) * (0.6 + 0.4 * fade) + 0.2 * scratch)}


def tyre_set(size=256):
    y, x = np.mgrid[0:size, 0:size] / size
    # tread: chevron lugs, 24 round a 1 m strip of U; V 0..0.5 is the tread face, 0.5..1 the sidewall
    lug = ((x * 24 + np.abs(y - 0.25) * 6) % 1 < 0.55) & (y < 0.5)
    wear = _noise(size, 8, 3, seed=91)
    g = 30 + 14 * wear + 8 * lug
    wall = (y >= 0.5) * (6 * np.sin(y * 200))
    rgb = np.dstack((g + wall, g + wall, g + wall + 1))
    return {"runt_tyre": _img(rgb), "runt_tyre_n": _normal(lug.astype(float) * 1.2 + wear * 0.2),
            "runt_tyre_s": _spec(0.05 + 0.04 * wear)}


def wrap_set(size=256):
    y, x = np.mgrid[0:size, 0:size] / size
    band = 0.5 + 0.5 * np.sin(((x + y) * 40) * np.pi * 2)  # diagonal wraps, 4 cm pitch over a metre
    weave = 0.5 + 0.5 * np.sin(x * size * np.pi / 2) * np.sin(y * size * np.pi / 2)
    soot = np.clip((_noise(size, 4, 4, seed=95) - 0.45) * 2.5, 0, 1)
    rgb = np.array([168, 146, 104]) * (0.75 + 0.25 * band[..., None]) * (0.92 + 0.08 * weave[..., None])
    rgb = rgb * (1 - soot[..., None] * 0.7)
    return {"runt_wrap": _img(rgb), "runt_wrap_n": _normal(band * 0.8 + weave * 0.1),
            "runt_wrap_s": _spec(0.04 + 0.03 * band)}


ORIG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "tex_orig")


def livery_set():
    """the body's liveries. The truck came worn: a grimy base (vehicle_generic_worn_diff, multiplied into the paint)
    under a rust layer (vehicle_generic_worn_rst, RGBA). Factory paint is now clean; that wear comes back as liveries:
    grime as a dark translucent layer (paint x L ~ paint over near-black at alpha 1 - L), the rust over it."""
    def load(n, size):
        im = Image.open(os.path.join(ORIG, n + ".dds")).convert("RGBA").resize((size, size), Image.LANCZOS)
        return np.asarray(im, float) / 255

    def over(top_rgb, top_a, rgb, a):
        out_a = top_a + a * (1 - top_a)
        out = (top_rgb * top_a[..., None] + rgb * (a * (1 - top_a))[..., None]) / np.maximum(out_a, 1e-6)[..., None]
        return out, out_a

    def rgba(rgb, a):
        return Image.fromarray(np.dstack((np.clip(rgb * 255, 0, 255), np.clip(a * 255, 0, 255))).astype(np.uint8), "RGBA")

    out = {"runt_sign_1": Image.new("RGBA", (8, 8), (0, 0, 0, 0))}
    # (name, size, grime strength, rust threshold, rust gain, big blooms): 2 is the Mad Max rust bucket, 3 light wear
    for name, size, grime_k, rust_lo, gain, bloom_k in (("runt_sign_2", 1024, 1.4, 0.0, 1.6, 1.0),
                                                        ("runt_sign_3", 512, 0.5, 0.55, 1.0, 0.0)):
        diff, rst = load("vehicle_generic_worn_diff", size), load("vehicle_generic_worn_rst", size)
        lum = diff[..., :3].mean(axis=2)
        grime_a = np.clip((1 - lum) * 1.15 * grime_k, 0, 1)
        grime = np.broadcast_to(np.array([0.16, 0.12, 0.09]), diff[..., :3].shape)
        rust_a = np.clip((rst[..., 3] - rust_lo) / (1 - rust_lo) * gain, 0, 1)
        rgb, a = over(rst[..., :3], rust_a, grime, grime_a)
        if bloom_k:  # paint gone in big patches: rough orange-brown rust with darker pits
            patch = _noise(size, 3, 5, seed=301)
            bloom = np.clip((patch - 0.52) * 5, 0, 1) * bloom_k
            pits = _noise(size, 40, 3, seed=302)
            col = np.array([0.42, 0.20, 0.09]) * (0.65 + 0.5 * pits[..., None]) * (0.8 + 0.4 * patch[..., None])
            rgb, a = over(col, bloom, rgb, a)
        out[name] = rgba(rgb, a)
    return out

FONTS = "C:/Windows/Fonts/"


def badge_set():
    """grille medallion, radiator letters and door script in one atlas (cells in the module docstring). Drawn at 2x and
    downscaled; colour is kept premultiplied until the end so the edges don't fringe."""
    S = 2
    W, H = 1024 * S, 512 * S
    pm, al, hgt = np.zeros((H, W, 3)), np.zeros((H, W)), np.zeros((H, W))

    def font(name, size):
        return ImageFont.truetype(FONTS + name, max(1, int(round(size * S))))

    def shape(fn):
        im = Image.new("L", (W, H), 0)
        fn(ImageDraw.Draw(im))
        return np.asarray(im, float) / 255

    def ellipse(box, **kw):
        return shape(lambda d: d.ellipse([v * S for v in box], **kw))

    def text(fnt, s, gap=0.0, stroke=0.0):
        """(fill, outer) masks of one line, both cropped to the outer ink; letters are placed one by one with `gap` px extra."""
        pad = 4 * S
        fill, outer = Image.new("L", (W, H // 2), 0), Image.new("L", (W, H // 2), 0)
        x = pad
        for ch in s:
            for im, st in ((fill, 0), (outer, int(stroke * S))):
                ImageDraw.Draw(im).text((x, H // 4), ch, font=fnt, fill=255, anchor="ls", stroke_width=st, stroke_fill=255)
            x += fnt.getlength(ch) + gap * S
        box = outer.getbbox()
        return fill.crop(box), outer.crop(box)

    def put(m, cx, cy):
        """m (cropped L image) centred on (cx, cy) in 1x atlas px, as a full-size mask."""
        im = Image.new("L", (W, H), 0)
        im.paste(m, (int(round(cx * S - m.width / 2)), int(round(cy * S - m.height / 2))))
        return np.asarray(im, float) / 255

    def paint(col, m, h=None):
        nonlocal pm, al
        pm = np.asarray(col, float) * m[..., None] + pm * (1 - m[..., None])
        al = m + al * (1 - m)
        if h is not None:
            hgt[:] = h * m + hgt * (1 - m)

    def chrome(y0, y1):
        t = np.clip((np.arange(H)[:, None] / S - y0) / (y1 - y0), 0, 1)
        v = np.interp(t, [0, 0.45, 0.5, 0.55, 1], [240, 170, 60, 150, 215])
        return np.dstack((v * 0.97, v * 0.99, v)) * np.ones((H, W, 1))

    def fit(s, family, target, gap_em=0.0, stroke=0.0, by="h"):
        """font size (1x px) whose ink is `target` px high (by="h") or wide (by="w")."""
        size = 100.0
        for _ in range(3):
            f = font(family, size)
            m = text(f, s, gap_em * size, stroke)[1]
            size *= target * S / (m.height if by == "h" else m.width)
        return size

    # 1 medallion (0, 0, 512, 256)
    cream, black, red = (236, 224, 196), (18, 16, 20), (150, 30, 36)
    paint(chrome(8, 248), ellipse((8, 8, 504, 248), fill=255), 1.0)
    paint(black, ellipse((22, 22, 490, 234), fill=255), 0.5)
    paint(red, ellipse((32, 32, 480, 224), outline=255, width=3 * S), 0.6)
    sz = fit("SKIVER", "BRITANIC.TTF", 370, by="w")  # Britannic is wide: at 40% cap height it would overrun the ring
    paint(cream, put(text(font("BRITANIC.TTF", sz), "SKIVER")[0], 256, 108), 0.8)
    sz = fit("DUDLEY \u2022 ENGLAND", "ENGR.TTF", 17)  # ~22 px type: caps are ~0.75 em
    paint(cream, put(text(font("ENGR.TTF", sz), "DUDLEY \u2022 ENGLAND")[0], 256, 178), 0.8)

    # 2 radiator letters (512, 0, 1024, 128)
    sz = fit("SKIVER", "BRITANIC.TTF", 480, 0.25, 3, by="w")
    fill, outer = text(font("BRITANIC.TTF", sz), "SKIVER", 0.25 * sz, 3)
    cy = 64
    oy0 = cy - outer.height / 2 / S
    paint((40, 40, 44), put(outer, 768, cy), 0.7)
    paint(chrome(oy0, oy0 + outer.height / S), put(fill, 768, cy), 1.0)

    # 3 door script (0, 256, 1024, 416): words, gap, swash must fit 136 px high and 1000 px wide
    dark, gold = (34, 8, 12), (196, 160, 72)
    size = 200.0
    while size > 20:
        fnt = font("SCRIPTBL.TTF", size)
        fill, outer = text(fnt, "Skiver Runt", 0, 4)
        if outer.width / S <= 1000 - 4 and outer.height / S + 8 + 5 <= 136 - 4:
            break
        size -= 1
    ww, wh = outer.width / S, outer.height / S
    top = 256 + 80 - (wh + 13) / 2 - 2  # group centred in the box, nudged up for the shadow
    cx, cy = 512 - 2, top + wh / 2
    shadow = np.asarray(Image.fromarray((put(outer, cx + 4, cy + 4) * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(1.5 * S)), float) / 255
    paint(dark, shadow * 0.6)
    paint(dark, put(outer, cx, cy), 0.15)
    paint((238, 226, 198), put(fill, cx, cy), 0.15)
    sw, sy = ww * 0.9, top + wh + 8 + 2.5  # the swash sits under the baseline (Script MT's ink ends at it)
    u = np.linspace(0, 1, 200)
    half = 2.5 * np.sin(np.pi * u) ** 0.8
    xs = cx - sw / 2 + u * sw
    paint(gold, shape(lambda d: d.polygon([(x * S, (sy - h) * S) for x, h in zip(xs, half)]
                                          + [(x * S, (sy + h) * S) for x, h in zip(xs[::-1], half[::-1])], fill=255)), 0.15)

    def down(a):
        return np.asarray(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).resize((1024, 512), Image.LANCZOS), float)

    a = np.dstack([down(pm[..., c]) for c in range(3)]), down(al * 255)
    rgb = a[0] / np.maximum(a[1][..., None] / 255, 1e-6)
    rgba = np.dstack((np.clip(rgb, 0, 255), a[1])).astype(np.uint8)
    rgba[..., :3][a[1] < 1] = 0
    h = Image.fromarray((hgt * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.0 * S)).resize((1024, 512), Image.LANCZOS)
    return {"runt_badges": Image.fromarray(rgba, "RGBA"), "runt_badges_n": _normal(np.asarray(h, float) / 255, 0.3)}


def build():
    out = {"runt_lamps": lamps(), "runt_paint": Image.new("RGB", (16, 16), (255, 255, 255))}
    out.update(livery_set())
    out.update(badge_set())
    out.update(paint_set("runt_olive", (78, 84, 52), seed=80))
    out.update(paint_set("runt_red", (150, 34, 26), seed=85))
    out.update(paint_set("runt_blue", (44, 70, 96), seed=88))
    out.update(paint_set("runt_engine", (50, 88, 60), seed=91, wear=0.0))
    for f in (rust_set, galv_set, rubber_set, wood_set, canvas_set, horn_set, mesh_set, tyre_set, wrap_set):
        out.update(f())
    return out
