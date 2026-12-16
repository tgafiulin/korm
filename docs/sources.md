# Площадки: что известно

Проверено вручную 15–16.12.2026 из Минска (встроенный браузер владельца). Перед написанием
фетчера — снимите свежие ответы в фикстуры: формат мог измениться.

## Onliner (catalog.onliner.by) — главный источник

- Каталог (список товаров производителя, без авторизации):
  `GET https://catalog.onliner.by/sdapi/catalog.api/search/foodfordog?mfr[0]=boschpet&page=N`
  (`royalcanin` — Royal Canin). Поле `products[]`: `key`, `full_name`, `prices.price_min.amount`,
  `prices.offers.count`. Параметр `query` поиск НЕ фильтрует — фильтруйте по `full_name` сами.
- Предложения по карточке: `GET https://shop.api.onliner.by/products/<key>/positions?town=all` →
  `positions.primary[]` (`shop_id`, `position_price.amount`, `shipping.term`), имена магазинов —
  `shops[<shop_id>].title`. Нет предложений → пустой `primary`; но (проверено 16.12.2026) у карточки
  без предложений `positions` отвечает **404** `{"message":"Not Found"}` — как и на несуществующий ключ.
  Различаем по `GET https://catalog.onliner.by/sdapi/catalog.api/products/<key>`: 200 — карточка есть, предложений
  нет; 404 — ключа нет. `shipping` у позиции бывает `null`.
- Ссылка для людей: `https://catalog.onliner.by/foodfordog/<производитель>/<key>#prices`.
- Магазины, встреченные по нашим кормам: Лепшы сябар, 21vek, Lix, Интеллект, Профсотрудничество
  (= импортёр kormbosch.by), Golden, ZolotayaAkula, AMD, ГиперЗОО, TIG-shop, Prozakaz, time-shop.
- Ловушки: цена магазина на Onliner может отставать от его сайта (Adult Lamb & Rice 15 кг у
  импортёра: Onliner 208,70, сайт 198,00). Одна и та же еда бывает двумя карточками
  (Adult Poultry & Spelt 15 кг и «Petfood Adult Poultry Millet 15 кг»). Ключи `adult_fish_pot_*` —
  это Salmon & Potato, не Fish & Potato.

## Lix (lix.by)

- Карточка: `https://lix.by/catalog/korma-dlja-sobak/<slug>/`, цена — `[itemprop=price]@content`;
  `0` + текст «Нет в наличии» → нет в наличии.
- Поиск: `https://lix.by/search/?q=<текст>` (ссылки `a[href*="/catalog/korma-dlja-sobak/"]`).
- Ловушки: у Lix две карточки «Adult Fish & Potato» — одна со slug `…salmon-potato-losos…`
  (на самом деле лосось, цены отличаются); 16.12 сайт временами не отвечал (таймауты) — нужен таймаут
  и `network`.

## AMD (amd.by)

- Карточка: `https://www.amd.by/korma-dlya-sobak/<slug>/` (slug — транслит названия, `&` → `---`).
- Цена и наличие — JSON-LD: `offers.price`, `offers.availability` (`https://schema.org/InStock` /
  `OutOfStock`). Поиск на сайте рисуется скриптом — для каталога берите прямые ссылки.
- Ловушка (16.12.2026): JSON-LD невалиден — после числа цены лишний символ `U+0183`
  (`"price":184.12ƃ,`), `json.loads` падает; поля берём регулярным выражением из блока `Product`.
  Фикстура «нет в наличии» — Maxi Junior 15 кг (Adult Lamb & Rice 3 кг у AMD по угаданному адресу — 404).

## kormbosch.by (импортёр, ООО «Профсотрудничество»)

- Одна страница на товар, варианты веса и наборы внутри:
  `https://kormbosch.by/catalog/sobaki/korm_sukhoy_dlya_sobak/<slug>/`.
- В тексте страницы блок «Опции товара»: `… В наличии | 15 кг. 198 руб. 231.98 руб. …`
  (вторая цена — зачёркнутая). Подписи вариантов: `1 кг`, `3 кг`, `15 кг`, `15 кг+ 3 кг`,
  `15 кг+15кг`, `15кг х 3 шт`, `15 кг БРАК` (повреждённая упаковка). Подпись может повторяться
  (два варианта «15 кг») — берите минимальную цену в наличии.
- Разметка (16.12.2026): `.product-info__options [data-offers-select-price]` → `.amount` (подпись), `p.price`
  («198 руб.») или «Нет в наличии», `data-name` — полное название варианта. Второй «15 кг» у Adult Lamb & Rice —
  это `data-name` «… 3кг х 5 шт» (пять мешков по 3 кг): варианты с «шт», «+», «брак» в подписи или `data-name`
  подходят только опции каталога, где это слово есть. Обычный HTTP-запрос к странице товара проходит (200).
- Каталог сухих кормов: `…/korm_sukhoy_dlya_sobak/?PAGEN_1=N` (3 страницы).
- Обычный `WebFetch`/HTTP без браузера на фильтрах каталога получал ошибку — проверьте сами.

## Zoobazar (zoobazar.by)

- `GET https://zoobazar.by/local/ajax/search.php?id=11571&query=<текст>&limit=20&categories=0&fields=true`
  → `results.items[]`: `name`, `url` (относительный), `price` (строка), `is_presence` (bool).
- Поиск по-английски находит плохо; надёжнее начало русского названия. `/search/?q=` — 404.
- Пустая выдача (16.12.2026) — `{"query":"","history":[]}` без `results`. Незнакомые слова поиск
  выбрасывает («Корм Bosch кк ыыы» ищет просто «Bosch»), поэтому элемент выбираем строго по `url`.
- Ловушка: «Royal Canin Renal Select Canine … для взрослых кошек 2кг» — название противоречит само
  себе, в каталог не добавлено.

## Wildberries (wildberries.by)

- Карточка: `https://www.wildberries.by/catalog/<id>/detail.aspx`. Сначала страница «Проверяем
  браузер» (HTTP 498), в обычном видимом окне она проходит сама за несколько секунд — ничего не
  нажимать.
- Цена — основная цена карточки «… BYN»; на карточке бывает «Все N предложений от X BYN».
- У одного товара часто несколько карточек от разных продавцов с разной ценой.
- Проверено 16.12.2026: `curl` → 498 и страница антибота (`/__wbaas/challenges/antibot`, в ней IP запроса —
  не сохранять в фикстуры без вычистки). Видимое окно Playwright проходит проверку за 4–8 с.
  Цена — класс `priceBlockFinalPrice--<хеш>` («227,70 BYN»). Блок «Все N предложений от X BYN» появляется
  позже основной цены — после появления цены ждём ещё 3 с.
- **Собираем со страницы продавцов** `https://www.wildberries.by/catalog/<id>/other-sellers` (решение владельца
  16.12.2026): первая строка — наша карточка (`productLine--…`, цена `productLinePriceNow--…`), дальше другие
  продавцы того же товара — `li.item--…` со ссылкой `/catalog/<их артикул>/detail.aspx` и ценой `priceNow--…`.
  Список одинаков, с какого артикула ни открой. Цена — минимальная; ссылка на странице — `other-sellers`
  самого дешёвого артикула (он там основной). Пример: Adult 3 кг 212001997 = 51,87, а 38,44 — артикул 2374100298.
  Нет других продавцов → «у других продавцов уже закончился этот товар», только наша строка.

## Ozon (ozon.by) — только закладкой

- Скрипту не отдаёт ничего: страница антибота «Похоже, нет соединения» / `abt-challenge` и в
  скрытом, и в видимом окне. Не обходить.
- Ожидаемый формат карточки (НЕ проверен живой страницей): JSON в `data-state` у
  `div[id^="state-webPrice-"]` (`price`, `cardPrice`, `originalPrice`, `isAvailable`),
  `state-webProductHeading-` (`title`), `state-webCurrentSeller-` (`name`).
  Id товара — число в конце `/product/<slug>-<id>/`.
- Проверено живой карточкой 16.12.2026 (закладка, 3098111340): `state-webPrice-…` → `price` «95,60 BYN»
  (основная), `originalPrice` (зачёркнутая), `isAvailable`, `pricePerUnit`; поля `cardPrice` на этой карточке нет.
  Сумма в BYN — «приблизительная», пересчёт по курсу. Продавец — `state-webCurrentSeller-…` →
  `sellerCell.centerBlock.title.text` («ПапаЗоо»), поля `name` нет. Блока других продавцов закладка пока не
  собирает. Фикстура (сокращённая) — `tests/js/fixtures/ozon_payload_live.json`.
- С 16.12.2026 закладка забирает ещё все `div[id^="state-"]`, где в id есть `seller` или `offer` — чтобы
  увидеть формат блока других продавцов. Разбор этого блока — после живого снимка.

## shop.by — не подключён

Агрегатор; дал магазины, которых нет на Onliner (марченко.бел, vexo.by, stox.by). Сейчас закрыт
проверкой «Confirm You Are Human» (SafeLine WAF). Сайт марченко — тоже защита от ботов (429).
