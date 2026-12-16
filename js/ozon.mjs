// Разбор данных карточки Ozon, которые присылает закладка, и запись цены в data/manual.json.
//
// Формат сообщения закладки: { type: "korm-ozon", url, widgets: { "<id div>": "<data-state>" } }.
// Виджеты (проверено живой карточкой 16.12.2026 — tests/js/fixtures/ozon_payload_live.json):
//   state-webPrice-…           { price, cardPrice, originalPrice, isAvailable }
//   state-webProductHeading-…  { title }
//   state-webCurrentSeller-…   { sellerCell: { centerBlock: { title: { text } } } }
//   state-webBestSeller-…      { textRs: [«У других продавцов», «от 66,09 BYN»], count } — не на всех карточках

import { ozonId } from './model.mjs';

function widget(widgets, prefix) {
  for (const [id, raw] of Object.entries(widgets || {})) {
    if (!id.startsWith(prefix)) continue;
    try {
      const v = JSON.parse(raw);
      if (v && typeof v === 'object') return v;
    } catch { /* битый JSON — как будто виджета нет */ }
  }
  return null;
}

// "1 214,50 BYN" → "1214.50"; пусто или непонятно → null
export function ozonMoney(s) {
  if (s === null || s === undefined) return null;
  const t = String(s).replace(/[\s   ]/g, '').replace(/(BYN|Br|руб\.?|р\.?)$/i, '');
  const m = /^(\d+)(?:[.,](\d{1,2}))?$/.exec(t);
  if (!m) return null;
  return `${m[1]}.${(m[2] || '0').padEnd(2, '0')}`;
}

// живая страница (16.12.2026): имя магазина в sellerCell.centerBlock.title.text; name — на всякий случай
function sellerName(w) {
  if (!w) return '';
  const cell = w.sellerCell && w.sellerCell.centerBlock && w.sellerCell.centerBlock.title;
  return String((cell && cell.text) || w.name || '').trim();
}

// блок «У других продавцов / от 66,09 BYN», count — сколько других продавцов (живая карточка 16.12.2026)
function otherSellers(w) {
  if (!w || !Array.isArray(w.textRs)) return null;
  const text = w.textRs.map(x => (x && x.content) || '').join(' ');
  if (!/других продавц/i.test(text)) return null;
  const m = /от\s+([\d\s  ]+(?:[.,]\d{1,2})?)\s*BYN/i.exec(text);
  const from = m && ozonMoney(m[1]);
  const count = parseInt(w.count, 10);
  return from && count > 0 ? { from, count } : null;
}

// открытое окошко «Другие предложения от продавцов» (закладка v4, живой снимок 16.12.2026):
// строки «<продавец>» / «Перейти в магазин» / … / «66,09 BYN»; ссылок на карточки в окошке нет
export function modalSellers(modal) {
  const out = [];
  for (const m of modal || []) {
    const lines = String((m && m.text) || '').split('\n').map(s => s.trim()).filter(Boolean);
    for (let i = 1; i < lines.length; i++) {
      if (lines[i] !== 'Перейти в магазин') continue;
      for (let j = i + 1; j < lines.length && lines[j] !== 'Перейти в магазин'; j++) {
        const price = /^\d[\d\s  ]*,\d{2}\s*BYN$/.test(lines[j]) ? ozonMoney(lines[j]) : null;
        if (price) { out.push({ seller: lines[i - 1], price }); break; }
      }
    }
  }
  return out;
}

function withSellers(others, sellers) {
  if (!sellers.length) return others;
  if (others) return { ...others, sellers };
  const from = sellers.map(s => s.price).sort((a, b) => Number(a) - Number(b))[0];
  return { from, count: sellers.length, sellers };
}

export function parseOzon(msg) {
  const url = String((msg && msg.url) || '');
  const productId = /^https:\/\/(www\.)?ozon\.by\//.test(url) ? ozonId(url) : null;
  if (!productId) return { error: 'это не карточка товара Ozon' };
  const priceW = widget(msg.widgets, 'state-webPrice-');
  const price = priceW && ozonMoney(priceW.price);
  if (!price) return { error: 'цена не найдена на странице' };
  const heading = widget(msg.widgets, 'state-webProductHeading-');
  const seller = widget(msg.widgets, 'state-webCurrentSeller-');
  return {
    productId,
    url: url.replace(/[?#].*$/, ''),
    title: (heading && heading.title) || '',
    price,
    cardPrice: ozonMoney(priceW.cardPrice),
    seller: sellerName(seller),
    others: withSellers(otherSellers(widget(msg.widgets, 'state-webBestSeller-')), modalSellers(msg.modal)),
  };
}

export function findSlot(productId, catalog, manual) {
  const id = String(productId);
  for (const b of (manual && manual.ozon && manual.ozon.bindings) || []) {
    if (String(b.productId) === id) return b.slot;
  }
  for (const line of (catalog && catalog.lines) || []) for (const f of line.flavors) for (const w of f.weights) {
    if ((w.ozon || []).some(u => ozonId(u) === id)) return w.slot;
  }
  return null;
}

export function withOzonPrice(manual, entry) {
  const oz = (manual && manual.ozon) || {};
  const id = String(entry.productId);
  const prices = (oz.prices || []).filter(p => String(p.productId) !== id);
  prices.push({ ...entry });
  const bindings = (oz.bindings || []).filter(b => String(b.productId) !== id);
  bindings.push({ productId: id, slot: entry.slot });
  return { ...(manual || {}), ozon: { ...oz, prices, bindings } };
}

// ── запись в data/manual.json через GitHub API (токен владельца из localStorage) ──

export const MANUAL_API = 'https://api.github.com/repos/tgafiulin/korm/contents/data/manual.json';

export function b64encodeUtf8(text) {
  const bytes = new TextEncoder().encode(text);
  let bin = '';
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin);
}

export function b64decodeUtf8(b64) {
  const bin = atob(String(b64).replace(/\s/g, ''));
  return new TextDecoder().decode(Uint8Array.from(bin, c => c.charCodeAt(0)));
}

function githubError(status) {
  if (status === 401 || status === 403) return new Error('GitHub не принял токен: проверьте его (доступ к репозиторию korm, Contents: Read and write)');
  return new Error(`GitHub ответил ${status}`);
}

export async function saveOzonPrice({ token, entry, message, fetch = globalThis.fetch }) {
  const headers = { Authorization: `Bearer ${token}`, Accept: 'application/vnd.github+json',
    'X-GitHub-Api-Version': '2022-11-28' };
  for (let attempt = 0; attempt < 2; attempt++) {
    const r = await fetch(MANUAL_API, { headers, cache: 'no-store' });
    let manual = null;
    let sha;
    if (r.status === 404) {
      manual = null;
    } else if (r.ok) {
      const body = await r.json();
      sha = body.sha;
      manual = JSON.parse(b64decodeUtf8(body.content || '') || 'null');
    } else {
      throw githubError(r.status);
    }
    const next = withOzonPrice(manual, entry);
    const put = await fetch(MANUAL_API, {
      method: 'PUT', headers,
      body: JSON.stringify({ message, content: b64encodeUtf8(JSON.stringify(next, null, 1) + '\n'), ...(sha ? { sha } : {}) }),
    });
    if (put.ok) return next;
    if (put.status !== 409 && put.status !== 422) throw githubError(put.status);
  }
  throw new Error('manual.json одновременно меняли в другом месте — нажмите «Сохранить» ещё раз');
}

export const BOOKMARK_VERSION = 4;  // как v в js/bookmarklet.js

export function isOldBookmark(msg) {
  return !(msg && Number(msg.v) >= BOOKMARK_VERSION);
}
