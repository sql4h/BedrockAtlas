# BedrockAtlas

Finds offsets in Minecraft Bedrock for Windows and checks them before it gives them to you.

**Just want the offsets?** Download [`offsets.hpp`](results/1.26.7101.0/offsets.hpp) for 1.26.7101.0 (26.71) and include it in your project. There is also a [report](results/1.26.7101.0/REPORT.md) with the proof for each field, and everything as [JSON](results/1.26.7101.0/atlas.json).

For any other version, give the tool a `Minecraft.Windows.exe`. About a minute later you have the same three files. Offsets change with every game update, so use the ones for your exact version.

```
pip install -r requirements.txt
python -m atlas scan
```

```cpp
#include "offsets.hpp"

atlas::fn::GameMode_destroyBlock              // 0x3A9B670
atlas::sig::GameMode_destroyBlock             // "55 41 57 41 56 ..." matches exactly once
atlas::component::StateVectorComponent.id     // 0x1B5D5238
atlas::component::StateVectorComponent.size   // 0x24
atlas::global::Level                          // 0x139E3380, a pointer to the current level
atlas::field::LocalPlayer_GameMode            // 0xAE0
atlas::field::ClientInstance_viewMatrix       // 0x448
atlas::field::Attribute_current               // 0x7C, with atlas::constant::Attribute_healthId
atlas::packet::TextPacket                     // 9
```

Only verified results go in the header. Addresses are relative to the module base.

```cpp
auto base   = (uintptr_t)GetModuleHandleA(nullptr);
auto level  = *(uintptr_t*)(base + atlas::global::Level);
auto sender = *(uintptr_t*)(level + atlas::field::Level_packetSender);
auto setBlock = base + atlas::fn::BlockSource_setBlock;
```

A plain `scan` finds components, packets, systems, world settings and the functions the game still names. The results for 26.71 also used `--from` with 1.21.120, `live` and `record`, which is where the globals, most fields and the rest of the functions come from.

## What it finds

Results for 1.26.7101.0 (26.71), with names carried over from 1.21.120:

| Kind | Verified | Found | What you get |
|---|---|---|---|
| Components | 857 | 1268 | ID and size in bytes |
| Functions | 942 | 1717 | address, and a signature when a unique one exists |
| Packets | 244 | 244 | ID and class table |
| Systems | 150 | 175 | class table and its functions |
| Globals | 7 | 7 | fixed addresses to start from, with a signature when a unique one exists |
| Fields | 255 | 482 | offsets inside objects and components |
| Constants | 16 | 16 | item, game rule and chunk section size, health ID, and flag bits for input, sneaking, sprinting and flying |
| GameMode (break, use, attack, interact) | 5 | 17 | address and class table slot |
| BlockSource (getBlock, setBlock, getChunk, getExtraBlock) | 4 | 4 | address and class table slot |
| Packet sender (getPacketSender, send, sendToServer) | 3 | 3 | address and class table slot |

Fields include 45 world settings (difficulty, cheats, game version and more), rain and thunder, position, velocity, rotation, eye height, bounding box, health, actor type, IDs, hit result, inventory, items, view and projection matrix, screen size, block source, and pointers between 69 classes.

Every result says how it was proven. **Verified** means the checks for that kind agreed. **Likely** means a check is missing, so test it before you rely on it. Likely results are in `atlas.json` and `REPORT.md`.

## Commands

```
python -m atlas scan                          scan the installed game
python -m atlas scan game.exe                 scan any version
python -m atlas scan new.exe --from old.exe   also carry names over from an older version
python -m atlas live                          check the scan against the running game, find fields and globals
python -m atlas world                         show the seed, difficulty, weather, time, rules and the block you look at
python -m atlas record                        play through a short checklist to prove what only shows when it changes
python -m atlas record --weather              the same for rain and thunder
python -m atlas find GameMode                 search the results
python -m atlas diff 1.21.12020.0 1.26.7101.0 what changed between two scans
python -m atlas grade new.exe --from old.exe  measure how often carried names are right
```

Results go to `out/<version>/`. Use `--from` when you can: older builds still name thousands of functions that newer ones don't. 1.21.120 is the best source I have tried.

For `live`, scan your installed version first, then join a world. It only reads the game's memory. It does not inject, hook or change anything.

### World information

`world` prints the world name, seed, game mode, difficulty, cheats, weather, the block you look at, world type, spawn, time and all game rules. It reads what your own game already received, so it needs no operator rights and never opens a world file.

It can only show what the server sent. A server can send a wrong seed or none. It has been tested in a singleplayer world and on a Realm, not yet on other servers.

### Reading blocks

`atlas/blocks.py` reads any loaded block from memory without calling the game:

1. `BlockSource.chunkSource`, then `ChunkSource.chunks`: a linked list of next, previous, x, z, `LevelChunk`.
2. `LevelChunk.sections`, one `SubChunk` for every 16 blocks of height, starting at `BlockSource.minHeight`.
3. `SubChunk.blocks` is the storage. Slot `BlockStorage.bitsPerBlockSlot` of its class table returns the bits for each block. With 0 bits, the only `Block` is at +8.
4. Otherwise 32-bit words start at +8, each holding `32 / bits` whole numbers. The index is `x << 8 | z << 4 | y`, each from 0 to 15. The number picks a `Block` from the palette, which starts after the words at the next multiple of 8.
5. `Block.type`, then `BlockType.name`.

The name `minecraft:client_request_placeholder_block` means the server has not sent that section yet. `setBlock` on the client only changes what you see.

### Sending chat and packets

The tool never sends anything. It gives you what your own mod needs:

- `ClientInstanceScreenModel::sendChatMessage(this, text)` sends a message. It handles the new signed chat as well, which a `TextPacket` you build yourself does not. `this` is the screen model of an open chat screen, so hook `ChatScreenController::_sendChatMessage` to get one.
- `ChatScreenController::_sendChatMessage(this)` is the Enter key. Text that starts with `/` goes to `ChatScreenController::runCommand` (a name made up here), the rest to `sendChatMessage`.
- `PacketSender::send(this, packet)` sends any packet. The sender is at `ClientInstance.packetSender`, `Level.packetSender` and `LocalPlayer.packetSender`.

Servers have their own rules about automated chat, so check them first.

### Recording the weather

Run `record --weather` in your own singleplayer world with commands allowed, then `/weather rain`, `/weather thunder` and `/weather clear`, about 10 seconds apart. Turning cheats on disables achievements for that world for good, so use a throwaway one. You only need this once for each game version, and the offsets then work anywhere.

### The recording checklist

`record` beeps once for each step it has seen and three times at the end. Use the default controls for these keys.

Walk with W, A, S and D one at a time. Jump three times. Sneak. Sprint. Fly and land. Press 1 to 9. Look at four sides of a block, then at the sky. Go through all camera views. Hit a mob. Changing game mode is optional.

It notes only those keys and mouse clicks, only while Minecraft is the active window, and saves the recording in `out/recordings`.

## How it checks

- **Components:** the ID is a hash of the name. The size comes from running the component storage's own lookup code in a small emulator. On 26.71, 648 component sizes were compared with the running game and all 648 agreed.
- **Functions:** names come from debug text the compiler left in the game. A virtual function must also sit in a class table.
- **Packets:** the ID and the name are read from the packet's own class table.
- **Carried names:** functions are compared by the strings, components, calls and class tables they use, not by their bytes, so this works across compilers. To be verified, a match needs agreement inside the function, agreement outside it (its callers or its class table slot) and a score of at least 0.8.
- **Pointers between objects:** the pointer must lead to a known class in the running game, and the class's own code must use the same offset.
- **Values:** each one has to pass a test a wrong offset would fail. The view matrix must match the player's pitch and yaw, maximum health must be right for several kinds of mob, and a hit must lie on the line of sight. None of these offsets are saved in the tool, except the three that lead from Level to the entities.
- **Recording:** positions, flags and slots are compared with the keys that were down. The selected slot followed the number keys in 17 of 17 changes, and the previous position was right in 1188 of 1188 ticks.
- **Attack and interact:** both send an action number, and the game has its own list of what the numbers mean.
- **World settings:** the game keeps them in a list with their names next to the values, so each one is found by name. The clock must run at about 20 ticks a second.
- **Named settings:** the game's code for loading and saving a world uses a name and a `LevelData` offset together, so `scan` reads the pairs from the exe. On 26.71 all 45 held the right values in a running world, compared once with that world's save. 28 of those values were 0 or off, which is weaker evidence than the rest.
- **Blocks:** the functions are recognized by what their code does. The offsets are used to read thousands of blocks, which must match the server half of the game, and everyone on the ground must stand on one.
- **Chat:** the functions are followed from the code that signs chat messages and builds a `TextPacket`. `ClientInstance`, `Level` and `LocalPlayer` must hold the same sender, and all 42 places in the game that build a packet and ask for that sender use `send` or `sendToServer`.
- **Weather:** the client's rain and thunder must equal the server half's, sample by sample, while the weather changes.
- **Globals:** the address must hold a live object, and the game's code must load it.

How often are carried names right? `grade` hides one in five strings from the matcher, then uses them as the answers. From 1.21.120 to 26.71, 635 of 642 matches that passed the verified bar were right (98.9%). Of all matches, 1731 of 1800 were (96.2%).

## Limits

- Windows x64 only. Tested on 1.21.82, 1.21.93, 1.21.101, 1.21.114, 1.21.120 and 26.71.
- It can't name everything. A function with no debug text, in any version you give it, stays unnamed.
- Code can be copied into its callers by the compiler. A hook on a verified function only sees the calls that still go through it.
- 12 of the 17 GameMode names come from their position in the class table, so they are marked likely.
- The block and chat functions are found in 26.x builds only. 1.21.120 compiles the block functions differently and has no signed chat.
- Fields and globals are tested on 26.71 only. The globals still held after a game restart.
- Fields are found only for objects that exist while you run `live`. Run it again on other screens to find more; earlier results are kept.
- A class name on a field can also mean a subclass of that class.

## Tests

```
python -m unittest discover tests
```

Not affiliated with Mojang or Microsoft. No game files are included, so bring your own copy.

## License

[MIT](LICENSE)
