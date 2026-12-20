"""Fast checks. The ones that need a game file are skipped when it has not been scanned.

  python -m unittest discover tests
"""
import json
import struct
import unittest
import tempfile
from pathlib import Path

from atlas.image import fmt, fnv, parse
from atlas import weather
from atlas.blocks import Blocks, chunk_map
from atlas.__main__ import is_live
from atlas.chat import steps
from atlas.info import hashed, properties
from atlas.saved import stores, whole
from atlas.match import solid
from atlas.output import diff, header, ident

OUT = Path(__file__).parent.parent / "out"
# Sizes read from live memory on 1.26.7101.0, separately from the scanner.
LIVE = {"StateVectorComponent": 0x24, "ActorRotationComponent": 0x10, "ActorHeadRotationComponent": 8, "MoveInputComponent": 0x64,
        "RawMoveInputComponent": 0x18, "OnGroundFlagComponent": 0, "AABBShapeComponent": 0x20, "MaxAutoStepComponent": 4,
        "SneakingComponent": 4, "MovementSpeedComponent": 4, "AbilitiesComponent": 0x5B8, "ActorEquipmentComponent": 0x10, "SubBBsComponent": 0x18}


class Units(unittest.TestCase):
    def test_hash(self):
        self.assertEqual(fnv("StateVectorComponent"), 0x1B5D5238)
        self.assertEqual(fnv("struct StateVectorComponent"), 0x0EC93C91)

    def test_pattern_text(self):
        self.assertEqual(fmt(parse("48 8B ? 05")), "48 8B ? 05")

    def test_names(self):
        self.assertEqual(ident("GameMode::~GameMode"), "GameMode_dtor_GameMode")
        self.assertFalse(ident("3D::x")[0].isdigit())

    def test_header_has_only_verified(self):
        rows = [{"name": n, "kind": "function", "rva": "0x10", "status": s} for n, s in (("A::good", "verified"), ("A::guess", "likely"))]
        h = header({"version": "1", "sha256": "x"}, rows)
        self.assertIn("A_good", h)
        self.assertNotIn("A_guess", h)

    def test_moved_code_is_not_verified(self):
        m = lambda e, s=0.9: {"evidence": e, "score": s}
        self.assertFalse(solid(m("os")))
        self.assertFalse(solid(m("i")))
        self.assertFalse(solid(m("ios", 0.5)))
        self.assertTrue(solid(m("ios")))

    def test_header_skips_names_compilers_refuse(self):
        self.assertNotIn("x" * 201, header({"version": "1", "sha256": "x"}, [{"name": "x" * 201, "kind": "function", "rva": "0x10", "status": "verified"}]))

    def test_same_field_twice_gets_two_names(self):
        f = lambda off: {"name": "A->B", "kind": "field", "owner": "A", "target": "B", "offset": off, "status": "verified"}
        self.assertIn("A_B = 0x8;", header({"version": "1", "sha256": "x"}, [f("0x8")]))
        h = header({"version": "1", "sha256": "x"}, [f("0x8"), f("0x10")])
        self.assertIn("A_B_0x8 = 0x8;", h)
        self.assertIn("A_B_0x10 = 0x10;", h)

    def test_diff(self):
        mk = lambda v, size: {"meta": {"version": v}, "entries": [{"name": "X", "kind": "component", "size": size}]}
        self.assertIn("`X` size 4 -> 8", diff(mk("1", 4), mk("2", 8)))


class FakeGame:
    """A bit of made-up memory."""
    def __init__(self, size):
        self.b = bytearray(size)

    def read(self, a, n):
        a -= 0x100000
        return bytes(self.b[a:a + n]) if 0 <= a and a + n <= len(self.b) else b""

    def u(self, a, f="<Q"):
        b = self.read(a, struct.calcsize(f))
        v = struct.unpack(f, b) if len(b) == struct.calcsize(f) else None
        return v and (v[0] if len(v) == 1 else v)

    def put(self, a, f, *v):
        struct.pack_into(f, self.b, a - 0x100000, *v)


class WorldInfo(unittest.TestCase):
    def settings(self):
        g, head = FakeGame(0x1000), 0x100000
        nodes = [head, 0x100100, 0x100200]
        for a, b in zip(nodes, nodes[1:] + [head]):
            g.put(a, "<Q", b)
        for a, name, value in ((0x100100, b"seed", -5), (0x100200, b"gameType", 1)):
            g.put(a + 0x10, "<Q16sQQ", hashed(name.decode()), name, len(name), 15)
            g.put(a + 0x48, "<q", value)
        return g, head

    def test_settings_are_read_by_name(self):
        g, head = self.settings()
        p = properties(g, head, 2)
        self.assertEqual(struct.unpack_from("<q", p["seed"])[0], -5)
        self.assertEqual(struct.unpack_from("<i", p["gameType"])[0], 1)

    def test_a_setting_without_a_name_does_not_hide_the_rest(self):
        g, head = self.settings()
        g.put(0x100200 + 0x18, "<4Q", 0x7FF712345678, 17, 2, 2499670966880)  # what the game leaves there
        self.assertEqual(struct.unpack_from("<q", properties(g, head, 2)["seed"])[0], -5)

    def test_names_have_to_match_their_hash(self):
        self.assertEqual(hashed("seed"), 0x92EB667EA331F1E6)
        g, head = self.settings()
        g.put(0x100100 + 0x10, "<Q", 1)
        self.assertNotIn("seed", properties(g, head, 2))

    def test_a_list_that_does_not_add_up_is_refused(self):
        g, head = self.settings()
        self.assertEqual(properties(g, head, 3), {})


class FakeImage:
    """Just enough of an exe to run the world settings reader on a few instructions."""
    def __init__(self, code, texts):
        import capstone
        self.code, self.texts = code, texts
        self.cs = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
        self.cs.detail = True

    def size(self, f):
        return len(self.code)

    def ins(self, f, size):
        return self.cs.disasm(self.code, f)

    def reg_name(self, r):
        return self.cs.reg_name(r)

    def read(self, rva, n):
        return self.texts.get(rva, b"").ljust(n, b"\0")


class WorldSettings(unittest.TestCase):
    def test_small_registers_belong_to_the_full_one(self):
        for small, full in (("bl", "rbx"), ("ebx", "rbx"), ("r8d", "r8"), ("r15d", "r15"), ("eax", "rax"), ("al", "rax"), ("esi", "rsi"), ("sil", "rsi"), ("xmm2", "xmm2")):
            self.assertEqual(whole(small), full)

    def test_a_value_has_to_be_passed_on_with_its_name(self):
        lea = lambda at, target: bytes.fromhex("488d15") + struct.pack("<i", target - at - 7)
        a = bytes.fromhex("8b9990030000" "41b80a000000")  # mov ebx, [rcx+390h]; mov r8d, 10
        code = a + lea(0x1000 + len(a), 0x5000) + bytes.fromhex("448bc3")  # lea rdx, "Difficulty"; mov r8d, ebx
        self.assertEqual(stores(FakeImage(code, {0x5000: b"Difficulty"}), 0x1000), [("Difficulty", 0x390, 4)])
        other = code[:-3] + bytes.fromhex("4c8d442430")  # lea r8, [rsp+30h]: a text is passed on, not the value
        self.assertEqual(stores(FakeImage(other, {0x5000: b"Difficulty"}), 0x1000), [])
        self.assertEqual(stores(FakeImage(code, {0x5000: b"Difficult"}), 0x1000), [])  # wrong length


class Weather(unittest.TestCase):
    def recording(self, client):
        """Rain alone, then a storm. client(rain, thunder) gives the client's values."""
        up, flat = [k / 50 for k in range(51)], [1.0] * 5
        rain = up + flat + up[::-1] + [0.0] * 5 + up + flat + up[::-1]
        storm = [0.0] * 112 + up + flat + up[::-1]
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        was = [0.0, 0.0]
        with f:
            for t, now in enumerate(zip(rain, storm)):
                after = (rain + [0.0])[t + 1], (storm + [0.0])[t + 1]
                goal = [float(b > a or a == b == 1) for a, b in zip(now, after)]
                r, l = client(*now)
                b = struct.pack("<12x6f", was[0], r, goal[0], was[1], l, goal[1]).ljust(0x100, b"\0")
                f.write(json.dumps({"t": t, "+10": b.hex(), "rain": now[0], "lightning": now[1]}) + "\n")
                was = list(now)
        self.addCleanup(Path(f.name).unlink)
        return weather.prove(f.name)

    def test_rain_and_thunder_are_told_apart(self):
        rows = {r["name"]: r["offset"] for r in self.recording(lambda r, l: (r, l))}
        self.assertEqual((rows["Weather.rainLevel"], rows["Weather.lightningLevel"], rows["Dimension->Weather"]), ("0x10", "0x1C", "0x10"))

    def test_values_that_do_not_follow_the_server_prove_nothing(self):
        self.assertEqual(self.recording(lambda r, l: (r / 2, l / 2)), [])


class BlockReader(unittest.TestCase):
    def reader(self, bits, places):
        """A reader with one section, where places is {(x, y, z): palette number}."""
        each = 32 // bits
        words, palette = [0] * -(-4096 // each), (8 + 4 * -(-4096 // each) + 7) // 8 * 8
        for (x, y, z), n in places.items():
            i = x * 256 + z * 16 + y
            words[i // each] |= n << i % each * bits
        d = bytearray(palette + (8 << bits))
        struct.pack_into(f"<{len(words)}I", d, 8, *words)
        struct.pack_into(f"<{1 << bits}Q", d, palette, *(0x1000 + n for n in range(1 << bits)))
        b = Blocks.__new__(Blocks)
        b.low, b.high, b.chunks, b.sections = -64, 320, {(-1, 0): 1}, {(1, 4): (bits, palette, bytes(d)), (1, 5): None, (1, 6): (0, 0, struct.pack("<Q", 0x77))}
        return b

    def test_every_packing_size(self):
        for bits in (1, 2, 3, 4, 5, 6, 8, 16):
            top = (1 << bits) - 1
            b = self.reader(bits, {(0, 0, 0): top, (15, 15, 15): top, (1, 2, 3): 1})
            self.assertEqual([b.get(-16, 0, 0) - 0x1000, b.get(-1, 15, 15) - 0x1000, b.get(-15, 2, 3) - 0x1000, b.get(-13, 2, 1) - 0x1000], [top, top, 1, 0], bits)

    def test_places_without_a_block(self):
        b = self.reader(4, {})
        self.assertIsNone(b.get(0, 0, 0))  # chunk not loaded
        self.assertIsNone(b.get(-1, 320, 0))  # above the world
        self.assertIsNone(b.get(-1, 16, 0))  # no storage
        self.assertEqual(b.get(-1, 40, 0), 0x77)  # a section of one block

    def test_a_list_that_goes_in_circles_ends(self):
        g = FakeGame(0x1000)
        g.put(0x100010, "<QQ", 0x100100, 5000)
        for a, n in ((0x100100, 0x100200), (0x100200, 0x100300), (0x100300, 0x100200)):
            g.put(a, "<Q", n)
        self.assertLess(len(chunk_map(g, 0x100000, 0x10)), 5000)


class Chat(unittest.TestCase):
    def test_steps_keep_the_order_of_the_code(self):
        code = bytes.fromhex("80382f" "488b4020" "ff5500" "e800000000")  # cmp byte [rax], '/'; mov rax, [rax+20h]; call [rbp]; call next
        self.assertEqual(steps(FakeImage(code, {}), 0x1000), [("compare", ord("/")), ("virtual", 0x20), ("call", 0x1000 + len(code))])

    def test_live_functions_survive_a_new_scan(self):
        self.assertTrue(is_live({"kind": "gameplay", "live": True}))
        self.assertFalse(is_live({"kind": "gameplay"}))


class Recordings(unittest.TestCase):
    def test_everything_in_a_finished_recording_is_proven(self):
        files = sorted((OUT / "recordings").glob("*.jsonl"), key=lambda p: p.stat().st_size)
        if not files:
            self.skipTest("no recording")
        from atlas.record import prove
        self.assertEqual([r["name"] for r in prove(files[-1]) if r["status"] != "verified"], [])


class Scans(unittest.TestCase):
    def scans(self):
        found = [json.loads(p.read_text("utf-8")) for p in OUT.glob("*/atlas.json")]
        if not found:
            self.skipTest("nothing scanned")
        return found

    def test_sizes_match_live_memory(self):
        for s in self.scans():
            if s["meta"]["version"] == "1.26.7101.0":
                got = {r["name"]: r["size"] for r in s["entries"] if r["kind"] == "component" and r["status"] == "verified"}
                for n, size in LIVE.items():
                    self.assertEqual(got.get(n), size, n)

    def test_every_version_has_the_basics(self):
        for s in self.scans():
            rows = {(r["kind"], r["name"]): r for r in s["entries"]}
            with self.subTest(s["meta"]["version"]):
                self.assertEqual(rows["component", "StateVectorComponent"]["size"], 0x24)
                self.assertEqual(rows["packet", "TextPacket"]["id"], 9)
                self.assertEqual(rows["packet", "PlayerAuthInputPacket"]["id"], 144)

    def test_known_fields(self):
        """Worked out by hand on 1.26.7101.0 before the field finder existed."""
        for s in self.scans():
            got = {(r["name"], r["offset"]) for r in s["entries"] if r["kind"] == "field" and r["status"] == "verified"}
            if s["meta"]["version"] == "1.26.7101.0" and got:
                for k in (("LocalPlayer->GameMode", "0xAE0"), ("LocalPlayer->ClientInstance", "0xDB0"), ("LocalPlayer->Level", "0x200"), ("GameMode->Player", "0x8"),
                          ("Attribute.current", "0x7C"), ("ClientInstance.viewMatrix", "0x448"), ("ItemStack.count", "0x22")):
                    self.assertIn(k, got)

    def test_packet_ids_are_unique(self):
        for s in self.scans():
            ids = [r["id"] for r in s["entries"] if r["kind"] == "packet" and r["status"] == "verified"]
            self.assertEqual(len(ids), len(set(ids)))


if __name__ == "__main__":
    unittest.main()
