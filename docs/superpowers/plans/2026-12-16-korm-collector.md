# Сбор цен на компьютере и закладка Ozon — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Цены на странице `https://tgafiulin.github.io/korm/` обновляются сами: скрипт на компьютере владельца при входе в Windows собирает цены, публикует `data/prices.json` и завершается; цены Ozon добавляются закладкой.

**Architecture:** Пакет Python `korm` (каталог → площадки → `prices.json` → `git push`), запуск — задача Планировщика Windows. Страница — статические файлы: `index.html` и модуль `js/model.mjs` строят вид из `data/catalog.json`, `data/prices.json`, `data/manual.json`. Ozon: закладка → `ozon.html` (postMessage) → `data/manual.json` через GitHub API.

**Tech Stack:** Python 3.11+ (httpx, beautifulsoup4, playwright, tzdata; pytest), чистый JS-модуль (ES modules), тесты страницы — `node --test` (Node 18+).

**Spec:** `docs/superpowers/specs/2026-12-16-korm-collector-design.md`

## Global Constraints

- Windows 10/11; Python ≥ 3.11 (`tomllib`); Node ≥ 18 нужен только для тестов страницы.
- Деньги — `Decimal`, BYN, до 0.01, `ROUND_HALF_UP`; `float` для цен запрещён; в JSON цены — строки `"196.00"`.
- «Сегодня» — по `Europe/Minsk` (`zoneinfo`; на Windows нужен пакет `tzdata`).
- Не обходить защиту сайтов: без маскировки автоматизации, подмены отпечатков, решения капчи, прокси. Playwright — штатные настройки.
- Не прятать предложения из-за цены. «Нет в наличии» видно, но не участвует в лучшей цене; наборы (`set = true`) тоже не участвуют.
- Пороги: сбор не чаще раза в день; ожидание сети — до 300 с; «цены давно не обновлялись» — старше 3 дней; цена Ozon «устарела» — старше 7 дней; лог хранится 30 дней.
- Репозиторий публичный: никаких секретов в git. Токен GitHub — только в `localStorage` браузера владельца (ключ `korm.githubToken`).
- Репозиторий `tgafiulin/korm` (push по SSH уже настроен), сайт `https://tgafiulin.github.io/korm/`, источник сообщений Ozon — origin `https://ozon.by`.
- Весь текст для людей (страница, лог, ошибки CLI) — по-русски.
- Скрипт коммитит только `data/prices.json` и `data/catalog.json` (по путям), никогда не `git add -A`.

## Review Focus

1. **Сеть появляется поздно или не появляется** после входа в Windows → скрипт ждёт до 300 с, затем выходит с записью в лог, ничего не публикуя (тест в Task 10).
2. **`git push` отклонён**, потому что закладка Ozon успела обновить `manual.json` на GitHub → `pull --rebase`, повтор push один раз; провал — лог, локальный файл остаётся, следующий запуск дошлёт (тест в Task 10).
3. **Площадка отвечает 200, но без цены** (сменилась разметка) → `SourceError("changed")`, прошлые цены этой площадки остаются со своей датой, площадка помечена (тесты в Tasks 4–8 и 9).
4. **Опечатка в `catalog.toml`** (неизвестная площадка, нет `key`, повтор слота) → понятная ошибка с указанием линии/вкуса/веса до похода в сеть (тест в Task 1).
5. **Страница без данных** (`prices.json` не загрузился, `manual.json` ещё нет) → сообщение «цены не загрузились», а не пустой экран; без `manual.json` всё работает (тест в Task 12).

---

## Структура файлов

```
pyproject.toml                 пакет korm, зависимости, точка входа korm
catalog.toml                   каталог (правит владелец)
src/korm/money.py              money(), money_str()
src/korm/catalog.py            модель каталога, load_catalog(), catalog_to_json()
src/korm/sources/base.py       Offer, SourceError, Fetcher
src/korm/sources/http.py       Http (httpx, паузы, коды → SourceError)
src/korm/sources/onliner.py    OnlinerFetcher
src/korm/sources/lix.py        LixFetcher
src/korm/sources/amd.py        AmdFetcher
src/korm/sources/kormbosch.py  KormboschFetcher
src/korm/sources/zoobazar.py   ZoobazarFetcher
src/korm/sources/wildberries.py WildberriesFetcher (Playwright)
src/korm/prices.py             PricesDoc, SiteStatus, load_prices(), dump_prices(), write_json()
src/korm/collect.py            collect()
src/korm/gitpub.py             publish(), PublishError
src/korm/runner.py             run(), RunDeps, wait_network()
src/korm/task.py               install_task(), uninstall_task()
src/korm/cli.py                main(): run / install-task / uninstall-task / probe
data/catalog.json data/prices.json data/manual.json
index.html  ozon.html  js/model.mjs  js/ozon.mjs  js/bookmarklet.js
tests/…  tests/fixtures/<site>/…  tests/js/*.test.mjs
README.md                      «Первая настройка», «Как добавить корм», «Закладка Ozon»
```

---

### Task 1: Каркас пакета, деньги, каталог

**Files:**
- Create: `pyproject.toml`, `.gitignore` (`.venv/`, `logs/`, `__pycache__/`, `.korm.lock`), `src/korm/__init__.py`, `src/korm/money.py`, `src/korm/catalog.py`
- Test: `tests/test_money.py`, `tests/test_catalog.py`, `tests/fixtures/catalog_small.toml`

**Interfaces:**
- Produces:
  - `money(value: str | int | Decimal) -> Decimal` (0.01, HALF_UP; `float` → `TypeError`); `money_str(d: Decimal) -> str` (`"196.00"`).
  - `@dataclass(frozen=True) SourceRef(site: str, key: str | None = None, maker: str = "boschpet", url: str | None = None, id: int | None = None, option: str | None = None, query: str | None = None)`
  - `Weight(kg: Decimal, label: str | None, is_set: bool, sources: tuple[SourceRef, ...])`, `Flavor(id: str, name: str, en: str, weights: tuple[Weight, ...])`, `Line(id: str, title: str, note: str, dog: str | None, flavors: tuple[Flavor, ...])`, `Catalog(lines: tuple[Line, ...])`
  - `slot_id(line: Line, flavor: Flavor, weight: Weight) -> str` → `"bosch-adult/lamb-rice/15"`, для набора `"bosch-adult/lamb-rice/3 × 15 кг"`.
  - `iter_slots(c: Catalog) -> Iterator[tuple[str, Line, Flavor, Weight]]`
  - `load_catalog(path: Path) -> Catalog`, `class CatalogError(ValueError)`
  - `catalog_to_json(c: Catalog) -> dict` (линии, вкусы, веса со `slot`, `kg` строкой, `label`, `set`, и у источников `ozon` — `url`).
- Сайты: `onliner` (нужен `key`), `lix`/`amd`/`kormbosch` (нужен `url`; `kormbosch` ещё `option`), `zoobazar` (`url` и `query`), `wildberries` (`id`), `ozon` (`url`).

- [x] **Step 1: Write the failing tests**

```python
def test_money_rounds_half_up():
    assert money("48.005") == Decimal("48.01")
    assert money_str(money(196)) == "196.00"

def test_money_rejects_float():
    with pytest.raises(TypeError):
        money(48.2)

def test_load_small_catalog(tmp_path):
    c = load_catalog(FIXTURES / "catalog_small.toml")
    slots = [s for s, *_ in iter_slots(c)]
    assert slots == ["bosch-adult/lamb-rice/3", "bosch-adult/lamb-rice/15", "bosch-adult/lamb-rice/3 × 15 кг"]
    line = c.lines[0]
    assert line.title == "Bosch Adult" and line.dog is None
    assert line.flavors[0].weights[2].is_set is True

@pytest.mark.parametrize("snippet, words", [
    ('sources = [{ site = "ebay", url = "x" }]', ["bosch-adult", "lamb-rice", "15", "ebay"]),
    ('sources = [{ site = "onliner" }]', ["bosch-adult", "lamb-rice", "15", "key"]),
])
def test_catalog_errors_name_the_place(tmp_path, snippet, words):
    ...  # собрать toml с одной линией/вкусом/весом 15 и этим sources
    with pytest.raises(CatalogError) as e:
        load_catalog(path)
    assert all(w in str(e.value) for w in words)

def test_duplicate_slot_is_error(tmp_path):
    ...  # два веса kg = 15 без label в одном вкусе
    with pytest.raises(CatalogError, match="повтор"):
        load_catalog(path)

def test_catalog_to_json_has_slots_and_string_kg():
    j = catalog_to_json(load_catalog(FIXTURES / "catalog_small.toml"))
    w = j["lines"][0]["flavors"][0]["weights"][1]
    assert w["slot"] == "bosch-adult/lamb-rice/15" and w["kg"] == "15"
```

- [x] **Step 2: Run tests — FAIL** (`pytest tests/test_money.py tests/test_catalog.py -v`, модулей нет)
- [x] **Step 3: Implement** `money.py`, `catalog.py` (`tomllib`; ошибки — `CatalogError` с путём «линия/вкус/вес»); `pyproject.toml` с `[project.scripts] korm = "korm.cli:main"` и зависимостями `httpx`, `beautifulsoup4`, `playwright`, `tzdata`, dev — `pytest`.
- [x] **Step 4: Run tests — PASS**
- [x] **Step 5: Commit** `git add pyproject.toml .gitignore src tests && git commit -m "каркас: деньги и каталог"`

### Task 2: Начальный `catalog.toml`

**Files:**
- Create: `catalog.toml`
- Test: `tests/test_catalog_real.py`

**Interfaces:**
- Consumes: `load_catalog`, `iter_slots` (Task 1).
- Содержимое — все позиции и карточки текущей `index.html` (массив `D`): линии `bosch-adult`, `bosch-light`, `bosch-senior`, `bosch-junior`, `bosch-sensitive` (`dog = "Дюка"`), `rc-mini-digestive` (`dog = "Барби"`), `rc-medium-digestive` (`dog = "Тома"`), `rc-renal` (`dog = "Тумана"`, вкусы `renal`, `renal-select`). Onliner-ключи из функций `O(...)`/`RC(...)` (`maker = "royalcanin"` для Royal Canin), Lix/AMD/kormbosch/Zoobazar — полные адреса, Wildberries — `id`. kormbosch `option` — подпись варианта на сайте (`"3 кг"`, `"15 кг"`, `"15 кг+ 3 кг"`, `"15 кг+15кг"`, `"15кг х 3 шт"`). Zoobazar `query` — начало названия товара на сайте.

- [x] **Step 1: Write the failing test**

```python
def test_real_catalog_loads_and_has_all_lines():
    c = load_catalog(ROOT / "catalog.toml")
    assert [l.id for l in c.lines] == ["bosch-adult", "bosch-light", "bosch-senior", "bosch-junior",
        "bosch-sensitive", "rc-mini-digestive", "rc-medium-digestive", "rc-renal"]
    slots = {s for s, *_ in iter_slots(c)}
    assert "bosch-adult/lamb-rice/15" in slots and "rc-renal/renal-select/2" in slots
    assert {l.dog for l in c.lines if l.dog} == {"Дюка", "Барби", "Тома", "Тумана"}
```

- [x] **Step 2: Run — FAIL** (файла нет)
- [x] **Step 3: Write `catalog.toml`** по `index.html`
- [x] **Step 4: Run — PASS**
- [x] **Step 5: Commit** `git add catalog.toml tests/test_catalog_real.py && git commit -m "каталог кормов приюта"`

### Task 3: Предложение, ошибки площадок, HTTP

**Files:**
- Create: `src/korm/sources/__init__.py`, `src/korm/sources/base.py`, `src/korm/sources/http.py`
- Test: `tests/sources/test_http.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) Offer(slot: str, site: str, shop: str, price: Decimal | None, in_stock: bool, url: str, checked_at: datetime, note: str | None = None, stale: bool = False)`
  - `class SourceError(Exception)` с `kind: Literal["blocked", "not_found", "changed", "network"]`
  - `class Fetcher(Protocol): def fetch(self, ref: SourceRef, slot: str, now: datetime) -> list[Offer]`
  - `class Http: __init__(self, client: httpx.Client | None = None, pause_s: float = 1.0, sleep=time.sleep)`; `get_text(url, params=None) -> str`; `get_json(url, params=None) -> Any`. 403/429/498 → `blocked`; 404 → `not_found`; иные ≥ 400, таймаут, сетевые ошибки → `network`; не-JSON в `get_json` → `changed`. Пауза `pause_s` между запросами к одному хосту. Заголовки — обычный User-Agent браузера, `Accept-Language: ru-BY,ru`.

- [x] **Step 1: Write the failing tests** (через `httpx.MockTransport`)

```python
@pytest.mark.parametrize("status, kind", [(403, "blocked"), (429, "blocked"), (404, "not_found"), (500, "network")])
def test_status_maps_to_kind(status, kind): ...
def test_timeout_is_network(): ...
def test_get_json_on_html_is_changed(): ...
def test_pause_between_same_host_requests():
    slept = []; http = Http(client, pause_s=1.0, sleep=slept.append)
    http.get_text("https://a.by/1"); http.get_text("https://a.by/2")
    assert slept == [1.0]
```

- [x] **Step 2: Run — FAIL**  - [x] **Step 3: Implement**  - [x] **Step 4: Run — PASS**
- [x] **Step 5: Commit** `git commit -m "площадки: общие типы и HTTP"` (с `git add` нужных путей)

### Task 4: Onliner

**Files:**
- Create: `src/korm/sources/onliner.py`, `tests/fixtures/onliner/positions_adult_lambrice15.json`, `tests/fixtures/onliner/positions_empty.json`
- Test: `tests/sources/test_onliner.py`

**Interfaces:**
- Consumes: `Http`, `Offer`, `SourceRef`, `SourceError`.
- Produces: `OnlinerFetcher(http: Http)`, `.fetch(ref, slot, now) -> list[Offer]`: запрос `https://shop.api.onliner.by/products/{ref.key}/positions?town=all`; на каждую позицию из `positions.primary` — `Offer(site="onliner", shop=shops[shop_id].title, price=money(position_price.amount), in_stock=True, url=f"https://catalog.onliner.by/foodfordog/{ref.maker}/{ref.key}#prices", note=shipping.term or None)`. Нет `positions` → `changed`; пустой `primary` → `[]`.

- [x] **Step 1: Сохранить живые ответы:** `curl -s "https://shop.api.onliner.by/products/adult_lambrice15/positions?town=all" -o tests/fixtures/onliner/positions_adult_lambrice15.json`; для пустого — карточку без предложений (`adult_lambrice1`).
- [x] **Step 2: Write the failing tests**

```python
def test_offers_from_positions():
    offers = fetcher_on(FIX / "positions_adult_lambrice15.json").fetch(REF, "bosch-adult/lamb-rice/15", NOW)
    assert {o.shop for o in offers} >= {"Лепшы сябар"}
    assert all(o.url == "https://catalog.onliner.by/foodfordog/boschpet/adult_lambrice15#prices" for o in offers)
    assert all(isinstance(o.price, Decimal) for o in offers)
def test_empty_primary_gives_no_offers(): ...
def test_missing_positions_is_changed(): ...
```

- [x] **Step 3: Run — FAIL**  - [x] **Step 4: Implement**  - [x] **Step 5: Run — PASS**
- [x] **Step 6: Commit** `git commit -m "площадка Onliner"`

### Task 5: Lix и AMD

**Files:**
- Create: `src/korm/sources/lix.py`, `src/korm/sources/amd.py`, фикстуры `tests/fixtures/lix/{in_stock,out_of_stock}.html`, `tests/fixtures/amd/{in_stock,out_of_stock}.html`
- Test: `tests/sources/test_lix.py`, `tests/sources/test_amd.py`

**Interfaces:**
- Produces: `LixFetcher(http)`, `AmdFetcher(http)`; `.fetch(ref, slot, now) -> list[Offer]` — ровно одно предложение, `shop="Lix"`/`"AMD"`, `url=ref.url`.
  - Lix: цена — `[itemprop=price]@content`; `"0"` или нет цены при «Нет в наличии» → `Offer(price=None, in_stock=False)`; нет ни цены, ни «Нет в наличии» → `changed`.
  - AMD: JSON-LD `offers.price` и `offers.availability` (`…/InStock` → в наличии); `OutOfStock` → `in_stock=False`, цена из JSON-LD сохраняется; нет JSON-LD → `changed`.

- [x] **Step 1: Сохранить страницы** (`curl -s -A "Mozilla/5.0" <url> -o …`): Lix — Junior 15 кг (в наличии) и Adult Lamb & Rice 15 кг (нет в наличии); AMD — Senior 12,5 кг (в наличии) и Adult Lamb & Rice 3 кг (нет).
- [x] **Step 2: Write the failing tests**

```python
def test_lix_in_stock_price():  assert fetch("in_stock.html")[0].price == Decimal("256.20")
def test_lix_out_of_stock():     o = fetch("out_of_stock.html")[0]; assert (o.price, o.in_stock) == (None, False)
def test_lix_no_price_block_is_changed(): ...   # "<html><h1>x</h1></html>"
def test_amd_jsonld_price():     assert fetch_amd("in_stock.html")[0].price == Decimal("184.12")
def test_amd_out_of_stock():     assert fetch_amd("out_of_stock.html")[0].in_stock is False
def test_amd_without_jsonld_is_changed(): ...
```
(Цены в ассертах — те, что окажутся в сохранённых фикстурах.)

- [x] **Step 3: Run — FAIL**  - [x] **Step 4: Implement**  - [x] **Step 5: Run — PASS**
- [x] **Step 6: Commit** `git commit -m "площадки Lix и AMD"`

### Task 6: kormbosch.by

**Files:**
- Create: `src/korm/sources/kormbosch.py`, `tests/fixtures/kormbosch/adult_lamb_rice.html`, `tests/fixtures/kormbosch/light_all_out.html`
- Test: `tests/sources/test_kormbosch.py`

**Interfaces:**
- Produces: `KormboschFetcher(http)`; `.fetch(ref, slot, now)` — загружает `ref.url`, разбирает блок «Опции товара» в список `(подпись, цена | None, в наличии)` и возвращает одно предложение для варианта с подписью `ref.option` (сравнение без пробелов и регистра; несколько вариантов с той же подписью в наличии → минимальная цена). `shop="kormbosch.by (импортёр)"`. Варианта нет на странице → `not_found`; нет блока «Опции товара» → `changed`.

- [ ] **Step 1: Сохранить страницы** Adult Lamb & Rice (`bosch_adult_bosh_edalt_s_yagnenkom_i_risom`) и Light (`bosch_light_s_ponizhennym_soderzhaniem_zhira`, всё нет в наличии).
- [ ] **Step 2: Write the failing tests**

```python
@pytest.mark.parametrize("option, price", [("3 кг", "48.00"), ("15 кг", "198.00"), ("15кг х 3 шт", "507.00"), ("15 кг+15кг", "372.00")])
def test_option_price(option, price): assert fetch(option)[0].price == Decimal(price)
def test_option_spacing_and_case_ignored(): assert fetch("15 КГ + 15 кг")[0].price == Decimal("372.00")
def test_all_out_of_stock(): o = fetch_light("12,5 кг")[0]; assert o.in_stock is False and o.price is None
def test_unknown_option_is_not_found(): ...
def test_no_options_block_is_changed(): ...
```

- [ ] **Step 3: Run — FAIL**  - [ ] **Step 4: Implement**  - [ ] **Step 5: Run — PASS**
- [ ] **Step 6: Commit** `git commit -m "площадка kormbosch.by"`

### Task 7: Zoobazar

**Files:**
- Create: `src/korm/sources/zoobazar.py`, `tests/fixtures/zoobazar/search_adult_lamb_rice.json`, `tests/fixtures/zoobazar/search_empty.json`
- Test: `tests/sources/test_zoobazar.py`

**Interfaces:**
- Produces: `ZoobazarFetcher(http)`; `.fetch(ref, slot, now)` — `GET https://zoobazar.by/local/ajax/search.php` с `id=11571, query=ref.query, limit=20, categories=0, fields=true`; элемент, у которого `"https://zoobazar.by" + url == ref.url`; `price` → `money`, `is_presence` → `in_stock`; `shop="Zoobazar"`. Элемента нет → `not_found`; нет `results.items` или `is_presence` не bool → `changed`.

- [ ] **Step 1: Сохранить ответы** для `query="Корм Bosch для взрослых собак, с ягненком и рисом"` и пустой выдачи.
- [ ] **Step 2: Write the failing tests** — цена 15 кг из фикстуры; `not_found` при чужом `url`; `changed` при `{"results": {}}`.
- [ ] **Step 3: Run — FAIL**  - [ ] **Step 4: Implement**  - [ ] **Step 5: Run — PASS**
- [ ] **Step 6: Commit** `git commit -m "площадка Zoobazar"`

### Task 8: Wildberries

**Files:**
- Create: `src/korm/sources/wildberries.py`, `tests/fixtures/wildberries/card_adult_15.html`, `tests/fixtures/wildberries/check_page.html`
- Test: `tests/sources/test_wildberries.py`

**Interfaces:**
- Produces:
  - `class PageGetter(Protocol): def page_html(self, url: str, ready: Callable[[str], bool], timeout_s: float) -> str`
  - `PlaywrightPages()` — реализация: один видимый Chromium (`headless=False`, штатные настройки) на весь сбор, лениво открывается при первом запросе; `close()`.
  - `WildberriesFetcher(pages: PageGetter)`; `.fetch(ref, slot, now)` — карточка `https://www.wildberries.by/catalog/{ref.id}/detail.aspx`, ждёт до 20 с, пока на странице не появится цена (страница «Проверяем браузер» проходит сама); `shop="Wildberries"`, цена — основная цена карточки в BYN. Через 20 с всё ещё «Проверяем браузер» → `blocked`; «товар закончился»/«нет в наличии» → `in_stock=False`; нет цены → `changed`.
- Разбор HTML — отдельная функция `parse_card(html: str) -> tuple[Decimal | None, bool]` (её и тестируем без браузера).

- [ ] **Step 1: Сохранить HTML карточки** 1479184869 после загрузки (через `PlaywrightPages` вручную) и страницу проверки.
- [ ] **Step 2: Write the failing tests**

```python
def test_parse_card_price(): assert parse_card(read("card_adult_15.html")) == (Decimal("227.70"), True)
def test_check_page_after_timeout_is_blocked(): ...   # фейковый PageGetter отдаёт check_page.html
def test_no_price_is_changed(): ...
```

- [ ] **Step 3: Run — FAIL**  - [ ] **Step 4: Implement**  - [ ] **Step 5: Run — PASS**
- [ ] **Step 6: Commit** `git commit -m "площадка Wildberries"`

### Task 9: Сбор и `prices.json`

**Files:**
- Create: `src/korm/prices.py`, `src/korm/collect.py`
- Test: `tests/test_collect.py`, `tests/test_prices.py`

**Interfaces:**
- Consumes: `Catalog`, `iter_slots`, `Fetcher`, `Offer`, `SourceError`.
- Produces:
  - `SiteStatus(ok: bool, error: str | None, offers: int)`; `PricesDoc(collected_at: datetime, sites: dict[str, SiteStatus], offers: tuple[Offer, ...])`
  - `dump_prices(doc) -> dict` (цены строками, время ISO с +03:00), `load_prices(path: Path) -> PricesDoc | None` (нет файла → `None`), `write_json(path: Path, data: dict) -> None` (атомарно: временный файл + `os.replace`, UTF-8, `ensure_ascii=False`, отступ 1).
  - `collect(catalog, fetchers: Mapping[str, Fetcher], previous: PricesDoc | None, now: datetime) -> PricesDoc`: обходит все источники всех слотов, кроме `ozon`; площадки без фетчера пропускает. `SourceError` по источнику → прошлые предложения с тем же `slot`, `site` и `url` переносятся с `stale=True` и прежним `checked_at`; `sites[site].ok = False`, `error = kind` (первая ошибка площадки). Неожиданное исключение фетчера трактуется как `changed` и не прерывает сбор.

- [ ] **Step 1: Write the failing tests**

```python
def test_collects_all_slots_with_fake_fetchers(): ...
def test_failed_site_keeps_previous_offers_as_stale():
    prev = doc_with(Offer(slot=S, site="lix", shop="Lix", price=Decimal("48.00"), in_stock=True, url=U, checked_at=YESTERDAY))
    doc = collect(CAT, {"lix": Raising("blocked"), "onliner": Fixed([...])}, prev, NOW)
    lix = [o for o in doc.offers if o.site == "lix"]
    assert lix[0].stale and lix[0].checked_at == YESTERDAY
    assert doc.sites["lix"] == SiteStatus(ok=False, error="blocked", offers=0)
def test_unexpected_exception_is_changed_and_others_continue(): ...
def test_ozon_sources_are_not_fetched(): ...
def test_dump_and_load_round_trip(tmp_path):
    write_json(p, dump_prices(doc)); assert load_prices(p) == doc
def test_prices_are_strings_in_json(): assert dump_prices(doc)["offers"][0]["price"] == "48.00"
```

- [ ] **Step 2: Run — FAIL**  - [ ] **Step 3: Implement**  - [ ] **Step 4: Run — PASS**
- [ ] **Step 5: Commit** `git commit -m "сбор цен и prices.json"`

### Task 10: Публикация, запуск, CLI, лог

**Files:**
- Create: `src/korm/gitpub.py`, `src/korm/runner.py`, `src/korm/cli.py`
- Test: `tests/test_gitpub.py`, `tests/test_runner.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `collect`, `load_prices`, `dump_prices`, `write_json`, `load_catalog`, `catalog_to_json`, все фетчеры.
- Produces:
  - `publish(repo: Path, files: list[str], message: str, run=subprocess.run) -> bool` — `git pull --rebase --autostash`; `git add -- <files>`; нет изменений → `False`; `git commit -m <message> -- <files>`; `git push`; push отклонён → ещё раз `pull --rebase` и `push`; снова провал → `PublishError(stderr)`. Возвращает `True`, если опубликовано.
  - `@dataclass RunDeps(now: Callable[[], datetime], sleep: Callable[[float], None], online: Callable[[], bool], make_fetchers: Callable[[], tuple[dict[str, Fetcher], Callable[[], None]]], publish: Callable[..., bool], log: logging.Logger)` — второй элемент `make_fetchers` закрывает браузер.
  - `wait_network(deps, timeout_s=300, step_s=15) -> bool`
  - `run(repo: Path, force: bool, deps: RunDeps) -> int`: замок `repo/.korm.lock` (`os.open(..., O_CREAT | O_EXCL)`; занят → лог «уже идёт сбор», код 0; снимается в `finally`); `load_catalog` (ошибка → лог, код 2, без сети); уже собрано сегодня по Минску и не `force` → код 0; `wait_network` не дождалась → лог, код 1; сбор; запись `data/prices.json` и `data/catalog.json`; `publish(... "цены <ДД.ММ.ГГГГ>")`; `PublishError` → лог, код 1 (файлы остаются).
  - `main(argv: list[str] | None = None) -> int`: `korm run [--force] [--repo PATH]` (по умолчанию — корень проекта рядом с пакетом), `korm install-task`, `korm uninstall-task`, `korm probe <site> <ref-json>` (печатает предложения одного источника — для отладки). Лог: `logs/collect.log`, `TimedRotatingFileHandler(when="D", backupCount=30)`, формат `ДД.ММ ЧЧ:ММ сообщение`; по каждой площадке — `onliner: 41 цена, ok`, `lix: ошибка blocked`.

- [ ] **Step 1: Write the failing tests**

```python
def test_publish_commits_only_given_files(fake_git): ...           # в вызовах есть "commit", "--", "data/prices.json"; нет "-A"
def test_publish_nothing_changed_returns_false(fake_git): ...
def test_push_rejected_then_rebased_and_retried(fake_git): ...      # первый push 1, второй 0 → True
def test_push_fails_twice_raises(fake_git): ...
def test_already_collected_today_exits_without_network(tmp_repo): ...   # online/make_fetchers не вызывались, код 0
def test_force_collects_again(tmp_repo): ...
def test_no_network_after_300s_exits_1_without_publish(tmp_repo):
    deps = make_deps(online=lambda: False); assert run(repo, False, deps) == 1; assert deps.publish_calls == []
def test_lock_taken_exits_0(tmp_repo): ...
def test_bad_catalog_exits_2_before_network(tmp_repo): ...
def test_publish_error_logged_files_kept(tmp_repo): ...
def test_browser_closed_even_on_error(tmp_repo): ...
```

- [ ] **Step 2: Run — FAIL**  - [ ] **Step 3: Implement**  - [ ] **Step 4: Run — PASS**
- [ ] **Step 5: Ручная проверка:** `korm run --force` в проекте → в логе строки по площадкам, `data/prices.json` и коммит «цены …» на GitHub.
- [ ] **Step 6: Commit** `git commit -m "запуск сбора, публикация, лог"`

### Task 11: Автозапуск и README

**Files:**
- Create: `src/korm/task.py`, `README.md`
- Test: `tests/test_task.py`

**Interfaces:**
- Produces: `install_task(repo: Path, pythonw: Path, run=subprocess.run) -> None`, `uninstall_task(run=subprocess.run) -> None`, имя задачи `"korm — цены корма"`. Через PowerShell (без прав администратора, для текущего пользователя): `New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME` с `Delay = 'PT1M'`; действие `"<pythonw>" -m korm run --repo "<repo>"`; `New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30)`; `Register-ScheduledTask -Force`. Удаление — `Unregister-ScheduledTask -Confirm:$false`. Не Windows → `korm install-task` печатает «только для Windows», код 2.

- [ ] **Step 1: Write the failing tests** — переданная PowerShell-команда содержит `-AtLogOn`, `PT1M`, путь к `pythonw.exe` и `--repo`; на не-Windows CLI возвращает 2.
- [ ] **Step 2: Run — FAIL**  - [ ] **Step 3: Implement**; README: «Первая настройка» (venv, `pip install -e .`, `playwright install chromium`, `korm install-task`), «Как добавить корм» (пример блока `catalog.toml`), «Где лог», «Закладка Ozon» (заполняется в Task 15).
- [ ] **Step 4: Run — PASS**
- [ ] **Step 5: Ручная проверка:** `korm install-task`, выйти/войти в Windows → через ~1 мин в логе новый сбор (или «уже собрано сегодня»).
- [ ] **Step 6: Commit** `git commit -m "автозапуск и README"`

### Task 12: Модель страницы `js/model.mjs`

**Files:**
- Create: `js/model.mjs`, `package.json` (только `"type": "module"` и `"scripts": {"test": "node --test tests/js"}`)
- Test: `tests/js/model.test.mjs`

**Interfaces:**
- Consumes: форматы `data/catalog.json` (Task 1), `data/prices.json` (Task 9), `data/manual.json` (`{"ozon": {"prices": [...], "bindings": [...]}}`, Task 14).
- Produces: `buildView(catalog, prices, manual, now: Date) -> View`, где `View = { collectedAt, stale: boolean /* > 3 дней */, error?: string, general: LineView[], dogs: LineView[] }`; `LineView = { title, note, dog, best?: Best, flavors: FlavorView[] }`; `FlavorView = { name, en, best?: Best, weights: WeightView[] }`; `WeightView = { label, kg, set, chips: Chip[] }`; `Chip = { shop, price, perKg, url, via: "onliner"|"wildberries"|"ozon"|"shop", note?, fromPrice: boolean, top: boolean, inStock, checkedLabel? }`; `Best = { perKg, label, shop }`.
- Правила (как в текущей `index.html`): предложения Onliner одной карточки → одна плашка `shop: "Onliner"`, `fromPrice` при ≥ 2 магазинах, `note` «N магазинов» (или имя магазина, если он один); лучшая цена за кг — среди одиночных (`!set`) и в наличии; `top` — самая низкая цена в весе, кроме наборов; плашки по цене, «нет в наличии» — в конце; `checkedLabel` — «проверено DD.MM», если `checked_at` предложения не того дня, что `collectedAt` (и для `stale`, и для Ozon); Ozon старше 7 дней → `note` «устарела»; у Ozon с `cardPrice` — `note` «с Ozon Картой X BYN» (в лучшую цену идёт обычная цена); `prices == null` → `{ error: "цены не загрузились" }`; `manual == null` — как пустой.

- [ ] **Step 1: Write the failing tests**

```js
test('лучшая цена за кг без наборов и без «нет в наличии»', ...)   // 15 кг 196 → 13.07, набор 3×15 507 → не best
test('Onliner одной карточки сворачивается в одну плашку «от»', ...)
test('предложение площадки, не ответившей сегодня, подписано датой', ...)
test('Ozon из manual.json встаёт в свой вес; старше 7 дней — «устарела»', ...)
test('сбор старше 3 дней → view.stale', ...)
test('нет prices → error, нет manual → работает', ...)
test('линии с dog уходят в view.dogs', ...)
```

- [ ] **Step 2: Run** `node --test tests/js` — FAIL  - [ ] **Step 3: Implement**  - [ ] **Step 4: Run — PASS**
- [ ] **Step 5: Commit** `git commit -m "модель страницы"`

### Task 13: `index.html` читает данные

**Files:**
- Modify: `index.html`

**Interfaces:**
- Consumes: `buildView` (Task 12).
- Изменения: убрать вписанный массив `D` и расчёты; `<script type="module">` загружает `data/catalog.json`, `data/prices.json`, `data/manual.json` (`cache: "no-store"`; 404 у `manual.json` → `null`), вызывает `buildView` и рисует тем же HTML/CSS, что сейчас. Под шапкой — «Цены на <дата сбора>», при `stale` — «цены давно не обновлялись». При `error` — текст ошибки на месте списка. В окне «?» строку «Откуда цены» переписать: цены собираются автоматически раз в день, Ozon — вручную.

- [ ] **Step 1: Сгенерировать данные:** `korm run --force` (или скопировать `data/*.json` из Task 10).
- [ ] **Step 2: Implement** изменения.
- [ ] **Step 3: Проверить локально:** `python -m http.server` в корне, открыть `http://localhost:8000/` — те же линии, вкусы, плашки и подсветка, что в старой странице; переименовать `data/prices.json` → видно «цены не загрузились»; удалить `data/manual.json` → страница работает.
- [ ] **Step 4: Commit** `git add index.html && git commit -m "страница берёт цены из data/"`

### Task 14: Разбор Ozon `js/ozon.mjs`

**Files:**
- Create: `js/ozon.mjs`
- Test: `tests/js/ozon.test.mjs`, `tests/js/fixtures/ozon_payload_synthetic.json`

**Interfaces:**
- Produces:
  - Формат сообщения закладки: `{ type: "korm-ozon", url: string, widgets: { [id: string]: string /* data-state */ } }`
  - `parseOzon(msg) -> { productId, url, title, price, cardPrice, seller } | { error: string }` — `productId` из `/product/<slug>-<id>/`; цена — `webPrice.price` (обычная), `cardPrice` — «с Ozon Картой»; строки вида `"214,50 BYN"` → `"214.50"`. Нет `webPrice` → `{ error: "цена не найдена на странице" }`.
  - `findSlot(productId, catalog, manual) -> string | null` — по источникам `ozon` в каталоге (id из их `url`) и по `manual.ozon.bindings`.
  - `withOzonPrice(manual, entry: { slot, productId, url, title, price, cardPrice, seller, checkedAt }) -> manual` — новый объект: цена этого `productId` заменяется, привязка `{ productId, slot }` добавляется, если её нет. `manual == null` → создаётся `{ ozon: { prices: [], bindings: [] } }`.

- [ ] **Step 1: Write the failing tests** (синтетическая фикстура по формату из спеки; помечена как непроверенная)

```js
test('цена и цена с картой разбираются раздельно', ...)          // price "214.50", cardPrice "199.00"
test('без webPrice — понятная ошибка', ...)
test('id товара из адреса с параметрами', ...)                    // .../bosch-adult-123456/?asb=... → "123456"
test('слот находится по каталогу и по привязке', ...)
test('повторное сохранение заменяет цену, а не дублирует', ...)
```

- [ ] **Step 2: Run — FAIL**  - [ ] **Step 3: Implement**  - [ ] **Step 4: Run — PASS**
- [ ] **Step 5: Commit** `git commit -m "разбор страницы Ozon"`

### Task 15: `ozon.html` и закладка

**Files:**
- Create: `ozon.html`, `js/bookmarklet.js`
- Modify: `index.html` (окно «?»: раздел «Закладка для Ozon» со ссылкой-закладкой), `README.md`

**Interfaces:**
- Consumes: `parseOzon`, `findSlot`, `withOzonPrice` (Task 14), `data/catalog.json`.
- `js/bookmarklet.js` (исходник; в `href` ссылки — его однострочная версия `javascript:…`): на `ozon.by` собирает `data-state` всех `div[id^="state-webPrice-"]`, `state-webProductHeading-`, `state-webCurrentSeller-`, открывает `https://tgafiulin.github.io/korm/ozon.html`, ждёт сообщения `{type:"korm-ready"}` от origin `https://tgafiulin.github.io` и отправляет `korm-ozon` с `targetOrigin` этого origin. Не на ozon.by — `alert` «Откройте карточку товара на ozon.by».
- `ozon.html`: при загрузке шлёт `window.opener.postMessage({type:"korm-ready"}, "https://ozon.by")`; принимает только `event.origin === "https://ozon.by"` и `type === "korm-ozon"`; показывает «<линия> · <вкус> · <вес> — <цена> BYN, продавец <X>»; если слот не найден — выбор позиции из каталога; поле токена (сохраняется в `localStorage["korm.githubToken"]`, кнопка «Забыть токен»); «Сохранить» → `GET https://api.github.com/repos/tgafiulin/korm/contents/data/manual.json` (404 → новый файл), `PUT` с base64 UTF-8 и `sha`, сообщение коммита «Ozon: <линия> <вес> <цена>»; 409 → перечитать и повторить один раз; успех — «Сохранено, на сайте появится через 1–2 минуты». Ошибка разбора — текст ошибки и кнопка «Скопировать данные страницы» (JSON сообщения).

- [ ] **Step 1: Implement** `js/bookmarklet.js`, `ozon.html`, раздел в окне «?», README «Закладка Ozon» (как перетащить, как создать fine-grained токен: только репозиторий `korm`, Contents: Read and write).
- [ ] **Step 2: Проверить вручную на живом Ozon:** открыть карточку Bosch Adult Lamb & Rice 15 кг, нажать закладку. Если разбор не нашёл цену — «Скопировать данные страницы», сохранить в `tests/js/fixtures/ozon_payload_live.json`, поправить `parseOzon` под настоящий формат, добавить тест на живую фикстуру, `node --test tests/js` — PASS.
- [ ] **Step 3: Сохранить цену** → коммит в `data/manual.json` на GitHub; через 1–2 мин на сайте в весе 15 кг плашка «Ozon … проверено DD.MM».
- [ ] **Step 4: Commit** `git add ozon.html js/bookmarklet.js index.html README.md tests/js && git commit -m "закладка для Ozon"`
