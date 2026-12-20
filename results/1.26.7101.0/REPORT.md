# Minecraft 1.26.7101.0

SHA-256 `8d9be19a58716ce402234cb84feafcc87ff34ba4264506ef08e80f699df8cdad`, scanned in 62 s.

| Kind | Verified | Likely | Not found |
|---|---|---|---|
| gameplay | 12 | 12 | 0 |
| global | 7 | 0 | 0 |
| field | 255 | 227 | 0 |
| constant | 16 | 0 | 0 |
| component | 857 | 411 | 0 |
| function | 942 | 775 | 0 |
| packet | 244 | 0 | 0 |
| system | 150 | 25 | 0 |

**Verified** means the tool's checks for that kind agreed. **Likely** means one is missing: test it before you rely on it.

## Breaking, placing, attacking and blocks

| Function | RVA | Slot | Status | Proof |
|---|---|---|---|---|
| `GameMode::~GameMode` | `0x3AA5E90` | 0 | likely | name comes from its position in the class table |
| `GameMode::startDestroyBlock` | `0x3A9ADE0` | 1 | likely | name comes from its position in the class table |
| `GameMode::destroyBlock` | `0x3A9B670` | 2 | verified | named by a string in the older build, table matched on 17 slots |
| `GameMode::continueDestroyBlock` | `0x3A9BA90` | 3 | verified | named by a string in the older build, table matched on 17 slots |
| `GameMode::stopDestroyBlock` | `0x3A9C5B0` | 4 | likely | name comes from its position in the class table |
| `GameMode::startBuildBlock` | `0x3A9C5F0` | 5 | likely | name comes from its position in the class table |
| `GameMode::buildBlock` | `0x3A9C620` | 6 | likely | name comes from its position in the class table |
| `GameMode::continueBuildBlock` | `0x3A9CDB0` | 7 | likely | name comes from its position in the class table |
| `GameMode::stopBuildBlock` | `0x3A9D770` | 8 | likely | name comes from its position in the class table |
| `GameMode::tick` | `0x3AA0520` | 9 | likely | name comes from its position in the class table |
| `GameMode::getPickRange` | `0x3A9FED0` | 10 | likely | name comes from its position in the class table |
| `GameMode::useItem` | `0x3A9F480` | 11 | likely | name comes from its position in the class table |
| `GameMode::useItemAsAttack` | `0x3A9FCE0` | 12 | likely | name comes from its position in the class table |
| `GameMode::useItemOn` | `0x3A9DCF0` | 13 | verified | named by a string in the older build, table matched on 17 slots |
| `GameMode::interact` | `0x3A99AA0` | 14 | verified | sends action 0, which the game's own list calls Interact |
| `GameMode::attack` | `0x3A9A7A0` | 15 | verified | sends action 1, which the game's own list calls Attack |
| `GameMode::releaseUsingItem` | `0x3A9FFF0` | 16 | likely | name comes from its position in the class table |
| `BlockSource::getBlock` | `0x3FE99C0` | 2 | verified | checks the height limits, gets the chunk from x/16 and z/16, then reads the section storage at x << 8, z << 4, y |
| `BlockSource::getExtraBlock` | `0x3FE9CA0` | 4 | verified | the same as getBlock with the second storage, which holds water inside other blocks |
| `BlockSource::getChunk` | `0x3FE8B90` | 42 | verified | getBlock calls this with x/16 and z/16 |
| `BlockSource::setBlock` | `0x3FE9E80` | 33 | verified | /setblock and /fill both call this with a position and a block, and it goes on to the sections of the chunk |
| `ClientInstance::getPacketSender` | `0x7997B00` | 264 | verified | sendChatMessage gets the sender here, and ClientInstance, the client Level and the LocalPlayer all hold this same object |
| `PacketSender::send` | `0x2B73780` | 2 | verified | used in 33 of 42 places that build a packet and ask for the sender, also by sendChatMessage |
| `PacketSender::sendToServer` | `0x2B73F50` | 4 | verified | send calls this on the client, and 9 places that build a packet call it directly |

## Global pointers

| Points at | RVA | Proof |
|---|---|---|
| `EntitlementManager` | `0x139DD4C0` | holds a live EntitlementManager, and 7 places in the code load it |
| `Level` | `0x139E3380` | holds a live Level, and 5 places in the code load it |
| `MinecraftGame` | `0x13AE3688` | holds a live MinecraftGame, and 6 places in the code load it |
| `OfferRepository` | `0x139E2328` | holds a live OfferRepository, and 7 places in the code load it |
| `ServiceClient` | `0x139F3FD0` | holds a live ServiceClient, and 19 places in the code load it |
| `Social::UserManager` | `0x139809E0` | holds a live Social::UserManager, and 28 places in the code load it |
| `mce::framebuilder::BgfxFrameBuilder` | `0x13985330` | holds a live mce::framebuilder::BgfxFrameBuilder, and 242 places in the code load it |

## Values

| Object | Offset | Field | Status | Proof |
|---|---|---|---|---|
| `ActorDataFlag` | `0x2` | `sneaking` | verified | on while shift is down, 100% overlap (recording) |
| `ActorDataFlag` | `0x8` | `sprinting` | verified | faster than walking in 94% of the samples where it is on, never on while sneaking (recording) |
| `Attribute` | `0x7` | `healthId` | verified | maximum health is right for 36 of 36 actors with 5 different values |
| `Attribute` | `0x88` | `sizeof` | verified | maximum health is right for 36 of 36 actors with 5 different values |
| `BlockStorage` | `0x7` | `bitsPerBlockSlot` | verified | returns the bits for each block in all 7 storage classes. blocks read this way: 8 of 8 mobs and players on the ground stand on one, and 15826 of 15826 match the server half of the game |
| `GameRule` | `0x118` | `sizeof` | verified | 40 records, each with a readable rule name and a known type |
| `ItemStack` | `0x98` | `sizeof` | verified | 36 records that all start with the same class table |
| `MoveInputFlag` | `0x4000` | `back` | verified | this bit of MoveInputComponent.flags matches the key 93% of the time it is down (recording) |
| `MoveInputFlag` | `0x2000` | `forward` | verified | this bit of MoveInputComponent.flags matches the key 91% of the time it is down (recording) |
| `MoveInputFlag` | `0x80` | `jump` | verified | this bit of MoveInputComponent.flags matches the key 93% of the time it is down (recording) |
| `MoveInputFlag` | `0x8000` | `left` | verified | this bit of MoveInputComponent.flags matches the key 92% of the time it is down (recording) |
| `MoveInputFlag` | `0x10000` | `right` | verified | this bit of MoveInputComponent.flags matches the key 88% of the time it is down (recording) |
| `MoveInputFlag` | `0x1` | `sneak` | verified | this bit of MoveInputComponent.flags matches the key 100% of the time it is down (recording) |
| `MoveInputFlag` | `0x100` | `sprint` | verified | this bit of MoveInputComponent.flags matches the key 92% of the time it is down (recording) |
| `MovementAbility` | `0x1` | `flying` | verified | in the air without falling in 97% of the samples where it is on (recording) |
| `SubChunk` | `0x68` | `sizeof` | verified | blocks read this way: 8 of 8 mobs and players on the ground stand on one, and 15826 of 15826 match the server half of the game |
| `AABBShapeComponent` | `0x1C` | `height` | verified | max minus min equals width and height for 59 of 59 actors |
| `AABBShapeComponent` | `0xC` | `max` | verified | max minus min equals width and height for 59 of 59 actors |
| `AABBShapeComponent` | `0x0` | `min` | verified | max minus min equals width and height for 59 of 59 actors |
| `AABBShapeComponent` | `0x18` | `width` | verified | max minus min equals width and height for 59 of 59 actors |
| `ActorDataFlagComponent` | `0x0` | `flags` | verified | its bits follow sneaking and sprinting (recording) |
| `ActorDefinitionIdentifierComponent` | `0x20` | `name` | verified | readable text for 59 actors |
| `ActorDefinitionIdentifierComponent` | `0x0` | `namespace` | verified | readable text for 59 actors |
| `ActorGameTypeComponent` | `0x0` | `gameMode` | likely | the component holds only this number. 5 means the world's default, so it does not change when the default does |
| `ActorRotationComponent` | `0x0` | `pitch` | verified | turns into the same view matrix the game uses |
| `ActorRotationComponent` | `0x4` | `yaw` | verified | turns into the same view matrix the game uses |
| `ActorTypeComponent` | `0x0` | `type` | verified | 12 type numbers, each used by one type name |
| `ActorUniqueIDComponent` | `0x0` | `id` | verified | 19 IDs exist in the client and the server level, with the same actor type |
| `Attribute` | `0x7C` | `current` | verified | maximum health is right for 36 of 36 actors with 5 different values. Below the maximum on 2 hurt actors, while the starting value is not |
| `Attribute` | `0x78` | `max` | verified | maximum health is right for 36 of 36 actors with 5 different values. Below the maximum on 2 hurt actors, while the starting value is not |
| `Attribute` | `0x74` | `min` | verified | maximum health is right for 36 of 36 actors with 5 different values. Below the maximum on 2 hurt actors, while the starting value is not |
| `AttributesComponent` | `0x0` | `ids` | verified | maximum health is right for 36 of 36 actors with 5 different values |
| `AttributesComponent` | `0x18` | `records` | verified | maximum health is right for 36 of 36 actors with 5 different values |
| `Block` | `0x68` | `type` | verified | blocks read this way: 8 of 8 mobs and players on the ground stand on one, and 15826 of 15826 match the server half of the game |
| `BlockSource` | `0x28` | `chunkSource` | verified | blocks read this way: 8 of 8 mobs and players on the ground stand on one, and 15826 of 15826 match the server half of the game |
| `BlockSource` | `0x38` | `maxHeight` | verified | blocks read this way: 8 of 8 mobs and players on the ground stand on one, and 15826 of 15826 match the server half of the game |
| `BlockSource` | `0x3A` | `minHeight` | verified | blocks read this way: 8 of 8 mobs and players on the ground stand on one, and 15826 of 15826 match the server half of the game |
| `BlockSourceComponent` | `0x0` | `blockSource` | verified | the player's Dimension points at the same object |
| `BlockType` | `0xF0` | `name` | verified | blocks read this way: 8 of 8 mobs and players on the ground stand on one, and 15826 of 15826 match the server half of the game |
| `ChunkSource` | `0x78` | `chunks` | verified | a list of 1913 chunks, each listed under its own position. blocks read this way: 8 of 8 mobs and players on the ground stand on one, and 15826 of 15826 match the server half of the game |
| `ClientInstance` | `0x4A0` | `cameraForward` | verified | matches the player's pitch and yaw |
| `ClientInstance` | `0x488` | `cameraRight` | verified | matches the player's pitch and yaw |
| `ClientInstance` | `0x494` | `cameraUp` | verified | matches the player's pitch and yaw |
| `ClientInstance` | `0x200` | `PacketSender` | verified | ClientInstance::getPacketSender returns it, and ClientInstance, the client Level and the LocalPlayer all hold this same object |
| `ClientInstance` | `0x340` | `screenSize` | verified | width and height equal the game window's |
| `ClientInstance` | `0x448` | `viewMatrix` | verified | all nine rotation numbers match the player's pitch and yaw. Rows are right, up and back, without the camera position |
| `ComponentPool` | `0x20` | `entities` | verified | reads correct values for the local player |
| `ComponentPool` | `0x8` | `sparse` | verified | reads correct values for the local player |
| `ComponentPool` | `0x50` | `values` | verified | reads correct values for the local player |
| `Dimension` | `0xF0` | `blockSource` | verified | same object as the player's BlockSourceComponent |
| `DimensionTypeComponent` | `0x0` | `dimension` | likely | the component holds only this number |
| `EntityRegistry` | `0x98` | `pools` | verified | the component pools are there: 522 of them, with the local player |
| `EntitySystems` | `0x10` | `registry` | verified | the component pools are there: 522 of them, with the local player |
| `GameRule` | `0x10` | `name` | verified | 40 records, each with a readable rule name and a known type |
| `GameRule` | `0x1` | `type` | verified | 40 records, each with a readable rule name and a known type |
| `GameRule` | `0x4` | `value` | verified | 3 of 3 rarely changed rules hold the game's normal value |
| `HitResult` | `0x20` | `blockPos` | verified | the hit position is on this block |
| `HitResult` | `0x1C` | `face` | verified | the hit lies on that side of the block in 5192 of 5275 samples, 5 different sides. 0 down, 1 up, 2 north, 3 south, 4 west, 5 east (recording) |
| `HitResult` | `0x2C` | `pos` | verified | lies on the player's line of sight |
| `HitResult` | `0xC` | `ray` | verified | start plus part of this is the hit position |
| `HitResult` | `0x0` | `start` | verified | equals the player's eyes |
| `HitResult` | `0x18` | `type` | verified | 0 block, 1 entity, 3 nothing: seen while looking at each (recording) |
| `HitResultComponent` | `0x0` | `wrapper` | verified | leads to a hit that lies on the player's line of sight |
| `HitResultWrapper` | `0x8` | `hit` | verified | leads to a hit that lies on the player's line of sight |
| `Inventory` | `0x198` | `items` | verified | 36 records that all start with the same class table |
| `Item` | `0xAA` | `id` | verified | dirt has ID 3, and every item has its own ID |
| `Item` | `0xA8` | `maxStackSize` | verified | 1, 16 or 64 for every item held |
| `Item` | `0xB0` | `name` | verified | readable item name in 24 of 24 used slots |
| `ItemStack` | `0x22` | `count` | verified | from 1 up to the stack limit in 24 used slots |
| `ItemStack` | `0x8` | `item` | verified | leads to an item with a readable name in 24 of 24 used slots |
| `Level` | `0x360` | `entitySystems` | verified | the component pools are there: 522 of them, with the local player |
| `Level` | `0x90` | `levelData` | verified | leads to a list of 11 settings the game labels by name, like seed, gameType and spawnPos |
| `Level` | `0x38` | `PacketSender` | verified | ClientInstance::getPacketSender returns it, and ClientInstance, the client Level and the LocalPlayer all hold this same object |
| `LevelChunk` | `0x78` | `pos` | verified | blocks read this way: 8 of 8 mobs and players on the ground stand on one, and 15826 of 15826 match the server half of the game |
| `LevelChunk` | `0x228` | `sections` | verified | blocks read this way: 8 of 8 mobs and players on the ground stand on one, and 15826 of 15826 match the server half of the game |
| `LevelData` | `0x3EC` | `allowAnonymousBlockDropsInEditorWorlds` | verified | the code that loads allowAnonymousBlockDropsInEditorWorlds and stores it here, 1 byte |
| `LevelData` | `0x551` | `bonusChestEnabled` | verified | the code that loads bonusChestEnabled and stores it here, 1 byte |
| `LevelData` | `0x552` | `bonusChestSpawned` | verified | the code that loads bonusChestSpawned and stores it here, 1 byte |
| `LevelData` | `0x554` | `CenterMapsToOrigin` | verified | the code that loads CenterMapsToOrigin and stores it here, 1 byte |
| `LevelData` | `0x4C8` | `cheatsEnabled` | verified | the code that loads cheatsEnabled and stores it here, 1 byte |
| `LevelData` | `0x360` | `clocks` | verified | runs at 20 ticks a second |
| `LevelData` | `0x4C9` | `commandsEnabled` | verified | the code that loads commandsEnabled and stores it here, 1 byte |
| `LevelData` | `0x4B2` | `ConfirmedPlatformLockedContent` | verified | the code that loads ConfirmedPlatformLockedContent and stores it here, 1 byte |
| `LevelData` | `0x330` | `currentTick` | verified | the code that loads currentTick and stores it here, 8 bytes |
| `LevelData` | `0x3C0` | `Difficulty` | verified | the code that loads Difficulty and stores it here, 4 bytes |
| `LevelData` | `0x3F6` | `editorLevelMigrationVersion` | verified | the code that loads editorLevelMigrationVersion and stores it here, 1 byte |
| `LevelData` | `0x3E8` | `editorWorldType` | verified | the code that loads editorWorldType and stores it here, 4 bytes |
| `LevelData` | `0x3F8` | `eduOffer` | verified | the code that loads eduOffer and stores it here, 4 bytes |
| `LevelData` | `0x4B0` | `educationFeaturesEnabled` | verified | the code that loads educationFeaturesEnabled and stores it here, 1 byte |
| `LevelData` | `0x3C4` | `ForceGameType` | verified | the code that loads ForceGameType and stores it here, 1 byte |
| `LevelData` | `0xB8` | `gameRules` | verified | 40 records, each with a readable rule name and a known type |
| `LevelData` | `0x3E4` | `hasBeenLoadedInCreative` | verified | the code that loads hasBeenLoadedInCreative and stores it here, 1 byte |
| `LevelData` | `0x4CB` | `hasLockedBehaviorPack` | verified | the code that loads hasLockedBehaviorPack and stores it here, 1 byte |
| `LevelData` | `0x4CC` | `hasLockedResourcePack` | verified | the code that loads hasLockedResourcePack and stores it here, 1 byte |
| `LevelData` | `0x55A` | `HasUncompleteWorldFileOnDisk` | verified | the code that loads HasUncompleteWorldFileOnDisk and stores it here, 1 byte |
| `LevelData` | `0x3F4` | `isCreatedInEditor` | verified | the code that loads isCreatedInEditor and stores it here, 1 byte |
| `LevelData` | `0x3F5` | `isExportedFromEditor` | verified | the code that loads isExportedFromEditor and stores it here, 1 byte |
| `LevelData` | `0x4CD` | `isFromLockedTemplate` | verified | the code that loads isFromLockedTemplate and stores it here, 1 byte |
| `LevelData` | `0x4CE` | `isRandomSeedAllowed` | verified | the code that loads isRandomSeedAllowed and stores it here, 1 byte |
| `LevelData` | `0x4B6` | `LANBroadcast` | verified | the code that loads LANBroadcast and stores it here, 1 byte |
| `LevelData` | `0x4B5` | `LANBroadcastIntent` | verified | the code that loads LANBroadcastIntent and stores it here, 1 byte |
| `LevelData` | `0x368` | `LastPlayed` | verified | the code that loads LastPlayed and stores it here, 8 bytes |
| `LevelData` | `0x2B0` | `levelName` | verified | the only text that is the same in the client and the server level, apart from versions |
| `LevelData` | `0x37C` | `lightningLevel` | verified | the code that loads lightningLevel and stores it here, 4 bytes |
| `LevelData` | `0x380` | `lightningTime` | verified | the code that loads lightningTime and stores it here, 4 bytes |
| `LevelData` | `0x33C` | `LimitedWorldOriginX` | verified | the code that loads LimitedWorldOriginX and stores it here, 4 bytes |
| `LevelData` | `0x340` | `LimitedWorldOriginY` | verified | the code that loads LimitedWorldOriginY and stores it here, 4 bytes |
| `LevelData` | `0x384` | `NetherScale` | verified | the code that loads NetherScale and stores it here, 4 bytes |
| `LevelData` | `0x310` | `NetworkVersion` | verified | the code that loads NetworkVersion and stores it here, 4 bytes |
| `LevelData` | `0x3C6` | `PlayerHasDied` | verified | the code that loads PlayerHasDied and stores it here, 1 byte |
| `LevelData` | `0x598` | `properties` | verified | a list of 11 settings the game labels by name, like seed, gameType and spawnPos |
| `LevelData` | `0x374` | `rainLevel` | verified | the code that loads rainLevel and stores it here, 4 bytes |
| `LevelData` | `0x378` | `rainTime` | verified | the code that loads rainTime and stores it here, 4 bytes |
| `LevelData` | `0x555` | `requiresCopiedPackRemovalCheck` | verified | the code that loads requiresCopiedPackRemovalCheck and stores it here, 1 byte |
| `LevelData` | `0x370` | `serverChunkTickRange` | verified | the code that loads serverChunkTickRange and stores it here, 4 bytes |
| `LevelData` | `0x3F0` | `serverEditorConnectionPolicy` | verified | the code that loads serverEditorConnectionPolicy and stores it here, 4 bytes |
| `LevelData` | `0x3C7` | `spawnMobs` | verified | the code that loads spawnMobs and stores it here, 1 byte |
| `LevelData` | `0x556` | `SpawnV1Villagers` | verified | the code that loads SpawnV1Villagers and stores it here, 1 byte |
| `LevelData` | `0x553` | `startWithMapEnabled` | verified | the code that loads startWithMapEnabled and stores it here, 1 byte |
| `LevelData` | `0x2D0` | `StorageVersion` | verified | the code that loads StorageVersion and stores it here, 4 bytes |
| `LevelData` | `0x4CA` | `texturePacksRequired` | verified | the code that loads texturePacksRequired and stores it here, 1 byte |
| `LevelData` | `0x348` | `Time` | verified | the code that loads Time and stores it here, 4 bytes |
| `LevelData` | `0x550` | `useMsaGamertagsOnly` | verified | the code that loads useMsaGamertagsOnly and stores it here, 1 byte |
| `LevelData` | `0x3E0` | `worldStartCount` | verified | the code that loads worldStartCount and stores it here, 4 bytes |
| `LevelProperty` | `0x18` | `name` | verified | readable name on every entry |
| `LevelProperty` | `0x0` | `next` | verified | walks the whole list and comes back to the start |
| `LevelProperty` | `0x48` | `value` | verified | game type and world type hold known values (1, 1) |
| `LevelRendererPlayer` | `0x618` | `cameraPos` | likely | equals the player's eyes, which is only true in first person |
| `LevelRendererPlayer` | `0x654` | `cameraPos` | verified | at the eyes in first person, and straight behind or in front of the player in the other two views (recording) |
| `LevelRendererPlayer` | `0xF58` | `projectionMatrix` | verified | shape matches the window's aspect ratio. Vertical field of view is 2 * atan(1 / m[5]) |
| `LocalPlayer` | `0x5F8` | `inventory` | verified | 36 records that all start with the same class table |
| `LocalPlayer` | `0x838` | `PacketSender` | verified | ClientInstance::getPacketSender returns it, and ClientInstance, the client Level and the LocalPlayer all hold this same object |
| `MoveInputComponent` | `0x0` | `flags` | verified | its bits follow the movement keys (recording) |
| `MoveInputComponent` | `0x24` | `move` | verified | left is +x and forward is +y, right in 1379 of 1500 samples with one key down (recording) |
| `MovementAbilitiesComponent` | `0x4` | `flags` | verified | its first bit follows flying (recording) |
| `OffsetsComponent` | `0x0` | `eyeHeight` | verified | equals player position minus the bottom of the bounding box |
| `Player` | `0xC00` | `name` | verified | the same text as in the player's UserEntityIdentifierComponent |
| `PlayerInventory` | `0xB8` | `container` | verified | 36 records that all start with the same class table |
| `PlayerInventory` | `0x10` | `selectedSlot` | verified | followed the number keys in 17 of 17 changes (recording) |
| `RawMoveInputComponent` | `0x0` | `flags` | verified | same bits as MoveInputComponent.flags (recording) |
| `RawMoveInputComponent` | `0x10` | `move` | verified | left is +x and forward is +y, right in 1379 of 1500 samples with one key down (recording) |
| `RuntimeIDComponent` | `0x0` | `id` | verified | different for every actor in a level |
| `StateVectorComponent` | `0x0` | `pos` | verified | sits in the middle of the bounding box for 59 of 59 actors |
| `StateVectorComponent` | `0xC` | `posPrev` | verified | equals the position one tick earlier in 1188 of 1188 ticks (recording) |
| `StateVectorComponent` | `0x18` | `velocity` | verified | vertical part is exactly one tick of gravity while standing |
| `SubChunk` | `0x30` | `blocks` | verified | blocks read this way: 8 of 8 mobs and players on the ground stand on one, and 15826 of 15826 match the server half of the game |
| `SubChunk` | `0x38` | `extraBlocks` | likely | getExtraBlock reads this one |
| `Weather` | `0x44` | `lightningLevel` | verified | equals the server's lightning level in 100% of the samples while the weather changes (recording) |
| `Weather` | `0x40` | `lightningLevelPrev` | verified | one step behind the current level in 100% of the changes (recording) |
| `Weather` | `0x48` | `lightningTarget` | verified | the level moves toward this in 100% of the changes (recording) |
| `Weather` | `0x38` | `rainLevel` | verified | equals the server's rain level in 100% of the samples while the weather changes (recording) |
| `Weather` | `0x34` | `rainLevelPrev` | verified | one step behind the current level in 100% of the changes (recording) |
| `Weather` | `0x3C` | `rainTarget` | verified | the level moves toward this in 100% of the changes (recording) |
| `WorldClock` | `0x8` | `name` | verified | readable name on every clock |
| `WorldClock` | `0x38` | `time` | verified | runs at 20 ticks a second |
| `WorldClockRegistry` | `0x20` | `clocks` | verified | runs at 20 ticks a second |

## Pointers between objects

| Object | Offset | Field | Status | Proof |
|---|---|---|---|---|
| `BlockSource` | `0x30` | `Dimension` | verified | seen in 12 of 24 live objects, used from this by 5 of the class's own functions |
| `BlockSource` | `0x20` | `Level` | verified | seen in 12 of 24 live objects, used from this by 4 of the class's own functions |
| `ClientInstance` | `0x1D0` | `MinecraftGame` | verified | seen in 1 of 1 live objects, used from this by 126 of the class's own functions |
| `ClientInstance` | `0xEB0` | `OptionRegistry` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `ClientInstance` | `0x608` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `ClientInstance` | `0xEA0` | `Social::User_generic` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `ContentManager` | `0x190` | `EntitlementManager` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `ContentManager` | `0x208` | `StorageManager::ContentHandler` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `CurrencyBalanceRefresher` | `0x10` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 4 of the class's own functions |
| `CurrencyPurchaser` | `0x8` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `DBChunkStorage` | `0x28` | `Dimension` | verified | seen in 1 of 1 live objects, used from this by 6 of the class's own functions |
| `DBChunkStorage` | `0x108` | `ExternalFileLevelStorage` | verified | seen in 1 of 1 live objects, used from this by 6 of the class's own functions |
| `DBChunkStorage` | `0x20` | `ServerLevel` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `Dimension` | `0xF0` | `BlockSource` | verified | seen in 2 of 2 live objects, used from this by 4 of the class's own functions |
| `Dimension` | `0xC0` | `Level` | verified | seen in 1 of 2 live objects, used from this by 19 of the class's own functions |
| `Dimension` | `0xC0` | `ServerLevel` | verified | seen in 1 of 2 live objects, used from this by 19 of the class's own functions |
| `Dimension` | `0x1E8` | `Weather` | verified | leads to the object whose rain and thunder follow the server (recording) |
| `DownloadStorageTracker` | `0x198` | `ResourcePackFileDownloaderManager` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `EntitlementCatalogOfferPurchaser` | `0x8` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `EntitlementInventoryVersionChecker` | `0x8` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `EntitlementManager` | `0x1B8` | `CurrencyBalanceRefresher` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `EntitlementManager` | `0x1C0` | `CurrencyPurchaser` | verified | seen in 1 of 1 live objects, used from this by 4 of the class's own functions |
| `EntitlementManager` | `0x1B0` | `EntitlementCatalogOfferPurchaser` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `EntitlementManager` | `0x38` | `EntitlementInventoryVersionChecker` | verified | seen in 1 of 1 live objects, used from this by 6 of the class's own functions |
| `EntitlementManager` | `0x1D8` | `EntitlementService` | verified | seen in 1 of 1 live objects, used from this by 6 of the class's own functions |
| `EntitlementManager` | `0x1C8` | `EntitlementSubmitItemRating` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `EntitlementManager` | `0x220` | `OneStore5x5Redeemer` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `EntitlementManager` | `0x1E0` | `PersonaRealmsRedeemer` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `EntitlementManager` | `0x1A8` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 8 of the class's own functions |
| `EntitlementManager` | `0x1F0` | `SessionStartRefresher` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `EntitlementManager` | `0x30` | `Social::UserManager` | verified | seen in 1 of 1 live objects, used from this by 5 of the class's own functions |
| `EntitlementManager` | `0x1D0` | `SubscriptionRedeemer` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `EntitlementManager` | `0x1E8` | `SubscriptionRefresher` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `EntitlementRefresher` | `0x8` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `EntitlementService` | `0x38` | `Bedrock::Services::entitlements::api::TransactionApi` | verified | seen in 1 of 1 live objects, used from this by 5 of the class's own functions |
| `EntitlementService` | `0x10` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `EntitlementSubmitItemRating` | `0x8` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `GameMode` | `0x8` | `Player` | verified | seen in 3 of 3 live objects, used from this by 41 of the class's own functions |
| `InGamePlayScreen` | `0x198` | `ClientInstance` | verified | seen in 1 of 1 live objects, used from this by 17 of the class's own functions |
| `InGamePlayScreen` | `0x180` | `MinecraftGame` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `JsonRpc::WebRtcComponent` | `0x8` | `SignalingService::Connection` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `LayoutServiceCache` | `0x930` | `CachingImageSource` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `LayoutServiceCache` | `0x928` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `LegacyClientNetworkHandler` | `0x60` | `ClientInstance` | verified | seen in 1 of 1 live objects, used from this by 124 of the class's own functions |
| `LegacyClientNetworkHandler` | `0x2E8` | `Level` | verified | seen in 1 of 1 live objects, used from this by 44 of the class's own functions |
| `LegacyClientNetworkHandler` | `0xC8` | `Level` | verified | seen in 1 of 1 live objects, used from this by 72 of the class's own functions |
| `LegacyClientNetworkHandler` | `0x1E8` | `ResourcePackFileDownloaderManager` | verified | seen in 1 of 1 live objects, used from this by 4 of the class's own functions |
| `Level` | `0x230` | `LegacyClientNetworkHandler` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `LevelRendererPlayer` | `0x980` | `BlockSource` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `LevelRendererPlayer` | `0x1168` | `ClientInstance` | verified | seen in 1 of 1 live objects, used from this by 8 of the class's own functions |
| `LevelRendererPlayer` | `0x990` | `Dimension` | verified | seen in 1 of 1 live objects, used from this by 5 of the class's own functions |
| `LocalHydratingLayoutServiceCache` | `0x18` | `LayoutServiceCache` | verified | seen in 1 of 1 live objects, used from this by 13 of the class's own functions |
| `LocalPlayer` | `0x6D0` | `BlockSource` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `LocalPlayer` | `0xDB0` | `ClientInstance` | verified | seen in 1 of 1 live objects, used from this by 29 of the class's own functions |
| `LocalPlayer` | `0x1F0` | `Dimension` | verified | seen in 1 of 1 live objects, used from this by 13 of the class's own functions |
| `LocalPlayer` | `0xAE0` | `GameMode` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `LocalPlayer` | `0x200` | `Level` | verified | seen in 1 of 1 live objects, used from this by 51 of the class's own functions |
| `MainMenu::DiscoveryDataFetchCondition` | `0x90` | `MinecraftGame` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `MinecraftGame` | `0x15C8` | `ContentManager` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `MinecraftGame` | `0x700` | `EntitlementManager` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `MinecraftGame` | `0x128` | `MinecraftGame` | verified | seen in 2 of 3 live objects, used from this by 1 of the class's own functions |
| `MinecraftGame` | `0x8` | `MinecraftGame` | verified | seen in 3 of 3 live objects, used from this by 171 of the class's own functions |
| `MinecraftGame` | `0xA50` | `OfferRepository` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `MinecraftGame` | `0x7A8` | `ResourcePackRepository` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `MinecraftGame` | `0x1570` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `MinecraftGame` | `0x768` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `MinecraftGame` | `0x900` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `MinecraftGame` | `0x7D0` | `SkinRepository` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `MinecraftGame` | `0x6C0` | `Social::UserManager` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `MinecraftGame` | `0x1978` | `StandardGameMultiplayerDisabledTextProvider` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `MinecraftGame` | `0x1530` | `ThirdPartyServerRepository` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `MinecraftGame` | `0x8D0` | `mce::framebuilder::BgfxFrameBuilder` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `OfferRepository` | `0x78` | `ClientInstance` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `OfferRepository` | `0x60` | `EntitlementManager` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `OfferRepository` | `0x1E0` | `PlatformOfferTransactionHandler` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `OfferRepository` | `0x1E8` | `PlatformSubscriptionTransactionHandler` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `OfferRepository` | `0x48` | `Social::UserManager` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `OfferRepository` | `0x1A8` | `StoreAdapter` | verified | seen in 1 of 1 live objects, used from this by 32 of the class's own functions |
| `OneStore5x5Redeemer` | `0x8` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `OreUI::RegisteredResourceHandler` | `0x68` | `ResourcePackRepository` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `OreUI::StructureResourceHandler` | `0x280` | `ClientInstance` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `Parties::PartyTravelManager` | `0x8` | `Parties::PartyTravelManager` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `PersonaRealmsRedeemer` | `0x8` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `PlatformOfferTransactionHandler` | `0x38` | `EntitlementManager` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `PlatformOfferTransactionHandler` | `0x10` | `StoreAdapter` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `PlatformSubscriptionTransactionHandler` | `0x38` | `EntitlementManager` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `PlatformSubscriptionTransactionHandler` | `0x10` | `StoreAdapter` | verified | seen in 1 of 1 live objects, used from this by 4 of the class's own functions |
| `Player` | `0x1F0` | `Dimension` | verified | seen in 2 of 2 live objects, used from this by 15 of the class's own functions |
| `Player` | `0x200` | `ServerLevel` | verified | seen in 2 of 2 live objects, used from this by 60 of the class's own functions |
| `Realms::RealmsMembersImpl` | `0x8` | `RealmsAPI` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `RealmsPaymentService` | `0x8` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 4 of the class's own functions |
| `ResourcePackFileDownloaderManager` | `0x28` | `DownloadStorageTracker` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `ServerLevel` | `0x230` | `ServerNetworkHandler` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `ServerNetworkHandler` | `0xA0` | `ServerLevel` | verified | seen in 1 of 1 live objects, used from this by 32 of the class's own functions |
| `ServiceClient` | `0x110` | `PersonaBackendProvider` | verified | seen in 7 of 7 live objects, used from this by 1 of the class's own functions |
| `ServiceClient` | `0x130` | `Social::UserManager` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `ServiceClient` | `0xC8` | `Social::UserManager` | verified | seen in 16 of 16 live objects, used from this by 1 of the class's own functions |
| `SessionStartRefresher` | `0x8` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `SkinRepository` | `0x98` | `EntitlementManager` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `SkinRepository` | `0x50` | `ResourcePackRepository` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `Social::GameCorePlatformIdentity` | `0x18` | `Social::User_generic` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `Social::GameInvitesListener` | `0x8` | `Social::GameInvitesListener` | verified | seen in 1 of 1 live objects, used from this by 11 of the class's own functions |
| `Social::MinecraftServiceIdentity` | `0x1C8` | `Social::AuthServiceApi` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `Social::MinecraftServiceIdentity` | `0x18` | `Social::User_generic` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `Social::MultiplayerXBL` | `0x2B0` | `Level` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `Social::MultiplayerXBL` | `0x618` | `Social::UserManager` | verified | seen in 1 of 1 live objects, used from this by 23 of the class's own functions |
| `Social::PlayFabSignInHandler_XBL` | `0x20` | `Social::XboxLiveIdentity` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `Social::User_generic` | `0x350` | `ClientInstance` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `Social::User_generic` | `0x510` | `OptionRegistry` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `Social::User_generic` | `0x348` | `Social::UserManager` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `StorageManager::ContentHandler` | `0x10` | `ContentAcquisition` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `StorageManager::ContentHandler` | `0x20` | `MinecraftGame` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `SubscriptionRedeemer` | `0x8` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |
| `SubscriptionRefresher` | `0x8` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 4 of the class's own functions |
| `ThirdPartyServerRepository` | `0xA0` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 3 of the class's own functions |
| `ThirdPartyServerRepository` | `0xA8` | `ServiceClient` | verified | seen in 1 of 1 live objects, used from this by 4 of the class's own functions |
| `TickingTextureStage` | `0x168` | `ClientInstance` | verified | seen in 1 of 1 live objects, used from this by 1 of the class's own functions |
| `UIScene` | `0x38` | `ClientInstance` | verified | seen in 4 of 4 live objects, used from this by 3 of the class's own functions |
| `mce::RenderStage` | `0x30` | `ClientInstance` | verified | seen in 1 of 1 live objects, used from this by 2 of the class's own functions |

## Movement components

| Component | ID | Size | Status |
|---|---|---|---|
| `AABBDimensionsComponent` | `0xDEFBA925` | 0x8 | verified |
| `AABBRelativeSizeUpdateComponent` | `0x615CEE62` | 0x30 | verified |
| `AABBShapeComponent` | `0xBAC1B3CF` | 0x20 | verified |
| `ActorChunkMoveFlagComponent` | `0x6AF81C07` | 0x0 | verified |
| `ActorDataJumpDurationComponent` | `0x5E1FD06D` | 0x1 | verified |
| `ActorHeadRotationComponent` | `0xBABE7211` | 0x8 | verified |
| `ActorLocalPlayerEntityMovedFlagComponent` | `0xE09D6AEF` | 0x0 | verified |
| `ActorMovementTickNeededComponent` | `0x94154CCE` | 0x0 | verified |
| `ActorRotationComponent` | `0x75DF36B7` | 0x10 | verified |
| `AirSpeedComponent` | `0x9B8F9061` | 0x4 | verified |
| `AutoClimbTravelFlagComponent` | `0x777A5678` | 0x0 | verified |
| `AutoStepRequestFlagComponent` | `0xBAA9695A` | 0x0 | verified |
| `BlockClimberComponent` | `0xDEC6D40F` | 0x0 | verified |
| `BlockMovementSlowdownAppliedComponent` | `0xE315E68E` | 0x1 | verified |
| `BlockMovementSlowdownImmunityComponent` | `0x8340EC7F` | 0x18 | verified |
| `BlockMovementSlowdownMultiplierComponent` | `0xF6091F58` | 0xC | verified |
| `BoatMovementComponent` | `0x9671BA31` | 0x14 | verified |
| `BreaksFallingBlocksFlagComponent` | `0xBEC43653` | 0x0 | verified |
| `CameraAimAssistRotationOverrideComponent` | `0x31A824ED` | 0x8 | verified |
| `CanAlwaysAutoStepFlagComponent` | `0x91E56036` | 0x0 | verified |
| `CanClimbComponent` | `0xFEB90BE9` | 0x0 | verified |
| `CanVehicleSprintFlagComponent` | `0x37364548` | 0x0 | verified |
| `ClimbingLadderBlockComponent` | `0xA09EEB16` | 0x8 | verified |
| `CurrentlyImmuneToFallDamageComponent` | `0xA89D24C8` | 0x0 | verified |
| `DashJumpFlagComponent` | `0x223D499A` | 0x0 | verified |
| `EntityRotationAlwaysFollowsHeadComponent` | `0x55E9BD42` | 0x0 | verified |
| `FallDamageResultComponent` | `0xC02D500F` | 0x10 | verified |
| `FallDistanceComponent` | `0xCE6B34F6` | 0x8 | verified |
| `FallFlyTicksComponent` | `0x488C0DF4` | 0x4 | verified |
| `FallingBlockFlagComponent` | `0x928AFDE` | 0x0 | verified |
| `FlopVelocityFactorComponent` | `0x8B3CF80B` | 0x8 | verified |
| `GameEventMovementTrackingComponent` | `0x966A4DD4` | 0x28 | verified |
| `GlidingCollisionDamageComponent` | `0x2E4577D` | 0x4 | verified |
| `GlidingTravelFlagComponent` | `0x27A011EE` | 0x0 | verified |
| `GroundTravelFlagComponent` | `0xE1CA9E6B` | 0x0 | verified |
| `HasAutoSteppedComponent` | `0x37C138FA` | 0x0 | verified |
| `HorseLandedOnGroundFlagComponent` | `0xB35E1CA1` | 0x0 | verified |
| `HorseWasOnGroundPreTravelComponent` | `0x8D506F49` | 0x0 | verified |
| `InterpolateMovementNeededComponent` | `0x91A67F13` | 0x0 | verified |
| `ItemInUseTicksDuringMovementComponent` | `0x9B80C0C9` | 0x0 | verified |
| `JumpControlComponent` | `0x2F50F705` | 0x58 | verified |
| `JumpFromGroundRequestComponent` | `0x4EA8C276` | 0x0 | verified |
| `JumpPendingScaleComponent` | `0x4BA3CA4D` | 0x4 | verified |
| `JumpRidingScaleComponent` | `0xFA484B91` | 0x4 | verified |
| `JumpTicksComponent` | `0xAC923948` | 0x4 | verified |
| `LavaSlimeJumpRequestComponent` | `0x18BA6395` | 0x0 | verified |
| `LocalMoveVelocityComponent` | `0x10257C61` | 0xC | verified |
| `LocalPlayerJumpRequestComponent` | `0xDA6293F1` | 0x0 | verified |
| `MakesLavaStepSoundComponent` | `0x754B25A` | 0x0 | verified |
| `MaxAutoStepComponent` | `0x9AAE5D7F` | 0x4 | verified |
| `MobBodyRotationComponent` | `0xD7F64BBA` | 0x8 | verified |
| `MobIsJumpingFlagComponent` | `0x8FD20E98` | 0x0 | verified |
| `MobJumpComponent` | `0xC52C8F78` | 0x14 | verified |
| `MobOnPlayerJumpRequestComponent` | `0x787C10F9` | 0x4 | verified |
| `MobRotationComponent` | `0x66E7134A` | 0x4 | verified |
| `MoveControlComponent` | `0x15AE4A44` | 0x30 | verified |
| `MoveInputComponent` | `0x18B1887` | 0x64 | verified |
| `MoveRequestComponent` | `0x4C8F7288` | 0x98 | verified |
| `MoveTowardsClosestSpaceFlagComponent` | `0xE387CDF4` | 0x0 | verified |
| `MovedOnSpawnComponent` | `0xC5413093` | 0x0 | verified |
| `MovementAbilitiesComponent` | `0x6DE78DC5` | 0x10 | verified |
| `MovementAttributesComponent` | `0xA795A68C` | 0x48 | verified |
| `MovementCorrectionTelemetryComponent` | `0x602D12F2` | 0x28 | verified |
| `MovementEffectsComponent` | `0x5C92321D` | 0x18 | verified |
| `MovementInterpolatorComponent` | `0x2BC1330` | 0x28 | verified |
| `MovementSoundComponent` | `0x387529D2` | 0x10 | verified |
| `MovementSpeedComponent` | `0x1268662E` | 0x4 | verified |
| `MovementWasCorrectedComponent` | `0x8A0C2797` | 0x10 | verified |
| `OnGroundFlagComponent` | `0xC29078A0` | 0x0 | verified |
| `OtherJumpRequestComponent` | `0xDCCA6EF9` | 0x0 | verified |
| `PermanentSkipMobAiStepComponent` | `0xBBCAEC57` | 0x0 | verified |
| `PostImpulseFallDamagePreventionComponent` | `0x84225779` | 0x1C | verified |
| `PowerJumpFlagComponent` | `0x706F184F` | 0x0 | verified |
| `PredictedMovementComponent` | `0x18513471` | 0x90 | verified |
| `QueuedMovementInterpolationComponent` | `0x7EF19E44` | 0x18 | verified |
| `RailMovementComponent` | `0xABC7E2CB` | 0x4 | verified |
| `RawMoveInputComponent` | `0x3613E513` | 0x18 | verified |
| `RenderRotationComponent` | `0xD15944E2` | 0x8 | verified |
| `ServerCatchupMovementTrackerComponent` | `0xF2AB58D6` | 0xC | verified |
| `ServerPlayerCurrentMovementComponent` | `0xAF78DFA4` | 0x108 | verified |
| `ServerPlayerMovementComponent` | `0x70CA8F01` | 0x48 | verified |
| `ServerPlayerMovementSyncComponent` | `0x133AAFB4` | 0x78 | verified |
| `ShouldPlayMovementSoundComponent` | `0xFCC428DF` | 0x0 | verified |
| `ShouldPlayStepSoundComponent` | `0x4E217A10` | 0x0 | verified |
| `SkipAiStepComponent` | `0x1137A471` | 0x0 | verified |
| `SlimeWasOnGroundPreNormalTickComponent` | `0xDFF74110` | 0x0 | verified |
| `SneakingComponent` | `0x8918332C` | 0x4 | verified |
| `SoulSpeedEnchantFlagComponent` | `0x6DA32DD7` | 0x0 | verified |
| `SquidJumpRequestComponent` | `0x830513D5` | 0x0 | verified |
| `StandOnSpeedAlteringBlockFlagComponent` | `0x7069C117` | 0x0 | verified |
| `StateVectorComponent` | `0x1B5D5238` | 0x24 | verified |
| `StepSoundFrequencyComponent` | `0xB0051187` | 0x8 | verified |
| `StopMovementRequestComponent` | `0x113FC464` | 0x2 | verified |
| `SwiftSneakEnchantComponent` | `0xCDD62A2C` | 0x4 | verified |
| `SwimAmountComponent` | `0xCF19787C` | 0x8 | verified |
| `SwimSpeedMultiplierComponent` | `0x60FC5A9A` | 0x4 | verified |
| `TriggerJumpRequestComponent` | `0xF37EFB0F` | 0x10 | verified |
| `UsesDefaultStepSoundComponent` | `0x9274E0CE` | 0x0 | verified |
| `VariableMaxAutoStepComponent` | `0x630D515F` | 0x10 | verified |
| `VerticalMovementActionComponent` | `0x739893AF` | 0x4 | verified |
| `WallClimbingComponent` | `0x2A088535` | 0x0 | verified |
| `WasOnGroundFlagComponent` | `0x85C63FFD` | 0x0 | verified |
| `WaterMovementComponent` | `0xF465B380` | 0x4 | verified |
| `WaterWalkSpeedEnchantComponent` | `0xC00616A0` | 0x4 | verified |
| `WitherBossPreAIStepResultComponent` | `0x2F899244` | 0x1 | verified |
