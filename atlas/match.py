"""Carry function names from one game version to another.

Functions are compared by what they use, not by their bytes: the strings they load and the ECS components they
touch. Both survive a new compiler. A match needs a unique best candidate in both directions.
"""
import ctypes
import hashlib
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from .catalog import types
from .image import Image, fnv

VERSION = 3  # raise this when the matcher changes, so old cached matches are not reused
KINDS = "scoit"  # the low 3 bits of a token say which kind of evidence it is
CROWD = 300  # things shared by more functions than this say nothing useful


def token(kind, text):
    """Small integer token that is the same in every build and process."""
    h = int.from_bytes(hashlib.blake2b(text.encode(), digest_size=7).digest(), "little")
    return h << 3 | KINDS.index(kind)


def features(im):
    """{function: set of tokens}. Debug names are left out so they can be used to grade the matcher."""
    texts = {a: s for s, a in im.strings.items() if "__cdecl" not in s and "pretty_function" not in s and ".cpp" not in s and len(s) >= 5}
    keys = np.array(sorted(texts), dtype=np.int64)
    pos, tgt = (np.concatenate(x) for x in zip(im.leas, im.loads))
    i = np.clip(np.searchsorted(keys, tgt), 0, len(keys) - 1)
    k = keys[i] == tgt
    out = defaultdict(set)
    tok = {}
    for f, t in zip(im.roots_of(pos[k]).tolist(), tgt[k].tolist()):
        if f >= 0:
            if t not in tok:
                tok[t] = token("s", texts[t])
            out[f].add(tok[t])
    ids = {}
    for n, (full, _) in types(im).items():
        ids.setdefault(fnv(full), n)
    for v, ps in im.constants(ids).items():
        c = token("c", ids[v])
        for f in im.roots_of(ps).tolist() if ps else []:
            if f >= 0:
                out[f].add(c)
    return out


def best_pairs(fa, fb, taken):
    """Mutual best matches between two feature maps, skipping functions already matched."""
    inv = [defaultdict(list), defaultdict(list)]
    for side, fx in enumerate((fa, fb)):
        for f, ts in fx.items():
            for t in ts:
                inv[side][t].append(f)
    both = inv[0].keys() & inv[1].keys()
    cost = {t: float(np.log2(2 + 200000 / max(len(inv[0][t]), len(inv[1][t])))) for t in both}
    total = [{f: sum(cost[t] for t in ts if t in both) for f, ts in fx.items()} for fx in (fa, fb)]

    def best(f, side):
        fx, fy = (fa, fb) if side == 0 else (fb, fa)
        ts = sorted((t for t in fx[f] if t in both), key=lambda t: len(inv[1 - side][t]))
        score = Counter()
        for t in ts[:40]:
            l = inv[1 - side][t]
            if len(l) > CROWD:
                break
            for g in l:
                score[g] += cost[t]
        ranked = []
        for g, _ in score.most_common(10):
            c = sum(cost[t] for t in fx[f] & fy[g] if t in both)
            ranked.append((c / max(total[side][f] + total[1 - side][g] - c, 1e-9), c, g))
        if not ranked:
            return None
        ranked.sort(reverse=True)
        j, c, g = ranked[0]
        gap = j - (ranked[1][0] if len(ranked) > 1 else 0)
        return (g, j, c) if c >= 12 and j >= 0.35 and gap >= 0.08 else None

    out, back = {}, {}
    used = set(taken.values())
    for f in fa:
        if f in taken or not (r := best(f, 0)) or r[0] in used:
            continue
        g = r[0]
        if g not in back:
            back[g] = best(g, 1)
        if back[g] and back[g][0] == f:
            out[f] = (g, r[1], r[2])
    return out


def prepare(path, folder):
    """Save the features and call graph of one build. Runs in its own process so its memory is given back."""
    im = Image(path)
    f = im.roots_of(im.calls[0])
    k = (f >= 0) & (f != im.calls[1])
    key = np.unique(f[k] << 32 | im.calls[1][k])
    rows = [(f, t) for f, ts in features(im).items() for t in ts]
    file = Path(folder) / f"{im.sha256[:16]}-{VERSION}.npz"
    file.parent.mkdir(parents=True, exist_ok=True)
    np.savez(file, base=np.array(rows, dtype=np.int64), edges=np.stack([key >> 32, key & 0xFFFFFFFF]).astype(np.uint32))


def load(im, folder):
    with np.load(Path(folder) / f"{im.sha256[:16]}-{VERSION}.npz") as z:
        out = defaultdict(set)
        same = {}
        for f, t in z["base"].tolist():
            out[f].add(same.setdefault(t, t))
        return out, z["edges"]


def free_gb():
    m = (ctypes.c_ulonglong * 8)()
    ctypes.cast(m, ctypes.POINTER(ctypes.c_ulong))[0] = 64
    ctypes.windll.kernel32.GlobalMemoryStatusEx(m)
    return m[2] / 2 ** 30


def match(a, b, cache, rounds=4, log=None, hide=0):
    """{function in a: {"rva", "score", "evidence"}} where evidence lists the independent kinds of agreement.

    s strings, c components, o functions it calls, i functions that call it, t place in a class table
    hide=5 leaves out one in five strings, so grade() can use them as answers the matcher never saw.
    """
    saved = Path(cache) / f"{a.sha256[:16]}-{b.sha256[:16]}-{VERSION}{f'-hide{hide}' if hide else ''}.json"
    if saved.exists():
        return {int(k): v for k, v in json.loads(saved.read_text()).items()}
    todo = [x.path for x in (a, b) if not (Path(cache) / f"{x.sha256[:16]}-{VERSION}.npz").exists()]
    if todo:
        with ProcessPoolExecutor(2 if free_gb() > 5 else 1, max_tasks_per_child=1) as pool:
            list(pool.map(prepare, todo, [cache] * len(todo)))
    base, edges = zip(load(a, cache), load(b, cache))
    if hide:
        base = [{f: {t for t in ts if not hidden(t, hide)} for f, ts in x.items()} for x in base]
    pair, info = {}, {}
    for r in range(rounds):
        feats = [{f: set(v) for f, v in x.items()} for x in base]
        for side in (0, 1):
            fx = feats[side]
            name = {f: f for f in pair} if side == 0 else {g: f for f, g in pair.items()}
            keys = np.array(sorted(name), dtype=np.int64)
            if not len(keys):
                continue
            for (mine, other), tag in ((edges[side], 2), (edges[side][::-1], 3)):
                tok = {g: f << 3 | tag for g, f in name.items()}
                k = np.isin(other, keys)
                for f, g in zip(mine[k].tolist(), other[k].tolist()):
                    fx.setdefault(f, set()).add(tok[g])
        for fx, ty in zip(feats, table_tokens(a, b, pair)):
            for f, v in ty.items():
                fx.setdefault(f, set()).update(v)
        # Grade existing pairs again with everything known now, and drop the ones that stop agreeing.
        new = best_pairs(feats[0], feats[1], {})
        if log:
            log(f"round {r + 1}: {len(new)} matches")
        pair = {f: v[0] for f, v in new.items()}
        info = {f: (round(v[1], 3), "".join(sorted({KINDS[t & 7] for t in feats[0][f] & feats[1][v[0]]}))) for f, v in new.items()}
    out = {f: {"rva": g, "score": info[f][0], "evidence": info[f][1]} for f, g in pair.items()}
    saved.write_text(json.dumps(out))
    return out


def hidden(t, hide):
    return t & 7 == 0 and (t >> 3) % hide == 0


def solid(m):
    """True when a match agrees on what a function does and on where it sits, with a high score.

    Strings, components and calls can move into another function when the compiler inlines. The callers and the
    class table slot show that this is still the same function with the same entry point.
    """
    e = set(m["evidence"])
    return bool(e & set("sco")) and bool(e & set("it")) and m["score"] >= 0.8


def grade(a, b, cache, hide=5, log=None):
    """[(match, right)] for matches made without one in five strings, checked against those strings.

    Only strings with a single user in both builds count as answers. Wrong includes code that moved.
    """
    m = match(a, b, cache, hide=hide, log=log)
    key = []
    for im in (a, b):
        users = defaultdict(list)
        for f, ts in load(im, cache)[0].items():
            for t in ts:
                if hidden(t, hide):
                    users[t].append(f)
        key.append({t: l[0] for t, l in users.items() if len(l) == 1})
    votes = defaultdict(list)
    for t in key[0].keys() & key[1].keys():
        if key[0][t] in m:
            votes[key[0][t]].append(m[key[0][t]]["rva"] == key[1][t])
    return [(m[f], sum(v) * 2 > len(v)) for f, v in votes.items()]


def table_tokens(a, b, pair):
    """Tokens for slots of class tables that line up because at least two of their functions already match."""
    if not pair:
        return {}, {}
    side = []
    for im in (a, b):
        _, start, slot, fn = im.tables
        n = Counter(fn.tolist())
        where = defaultdict(list)
        for s, k, f in zip(start.tolist(), slot.tolist(), fn.tolist()):
            if n[f] <= 4:
                where[f].append((s, k))
        rows = defaultdict(list)
        for s, k, f in zip(start.tolist(), slot.tolist(), fn.tolist()):
            rows[s].append(f)
        side.append((where, rows, n))
    votes = defaultdict(Counter)
    for f, g in pair.items():
        for s, k in side[0][0].get(f, ()):
            for s2, k2 in side[1][0].get(g, ()):
                if k == k2:
                    votes[s][s2] += 1
    ta, tb = defaultdict(set), defaultdict(set)
    for s, c in votes.items():
        (s2, n), *rest = c.most_common(2)
        if n < 2 or (rest and rest[0][1] * 2 > n):
            continue
        x, y = side[0][1][s], side[1][1][s2]
        if len(x) != len(y):
            continue
        for k, (f, g) in enumerate(zip(x, y)):
            if side[0][2][f] <= 4 and side[1][2][g] <= 4:
                ta[f].add((s << 12 | k) << 3 | 4)
                tb[g].add((s << 12 | k) << 3 | 4)
    return ta, tb
