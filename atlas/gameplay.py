"""Breaking, placing, using and attacking: the GameMode class.

Older builds name some of these functions in strings. Newer builds removed them, so there the class table is found
by matching against an older build. Slot order changes between versions, so it is never assumed without an anchor.
"""
import numpy as np
from capstone.x86 import X86_OP_IMM, X86_OP_MEM

from .match import solid

# Slot names are from older public headers. A name is only verified when something in the game proves it.
BEFORE = ["~GameMode", "startDestroyBlock", "destroyBlock", "continueDestroyBlock", "stopDestroyBlock", "startBuildBlock",
          "buildBlock", "continueBuildBlock", "stopBuildBlock", "tick", "getPickRange", "useItem"]
AFTER = ["useItemOn", "interact", "attack", "releaseUsingItem"]
ANCHORS = {"destroyBlock": "GameMode::destroyBlock (client)", "useItemOn": "GameMode::useItemOn (client)"}
EXTRA = {"continueDestroyBlock": "Player::isDestroying should be true"}


def users(im, text):
    a = im.strings.get(text)
    return {im.root(p) for x in (im.leas, im.loads) for p in im._hits(x, a)} - {None} if a else set()


def enum_names(im, kind):
    """Names of an enum in order, from the code that registers it. [] when this build does not have it."""
    for f in users(im, kind):
        out = []
        for i in im.ins(f, min(im.size(f), 4000)):
            if i.mnemonic == "lea" and "rip" in i.op_str:
                out.append(im.string_at(i.address + i.size + i.disp))
        if kind in out:
            return [x for x in out[out.index(kind) + 1:] if x]
    return []


def stores(im, f):
    """{offset: numbers} that a function and the callbacks it creates write into objects."""
    todo, out = [f], {}
    for i in im.ins(f, 32):
        if i.mnemonic == "jmp" and i.operands[0].type == X86_OP_IMM:
            todo = [i.operands[0].imm]  # a small wrapper: look at the function it jumps to
            break
    for depth in range(2):
        found = []
        for g in todo:
            for i in im.ins(g, im.size(g)):
                ops = i.operands
                if i.mnemonic == "mov" and ops[0].type == X86_OP_MEM and ops[0].size == 4 and ops[1].type == X86_OP_IMM and i.reg_name(ops[0].mem.base) not in ("rsp", "rbp", "rip"):
                    out.setdefault(ops[0].mem.disp, set()).add(ops[1].imm)
                if not depth and i.mnemonic == "lea" and "rip" in i.op_str:
                    t = i.address + i.size + i.disp
                    if im.is_code(t) and im.root(t) == t:
                        found.append(t)
        todo = found
    return out


def entity_actions(im, t, names):
    """{name: proof} for interact and attack. Both send the same kind of message with a different action number."""
    order = enum_names(im, "ItemUseOnActorActionType")
    if order[:2] != ["Interact", "Attack"]:
        return {}
    wrote = {n: stores(im, im.ptr(t + 8 * names.index(n))) for n in ("interact", "attack")}
    same = [o for o in wrote["interact"].keys() & wrote["attack"].keys() if o > 8 and wrote["interact"][o] == {0} and wrote["attack"][o] == {1}]
    kind = wrote["interact"].get(8, set()) & wrote["attack"].get(8, set())
    if len(same) != 1 or len(kind) != 1:
        return {}
    return {n: f"sends action {k}, which the game's own list calls {order[k]}" for k, n in enumerate(("interact", "attack"))}


def find_table(im):
    """(table, slot names, names proven by a string) from this build's own strings, or None."""
    fs = {n: users(im, t) for n, t in ANCHORS.items()}
    if not all(len(f) == 1 for f in fs.values()):
        return None
    _, start, slot, fn = im.tables
    at = {n: {(int(start[k]), int(slot[k])) for k in np.nonzero(fn == next(iter(f)))[0]} for n, f in fs.items()}
    for t, s in sorted(at["useItemOn"]):
        if (t, 2) in at["destroyBlock"] and s in (12, 13):
            names = BEFORE + (["useItemAsAttack"] if s == 13 else []) + AFTER
            proven = set(ANCHORS)
            for n, text in EXTRA.items():
                for full in im.strings:
                    if full.startswith(text) and im.ptr(t + 8 * names.index(n)) in users(im, full):
                        proven.add(n)
            return t, names, proven
    return None


def game_mode(im, ref=None, matched=None):
    """Rows for every GameMode function. ref is an older Image and matched is match(ref, im)."""
    own = find_table(im)
    if own:
        t, names, proven = own
        how = {n: "named by a string in this build" for n in proven}
    else:
        old = find_table(ref) if ref and matched else None
        if not old:
            return []
        t0, names, proven = old
        before = ref.table(t0, len(names))
        _, start, slot, fn = im.tables
        votes = {}
        for k, f in enumerate(before):
            if f in matched:
                for i in np.nonzero(fn == matched[f]["rva"])[0]:
                    if int(slot[i]) == k:
                        votes.setdefault(int(start[i]), []).append(k)
        # A subclass table shares some functions, so the base class is the one where the most slots agree.
        if not votes:
            return []
        t = max(votes, key=lambda x: (len(votes[x]), -x))
        # Only names proven by a string in the older build can be verified here, and only when the slot itself matched
        # or sits between slots that did. Everything else in the table is a position, so it stays likely.
        hit = votes[t]
        strong = {k for k in hit if solid(matched[before[k]])}
        how = {}
        for k, n in enumerate(names):
            if n in proven and (k in strong or (len(hit) >= 4 and min(hit) < k < max(hit))):
                how[n] = f"named by a string in the older build, table matched on {len(hit)} slots"
    how.update(entity_actions(im, t, names))
    return [{"name": f"GameMode::{n}", "kind": "gameplay", "rva": im.ptr(t + 8 * k), "table": t, "slot": k,
             "status": "verified" if n in how else "likely", "proof": how.get(n, "name comes from its position in the class table")}
            for k, n in enumerate(names)]
