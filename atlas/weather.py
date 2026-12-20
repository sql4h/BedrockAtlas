"""Rain and thunder: record them in your own world, then prove where the client keeps them. Read only.

In singleplayer the server half of the game runs in the same process, and the scan knows where that half keeps its rain
and thunder level (saved.py). The client has to show the same numbers at the same time.
"""
import json
import struct
import time
import winsound
from pathlib import Path

import numpy as np

from .record import load
from .values import Finder, heap

SPAN = 0x100  # bytes kept of every object the dimension points to
STEPS = "/weather rain, then /weather thunder, then /weather clear, about 10 seconds apart"


def watch(game, im, atlas, out, seconds, log=print):
    f = Finder(im, game, atlas["entries"])
    at = {r["name"]: int(r["offset"], 16) for r in atlas["entries"] if r["kind"] == "field" and r["status"] == "verified"}
    server = next((w for w in f.worlds if w is not f.client), None)
    if not f.client:
        raise SystemExit("Join a world first, then run this again.")
    if not server:
        raise SystemExit("This only works in your own singleplayer world, where commands are allowed.")
    need = ("LocalPlayer->Dimension", "Level.levelData", "LevelData.rainLevel", "LevelData.lightningLevel")
    if any(n not in at for n in need):
        raise SystemExit("Run these first: python -m atlas scan, then python -m atlas live")
    data = game.u(server.level + at["Level.levelData"])
    body = game.read(game.u(f.player + at["LocalPlayer->Dimension"]), 0x1000)
    spots = {}
    for o in range(8, len(body) - 7, 8):
        p = struct.unpack_from("<Q", body, o)[0]
        if heap(p) and game.rva(game.u(p) or 0) is not None:
            spots[f"+{o:x}"] = p
    folder = Path(out) / "recordings"
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / time.strftime("weather-%Y%m%d-%H%M%S.jsonl")
    log(f"Watching for up to {seconds:.0f} seconds. Now run {STEPS}.")
    start, before, high = time.perf_counter(), {}, set()
    with open(file, "w") as dst:
        while (t := time.perf_counter() - start) < seconds:
            s = {k: game.read(p, SPAN).hex() for k, p in spots.items()}
            for k in ("rain", "lightning"):
                s[k] = game.u(data + at[f"LevelData.{k}Level"], "<f")
                if s[k] == 1 and k not in high:
                    high.add(k)
                    winsound.Beep(880, 120)
            dst.write(json.dumps({"t": round(t, 3), **{k: v for k, v in s.items() if before.get(k) != v}}) + "\n")
            before = s
            if len(high) == 2 and s["rain"] == s["lightning"] == 0:
                break
            time.sleep(0.1)
    winsound.Beep(1320, 350)
    log(f"Saved to {file}")
    return file


def prove(file):
    data = [s for _, s in load(file)]
    real = {k: np.array([s[k] for s in data]) for k in ("rain", "lightning")}
    moving = {k: (v > 0.02) & (v < 0.98) for k, v in real.items()}
    # Servers keep dry thunder to themselves. Thunder only counts as part of a storm (it changes along with the rain) or
    # when there is none while the rain changes, which is also what tells it apart from the rain.
    way = {k: np.sign(np.gradient(v)) for k, v in real.items()}
    busy = {"rain": moving["rain"], "lightning": moving["rain"] & ((way["rain"] == way["lightning"]) | (real["lightning"] == 0))}
    rows = []

    def add(owner, name, offset, ok, proof):
        rows.append({"name": f"{owner}.{name}" if owner == "Weather" else f"{owner}->{name}", "kind": "field", "owner": owner, "offset": f"0x{offset:X}",
                     "target": name, "status": "verified" if ok else "likely", "proof": proof + " (recording)"})

    found = []
    for spot in (k for k in data[0] if k.startswith("+")):
        if any(len(s.get(spot) or b"") != SPAN for s in data):
            continue
        with np.errstate(all="ignore"):
            f = np.array([np.frombuffer(s[spot], dtype="<f4") for s in data])
        place = {}
        for k, v in real.items():
            if moving[k].sum() < 10 or busy[k].sum() < 20:
                continue
            near = [(float((abs(f[busy[k], i] - v[busy[k]]) < 0.06).mean()), i) for i in range(f.shape[1])]
            good = [(n, i) for n, i in near if n > 0.85]
            # The value one tick earlier sits right before the current one and is always the one further behind.
            if len(good) == 2 and good[1][1] == good[0][1] + 1:
                place[k] = good[1][1], good[1][0]
        if len(place) == 2 and place["rain"][0] != place["lightning"][0]:
            found.append((place["rain"][0], spot, place, f))
    if not found:
        return rows
    _, spot, place, f = min(found, key=lambda x: x[0])  # the object itself, not a bigger one around it
    add("Dimension", "Weather", int(spot[1:], 16), True, "leads to the object whose rain and thunder follow the server")
    for k, (i, n) in place.items():
        now, last, goal = f[:, i], f[:, i - 1], f[:, i + 1]
        d = np.diff(now)
        turn = np.nonzero(d)[0]
        add("Weather", f"{k}Level", 4 * i, True, f"equals the server's {k} level in {n:.0%} of the samples while the weather changes")
        lag = now - last
        ok = float((np.sign(lag[turn][lag[turn] != 0]) == np.sign(d[turn][lag[turn] != 0])).mean())
        add("Weather", f"{k}LevelPrev", 4 * i - 4, ok > 0.9 and abs(lag).max() < 0.06, f"one step behind the current level in {ok:.0%} of the changes")
        to = float((np.sign(goal[turn + 1] - now[turn]) == np.sign(d[turn])).mean())
        add("Weather", f"{k}Target", 4 * i + 4, to > 0.9 and set(np.unique(goal)) == {0, 1}, f"the level moves toward this in {to:.0%} of the changes")
    return rows
