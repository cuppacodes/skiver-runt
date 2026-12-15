"""README previews into docs/img (JPEG): python tools/shots.py [name ...]
Renders build/runt_rig.blend (made by `python build.py`) with blender/preview.py, plus labelled sheets of the rear decks
and liveries (parts/tools/contact_sheet.py). Re-run when the look changes and before a release; commit docs/img."""
import os
import subprocess
import sys
import tempfile

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLENDER = os.environ.get("BLENDER", r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")
OUT = os.path.join(ROOT, "docs", "img")
PAINT = {"PREVIEW_PRIMARY": "0.10,0.004,0.009", "PREVIEW_SECONDARY": "0.10,0.004,0.009",  # the factory burgundy (both: carvariations 34, 34)
         "PREVIEW_DASH": "0.012,0.012,0.012"}  # the dash colour left at the game's default, black
WASTELAND = {**PAINT, "PREVIEW_LIVERY": "2", "PREVIEW_MODS": "goatskull,grillechains,bullhorns,longpeak,exocage,jerrycans,shovels,"
             "sliders,beltflaps,blower,windowbars,windowbars_r,tankbumper,bentgrille,shellworn,lampworn,bobbed,meshsides,scrapbed"}
FRONT, REAR, SIDE = "-5.0,5.8,1.6@0,0.6,0.45", "-4.2,-4.4,2.2@0,-0.4,0.5", "-8.5,0.7,1.0@0,0.7,0.45"
BEDS = {"stakebed": "Stake Bed", "flatbed": "Steel Flatbed", "dropside": "Dropside Tray", "towrig": "Gin-Pole Tow Rig",
        "watertank": "Water Bowser", "tilt": "Canvas Tilt", "scrapbed": "Scrap Hauler", "lowtray": "Low Tray"}
LIVERIES = {"1": "Factory Fresh", "2": "Rust Bucket", "3": "Weathered"}
SHOTS = [  # (file name, preview.py camera, env)
    ("hero", FRONT, PAINT),
    ("rear", REAR, PAINT),
    ("side", SIDE, PAINT),
    ("engine_bay", "-1.2,3.0,2.2@0,1.45,0.4", {**PAINT, "PREVIEW_OPEN": "bonnet:55"}),
    ("cab", "0.35,0.0,0.95@-0.35,0.75,0.55", PAINT),  # from the passenger seat
    ("wasteland", FRONT, WASTELAND),
    ("wasteland_rear", REAR, WASTELAND),
] + [("bed_" + label.replace(" ", "_"), REAR, {**PAINT, "PREVIEW_MODS": mid}) for mid, label in BEDS.items()] \
  + [("livery_" + label.replace(" ", "_"), SIDE, {**PAINT, "PREVIEW_LIVERY": n}) for n, label in LIVERIES.items()]
SHEETS = [("rear_decks", "^bed_", 4, "bed_"), ("liveries", "^livery_", 3, "livery_")]  # (name, files, columns, label prefix)


def main(want):
    os.makedirs(OUT, exist_ok=True)
    tmp = tempfile.mkdtemp()
    pick = tuple(prefix for sheet, _, _, prefix in SHEETS if sheet in want)  # a sheet's name picks its shots
    for name, cam, env in SHOTS:
        if want and name not in want and not name.startswith(pick):
            continue
        r = subprocess.run([BLENDER, "-b", os.path.join(ROOT, "build", "runt_rig.blend"), "--python",
                            os.path.join(ROOT, "blender", "preview.py"), "--", tmp, f"{name}={cam}"],
                           env={**os.environ, "PREVIEW_RES": "1280,720", "PREVIEW_LOD": "VERYHIGH", **env}, capture_output=True, text=True, errors="replace")
        png = os.path.join(tmp, name + ".png")
        if not os.path.exists(png):
            sys.exit(f"{name}: no render\n{r.stdout[-2000:]}{r.stderr[-2000:]}")
        if not name.startswith(tuple(prefix for *_, prefix in SHEETS)):  # sheet tiles go only into their sheet
            Image.open(png).convert("RGB").save(os.path.join(OUT, name + ".jpg"), quality=85)
            print("docs/img/" + name + ".jpg")
    for name, pat, cols, prefix in SHEETS:
        if any(f.startswith(prefix) for f in os.listdir(tmp)):
            sheet = os.path.join(tmp, name + "_sheet.png")
            subprocess.run([sys.executable, os.path.join(ROOT, "parts", "tools", "contact_sheet.py"), tmp, sheet, pat,
                            str(cols), "640", "--strip", prefix], check=True)
            Image.open(sheet).convert("RGB").save(os.path.join(OUT, name + ".jpg"), quality=85)
            print("docs/img/" + name + ".jpg")


if __name__ == "__main__":
    main(sys.argv[1:])
