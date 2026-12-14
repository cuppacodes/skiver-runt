"""The Runt's engine sound: IAmGtaBoy's "Detroit 6-71 Diesel Sound Mod" (gta5-mods.com/vehicles/detroit-6-71-diesel-sound-mod),
fitted as an add-on instead of the mod's replace of vanilla rig_2 (the Phantom's sound). Credit: IAmGtaBoy. The mod's
licence lets edits through but allows re-uploads only to gta5-mods.com with credit, so its wavs stay out of git: this
script downloads the zip into build/ (sha256-checked) and builds from that.

The six loops go into dlc_runt/runt.awc under their own names with the mod's headroom (from its rig_2.oac). The sound
config copies the Phantom's loop-based engine (vanilla game.dat151: CarAudioSettings "phantom", VehicleEngineAudioSettings
hash_8C8E2233, its six SimpleSounds in sounds.dat54), pointed at our streams. The mod's four small extras (0x... wavs) stay
vanilla: the Phantom's other sounds still play from vanilla rig_2.

usage: python audio/make_engine.py
writes build/audio/{*.wav, runt.awc.xml} and build/audio/out/{audioconfig/*.rel, sfx/dlc_runt/runt.awc}, which
build.py's install copies into the resource. Needs soundfile, and tools/audiobuild built (README).
"""
import hashlib, os, shutil, subprocess, urllib.request, zipfile
import soundfile as sf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "build", "audio")
ZIP = os.path.join(ROOT, "build", "dl6571", "mod.zip")
URL = "https://files.gta5-mods.com/uploads/detroit-6-71-diesel-sound-mod/4015ec-Detroit%20Diesel%20Mod.zip"
SHA = "641fb45affca251dae0084ebef264dd892254202cdcff779d1d6898deb165d39"  # matches the page's VirusTotal hash
# our stream -> (mod wav, headroom from rig_2.oac)
LOOPS = {
    "engine_low": ("RIG_2_ENGINE_LOW", 0), "engine_high": ("RIG_2_ENGINE_HIGH", 41),
    "exhaust_low": ("RIG_2_EXHAUST_LOW", -191), "exhaust_high": ("RIG_2_EXHAUST_HIGH", -120),
    "engine_idle": ("RIG_2_ENG_IDLE_LOOP", -191), "exhaust_idle": ("RIG_2_EX_IDLE_LOOP", -191),
}


def fetch():
    if not os.path.exists(ZIP):
        os.makedirs(os.path.dirname(ZIP), exist_ok=True)
        req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req) as r, open(ZIP, "wb") as f:
            shutil.copyfileobj(r, f)
    got = hashlib.sha256(open(ZIP, "rb").read()).hexdigest()
    assert got == SHA, f"{ZIP}: sha256 {got}, expected {SHA}"


def stream_xml(name, samples, rate, headroom):
    return f"""  <Item>
   <Name>{name}</Name>
   <FileName>{name}.wav</FileName>
   <Chunks>
    <Item>
     <Type>peak</Type>
    </Item>
    <Item>
     <Type>data</Type>
    </Item>
    <Item>
     <Type>format</Type>
     <Codec>PCM</Codec>
     <Samples value="{samples}" />
     <SampleRate value="{rate}" />
     <Headroom value="{headroom}" />
     <PlayBegin value="0" />
     <PlayEnd value="0" />
     <LoopBegin value="0" />
     <LoopEnd value="0" />
     <LoopPoint value="0" />
     <Peak unk="0" />
    </Item>
   </Chunks>
  </Item>
"""


def main():
    fetch()
    os.makedirs(OUT, exist_ok=True)
    streams = []
    with zipfile.ZipFile(ZIP) as z:
        members = {os.path.basename(n).upper(): n for n in z.namelist()}
        for name, (src, headroom) in LOOPS.items():
            wav = os.path.join(OUT, name + ".wav")
            with z.open(members[src + ".WAV"]) as r, open(wav, "wb") as f:
                shutil.copyfileobj(r, f)
            info = sf.info(wav)
            assert info.channels == 1 and info.subtype == "PCM_16", f"{src}: {info.channels}ch {info.subtype}"
            streams.append(stream_xml(name, info.frames, info.samplerate, headroom))
            print(f"[audio] {name} <- {src}: {info.frames / info.samplerate:.2f}s @ {info.samplerate}")
    awc = ('<?xml version="1.0" encoding="UTF-8"?>\n<AudioWaveContainer>\n <Version value="1" />\n'
           ' <ChunkIndices value="True" />\n <MultiChannelEncrypt value="False" />\n'
           ' <WholeFileEncrypt value="False" />\n <Streams>\n' + "".join(streams) + " </Streams>\n</AudioWaveContainer>\n")
    open(os.path.join(OUT, "runt.awc.xml"), "w").write(awc)
    tool = os.environ.get("AUDIOBUILD", os.path.join(ROOT, "tools", "audiobuild", "bin", "audiobuild.exe"))
    res = os.path.join(OUT, "out")
    os.makedirs(os.path.join(res, "audioconfig"), exist_ok=True)
    os.makedirs(os.path.join(res, "sfx", "dlc_runt"), exist_ok=True)
    subprocess.run([tool, "awc", os.path.join(OUT, "runt.awc.xml"), OUT, os.path.join(res, "sfx", "dlc_runt", "runt.awc")], check=True)
    for n in ("runt_game.dat151", "runt_sounds.dat54"):
        subprocess.run([tool, "rel", os.path.join(ROOT, "audio", n + ".xml"), os.path.join(res, "audioconfig", n + ".rel")], check=True)


if __name__ == "__main__":
    main()
