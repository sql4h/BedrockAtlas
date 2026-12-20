"""Fields that hold values: position, health, view matrix, inventory and so on, plus global pointers to start from.

Nothing here is a saved offset. Every field is searched for in the running game and has to pass a test that a wrong
offset would fail. Where no such test is possible right now, the field is marked likely. Read only.
"""
import ctypes as C
import math
import struct
from collections import Counter, defaultdict
from ctypes import wintypes as W

import numpy as np

from .fields import class_tables
from .info import text
from .world import World

# Maximum health of common mobs without any effects, used to prove the health offset.
HEALTH = {"player": 20, "cow": 10, "pig": 10, "sheep": 8, "chicken": 4, "salmon": 3, "cod": 3, "squid": 10, "bat": 6, "zombie": 20, "skeleton": 20,
          "creeper": 20, "spider": 16, "drowned": 20, "enderman": 40, "wandering_trader": 20, "iron_golem": 100, "witch": 26, "pillager": 24}
GRAVITY = -0.0784  # what a player standing still on the ground always has as vertical velocity
near = lambda a, b, t=2e-3: abs(a - b) < t


def heap(p):
    return p is not None and 0x10000 < p < 1 << 47 and p % 8 == 0


class Finder:
    def __init__(self, im, game, rows):
        self.all = rows
        self.im, self.game, self.rows, self.known = im, game, [], [r for r in rows if r["kind"] == "field" and r["status"] == "verified"]
        sizes = {r["name"]: r["size"] for r in rows if r["kind"] == "component" and r["status"] == "verified"}
        names = class_tables(im, rows)
        found = game.scan({game.base + t for t in names})
        self.objects = {p: names[v - game.base] for v, l in found.items() for p in l}
        levels = [p for p, n in self.objects.items() if n in ("Level", "ServerLevel")]
        self.worlds = [w for w in (World(game, p, sizes) for p in levels) if w.pools]
        self.client = next((w for w in self.worlds if w.entities("LocalPlayerComponent")), None)
        if self.client:
            self.me = self.client.entities("LocalPlayerComponent")[0]
            self.player = struct.unpack("<Q", self.client.get(self.me, "ActorOwnerComponent"))[0]

    def add(self, owner, name, offset, ok, proof, kind="field"):
        self.rows.append({"name": f"{owner}.{name}", "kind": kind, "owner": owner, "offset": f"0x{offset:X}", "target": name,
                          "status": "verified" if ok else "likely", "proof": proof})

    def floats(self, entity, name, world=None):
        b = (world or self.client).get(entity, name)
        return struct.unpack(f"<{len(b) // 4}f", b) if b else None

    def text(self, b, at):
        """A std::string inside b."""
        n, cap = struct.unpack_from("<QQ", b, at + 16)
        if not n <= cap < 1 << 20:
            return None
        s = b[at:at + n] if cap < 16 else self.game.read(struct.unpack_from("<Q", b, at)[0], n)
        return s.decode("ascii", "replace") if len(s) == n and all(32 <= c < 127 for c in s) else None

    def actors(self):
        """(world, entity, type name) for every actor in both levels."""
        for w in self.worlds:
            for e in w.entities("ActorOwnerComponent"):
                b = w.get(e, "ActorDefinitionIdentifierComponent")
                if b and (t := self.text(b, 0x20)):
                    yield w, e, t

    # entities

    def motion(self):
        box = pos = 0
        seen = []
        for w, e, _ in self.actors():
            a, s = self.floats(e, "AABBShapeComponent", w), self.floats(e, "StateVectorComponent", w)
            if a and s:
                seen.append(all(near(a[3 + k] - a[k], a[6 + (k == 1)], 0.01) for k in range(3)))
                box += seen[-1]
                pos += near((a[0] + a[3]) / 2, s[0], 0.01) and near((a[2] + a[5]) / 2, s[2], 0.01)
        n = len(seen)
        good = lambda k: n >= 3 and k >= n * 0.9
        for name, off in (("min", 0), ("max", 12), ("width", 24), ("height", 28)):
            self.add("AABBShapeComponent", name, off, good(box), f"max minus min equals width and height for {box} of {n} actors")
        self.add("StateVectorComponent", "pos", 0, good(pos), f"sits in the middle of the bounding box for {pos} of {n} actors")
        s, a = self.floats(self.me, "StateVectorComponent"), self.floats(self.me, "AABBShapeComponent")
        still = self.client.get(self.me, "OnGroundFlagComponent") is not None
        self.add("StateVectorComponent", "posPrev", 12, False, "position one tick earlier, by its place after pos")
        self.add("StateVectorComponent", "velocity", 24, still and near(s[7], GRAVITY, 1e-3), "vertical part is exactly one tick of gravity while standing")
        eye = self.floats(self.me, "OffsetsComponent")
        if eye:
            self.add("OffsetsComponent", "eyeHeight", 0, near(eye[0], s[1] - a[1]), "equals player position minus the bottom of the bounding box")

    def identity(self):
        types, runtime, n = defaultdict(set), defaultdict(list), 0
        both = defaultdict(dict)
        for w, e, t in self.actors():
            n += 1
            if b := w.get(e, "ActorTypeComponent"):
                types[struct.unpack("<I", b)[0]].add(t)
            if b := w.get(e, "RuntimeIDComponent"):
                runtime[id(w)].append(b)
            if b := w.get(e, "ActorUniqueIDComponent"):
                both[b][id(w)] = t
        self.add("ActorDefinitionIdentifierComponent", "namespace", 0, n >= 3, f"readable text for {n} actors")
        self.add("ActorDefinitionIdentifierComponent", "name", 0x20, n >= 3, f"readable text for {n} actors")
        self.add("ActorTypeComponent", "type", 0, len(types) >= 3 and all(len(v) == 1 for v in types.values()), f"{len(types)} type numbers, each used by one type name")
        self.add("RuntimeIDComponent", "id", 0, n >= 3 and all(len(v) == len(set(v)) for v in runtime.values()), "different for every actor in a level")
        shared = [set(v.values()) for v in both.values() if len(v) > 1]
        self.add("ActorUniqueIDComponent", "id", 0, len(shared) >= 3 and all(len(v) == 1 for v in shared),
                 f"{len(shared)} IDs exist in the client and the server level, with the same actor type")
        if b := self.client.get(self.me, "UserEntityIdentifierComponent"):
            body = self.game.read(self.player, 0x2000)
            named = {t for o in range(0, len(b) - 31, 8) if (t := text(self.game, b, o, 64)) and len(t) > 2}
            spots = [o for o in range(0, len(body) - 31, 8) if text(self.game, body, o, 64) in named]
            if spots:
                self.add("Player", "name", spots[0], len(spots) == 1, "the same text as in the player's UserEntityIdentifierComponent")
        self.add("ActorGameTypeComponent", "gameMode", 0, False, "the component holds only this number. 5 means the world's default, so it does not change when the default does")
        self.add("DimensionTypeComponent", "dimension", 0, False, "the component holds only this number")

    def health(self):
        """Attributes: a sorted list of IDs at +0 and one record per ID at +0x18."""
        actors = [(w.get(e, "AttributesComponent"), t) for w, e, t in self.actors() if t in HEALTH]
        data = []
        for b, t in actors:
            if not b:
                continue
            q = struct.unpack("<10Q", b)
            n = (q[1] - q[0]) // 4
            if 0 < n < 100 and (q[4] - q[3]) % n == 0:
                data.append((t, struct.unpack(f"<{n}I", self.game.read(q[0], 4 * n)), self.game.read(q[3], q[4] - q[3]), (q[4] - q[3]) // n))
        if not data or len({d[3] for d in data}) != 1:
            return
        size = data[0][3]
        votes, kinds = Counter(), defaultdict(set)
        for t, ids, d, _ in data:
            for k, i in enumerate(ids):
                for o in range(0, size - 8, 4):
                    lo, hi, cur = struct.unpack_from("<3f", d, size * k + o)
                    if lo == 0 and hi == HEALTH[t] and 0 < cur <= hi:
                        votes[i, o] += 1
                        kinds[i, o].add(HEALTH[t])
        if not votes:
            return
        (i, o), n = max(votes.items(), key=lambda x: (len(kinds[x[0]]), x[1]))
        ok = len(kinds[i, o]) >= 3 and n >= len(data) * 0.9
        why = f"maximum health is right for {n} of {len(data)} actors with {len(kinds[i, o])} different values"
        # Each record keeps the starting values and the current ones, and they look the same on a healthy actor.
        same = sorted(x[1] for x, v in votes.items() if x[0] == i and v == n and kinds[x] == kinds[i, o])
        # A hurt actor tells them apart: its current health is below the maximum while the starting value is not.
        hurt = Counter()
        for _, ids, d, _ in data:
            if i in ids and len(same) == 2:
                at = size * ids.index(i)
                full = [struct.unpack_from("<f", d, at + x + 4)[0] == struct.unpack_from("<f", d, at + x + 8)[0] for x in same]
                if full[0] != full[1]:
                    hurt[same[full.index(False)]] += 1
        live = list(hurt)
        sure = ok and len(same) == 2 and len(live) == 1
        now = live[0] if len(live) == 1 else same[-1]
        self.add("AttributesComponent", "ids", 0, ok, why)
        self.add("AttributesComponent", "records", 0x18, ok, why)
        self.add("Attribute", "sizeof", size, ok, why, "constant")
        self.add("Attribute", "healthId", i, ok, why, "constant")
        told = why + (f". Below the maximum on {hurt[now]} hurt actors, while the starting value is not" if sure else ". Could be the copy with starting values: hurt a mob to tell")
        for name, off in (("min", 0), ("max", 4), ("current", 8)):
            self.add("Attribute", name, now + off, sure, told)

    # rendering

    def outer(self, cls):
        """Live objects of a class, without class tables that sit inside another object of the same class."""
        l = sorted(p for p, n in self.objects.items() if n == cls)
        return [p for k, p in enumerate(l) if not k or p - l[k - 1] > 0x2000]

    def camera(self):
        rot = self.floats(self.me, "ActorRotationComponent")
        eye = self.floats(self.me, "StateVectorComponent")[:3]
        p, y = math.radians(rot[0]), math.radians(rot[1])
        # Camera axes for this pitch and yaw. Other matrices at the same spot in a frame will not match all nine numbers.
        right, up = (-math.cos(y), 0, -math.sin(y)), (-math.sin(p) * math.sin(y), math.cos(p), math.sin(p) * math.cos(y))
        look = (-math.sin(y) * math.cos(p), -math.sin(p), math.cos(y) * math.cos(p))
        view = [*right, 0, *up, 0, *(-x for x in look), 0]
        size = self.window()
        for ci in self.outer("ClientInstance"):
            f = np.frombuffer(self.game.read(ci, 0x3000), dtype="<f4")
            hit = [k for k in range(len(f) - 15) if f[k + 15] == 1 and all(near(float(f[k + j]), v) for j, v in enumerate(view))]
            ok = abs(rot[0]) > 2 and min(abs(math.sin(y)), abs(math.cos(y))) > 0.03
            if hit:
                self.add("ClientInstance", "viewMatrix", 4 * hit[0], ok, "all nine rotation numbers match the player's pitch and yaw. Rows are right, up and back, without the camera position")
                self.add("ActorRotationComponent", "pitch", 0, ok, "turns into the same view matrix the game uses")
                self.add("ActorRotationComponent", "yaw", 4, ok, "turns into the same view matrix the game uses")
            axes = [k for k in range(len(f) - 8) if all(near(float(f[k + j]), v) for j, v in enumerate((*right, *up, *look)))]
            if axes:
                for j, name in enumerate(("cameraRight", "cameraUp", "cameraForward")):
                    self.add("ClientInstance", name, 4 * axes[0] + 12 * j, ok, "matches the player's pitch and yaw")
            scr = [k for k in range(len(f) - 1) if size and (f[k], f[k + 1]) == size]
            if scr:
                self.add("ClientInstance", "screenSize", 4 * scr[0], True, "width and height equal the game window's")
        for lr in self.outer("LevelRendererPlayer"):
            f = np.frombuffer(self.game.read(lr, 0x2000), dtype="<f4")
            cam = [k for k in range(len(f) - 2) if all(near(float(f[k + j]), eye[j], 0.01) for j in range(3))]
            if cam:
                self.add("LevelRendererPlayer", "cameraPos", 4 * cam[0], False, "equals the player's eyes, which is only true in first person")
            for k in range(len(f) - 15):
                m = f[k:k + 16]
                if size and m[0] > 0.1 and m[5] > 0.1 and near(m[5] / m[0], size[0] / size[1], 5e-3) and abs(m[11]) == 1 and not m[1:5].any() and m[15] == 0:
                    fov = 2 * math.degrees(math.atan(1 / m[5]))
                    self.add("LevelRendererPlayer", "projectionMatrix", 4 * k, 20 < fov < 160,
                             "shape matches the window's aspect ratio. Vertical field of view is 2 * atan(1 / m[5])")
                    break

    def window(self):
        u, out, r, pid = C.windll.user32, [], W.RECT(), W.DWORD()
        u.SetProcessDPIAware()

        def visit(h, _):
            u.GetWindowThreadProcessId(h, C.byref(pid))
            if pid.value == self.game.pid and u.IsWindowVisible(h) and u.GetClientRect(h, C.byref(r)) and r.right > 100:
                out.append((float(r.right), float(r.bottom)))
            return True
        u.EnumWindows(C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)(visit), 0)
        return max(out, default=None)

    # interaction

    def hit(self):
        b = self.client.get(self.me, "HitResultComponent")
        eye = self.floats(self.me, "StateVectorComponent")[:3]
        p = b and self.game.u(self.game.u(struct.unpack("<Q", b)[0] + 8) or 0, "<6f")
        at = b and self.game.u(struct.unpack("<Q", b)[0] + 8)
        if not p or not all(near(p[k], eye[k], 0.01) for k in range(3)):
            return
        d = self.game.read(at, 0x60)
        kind, face = struct.unpack_from("<IB", d, 0x18)
        block, pos = struct.unpack_from("<3i", d, 0x20), struct.unpack_from("<3f", d, 0x2C)
        t = [(pos[k] - p[k]) / p[3 + k] for k in range(3) if abs(p[3 + k]) > 0.2]
        line = len(t) >= 2 and max(t) - min(t) < 5e-3 and 0 <= t[0] <= 1.01
        inside = all(-0.01 <= pos[k] - block[k] <= 1.01 for k in range(3))
        self.add("HitResultComponent", "wrapper", 0, line, "leads to a hit that lies on the player's line of sight")
        self.add("HitResultWrapper", "hit", 8, line, "leads to a hit that lies on the player's line of sight")
        self.add("HitResult", "start", 0, line, "equals the player's eyes")
        self.add("HitResult", "ray", 0xC, line, "start plus part of this is the hit position")
        self.add("HitResult", "type", 0x18, False, f"0 while looking at a block (now {kind})")
        self.add("HitResult", "face", 0x1C, False, f"side of the block (now {face})")
        self.add("HitResult", "blockPos", 0x20, line and inside, "the hit position is on this block")
        self.add("HitResult", "pos", 0x2C, line, "lies on the player's line of sight")

    def inventory(self):
        g = self.game
        body = g.read(self.player, 0x2000)
        for o in range(0, len(body), 8):
            inv = struct.unpack_from("<Q", body, o)[0]
            if not heap(inv) or g.rva(g.u(inv) or 0) is None:
                continue
            slot = g.u(inv + 0x10, "<I")
            if slot is None or slot > 8:
                continue
            d = g.read(inv, 0x180)
            for c in range(0x18, len(d), 8):
                box = struct.unpack_from("<Q", d, c)[0]
                if not heap(box) or g.rva(g.u(box) or 0) is None:
                    continue
                v = g.read(box, 0x400)
                for i in range(8, len(v) - 8, 8):
                    a, b = struct.unpack_from("<QQ", v, i)
                    if not (heap(a) and 36 * 0x60 <= b - a <= 36 * 0x200 and (b - a) % 36 == 0):
                        continue
                    size = (b - a) // 36
                    items = g.read(a, b - a)
                    if len(items) == b - a and len({items[size * k:size * k + 8] for k in range(36)}) == 1 and g.rva(struct.unpack_from("<Q", items)[0]):
                        return self.items(o, c, i, size, items)

    def items(self, inv, box, vec, size, items):
        g = self.game
        why = "36 records that all start with the same class table"
        self.add("LocalPlayer", "inventory", inv, True, why)
        self.add("PlayerInventory", "selectedSlot", 0x10, False, "a number from 0 to 8. Change slot to be sure")
        self.add("PlayerInventory", "container", box, True, why)
        self.add("Inventory", "items", vec, True, why)
        self.add("ItemStack", "sizeof", size, True, why, "constant")
        used = []
        for k in range(36):
            h = struct.unpack_from("<Q", items, size * k + 8)[0]
            item = heap(h) and g.u(h)
            if heap(item):
                used.append((items[size * k:size * k + size], g.read(item, 0x200)))
        names = Counter()
        for _, d in used:
            for o in range(8, len(d) - 32, 8):
                if (self.text(d, o) or "").startswith(("item.", "tile.")):
                    names[o] += 1
        if not names:
            return
        o, n = names.most_common(1)[0]
        ok = len(used) >= 3 and n == len(used)
        self.add("ItemStack", "item", 8, ok, f"leads to an item with a readable name in {n} of {len(used)} used slots")
        self.add("Item", "name", o, ok, f"readable item name in {n} of {len(used)} used slots")
        # The largest stack size and the ID sit just before the name. Dirt is item 3 in every version.
        for at in range(o - 2, o - 24, -2):
            pairs = {self.text(d, o): struct.unpack_from("<h", d, at)[0] for _, d in used}
            if pairs.get("item.dirt", pairs.get("tile.dirt")) == 3:
                self.add("Item", "id", at, len(set(pairs.values())) == len(pairs) >= 3, "dirt has ID 3, and every item has its own ID")
                top = [(s, d[at - 2]) for s, d in used]
                if all(m in (1, 16, 64) for _, m in top):
                    self.add("Item", "maxStackSize", at - 2, {m for _, m in top} >= {1, 64}, "1, 16 or 64 for every item held")
                    count = [c for c in range(0x10, 0x40) if all(1 <= s[c] <= m for s, m in top) and len({s[c] for s, _ in top}) > 1]
                    if count:
                        self.add("ItemStack", "count", count[0], len(count) == 1 and len(used) >= 5, f"from 1 up to the stack limit in {len(used)} used slots")
                break

    # starting points

    def links(self):
        """The block source, the renderer and the way to the entity list."""
        g, me = self.game, self.client
        dim = next((p for p, n in self.objects.items() if n == "Dimension" and p in struct.unpack("<1024Q", g.read(self.player, 0x2000))), None)
        b = me.get(self.me, "BlockSourceComponent")
        if dim and b:
            src = struct.unpack("<QQ", b)[0]
            d = struct.unpack("<512Q", g.read(dim, 0x1000))
            if src in d:
                self.add("BlockSourceComponent", "blockSource", 0, True, "the player's Dimension points at the same object")
                self.add("Dimension", "blockSource", 8 * d.index(src), True, "same object as the player's BlockSourceComponent")
        from .live import MANAGER, POOLS, REGISTRY
        why = f"the component pools are there: {len(me.pools)} of them, with the local player"
        self.add("Level", "entitySystems", MANAGER, True, why)
        self.add("EntitySystems", "registry", REGISTRY, True, why)
        self.add("EntityRegistry", "pools", POOLS, True, why)
        for name, o in (("sparse", 8), ("entities", 0x20), ("values", 0x50)):
            self.add("ComponentPool", name, o, True, "reads correct values for the local player")

    def world(self):
        from .info import rows
        other = next((w.level for w in self.worlds if w is not self.client), None)
        self.rows += rows(self.game, self.client.level, other)

    def blocks(self):
        from .blocks import find
        self.rows += find(self)

    def sender(self):
        from .chat import find
        self.rows += find(self)

    def globals(self):
        """Fixed addresses in the game's data that point straight at a known object."""
        va, size, _, _ = self.im.sec[".data"]
        step = 1 << 20
        raw = b"".join(self.game.read(self.game.base + va + o, min(step, size - o)).ljust(min(step, size - o), b"\0") for o in range(0, size, step))
        q = np.frombuffer(raw[: len(raw) // 8 * 8], dtype="<u8")
        known = np.array(sorted(self.objects), dtype=np.uint64)
        at = {va + 8 * k: self.objects[int(q[k])] for k in np.nonzero(np.isin(q, known))[0].tolist()}
        used = self.im.global_loads(at)
        best = {}
        for a, cls in at.items():
            if used[a] and (cls not in best or len(used[a]) > len(used[best[cls]])):
                best[cls] = a
        sigs = self.im.signatures([p for a in best.values() for p in used[a][:40]])
        for cls, a in sorted(best.items()):
            row = {"name": cls, "kind": "global", "rva": a, "status": "verified", "proof": f"holds a live {cls}, and {len(used[a])} places in the code load it"}
            p = min((p for p in used[a][:40] if p in sigs), key=lambda p: len(sigs[p]), default=None)
            if p:
                from .image import fmt
                row["signature"], row["code"] = fmt(sigs[p]), p
            self.rows.append(row)


def find(im, game, rows, log=print):
    f = Finder(im, game, rows)
    f.globals()
    if not f.client:
        log("No local player, so positions, health, inventory and the camera were skipped. Join a world first.")
        return f.rows
    for step in (f.world, f.links, f.motion, f.identity, f.health, f.camera, f.hit, f.inventory, f.blocks, f.sender):
        n = len(f.rows)
        try:
            step()
        except (TypeError, struct.error, ValueError) as e:
            # The game keeps running while this reads, so an object can disappear half way.
            del f.rows[n:]
            log(f"  {step.__name__}: the game changed while reading ({e}). Run live again.")
            continue
        if len(f.rows) == n:
            log(f"  {step.__name__}: nothing found this time")
    return f.rows
