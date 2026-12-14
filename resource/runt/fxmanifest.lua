fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'runt'
description 'Skiver Runt - mini 1940s semi tractor, factory fresh or wasteland via its mod kit (github cuppacodes/skiver-runt)'

files {
    'data/vehicles.meta',
    'data/carvariations.meta',
    'data/carcols.meta',
    'data/handling.meta',
    'audioconfig/runt_game.dat151.rel',
    'audioconfig/runt_sounds.dat54.rel',
    'sfx/dlc_runt/runt.awc',
}

data_file 'HANDLING_FILE' 'data/handling.meta'
data_file 'VEHICLE_METADATA_FILE' 'data/vehicles.meta'
data_file 'CARCOLS_FILE' 'data/carcols.meta'
data_file 'VEHICLE_VARIATION_FILE' 'data/carvariations.meta'
-- Detroit Diesel 6-71 engine: IAmGtaBoy's sound mod loops as an add-on (audio/make_engine.py)
data_file 'AUDIO_GAMEDATA' 'audioconfig/runt_game.dat'
data_file 'AUDIO_SOUNDDATA' 'audioconfig/runt_sounds.dat'
data_file 'AUDIO_WAVEPACK' 'sfx/dlc_runt'

client_scripts { 'client.lua', 'tow.lua' }
server_script 'server.lua' -- relays the tow rig's state; needs OneSync
