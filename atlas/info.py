"""World information the game client already has: name, seed, game mode, difficulty, weather, spawn, clock and game rules.

Everything comes from the client's own Level in memory. No world file is opened and nothing is asked from the server,
so being an operator makes no difference. The client only knows what the server sent it: a server can send a seed of 0.
"""
import struct
import time
from math import gcd

from .world import World

HASH, KEY, VALUE = 0x10, 0x18, 0x48  # inside one property: next, previous, hash, name, type, value
MODES = {0: "survival", 1: "creative", 2: "adventure", 5: "default", 6: "spectator"}
DIFFICULTY = {0: "peaceful", 1: "easy", 2: "normal", 3: "hard"}
WORLDS = {0: "old", 1: "infinite", 2: "flat", 3: "nether", 4: "end", 5: "void"}


def heap(p):
    return p is not None and 0x10000 < p < 1 << 47 and p % 8 == 0


def text(game, b, at, longest=1 << 12):
    """A std::string inside b, or None."""
    if at + 32 > len(b):
        return None
    n, cap = struct.unpack_from("<QQ", b, at + 16)
    if not (n <= cap <= longest and (cap == 15 or cap > 15 and cap % 16 == 15)):
        return None
    s = b[at:at + n] if cap == 15 else game.read(struct.unpack_from("<Q", b, at)[0], n)
    try:
        s = s.decode("utf-8") if len(s) == n else None
    except UnicodeDecodeError:
        return None
    return s if s is not None and s.isprintable() else None


def hashed(name):
    """The hash the game stores next to a setting name (FNV-1, 64 bit)."""
    h = 0xCBF29CE484222325
    for c in name.encode():
        h = h * 0x100000001B3 % (1 << 64) ^ c
    return h


def properties(game, head, count):
    """{name: 24 bytes of value} from a hash map with text keys, {} when it is not one.

    Every name has to match the hash stored next to it. One setting has only a hash, the game never fills in its name.
    """
    out, n = {}, game.u(head)
    for _ in range(count):
        if not heap(n) or n == head:
            break
        b = game.read(n, VALUE + 24)
        if len(b) != VALUE + 24:
            return {}
        k = text(game, b, KEY, 64)
        if not k or hashed(k) != struct.unpack_from("<Q", b, HASH)[0]:
            k = ""
        if k in out:
            return {}
        out[k] = b[VALUE:]
        n = struct.unpack_from("<Q", b)[0]
    return out if n == head and len(out) == count else {}


def rules(game, first, last, size):
    """{rule: value}. A record starts with: allowed, type (1 yes or no, 2 whole number, 3 decimal), value at +4, name at +0x10."""
    d, out = game.read(first, last - first), {}
    for o in range(0, len(d) - size + 1, size):
        n = text(game, d, o + 0x10, 64)
        kind = d[o + 1]
        if not n or kind not in (1, 2, 3):
            return {}
        out[n] = bool(d[o + 4]) if kind == 1 else struct.unpack_from("<i" if kind == 2 else "<f", d, o + 4)[0]
    return out


def clocks(game, registry, at=0x20):
    """{clock name: ticks}."""
    v, out = game.u(registry + at, "<QQ"), {}
    if not v or not heap(v[0]) or not 0 < v[1] - v[0] <= 16 * 64 or (v[1] - v[0]) % 16:
        return {}
    for p in range(v[0], v[1], 16):
        c = game.u(p + 8)
        b = game.read(c, 0x40) if heap(c) else b""
        n = text(game, b, 8, 256)
        if not n:
            return {}
        out[n] = struct.unpack_from("<i", b, 0x38)[0]
    return out


def locate(game, level):
    """Find the world data from a client Level. {name: offset}, {} when this build stores it another way."""
    body = game.read(level, 0x1000)
    for o in range(8, len(body), 8):
        data = struct.unpack_from("<Q", body, o)[0]
        d = game.read(data, 0x1000) if heap(data) and game.rva(game.u(data) or 0) is not None else b""
        for at in range(8, len(d) - 16, 8):
            head, count = struct.unpack_from("<QQ", d, at)
            if heap(head) and 4 <= count <= 200 and "seed" in properties(game, head, count):
                return {"levelData": o, "properties": at, **inside(game, data, d)}
    return {}


def inside(game, data, d):
    out = {}
    for at in range(8, len(d) - 24, 8):
        a, b = struct.unpack_from("<QQ", d, at)
        if "gameRules" not in out and heap(a) and 20 * 0x40 < b - a < 1 << 16:
            q = game.read(a, b - a)
            spots = [k for k in range(0x10, min(len(q), 0x1000) - 32, 8) if (t := text(game, q, k, 64)) and len(t) > 2 and t.isalnum()]
            size = 0
            for x, y in zip(spots, spots[1:]):
                size = gcd(size, y - x)
            if len(spots) > 3 and size and (b - a) % size == 0 and "doDayLightCycle" in rules(game, a, b, size):
                out["gameRules"], out["ruleSize"] = at, size
        if "clocks" not in out and heap(a) and game.rva(game.u(a) or 0) is not None and any(n.startswith("minecraft:") for n in clocks(game, a)):
            out["clocks"] = at
    return out


def rows(game, client, server=None):
    """Field rows for the scan, with a reason for each."""
    at = locate(game, client)
    out = []

    def add(owner, name, offset, ok, proof, kind="field"):
        out.append({"name": f"{owner}.{name}", "kind": kind, "owner": owner, "offset": f"0x{offset:X}", "target": name,
                    "status": "verified" if ok else "likely", "proof": proof})
    if not at:
        return out
    data = game.u(client + at["levelData"])
    p = properties(game, *game.u(data + at["properties"], "<QQ"))
    kind, world = (struct.unpack_from("<i", p.get(n, b"\xff" * 8))[0] for n in ("gameType", "generator"))
    good = kind in MODES and world in WORLDS
    why = f"a list of {len(p)} settings the game labels by name, like seed, gameType and spawnPos"
    add("Level", "levelData", at["levelData"], True, "leads to " + why)
    add("LevelData", "properties", at["properties"], True, why)
    add("LevelProperty", "next", 0, True, "walks the whole list and comes back to the start")
    add("LevelProperty", "name", KEY, True, "readable name on every entry")
    add("LevelProperty", "value", VALUE, good, f"game type and world type hold known values ({kind}, {world})")
    if "gameRules" in at:
        r = rules(game, *game.u(data + at["gameRules"], "<QQ"), at["ruleSize"])
        why = f"{len(r)} records, each with a readable rule name and a known type"
        add("LevelData", "gameRules", at["gameRules"], len(r) > 20, why)
        add("GameRule", "sizeof", at["ruleSize"], len(r) > 20, why, "constant")
        add("GameRule", "name", 0x10, len(r) > 20, why)
        add("GameRule", "type", 1, len(r) > 20, why)
        usual = {"maxCommandChainLength": 65535, "functionCommandLimit": 10000, "playersSleepingPercentage": 100}
        same = sum(r.get(k) == v for k, v in usual.items())
        add("GameRule", "value", 4, same >= 2, f"{same} of 3 rarely changed rules hold the game's normal value")
    if "clocks" in at:
        reg = game.u(data + at["clocks"])
        a, t = clocks(game, reg), time.perf_counter()
        time.sleep(1.5)
        b, t = clocks(game, reg), time.perf_counter() - t
        rate = max(((b[n] - a[n]) / t for n in a if n in b), default=0)
        ok = 15 < rate < 25
        why = f"runs at {rate:.0f} ticks a second"
        add("LevelData", "clocks", at["clocks"], ok, why)
        add("WorldClockRegistry", "clocks", 0x20, ok, why)
        add("WorldClock", "name", 8, True, "readable name on every clock")
        add("WorldClock", "time", 0x38, ok, why)
    if server:
        other = game.u(server + at["levelData"])
        d, e = game.read(data, 0x400), game.read(other, 0x400) if heap(other) else b""
        names = [o for o in range(8, 0x3E0, 8) if (n := text(game, d, o, 512)) and n == text(game, e, o, 512) and not n.replace(".", "").isdigit() and n != "*"]
        if names:
            add("LevelData", "levelName", names[0], len(names) == 1, "the only text that is the same in the client and the server level, apart from versions")
    return out


def player(game, atlas, f, level):
    """(hit result, dimension) of the local player. Either can be None."""
    w = World(game, level, {r["name"]: r["size"] for r in atlas["entries"] if r["kind"] == "component" and r["status"] == "verified"})
    me = w.entities("LocalPlayerComponent") if w.pools else []
    owner, hit = (w.get(me[0], n) if me else None for n in ("ActorOwnerComponent", "HitResultComponent"))
    owner, hit = (struct.unpack_from("<Q", b)[0] if b else None for b in (owner, hit))
    return (game.u(hit + f["HitResultWrapper.hit"]) if heap(hit) and "HitResultWrapper.hit" in f else None,
            game.u(owner + f["LocalPlayer->Dimension"]) if heap(owner) and "LocalPlayer->Dimension" in f else None)


def target(game, im, f, hit, dimension):
    """(block name, position) the player is looking at, None when it isn't a block."""
    from .blocks import Blocks
    if not heap(hit) or not heap(dimension) or any(n not in f for n in ("Block.type", "BlockType.name", "Dimension.blockSource", "HitResult.type", "HitResult.blockPos")):
        return None
    at = game.u(hit + f["HitResult.blockPos"], "<3i")
    if game.u(hit + f["HitResult.type"], "<I") != 0 or not at:
        return None
    n = Blocks(game, im, game.u(dimension + f["Dimension.blockSource"]), f).name(*at)
    return n and (n, at)


def weather(game, f, dimension):
    """(rain, thunder) from 0 to 1 as the player sees it, None when it can't be read."""
    if not heap(dimension) or any(n not in f for n in ("Dimension->Weather", "Weather.rainLevel", "Weather.lightningLevel")):
        return None
    p = game.u(dimension + f["Dimension->Weather"])
    v = [game.u(p + f[f"Weather.{n}Level"], "<f") for n in ("rain", "lightning")] if heap(p) else [None]
    return v if all(x is not None and 0 <= x <= 1 for x in v) else None


def show(game, im, atlas, log=print):
    """Print the world information using the offsets of a scan."""
    f = {r["name"]: int(r["offset"], 16) for r in atlas["entries"] if r["kind"] in ("field", "constant") and r["status"] == "verified"}
    start = next((int(r["rva"], 16) for r in atlas["entries"] if r["kind"] == "global" and r["name"] == "Level"), None)
    if start is None or "Level.levelData" not in f:
        raise SystemExit("This scan has no world offsets yet. Join a world and run: python -m atlas live")
    level = game.u(game.base + start)
    data = game.u(level + f["Level.levelData"]) if heap(level) else None
    if not heap(data):
        raise SystemExit("You are not in a world.")
    p = properties(game, *game.u(data + f["LevelData.properties"], "<QQ"))
    if not p:
        raise SystemExit("The world is still loading. Try again in a moment.")
    num = lambda n, fmt="<i": struct.unpack_from(fmt, p[n])[0] if n in p else None
    line = lambda a, b: log(f"{a:<14}{b}")
    if "LevelData.levelName" in f:
        line("World", text(game, game.read(data, 0x1000), f["LevelData.levelName"], 512))
    seed = num("seed", "<q")
    line("Seed", "not sent by this server" if seed in (0, None) else seed)
    line("Game mode", MODES.get(num("gameType"), num("gameType")))
    d = {n: game.u(data + f[f"LevelData.{n}"], fmt) for n, fmt in (("difficulty", "<i"), ("commandsEnabled", "<B"), ("netherScale", "<i")) if f"LevelData.{n}" in f}
    if "difficulty" in d:
        line("Difficulty", DIFFICULTY.get(d["difficulty"], d["difficulty"]))
    if "commandsEnabled" in d:
        line("Cheats", "on" if d["commandsEnabled"] else "off")
    hit, dimension = player(game, atlas, f, level)
    if (sky := weather(game, f, dimension)):
        line("Weather", "thunder" if sky[0] and sky[1] else "rain" if sky[0] else "clear")
    line("World type", WORLDS.get(num("generator"), num("generator")))
    if "spawnPos" in p:
        x, y, z = struct.unpack_from("<3i", p["spawnPos"])
        line("World spawn", f"{x}, {'surface' if y == 32767 else y}, {z}")
    if "LevelData.clocks" in f:
        for n, t in clocks(game, game.u(data + f["LevelData.clocks"]), f["WorldClockRegistry.clocks"]).items():
            m = (t % 24000 * 60 // 1000 + 360) % 1440
            line("Time", f"day {t // 24000}, {m // 60:02}:{m % 60:02} ({n}, {t} ticks)")
    if (block := target(game, im, f, hit, dimension)):
        line("Looking at", f"{block[0]} at {', '.join(map(str, block[1]))}")
    if "LevelData.gameRules" in f:
        r = rules(game, *game.u(data + f["LevelData.gameRules"], "<QQ"), f["GameRule.sizeof"])
        log("Game rules")
        for n, v in sorted(r.items(), key=lambda x: x[0].lower()):
            log(f"  {n:<28}{('on' if v else 'off') if isinstance(v, bool) else v}")
