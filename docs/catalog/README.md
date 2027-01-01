# JANUS — тематическая навигация HRAiN / Topic routing

**Единый каталог HRAiN, без второй копии.** [Исходный манифест](https://github.com/Hawkar-usls/janus-meta-registry/blob/db6abc49b0a966a4be1831f9bb94876dd56d0641/assets/hrain-full-memory/manifest.json) · [контракт](../../data/JANUS-HRAIN-FULL-MEMORY-CONTRACT-v1.0.json) · [маршрутизатор JSONL](topic-route.jsonl) · [сортировка корня](ROOT.md).

Источник: 1bc97413c72f5a66b9c84d44d99c63c0cb8bddc5; коммит экспорта: db6abc49b0a966a4be1831f9bb94876dd56d0641. 13695 разрешённых объектов в 69 действующих сегментах; 12 HOLD-путей не индексируются и не получают ссылки. 6797 записей имеют тематические теги по названию пути; 6898 остаются доступны через родной каталог HRAiN. Не выводить статус доказательств из имени файла.

| Тема | Совпадений | Сегментов HRAiN | Загружаемых строк из 13695 |
|---|---:|---:|---:|
| agape | 71 | 6 | 1200 |
| aifc | 9 | 5 | 1000 |
| antifuck | 22 | 5 | 1000 |
| arcus | 24 | 4 | 800 |
| aura | 24 | 11 | 2200 |
| beetle | 21 | 13 | 2600 |
| chronos | 78 | 8 | 1600 |
| cinema | 99 | 4 | 800 |
| conductor | 11 | 7 | 1400 |
| connection | 101 | 12 | 2400 |
| cortex | 11 | 7 | 1400 |
| cosmos | 147 | 8 | 1600 |
| counterforecast | 5 | 1 | 200 |
| cousteau | 126 | 6 | 1200 |
| cstl | 9 | 4 | 800 |
| demiurge | 18 | 10 | 2000 |
| egypt | 30 | 9 | 1800 |
| essence | 126 | 12 | 2295 |
| eye | 3601 | 30 | 6000 |
| fallout | 164 | 10 | 2000 |
| fundamentum | 31 | 12 | 2400 |
| graf | 10 | 4 | 800 |
| gravity | 8 | 1 | 200 |
| hawkar | 30 | 9 | 1800 |
| horus | 21 | 8 | 1600 |
| indus | 2 | 2 | 400 |
| juxtapose | 8 | 7 | 1400 |
| key | 92 | 18 | 3600 |
| lapis | 2 | 2 | 400 |
| linear-a | 733 | 10 | 2000 |
| maat | 12 | 2 | 400 |
| native-learning | 4 | 3 | 600 |
| native-model | 3304 | 18 | 3600 |
| nimb | 70 | 10 | 2000 |
| observer | 97 | 10 | 2000 |
| ocean | 38 | 12 | 2295 |
| osiris | 183 | 20 | 4000 |
| p-vs-np | 311 | 9 | 1800 |
| prism | 17 | 4 | 800 |
| roosters | 8 | 3 | 600 |
| sandman | 2 | 2 | 400 |
| scoby | 83 | 17 | 3400 |
| simptomat | 45 | 8 | 1600 |
| survive | 14 | 5 | 1000 |
| tachyon | 97 | 13 | 2495 |
| tranception | 23 | 7 | 1400 |
| trump | 342 | 17 | 3400 |
| wedjat | 43 | 7 | 1295 |

JSONL хранит только координаты: `topic → shard index → zero-based object offsets`. Для выбора: `node docs/catalog/build.mjs lookup docs/catalog nimb`; CLI читает нужные существующие сегменты HRAiN, сверяет SHA256 и возвращает совпадения. Количество строк не равно времени запроса. Для произвольного пути используйте исходные диапазоны `first_path`/`last_path` HRAiN.

GitHub Actions сверяет SHA256 сегментов, повторяет построение и проверяет отрицательные контроли. Ручной запуск создаёт новый маршрутизатор в артефакте на основе существующего экспорта выбранного коммита. Расписания и существующие потребители не меняются. Физические переносы исходников HOLD до аудита зависимостей.
