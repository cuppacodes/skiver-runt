-- Display name (vehicles.meta gameName) and the mod-shop labels.
AddTextEntry('RUNT', 'Runt')
AddTextEntry('SKIVER', 'Skiver')

-- A bed fills the space behind the cab, so it can't go on with a cab guard, jerry cans or tools; a roof rack sits low
-- where the roof horns and cab lights are (RUNT_CLASH: their mods hide the same stock bones). Whatever was fitted last
-- stays; the other slot goes back to stock, which the new mod's turnOffBones hide. The driver's game does it (it syncs
-- the vehicle's mods).
-- shortcut: mods fitted while nobody drives (both at once) stay until one is refitted; resolve on entry if that happens.
-- Every Rear Deck mod (VMT_CHASSIS3) takes the fifth wheel off, so with one fitted a trailer that couples is let go.
local REAR_DECK = 43
CreateThread(function()
    local car, seen = 0, {}
    while true do
        local ped = PlayerPedId()
        local veh = GetVehiclePedIsIn(ped, false)
        if veh ~= 0 and GetEntityModel(veh) == `runt` and GetPedInVehicleSeat(veh, -1) == ped then
            if veh ~= car then
                car, seen = veh, {}
                for t in pairs(RUNT_CLASH) do seen[t] = GetVehicleMod(veh, t) end
            end
            for t, byIndex in pairs(RUNT_CLASH) do
                local i = GetVehicleMod(veh, t)
                if i ~= seen[t] and byIndex[i] then  -- just fitted
                    for t2, list in pairs(byIndex[i]) do
                        local cur = GetVehicleMod(veh, t2)
                        for _, j in ipairs(list) do
                            if cur == j then SetVehicleMod(veh, t2, -1, false) end
                        end
                    end
                end
                seen[t] = i
            end
            if GetVehicleMod(veh, REAR_DECK) ~= -1 and IsVehicleAttachedToTrailer(veh) then
                DetachVehicleFromTrailer(veh)
            end
            Wait(200)
        else
            car = 0
            Wait(1000)
        end
    end
end)

-- mod kit labels (written by build.py from blender/mods.py)
AddTextEntry('RUNT_GOATSKULL', 'Goat Skull')
AddTextEntry('RUNT_LONGHORN', 'Longhorn Skull')
AddTextEntry('RUNT_RAMSKULL', 'Ram Skull')
AddTextEntry('RUNT_BROKENHORN', 'Broken Horn')
AddTextEntry('RUNT_SPIKECROWN', 'Skull + Spike Crown')
AddTextEntry('RUNT_GRILLECHAINS', 'Grille Chains')
AddTextEntry('RUNT_HEAVYCHAIN', 'Heavy Tow Chain')
AddTextEntry('RUNT_ROPES', 'Rope Lashing')
AddTextEntry('RUNT_STRAIGHT', 'Slash-Cut Stacks')
AddTextEntry('RUNT_RAINCAP', 'Rain-Cap Stacks')
AddTextEntry('RUNT_BULLHORNS', 'Bull-Horn Stacks')
AddTextEntry('RUNT_SHOTGUN', 'Shotgun Twins')
AddTextEntry('RUNT_WRAPPED', 'Wrapped + Heat Shield')
AddTextEntry('RUNT_TRUMPET', 'Trumpet Stacks')
AddTextEntry('RUNT_NOVISOR', 'No Sunshade')
AddTextEntry('RUNT_SHORTPEAK', 'Short Peak')
AddTextEntry('RUNT_LONGPEAK', 'Long Peak')
AddTextEntry('RUNT_LOUVRED', 'Louvred Visor')
AddTextEntry('RUNT_MESHVISOR', 'Mesh Visor')
AddTextEntry('RUNT_AWNING', 'Canvas Awning')
AddTextEntry('RUNT_SLITPLATE', 'Slit Armour')
AddTextEntry('RUNT_PEAKLAMPS', 'Peak + Spot Lamps')
AddTextEntry('RUNT_CABGUARD', 'Cab Guard')
AddTextEntry('RUNT_HEADACHE', 'Headache Rack')
AddTextEntry('RUNT_LIGHTHOOP', 'Light Hoop')
AddTextEntry('RUNT_EXOCAGE', 'Exo Cage')
AddTextEntry('RUNT_NOCANS', 'Empty Rack')
AddTextEntry('RUNT_JERRYCANS', 'Jerry Cans')
AddTextEntry('RUNT_NATOCANS', 'Olive Jerry Cans')
AddTextEntry('RUNT_SMALLCANS', 'Four Small Cans')
AddTextEntry('RUNT_FUELWATER', 'Fuel + Water')
AddTextEntry('RUNT_SHOVELS', 'Shovels')
AddTextEntry('RUNT_PICKSHOVEL', 'Pick + Shovel')
AddTextEntry('RUNT_LADDERS', 'Sand Ladders')
AddTextEntry('RUNT_HILIFT', 'Hi-Lift Jack + Shovel')
AddTextEntry('RUNT_BASKET', 'Roof Basket')
AddTextEntry('RUNT_BASKETSPARE', 'Basket + Spare')
AddTextEntry('RUNT_SEARCHLIGHTS', 'Searchlight Bar')
AddTextEntry('RUNT_SADDLETANKS', 'Saddle Tanks')
AddTextEntry('RUNT_SLIDERS', 'Rock Sliders')
AddTextEntry('RUNT_RUNBOARDS', 'Plank Running Boards')
AddTextEntry('RUNT_MUDFLAPS', 'Rubber Mud Flaps')
AddTextEntry('RUNT_BELTFLAPS', 'Conveyor-Belt Flaps')
AddTextEntry('RUNT_BLOWER', 'Blower')
AddTextEntry('RUNT_SCOOP', 'Box Scoop')
AddTextEntry('RUNT_DOORPLATES', 'Door Plates')
AddTextEntry('RUNT_WINDOWBARS', 'Window Bars')
AddTextEntry('RUNT_PLATESBARS', 'Plates + Window Bars')
AddTextEntry('RUNT_NOHORNS', 'Horns Removed')
AddTextEntry('RUNT_TRAINHORNS', 'Train Horns')
AddTextEntry('RUNT_SHIPHORN', 'Ship\'s Horn')
AddTextEntry('RUNT_NOMARKERS', 'Cab Lights Removed')
AddTextEntry('RUNT_BULLETS', 'Bullet Markers')
AddTextEntry('RUNT_BEACON', 'Amber Beacon')
AddTextEntry('RUNT_PUSHBAR', 'Push Bar')
AddTextEntry('RUNT_BENTGRILLE', 'Bent Grille')
AddTextEntry('RUNT_WATERFALL', 'Waterfall Grille')
AddTextEntry('RUNT_HBARS', 'Horizontal Bars')
AddTextEntry('RUNT_EGGCRATE', 'Egg-Crate Grille')
AddTextEntry('RUNT_PAINTEDGRILLE', 'Painted Grille')
AddTextEntry('RUNT_SHUTTERS', 'Radiator Shutters')
AddTextEntry('RUNT_MESHGRILLE', 'Wire Mesh Grille')
AddTextEntry('RUNT_STONEGUARD', 'Stone Guard')
AddTextEntry('RUNT_TANKBUMPER', 'Tank Bumper')
AddTextEntry('RUNT_COWCATCHER', 'Cow Catcher')
AddTextEntry('RUNT_WINCHBUMPER', 'Winch Bumper')
AddTextEntry('RUNT_MISFIT', 'Misfit Hood')
AddTextEntry('RUNT_NOFENDERS', 'Fenders Removed')
AddTextEntry('RUNT_BOBBED', 'Bobbed Fenders')
AddTextEntry('RUNT_TUBEFENDERS', 'Tube Fenders')
AddTextEntry('RUNT_CHAINWHEEL', 'Chain Steering Wheel')
AddTextEntry('RUNT_V8SWAP', 'Dominator V8 Swap')
AddTextEntry('RUNT_NOSIDES', 'Sides Removed')
AddTextEntry('RUNT_MESHSIDES', 'Mesh Sides')
AddTextEntry('RUNT_PATCHSIDES', 'Patchwork Sides')
AddTextEntry('RUNT_NOFIFTH', 'Fifth Wheel Removed')
AddTextEntry('RUNT_SPAREMOUNT', 'Spare Wheel Mount')
AddTextEntry('RUNT_STAKEBED', 'Stake Bed')
AddTextEntry('RUNT_FLATBED', 'Steel Flatbed')
AddTextEntry('RUNT_DROPSIDE', 'Dropside Tray')
AddTextEntry('RUNT_SCRAPBED', 'Scrap Hauler')
AddTextEntry('RUNT_TOWRIG', 'Gin-Pole Tow Rig')
AddTextEntry('RUNT_WATERTANK', 'Water Bowser')
AddTextEntry('RUNT_TILT', 'Canvas Tilt')
AddTextEntry('RUNT_LOWTRAY', 'Low Tray')
AddTextEntry('RUNT_S_GRILL', 'Skull')
AddTextEntry('RUNT_S_CHASSIS5', 'Grille Chains')
AddTextEntry('RUNT_S_EXHAUST', 'Stacks')
AddTextEntry('RUNT_S_SPOILER', 'Sunshade')
AddTextEntry('RUNT_S_CHASSIS', 'Cab Guard')
AddTextEntry('RUNT_S_TRUNK', 'Jerry Cans')
AddTextEntry('RUNT_S_CHASSIS2', 'Tools')
AddTextEntry('RUNT_S_ROOF', 'Roof')
AddTextEntry('RUNT_S_SKIRT', 'Sides')
AddTextEntry('RUNT_S_BUMPER_R', 'Mud Flaps')
AddTextEntry('RUNT_S_BONNET', 'Hood')
AddTextEntry('RUNT_S_DOOR_L', 'Door Armour')
AddTextEntry('RUNT_S_CHASSIS4', 'Roof Horns')
AddTextEntry('RUNT_S_WING_L', 'Cab Lights')
AddTextEntry('RUNT_S_BUMPER_F', 'Front Bar')
AddTextEntry('RUNT_S_ENGINEBAY3', 'Grille')
AddTextEntry('RUNT_S_WING_R', 'Front Fenders')
AddTextEntry('RUNT_S_STEERING', 'Steering Wheel')
AddTextEntry('RUNT_S_ENGINEBAY2', 'Engine')
AddTextEntry('RUNT_S_ENGINEBAY1', 'Engine Sides')
AddTextEntry('RUNT_S_CHASSIS3', 'Rear Deck')
AddTextEntry('RUNT_S_KNOB', 'Gear Knob')
AddTextEntry('RUNT_S_PLTHOLDER', 'Plate Surround')
AddTextEntry('RUNT_S_PLTVANITY', 'Vanity Plate')
AddTextEntry('RUNT_S_INTERIOR2', 'Bobblehead')
AddTextEntry('RUNT_LIV1', 'Factory Fresh')
AddTextEntry('RUNT_LIV2', 'Rust Bucket')
AddTextEntry('RUNT_LIV3', 'Weathered')
-- [mod type] = { [mod index] = { [mod type it clears] = { mod indices } } }
RUNT_CLASH = {
    [5] = { [0] = { [43] = { 2, 3, 4, 5, 6, 7, 8, 9 } }, [1] = { [43] = { 2, 3, 4, 5, 6, 7, 8, 9 } }, [2] = { [43] = { 2, 3, 4, 5, 6, 7, 8, 9 } }, [3] = { [43] = { 2, 3, 4, 5, 6, 7, 8, 9 } } },
    [8] = { [0] = { [10] = { 0, 1, 2 } }, [1] = { [10] = { 0, 1, 2 } }, [2] = { [10] = { 0, 1, 2 } } },
    [10] = { [0] = { [8] = { 0, 1, 2 }, [44] = { 0, 1, 2 } }, [1] = { [8] = { 0, 1, 2 }, [44] = { 0, 1, 2 } }, [2] = { [8] = { 0, 1, 2 }, [44] = { 0, 1, 2 } } },
    [37] = { [0] = { [43] = { 2, 3, 4, 5, 6, 7, 8, 9 } }, [1] = { [43] = { 2, 3, 4, 5, 6, 7, 8, 9 } }, [2] = { [43] = { 2, 3, 4, 5, 6, 7, 8, 9 } }, [3] = { [43] = { 2, 3, 4, 5, 6, 7, 8, 9 } }, [4] = { [43] = { 2, 3, 4, 5, 6, 7, 8, 9 } } },
    [42] = { [0] = { [43] = { 2, 3, 4, 5, 6, 7, 8, 9 } }, [1] = { [43] = { 2, 3, 4, 5, 6, 7, 8, 9 } }, [2] = { [43] = { 2, 3, 4, 5, 6, 7, 8, 9 } }, [3] = { [43] = { 2, 3, 4, 5, 6, 7, 8, 9 } } },
    [43] = { [2] = { [5] = { 0, 1, 2, 3 }, [37] = { 0, 1, 2, 3, 4 }, [42] = { 0, 1, 2, 3 } }, [3] = { [5] = { 0, 1, 2, 3 }, [37] = { 0, 1, 2, 3, 4 }, [42] = { 0, 1, 2, 3 } }, [4] = { [5] = { 0, 1, 2, 3 }, [37] = { 0, 1, 2, 3, 4 }, [42] = { 0, 1, 2, 3 } }, [5] = { [5] = { 0, 1, 2, 3 }, [37] = { 0, 1, 2, 3, 4 }, [42] = { 0, 1, 2, 3 } }, [6] = { [5] = { 0, 1, 2, 3 }, [37] = { 0, 1, 2, 3, 4 }, [42] = { 0, 1, 2, 3 } }, [7] = { [5] = { 0, 1, 2, 3 }, [37] = { 0, 1, 2, 3, 4 }, [42] = { 0, 1, 2, 3 } }, [8] = { [5] = { 0, 1, 2, 3 }, [37] = { 0, 1, 2, 3, 4 }, [42] = { 0, 1, 2, 3 } }, [9] = { [5] = { 0, 1, 2, 3 }, [37] = { 0, 1, 2, 3, 4 }, [42] = { 0, 1, 2, 3 } } },
    [44] = { [0] = { [10] = { 0, 1, 2 } }, [1] = { [10] = { 0, 1, 2 } }, [2] = { [10] = { 0, 1, 2 } } },
}
-- end mod kit labels
