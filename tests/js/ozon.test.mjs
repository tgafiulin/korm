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
    title: 'Корм Bosch Adult Lamb & Rice, 15 кг', price: '214.50', cardPrice: '199.00', seller: 'ЗооМир', others: null,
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

import { saveOzonPrice, b64encodeUtf8, b64decodeUtf8 } from '../../js/ozon.mjs';

const API = 'https://api.github.com/repos/tgafiulin/korm/contents/data/manual.json';
const ENTRY = { slot: S15, productId: '123456', url: 'u', title: 't', price: '214.50', cardPrice: null, seller: 's',
  checkedAt: '2026-12-16T10:00:00+03:00' };

function fakeGithub(script) {
  const calls = [];
  const fetch = async (url, opts = {}) => {
    calls.push({ url, method: opts.method || 'GET', headers: opts.headers, body: opts.body && JSON.parse(opts.body) });
    const [status, body] = script.shift();
    return { status, ok: status >= 200 && status < 300, json: async () => body };
  };
  return { fetch, calls };
}

test('base64 туда и обратно с кириллицей', () => {
  assert.equal(b64decodeUtf8(b64encodeUtf8('Ягнёнок и рис')), 'Ягнёнок и рис');
});

test('manual.json ещё нет — создаётся новый файл', async () => {
  const gh = fakeGithub([[404, {}], [201, {}]]);
  await saveOzonPrice({ token: 'T', entry: ENTRY, message: 'Ozon: Bosch Adult 15 кг 214,50', fetch: gh.fetch });
  assert.equal(gh.calls[0].url, API);
  assert.equal(gh.calls[0].headers.Authorization, 'Bearer T');
  const put = gh.calls[1];
  assert.equal(put.method, 'PUT');
  assert.equal(put.body.sha, undefined);
  assert.equal(put.body.message, 'Ozon: Bosch Adult 15 кг 214,50');
  assert.deepEqual(JSON.parse(b64decodeUtf8(put.body.content)).ozon.prices, [ENTRY]);
});

test('существующий файл дополняется, sha передаётся; 409 → перечитать и повторить', async () => {
  const old = { ozon: { prices: [{ ...ENTRY, productId: '777', slot: 'x' }], bindings: [{ productId: '777', slot: 'x' }] } };
  const content = b64encodeUtf8(JSON.stringify(old));
  const gh = fakeGithub([[200, { sha: 'a1', content }], [409, {}], [200, { sha: 'b2', content }], [200, {}]]);
  await saveOzonPrice({ token: 'T', entry: ENTRY, message: 'm', fetch: gh.fetch });
  assert.deepEqual(gh.calls.map(c => c.method), ['GET', 'PUT', 'GET', 'PUT']);
  assert.equal(gh.calls[1].body.sha, 'a1');
  assert.equal(gh.calls[3].body.sha, 'b2');
  const saved = JSON.parse(b64decodeUtf8(gh.calls[3].body.content));
  assert.equal(saved.ozon.prices.length, 2);
});

test('второй конфликт и плохой токен — понятные ошибки', async () => {
  const content = b64encodeUtf8('{}');
  const gh = fakeGithub([[200, { sha: 'a', content }], [409, {}], [200, { sha: 'b', content }], [409, {}]]);
  await assert.rejects(saveOzonPrice({ token: 'T', entry: ENTRY, message: 'm', fetch: gh.fetch }), /одновременно/);
  const bad = fakeGithub([[401, {}]]);
  await assert.rejects(saveOzonPrice({ token: 'T', entry: ENTRY, message: 'm', fetch: bad.fetch }), /токен/);
});

test('адрес не с ozon.by не принимается', () => {
  assert.deepEqual(parseOzon({ ...synthetic, url: 'javascript:alert(1)//product/x-123456/' }),
    { error: 'это не карточка товара Ozon' });
  assert.deepEqual(parseOzon({ ...synthetic, url: 'https://evil.example/product/x-123456/' }),
    { error: 'это не карточка товара Ozon' });
  assert.equal(parseOzon({ ...synthetic, url: 'https://www.ozon.by/product/x-123456/' }).productId, '123456');
});

const live = JSON.parse(readFileSync(new URL('./fixtures/ozon_payload_live.json', import.meta.url), 'utf8'));

test('живая карточка Ozon: цена, продавец из sellerCell, без цены с картой', () => {
  assert.deepEqual(parseOzon(live), {
    productId: '3098111340',
    url: 'https://ozon.by/product/korm-bosch-adult-yagnenok-ris-dlya-sobak-3-kg-3098111340/',
    title: 'Корм Bosch Adult (Ягненок, рис) для собак, 3 кг',
    price: '95.60', cardPrice: null, seller: 'ПапаЗоо', others: null,
  });
});

import { isOldBookmark } from '../../js/ozon.mjs';

test('старая закладка распознаётся', () => {
  assert.equal(isOldBookmark({ type: 'korm-ozon' }), true);
  assert.equal(isOldBookmark({ type: 'korm-ozon', v: 2 }), true);
  assert.equal(isOldBookmark({ type: 'korm-ozon', v: 3 }), true);
  assert.equal(isOldBookmark({ type: 'korm-ozon', v: 4 }), false);
});

const liveOthers = JSON.parse(readFileSync(new URL('./fixtures/ozon_payload_live_others.json', import.meta.url), 'utf8'));

test('живая карточка с блоком «У других продавцов»: минимум и число', () => {
  const r = parseOzon(liveOthers);
  assert.equal(r.price, '64.70');
  assert.equal(r.seller, 'еврокормбел');
  assert.deepEqual(r.others, { from: '66.09', count: 2 });
});

test('без блока других продавцов others = null; битый блок не ломает разбор', () => {
  assert.equal(parseOzon(live).others, null);
  const broken = { ...liveOthers, widgets: { ...liveOthers.widgets,
    'state-webBestSeller-4993840-default-1': '{"textRs":[{"content":"Быстрее у других"}],"count":"1"}' } };
  assert.equal(parseOzon(broken).others, null);
  assert.equal(parseOzon(broken).price, '64.70');
});

const liveModal = JSON.parse(readFileSync(new URL('./fixtures/ozon_payload_live_modal.json', import.meta.url), 'utf8'));

test('живое окошко «Другие предложения от продавцов»: имена и цены продавцов', () => {
  const r = parseOzon(liveModal);
  assert.equal(r.price, '64.70');
  assert.deepEqual(r.others, { from: '66.09', count: 2, sellers: [
    { seller: 'Хорошо и Вкусно', price: '66.09' }, { seller: 'ПапаЗоо', price: '95.60' }] });
});

test('окошко без блока «У других продавцов» тоже даёт others', () => {
  const m = { ...liveModal, widgets: { ...liveModal.widgets } };
  delete m.widgets['state-webBestSeller-4993840-default-1'];
  assert.deepEqual(parseOzon(m).others, { from: '66.09', count: 2, sellers: [
    { seller: 'Хорошо и Вкусно', price: '66.09' }, { seller: 'ПапаЗоо', price: '95.60' }] });
});
