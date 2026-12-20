"""Blocks: BlockSource::getBlock and setBlock, and how to read any loaded block straight from memory. Read only.

  block position -> chunk -> section of 16 blocks -> packed numbers -> palette -> Block -> BlockType -> name

`layout` gets the functions and offsets from the code of getBlock. `find` gets the rest from the running game, reads
blocks with all of it, and compares them with things that are true in any world.
"""
import math
import struct
from collections import Counter

import numpy as np
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_OP_REG

COMMANDS = ("commands.setblock.success", "commands.fill.success")
AIR = "minecraft:air"
MISSING = "minecraft:client_request_placeholder_block"  # what a client has for a section the server has not sent yet


def heap(p):
    return p is not None and 0x10000 < p < 1 << 47 and p % 8 == 0


# the code

def shape(im, f):
    """Offsets used by a function that looks up a block by position, None when it does anything else."""
    short, sections, size, storage, calls, shifts, chunk, last = [], None, None, None, [], Counter(), None, None
    part = {}  # register: which part of the position it holds, 0 x, 4 y, 8 z
    for i in im.ins(f, min(im.size(f), 500)):
        o = i.operands
        if i.mnemonic == "shl" and len(o) == 2 and size:
            shifts["place", part.get(i.reg_name(o[0].reg)), o[1].imm] += 1
        if i.mnemonic in ("mov", "movzx") and len(o) == 2 and o[1].type == X86_OP_MEM and o[1].size < 8 and o[0].type == X86_OP_REG:
            part[i.reg_name(o[0].reg)] = o[1].mem.disp
        if i.mnemonic == "movsx" and o[1].type == X86_OP_MEM and o[1].size == 2:
            short.append(o[1].mem.disp)
        elif i.mnemonic in ("sar", "shl", "and") and o[-1].type == X86_OP_IMM:
            shifts[i.mnemonic, o[-1].imm] += 1
        elif i.mnemonic == "imul" and len(o) == 3 and 0x20 <= o[2].imm <= 0x200:
            size = o[2].imm
        elif i.mnemonic == "mov" and o[1].type == X86_OP_MEM and o[1].size == 8 and o[1].mem.base:
            d = o[1].mem.disp
            if size and not storage and o[1].mem.index:
                storage = d
            elif last is not None and d == last + 8 and not size:
                sections = last
            last = d
        elif i.mnemonic == "call":
            calls.append(last)
            if chunk is None:
                chunk = last
    good = (len(short) >= 2 and abs(short[0] - short[1]) == 2 and sections and storage and len(calls) >= 2 and chunk and chunk % 8 == 0
            and shifts["sar", 4] >= 2 and shifts["and", 15] >= 2 and shifts["place", 0, 8] == 1 and shifts["place", 8, 4] == 1)
    return {"min": short[0], "max": short[1], "sections": sections, "size": size, "storage": storage,
            "getChunk": chunk // 8, "getElement": calls[1] // 8} if good else None


def layout(im):
    """{"table", "getBlock", "getExtraBlock", "setBlock", ...offsets}, {} when the code looks different in this build."""
    _, start, slot, fn = im.tables
    k = (slot >= 1) & (slot <= 8)
    found = {}
    for f in np.unique(fn[k]).tolist():
        b = im.read(f, 320)
        if b.count(b"\x0f\xbf") >= 2 and b.count(b"\xc1\xf8\x04") >= 2 and (s := shape(im, f)):
            found[f] = s
    for t in np.unique(start[k & np.isin(fn, list(found))]).tolist():
        table = im.table(t)
        hits = [n for n, f in enumerate(table[:9]) if f in found]
        # The normal block and the second layer (water inside another block) differ only in which storage they read.
        if len(hits) == 2:
            a, b = (found[table[n]] for n in hits)
            if b["storage"] == a["storage"] + 8 and {**a, "storage": 0} == {**b, "storage": 0}:
                return {**a, "table": t, "getBlock": hits[0], "getExtraBlock": hits[1], "extra": b["storage"], "setBlock": writer(im, table, a)}
    return {}


def writer(im, table, at):
    """The slot that /setblock calls with flags 3 and /fill calls too, if it ends up at the sections of a chunk."""
    common = None
    for text in COMMANDS:
        users, p, used = set(), im.rrp, set()
        while (p := im.d.find(b"\0" + text.encode() + b"\0", p + 1, im.rrp + im.rrs)) >= 0:
            users |= {im.root(x) for x in im.lea_to(im.rva0 + p + 1 - im.rrp)}
        for f in users - {None}:
            recent = []
            for i in im.ins(f, im.size(f)):
                o = i.operands
                if i.mnemonic == "call":
                    if common is not None or ("flags", 3) in recent:  # 3 means tell the neighbours and the players
                        used |= {v for k, v in recent if k == "slot"}
                    recent = []
                elif i.mnemonic == "mov" and o[1].type == X86_OP_IMM and i.reg_name(o[0].reg) == "r9d":
                    recent.append(("flags", o[1].imm))
                elif i.mnemonic == "mov" and o[1].type == X86_OP_MEM and o[1].mem.disp % 8 == 0 and o[1].mem.base and i.reg_name(o[1].mem.base) == "rax":
                    recent.append(("slot", o[1].mem.disp // 8))
        common = used if common is None else common & used
    good = [n for n in common or () if 0 < n < len(table) and reaches(im, table[n], at)]
    return good[0] if len(good) == 1 else None


def reaches(im, f, at, depth=2):
    calls, used, size = set(), set(), False
    for i in im.ins(f, im.size(f)):
        for o in i.operands:
            if o.type == X86_OP_MEM:
                used.add(o.mem.disp)
        size |= i.mnemonic == "imul" and i.operands[-1].type == X86_OP_IMM and i.operands[-1].imm == at["size"]
        if i.mnemonic == "call" and i.operands[0].type == X86_OP_IMM:
            calls.add(i.operands[0].imm)
    return size and {at["sections"], at["storage"]} <= used or depth > 0 and any(im.is_code(c) and reaches(im, c, at, depth - 1) for c in calls)


def rows(im):
    """Function rows for the scan."""
    at = layout(im)
    if not at:
        return []
    table = im.table(at["table"])
    why = {"getBlock": "checks the height limits, gets the chunk from x/16 and z/16, then reads the section storage at x << 8, z << 4, y",
           "getExtraBlock": "the same as getBlock with the second storage, which holds water inside other blocks",
           "getChunk": "getBlock calls this with x/16 and z/16",
           "setBlock": "/setblock and /fill both call this with a position and a block, and it goes on to the sections of the chunk"}
    return [{"name": f"BlockSource::{n}", "kind": "gameplay", "rva": table[at[n]], "table": at["table"], "slot": at[n], "status": "verified", "proof": p}
            for n, p in why.items() if at.get(n)]


# the running game

def constant(im, f):
    """What a function returns when all it does is return a number."""
    i = list(im.ins(f, 16))[:2]
    if len(i) == 2 and i[1].mnemonic == "ret":
        if i[0].mnemonic == "xor":
            return 0
        if i[0].mnemonic == "mov" and i[0].operands[1].type == X86_OP_IMM:
            return i[0].operands[1].imm
    return None


class Blocks:
    """Reads blocks from a BlockSource. `at` holds the offsets, named like the rows of `find`."""

    def __init__(self, game, im, source, at):
        self.game, self.im, self.at = game, im, at
        self.low, self.high = game.u(source + at["BlockSource.minHeight"], "<h"), game.u(source + at["BlockSource.maxHeight"], "<h")
        self.chunks = chunk_map(game, game.u(source + at["BlockSource.chunkSource"]), at["ChunkSource.chunks"])
        self.sections, self.kinds, self.names = {}, {}, {}

    def bits(self, table):
        if table not in self.kinds:
            self.kinds[table] = constant(self.im, self.game.rva(self.game.u(self.game.base + table + 8 * self.at["BlockStorage.bitsPerBlockSlot"])))
        return self.kinds[table]

    def section(self, chunk, n):
        u, at = self.game.u, self.at
        first, end = u(chunk + at["LevelChunk.sections"], "<QQ")
        p = u(first + n * at["SubChunk.sizeof"] + at["SubChunk.blocks"]) if n < (end - first) // at["SubChunk.sizeof"] else None
        if not heap(p):
            return None
        bits = self.bits(self.game.rva(u(p)))
        if not bits:
            return 0, 0, struct.pack("<Q", u(p + 8)) if bits == 0 else b""
        words = math.ceil(4096 / (32 // bits))
        palette = (8 + 4 * words + 7) // 8 * 8
        d = self.game.read(p, palette + (8 << bits))
        return bits, palette, d

    def get(self, x, y, z):
        """Address of the Block at a position, None when that chunk isn't loaded or the position is outside the world."""
        chunk = self.chunks.get((x >> 4, z >> 4))
        if not chunk or not self.low <= y < self.high:
            return None
        y -= self.low
        key = chunk, y >> 4
        if key not in self.sections:
            self.sections[key] = self.section(*key)
        if not (s := self.sections[key]) or not s[2]:
            return None
        bits, palette, d = s
        if not bits:
            return struct.unpack("<Q", d)[0]
        i, each = (x & 15) << 8 | (z & 15) << 4 | y & 15, 32 // bits
        n = struct.unpack_from("<I", d, 8 + 4 * (i // each))[0] >> i % each * bits & (1 << bits) - 1
        return struct.unpack_from("<Q", d, palette + 8 * n)[0]

    def name(self, x, y, z):
        """Name of the block, None when it isn't loaded or the server has not sent it yet."""
        from .info import text
        b = self.get(x, y, z)
        if b not in self.names:
            t = self.game.u(b + self.at["Block.type"]) if heap(b) else None
            self.names[b] = text(self.game, self.game.read(t + self.at["BlockType.name"], 32), 0, 256) if heap(t) else None
        return self.names[b] if self.names[b] != MISSING else None


def chunk_map(game, source, at):
    """{(x, z): LevelChunk} from the list of loaded chunks. A node holds: next, previous, x, z, chunk."""
    head, count = game.u(source + at, "<QQ")
    out, p = {}, game.u(head)
    for _ in range(count):  # never more, because something that isn't a list can lead in circles
        b = game.read(p, 0x20) if heap(p) and p != head else b""
        if len(b) != 0x20:
            break
        p, _, x, z, c = struct.unpack("<QQiiQ", b)
        out[x, z] = c
    return out


def find_chunks(game, source):
    """(BlockSource.chunkSource, ChunkSource.chunks, LevelChunk.pos, number of chunks): every chunk has to repeat the position it is listed under."""
    for o, cs in enumerate(struct.unpack("<32Q", game.read(source, 0x100))):
        if not o or not heap(cs) or game.rva(game.u(cs) or 0) is None:
            continue
        body = game.read(cs, 0x200)
        for k in range(8, len(body) - 16, 8):
            head, count = struct.unpack_from("<QQ", body, k)
            if not heap(head) or not 4 < count < 1 << 16:
                continue
            m = chunk_map(game, cs, k)
            if len(m) != count or not all(map(heap, m.values())):
                continue
            some = list(m.items())[:200]
            spots = [p for p in range(0, 0x200, 4) if all(game.u(c + p, "<ii") == key for key, c in some[:5])]
            spots = [p for p in spots if all(game.u(c + p, "<ii") == key for key, c in some)]
            if spots:
                return 8 * o, k, spots[0], count
    return None


def find_names(game, blocks):
    """(Block.type, BlockType.name): where every one of these blocks leads to its own readable name."""
    from .info import text
    body = {b: game.read(b, 0x100) for b in blocks}
    for o in range(8, 0x100, 8):
        types = [struct.unpack_from("<Q", d, o)[0] for d in body.values() if len(d) == 0x100]
        if len(types) < len(blocks) or not all(heap(t) and game.rva(game.u(t) or 0) is not None for t in types):
            continue
        data = {t: game.read(t, 0x300) for t in set(types)}
        for k in range(8, 0x2E0, 8):
            names = {t: text(game, d, k, 256) if len(d) == 0x300 else None for t, d in data.items()}
            if all(n and n.startswith("minecraft:") for n in names.values()) and len(set(names.values())) == len(names) >= 3:
                return o, k
    return None


def footing(read, actors):
    """How many of these bounding boxes stand on a block: (right, all)."""
    right = 0
    for lo, hi in actors:
        y = round(lo[1]) - 1
        cells = [(x, y, z) for x in range(math.floor(lo[0] + 1e-3), math.floor(hi[0] - 1e-3) + 1) for z in range(math.floor(lo[2] + 1e-3), math.floor(hi[2] - 1e-3) + 1)]
        names = [read(*c) for c in cells]
        right += any(n and n != AIR and "water" not in n for n in names)
    return right, len(actors)


def find(f):
    """Field rows. `f` is the Finder of values.py."""
    game, im, at, out = f.game, f.im, layout(f.im), []
    dim = next((int(r["offset"], 16) for r in f.rows + f.known if r["name"] == "Dimension.blockSource"), None)
    way = next((int(r["offset"], 16) for r in f.known if r["name"] == "LocalPlayer->Dimension"), None)
    if not at or dim is None or way is None:
        return out
    source = lambda player: game.u(game.u(player + way) + dim)
    mine = source(f.player)
    c = find_chunks(game, mine)
    if not c:
        return out
    o = {"BlockSource.minHeight": at["min"], "BlockSource.maxHeight": at["max"], "BlockSource.chunkSource": c[0], "ChunkSource.chunks": c[1], "LevelChunk.pos": c[2],
         "LevelChunk.sections": at["sections"], "SubChunk.sizeof": at["size"], "SubChunk.blocks": at["storage"], "SubChunk.extraBlocks": at["extra"]}
    u = game.u
    # One storage class for each number of bits. One slot returns that number, another how many blocks fit in the palette.
    tables = set()
    for chunk in list(chunk_map(game, u(mine + c[0]), c[1]).values())[:300]:
        a, b = u(chunk + at["sections"], "<QQ")
        tables |= {game.rva(u(p)) for k in range(a, b, at["size"]) if heap(p := u(k + at["storage"]))}
    values = {t: [constant(im, s) for s in im.table(t)[:16]] for t in tables if t}
    pairs = [(b, p) for b in range(16) for p in range(16) if values and all(v[b] is not None and v[p] == 1 << v[b] for v in values.values())]
    if len(pairs) != 1 or len(values) < 3:
        return out
    o["BlockStorage.bitsPerBlockSlot"] = pairs[0][0]
    blocks = Blocks(game, im, mine, o)
    px, py, pz = struct.unpack("<3f", f.client.get(f.me, "StateVectorComponent")[:12])
    around = [(int(px) + x, y, int(pz) + z) for x in range(-40, 41, 4) for z in range(-40, 41, 4) for y in range(-60, 120, 5)]
    n = find_names(game, {b for p in around if heap(b := blocks.get(*p))})
    if not n:
        return out
    o["Block.type"], o["BlockType.name"] = n

    feet = []
    for e in f.client.entities("OnGroundFlagComponent"):
        b = f.client.get(e, "AABBShapeComponent")
        if b and abs((v := struct.unpack("<6f", b[:24]))[1] - round(v[1])) < 1e-3:
            feet.append((v[:3], v[3:]))
    good, total = footing(blocks.name, feet)
    h = u(struct.unpack("<Q", f.client.get(f.me, "HitResultComponent"))[0] + 8)
    seen = None
    if u(h + 0x18, "<I") == 0:
        seen = blocks.name(*u(h + 0x20, "<3i"))
    proof = f"blocks read this way: {good} of {total} mobs and players on the ground stand on one"
    ok = total >= 4 and good == total
    if seen is not None:
        ok &= seen != AIR
        proof += ", the block looked at is not air"
    other = next((w for w in f.worlds if w is not f.client), None)
    server = next((struct.unpack("<Q", other.get(e, "ActorOwnerComponent"))[0] for e in other.entities("PlayerComponent")), None) if other else None
    if server:
        theirs = Blocks(game, im, source(server), o)
        both = [(a, b) for p in around if (a := blocks.name(*p)) and (b := theirs.name(*p))]
        same = sum(a == b for a, b in both)
        ok &= len(both) > 1000 and same >= 0.999 * len(both)
        proof += f", and {same} of {len(both)} match the server half of the game"
    else:
        ok &= total >= 8
    owners = {"SubChunk.sizeof": "constant", "BlockStorage.bitsPerBlockSlot": "constant"}
    why = {"ChunkSource.chunks": f"a list of {c[3]} chunks, each listed under its own position. ", "BlockStorage.bitsPerBlockSlot": f"returns the bits for each block in all {len(values)} storage classes. "}
    for name, v in o.items():
        owner, field = name.split(".")
        out.append({"name": name, "kind": owners.get(name, "field"), "owner": owner, "offset": f"0x{v:X}", "target": field,
                    "status": "verified" if ok and name != "SubChunk.extraBlocks" else "likely", "proof": why.get(name, "") + proof if name != "SubChunk.extraBlocks" else "getExtraBlock reads this one"})
    return out
