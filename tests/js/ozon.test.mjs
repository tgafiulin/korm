import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { parseOzon, findSlot, withOzonPrice } from '../../js/ozon.mjs';

const synthetic = JSON.parse(readFileSync(new URL('./fixtures/ozon_payload_synthetic.json', import.meta.url), 'utf8'));
const S15 = 'bosch-adult/lamb-rice/15';
const catalog = { lines: [{ id: 'bosch-adult', title: 'Bosch Adult', note: '', dog: null, flavors: [{ id: 'lamb-rice',
  name: 'Ягнёнок и рис', en: '', weights: [
    { slot: S15, kg: '15', label: null, set: false, ozon: ['https://ozon.by/product/bosch-adult-15-kg-123456/'] },
    { slot: 'bosch-adult/lamb-rice/3', kg: '3', label: null, set: false, ozon: [] }] }] }] };

test('цена и цена с картой разбираются раздельно', () => {
  const r = parseOzon(synthetic);
  assert.deepEqual(r, {
    productId: '123456', url: 'https://ozon.by/product/korm-bosch-adult-lamb-rice-15-kg-123456/',
    title: 'Корм Bosch Adult Lamb & Rice, 15 кг', price: '214.50', cardPrice: '199.00', seller: 'ЗооМир',
  });
});

test('цены с пробелами внутри и без копеек', () => {
  const msg = structuredClone(synthetic);
  msg.widgets['state-webPrice-3121879-default-1'] = JSON.stringify({ price: '1 214 BYN', cardPrice: '' });
  const r = parseOzon(msg);
  assert.equal(r.price, '1214.00');
  assert.equal(r.cardPrice, null);
});

test('без webPrice — понятная ошибка', () => {
  const msg = structuredClone(synthetic);
  delete msg.widgets['state-webPrice-3121879-default-1'];
  assert.deepEqual(parseOzon(msg), { error: 'цена не найдена на странице' });
  const broken = structuredClone(synthetic);
  broken.widgets['state-webPrice-3121879-default-1'] = '{oops';
  assert.deepEqual(parseOzon(broken), { error: 'цена не найдена на странице' });
});

test('не карточка товара — ошибка', () => {
  assert.deepEqual(parseOzon({ ...synthetic, url: 'https://ozon.by/category/korm/' }),
    { error: 'это не карточка товара Ozon' });
});

test('id товара из адреса с параметрами', () => {
  const r = parseOzon({ ...synthetic, url: 'https://ozon.by/product/bosch-adult-123456/?asb=x' });
  assert.equal(r.productId, '123456');
  assert.equal(r.url, 'https://ozon.by/product/bosch-adult-123456/');
});

test('слот находится по каталогу и по привязке', () => {
  assert.equal(findSlot('123456', catalog, null), S15);
  const manual = { ozon: { prices: [], bindings: [{ productId: '777', slot: 'bosch-adult/lamb-rice/3' }] } };
  assert.equal(findSlot('777', catalog, manual), 'bosch-adult/lamb-rice/3');
  assert.equal(findSlot('999', catalog, manual), null);
});

test('повторное сохранение заменяет цену, а не дублирует', () => {
  const entry = { slot: S15, productId: '123456', url: 'u', title: 't', price: '214.50', cardPrice: null,
    seller: 's', checkedAt: '2026-12-16T10:00:00+03:00' };
  const m1 = withOzonPrice(null, entry);
  assert.deepEqual(m1, { ozon: { prices: [entry], bindings: [{ productId: '123456', slot: S15 }] } });
  const m2 = withOzonPrice(m1, { ...entry, price: '210.00' });
  assert.equal(m2.ozon.prices.length, 1);
  assert.equal(m2.ozon.prices[0].price, '210.00');
  assert.equal(m2.ozon.bindings.length, 1);
  assert.equal(m1.ozon.prices[0].price, '214.50');      // исходный объект не изменён
  const m3 = withOzonPrice(m2, { ...entry, productId: '777', slot: 'bosch-adult/lamb-rice/3' });
  assert.equal(m3.ozon.prices.length, 2);
  assert.equal(m3.ozon.bindings.length, 2);
});
