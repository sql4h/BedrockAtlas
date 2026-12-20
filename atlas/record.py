"""Record what changes in the game while someone plays through a short checklist. Read only.

Beeps once for each finished step and three times at the end. Notes whether these keys are down, and only while
Minecraft is the focused window: W A S D, space, shift, ctrl, 1 to 9 and the two mouse buttons.
Assumes the default controls for those keys.
"""
import ctypes as C
import json
import math
import struct
import threading
import time
import winsound
from collections import Counter
from ctypes import wintypes as W
from pathlib import Path

import numpy as np

from .values import Finder

KEYS = {"W": 0x57, "A": 0x41, "S": 0x53, "D": 0x44, "space": 0x20, "shift": 0x10, "ctrl": 0x11, "left": 1, "right": 2,
        **{str(n): 0x30 + n for n in range(1, 10)}}
PARTS = ("StateVectorComponent", "ActorRotationComponent", "MoveInputComponent", "RawMoveInputComponent", "MovementAbilitiesComponent",
         "ActorDataFlagComponent", "ActorGameTypeComponent", "DimensionTypeComponent", "MovementSpeedComponent", "SneakingComponent")
REQUIRED = ("walk", "jump", "sneak", "sprint", "fly", "slots", "faces", "sky", "camera", "mob")


def keys(pid):
    u, w = C.windll.user32, W.DWORD()
    u.GetForegroundWindow.restype = W.HWND
    u.GetWindowThreadProcessId(W.HWND(u.GetForegroundWindow()), C.byref(w))
    return [k for k, v in KEYS.items() if u.GetAsyncKeyState(v) & 0x8000] if w.value == pid else []


CAMERA = 0x54  # place of the camera position in the recorded part of the renderer, checked again by prove()


def look(s):
    p, y = (math.radians(v) for v in struct.unpack_from("<2f", s["ActorRotationComponent"]))
    return -math.sin(y) * math.cos(p), -math.sin(p), math.cos(y) * math.cos(p)


def view(s, at=CAMERA):
    """Where the camera is: first person, behind the player, in front, or None in between."""
    eye, cam = struct.unpack_from("<3f", s["StateVectorComponent"]), struct.unpack_from("<3f", s["camera"], at)
    d = [c - e for c, e in zip(cam, eye)]
    far, along = math.dist(cam, eye), sum(a * b for a, b in zip(d, look(s)))
    if not far < 10:
        return None
    return "first" if far < 0.6 else "behind" if along < -0.95 * far else "front" if along > 0.95 * far else None


class Recorder:
    def __init__(self, im, game, rows):
        self.im, self.game, self.atlas = im, game, rows
        self.at = {r["name"]: int(r["offset"], 16) for r in rows if r["kind"] == "field" and r["status"] == "verified"}
        self.done, self.time, self.seen = {}, {}, {"slots": set(), "faces": set(), "modes": set(), "cams": set()}
        self.jumps, self.was = 0, True
        self.attach()

    def attach(self):
        f = Finder(self.im, self.game, self.atlas)
        if not f.client:
            raise ValueError("no local player")
        self.w, self.e, self.player = f.client, f.me, f.player
        self.ci, self.lr = f.outer("ClientInstance")[0], f.outer("LevelRendererPlayer")[0]
        self.inv = self.game.u(self.player + self.at["LocalPlayer.inventory"])

    def sample(self):
        g, w, e = self.game, self.w, self.e
        s = {n: w.get(e, n) for n in PARTS}
        s["ground"] = b"\1" if w.get(e, "OnGroundFlagComponent") is not None else b"\0"
        s["inventory"], s["gamemode"] = g.read(self.inv, 0x20), g.read(g.u(self.player + self.at["LocalPlayer->GameMode"]), 0x100)
        h = w.get(e, "HitResultComponent")
        s["hit"] = g.read(g.u(struct.unpack("<Q", h)[0] + 8), 0x60) if h else None
        s["view"] = g.read(self.ci + self.at["ClientInstance.viewMatrix"], 0x80)
        s["camera"] = g.read(self.lr + 0x600, 0xA00)
        if not s["StateVectorComponent"]:
            raise ValueError("the player is gone")
        return s

    def step(self, name, log):
        if name not in self.done:
            self.done[name] = True
            log(f"done: {name} ({sum(n in self.done for n in REQUIRED)} of {len(REQUIRED)})")
            threading.Thread(target=winsound.Beep, args=(880, 120), daemon=True).start()

    def judge(self, s, down, dt, log):
        x, y, z, px, py, pz = struct.unpack_from("<6f", s["StateVectorComponent"])
        ground, t = s["ground"] == b"\1", self.time
        moving = abs(x - px) + abs(z - pz) > 0.02
        hold = lambda name, on, need: t.__setitem__(name, t.get(name, 0) + dt * bool(on)) or t[name] >= need
        sides = [hold(k, down == [k] and moving, 0.4) for k in "WASD"]
        if all(sides):
            self.step("walk", log)
        self.jumps += self.was and not ground and "space" in down
        self.was = ground
        if self.jumps >= 3:
            self.step("jump", log)
        if hold("sneak", "shift" in down and ground, 0.8):
            self.step("sneak", log)
        if hold("sprint", ground and ((x - px) ** 2 + (z - pz) ** 2) ** 0.5 > 0.25, 0.8):
            self.step("sprint", log)
        if hold("fly", not ground and moving, 3) or hold("hover", not ground and abs(y - py) < 1e-4, 1.5):
            self.step("fly", log)
        self.seen["slots"].add(struct.unpack_from("<I", s["inventory"], 0x10)[0])
        if len(self.seen["slots"]) >= 6:
            self.step("slots", log)
        if s["hit"]:
            kind, face = struct.unpack_from("<IB", s["hit"], 0x18)
            if kind == 0:
                self.seen["faces"].add(face)
            if len(self.seen["faces"]) >= 4:
                self.step("faces", log)
            if hold("sky", kind not in (0, 1) and struct.unpack_from("<f", s["ActorRotationComponent"])[0] < -30, 0.5):
                self.step("sky", log)
            if hold("mob", kind == 1 and "left" in down, 0.02):
                self.step("mob", log)
        self.seen["cams"].add(view(s))
        if {"first", "behind", "front"} <= self.seen["cams"]:
            self.step("camera", log)
        self.seen["modes"].add(struct.unpack_from("<I", s["MovementAbilitiesComponent"], 4)[0] & 6)
        if len(self.seen["modes"]) >= 2:
            self.step("game mode", log)

    def run(self, file, seconds, log=print):
        start = last = time.perf_counter()
        before, finished, n, camera = {}, None, 0, 0
        with open(file, "w") as out:
            while (now := time.perf_counter()) - start < seconds:
                try:
                    s, down = self.sample(), keys(self.game.pid)
                    self.judge(s, down, min(now - last, 0.05), log)
                except (TypeError, ValueError, struct.error, KeyError, IndexError):
                    time.sleep(2)
                    try:
                        self.attach()
                    except (TypeError, ValueError, struct.error, IndexError):
                        pass
                    last = time.perf_counter()
                    continue
                last = now
                s = {k: v.hex() if v is not None else None for k, v in s.items()}
                s["keys"] = down
                if now - camera < 0.2:  # large and changes all the time
                    s["camera"] = before.get("camera")
                else:
                    camera = now
                diff = {k: v for k, v in s.items() if before.get(k, 0) != v}
                if diff:
                    out.write(json.dumps({"t": round(now - start, 4), **diff}) + "\n")
                    before, n = s, n + 1
                if all(k in self.done for k in REQUIRED):
                    finished = finished or now
                    if now - finished > (2 if "game mode" in self.done else 15):
                        break
                time.sleep(0.005)
        for _ in range(3):
            winsound.Beep(1320, 350)
            time.sleep(0.15)
        log(f"{n} changes saved to {file}. Missing: {', '.join(k for k in REQUIRED if k not in self.done) or 'nothing'}")


def load(file):
    """[(time, everything as it was then)]."""
    s, out = {}, []
    with open(file) as f:
        for line in f:
            d = json.loads(line)
            t = d.pop("t")
            s = {**s, **{k: bytes.fromhex(v) if isinstance(v, str) else v for k, v in d.items()}}
            out.append((t, s))
    return out


def prove(file):
    """Rows for everything a recording can prove. Anything unproven says more about the recording than about the game."""
    data = [(t, s) for t, s in load(file) if s["StateVectorComponent"] and s["hit"]]
    rows = []

    def add(owner, name, value, ok, proof, kind="field"):
        rows.append({"name": f"{owner}.{name}", "kind": kind, "owner": owner, "offset": f"0x{value:X}", "target": name,
                     "status": "verified" if ok else "likely", "proof": proof + " (recording)"})

    time_ = np.array([t for t, _ in data])
    weight = np.minimum(np.diff(time_, append=time_[-1]), 0.1)
    words = lambda part, at: np.array([struct.unpack_from("<I", s[part], at)[0] for _, s in data])
    overlap = lambda a, b: float(weight[a & b].sum() / max(weight[a | b].sum(), 1e-9))

    # the position before this tick
    p = [(t, *struct.unpack_from("<6f", s["StateVectorComponent"])) for t, s in data]
    p = [b for a, b in zip([None] + p, p) if a is None or a[1:4] != b[1:4]]
    pairs = [(a, b) for a, b in zip(p, p[1:]) if b[0] - a[0] < 0.09]
    good = sum(all(abs(b[4 + k] - a[1 + k]) < 1e-4 for k in range(3)) for a, b in pairs)
    add("StateVectorComponent", "posPrev", 12, len(pairs) > 100 and good > 0.97 * len(pairs), f"equals the position one tick earlier in {good} of {len(pairs)} ticks")

    # hotbar
    slot = [(s["inventory"][0x10], [int(k) for k in s["keys"] if k.isdigit()]) for _, s in data]
    turns = [b for a, b in zip(slot, slot[1:]) if a[0] != b[0] and b[1]]
    good = sum(v + 1 in k for v, k in turns)
    add("PlayerInventory", "selectedSlot", 0x10, len({v for v, _ in turns}) >= 5 and good > 0.95 * len(turns), f"followed the number keys in {good} of {len(turns)} changes")

    # what the player looks at
    side = Counter()
    kinds = Counter(struct.unpack_from("<I", s["hit"], 0x18)[0] for _, s in data)
    for _, s in data:
        kind, face = struct.unpack_from("<IB", s["hit"], 0x18)
        if kind == 0 and face < 6:
            block, pos = struct.unpack_from("<3i", s["hit"], 0x20), struct.unpack_from("<3f", s["hit"], 0x2C)
            axis = (1, 2, 0)[face // 2]
            side[face, abs(pos[axis] - block[axis] - face % 2) < 2e-3] += 1
    good, seen = sum(n for (_, ok), n in side.items() if ok), {f for f, ok in side if ok}
    ok = len(seen) >= 4 and good > 0.95 * side.total()
    add("HitResult", "face", 0x1C, ok, f"the hit lies on that side of the block in {good} of {side.total()} samples, {len(seen)} different sides. 0 down, 1 up, 2 north, 3 south, 4 west, 5 east")
    up = [struct.unpack_from("<f", s["ActorRotationComponent"])[0] for _, s in data if struct.unpack_from("<I", s["hit"], 0x18)[0] == 3]
    add("HitResult", "type", 0x18, ok and kinds[1] > 5 and len(up) > 5 and min(up) < -30, "0 block, 1 entity, 3 nothing: seen while looking at each")

    # keys against bits
    key = {k: np.array([k in s["keys"] for _, s in data]) for k in ("W", "A", "S", "D", "space", "shift", "ctrl")}
    names = {"space": "jump", "shift": "sneak", "ctrl": "sprint", "W": "forward", "S": "back", "A": "left", "D": "right"}
    flags = words("MoveInputComponent", 0)
    for k, name in names.items():
        best = max(range(32), key=lambda b: (round(overlap((flags >> b & 1).astype(bool), key[k]), 1), -b))
        v = overlap((flags >> best & 1).astype(bool), key[k])
        add("MoveInputFlag", name, 1 << best, v > 0.85 and weight[key[k]].sum() > 0.8, f"this bit of MoveInputComponent.flags matches the key {v:.0%} of the time it is down", "constant")
    good = all(r["status"] == "verified" for r in rows if r["owner"] == "MoveInputFlag")
    add("MoveInputComponent", "flags", 0, good, "its bits follow the movement keys")
    add("RawMoveInputComponent", "flags", 0, good and (words("RawMoveInputComponent", 0) == flags).mean() > 0.95, "same bits as MoveInputComponent.flags")
    want = {"W": (0, 1), "S": (0, -1), "A": (1, 0), "D": (-1, 0)}
    for part, at in (("MoveInputComponent", 0x24), ("RawMoveInputComponent", 0x10)):
        hit = Counter()
        for _, s in data:
            if len(s["keys"]) == 1 and s["keys"][0] in want:
                x, y = struct.unpack_from("<2f", s[part], at)
                hit[s["keys"][0], abs(x - want[s["keys"][0]][0]) + abs(y - want[s["keys"][0]][1]) < 0.01] += 1
        good = sum(n for (_, ok), n in hit.items() if ok)
        add(part, "move", at, all(hit[k, True] > 20 for k in want) and good > 0.85 * hit.total(), f"left is +x and forward is +y, right in {good} of {hit.total()} samples with one key down")

    # states
    ground = np.array([s["ground"] == b"\1" for _, s in data])
    step = np.array([struct.unpack_from("<6f", s["StateVectorComponent"]) for _, s in data])
    speed = np.hypot(step[:, 0] - step[:, 3], step[:, 2] - step[:, 5])
    bits = words("ActorDataFlagComponent", 0)
    v = overlap((bits >> 1 & 1).astype(bool), key["shift"] & ground)
    add("ActorDataFlag", "sneaking", 1 << 1, v > 0.85, f"on while shift is down, {v:.0%} overlap", "constant")
    on = (bits >> 3 & 1).astype(bool)
    fast = float((speed[on] > 0.2).mean()) if on.any() else 0
    add("ActorDataFlag", "sprinting", 1 << 3, weight[on].sum() > 0.8 and fast > 0.8 and not (on & key["shift"]).any(), f"faster than walking in {fast:.0%} of the samples where it is on, never on while sneaking", "constant")
    add("ActorDataFlagComponent", "flags", 0, all(r["status"] == "verified" for r in rows if r["owner"] == "ActorDataFlag"), "its bits follow sneaking and sprinting")
    able = words("MovementAbilitiesComponent", 4)
    fly = (able & 1).astype(bool)
    still = fly & ~key["space"] & ~key["shift"]
    level = float((abs(step[still, 1] - step[still, 4]) < 0.05).mean()) if still.any() else 0
    add("MovementAbility", "flying", 1, weight[fly].sum() > 1 and level > 0.8 and (fly & ground).mean() < 0.02, f"in the air without falling in {level:.0%} of the samples where it is on", "constant")
    add("MovementAbilitiesComponent", "flags", 4, rows[-1]["status"] == "verified", "its first bit follows flying")

    # camera
    modes = Counter(view(s) for _, s in data)
    add("LevelRendererPlayer", "cameraPos", 0x600 + CAMERA, min(modes[m] for m in ("first", "behind", "front")) > 5, "at the eyes in first person, and straight behind or in front of the player in the other two views")
    return rows


def record(game, im, atlas, out, seconds, log=print):
    folder = Path(out) / "recordings"
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / time.strftime("%Y%m%d-%H%M%S.jsonl")
    try:
        recorder = Recorder(im, game, atlas["entries"])
    except (TypeError, ValueError, IndexError, struct.error):
        raise SystemExit("Join a world first, then run this again.")
    recorder.run(file, seconds, log)
    return file
