<img src="assets/icon.svg" width="64" height="64" alt="">

# Skiver Runt

The **Skiver Runt** (spawn code `runt`), a mini 1940s-style semi tractor for FiveM: LODs and a `_hi.yft`, working
lamps and plates, tuned metas, and a mod kit of DIY / wasteland parts.

The game assets (source .blend, the shipped .yft/.ytd, textures pulled from GTA) are not in this repo; `build/` is
ignored. Scripts only.

## Pipeline

Clone with `--recursive`: `parts/` is [vehicle-parts](https://github.com/cuppacodes/vehicle-parts) (the mesh builder
`lib/geo.py` and custom parts such as the Detroit 6-71 engine).

`python build.py` runs every stage below, writes the mod kit (carcols kit 7813, labels in client.lua) into
`resource/runt` and installs the resource with `stream/` (gen8) and `stream_enhanced/` (gen9) into a server (set
`RUNT_SOURCE` to the base model's `.blend` and `RUNT_SOURCE_FRAG` to its fragment's name, `RUNT_INSTALL` to the server's `resources/[vehicles]/runt`; unset = build
only) (`--from rig|export|kit` to skip earlier stages, `--no-install`, `--install DIR`). `--release v0.N.0` then
publishes the resource zip as a GitHub release at HEAD (committed and pushed first; without the IAmGtaBoy sound, see
Engine sound).


| Stage | Command | Output |
|---|---|---|
| 1 prep | `blender -b <base.blend> --python blender/prep.py -- build/runt_clean.blend build/texrefs.json` | the base fragment only (`RUNT_SOURCE_FRAG`), renamed runt, doubled wheels removed, `build/texrefs.json` |
| textures | `python tools/textures.py build/texrefs.json build/textures` | every shipped texture as DDS (shrunk, generated ones from `tools/gentex.py`) |
| 2 rig | `blender -b build/runt_clean.blend --python blender/rig.py -- build/runt_rig.blend` | lamps, plates, light bones, stock pieces split onto `misc_*` bones, LODs, mod parts (`blender/mods.py`) |
| 3 export | `blender -b build/runt_rig.blend --python blender/export.py -- build/out` | `build/out/gen8` (legacy) and `build/out/gen9` (Enhanced), one `runt_<id>.yft` per mod, `mods.json` |

Previews: `blender -b <blend> --python blender/preview.py -- <outdir> fr34 rl34 ...` (see its docstring for env options).
Asset checks: `tools/assetinfo` (CodeWalker.Core; `info`, `extract`, `game ...`).

Research notes for the mod parts: [docs/mods_research.md](docs/mods_research.md).

## Engine sound

The engine is IAmGtaBoy's [Detroit 6-71 Diesel Sound Mod](https://www.gta5-mods.com/vehicles/detroit-6-71-diesel-sound-mod)
(credit: IAmGtaBoy), fitted as an add-on: its six engine and exhaust loops go into `sfx/dlc_runt/runt.awc` instead of
replacing the Phantom's vanilla `rig_2`. `vehicles.meta` points at it with `audioNameHash runt`.

- The mod's licence allows edits but re-uploads only to gta5-mods.com, with credit, so its wavs are not in git:
  `audio/make_engine.py` downloads the zip into `build/dl6571/` and checks its sha256.
- `audio/runt_game.dat151.xml` is the Phantom's loop-based engine and car settings (vanilla game.dat151) renamed;
  `audio/runt_sounds.dat54.xml` has the six loop sounds, set up as the Phantom's, pointing at `dlc_runt/runt`.
- Build step `audio` writes `build/audio/out/` (the `.rel` files and the `.awc`); install copies them in.
- `tools/audiobuild` (CodeWalker.Core wrapper) turns the XML into `.rel` / `.awc`. Build it once against
  the CodeWalker clone in `tools/assetinfo/CodeWalker`:
  `dotnet build tools/audiobuild -c Release -o tools/audiobuild/bin` (a local SDK: `~/.dotnet-sdk8/dotnet.exe`).
  `audiobuild dumprel '\game.dat151.rel' out.xml` dumps the vanilla config to read (keep it out of git).

## Licence

The code and build scripts here are licensed under the GNU GPL v3 (see `LICENSE`). The game files the build
reads and writes (the base model and its textures, GTA V parts, the vanilla audio settings it adapts) belong to
their owners and are not covered by it; IAmGtaBoy's Detroit 6-71 sound is not included (see Engine sound).
