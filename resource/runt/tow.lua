-- Gin-Pole Tow Rig (the Rear Deck mod "RUNT_TOWRIG"): a hook on a steel rope hangs from the pole's sheave, can be carried
-- to another vehicle, hooked on and winched. server.lua keeps the state; every client builds its own local rope and hook.
local SHEAVE = vector3(0.0, -2.10, 1.45) -- truck-local (x right, y forward, z up): where the rope leaves the pole
local WINCH = vector3(0.0, -0.75, 0.70) -- winch drum: the on-foot "at the winch" point

local REAR_DECK, RIG_LABEL = 43, 'RUNT_TOWRIG' -- the mod's index in the slot changes, so it is found by its label
local RANGE = 120.0 -- rigs further from the player than this are not built
local MIN_LEN, MAX_LEN, STOW_LEN = 1.0, 15.0, 0.6
local WIND = 0.6 -- winch speed, m/s
local GRAB, REACH = 2.0, 2.5 -- take / unhook distance; hook-on distance to the target's bounding box
-- ropedata.xml: 0 thin, 1 Wire6 (4 verts), 2 Wire32 (32 verts), 3 mesh, 4 ThinWire32, 5 reins, 6 Thin4, 7 Wire64.
-- 1, 2 and 7 use steel_cable; 2 hangs smoothly without Wire64's cost.
local ROPE_TYPE = 2
-- first model that exists in this build is used: the tow-truck hook (0.53 m, pivot at its eye, hanging down -z), then
-- its twin and a smaller rope hook (checked with mapscan; the winch_hook / cable_hook props carry metres of cable)
local HOOK_MODELS = { 'prop_vehicle_hook', 'prop_v_hook_s', 'prop_rope_hook_01' }
local HAND_BONE, HAND_POS, HAND_ROT = 57005, vector3(0.10, 0.0, -0.05), vector3(0.0, 0.0, 0.0) -- SKEL_R_Hand
local HOOKED_ROT = vector3(0.0, 0.0, 0.0) -- hook's rotation on the target
local RUNT = `runt`
local STOWED = { mode = 'stowed' }

local states = {} -- [truck net id] = state from the server; no entry = stowed
local rigs = {} -- [truck entity] = { veh, net, rope, hook, sig, target, len, goal, t }
local rigOk = {} -- mod index -> true once it is known to be the tow rig
local hookModel, hookTop, hookDrop -- picked once: model hash, top of its bounding box (rope end), eye to bend
local texturesOn = false
local prompt, framing -- the help text + action shown right now, and whether its per-frame loop runs
local winchIn, winchOut, winching = false, false, nil

local function clamp(v, lo, hi) return math.max(lo, math.min(hi, v)) end

local function hasRig(veh)
    local i = GetVehicleMod(veh, REAR_DECK)
    if i < 0 then return false end
    if not rigOk[i] then -- a fitted mod means its kit is set already
        rigOk[i] = GetModTextLabel(veh, REAR_DECK, i) == RIG_LABEL or nil
    end
    return rigOk[i] == true
end

local function loadHook()
    if hookModel ~= nil then return hookModel end
    hookModel = false
    for _, name in ipairs(HOOK_MODELS) do
        local h = joaat(name)
        if IsModelInCdimage(h) then
            RequestModel(h)
            local timeout = GetGameTimer() + 3000
            while not HasModelLoaded(h) and GetGameTimer() < timeout do Wait(0) end
            if HasModelLoaded(h) then
                hookModel = h
                local mn, mx = GetModelDimensions(h)
                hookTop, hookDrop = mx.z, -mn.z * 0.9
                return h
            end
        end
    end
    print('runt: no hook prop found, tow rig disabled')
    return false
end

local function loadRopes()
    if texturesOn and RopeAreTexturesLoaded() then return true end
    RopeLoadTextures()
    texturesOn = true
    local timeout = GetGameTimer() + 3000
    while not RopeAreTexturesLoaded() and GetGameTimer() < timeout do Wait(0) end
    return RopeAreTexturesLoaded()
end

local function unloadRopes()
    texturesOn = false
    -- another script's ropes would go invisible; GetAllRopes may not exist on every build
    if not GetAllRopes or #GetAllRopes() == 0 then RopeUnloadTextures() end
end

local function sheave(veh) return GetOffsetFromEntityInWorldCoords(veh, SHEAVE.x, SHEAVE.y, SHEAVE.z) end

local function teardown(r)
    if r.rope and DoesRopeExist(r.rope) then DeleteRope(r.rope) end
    if r.hook and DoesEntityExist(r.hook) then DeleteEntity(r.hook) end
    r.rope, r.hook, r.sig, r.target = nil, nil, nil, nil
end

local function sigOf(st)
    if st.mode == 'carried' then return 'c' .. st.carrier end
    if st.mode == 'hooked' then return ('h%d %.2f %.2f %.2f'):format(st.target, st.off.x, st.off.y, st.off.z) end
    return 's'
end

local function newHook(p)
    local m = loadHook()
    if not m then return end
    local o = CreateObject(m, p.x, p.y, p.z, false, false, false)
    SetModelAsNoLongerNeeded(m)
    return o
end

-- Builds the rope and hook for the state; false if something it needs isn't there yet (retried next tick).
local function build(r, st)
    if not loadRopes() then return false end
    local veh, s = r.veh, sheave(r.veh)
    local hook, len, ent2, at -- ent2/at: the rope's far end (entity, world position)

    if st.mode == 'carried' then
        local pl = GetPlayerFromServerId(st.carrier)
        if pl == -1 then return false end
        local ped = GetPlayerPed(pl)
        hook = newHook(GetEntityCoords(ped))
        if not hook then return false end
        AttachEntityToEntity(hook, ped, GetPedBoneIndex(ped, HAND_BONE), HAND_POS.x, HAND_POS.y, HAND_POS.z,
            HAND_ROT.x, HAND_ROT.y, HAND_ROT.z, true, true, false, true, 2, true)
        ent2 = hook
        at = GetOffsetFromEntityInWorldCoords(hook, 0.0, 0.0, hookTop)
        len = clamp(#(s - at) + 0.8, STOW_LEN, MAX_LEN)
    elseif st.mode == 'hooked' then
        local target = NetworkDoesNetworkIdExist(st.target) and NetworkGetEntityFromNetworkId(st.target) or 0
        if target == 0 or not DoesEntityExist(target) then return false end
        local o = st.off
        hook = newHook(GetOffsetFromEntityInWorldCoords(target, o.x, o.y, o.z))
        if not hook then return false end
        -- the hook's bend takes the hook point, so its eye (where the rope ties on) sits hookDrop above it
        AttachEntityToEntity(hook, target, 0, o.x, o.y, o.z + hookDrop, HOOKED_ROT.x, HOOKED_ROT.y, HOOKED_ROT.z,
            false, false, false, false, 2, true)
        at = GetOffsetFromEntityInWorldCoords(target, o.x, o.y, o.z + hookDrop + hookTop)
        ent2, len, r.target = target, clamp(st.len, MIN_LEN, MAX_LEN), target
        ActivatePhysics(target)
    else -- stowed: the hook hangs free on a short rope and swings with the truck
        hook = newHook(vector3(s.x, s.y, s.z - STOW_LEN))
        if not hook then return false end
        SetEntityDynamic(hook, true)
        SetEntityNoCollisionEntity(hook, veh, false) -- false: until turned back on, not just this frame
        ent2, len = hook, STOW_LEN
        at = GetOffsetFromEntityInWorldCoords(hook, 0.0, 0.0, hookTop)
        ActivatePhysics(hook)
    end

    local rope = AddRope(s.x, s.y, s.z, 0.0, 0.0, 0.0, MAX_LEN, ROPE_TYPE, len, 0.5, WIND, false, false, false, 1.0, false, 0)
    if not rope or not DoesRopeExist(rope) then DeleteEntity(hook) return false end
    AttachEntitiesToRope(rope, veh, ent2, s.x, s.y, s.z, at.x, at.y, at.z, len, false, false, nil, nil)
    r.rope, r.hook, r.len, r.goal = rope, hook, len, len
    return true
end

local function send(r, ...) TriggerServerEvent('runt:tow', r.net, ...) end

-- the nearest other vehicle the carried hook can reach, and the nearest point on its bounding box (its own space)
local function hookTarget(r, hp)
    local best, bv, boff = REACH
    for _, v in ipairs(GetGamePool('CVehicle')) do
        if v ~= r.veh and #(GetEntityCoords(v) - hp) < 15.0 then
            local mn, mx = GetModelDimensions(GetEntityModel(v))
            local l = GetOffsetFromEntityGivenWorldCoords(v, hp.x, hp.y, hp.z)
            local c = vector3(clamp(l.x, mn.x, mx.x), clamp(l.y, mn.y, mx.y), clamp(l.z, mn.z, mx.z)) -- nearest point on the box
            local d = #(l - c)
            if d <= best then best, bv, boff = d, v, c end
        end
    end
    return bv, boff
end

local function frameLoop()
    while prompt do
        BeginTextCommandDisplayHelp('STRING')
        AddTextComponentSubstringPlayerName(prompt.text)
        EndTextCommandDisplayHelp(0, false, true, -1)
        if IsControlJustPressed(0, 38) then -- E
            local p = prompt
            prompt = nil
            p.fn()
        end
        Wait(0)
    end
    framing = false
end

local function setPrompt(p)
    prompt = p
    if p and not framing then
        framing = true
        CreateThread(frameLoop)
    end
end

-- what E would do for this player right now (nil if nothing)
local function pickPrompt(ped, me)
    if IsPedInAnyVehicle(ped, false) or IsEntityDead(ped) then return end
    local pc = GetEntityCoords(ped)
    for _, r in pairs(rigs) do
        local st = states[r.net]
        if st and st.mode == 'carried' and st.carrier == me and r.hook and DoesEntityExist(r.hook) then
            local hp = GetEntityCoords(r.hook)
            local v, off = hookTarget(r, hp)
            if v then
                if not NetworkGetEntityIsNetworked(v) then return end
                return { text = 'Press ~INPUT_PICKUP~ to hook on', fn = function()
                    NetworkRequestControlOfEntity(v) -- so the rope's pull on it is simulated here
                    local len = clamp(#(sheave(r.veh) - GetOffsetFromEntityInWorldCoords(v, off.x, off.y, off.z)), MIN_LEN, MAX_LEN)
                    send(r, 'hook', NetworkGetNetworkIdFromEntity(v), { x = off.x, y = off.y, z = off.z, len = len })
                end }
            elseif #(hp - sheave(r.veh)) < GRAB + 1.0 then
                return { text = 'Press ~INPUT_PICKUP~ to hang the hook back up', fn = function() send(r, 'stow') end }
            end
            return
        end
    end
    for _, r in pairs(rigs) do
        local st = states[r.net] or STOWED
        if st.mode == 'stowed' and r.hook and DoesEntityExist(r.hook) and #(GetEntityCoords(r.hook) - pc) < GRAB then
            return { text = 'Press ~INPUT_PICKUP~ to take the hook', fn = function() send(r, 'take') end }
        elseif st.mode == 'hooked' and r.target and DoesEntityExist(r.target) then
            local o = st.off
            if #(GetOffsetFromEntityInWorldCoords(r.target, o.x, o.y, o.z) - pc) < GRAB then
                return { text = 'Press ~INPUT_PICKUP~ to unhook', fn = function() send(r, 'stow') end }
            end
        end
    end
end

-- keeps one rig's rope and hook right; true while it needs fast ticks (carried, hooked)
local function tick(r, me, ped, now)
    local st = states[r.net] or STOWED
    local sig = sigOf(st)
    if r.sig ~= sig or not (r.rope and DoesRopeExist(r.rope)) or not (r.hook and DoesEntityExist(r.hook))
        or (r.target and not DoesEntityExist(r.target)) then
        teardown(r)
        if build(r, st) then r.sig = sig else return st.mode ~= 'stowed' end
    end
    local s = sheave(r.veh)

    if st.mode == 'stowed' then
        -- physics glitch (hook fell off, truck teleported): put it back under the sheave
        if #(GetEntityCoords(r.hook) - s) > STOW_LEN + 1.5 then
            SetEntityCoordsNoOffset(r.hook, s.x, s.y, s.z - STOW_LEN, false, false, false)
        end
        return false
    elseif st.mode == 'carried' then
        local d = #(s - GetEntityCoords(r.hook))
        RopeForceLength(r.rope, clamp(d + 0.8, STOW_LEN, MAX_LEN)) -- pays out as the carrier walks (slack for a 100 ms tick)
        if st.carrier == me and (d > MAX_LEN or IsPedInAnyVehicle(ped, false) or IsEntityDead(ped))
            and now - (r.dropAt or 0) > 1000 then
            r.dropAt = now
            send(r, 'stow') -- rope's out, or they got in a car: the hook drops back
        end
    else
        local dt = (now - (r.t or now)) / 1000
        if winching ~= r then
            r.goal = st.len
            r.len = r.len + clamp(r.goal - r.len, -WIND * 1.6 * dt, WIND * 1.6 * dt) -- ease towards the winch operator's length
            RopeForceLength(r.rope, r.len)
        end
        -- pulled further than the rope allows (truck jerked away): let it give instead of letting the physics blow up
        local d = RopeGetDistanceBetweenEnds(r.rope)
        if d > r.len + 1.5 and winching ~= r then
            r.len = math.min(d, MAX_LEN)
            RopeForceLength(r.rope, r.len)
            if d > MAX_LEN + 3.0 and NetworkGetEntityOwner(r.veh) == PlayerId() and now - (r.dropAt or 0) > 1000 then
                r.dropAt = now
                send(r, 'stow') -- the truck's owner lets go; the server ignores duplicates
            end
        end
    end
    r.t = now
    return true
end

local function scan(p)
    local wanted = {}
    for _, v in ipairs(GetGamePool('CVehicle')) do
        if GetEntityModel(v) == RUNT and #(GetEntityCoords(v) - p) < RANGE and hasRig(v) and NetworkGetEntityIsNetworked(v) then
            wanted[v] = true
        end
    end
    for v, r in pairs(rigs) do
        if not wanted[v] then
            teardown(r)
            rigs[v] = nil
        end
    end
    for v in pairs(wanted) do
        if not rigs[v] then rigs[v] = { veh = v, net = NetworkGetNetworkIdFromEntity(v) } end
    end
end

-- Idle: one pool scan a second. With a rig in range, 250 ms ticks (100 ms while a hook is carried or hooked).
CreateThread(function()
    local nextScan = 0
    while true do
        local ped, now = PlayerPedId(), GetGameTimer()
        if now >= nextScan then
            scan(GetEntityCoords(ped))
            nextScan = now + 1000
        end
        local wait = 1000
        if next(rigs) then
            wait = 250
            local me = GetPlayerServerId(PlayerId())
            for _, r in pairs(rigs) do
                if tick(r, me, ped, now) then wait = 100 end
            end
            local p = pickPrompt(ped, me)
            if p or prompt then setPrompt(p) end
        else
            if prompt then setPrompt(nil) end
            if texturesOn then unloadRopes() end
        end
        Wait(wait)
    end
end)

-- Winch: PAGEUP in, PAGEDOWN out (rebindable). The runt's driver, or on foot at the winch drum.
local function winchRig()
    local ped = PlayerPedId()
    local veh = GetVehiclePedIsIn(ped, false)
    local pc = GetEntityCoords(ped)
    for _, r in pairs(rigs) do
        local st = states[r.net]
        if st and st.mode == 'hooked' and r.rope and r.target then
            local w = GetOffsetFromEntityInWorldCoords(r.veh, WINCH.x, WINCH.y, WINCH.z)
            if (veh == r.veh and GetPedInVehicleSeat(veh, -1) == ped) or (veh == 0 and #(pc - w) < 3.0) then return r end
        end
    end
end

local function startWinch()
    if winching then return end
    local r = winchRig()
    if not r then return end
    winching = r
    CreateThread(function()
        NetworkRequestControlOfEntity(r.target) -- the target's owner's rope is the one that pulls it
        local sent = 0
        while (winchIn or winchOut) and r.rope and DoesRopeExist(r.rope) and (states[r.net] or STOWED).mode == 'hooked' do
            local dir = (winchOut and 1 or 0) - (winchIn and 1 or 0)
            if dir ~= 0 then
                r.len = clamp(r.len + dir * WIND * GetFrameTime(), MIN_LEN, MAX_LEN)
                r.goal = r.len
                RopeForceLength(r.rope, r.len)
                local now = GetGameTimer()
                if now - sent > 250 then
                    sent = now
                    send(r, 'len', r.len)
                end
            end
            Wait(0)
        end
        send(r, 'len', r.len)
        winching = nil
    end)
end

RegisterCommand('+runt_winch_in', function() winchIn = true startWinch() end, false)
RegisterCommand('-runt_winch_in', function() winchIn = false end, false)
RegisterCommand('+runt_winch_out', function() winchOut = true startWinch() end, false)
RegisterCommand('-runt_winch_out', function() winchOut = false end, false)
RegisterKeyMapping('+runt_winch_in', 'Tow rig: winch in', 'keyboard', 'PAGEUP')
RegisterKeyMapping('+runt_winch_out', 'Tow rig: winch out', 'keyboard', 'PAGEDOWN')

RegisterNetEvent('runt:tow:state', function(net, st) states[net] = st or nil end)
RegisterNetEvent('runt:tow:all', function(list)
    states = {}
    for _, e in ipairs(list) do states[e[1]] = e[2] end
end)

AddEventHandler('onClientResourceStart', function(res)
    if res == GetCurrentResourceName() then TriggerServerEvent('runt:tow:sync') end
end)

AddEventHandler('onResourceStop', function(res)
    if res ~= GetCurrentResourceName() then return end
    for _, r in pairs(rigs) do teardown(r) end
    if texturesOn then unloadRopes() end
end)
