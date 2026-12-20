"""Check results against the running game. Uses ReadProcessMemory only: nothing is hooked, patched or injected."""
import ctypes as C
import struct
import subprocess
import sys
from ctypes import wintypes as W

from .image import Image

k = C.WinDLL("kernel32", use_last_error=True)
k.OpenProcess.restype = W.HANDLE
k.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
k.ReadProcessMemory.argtypes = [W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t)]
ps = C.WinDLL("psapi", use_last_error=True)
ps.EnumProcessModulesEx.argtypes = [W.HANDLE, C.c_void_p, W.DWORD, C.POINTER(W.DWORD), W.DWORD]
ps.GetModuleFileNameExW.argtypes = [W.HANDLE, C.c_void_p, W.LPWSTR, W.DWORD]


class Live:
    def __init__(self, pid=None):
        if pid is None:
            o = subprocess.run(["tasklist", "/fi", "imagename eq Minecraft.Windows.exe", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout
            if "Minecraft" not in o:
                raise SystemExit("Minecraft is not running")
            pid = int(o.splitlines()[0].split('","')[1])
        self.pid = pid
        self.h = k.OpenProcess(0x0410, False, pid)
        if not self.h:
            raise OSError(f"OpenProcess failed: {C.get_last_error()}")
        arr, need = (C.c_void_p * 1024)(), W.DWORD()
        self.mods, self.paths = {}, {}
        if ps.EnumProcessModulesEx(self.h, arr, C.sizeof(arr), C.byref(need), 3):
            for m in arr[: need.value // 8]:
                b = C.create_unicode_buffer(512)
                ps.GetModuleFileNameExW(self.h, m, b, 512)
                name = b.value.split("\\")[-1]
                self.mods[name], self.paths[name] = m, b.value
        self.base = self.mods.get("Minecraft.Windows.exe")

    def read(self, a, n):
        b, got = C.create_string_buffer(n), C.c_size_t()
        ok = k.ReadProcessMemory(self.h, a, b, n, C.byref(got))
        return b.raw[: got.value] if ok else b""

    def u(self, a, f="<Q"):
        b = self.read(a, struct.calcsize(f))
        if len(b) != struct.calcsize(f):
            return None
        v = struct.unpack(f, b)
        return v[0] if len(v) == 1 else v

    def regions(self):
        """Committed private read/write memory."""
        class MBI(C.Structure):
            _fields_ = [("base", C.c_ulonglong), ("abase", C.c_ulonglong), ("aprot", W.DWORD), ("pad", W.DWORD),
                        ("size", C.c_ulonglong), ("state", W.DWORD), ("prot", W.DWORD), ("type", W.DWORD), ("pad2", W.DWORD)]
        k.VirtualQueryEx.argtypes = [W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t]
        m, a = MBI(), 0
        while k.VirtualQueryEx(self.h, a, C.byref(m), C.sizeof(m)):
            if m.state == 0x1000 and m.type == 0x20000 and m.prot in (4, 0x40):
                yield m.base, m.size
            a = m.base + m.size
            if a >= 0x7FFF00000000:
                break

    def scan(self, values, chunk=16 << 20):
        """Addresses of 8-byte aligned qwords equal to any of values: {value: [addresses]}."""
        import numpy as np
        vals, out = np.array(sorted(values), dtype=np.uint64), {v: [] for v in values}
        for base, size in self.regions():
            for o in range(0, size, chunk):
                b = self.read(base + o, min(chunk, size - o))
                if len(b) >= 8:
                    q = np.frombuffer(b, dtype="<u8", count=len(b) // 8)
                    for j in np.nonzero(np.isin(q, vals))[0]:
                        out[int(q[j])].append(base + o + 8 * int(j))
        return out

    def rva(self, p):
        return p - self.base if p and self.base and self.base <= p < self.base + 0x14A00000 else None


# Level -> system manager -> entity registry -> component pools. Confirmed by hand on 1.26.7101.0.
MANAGER, REGISTRY, POOLS = 0x360, 0x10, 0x98


def pools(game, level):
    """{component id: storage address} for a live Level, or {} when the path does not hold on this version."""
    u = game.u
    m = u(level + MANAGER)
    r = m and u(m + REGISTRY)
    v = r and u(r + POOLS, "<QQQ")
    if not v or not v[0] < v[1] <= v[2] or (v[1] - v[0]) % 32 or v[1] - v[0] > 32 * 20000:
        return {}
    d = game.read(v[0], v[1] - v[0])
    return {struct.unpack_from("<I", d, i + 8)[0]: struct.unpack_from("<Q", d, i + 16)[0] for i in range(0, len(d), 32)}


def running(scans):
    """(live game, its exe, the scan that was made from that exact exe)."""
    game = Live()
    path = game.paths["Minecraft.Windows.exe"]
    im = Image(path)
    atlas = next((s for s in scans if s["meta"]["sha256"] == im.sha256), None)
    if not atlas:
        sys.exit(f"The running game has not been scanned. Run: python -m atlas scan \"{path}\"")
    return game, im, atlas


def check(game, im, atlas, log=print):
    """Compare every component pool in the running game with the scan. Returns (agree, disagree)."""
    rows = {int(r["id"], 16): r for r in atlas["entries"] if r["kind"] == "component"}
    tick = next((int(r["rva"], 16) for r in atlas["entries"] if r["name"] == "Level::tick" and r.get("rva")), None)
    if tick is None:
        sys.exit("This scan has no Level::tick, so the live registry can't be reached.")
    _, start, _, fn = im.tables
    tables = {game.base + int(t) for t in start[fn == tick]}
    levels = [x for l in game.scan(tables).values() for x in l]
    good, bad, unknown = set(), {}, set()
    for lv in levels:
        for i, s in pools(game, lv).items():
            r = rows.get(i)
            t = game.rva(game.u(s) or 0)
            if not r or r["status"] != "verified" or t is None:
                unknown.add(i)
                continue
            from .catalog import element_size
            size = element_size(im, im.ptr(t))
            if size == r["size"]:
                good.add(r["name"])
            else:
                bad[r["name"]] = (r["size"], size)
    log(f"{len(levels)} live levels. {len(good)} components agree, {len(bad)} disagree, {len(unknown)} pools are not verified in the scan.")
    for n, v in sorted(bad.items()):
        log(f"  {n}: scan {v[0]}, game {v[1]}")
    if not good and not bad:
        log("Nothing to compare. Join a world first.")
    return good, bad
