"""Fast read-only index of a Minecraft.Windows.exe. Every address is an RVA."""
import hashlib
import mmap
import re
import struct
from functools import cached_property

import capstone
import numpy as np
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_REG_RIP

STEP = 32 << 20


class Image:
    def __init__(self, path):
        self.path = str(path)
        self._f = open(path, "rb")
        self.d = d = mmap.mmap(self._f.fileno(), 0, access=mmap.ACCESS_READ)
        if d[:2] != b"MZ":
            raise ValueError(f"{path} is not a Windows executable")
        pe = struct.unpack_from("<I", d, 0x3C)[0]
        count, opt = struct.unpack_from("<H", d, pe + 6)[0], struct.unpack_from("<H", d, pe + 20)[0]
        self.base = struct.unpack_from("<Q", d, pe + 24 + 24)[0]
        self.sec = {}
        for i in range(count):
            name, vs, va, rs, rp = struct.unpack_from("<8sIIII", d, pe + 24 + opt + 40 * i)
            self.sec[name.rstrip(b"\0").decode("latin1")] = (va, vs, rp, min(rs, len(d) - rp))
        self.tva, _, self.trp, self.trs = self.sec[".text"]
        self.rva0, _, self.rrp, self.rrs = self.sec[".rdata"]
        self.text = np.frombuffer(d, dtype=np.uint8, count=self.trs, offset=self.trp)
        va, _, rp, rs = self.sec[".pdata"]
        p = np.frombuffer(d, dtype="<u4", count=rs // 12 * 3, offset=rp).reshape(-1, 3)
        self.pdata = p[p[:, 0] > 0]
        self.starts = self.pdata[:, 0].astype(np.int64)
        self._root = {}
        self.cs = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
        self.cs.detail = True

    @cached_property
    def sha256(self):
        return hashlib.sha256(self.d).hexdigest()

    # reading

    def off(self, rva):
        for va, _, rp, rs in self.sec.values():
            if va <= rva < va + rs:
                return rp + rva - va
        return None

    def read(self, rva, n):
        o = self.off(rva)
        return b"" if o is None else self.d[o:o + n]

    def ptr(self, rva):
        b = self.read(rva, 8)
        return struct.unpack("<Q", b)[0] - self.base if len(b) == 8 else -1

    def is_code(self, rva):
        return self.tva <= rva < self.tva + self.trs

    def ins(self, rva, size):
        return self.cs.disasm(self.read(rva, size), rva)

    # functions

    def entry(self, rva):
        i = int(np.searchsorted(self.starts, rva, side="right")) - 1
        return i if i >= 0 and rva < self.pdata[i][1] else None

    def root(self, rva):
        """Start of the function holding rva. Follows chained unwind info, so cold blocks map to their parent."""
        i = self.entry(rva)
        if i is None:
            return None
        if i in self._root:
            return self._root[i]
        start, unwind = int(self.pdata[i][0]), int(self.pdata[i][2])
        for _ in range(32):
            h = self.read(unwind & ~1, 4)
            if len(h) < 4 or not (h[0] >> 3) & 4:
                break
            parent = self.read((unwind & ~1) + 4 + 2 * ((h[2] + 1) & ~1), 12)
            if len(parent) < 12:
                break
            start, _, unwind = struct.unpack("<III", parent)
        self._root[i] = start
        return start

    @cached_property
    def roots(self):
        """Function start for every unwind entry, with cold blocks mapped to their parent."""
        raw = np.frombuffer(self.d, dtype=np.uint8)
        lo = min(v[0] for v in self.sec.values())
        delta = np.zeros(max(v[0] + v[3] for v in self.sec.values()) // 4096 + 2, dtype=np.int64)
        for va, _, rp, rs in self.sec.values():
            delta[va // 4096:(va + rs) // 4096 + 1] = rp - va
        start, unwind = self.starts.copy(), self.pdata[:, 2].astype(np.int64) & ~1
        todo = np.arange(len(start))
        for _ in range(32):
            o = unwind[todo] + delta[np.clip(unwind[todo] // 4096, 0, len(delta) - 1)]
            ok = (unwind[todo] >= lo) & (o + 4 < len(raw))
            todo, o = todo[ok], o[ok]
            chained = (raw[o] >> 3) & 4 != 0
            todo, o = todo[chained], o[chained]
            if not len(todo):
                break
            q = o + 4 + 2 * ((raw[o + 2].astype(np.int64) + 1) & ~1)
            u32 = lambda at: sum(raw[at + k].astype(np.int64) << (8 * k) for k in range(4))
            start[todo], unwind[todo] = u32(q), u32(q + 8) & ~1
        return start

    def roots_of(self, rvas):
        """Vectorised root(): -1 where an address is outside every known function."""
        rvas = np.asarray(rvas, dtype=np.int64)
        i = np.searchsorted(self.starts, rvas, side="right") - 1
        ok = (i >= 0) & (rvas < self.pdata[np.clip(i, 0, None), 1])
        return np.where(ok, self.roots[np.clip(i, 0, None)], -1)

    def size(self, rva):
        i = self.entry(rva)
        return int(self.pdata[i][1]) - rva if i is not None else 0x80

    # whole-file indexes

    @cached_property
    def leas(self):
        """(position, target) of every `lea reg, [rip+x]`, sorted by target."""
        pos = []
        for s in range(0, self.trs, STEP):
            t = self.text[s:s + STEP + 7]
            m = (t[2:-4] & 0xC7) == 5
            m &= t[1:-5] == 0x8D
            m &= (t[:-6] & 0xFB) == 0x48
            pos.append(np.nonzero(m)[0].astype(np.int64) + s)
        p = np.unique(np.concatenate(pos))
        return self._targets(p, 3)

    def global_loads(self, targets):
        """{address: [positions]} of every `mov reg64, [rip+x]` that reads one of the given addresses."""
        want, out = np.array(sorted(targets), dtype=np.int64), {t: [] for t in targets}
        for s in range(0, self.trs, STEP):
            t = self.text[s:s + STEP + 7]
            m = (t[2:-4] & 0xC7) == 5
            m &= t[1:-5] == 0x8B
            m &= (t[:-6] & 0xFB) == 0x48
            p, g = self._targets(np.nonzero(m)[0].astype(np.int64) + s, 3)
            for k in np.nonzero(np.isin(g, want))[0].tolist():
                if int(p[k]) not in out[int(g[k])]:
                    out[int(g[k])].append(int(p[k]))
        return out

    @cached_property
    def loads(self):
        """(position, target) of 16-byte loads from fixed addresses. Compilers copy short strings this way."""
        pos = []
        for s in range(0, self.trs, STEP):
            t = self.text[s:s + STEP + 7]
            m = (t[2:-4] & 0xC7) == 5
            m &= t[:-6] == 0x0F
            m &= (t[1:-5] == 0x10) | (t[1:-5] == 0x28) | (t[1:-5] == 0x6F)
            pos.append(np.nonzero(m)[0].astype(np.int64) + s)
        return self._targets(np.unique(np.concatenate(pos)), 3)

    @cached_property
    def tables(self):
        """(slot address, table start, slot number, function) for every class table, as four arrays."""
        a, t = self.pointers
        k = (t >= self.tva) & (t < self.tva + self.trs) & (a >= self.rva0) & (a < self.rva0 + self.rrs)
        a, t = a[k], t[k]
        o = np.argsort(a)
        a, t = a[o], t[o]
        new = np.ones(len(a), dtype=bool)
        new[1:] = np.diff(a) != 8
        new |= np.isin(a, self.leas[1])
        first = np.maximum.accumulate(np.where(new, np.arange(len(a)), 0))
        return a, a[first], np.arange(len(a)) - first, t

    @cached_property
    def calls(self):
        """(position, target) of every direct call or tail jump to a known function start, sorted by target."""
        pos = []
        for s in range(0, self.trs, STEP):
            t = self.text[s:s + STEP + 5]
            pos.append(np.nonzero((t[:-4] & 0xFE) == 0xE8)[0].astype(np.int64) + s)
        p, t = self._targets(np.unique(np.concatenate(pos)), 1)
        i = np.clip(np.searchsorted(self.starts, t), 0, len(self.starts) - 1)
        k = self.starts[i] == t
        return p[k], t[k]

    def _targets(self, p, at):
        p = p[p + at + 4 <= self.trs]
        b = [self.text[p + at + k].astype(np.int64) << (8 * k) for k in range(4)]
        disp = b[0] | b[1] | b[2] | b[3]
        disp -= (disp >> 31) << 32
        t = p + self.tva + at + 4 + disp
        o = np.argsort(t, kind="stable")
        return p[o] + self.tva, t[o]

    @staticmethod
    def _hits(index, rva):
        p, t = index
        a, b = np.searchsorted(t, rva, "left"), np.searchsorted(t, rva, "right")
        return [int(x) for x in p[a:b]]

    def lea_to(self, rva):
        return self._hits(self.leas, rva)

    def calls_to(self, rva):
        return self._hits(self.calls, rva)

    def constants(self, values):
        """{value: [positions]} for 32-bit constants anywhere in the code, at any alignment."""
        want = np.array(sorted(set(values)), dtype=np.uint32)
        lut = np.zeros(1 << 16, dtype=bool)
        lut[want & 0xFFFF] = True
        out = {int(v): [] for v in want}
        for al in range(4):
            x = np.frombuffer(self.d, dtype="<u4", count=(self.trs - al) // 4, offset=self.trp + al)
            for s in range(0, len(x), STEP // 4):
                part = x[s:s + STEP // 4]
                c = np.nonzero(lut[part & 0xFFFF])[0]
                v = part[c]
                i = np.clip(np.searchsorted(want, v), 0, len(want) - 1)
                k = want[i] == v
                for q, w in zip(c[k], v[k]):
                    out[int(w)].append(self.tva + al + 4 * (s + int(q)))
        return out

    @cached_property
    def pointers(self):
        """(address, target) of every 8-byte pointer into the image in .rdata and .data, sorted by target."""
        top = max(va + vs for va, vs, _, _ in self.sec.values())
        a, t = [], []
        for name in (".rdata", ".data"):
            va, _, rp, rs = self.sec[name]
            q = np.frombuffer(self.d, dtype="<u8", count=rs // 8, offset=rp)
            i = np.nonzero((q > self.base) & (q < self.base + top))[0]
            a.append(va + 8 * i.astype(np.int64))
            t.append((q[i] - np.uint64(self.base)).astype(np.int64))
        a, t = np.concatenate(a), np.concatenate(t)
        o = np.argsort(t, kind="stable")
        return a[o], t[o]

    def pointers_to(self, rva):
        return self._hits(self.pointers, rva)

    @cached_property
    def strings(self):
        """{text: rva} for printable strings of 4 or more characters in .rdata."""
        out = {}
        for m in re.finditer(rb"[\x20-\x7e]{4,}\x00", self.d[self.rrp:self.rrp + self.rrs]):
            out.setdefault(m.group()[:-1].decode(), self.rva0 + m.start())
        return out

    def string_at(self, rva, longest=400):
        m = re.match(rb"[\x20-\x7e]{4,}\x00", self.read(rva, longest))
        return m.group()[:-1].decode() if m else None

    # class tables

    def table(self, rva, limit=2000):
        """Function pointers from rva up to the first non-code entry."""
        out = []
        while len(out) < limit and self.is_code(p := self.ptr(rva + 8 * len(out))):
            out.append(p)
        return out

    def table_start(self, slot):
        """First entry of the class table holding slot: the nearest entry at or above it that code takes the address of."""
        t = self.leas[1]
        a = slot
        while True:
            i = np.searchsorted(t, a)
            if i < len(t) and t[i] == a:
                return a
            if not self.is_code(self.ptr(a - 8)):
                return a
            a -= 8

    # signatures

    def find(self, pattern, stop=2):
        rx = re.compile(b"".join(b"." if b is None else re.escape(bytes([b])) for b in pattern), re.S)
        out, pos, end = [], self.trp, self.trp + self.trs
        while len(out) < stop and (m := rx.search(self.d, pos, end)):
            out.append(m.start() - self.trp + self.tva)
            pos = m.start() + 1
        return out

    def pattern(self, rva, length=72):
        """Bytes from rva with addresses, branch targets and large offsets as wildcards. Stays inside the function."""
        pat = []
        for i in self.ins(rva, min(length + 16, self.size(rva))):
            b = list(i.bytes)
            for op in i.operands:
                if op.type == X86_OP_MEM and i.disp_size == 4:
                    b[i.disp_offset:i.disp_offset + 4] = [None] * 4
                if op.type == X86_OP_IMM and i.mnemonic[0] in "jc" and i.mnemonic != "cmp" and i.imm_size:
                    b[i.imm_offset:i.imm_offset + i.imm_size] = [None] * i.imm_size
            pat += b
            if len(pat) >= length or i.mnemonic in ("ret", "jmp"):
                break
        return pat

    def signatures(self, rvas, length=96):
        """{rva: shortest pattern that matches exactly once in .text}. Checks every function in one pass over the file."""
        pats = {r: self.pattern(r, length) for r in set(rvas)}
        words = {}
        for r, p in pats.items():
            for k in range(len(p) - 3):
                if None not in p[k:k + 4]:
                    words.setdefault(int.from_bytes(bytes(p[k:k + 4]), "little"), []).append((r, k))
        counts = self.count_constants(words)
        pick = {}
        for w, l in words.items():
            for r, k in l:
                if counts[w] and (r not in pick or counts[w] < pick[r][0]):
                    pick[r] = (counts[w], w, k)
        use = {w for n, w, _ in pick.values() if n <= 20000}
        hits = self.constants(use) if use else {}
        out = {}
        for r, (n, w, k) in pick.items():
            if w not in hits:
                continue
            live = np.array(hits[w], dtype=np.int64) - self.tva - k
            p = pats[r]
            live = live[(live >= 0) & (live + len(p) <= self.trs)]
            ends = {}
            for j, v in enumerate(p):
                if v is not None:
                    ok = self.text[live + j] == v
                    for x in live[~ok].tolist():
                        ends[x] = j
                    live = live[ok]
            if live.tolist() != [r - self.tva]:
                continue
            need = max([k + 3, 11] + list(ends.values()))
            cut = p[:need + 1]
            while cut and cut[-1] is None:
                cut.pop()
            out[r] = cut
        return out

    def count_constants(self, values):
        want = np.array(sorted(values), dtype=np.uint32)
        lut = np.zeros(1 << 16, dtype=bool)
        lut[want & 0xFFFF] = True
        n = np.zeros(len(want), dtype=np.int64)
        for al in range(4):
            x = np.frombuffer(self.d, dtype="<u4", count=(self.trs - al) // 4, offset=self.trp + al)
            for s in range(0, len(x), STEP // 4):
                v = x[s:s + STEP // 4]
                v = v[lut[v & 0xFFFF]]
                i = np.clip(np.searchsorted(want, v), 0, len(want) - 1)
                n += np.bincount(i[want[i] == v], minlength=len(want))
        return dict(zip(want.tolist(), n.tolist()))


def fmt(pattern):
    return " ".join("?" if b is None else f"{b:02X}" for b in pattern)


def parse(text):
    return [None if t.startswith("?") else int(t, 16) for t in text.split()]


def fnv(text):
    v = 2166136261
    for c in text.encode():
        v = ((v ^ c) * 16777619) & 0xFFFFFFFF
    return v
