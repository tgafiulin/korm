import test from 'node:test';
import assert from 'node:assert/strict';
import { buildView } from '../../js/model.mjs';

const NOW = new Date('2026-12-16T10:00:00+03:00');
const T = '2026-12-16T09:14:00+03:00';
const ONL = 'https://catalog.onliner.by/foodfordog/boschpet/adult_lambrice15#prices';

const catalog = {
  lines: [
    { id: 'bosch-adult', title: 'Bosch Adult', note: 'для взрослых', dog: null, flavors: [
      { id: 'lamb-rice', name: 'Ягнёнок и рис', en: 'Adult Lamb & Rice', weights: [
        { slot: 'bosch-adult/lamb-rice/3', kg: '3', label: null, set: false, ozon: [] },
        { slot: 'bosch-adult/lamb-rice/15', kg: '15', label: null, set: false,
          ozon: ['https://ozon.by/product/bosch-adult-15-kg-123456/'] },
        { slot: 'bosch-adult/lamb-rice/3 × 15 кг', kg: '45', label: '3 × 15 кг', set: true, ozon: [] },
      ] },
    ] },
    { id: 'rc-renal', title: 'Royal Canin Renal', note: 'почки', dog: 'Тумана', flavors: [
      { id: 'renal', name: 'Renal', en: 'Renal Canine', weights: [
        { slot: 'rc-renal/renal/2', kg: '2', label: null, set: false, ozon: [] }] },
      { id: 'renal-select', name: 'Renal Select', en: 'Renal Select Canine', weights: [
        { slot: 'rc-renal/renal-select/2', kg: '2', label: null, set: false, ozon: [] }] },
    ] },
  ],
};

const offer = (slot, site, shop, price, extra = {}) => ({
  slot, site, shop, price, in_stock: price !== null, url: `https://${site}/${shop}`, checked_at: T,
  note: null, stale: false, ...extra,
});

function prices(offers, collected_at = T) {
  return { collected_at, sites: {}, offers };
}

const S15 = 'bosch-adult/lamb-rice/15', S3 = 'bosch-adult/lamb-rice/3', SET = 'bosch-adult/lamb-rice/3 × 15 кг';
const weightOf = (v, slot) => [...v.general, ...v.dogs].flatMap(l => l.flavors).flatMap(f => f.weights)
  .find(w => w.slot === slot);

test('лучшая цена за кг без наборов и без «нет в наличии»', () => {
  const v = buildView(catalog, prices([
    offer(S15, 'kormbosch', 'kormbosch.by (импортёр)', '196.00'),
    offer(S3, 'lix', 'Lix', '45.00', { in_stock: false }),
    offer(S3, 'lix', 'Lix2', '48.00'),
    offer(SET, 'kormbosch', 'kormbosch.by (импортёр)', '507.00'),
  ]), null, NOW);
  const line = v.general[0];
  assert.deepEqual(line.best, { perKg: '13.07', label: '15 кг', shop: 'kormbosch.by (импортёр)', flavor: 'Ягнёнок и рис' });
  assert.deepEqual(line.flavors[0].best, line.best);
  const set = weightOf(v, SET);
  assert.equal(set.set, true);
  assert.equal(set.label, '3 × 15 кг');
  assert.equal(set.chips[0].top, false);          // наборы не подсвечиваются
  assert.equal(set.chips[0].perKg, '11.27');
  const w3 = weightOf(v, S3);
  assert.deepEqual(w3.chips.map(c => [c.shop, c.inStock, c.top]), [['Lix2', true, true], ['Lix', false, false]]);
});

test('Onliner одной карточки сворачивается в одну плашку «от»', () => {
  const v = buildView(catalog, prices([
    offer(S15, 'onliner', 'Лепшы сябар', '196.00', { url: ONL, note: 'послезавтра' }),
    offer(S15, 'onliner', 'ZolotayaAkula', '232.00', { url: ONL }),
    offer(S15, 'onliner', '21vek', '201.00', { url: ONL }),
    offer(S3, 'onliner', 'Golden', '47.90', { url: 'https://onl/3' }),
    offer(S15, 'wildberries', 'Wildberries', '227.70', { url: 'https://wb/1', note: 'от, 8 предложений' }),
  ]), null, NOW);
  const chips = weightOf(v, S15).chips;
  assert.equal(chips.length, 2);
  assert.deepEqual(
    { shop: chips[0].shop, price: chips[0].price, fromPrice: chips[0].fromPrice, note: chips[0].note, via: chips[0].via, url: chips[0].url, top: chips[0].top },
    { shop: 'Onliner', price: '196.00', fromPrice: true, note: '3 магазина', via: 'onliner', url: ONL, top: true });
  assert.deepEqual([chips[1].via, chips[1].fromPrice, chips[1].note], ['wildberries', true, '8 предложений']);
  const one = weightOf(v, S3).chips[0];
  assert.deepEqual([one.shop, one.fromPrice, one.note], ['Onliner', false, 'Golden']);
});

test('предложение площадки, не ответившей сегодня, подписано датой', () => {
  const v = buildView(catalog, prices([
    offer(S15, 'lix', 'Lix', '199.00', { stale: true, checked_at: '2026-12-14T08:00:00+03:00' }),
    offer(S15, 'amd', 'AMD', '201.00'),
  ]), null, NOW);
  const [lix, amd] = weightOf(v, S15).chips;
  assert.equal(lix.checkedLabel, 'проверено 14.12');
  assert.equal(amd.checkedLabel, undefined);
});

test('Ozon из manual.json встаёт в свой вес; старше 7 дней — «устарела»', () => {
  const manual = { ozon: {
    prices: [
      { slot: S15, productId: '123456', url: 'https://ozon.by/product/bosch-adult-15-kg-123456/', title: 'Bosch',
        price: '190.00', cardPrice: '180.00', seller: 'Ozon', checkedAt: '2026-12-12T20:00:00+03:00' },
      { productId: '777', url: 'https://ozon.by/product/x-777/', title: 'Bosch 3',
        price: '40.00', cardPrice: null, seller: 'Зоомир', checkedAt: '2026-12-01T20:00:00+03:00' },
    ],
    bindings: [{ productId: '777', slot: S3 }],
  } };
  const v = buildView(catalog, prices([offer(S15, 'amd', 'AMD', '201.00'), offer(S3, 'amd', 'AMD', '48.00')]), manual, NOW);
  const oz = weightOf(v, S15).chips[0];
  assert.deepEqual([oz.shop, oz.via, oz.price, oz.top, oz.checkedLabel], ['Ozon', 'ozon', '190.00', true, 'проверено вручную 12.12']);
  assert.match(oz.note, /с Ozon Картой 180,00 BYN/);
  assert.deepEqual(v.general[0].best.shop, 'Ozon');  // в лучшую цену идёт обычная цена
  assert.equal(v.general[0].best.perKg, '12.67');
  const old = weightOf(v, S3).chips.find(c => c.via === 'ozon');
  assert.match(old.note, /устарела/);
  assert.equal(old.top, false);                      // устаревшая не подсвечивается и не идёт в лучшую
  assert.equal(weightOf(v, S3).chips.find(c => c.shop === 'AMD').top, true);
});

const oz = (id, price, extra = {}) => ({ slot: S3, productId: id, url: `https://ozon.by/product/x-${id}/`, title: '',
  price, cardPrice: null, seller: `S${id}`, checkedAt: '2026-12-15T20:00:00+03:00', ...extra });
const ozChips = manualPrices => weightOf(buildView(catalog, prices([]), { ozon: { prices: manualPrices, bindings: [] } }, NOW), S3)
  .chips.filter(c => c.via === 'ozon');

test('одна карточка Ozon с «У других продавцов»: «от» минимум, без списка', () => {
  const [a] = ozChips([oz('1', '64.70', { others: { from: '66.09', count: 2 } })]);
  assert.deepEqual([a.price, a.fromPrice, a.note, a.list], ['64.70', true, '3 продавца', undefined]);
  const [b] = ozChips([oz('2', '95.60', { others: { from: '61.00', count: 1 } })]);
  assert.deepEqual([b.price, b.fromPrice, b.note], ['61.00', true, '2 продавца']);
});

test('несколько карточек Ozon одного веса — одна плашка со списком', () => {
  const chips = ozChips([oz('2', '95.60', { seller: 'ПапаЗоо' }),
    oz('1', '64.70', { seller: 'еврокормбел', others: { from: '66.09', count: 2 } }),
    oz('3', '66.09', { seller: 'Хорошо и Вкусно', cardPrice: '60.00' })]);
  assert.equal(chips.length, 1);
  const c = chips[0];
  assert.deepEqual([c.shop, c.price, c.fromPrice, c.url, c.note], ['Ozon', '64.70', true, 'https://ozon.by/product/x-1/', '3 продавца']);
  assert.deepEqual(c.list, [
    { seller: 'еврокормбел', price: '64.70', url: 'https://ozon.by/product/x-1/' },
    { seller: 'Хорошо и Вкусно', price: '66.09', url: 'https://ozon.by/product/x-3/', note: 'с Ozon Картой 60,00 BYN' },
    { seller: 'ПапаЗоо', price: '95.60', url: 'https://ozon.by/product/x-2/' },
  ]);
});

const SELLERS = { from: '66.09', count: 2, sellers: [{ seller: 'Хорошо и Вкусно', price: '66.09' }, { seller: 'ПапаЗоо', price: '95.60' }] };

test('продавцы из окошка Ozon — в списке, ссылка на карточку с окошком', () => {
  const [c] = ozChips([oz('1', '64.70', { seller: 'еврокормбел', others: SELLERS })]);
  assert.deepEqual([c.price, c.note, c.url], ['64.70', '3 продавца', 'https://ozon.by/product/x-1/']);
  assert.deepEqual(c.list, [
    { seller: 'еврокормбел', price: '64.70', url: 'https://ozon.by/product/x-1/' },
    { seller: 'Хорошо и Вкусно', price: '66.09', url: 'https://ozon.by/product/x-1/', note: 'из «других продавцов» на карточке' },
    { seller: 'ПапаЗоо', price: '95.60', url: 'https://ozon.by/product/x-1/', note: 'из «других продавцов» на карточке' },
  ]);
});

test('продавец из окошка, чья карточка сохранена, не дублируется', () => {
  const [c] = ozChips([oz('1', '64.70', { seller: 'еврокормбел', others: SELLERS }), oz('2', '95.60', { seller: 'ПапаЗоо' })]);
  assert.equal(c.note, '3 продавца');
  assert.deepEqual(c.list.map(x => [x.seller, x.url]), [
    ['еврокормбел', 'https://ozon.by/product/x-1/'], ['Хорошо и Вкусно', 'https://ozon.by/product/x-1/'],
    ['ПапаЗоо', 'https://ozon.by/product/x-2/']]);
});

test('продавцов на Ozon больше, чем в списке, — chip.more, без подписей у строк', () => {
  const [c] = ozChips([oz('1', '64.70', { others: { from: '66.09', count: 3 } }), oz('2', '70.00')]);
  assert.equal(c.note, '4 продавца');
  assert.equal(c.list.length, 2);
  assert.equal(c.more, 2);
  assert.ok(c.list.every(x => x.note === undefined));
  const [d] = ozChips([oz('1', '64.70', { others: { from: '66.09', count: 1 } }), oz('2', '66.09')]);
  assert.equal(d.more, undefined);
});

test('в списке Ozon устаревшие карточки подписаны и не дают цену плашки', () => {
  const [c] = ozChips([oz('1', '70.00'), oz('2', '40.00', { checkedAt: '2026-12-01T20:00:00+03:00' })]);
  assert.deepEqual([c.price, c.url, c.top], ['70.00', 'https://ozon.by/product/x-1/', true]);
  assert.deepEqual(c.list.map(x => [x.price, x.note]), [['40.00', 'устарела, проверено 01.12'], ['70.00', undefined]]);
  const [d] = ozChips([oz('2', '40.00', { checkedAt: '2026-12-01T20:00:00+03:00' }), oz('3', '45.00', { checkedAt: '2026-12-02T20:00:00+03:00' })]);
  assert.match(d.note, /устарела/);
  assert.equal(d.top, false);
});

test('сбор старше 3 дней → view.stale', () => {
  assert.equal(buildView(catalog, prices([], '2026-12-12T09:00:00+03:00'), null, NOW).stale, true);
  assert.equal(buildView(catalog, prices([], '2026-12-14T09:00:00+03:00'), null, NOW).stale, false);
  assert.equal(buildView(catalog, prices([]), null, NOW).collectedLabel, '16 декабря 2026');
});

test('нет prices → error, нет manual → работает', () => {
  const bad = buildView(catalog, null, null, NOW);
  assert.equal(bad.error, 'цены не загрузились');
  assert.deepEqual([bad.general, bad.dogs], [[], []]);
  const ok = buildView(catalog, prices([offer(S15, 'amd', 'AMD', '201.00')]), null, NOW);
  assert.equal(ok.error, undefined);
  assert.equal(weightOf(ok, S15).chips.length, 1);
});

test('линии с dog уходят в view.dogs', () => {
  const v = buildView(catalog, prices([
    offer('rc-renal/renal/2', 'zoobazar', 'Zoobazar', '76.77'),
    offer('rc-renal/renal-select/2', 'onliner', 'ZolotayaAkula', '82.09', { url: 'https://onl/rs' }),
  ]), null, NOW);
  assert.deepEqual(v.general.map(l => l.title), ['Bosch Adult']);
  assert.deepEqual(v.dogs.map(l => [l.title, l.dog]), [['Royal Canin Renal', 'Тумана']]);
  assert.deepEqual(v.dogs[0].best, { perKg: '38.39', label: '2 кг', shop: 'Zoobazar', flavor: 'Renal' });
  assert.equal(v.general[0].best, undefined);       // нет цен — нет лучшей
});

test('вес с дробью подписан запятой', () => {
  const cat = { lines: [{ id: 'l', title: 'L', note: '', dog: null, flavors: [{ id: 'f', name: 'F', en: '', weights: [
    { slot: 'l/f/12.5', kg: '12.5', label: null, set: false, ozon: [] }] }] }] };
  const v = buildView(cat, prices([offer('l/f/12.5', 'amd', 'AMD', '184.12')]), null, NOW);
  const w = v.general[0].flavors[0].weights[0];
  assert.equal(w.label, '12,5 кг');
  assert.equal(w.chips[0].perKg, '14.73');
});

test('ссылка не http(s) не попадает в плашку', () => {
  const manual = { ozon: { prices: [{ slot: S15, productId: '1', url: 'javascript:alert(1)', title: '', price: '190.00',
    cardPrice: null, seller: '', checkedAt: T }], bindings: [] } };
  const v = buildView(catalog, prices([]), manual, NOW);
  assert.equal(weightOf(v, S15).chips[0].url, null);
});

test('у линии есть id — для ссылок из шапки', () => {
  const v = buildView(catalog, { collected_at: T, offers: [] }, null, NOW);
  assert.equal(v.general[0].id, 'bosch-adult');
  assert.equal(v.dogs[0].id, 'rc-renal');
});

test('подпись вкуса не повторяет его название', () => {
  const v = buildView(catalog, { collected_at: T, offers: [] }, null, NOW);
  assert.equal(v.general[0].flavors[0].sub, 'Adult Lamb & Rice');
  assert.deepEqual(v.dogs[0].flavors.map(f => f.sub), ['Canine', 'Canine']);
});
