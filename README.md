# Где дешевле корм для приюта

Страница: https://tgafiulin.github.io/korm/

Цены собирает скрипт на компьютере владельца: при входе в Windows, раз в день. Он кладёт их в
`data/prices.json`, отправляет на GitHub (`git push`) и завершается. Цены Ozon добавляются вручную
закладкой в браузере (см. «Закладка Ozon»).

## Первая настройка

Нужны Python 3.11+ и Git (push по SSH-ключу уже настроен). В папке проекта, в PowerShell:

```
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m playwright install chromium
.venv\Scripts\korm run --force
.venv\Scripts\korm install-task
```

`korm run --force` — первый сбор вручную: в конце в `logs\collect.log` строки по площадкам, на GitHub —
коммит «цены ДД.ММ.ГГГГ». Во время сбора на несколько секунд на карточку открывается окно браузера
(Wildberries) — его не трогайте, оно закроется само.

`korm install-task` включает автозапуск: задача Планировщика «korm — цены корма» запускает сбор через
минуту после входа в Windows, без консольного окна. Сбор идёт не чаще раза в день; если сети нет, скрипт
ждёт её до 5 минут. Выключить автозапуск: `.venv\Scripts\korm uninstall-task`.

## Команды

```
.venv\Scripts\korm run                 # собрать, если сегодня ещё не собирали
.venv\Scripts\korm run --force         # собрать в любом случае
.venv\Scripts\korm probe lix "{\"url\": \"https://lix.by/catalog/korma-dlja-sobak/...\"}"
                                       # проверить одну карточку одной площадки
.venv\Scripts\python -m pytest         # тесты сбора
node --test "tests/js/*.test.mjs"                   # тесты страницы
python -m http.server                  # страница локально: http://localhost:8000/
```

## Где лог

`logs\collect.log` (хранится 30 дней, в git не попадает). Пример:

```
16.12 09:14 сбор начат
16.12 09:16 onliner: 66 цен, ok
16.12 09:16 lix: ошибка blocked (новых цен: 0, прошлые оставлены с их датой)
16.12 09:16 подозрительно низкая цена: bosch-adult/lamb-rice/3 — Wildberries 38.44 BYN, от, 5 предложений (у остальных обычно 48.00), проверьте: https://www.wildberries.by/catalog/212001997/detail.aspx
16.12 09:16 git: опубликовано
```

- **ошибка blocked / network / not_found / changed** — площадка не пустила, не ответила, карточки нет или
  поменялась разметка. Её прошлые цены остаются на странице со своей датой. Если ошибка держится
  несколько дней — проверьте карточку командой `korm probe`.
- **подозрительно низкая цена** — цена в наличии ниже 85% обычной цены других магазинов на тот же вес.
  Цена всё равно показывается; откройте ссылку и проверьте, тот ли это корм и та ли фасовка. Если нет —
  поправьте карточку в `catalog.toml`.
- **уже собрано сегодня** / **уже идёт сбор** — нормально, скрипт просто вышел.

## Как добавить корм

Откройте `catalog.toml` и добавьте блок (линия → вкус → вес → карточки площадок):

```toml
[[line]]
id = "bosch-adult"
title = "Bosch Adult"                       # заголовок на странице
note = "Adult Lamb & Rice (Ягнёнок и рис), для взрослых собак всех пород"
# dog = "Дюка"                              # корм конкретной собаки: «для Дюка» (родительный падеж)

  [[line.flavor]]
  id = "lamb-rice"
  name = "Ягнёнок и рис"
  en = "Adult Lamb & Rice"

    [[line.flavor.weight]]
    kg = 15
    sources = [
      { site = "onliner", key = "adult_lambrice15" },        # ключ из адреса catalog.onliner.by/.../<ключ>
      { site = "lix", url = "https://lix.by/catalog/korma-dlja-sobak/..." },
      { site = "amd", url = "https://www.amd.by/korma-dlya-sobak/..." },
      { site = "kormbosch", url = "https://kormbosch.by/catalog/...", option = "15 кг" },  # подпись варианта
      { site = "zoobazar", url = "https://zoobazar.by/catalog/...", query = "Корм Bosch для взрослых собак" },
      { site = "wildberries", id = 1479184869 },               # номер из адреса карточки
      { site = "ozon", url = "https://ozon.by/product/...-123456/" },  # цену даёт только закладка
    ]

    [[line.flavor.weight]]                  # набор из нескольких мешков
    kg = 45
    label = "3 × 15 кг"
    set = true                              # в «лучшую цену» не идёт
    sources = [ { site = "kormbosch", url = "https://kormbosch.by/catalog/...", option = "15кг х 3 шт" } ]
```

Для Royal Canin у Onliner добавьте `maker = "royalcanin"`. После правки запустите
`.venv\Scripts\python -m pytest`: опечатка в каталоге даст понятную ошибку с указанием линии, вкуса и веса.
Новые позиции появятся на странице после следующего сбора (`korm run --force`).

## Закладка Ozon

Заполняется на следующем шаге (задача 15 плана).

## Устройство

См. `AGENTS.md` (правила и устройство), `docs/sources.md` (что известно о площадках),
`docs/superpowers/specs/` (дизайн).
