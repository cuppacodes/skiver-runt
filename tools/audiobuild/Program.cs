// CodeWalker.Core wrapper for the Kaddi's engine audio.
//   rel  <in.xml> <out.rel>            XML -> .rel (dat151 / dat54)
//   awc  <in.awc.xml> <wavdir> <out>   XML + wavs -> .awc
//   readawc <in.awc> <outdir>          .awc -> XML + wavs (to check a build)
//   readrel <in.rel> <out.xml>         .rel -> XML (to check a build)
//   dumprel <path-suffix> <out.xml>    vanilla rel -> XML (GTA5_DIR, GTA5_GEN9=1 for Enhanced; Rockstar data, keep out of git)
using CodeWalker.GameFiles;
var mode = args[0];
if (mode == "rel") {
    var rel = XmlRel.GetRel(File.ReadAllText(args[1]));
    File.WriteAllBytes(args[2], rel.Save());
    Console.WriteLine($"rel {args[2]} items={rel.RelDatas?.Length}");
} else if (mode == "awc") {
    var awc = XmlAwc.AwcYft(File.ReadAllText(args[1]), args[2]);
    File.WriteAllBytes(args[3], awc.Save());
    Console.WriteLine($"awc {args[3]} streams={awc.Streams?.Length}");
} else if (mode == "readawc") {
    var awc = new AwcFile(); var data = File.ReadAllBytes(args[1]);
    awc.Load(data, new RpfResourceFileEntry { Name = Path.GetFileName(args[1]), FileSize = (uint)data.Length });
    Directory.CreateDirectory(args[2]);
    File.WriteAllText(Path.Combine(args[2], Path.GetFileName(args[1]) + ".xml"), AwcXml.GetXml(awc, args[2]));
    Console.WriteLine($"read {args[1]} streams={awc.Streams?.Length}");
} else if (mode == "readrel") {
    var data = File.ReadAllBytes(args[1]); var rel = new RelFile();
    rel.Load(data, new RpfBinaryFileEntry { Name = Path.GetFileName(args[1]), FileSize = (uint)data.Length });
    File.WriteAllText(args[2], RelXml.GetXml(rel)); Console.WriteLine($"read {args[1]} items={rel.RelDatas?.Length}");
} else if (mode == "dumprel") {
    var gta = Environment.GetEnvironmentVariable("GTA5_DIR") ?? @"D:\SteamLibrary\steamapps\common\Grand Theft Auto V";
    var gen9 = Environment.GetEnvironmentVariable("GTA5_GEN9") == "1";  // Enhanced install
    GTA5Keys.LoadFromPath(gta, gen9, null);
    var m = new RpfManager(); m.Init(gta, gen9, s => { }, s => Console.Error.WriteLine(s), false, true);
    foreach (var rpf in m.AllRpfs) foreach (var e in rpf.AllEntries ?? new List<RpfEntry>())
        if (e.Path.ToLower().EndsWith(args[1].ToLower())) {
            var r = m.GetFile<RelFile>(e); File.WriteAllText(args[2], RelXml.GetXml(r)); Console.WriteLine("dumped " + e.Path); return;
        }
    Console.WriteLine("not found");
}
