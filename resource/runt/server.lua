-- Gin-Pole Tow Rig: relays the rig's state and checks what clients claim. Clients build the ropes (tow.lua).
-- State per truck net id (absent = stowed):
--   { mode = 'carried', carrier = <server id> }
--   { mode = 'hooked', target = <net id>, off = { x, y, z }, len = <m> }
-- Needs OneSync (server-side entity coords).
local MIN_LEN, MAX_LEN = 1.0, 15.0
local REACH = 25.0 -- sender to truck: 15 m of rope + the truck + lag
local RUNT = joaat('runt')
local rigs = {}

local function push(net) TriggerClientEvent('runt:tow:state', -1, net, rigs[net] or false) end

local function num(v, lo, hi)
    v = tonumber(v)
    if not v or v ~= v then return end -- nil or NaN
    return math.max(lo, math.min(hi, v))
end

local function vehicle(net)
    net = tonumber(net)
    net = net and math.tointeger(net)
    local e = net and NetworkGetEntityFromNetworkId(net) or 0
    if e ~= 0 and DoesEntityExist(e) and GetEntityType(e) == 2 then return e, net end
end

RegisterNetEvent('runt:tow', function(truckNet, act, a, b)
    local src = source
    local truck, net = vehicle(truckNet)
    if not truck or GetEntityModel(truck) ~= RUNT then return end
    local ped = GetPlayerPed(src)
    if ped == 0 or #(GetEntityCoords(ped) - GetEntityCoords(truck)) > REACH then return end
    local st = rigs[net]

    if act == 'take' then
        if not st then rigs[net] = { mode = 'carried', carrier = src } end
    elseif act == 'stow' then -- the carrier puts it back, or anyone near unhooks
        if st and (st.mode == 'hooked' or st.carrier == src) then rigs[net] = nil end
    elseif act == 'hook' then -- a = target net id, b = { x, y, z, len } (hook point in the target's space)
        if not st or st.carrier ~= src or type(b) ~= 'table' then return end
        local target, tnet = vehicle(a)
        if not target or target == truck then return end
        if #(GetEntityCoords(ped) - GetEntityCoords(target)) > 15.0 then return end
        local x, y, z, len = num(b.x, -12, 12), num(b.y, -12, 12), num(b.z, -12, 12), num(b.len, MIN_LEN, MAX_LEN)
        if not (x and y and z and len) then return end
        rigs[net] = { mode = 'hooked', target = tnet, off = { x = x, y = y, z = z }, len = len }
    elseif act == 'len' then
        local len = num(a, MIN_LEN, MAX_LEN)
        if not st or st.mode ~= 'hooked' or not len then return end
        st.len = len
    else
        return
    end
    push(net)
end)

-- a joining client (or a restarted resource) asks for everything that isn't stowed
RegisterNetEvent('runt:tow:sync', function()
    local all = {}
    for net, st in pairs(rigs) do all[#all + 1] = { net, st } end
    TriggerClientEvent('runt:tow:all', source, all)
end)

AddEventHandler('playerDropped', function()
    local src = source
    for net, st in pairs(rigs) do
        if st.carrier == src then rigs[net] = nil push(net) end
    end
end)

-- clean up rigs whose truck, target or carrier is gone (nothing runs while rigs is empty)
CreateThread(function()
    while true do
        Wait(5000)
        for net, st in pairs(rigs) do
            local truck = vehicle(net)
            local gone = not truck
            if not gone and st.target then gone = not vehicle(st.target) end
            if not gone and st.carrier then
                local p = GetPlayerPed(st.carrier)
                gone = p == 0 or #(GetEntityCoords(p) - GetEntityCoords(truck)) > REACH + 10.0
            end
            if gone then rigs[net] = nil push(net) end
        end
    end
end)
