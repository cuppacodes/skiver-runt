// assetinfo info <file.yft|file.ytd>...      resource memory sizes, LOD tri counts, shaders, textures, physics children
// assetinfo extract <file.ytd> <outdir>       every texture as .dds
// assetinfo game <cmd> ...                    read the legacy GTA V install (GTA5_DIR):
//     yft <name>...                 same summary as info, for vanilla models
//     ytd <name>...                 texture list of every vanilla <name>.ytd
//     tex <outdir> <ytd> <tex>...   save those textures of <ytd>.ytd as .dds
//     handling <name>...            the vanilla handling.meta items with these handlingNames
//     find <outdir> <tex>...        search vehicle .ytd files (and cs1_* map ytds) for these textures, save the first copy of each
//     makes                         every vehicleMakeName in the vehicles.meta files, with its models
//     texgrep <regex>               texture names (any .ytd / .ydr / .yft) matching a regex, with their file
using CodeWalker.GameFiles;
using CodeWalker.Utils;
using System.Text;
using System.Text.RegularExpressions;

var mode = args[0];
if (mode == "info") { foreach (var p in args.Skip(1)) Info(Path.GetFileName(p), File.ReadAllBytes(p)); return; }
if (mode == "extract") {
    var y = new YtdFile(); y.Load(File.ReadAllBytes(args[1])); Directory.CreateDirectory(args[2]);
    foreach (var t in y.TextureDict.Textures.data_items) File.WriteAllBytes(Path.Combine(args[2], t.Name.ToLowerInvariant() + ".dds"), DDSIO.GetDDSFile(t));
    Console.WriteLine($"{y.TextureDict.Textures.data_items.Length} textures -> {args[2]}"); return;
}
if (mode != "game") throw new Exception("mode?");
var gta = Environment.GetEnvironmentVariable("GTA5_DIR") ?? @"D:\SteamLibrary\steamapps\common\Grand Theft Auto V";
GTA5Keys.LoadFromPath(gta, false, null);
var m = new RpfManager();
m.Init(gta, false, s => { }, s => Console.Error.WriteLine(s), false, true);
var cmd = args[1];
var makes = new SortedDictionary<string, SortedSet<string>>();
var texRe = cmd == "texgrep" ? new Regex(args[2], RegexOptions.IgnoreCase) : null;
var names = args.Skip(cmd == "tex" ? 3 : cmd == "find" ? 3 : 2).Select(a => a.ToLowerInvariant()).ToList();
foreach (var rpf in m.AllRpfs) {
    if (rpf.AllEntries == null) continue;
    foreach (var e in rpf.AllEntries) {
        var n = e.Name.ToLowerInvariant();
        try {
            if (cmd == "yft" && n.EndsWith(".yft") && names.Contains(n[..^4])) {
                var re = (RpfResourceFileEntry)e;
                Console.WriteLine($"\n#### {e.Path}  system(virtual) {re.SystemSize / 1048576.0:F1} MiB  graphics(physical) {re.GraphicsSize / 1048576.0:F1} MiB");
                InfoYft(m.GetFile<YftFile>(e));
            }
            else if (cmd == "ytd" && n.EndsWith(".ytd") && names.Contains(n[..^4])) {
                var y = m.GetFile<YtdFile>(e); Console.WriteLine($"\n#### {e.Path}"); DumpTextures(y.TextureDict);
            } else if (cmd == "tex" && n == args[3].ToLowerInvariant() + ".ytd") {
                var y = m.GetFile<YtdFile>(e); Directory.CreateDirectory(args[2]);
                foreach (var t in y.TextureDict.Textures.data_items)
                    if (names.Contains(t.Name.ToLowerInvariant())) {
                        File.WriteAllBytes(Path.Combine(args[2], t.Name.ToLowerInvariant() + ".dds"), DDSIO.GetDDSFile(t));
                        Console.WriteLine($"{e.Path}: {t.Name} {t.Width}x{t.Height} {t.Format}");
                    }
            } else if (cmd == "find" && n.EndsWith(".ytd") && (e.Path.ToLowerInvariant().Contains("vehicle") || n.StartsWith("cs1_"))) {
                var y = m.GetFile<YtdFile>(e); Directory.CreateDirectory(args[2]);
                foreach (var t in y?.TextureDict?.Textures?.data_items ?? Array.Empty<Texture>()) {
                    var tn = t.Name.ToLowerInvariant();
                    if (!names.Contains(tn)) continue;
                    Console.WriteLine($"{tn} <- {e.Path} {t.Width}x{t.Height} {t.Format}");
                    var outp = Path.Combine(args[2], tn + ".dds");
                    if (!File.Exists(outp)) File.WriteAllBytes(outp, DDSIO.GetDDSFile(t));
                }
            } else if (cmd == "makes" && n == "vehicles.meta") {
                var xml = Encoding.UTF8.GetString(m.GetFileData(e.Path));
                foreach (Match mt in Regex.Matches(xml, @"<modelName>(\w+)</modelName>.*?<vehicleMakeName>(\w*)</vehicleMakeName>", RegexOptions.Singleline))
                    (makes.TryGetValue(mt.Groups[2].Value, out var set) ? set : makes[mt.Groups[2].Value] = new()).Add(mt.Groups[1].Value);
            } else if (cmd == "texgrep" && n.EndsWith(".ytd")) {
                var y = m.GetFile<YtdFile>(e);
                foreach (var t in y?.TextureDict?.Textures?.data_items ?? Array.Empty<Texture>())
                    if (texRe!.IsMatch(t.Name)) Console.WriteLine($"{t.Name} {t.Width}x{t.Height} {t.Format} <- {e.Path}");
            } else if (cmd == "handling" && n == "handling.meta") {
                var xml = Encoding.UTF8.GetString(m.GetFileData(e.Path));
                foreach (Match mt in Regex.Matches(xml, @"<Item type=""CHandlingData"">.*?</Item>\s*</SubHandlingData>|<Item type=""CHandlingData"">.*?<handlingName>(\w+)</handlingName>.*?(?=<Item type=""CHandlingData"">|</HandlingData>)", RegexOptions.Singleline)) {
                    var hn = Regex.Match(mt.Value, @"<handlingName>(\w+)</handlingName>").Groups[1].Value.ToLowerInvariant();
                    if (names.Contains(hn)) Console.WriteLine($"\n#### {e.Path}\n{mt.Value}");
                }
            }
        } catch (Exception ex) { Console.WriteLine(e.Path + " ERROR " + ex.Message); }
    }
}

static void Info(string label, byte[] raw) {
    var data = raw;
    var entry = RpfFile.CreateResourceFileEntry(ref data, 0);
    Console.WriteLine($"\n#### {label}  disk {raw.Length / 1048576.0:F1} MiB  system(virtual) {entry.SystemSize / 1048576.0:F1} MiB  graphics(physical) {entry.GraphicsSize / 1048576.0:F1} MiB  ver {entry.Version}");
    if (label.EndsWith(".ytd", StringComparison.OrdinalIgnoreCase)) {
        var y = new YtdFile(); y.Load(raw); DumpTextures(y.TextureDict); return;
    }
    var f = new YftFile(); f.Load(raw);
    InfoYft(f);
}
static void InfoYft(YftFile f) {
    var d = f.Fragment.Drawable;
    Console.WriteLine($"lodDists H/M/L/V = {d.LodDistHigh}/{d.LodDistMed}/{d.LodDistLow}/{d.LodDistVlow}");
    DumpLods(d, "");
    var sg = d.ShaderGroup;
    var refs = new SortedSet<string>();
    foreach (var s in sg?.Shaders?.data_items ?? Array.Empty<ShaderFX>())
        foreach (var p in s.ParametersList?.Parameters ?? Array.Empty<ShaderParameter>())
            if (p.DataType == 0 && p.Data is TextureBase tb && !string.IsNullOrEmpty(tb.Name)) refs.Add(tb.Name.ToLowerInvariant());
    Console.WriteLine($"shaders: {sg?.Shaders?.data_items?.Length}");
    Console.WriteLine("referenced textures: " + string.Join(" ", refs));
    if (sg?.TextureDictionary != null) { Console.WriteLine("embedded texture dictionary:"); DumpTextures(sg.TextureDictionary); }
    else Console.WriteLine("embedded textures: none");
    var bones = d.Skeleton?.BonesMap;
    string Bn(ushort tag) => bones != null && bones.TryGetValue(tag, out var b) ? b.Name : $"tag{tag}";
    var pl = f.Fragment.PhysicsLODGroup?.PhysicsLOD1;
    var kids = pl?.Children?.data_items ?? Array.Empty<FragPhysTypeChild>();
    var bnds = (pl?.Bound as BoundComposite)?.Children?.data_items;
    var groups = pl?.Groups?.data_items;
    Console.WriteLine($"physics children: {kids.Length}");
    for (int i = 0; i < kids.Length; i++) {
        var c = kids[i];
        var bt = bnds != null && i < bnds.Length ? bnds[i]?.Type.ToString() : "?";
        var gname = groups != null && c.GroupIndex < groups.Length ? groups[c.GroupIndex].Name.ToString() : "?";
        long tris = 0;
        foreach (var md in c.Drawable1?.DrawableModels?.High ?? Array.Empty<DrawableModel>()) foreach (var g in md.Geometries ?? Array.Empty<DrawableGeometry>()) tris += g.IndicesCount / 3;
        Console.WriteLine($"  [{i}] bone={Bn(c.BoneTag)} group={gname} bound={bt} mass={c.PristineMass:F1} drawable1HighTris={tris}");
    }
    Console.WriteLine("bones: " + string.Join(" ", (d.Skeleton?.BonesSorted ?? Array.Empty<Bone>()).Select(b => $"{b.Name}({b.Tag})")));
}
static void DumpLods(DrawableBase d, string ind) {
    var b = d.DrawableModels;
    foreach (var (name, models) in new[] { ("HIGH", b?.High), ("MED", b?.Med), ("LOW", b?.Low), ("VLOW", b?.VLow) }) {
        if (models == null) { Console.WriteLine($"{ind}{name}: none"); continue; }
        long tris = 0, verts = 0; int geoms = 0;
        foreach (var md in models) foreach (var g in md.Geometries ?? Array.Empty<DrawableGeometry>()) { tris += g.IndicesCount / 3; verts += g.VerticesCount; geoms++; }
        Console.WriteLine($"{ind}{name}: {models.Length} models, {geoms} geometries, {verts} verts, {tris} tris");
    }
}
static void DumpTextures(TextureDictionary td) {
    long total = 0;
    var list = td?.Textures?.data_items ?? Array.Empty<Texture>();
    foreach (var t in list.OrderByDescending(t => (long)t.Width * t.Height)) {
        long len = t.Data?.FullData?.Length ?? 0; total += len;
        Console.WriteLine($"  {t.Name,-40} {t.Width}x{t.Height} {t.Format} mips={t.Levels} {len / 1024.0:F0} KiB");
    }
    Console.WriteLine($"  {list.Length} textures, {total / 1048576.0:F1} MiB of pixel data");
}
if (cmd == "makes") foreach (var (k, v) in makes) Console.WriteLine($"{k}: {string.Join(" ", v.Take(12))}{(v.Count > 12 ? $" (+{v.Count - 12})" : "")}");
