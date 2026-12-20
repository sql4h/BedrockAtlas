# Handoff

State on 2026-12-20. The README covers what the tool does. This is for whoever works on it next.

## Files

| File | Job |
|---|---|
| `atlas/image.py` | fast index of the exe: functions, calls, strings, class tables, signatures |
| `atlas/catalog.py` | components, functions, packets, systems |
| `atlas/match.py` | carries names between versions, and `grade` |
| `atlas/gameplay.py` | the GameMode class table |
| `atlas/live.py` | reads the running game, compares component sizes |
| `atlas/fields.py` | pointers between live objects |
| `atlas/values.py` | position, health, camera, inventory and globals, each with its own test |
| `atlas/info.py` | world settings, game rules and clock from the client's Level |
| `atlas/saved.py` | named `LevelData` offsets from the code that loads or saves a world |
| `atlas/weather.py` | the weather recording, and what it proves |
| `atlas/blocks.py` | `getBlock`, `setBlock` and the block reader |
| `atlas/chat.py` | chat functions and the packet sender |
| `atlas/record.py` | the guided recording, and what it proves |
| `atlas/world.py` | reads any component of any entity |
| `atlas/output.py` | JSON, header, report, diff |

## Things that cost time

- Component IDs are FNV-1a 32 of the name. Clang builds (26.x) hash `Name`, MSVC builds (1.21.x) hash `struct Name` or `class Name`.
- Matching on strings and calls alone looks right but isn't enough. 26.71 folded `StartGamePacket`'s write code into a much larger function, strings included. That is why verified needs proof from outside the function.
- `Level::tick` is shared by the client and server levels. A hook has to check which class table the object has.
- GameMode slots move. 1.21.114 and later have `useItemAsAttack`, which pushes `useItemOn` and everything after it down by one.
- Objects can hold a second class table part way in (ClientInstance has one at +0xA0). Offsets are only useful from the start of the object.
- Sibling classes have similar tables. Names are only copied to a similar table for classes already seen as a base of two or more.
- Scanning needs about 1 GB of free RAM for each build. With less than 5 GB free it indexes one build at a time.
- Most player and actor values are in components now, not in the Actor object.
- Attribute records hold two copies of min, max and value: starting first, current second. They are equal until something is hurt, so `live` needs a hurt mob nearby to verify health.
- The component entity list keeps removed entities, marked with 0x3FFF in the top 14 bits.
- On the client, the old time field (LevelData +0x330) does not match the server. The real time is in the world clock list at LevelData +0x360.
- One entry in the list of world settings has a hash but no name, and the name bytes are leftover junk. Names are checked against their FNV-1 64 hash (not FNV-1a) instead of rejecting the list.
- `LevelData` on the client has rain and timer fields too, but they are never updated. The weather a player sees is in `Dimension->Weather`.
- The server does not tell clients about thunder while it is dry. `weather.py` leaves those samples out.
- Clang builds are read from the loading code (name, then store), MSVC builds from the saving code (load, then name). Name lengths can sit in a register that was set much earlier.
- Anything that follows a linked list needs a hard limit. Data that only looks like a list can lead in circles, and `live` hung on that once.
- `/setblock` and `/fill` are good ways in: their message texts are in the exe and they call the real functions.
- `out/cache` holds indexes and matches. Raise `VERSION` in `match.py` when the matcher changes.

## Path to the player on 26.71

Confirmed by hand in the running game:

- ClientInstance +0x1E0 -> +0xE0 -> +0x40 = Level
- Level +0x360 -> +0x10 = EntityRegistry, component pools at +0x98
- `ActorOwnerComponent` holds the LocalPlayer pointer
- `StateVectorComponent` position is the eyes. Feet are the bottom of the AABB.

The global `Level` pointer skips the first step. The tool uses the Level part (`live.py`). If it breaks in a new version, `live` will say there is nothing to compare.

## Next

1. `getBlock` and chat on 1.21.x builds. Both are found on 26.x only.
   `TextPacket::createChat` is still likely: its arguments were read from one call.
2. Longer pointer paths, so ClientInstance to Level is found automatically.
3. The real game mode. `ActorGameTypeComponent` stays 5 (world default) when the default changes. The GameMode object is replaced at that moment, so read `LocalPlayer->GameMode` again each time.
4. Dimension: needs a trip to the Nether while recording.
5. Run `world` on a server that is not a Realm (a Realm works, checked 2026-12-20).
6. Test on a second 26.x build.
