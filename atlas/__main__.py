"""BedrockAtlas: find and verify offsets in Minecraft Bedrock for Windows.

  python -m atlas scan                          scan the installed game
  python -m atlas scan game.exe                 scan any version
  python -m atlas scan new.exe --from old.exe   also carry names over from an older version
  python -m atlas world                         show the seed, difficulty, weather, time, rules and the block you look at
  python -m atlas record                        log what changes while you play through a short checklist
  python -m atlas record --weather              the same for rain and thunder, in your own world
  python -m atlas find GameMode                 search the scan of the newest game version
  python -m atlas grade new.exe --from old.exe  measure how often carried names are right for these two versions
  python -m atlas diff OLD NEW                  what changed between two scanned versions
  python -m atlas live                          check the scan against the running game and find struct fields (read only)
"""
import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

from . import blocks, catalog, chat, gameplay, output, saved
from .image import Image, fmt
from .match import grade, match, solid

INSTALLED = Path(r"C:\XboxGames\Minecraft for Windows\Content\Minecraft.Windows.exe")
OUT = Path("out")


def version_of(path, im):
    for name in ("MicrosoftGame.Config", "AppxManifest.xml"):
        f = path.parent / name
        if f.exists() and (m := re.search(r'<Identity[^>]*?\sVersion="([\d.]+)"', f.read_text("utf-8", "ignore"), re.S)):
            return m.group(1)
    m = re.search(r"\d+\.\d+\.\d+(\.\d+)?", path.stem)
    return m.group(0) if m else im.sha256[:12]


def scan(path, old, out, log=print):
    t = time.time()
    im = Image(path)
    ref = Image(old) if old else None
    log(f"Scanning {version_of(Path(path), im)}")
    rows = []
    matched = None
    if ref:
        matched = match(ref, im, Path(out) / "cache", log=lambda s: log("  matching, " + s))
    rows += gameplay.game_mode(im, ref, matched) + blocks.rows(im)
    for name, fn in (("components", catalog.components), ("functions", catalog.functions), ("packets", catalog.packets), ("systems", catalog.systems), ("world settings", saved.rows)):
        r = fn(im)
        rows += r
        log(f"  {name}: {sum(x['status'] == 'verified' for x in r)} verified of {len(r)}")
    rows += chat.rows(im, rows)
    if ref:
        rows += carry(ref, matched, rows)
    sigs = im.signatures([r["rva"] for r in rows if r.get("rva")])
    for r in rows:
        if r.get("rva") in sigs:
            r["signature"] = fmt(sigs[r["rva"]])
    meta = {"version": version_of(Path(path), im), "sha256": im.sha256, "seconds": round(time.time() - t), "from": version_of(Path(old), ref) if ref else None}
    folder = Path(out) / meta["version"]
    if (folder / "atlas.json").exists():
        old_scan = json.loads((folder / "atlas.json").read_text("utf-8"))
        if old_scan["meta"]["sha256"] == im.sha256:
            have = {r["name"] for r in rows}
            rows += [r for r in old_scan["entries"] if is_live(r) and r["name"] not in have]
    output.write(folder, meta, rows)
    c = Counter(r["status"] for r in rows)
    log(f"{c['verified']} verified, {c['likely']} likely, {c['not found']} not found, {len(sigs)} signatures in {meta['seconds']} s")
    log(f"Saved to {folder}")
    return rows


def carry(ref, matched, rows):
    """Functions that only the older build names."""
    have = {r["name"] for r in rows}
    named = [r for r in catalog.functions(ref) if r["status"] == "verified" and r["rva"] in matched and r["name"] not in have]
    once = Counter(r["name"] for r in named)
    out = []
    for r in named:
        m = matched[r["rva"]]
        good = solid(m) and once[r["name"]] == 1
        out.append({"name": r["name"], "kind": "function", "prototype": r["prototype"], "rva": m["rva"], "score": m["score"],
                    "status": "verified" if good else "likely", "proof": f"matched from an older build ({m['evidence']})"})
    return out


LIVE = ("global", "field", "constant")  # kinds that only the running game can give


def is_live(r):
    return r["kind"] in LIVE or r.get("live", False)


def live(out, log=print):
    from . import fields, values
    from .live import check, running
    game, im, atlas = running([json.loads(p.read_text("utf-8")) for p in Path(out).glob("*/atlas.json")])
    log(f"Minecraft {atlas['meta']['version']}")
    check(game, im, atlas, log)
    keep(atlas, fields.find(im, game, atlas["entries"], log) + values.find(im, game, atlas["entries"], log), out, log)


def keep(atlas, new, out, log=print):
    """Add live results to a scan. What exists depends on what is open in the game, so earlier results stay."""
    key = lambda r: (r["kind"], r["name"], r.get("offset", ""))
    rows = {key(r): r for r in atlas["entries"] if is_live(r)}
    for r in new:
        k = key(r)
        if k not in rows or r["status"] == "verified" or rows[k]["status"] != "verified":
            rows[k] = r
    for kind in LIVE:
        c = Counter(r["status"] for r in rows.values() if r["kind"] == kind)
        log(f"  {kind}s: {c['verified']} verified, {c['likely']} likely")
    output.write(Path(out) / atlas["meta"]["version"], atlas["meta"], [r for r in atlas["entries"] if not is_live(r)] + [rows[k] for k in sorted(rows)])


def load(name, out):
    p = Path(name)
    for c in (p, p / "atlas.json", Path(out) / name / "atlas.json"):
        if c.is_file():
            return json.loads(c.read_text("utf-8"))
    sys.exit(f"No scan found for {name}. Run: python -m atlas scan <exe>")


def newest(a):
    if a.version:
        return a.version
    found = [p.parent.name for p in Path(a.out).glob("*/atlas.json")]
    if not found:
        sys.exit("Nothing scanned yet. Run: python -m atlas scan")
    return max(found, key=lambda v: [int(x) for x in re.findall(r"\d+", v)] if "." in v else [])


def main():
    ap = argparse.ArgumentParser(prog="atlas", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=OUT, help="results folder (default: out)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("exe", nargs="?", default=INSTALLED)
    s.add_argument("--from", dest="old", help="an older Minecraft.Windows.exe to carry names from")
    g = sub.add_parser("grade")
    g.add_argument("exe")
    g.add_argument("--from", dest="old", required=True)
    f = sub.add_parser("find")
    f.add_argument("text")
    f.add_argument("--version")
    d = sub.add_parser("diff")
    d.add_argument("old")
    d.add_argument("new")
    sub.add_parser("live")
    sub.add_parser("world")
    e = sub.add_parser("record")
    e.add_argument("--weather", action="store_true", help="record rain and thunder instead of the player")
    e.add_argument("--seconds", type=float, default=600)
    e.add_argument("--file", help="use a finished recording instead of making a new one")
    e.add_argument("--version")
    a = ap.parse_args()
    if a.cmd == "scan":
        if not Path(a.exe).is_file():
            sys.exit(f"{a.exe} was not found. Pass the path to Minecraft.Windows.exe.")
        scan(a.exe, a.old, a.out)
    elif a.cmd == "record":
        from . import weather
        from .record import prove, record
        rain = a.weather or a.file and Path(a.file).name.startswith("weather")
        if rain:
            prove, record = weather.prove, weather.watch
        if a.file:
            file, atlas = a.file, load(newest(a), a.out)
        else:
            from .live import running
            game, im, atlas = running([json.loads(p.read_text("utf-8")) for p in Path(a.out).glob("*/atlas.json")])
            file = record(game, im, atlas, a.out, a.seconds)
        new = prove(file)
        for r in new:
            print(f"{r['status']:<9} {r['name']} {r['offset']}  {r['proof']}")
        keep(atlas, [r for r in new if r["status"] == "verified"], a.out)
    elif a.cmd == "world":
        from .info import show
        from .live import running
        game, im, atlas = running([json.loads(p.read_text("utf-8")) for p in Path(a.out).glob("*/atlas.json")])
        show(game, im, atlas)
    elif a.cmd == "grade":
        r = grade(Image(a.old), Image(a.exe), Path(a.out) / "cache")
        for title, l in (("all matches", r), ("matches good enough for verified", [x for x in r if solid(x[0])])):
            print(f"{title}: {sum(ok for _, ok in l)} of {len(l)} right ({sum(ok for _, ok in l) / max(len(l), 1):.1%})")
    elif a.cmd == "live":
        live(a.out)
    elif a.cmd == "find":
        data = load(newest(a), a.out)
        print(f"Minecraft {data['meta']['version']}")
        hits = [r for r in data["entries"] if a.text.lower() in r["name"].lower()]
        for r in hits[:60]:
            where = " ".join(f"{k}={r[k]}" for k in ("rva", "offset", "id", "size", "table", "slot") if k in r)
            print(f"{r['status']:<9} {r['kind']:<9} {r['name']}  {where}")
        print(f"{len(hits)} results")
    else:
        print(output.diff(load(a.old, a.out), load(a.new, a.out)))


if __name__ == "__main__":
    main()
