// Разбор данных карточки Ozon, которые присылает закладка, и запись цены в data/manual.json.
//
// Формат сообщения закладки: { type: "korm-ozon", url, widgets: { "<id div>": "<data-state>" } }.
// Виджеты (по дизайну; формат НЕ проверен живой страницей — см. tests/js/fixtures):
//   state-webPrice-…           { price, cardPrice, originalPrice, isAvailable }
//   state-webProductHeading-…  { title }
//   state-webCurrentSeller-…   { name }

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

export function parseOzon(msg) {
  const url = String((msg && msg.url) || '');
  const productId = ozonId(url);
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
    seller: (seller && seller.name) || '',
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
