<img src="assets/icon.svg" width="64" height="64" alt="">

# Skiver Runt

A mini 1940s-style semi tractor for FiveM (spawn code `runt`). It leaves the Skiver works in factory burgundy with
a chrome grille, round headlamps and a green Detroit 6-71 under the bonnet; its mod kit turns it into anything from a
stake-bed farm truck to a wasteland scrap hauler.

**[Download the latest release](https://github.com/cuppacodes/skiver-runt/releases/latest)** · GTA V Enhanced and
legacy FiveM

![Skiver Runt, factory fresh](docs/img/hero.jpg)

| | |
|---|---|
| ![rear three-quarter](docs/img/rear.jpg) | ![side](docs/img/side.jpg) |
| ![engine bay, bonnet up](docs/img/engine_bay.jpg) | ![cab interior](docs/img/cab.jpg) |

### Factory fresh or wasteland

| | |
|---|---|
| ![wasteland build, front](docs/img/wasteland.jpg) | ![wasteland build, rear](docs/img/wasteland_rear.jpg) |

Rear decks:

![rear deck options](docs/img/rear_decks.jpg)

Liveries:

![liveries](docs/img/liveries.jpg)

## What you get

- A full LOD chain under Rockstar's own layout: `runt_hi.yft` near the camera, then HIGH ~32k, MEDIUM ~22k, LOW ~9k
  and VERYLOW ~4k tris.
- Working headlamps, tail, brake, indicator and reverse lamps, number plates and live dash gauges.
- A factory body drawn by the build: bonnet, radiator shell and grille, fenders and splash panels, louvred engine
  sides, bar bumper, headlamps, steering wheel and the Detroit 6-71 engine.
- A mod kit of 190 parts in 25 slots: 85 made for the Runt (below) plus 105 of GTA's own Benny's parts (16 steering
  wheels, 15 gear knobs, 13 plate surrounds, 16 vanity plates, 45 bobbleheads).
- Three liveries: Factory Fresh, Rust Bucket, Weathered.

| Slot | Options |
|---|---|
| Skull | Goat Skull, Longhorn Skull, Ram Skull, Broken Horn, Skull + Spike Crown |
| Grille Chains | Grille Chains, Heavy Tow Chain, Rope Lashing |
| Grille | Waterfall Grille, Horizontal Bars, Egg-Crate Grille, Painted Grille, Radiator Shutters, Wire Mesh Grille, Stone Guard, Bent Grille |
| Front Bar | Push Bar, Tank Bumper, Cow Catcher, Winch Bumper |
| Front Fenders | Fenders Removed, Bobbed Fenders, Tube Fenders |
| Hood | Blower, Box Scoop, Misfit Hood |
| Engine | Dominator V8 Swap |
| Engine Sides | Sides Removed, Mesh Sides, Patchwork Sides |
| Stacks | Slash-Cut Stacks, Rain-Cap Stacks, Bull-Horn Stacks, Shotgun Twins, Wrapped + Heat Shield, Trumpet Stacks |
| Sunshade | No Sunshade, Short Peak, Long Peak, Louvred Visor, Mesh Visor, Canvas Awning, Slit Armour, Peak + Spot Lamps |
| Roof | Roof Basket, Basket + Spare, Searchlight Bar |
| Roof Horns | Horns Removed, Train Horns, Ship's Horn |
| Cab Lights | Cab Lights Removed, Bullet Markers, Amber Beacon |
| Cab Guard | Cab Guard, Headache Rack, Light Hoop, Exo Cage |
| Door Armour | Door Plates, Window Bars, Plates + Window Bars |
| Steering Wheel | Chain Steering Wheel |
| Sides | Saddle Tanks, Rock Sliders, Plank Running Boards |
| Mud Flaps | Rubber Mud Flaps, Conveyor-Belt Flaps |
| Jerry Cans | Empty Rack, Jerry Cans, Olive Jerry Cans, Four Small Cans, Fuel + Water |
| Tools | Shovels, Pick + Shovel, Sand Ladders, Hi-Lift Jack + Shovel |
| Rear Deck | Fifth Wheel Removed, Spare Wheel Mount, Stake Bed, Steel Flatbed, Dropside Tray, Scrap Hauler, Gin-Pole Tow Rig, Water Bowser, Canvas Tilt, Low Tray |

### Gin-Pole Tow Rig

The tow rig works: a steel rope and hook hang from the pole, with real rope physics.

- On foot by the hook: **E** takes it. The rope pays out up to 15 m as you walk.
- Near another vehicle: **E** hooks it on where you stand (front, back or side). **E** by the hook unhooks it.
- **Page Up / Page Down** winch in and out. You can use them from the driver's seat or standing at the winch drum; both
  keys can be rebound in the game's key bindings (FiveM section).

Every player sees the same rope (`server.lua` relays it; the server needs OneSync).

## Install

1. Unzip the release into your server's `resources` folder (it holds `runt/`).
2. Add `ensure runt` to `server.cfg`, or start it from txAdmin.
3. Spawn `runt`. Mod it in any mod shop.

The release runs on the vanilla Phantom engine sound. The Detroit 6-71 sound is IAmGtaBoy's (its licence allows
re-uploads only on gta5-mods.com); building from source fetches it and builds it in (see Engine sound).

## Build from source

The game assets (the base model's .blend, the shipped .yft/.ytd, textures pulled from GTA) are not in this repo;
`build/` is ignored. Scripts only.

Clone with `--recursive`: `parts/` is [parts-library](https://github.com/cuppacodes/parts-library) (the mesh builder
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
README images: `python tools/shots.py` re-renders `docs/img`; run it and commit before each release and whenever the look
changes.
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

## Credits

- Engine sound: IAmGtaBoy, [Detroit 6-71 Diesel Sound Mod](https://www.gta5-mods.com/vehicles/detroit-6-71-diesel-sound-mod).
- The mesh builder and engine part: [parts-library](https://github.com/cuppacodes/parts-library).

## Licence

The code and build scripts here are licensed under the GNU GPL v3 (see `LICENSE`). The game files the build
reads and writes (the base model and its textures, GTA V parts, the vanilla audio settings it adapts) belong to
their owners and are not covered by it; IAmGtaBoy's Detroit 6-71 sound is not included (see Engine sound).
