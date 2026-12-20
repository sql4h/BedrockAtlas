"""Read entities and their components from the running game. Read only.

Layout of one component pool (EnTT, confirmed on 1.26.7101.0):
  +0x08 sparse pages, 2048 entries of 4 bytes each   +0x20 packed entity IDs   +0x50 value pages, 128 values each
"""
import struct

from .image import fnv
from .live import pools

INDEX, SPARSE, VALUES = 0x3FFFF, 2048, 128


class World:
    def __init__(self, game, level, sizes):
        self.game, self.level, self.sizes = game, level, sizes
        self.pools = pools(game, level)

    def entities(self, name):
        """Entity IDs that have this component."""
        s = self.pools.get(fnv(name))
        v = s and self.game.u(s + 0x20, "<QQ")
        if not v or v[1] - v[0] > 4 << 20:
            return []
        d = self.game.read(v[0], v[1] - v[0])
        ids = struct.unpack(f"<{len(d) // 4}I", d)
        return [e for e in ids if e >> 18 != 0x3FFF]  # removed entities stay in the list with this mark

    def address(self, entity, name):
        """Address of the component's value, 0 for a flag that is set, None when the entity does not have it."""
        u, s = self.game.u, self.pools.get(fnv(name))
        v = s and u(s + 8, "<QQ")
        i = entity & INDEX
        if not v or i // SPARSE >= (v[1] - v[0]) // 8:
            return None
        page = u(v[0] + 8 * (i // SPARSE))
        at = u(page + 4 * (i % SPARSE), "<I") if page else None
        if at is None or (at ^ entity) & ~INDEX:
            return None
        n, at = self.sizes[name], at & INDEX
        if not n:
            return 0
        values = u(s + 0x50)
        page = values and u(values + 8 * (at // VALUES))
        return page + n * (at % VALUES) if page else None

    def get(self, entity, name):
        """Bytes of the component, b"" for a flag that is set, None when the entity does not have it."""
        a = self.address(entity, name)
        return a if a is None else self.game.read(a, self.sizes[name]) if a else b""

    def has(self, entity):
        return [n for n in self.sizes if self.address(entity, n) is not None]
