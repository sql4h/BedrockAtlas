"""Struct fields that point at other known classes, found in the running game and checked against the code.

A field needs two independent proofs to be verified:
  live  an object of the class holds a pointer at that offset, and it leads to an object of another known class
  code  one of the class's own virtual functions uses that offset from `this`
Read only, like everything in live.py.
"""
from collections import Counter, defaultdict

import numpy as np
from capstone.x86 import X86_OP_MEM, X86_OP_REG, X86_REG_RCX

SPAN = 0x2000  # bytes looked at in each object
OBJECTS = 24  # objects looked at for each class table
VOLATILE = {"rax", "rcx", "rdx", "r8", "r9", "r10", "r11"}


def class_tables(im, rows):
    """{table: class name}. The name means that class or a subclass of it.

    A table that shares most of its slots with a named one gets the same name, but only for classes already seen as
    the base of two or more tables. Otherwise the table could just as well belong to a sibling class.
    """
    _, start, slot, fn = im.tables
    where = defaultdict(list)
    for s, k, f in zip(start.tolist(), slot.tolist(), fn.tolist()):
        where[f].append(s)
    named = defaultdict(set)
    for r in rows:
        n = r["name"]
        if r["kind"] in ("function", "gameplay") and r["status"] == "verified" and r.get("rva") and "::" in n and "<" not in n and "(" not in n:
            for s in where[int(r["rva"], 16)]:
                named[n.rsplit("::", 1)[0]].add(s)
    out = {}
    # A subclass table also holds functions of its base class, so the class with the fewest tables is the closest fit.
    for n in sorted(named, key=lambda n: (-len(named[n]), n)):
        for s in named[n]:
            out[s] = n
    size = Counter(start.tolist())
    for s in list(out):
        if size[s] < 20 or len(named[out[s]]) < 2:
            continue
        mine = im.table(s)[: size[s]]
        near = Counter(t for k, f in enumerate(mine) if len(where[f]) < 60 for t in where[f])
        for t, c in near.items():
            if t not in out and size[t] >= size[s] * 0.9:
                other = im.table(t)[: size[t]]
                if sum(x == y for x, y in zip(mine, other)) >= size[s] * 0.5:
                    out[t] = out[s]
    return out


def this_offsets(im, f, limit=6000):
    """Offsets a member function uses as an 8-byte value from `this`, following simple register copies."""
    this, out = {"rcx"}, set()
    for i in im.ins(f, min(im.size(f), limit)):
        ops = i.operands
        for o in ops:
            if o.type == X86_OP_MEM and o.size == 8 and not o.mem.index and o.mem.base and i.reg_name(o.mem.base) in this and o.mem.disp > 0:
                out.add(o.mem.disp)
        if i.mnemonic == "call":
            this -= VOLATILE
        elif ops and ops[0].type == X86_OP_REG and i.mnemonic not in ("cmp", "test", "push"):
            dst = i.reg_name(ops[0].reg)
            wide = {"e": "r" + dst[1:]}.get(dst[0], dst.rstrip("dwb") if dst[0] == "r" and dst[1].isdigit() else dst)
            if i.mnemonic == "mov" and ops[1].type == X86_OP_REG and i.reg_name(ops[1].reg) in this:
                this.add(dst)
            else:
                this.discard(wide)
        if not this:
            break
    return out


def find(im, game, rows, log=print):
    """Field rows for every known class that has a live object."""
    names = class_tables(im, rows)
    at = {game.base + t: t for t in names}
    live = {p: at[v] for v, l in game.scan(set(at)).items() for p in l}
    where = np.array(sorted(live), dtype=np.uint64)
    log(f"{len(set(names.values()))} classes with a known table, {len({names[t] for t in live.values()})} of them alive right now")
    # A player that points at a ClientInstance is the local one. Servers have Player objects too.
    count, seen, total = Counter(), defaultdict(Counter), Counter()
    order = where.tolist()
    for at_, p in enumerate(order):
        t = live[p]
        # One object can hold several class tables. Offsets are only useful from its start, so skip the inner ones.
        inner = any(p - q < SPAN and names[live[q]] == names[t] and live[q] != t for q in order[max(at_ - 8, 0):at_])
        if inner or total[t] >= OBJECTS:
            continue
        total[t] += 1
        q = np.frombuffer(game.read(p, SPAN), dtype="<u8")
        if not len(q):
            continue
        i = np.clip(np.searchsorted(where, q), 0, len(where) - 1)
        for k in np.nonzero(where[i] == q)[0].tolist():
            if k and int(q[k]) != p:
                seen[t][8 * k, names[live[int(q[k])]]] += 1
    local = {t for t, c in seen.items() if names[t] == "Player" and any(n == "ClientInstance" for _, n in c)}
    code = {}
    best = {}
    for t, c in seen.items():
        owner = "LocalPlayer" if t in local else names[t]
        if t not in code:
            code[t] = Counter(o for f in set(im.table(t)[:600]) for o in this_offsets(im, f))
        for (off, target), n in c.items():
            uses = code[t][off]
            key = owner, off, target
            if key not in best or (uses, n) > best[key][:2]:
                best[key] = (uses, n, total[t], t)
    out = []
    for (owner, off, target), (uses, n, of, t) in sorted(best.items()):
        # With several objects, a real field repeats. A pointer left over in unused memory does not.
        steady = n * 2 >= of
        if not uses and (not steady or of < 2):
            continue
        out.append({"name": f"{owner}->{target}", "kind": "field", "owner": owner, "offset": f"0x{off:X}", "target": target, "table": f"0x{t:X}",
                    "status": "verified" if uses and steady else "likely",
                    "proof": f"seen in {n} of {of} live objects, used from this by {uses} of the class's own functions"})
    return out
