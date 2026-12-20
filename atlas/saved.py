"""World settings from the code that loads a world: it looks each one up by name and stores it in LevelData.

Only the exe is read. Every name is checked against the length the code passes next to it, so a stray text cannot count.
"""
from collections import Counter, defaultdict

from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_OP_REG

KEYS = ("rainLevel", "lightningLevel", "RandomSeed", "LevelName", "commandsEnabled", "bonusChestEnabled", "SpawnX", "ForceGameType")
VOLATILE = {"rax", "rcx", "rdx", "r8", "r9", "r10", "r11"}


def loader(im):
    """The function that uses the most of those names, None when no function uses nearly all of them."""
    users = defaultdict(set)
    for k in KEYS:
        at = im.d.find(b"\0" + k.encode() + b"\0", im.rrp, im.rrp + im.rrs)
        while at >= 0:
            for p in im.lea_to(im.rva0 + at + 1 - im.rrp):
                users[im.root(p)].add(k)
            at = im.d.find(b"\0" + k.encode() + b"\0", at + 1, im.rrp + im.rrs)
    best = max(users, key=lambda f: len(users[f]), default=None)
    return best if best is not None and len(users[best]) >= len(KEYS) - 2 else None


def whole(reg):
    """The full register that a smaller one is part of: bl and ebx are rbx, r8d is r8."""
    if reg[0] == "r" and reg[1].isdigit():
        return reg.rstrip("dwb")
    if reg.startswith("xmm"):
        return reg
    core = reg[1:] if reg[0] in "re" and len(reg) == 3 else reg
    core = core[0] + {"l": "x", "h": "x"}[core[1]] if len(core) == 2 and core[0] in "abcd" and core[1] in "lh" else core[:2]
    return "r" + core


def stores(im, f):
    """[(setting, offset, size)] in the order the code handles them.

    Clang builds: the loading code, where the name comes first and the store into LevelData follows.
    MSVC builds: the saving code, where the value is read from LevelData, then comes the name, then that same value is
    passed on as the third argument.
    An 8-byte store only counts right after an 8-byte value was read. Otherwise it is part of a text or a list.
    """
    this, text, name, out, wide = {"rcx"}, None, None, [], -99
    number, value, waiting = {}, None, None  # number: registers that hold a known constant
    for k, i in enumerate(im.ins(f, im.size(f))):
        ops = i.operands
        if i.mnemonic == "call":
            this -= VOLATILE
            continue
        if not ops:
            continue
        inside = lambda o: o.type == X86_OP_MEM and o.mem.base and i.reg_name(o.mem.base) in this and not o.mem.index and o.mem.disp > 0
        moves = i.mnemonic.startswith("mov")
        if i.mnemonic == "lea" and ops[1].mem.base and i.reg_name(ops[1].mem.base) == "rip":
            text = im.read(i.address + i.size + ops[1].mem.disp, 80).split(b"\0")[0]
            if i.reg_name(ops[0].reg) == "rdx" and number.get("r8") == len(text):
                waiting, text, value = value and text.isalnum() and (text.decode(), *value), None, None
        if moves and ops[0].type == X86_OP_MEM and ops[1].type == X86_OP_IMM and text and ops[1].imm == len(text) and text.isalnum():
            name, text = text.decode(), None
        if i.mnemonic == "mov" and ops[1].type == X86_OP_MEM and ops[1].size == 8 and ops[1].mem.disp == 8:
            wide = k
        if moves and name and inside(ops[0]):
            size = ops[0].size
            out.append((name, ops[0].mem.disp, 0 if size > 8 or size == 8 and k - wide >= 5 else size))
        if moves and ops[0].type == X86_OP_REG and inside(ops[1]):
            value = ops[1].mem.disp, ops[1].size, whole(i.reg_name(ops[0].reg))
        elif moves and waiting and all(o.type == X86_OP_REG for o in ops) and i.reg_name(ops[0].reg) in ("r8", "r8d", "xmm2"):
            if whole(i.reg_name(ops[1].reg)) == waiting[3]:
                out.append(waiting[:3])
            waiting = None
        elif i.mnemonic == "lea" and i.reg_name(ops[0].reg) == "r8":
            waiting = None  # a text is passed on
        if ops[0].type == X86_OP_REG and i.mnemonic not in ("cmp", "test", "push"):
            dst = i.reg_name(ops[0].reg)
            if i.mnemonic == "mov" and ops[1].type == X86_OP_REG and i.reg_name(ops[1].reg) in this:
                this.add(dst)
            else:
                this.discard(dst)
            known = None
            if i.mnemonic == "mov":
                known = ops[1].imm if ops[1].type == X86_OP_IMM else number.get(whole(i.reg_name(ops[1].reg))) if ops[1].type == X86_OP_REG else None
            elif i.mnemonic == "xor" and len(ops) == 2 and ops[1].type == X86_OP_REG and ops[0].reg == ops[1].reg:
                known = 0
            elif i.mnemonic == "lea" and ops[1].mem.base and not ops[1].mem.index:
                base = number.get(whole(i.reg_name(ops[1].mem.base)))
                known = None if base is None else base + ops[1].mem.disp
            number[whole(dst)] = known
    return out


def settings(im):
    """{setting: (offset, size)} where the code leaves only one possible place for it."""
    f = loader(im)
    places, mixed = defaultdict(set), set()
    for n, o, s in stores(im, f) if f is not None else []:
        places[n].add((o, s))
        if not s:
            mixed.add(n)  # a text, a list or a whole struct, not one value
    places = {n: p for n, p in places.items() if n not in mixed}
    out = {}
    while True:
        taken = {p for p in out.values()}
        # A block can also reset settings that come later, so places that belong to another setting are crossed off.
        new = {n: next(iter(p - taken)) for n, p in places.items() if n not in out and len(p - taken) == 1}
        twice = Counter(new.values())
        new = {n: p for n, p in new.items() if twice[p] == 1}
        if not new:
            return out
        out.update(new)


def rows(im):
    found = settings(im)
    return [{"name": f"LevelData.{n[0].lower() + n[1:]}", "kind": "field", "owner": "LevelData", "offset": f"0x{o:X}", "target": n, "size": s,
             "status": "verified", "proof": f"the code that loads {n} and stores it here, {s} byte{'s' * (s > 1)}"}
            for n, (o, s) in sorted(found.items(), key=lambda x: x[1])]


if __name__ == "__main__":
    import sys
    from .image import Image
    im = Image(sys.argv[1])
    f = loader(im)
    print("loader", f and hex(f))
    got, all_ = settings(im), defaultdict(set)
    for n, o, s in stores(im, f) if f else []: all_[n].add(f"{o:X}:{s}")
    print(len(got), {n: f"{o:X}:{s}" for n, (o, s) in got.items()})
    print("open", {n: v for n, v in all_.items() if n not in got})
