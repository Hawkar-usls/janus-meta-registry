# JANUS — быстрый каталог / Fast path catalog

Snapshot / Снимок: [`db6abc49b0a9`](https://github.com/Hawkar-usls/janus-meta-registry/commit/db6abc49b0a966a4be1831f9bb94876dd56d0641). **13780 tracked files, 108 shards, 48 path-token topics.**

- [Root sorted by topic / Корневые файлы по темам](ROOT.md)
- [Machine-readable routing manifest / Машинный маршрутизатор](manifest.json)
- [Existing evidence-first index](../../data/INDEX.md)

Each entry exists once in the metadata shards; original blobs and paths remain unchanged. Tags are literal path-name matches, not verified semantic classification or scientific status. Git object IDs are not SHA-256 content hashes. Use the source commit when opening a path. Unmatched entries remain in location shards, not discarded. No admission/training or execution authority.

## Тематические указатели / Topic routes

| Topic | Matches | Shards | Candidate rows |
|---|---:|---|---:|
| agape | 71 | [1](shards/topic-agape-001.json) · [2](shards/topic-conductor-001.json) · [3](shards/topic-graf-001.json) · [4](shards/topic-nimb-001.json) | 155 |
| aifc | 9 | [1](shards/topic-agape-001.json) · [2](shards/topic-aifc-001.json) · [3](shards/topic-lapis-001.json) | 75 |
| antifuck | 22 | [1](shards/topic-antifuck-001.json) | 22 |
| arcus | 24 | [1](shards/topic-arcus-001.json) | 24 |
| aura | 24 | [1](shards/topic-aura-001.json) | 24 |
| beetle | 21 | [1](shards/topic-agape-001.json) · [2](shards/topic-aura-001.json) · [3](shards/topic-beetle-001.json) · [4](shards/topic-cortex-001.json) · [5](shards/topic-native-learning-001.json) · [6](shards/topic-observer-001.json) · [7](shards/topic-ocean-001.json) | 249 |
| chronos | 78 | [1](shards/topic-arcus-001.json) · [2](shards/topic-aura-001.json) · [3](shards/topic-chronos-001.json) · [4](shards/topic-ocean-001.json) | 156 |
| cinema | 100 | [1](shards/topic-cinema-001.json) · [2](shards/topic-cortex-001.json) | 108 |
| conductor | 11 | [1](shards/topic-conductor-001.json) | 11 |
| connection | 101 | [1](shards/topic-agape-001.json) · [2](shards/topic-connection-001.json) | 165 |
| cortex | 11 | [1](shards/topic-cortex-001.json) · [2](shards/topic-nimb-001.json) | 77 |
| cosmos | 147 | [1](shards/topic-cosmos-001.json) · [2](shards/topic-cousteau-001.json) · [3](shards/topic-eye-001.json) · [4](shards/topic-juxtapose-001.json) · [5](shards/topic-key-001.json) · [6](shards/topic-osiris-001.json) | 815 |
| counterforecast | 5 | [1](shards/topic-observer-001.json) | 95 |
| cousteau | 126 | [1](shards/topic-cousteau-001.json) · [2](shards/topic-key-001.json) · [3](shards/topic-ocean-001.json) · [4](shards/topic-osiris-001.json) | 413 |
| cstl | 9 | [1](shards/topic-cstl-001.json) | 9 |
| demiurge | 18 | [1](shards/topic-aura-001.json) · [2](shards/topic-cortex-001.json) · [3](shards/topic-demiurge-001.json) · [4](shards/topic-essence-001.json) · [5](shards/topic-osiris-001.json) | 344 |
| egypt | 30 | [1](shards/topic-egypt-001.json) · [2](shards/topic-osiris-001.json) | 197 |
| essence | 126 | [1](shards/topic-beetle-001.json) · [2](shards/topic-essence-001.json) · [3](shards/topic-juxtapose-001.json) | 143 |
| eye | 3613 | [1](shards/topic-eye-001.json) · [2](shards/topic-eye-002.json) · [3](shards/topic-native-model-001.json) · [4](shards/topic-native-model-002.json) · [5](shards/topic-native-model-003.json) · [6](shards/topic-native-model-004.json) · [7](shards/topic-native-model-005.json) · [8](shards/topic-native-model-006.json) · [9](shards/topic-native-model-007.json) · [10](shards/topic-native-model-008.json) · [11](shards/topic-native-model-009.json) · [12](shards/topic-native-model-010.json) · [13](shards/topic-native-model-011.json) · [14](shards/topic-native-model-012.json) | 3614 |
| fallout | 164 | [1](shards/topic-fallout-001.json) | 164 |
| fundamentum | 31 | [1](shards/topic-agape-001.json) · [2](shards/topic-cosmos-001.json) · [3](shards/topic-fundamentum-001.json) · [4](shards/topic-lapis-001.json) | 228 |
| graf | 10 | [1](shards/topic-graf-001.json) | 10 |
| gravity | 8 | [1](shards/topic-chronos-001.json) | 70 |
| hawkar | 30 | [1](shards/topic-eye-001.json) · [2](shards/topic-hawkar-001.json) · [3](shards/topic-osiris-001.json) | 504 |
| horus | 21 | [1](shards/topic-horus-001.json) · [2](shards/topic-osiris-001.json) · [3](shards/topic-wedjat-001.json) | 218 |
| indus | 2 | [1](shards/topic-indus-001.json) | 2 |
| juxtapose | 8 | [1](shards/topic-chronos-001.json) · [2](shards/topic-juxtapose-001.json) | 77 |
| key | 92 | [1](shards/topic-aura-001.json) · [2](shards/topic-key-001.json) · [3](shards/topic-nimb-001.json) · [4](shards/topic-survive-001.json) · [5](shards/topic-tachyon-001.json) | 261 |
| lapis | 2 | [1](shards/topic-lapis-001.json) | 2 |
| linear-a | 733 | [1](shards/topic-connection-001.json) · [2](shards/topic-key-001.json) · [3](shards/topic-linear-a-001.json) · [4](shards/topic-linear-a-002.json) · [5](shards/topic-linear-a-003.json) | 910 |
| maat | 12 | [1](shards/topic-maat-001.json) | 12 |
| native-learning | 4 | [1](shards/topic-native-learning-001.json) | 4 |
| native-model | 3304 | [1](shards/topic-native-model-001.json) · [2](shards/topic-native-model-002.json) · [3](shards/topic-native-model-003.json) · [4](shards/topic-native-model-004.json) · [5](shards/topic-native-model-005.json) · [6](shards/topic-native-model-006.json) · [7](shards/topic-native-model-007.json) · [8](shards/topic-native-model-008.json) · [9](shards/topic-native-model-009.json) · [10](shards/topic-native-model-010.json) · [11](shards/topic-native-model-011.json) · [12](shards/topic-native-model-012.json) | 3304 |
| nimb | 70 | [1](shards/topic-nimb-001.json) · [2](shards/topic-ocean-001.json) · [3](shards/topic-survive-001.json) | 120 |
| observer | 97 | [1](shards/topic-chronos-001.json) · [2](shards/topic-observer-001.json) · [3](shards/topic-tachyon-001.json) | 236 |
| ocean | 38 | [1](shards/topic-ocean-001.json) | 38 |
| osiris | 183 | [1](shards/topic-aura-001.json) · [2](shards/topic-key-001.json) · [3](shards/topic-osiris-001.json) | 284 |
| p-vs-np | 311 | [1](shards/topic-lapis-001.json) · [2](shards/topic-p-vs-np-001.json) · [3](shards/topic-p-vs-np-002.json) · [4](shards/topic-tranception-001.json) | 326 |
| prism | 17 | [1](shards/topic-chronos-001.json) · [2](shards/topic-prism-001.json) | 86 |
| roosters | 8 | [1](shards/topic-roosters-001.json) | 8 |
| sandman | 2 | [1](shards/topic-sandman-001.json) | 2 |
| scoby | 83 | [1](shards/topic-egypt-001.json) · [2](shards/topic-observer-001.json) · [3](shards/topic-scoby-001.json) | 194 |
| simptomat | 45 | [1](shards/topic-agape-001.json) · [2](shards/topic-simptomat-001.json) · [3](shards/topic-tachyon-001.json) | 153 |
| survive | 14 | [1](shards/topic-survive-001.json) | 14 |
| tachyon | 97 | [1](shards/topic-chronos-001.json) · [2](shards/topic-conductor-001.json) · [3](shards/topic-nimb-001.json) · [4](shards/topic-ocean-001.json) · [5](shards/topic-tachyon-001.json) | 258 |
| tranception | 23 | [1](shards/topic-cousteau-001.json) · [2](shards/topic-juxtapose-001.json) · [3](shards/topic-osiris-001.json) · [4](shards/topic-tranception-001.json) | 316 |
| trump | 342 | [1](shards/topic-eye-001.json) · [2](shards/topic-observer-001.json) · [3](shards/topic-osiris-001.json) · [4](shards/topic-p-vs-np-001.json) · [5](shards/topic-roosters-001.json) · [6](shards/topic-trump-001.json) · [7](shards/topic-trump-002.json) | 1203 |
| wedjat | 43 | [1](shards/topic-eye-001.json) · [2](shards/topic-eye-002.json) · [3](shards/topic-wedjat-001.json) | 339 |

## Remaining directory routes

Unmatched paths are grouped by source location. See the [shards](shards/) and [manifest](manifest.json). To resolve any path use the recorded source commit and its original path. For a full token lookup, read only the topic's listed shards and filter column 6 by the exact topic tag.

## Updating / Verification

The committed snapshot is pinned, not falsely advertised as live. The catalog CI compares every metadata row to GitHub's real tree, verifies routing, tests rejection of missing/unknown rows and wrong counts, and emits SHA-256 hashes for generated index files. The manual workflow builds an updated read-only snapshot as an Actions artifact against the selected commit. No schedule or auto-write is introduced. Future physical relocation requires a consumer/path audit, including external repositories, and unchanged blob identities; do not move existing records solely from tag matches.
