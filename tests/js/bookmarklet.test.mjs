import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import { bookmarkletHref } from '../../js/build-bookmarklet.mjs';

const src = readFileSync(new URL('../../js/bookmarklet.js', import.meta.url), 'utf8');
const SITE = 'https://tgafiulin.github.io';

function runIn(hostname, { divs = [], modals = [], opened = {} } = {}) {
  const calls = { alerts: [], open: [], listeners: [], removed: 0 };
  const win = {
    open: (url, name) => { calls.open.push([url, name]); return opened.window === undefined ? opened : opened.window; },
    addEventListener: (type, fn) => calls.listeners.push([type, fn]),
    removeEventListener: () => { calls.removed += 1; },
  };
  const ctx = {
    location: { hostname, href: `https://${hostname}/product/bosch-123456/?x=1` },
    alert: m => calls.alerts.push(m),
    document: { querySelectorAll: sel => (sel.includes('state-') ? divs : modals) },
    window: win,
  };
  vm.runInNewContext(decodeURIComponent(bookmarkletHref(src).slice('javascript:'.length)), ctx);
  return calls;
}

test('однострочная закладка в ozon.html совпадает с js/bookmarklet.js', () => {
  const html = readFileSync(new URL('../../ozon.html', import.meta.url), 'utf8');
  const m = /<a id="bm"[^>]*href="([^"]+)"/.exec(html);
  assert.ok(m, 'в ozon.html нет ссылки-закладки id="bm"');
  assert.equal(m[1], bookmarkletHref(src));
});

test('на публичной странице закладки нет', () => {
  const html = readFileSync(new URL('../../index.html', import.meta.url), 'utf8');
  assert.ok(!html.includes('id="bm"') && !html.includes('javascript:'), 'закладка не для посетителей');
});

test('не на ozon.by — просит открыть карточку', () => {
  const c = runIn('example.com');
  assert.deepEqual(c.alerts, ['Откройте карточку товара на ozon.by']);
  assert.equal(c.open.length, 0);
});

test('на ozon.by отдаёт данные только окну сайта после korm-ready', () => {
  const posted = [];
  const w = { postMessage: (m, origin) => posted.push([m, origin]) };
  const divs = [
    { id: 'state-webPrice-1', getAttribute: () => '{"price":"214,50 BYN"}' },
    { id: 'state-webProductHeading-2', getAttribute: () => null },
  ];
  const c = runIn('ozon.by', { divs, opened: { window: w } });
  assert.deepEqual(c.open, [[SITE + '/korm/ozon.html', 'korm-ozon']]);
  const [[type, onMessage]] = c.listeners;
  assert.equal(type, 'message');
  onMessage({ origin: 'https://evil.example', source: w, data: { type: 'korm-ready' } });
  onMessage({ origin: SITE, source: {}, data: { type: 'korm-ready' } });
  assert.equal(posted.length, 0);
  onMessage({ origin: SITE, source: w, data: { type: 'korm-ready' } });
  assert.equal(posted.length, 1);
  const [msg, origin] = posted[0];
  assert.equal(origin, SITE);
  assert.equal(msg.type, 'korm-ozon');
  assert.equal(msg.url, 'https://ozon.by/product/bosch-123456/?x=1');
  assert.deepEqual({ ...msg.widgets }, { 'state-webPrice-1': '{"price":"214,50 BYN"}' });
});

test('всплывающее окно запрещено — понятное сообщение', () => {
  const c = runIn('www.ozon.by', { opened: { window: null } });
  assert.match(c.alerts[0], /всплывающие окна/);
});

test('закладка забирает и блоки продавцов и предложений, но не всё подряд', () => {
  const posted = [];
  const w = { postMessage: (m, origin) => posted.push(m) };
  const div = (id, state = '{}') => ({ id, getAttribute: () => state });
  const divs = [
    div('state-webPrice-1'), div('state-webProductHeading-2'), div('state-webCurrentSeller-3'),
    div('state-webSellerList-4'), div('state-webOtherOffers-5'), div('state-webBestSellerOffer-6'),
    div('state-webGallery-7'), div('state-webReviews-8'), div('something-else-9'),
  ];
  const c = runIn('ozon.by', { divs, opened: { window: w } });
  c.listeners[0][1]({ origin: SITE, source: w, data: { type: 'korm-ready' } });
  assert.deepEqual(Object.keys(posted[0].widgets).sort(), [
    'state-webBestSellerOffer-6', 'state-webCurrentSeller-3', 'state-webOtherOffers-5', 'state-webPrice-1',
    'state-webProductHeading-2', 'state-webSellerList-4',
  ]);
});

test('в сообщении версия закладки и имена всех блоков страницы (без содержимого)', () => {
  const posted = [];
  const w = { postMessage: m => posted.push(m) };
  const div = (id, state = '{"x":1}') => ({ id, getAttribute: () => state });
  const c = runIn('ozon.by', { divs: [div('state-webPrice-1'), div('state-webGallery-7'), div('state-webAspects-9', null)],
    opened: { window: w } });
  c.listeners[0][1]({ origin: SITE, source: w, data: { type: 'korm-ready' } });
  assert.equal(posted[0].v, 4);
  assert.deepEqual([...posted[0].ids], ['state-webPrice-1', 'state-webGallery-7', 'state-webAspects-9']);
  assert.deepEqual(Object.keys(posted[0].widgets), ['state-webPrice-1']);
});

test('v4: из открытого окошка забирает текст и ссылки на товары (без меток в адресе)', () => {
  const posted = [];
  const w = { postMessage: m => posted.push(m) };
  const a = (href, innerText) => ({ href, innerText });
  const modal = { innerText: 'Предложения продавцов\nеврокормбел 64,70 BYN\nХорошо и Вкусно 66,09 BYN',
    querySelectorAll: () => [a('https://ozon.by/product/x-5171441061/?at=abc', 'Хорошо и Вкусно'), a('https://ozon.by/seller/papazoo/', 'ПапаЗоо')] };
  const c = runIn('ozon.by', { modals: [modal], opened: { window: w } });
  c.listeners[0][1]({ origin: SITE, source: w, data: { type: 'korm-ready' } });
  assert.deepEqual(JSON.parse(JSON.stringify(posted[0].modal)), [{
    text: 'Предложения продавцов\nеврокормбел 64,70 BYN\nХорошо и Вкусно 66,09 BYN',
    links: [{ href: 'https://ozon.by/product/x-5171441061/', text: 'Хорошо и Вкусно' }],
  }]);
});
