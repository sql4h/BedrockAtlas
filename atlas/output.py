"""Write results for people and for code: atlas.json, offsets.hpp and REPORT.md."""
import json
import re
from collections import Counter

from .image import fmt

KINDS = ["gameplay", "global", "field", "constant", "component", "function", "packet", "system"]


def hexed(row):
    skip = {"size", "slots", "slot", "uses", "score", "status", "name", "kind", "prototype", "proof", "signature", "sizes_seen", "from"}
    out = {}
    for k, v in row.items():
        if v is None:
            continue
        if k == "id" and row["kind"] == "packet":
            out[k] = v
        elif isinstance(v, int) and k not in skip:
            out[k] = f"0x{v:X}"
        elif isinstance(v, list) and k in ("functions", "candidates"):
            out[k] = [x if isinstance(x, str) else f"0x{x:X}" for x in v]
        else:
            out[k] = v
    return out


def ident(name):
    s = re.sub(r"\W+", "_", name.replace("~", "dtor_")).strip("_")
    return "_" + s if s[:1].isdigit() else s


def write(folder, meta, rows):
    folder.mkdir(parents=True, exist_ok=True)
    rows = [hexed(r) for r in rows]
    (folder / "atlas.json").write_text(json.dumps({"meta": meta, "entries": rows}, indent=1), encoding="utf-8")
    (folder / "offsets.hpp").write_text(header(meta, rows), encoding="utf-8")
    (folder / "REPORT.md").write_text(report(meta, rows), encoding="utf-8")


def header(meta, rows):
    """Verified entries only. Anything less is listed in atlas.json and REPORT.md."""
    o = [f"// BedrockAtlas, Minecraft {meta['version']}", f"// sha256 {meta['sha256']}",
         "// Verified entries only. Addresses are relative to the module base.", "#pragma once", "#include <cstddef>", "#include <cstdint>", "",
         "namespace atlas {", ""]
    # Some template names run to thousands of characters, which compilers refuse. They stay in atlas.json.
    good = [r for r in rows if r["status"] == "verified" and len(r["name"]) <= 200]
    o += ["struct Component { std::uint32_t id; std::size_t size; };", "", "namespace component {"]
    seen = set()
    for r in good:
        if r["kind"] == "component" and (n := ident(r["name"])) not in seen:
            seen.add(n)
            o.append(f"inline constexpr Component {n}{{{r['id']}, 0x{r['size']:X}}};")
    o += ["}", "", "namespace packet {"]
    o += [f"inline constexpr std::uint32_t {ident(r['name'])} = {r['id']};" for r in good if r["kind"] == "packet"]
    o += ["}", ""]
    for kind, space in (("gameplay", "fn"), ("function", "fn")):
        names = Counter(ident(r["name"]) for r in good if r["kind"] == kind)
        o.append(f"namespace {space} {{")
        for r in good:
            n = ident(r["name"])
            if r["kind"] == kind and names[n] == 1 and n not in seen:
                seen.add(n)
                o.append(f"inline constexpr std::uintptr_t {n} = {r['rva']};")
        o += ["}", ""]
    o += ["// Fixed addresses in the module that point at a live object.", "namespace global {"]
    o += [f"inline constexpr std::uintptr_t {ident(r['name'])} = {r['rva']};" for r in good if r["kind"] == "global"]
    o += ["}", "", "// Patterns for an instruction that loads the global. Its address is at + 7 + the int32 at + 3.", "namespace global_sig {"]
    o += [f'inline constexpr const char* {ident(r["name"])} = "{r["signature"]}";' for r in good if r["kind"] == "global" and r.get("signature")]
    o += ["}", "", "// Sizes and IDs that are not offsets.", "namespace constant {"]
    o += [f"inline constexpr std::size_t {ident(r['name'])} = {r['offset']};" for r in good if r["kind"] == "constant"]
    o += ["}", "", "// Offsets inside objects and components, measured from the start.", "namespace field {"]
    pairs = Counter(ident(r["name"]) for r in good if r["kind"] == "field")
    for r in good:
        if r["kind"] == "field":
            n = ident(r["name"])
            o.append(f"inline constexpr std::size_t {n}{'_' + r['offset'] if pairs[n] > 1 else ''} = {r['offset']};")
    o += ["}", ""]
    o.append("namespace sig {")
    done = set()
    for r in good:
        n = ident(r["name"])
        if r.get("signature") and n not in done and n in seen:
            done.add(n)
            o.append(f'inline constexpr const char* {n} = "{r["signature"]}";')
    o += ["}", "", "}  // namespace atlas", ""]
    return "\n".join(o)


def report(meta, rows):
    o = [f"# Minecraft {meta['version']}", "", f"SHA-256 `{meta['sha256']}`, scanned in {meta['seconds']} s.", "",
         "| Kind | Verified | Likely | Not found |", "|---|---|---|---|"]
    for k in KINDS:
        c = Counter(r["status"] for r in rows if r["kind"] == k)
        o.append(f"| {k} | {c['verified']} | {c['likely']} | {c['not found']} |")
    o += ["", "**Verified** means the tool's checks for that kind agreed. **Likely** means one is missing: test it before you rely on it.", "",
          "## Breaking, placing, attacking and blocks", "", "| Function | RVA | Slot | Status | Proof |", "|---|---|---|---|---|"]
    o += [f"| `{r['name']}` | `{r['rva']}` | {r['slot']} | {r['status']} | {r['proof']} |" for r in rows if r["kind"] == "gameplay"] or ["| none found | | | | |"]
    live = [r for r in rows if r["kind"] in ("global", "constant", "field")]
    if not live:
        o += ["", "Join a world and run `python -m atlas live` to add global pointers and fields."]
    else:
        o += ["", "## Global pointers", "", "| Points at | RVA | Proof |", "|---|---|---|"]
        o += [f"| `{r['name']}` | `{r['rva']}` | {r['proof']} |" for r in live if r["kind"] == "global"]
        for title, test in (("Values", lambda r: "->" not in r["name"]), ("Pointers between objects", lambda r: "->" in r["name"] and r["status"] == "verified")):
            o += ["", f"## {title}", "", "| Object | Offset | Field | Status | Proof |", "|---|---|---|---|---|"]
            o += [f"| `{r['owner']}` | `{r['offset']}` | `{r['target']}` | {r['status']} | {r['proof']} |" for r in live if r["kind"] != "global" and test(r)]
    move = re.compile(r"Move|Rotation|StateVector|Ground|AABB|Jump|Sneak|Sprint|Swim|Fall|Speed|Velocity|Glid|Climb|Step")
    o += ["", "## Movement components", "", "| Component | ID | Size | Status |", "|---|---|---|---|"]
    o += [f"| `{r['name']}` | `{r['id']}` | {'0x%X' % r['size'] if r.get('size') is not None else ''} | {r['status']} |"
          for r in rows if r["kind"] == "component" and r["status"] == "verified" and "::" not in r["name"] and move.search(r["name"])]
    return "\n".join(o) + "\n"


def diff(a, b):
    """Markdown list of what changed between two atlas.json files."""
    key = lambda r: (r["kind"], r["name"], r.get("prototype", ""))
    x, y = ({key(r): r for r in d["entries"]} for d in (a, b))
    o = [f"# {a['meta']['version']} to {b['meta']['version']}", ""]
    for kind in KINDS:
        add = sorted(k[1] for k in y.keys() - x.keys() if k[0] == kind)
        gone = sorted(k[1] for k in x.keys() - y.keys() if k[0] == kind)
        field = {"component": "size", "packet": "id", "gameplay": "slot", "field": "offset", "constant": "offset"}.get(kind)
        moved = [f"`{k[1]}` {field} {x[k].get(field)} -> {y[k].get(field)}" for k in sorted(x.keys() & y.keys())
                 if k[0] == kind and field and None not in (x[k].get(field), y[k].get(field)) and x[k].get(field) != y[k].get(field)]
        o += [f"## {kind}: {len(add)} added, {len(gone)} removed, {len(moved)} changed", ""]
        for title, l in (("Changed", moved), ("Added", [f"`{n}`" for n in add]), ("Removed", [f"`{n}`" for n in gone])):
            if l:
                o += [f"**{title}**", ""] + [f"- {n}" for n in l] + [""]
    return "\n".join(o)
