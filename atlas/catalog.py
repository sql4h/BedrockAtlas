"""Everything that can be found without hand-written rules: components, named functions, packets, class tables."""
import re
import struct
from collections import Counter, defaultdict

import numpy as np
from capstone.x86 import X86_REG_RIP

from .image import fnv

TYPE = re.compile(r"pretty_function\(\) \[Type = (.+)\]$|(?:pretty_function|stripped_type_name)<(.+)>\(void\)")
PREFIX = re.compile(r"^(struct|class|enum|union) ")
FUNC = re.compile(r"__cdecl ((?:[\w~<>,: ]|\(anonymous namespace\))+::(?:~?\w+|operator\S+))\(")


def types(im):
    """{bare name: (name used for the hash, rva of the string)}"""
    out = {}
    for s, a in im.strings.items():
        m = TYPE.search(s)
        if m:
            full = m.group(1) or m.group(2)
            out.setdefault(PREFIX.sub("", full), (full, a))
    return out


def element_size(im, fn):
    """Size computed by an EnTT storage's get_at(this, pos), 0 for a tag, None if fn is not a get_at.

    Runs the function's arithmetic on pos twice and measures the distance between two elements.
    """
    code = list(im.ins(fn, 96))
    text = [f"{i.mnemonic} {i.op_str}" for i in code[:24]]
    if text[:2] == ["xor eax, eax", "ret "]:
        return 0
    if not any("[rcx + 0x50]" in t for t in text):
        return None

    def run(pos):
        reg = {"rcx": ("this",), "rdx": pos}
        wide = {}
        for r in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp"):
            wide["e" + r] = "r" + r
        for k in range(8, 16):
            wide[f"r{k}d"] = f"r{k}"

        def val(i, op):
            if op.type == 1:
                n = i.reg_name(op.reg)
                v = reg.get(wide.get(n, n))
                return v & 0xFFFFFFFF if n in wide and isinstance(v, int) else v
            if op.type == 2:
                return op.imm
            m = op.mem
            b = reg.get(i.reg_name(m.base)) if m.base else 0
            x = reg.get(i.reg_name(m.index)) if m.index else 0
            if b == ("this",):
                return ("pages",) if m.disp == 0x50 else None
            if b == ("pages",) or x == ("pages",):
                return 0
            return None

        def ea(i, m):
            b = reg.get(i.reg_name(m.base)) if m.base else 0
            x = reg.get(i.reg_name(m.index)) if m.index else 0
            return b + x * m.scale + m.disp if isinstance(b, int) and isinstance(x, int) else None

        for i in code[:24]:
            if i.mnemonic == "ret":
                return reg.get("rax")
            if i.mnemonic.startswith(("nop", "int")):
                continue
            o = i.operands
            if not o or o[0].type != 1:
                return None
            n = i.reg_name(o[0].reg)
            d = wide.get(n, n)
            a = val(i, o[0])
            if i.mnemonic in ("mov", "movabs"):
                r = val(i, o[1])
            elif i.mnemonic == "lea":
                r = ea(i, o[1].mem)
            elif i.mnemonic == "imul" and len(o) == 3:
                b = val(i, o[1])
                r = b * o[2].imm if isinstance(b, int) else None
            else:
                b = val(i, o[1]) if len(o) > 1 else 1
                if not isinstance(a, int) or not isinstance(b, int):
                    return None
                f = {"add": a + b, "sub": a - b, "and": a & b, "or": a | b, "imul": a * b, "xor": a ^ b,
                     "shl": a << (b & 63), "shr": a >> (b & 63), "neg": -a, "inc": a + 1, "dec": a - 1}
                if i.mnemonic not in f:
                    return None
                r = f[i.mnemonic]
            reg[d] = r
        return None

    a, b, c = run(0), run(1), run(127)
    if None in (a, b, c) or not all(isinstance(v, int) for v in (a, b, c)) or b - a <= 0 or c - a != 127 * (b - a):
        return None
    return b - a


def storages(im):
    """{class table: element size} for every class table whose first entry looks like an EnTT get_at."""
    sizes, out = {}, {}
    tgt = im.leas[1]
    for t in sorted({int(t) for t in tgt[(tgt >= im.rva0) & (tgt < im.rva0 + im.rrs)] if not t & 7}):
        fn = im.ptr(t)
        if im.is_code(fn):
            if fn not in sizes:
                sizes[fn] = element_size(im, fn)
            if sizes[fn] is not None and len(im.table(t, 10)) == 10:
                out[t] = sizes[fn]
    return out


def components(im):
    """Every ECS component: id, element size, storage class table and the function that creates the storage.

    verified   the size came from the storage's own code, and code using that storage also contains the id
    likely     the name and id are in the code, but the size is missing or disagrees
    not found  the name exists but nothing uses the id
    """
    names = {n: v for n, v in types(im).items() if re.search(r"(Component|Flag)(<.+>)?$", n)}
    texts = {a: s for s, a in im.strings.items()}
    ids = {n: fnv(full) for n, (full, _) in names.items()}
    found = im.constants(ids.values())
    uses = {i: {im.root(p) for p in ps} for i, ps in found.items()}

    # functions that load a component's name
    namers = defaultdict(set)
    for n, (full, a) in names.items():
        for p in im.lea_to(a + texts[a].index(full)):
            namers[im.root(p)].add(n)
    single = {f: next(iter(v)) for f, v in namers.items() if len(v) == 1}

    tables = storages(im)
    makers = defaultdict(set)
    for t in tables:
        for p in im.lea_to(t):
            makers[im.root(p)].add(t)
    makers.pop(None, None)

    links = defaultdict(list)
    cp, ct = im.calls
    calls_by_func = defaultdict(set)
    for f, n in single.items():
        for p in im.calls_to(f):
            r = im.root(p)
            if r in makers:
                calls_by_func[r].add(n)
    by_id = defaultdict(set)
    for n, i in ids.items():
        for r in uses[i]:
            if r in makers:
                by_id[r].add(n)
    for r, ts in makers.items():
        who = calls_by_func.get(r) or ({single[r]} if r in single else None) or by_id.get(r)
        if who and len(who) == 1 and len({tables[t] for t in ts}) == 1:
            n = next(iter(who))
            near = uses[ids[n]]
            proof = r in near or any(im.root(p) in near for p in im.calls_to(r)[:400])
            links[n].append((tables[min(ts)], min(ts), r, proof))

    out = []
    for n, i in sorted(ids.items()):
        l = links[n]
        votes = Counter(x[0] for x in l)
        proved = [x for x in l if x[3]]
        row = {"name": n, "kind": "component", "id": i, "uses": len(found[i]), "size": None, "storage_table": None, "storage_create": None}
        if len(votes) == 1:
            best = (proved or l)[0]
            row.update(size=best[0], storage_table=best[1], storage_create=best[2])
        row["status"] = "not found" if not found[i] else "verified" if len(votes) == 1 and proved else "likely"
        if len(votes) > 1:
            row["sizes_seen"] = dict(votes)
        out.append(row)
    return out


def functions(im):
    """Functions that carry their own name in a debug record (a std::source_location or a plain name string)."""
    named = defaultdict(list)
    for s, a in im.strings.items():
        if "(lambda" in s or "<lambda" in s or "entt::internal" in s:
            continue
        m = FUNC.search(s)
        if m:
            named[m.group(1)].append((s, a))
    layout, rows = Counter(), []
    for n, l in named.items():
        for s, a in l:
            direct = {im.root(p) for p in im.lea_to(a)}
            via = {}
            for q in im.pointers_to(a):
                for back in (0, 8, 16, 24):
                    f = {im.root(p) for p in im.lea_to(q - back)}
                    if f:
                        via.setdefault(back, set()).update(f)
            for b in via:
                layout[b] += 1
            rows.append((n, s, direct, via))
    back = max((b for b in layout if b), key=lambda b: layout[b], default=8)
    holders = Counter()
    for n, s, direct, via in rows:
        for f in direct | via.get(back, set()):
            holders[f] += 1
    out = []
    for n, s, direct, via in rows:
        f = (direct | via.get(back, set())) - {None}
        if not f:
            continue
        row = {"name": n, "kind": "function", "prototype": s, "rva": None}
        if len(f) == 1:
            r = next(iter(f))
            row["rva"] = r
            # A name alone in its function is that function. Several names in one means code was inlined together.
            # A virtual function has to be in a class table. If it is not, its code was inlined into this one.
            reached = im.pointers_to(r) if s.startswith("virtual ") else im.calls_to(r) or im.pointers_to(r) or im.lea_to(r)
            row["status"] = "verified" if holders[r] == 1 and reached else "likely"
        else:
            row.update(status="likely", candidates=sorted(f)[:8])
        out.append(row)
    return sorted(out, key=lambda r: r["name"])


def built_string(im, fn):
    """Text that a small function writes into the std::string at rdx (or rcx), or returns a pointer to."""
    buf, reg, best = {}, {}, None
    for i in im.ins(fn, 0xA0):
        o = i.operands
        if i.mnemonic == "ret":
            break
        if i.mnemonic == "lea" and o[1].mem.base == X86_REG_RIP:
            best = im.string_at(i.address + i.size + o[1].mem.disp) or best
        elif len(o) == 2 and o[0].type == 1 and i.mnemonic.startswith("mov"):
            n = i.reg_name(o[0].reg)
            if o[1].type == 2:
                reg[n] = (o[1].imm & (1 << 64) - 1).to_bytes(8, "little")[:o[0].size]
            elif o[1].type == 3 and o[1].mem.base == X86_REG_RIP:
                reg[n] = im.read(i.address + i.size + o[1].mem.disp, o[1].size)
            else:
                reg.pop(n, None)
        elif len(o) == 2 and o[0].type == 3 and i.mnemonic.startswith("mov"):
            if o[1].type == 2:
                b = (o[1].imm & (1 << 64) - 1).to_bytes(8, "little")[:o[0].size]
            else:
                n = i.reg_name(o[1].reg)
                b = reg.get(n) or reg.get({"eax": "rax", "ecx": "rcx", "ax": "rax", "al": "rax"}.get(n, n), b"")[:o[0].size]
            for k, v in enumerate(b or b""):
                buf[(o[0].mem.base, o[0].mem.disp + k)] = v
    for base in {b for b, _ in buf}:
        t = bytearray()
        while (base, len(t)) in buf and 32 <= buf[(base, len(t))] < 127:
            t.append(buf[(base, len(t))])
        if len(t) >= 4:
            return t.decode()
    return best


def packets(im):
    """Every network packet class: id, class table and slot count. The id and the name come from two separate functions."""
    seed = []
    for s, a in im.strings.items():
        if re.fullmatch(r"\w+Packet", s):
            for p in im.lea_to(a):
                f = im.root(p) or next((b for b in range(p, p - 48, -1) if im.pointers_to(b)), p)
                seed += [(q - 8 * k, k) for q in im.pointers_to(f) for k in range(1, 5) if im.lea_to(q - 8 * k)]

    def pid(t):
        g = im.ptr(t + 8)
        b = im.read(g, 6) if im.is_code(g) else b""
        return struct.unpack_from("<I", b, 1)[0] if len(b) == 6 and b[0] == 0xB8 and b[5] == 0xC3 else None

    seed = [(t, k) for t, k in seed if pid(t) is not None and pid(t) < 2000]
    if not seed:
        return []
    slot = Counter(k for _, k in seed).most_common(1)[0][0]
    rows = [im.table(t, 12) for t, _ in seed]
    shape = [(k, c[0]) for k in range(3, 12) if (c := Counter(r[k] for r in rows if len(r) > k).most_common(1)) and (c := c[0])[1] > 0.5 * len(rows)]
    tables = {t for t, k in seed if k == slot}
    for k, f in shape[:1]:
        tables |= {q - 8 * k for q in im.pointers_to(f) if im.lea_to(q - 8 * k)}
    found = defaultdict(set)
    for t in tables:
        i = pid(t)
        if i is not None and i < 2000:
            n = built_string(im, im.ptr(t + 8 * slot))
            if n and n.endswith("Packet"):
                found[n].add((i, t))
    ids = Counter(i for v in found.values() for i in {x[0] for x in v})
    return [{"name": n, "kind": "packet", "id": min(v)[0], "table": min(v)[1], "slots": len(im.table(min(v)[1], 64)),
             "status": "verified" if len({x[0] for x in v}) == 1 and ids[min(v)[0]] == 1 else "likely"} for n, v in sorted(found.items())]


def systems(im):
    """ECS systems: the class table set just before the system's name is registered."""
    out = []
    pos = np.sort(im.leas[0])
    order = np.argsort(im.leas[0])
    tgt = im.leas[1][order]
    for s, a in sorted(im.strings.items()):
        if not re.fullmatch(r"[A-Z]\w+System", s):
            continue
        cand = set()
        for p in im.lea_to(a):
            i = int(np.searchsorted(pos, p))
            for j in range(i - 1, max(i - 4, -1), -1):
                t = int(tgt[j])
                if p - pos[j] < 0x60 and im.rva0 <= t < im.rva0 + im.rrs and len(im.table(t, 3)) >= 2:
                    cand.add(t)
                    break
        if cand:
            t = min(cand)
            row = {"name": s, "kind": "system", "table": t, "functions": im.table(t, 12), "status": "verified" if len(cand) == 1 else "likely"}
            # A table that belongs to one system only is proof. Shared tables are templates.
            out.append(row)
    shared = Counter(r["table"] for r in out)
    for r in out:
        if shared[r["table"]] > 1:
            r["status"] = "likely"
    return out
