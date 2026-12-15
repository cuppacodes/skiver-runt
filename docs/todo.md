# Skiver Runt: to do

Running list (newest asks at the top of "Next"). Done items move to the bottom.

## Next

- (2026-12-14, user in game) Now, in this order:
  - [x] No baked rust/wear on any part: rust material -> second paint colour (secondary layer), worn paints/chrome
        and the rusty atlas cleaned, generated textures clean; wear only from the liveries. Skills updated.
  - [x] Front Bar: Push Bar and Cow Catcher hide the stock bumper (misc_q) and carry their own steel beam.
  - [x] Cab Lights Removed: no black grommets. Horns Removed: no black pads (both: painted plugs).
  - [x] Roof mods (basket, basket + spare, searchlights) sit low on the roof and take the horns and cab lights off.
  - [x] Blocky front: the bumper's flat-cut ends and coarse rolled edges, the flat splash panels under the lamps.
        LOD budgets +10% (33k / 22k / 8.8k / 4.29k).
  - [x] Extras did nothing: the base model's extra_1 / extra_ten / extra_11 / extra_12 bones carry no parts. Drop them
        (rig.drop_dead_extras); real extras only if the user wants some.
  - [x] Clean the cab: the mottled leather-graded dash top (read as rust) -> dash colour. The door cards keep the brown
        leather grade (tools/textures.py RESTYLE, tears squashed to scuffs).
  - [x] Build, install, restart, broadcast; README previews (shots.py); commit.
  - [ ] Livery on mod parts: check in game that Rust Bucket also rusts the second-paint mod parts (separate yfts).
  - [x] Stock engine (Detroit 6-71, parts/engines/detroit_6071.py): detail pass, with its own VERY HIGH level (15.2k
        tris, only in runt_hi.yft; mods.VERY_HIGH). In game: look at it close up with the bonnet open.
  - [x] Stone Guard stopped at the bumper: it now runs down to the bottom rail.
  - [x] More grilles: Waterfall, Horizontal Bars, Egg-Crate, Painted, Radiator Shutters, Wire Mesh, Stone Guard (each
        brings the factory shell, core, headlamps and badges; misc_s hidden). In game: check them in the shop.
  - [x] Rear decks, first quality pass: clean wood (grain along the planks), canvas and enamel textures; skid strips
        and ribbed steel floors, channel rub rails, rear reflectors, lockers under the back corners (flatbed, dropside,
        tow rig), flatbed ladder headboard + stake pockets, dropside pressed ribs, bowser weld seams, locker doors, hose
        reel. Scrap Hauler carries a radiator and a pipe bundle. Low Tray could take another pass.
  - [ ] Gin-Pole Tow Rig: rebuilt (box-section A-frame, sheave block, geared winch, stays with turnbuckles, tow bar,
        chocks); the hook (prop_vehicle_hook) and steel rope are live: resource/runt/tow.lua + server.lua (OneSync relay),
        sheave at TOW_SHEAVE = (0, -2.10, 1.45). Installed. In game (user): the 8-step list in the tow-rig commit;
        tune HAND_POS/HAND_ROT/HOOKED_ROT in tow.lua after a first look.

- runt_hi.yft is 120k tris (vanilla Speedo: 45k), 54k of them the base model's chassis and cab inside: trim that mesh if
  frame time suffers within 15 m.
- Detroit engine sound in game (client check): loudness against the Phantom's (MasterVolume 700, loops at -600),
  the rpm crossfade between the low and high loops, idle. Tune runt_game.dat151.xml if it is off.
- In-game check on a client (only once the user says client testing is OK): every mod slot in a mod shop,
  turnOffBones hiding the stock pieces, mod lamps glowing with their lights, LOD switching, the handling retune.
- Stack mods have no smoke bones of their own; their outlets sit within ~5 cm of the stock exhaust bones. Check
  the smoke in game (bullhorns and wrapped point back).

## Done
