// Модель страницы: из data/catalog.json, data/prices.json и data/manual.json строит то, что рисует index.html.
// Деньги считаются в копейках (целые числа), наружу отдаются строками "196.00".

const DAY = 24 * 60 * 60 * 1000;
const STALE_DAYS = 3;        // «цены давно не обновлялись»
const OUTDATED_DAYS = 7;     // предложение «устарело» (Ozon и площадки, которые давно не отвечают)
const MONTHS = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября',
  'октября', 'ноября', 'декабря'];

const minskParts = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Europe/Minsk', year: 'numeric', month: '2-digit', day: '2-digit',
});

function minskDate(iso) {
  const p = Object.fromEntries(minskParts.formatToParts(new Date(iso)).map(x => [x.type, x.value]));
  return { y: p.year, m: p.month, d: p.day, key: `${p.year}-${p.month}-${p.day}` };
}

const ddmm = iso => { const d = minskDate(iso); return `${d.d}.${d.m}`; };

// "196.00" → 19600; null → null
function cents(s) {
  if (s === null || s === undefined || s === '') return null;
  const m = /^(\d+)(?:[.,](\d{1,2}))?$/.exec(String(s).trim());
  if (!m) return null;
  return Number(m[1]) * 100 + Number((m[2] || '0').padEnd(2, '0'));
}

const money = c => `${Math.floor(c / 100)}.${String(c % 100).padStart(2, '0')}`;
const rubComma = c => money(c).replace('.', ',');

// цена за кг в копейках; kg — строка "12.5" (считаем в десятых долях кг, чтобы делить на целое)
function perKgCents(c, kg) {
  const tenths = Math.round(Number(kg) * 10);
  return Math.round((c * 10) / tenths);
}

const kgLabel = kg => `${String(kg).replace('.', ',')} кг`;

function plural(n, one, few, many) {
  if (n % 10 === 1 && n % 100 !== 11) return one;
  if (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 10 || n % 100 >= 20)) return few;
  return many;
}

const viaOf = site => (site === 'onliner' ? 'onliner' : site === 'wildberries' ? 'wildberries' : site === 'ozon' ? 'ozon' : 'shop');

// id товара Ozon из адреса /product/<slug>-<id>/
export function ozonId(url) {
  const m = /\/product\/(?:[^/?#]*-)?(\d+)\/?(?:[?#]|$)/.exec(String(url || ''));
  return m ? m[1] : null;
}

function chipsFor(weight, offers, ozon, ctx) {
  const chips = [];
  const onliner = new Map();
  for (const o of offers) {
    if (o.site === 'onliner') {
      if (!onliner.has(o.url)) onliner.set(o.url, []);
      onliner.get(o.url).push(o);
      continue;
    }
    let note = o.note || undefined;
    let fromPrice = false;
    if (note && /^от,?\s*/.test(note)) {
      fromPrice = true;
      note = note.replace(/^от,?\s*/, '') || undefined;
    }
    chips.push(makeChip(weight, { shop: o.shop, price: cents(o.price), inStock: !!o.in_stock && cents(o.price) !== null,
      url: o.url, via: viaOf(o.site), note, fromPrice, checkedAt: o.checked_at }, ctx));
  }
  for (const [url, group] of onliner) {
    const priced = group.filter(o => cents(o.price) !== null);
    const min = priced.length ? Math.min(...priced.map(o => cents(o.price))) : null;
    const n = group.length;
    const oldest = group.map(o => o.checked_at).sort()[0];
    chips.push(makeChip(weight, { shop: 'Onliner', price: min, inStock: min !== null, url, via: 'onliner',
      note: n > 1 ? `${n} ${plural(n, 'магазин', 'магазина', 'магазинов')}` : group[0].shop,
      fromPrice: n > 1, checkedAt: oldest }, ctx));
  }
  if (ozon.length) chips.push(ozonChip(weight, ozon, ctx));

  // по цене, «нет в наличии» — в конце
  chips.sort((a, b) => (a.inStock === b.inStock ? (a._c ?? 0) - (b._c ?? 0) : a.inStock ? -1 : 1));
  const live = chips.filter(c => c.inStock && !c._outdated);
  const low = live.length ? Math.min(...live.map(c => c._c)) : null;
  for (const c of chips) c.top = !weight.set && low !== null && c.inStock && !c._outdated && c._c === low;
  return chips;
}

// «У других продавцов от X» на карточке Ozon (из закладки)
function othersOf(e) {
  const o = e.others;
  return o && cents(o.from) !== null && Number(o.count) > 0 ? o : null;
}

const sellersLabel = n => `${n} ${plural(n, 'продавец', 'продавца', 'продавцов')}`;

// Все сохранённые карточки Ozon одного веса — одна плашка: цена «от» — минимум среди свежих
// (своя цена или «у других продавцов от»), ссылка — на карточку с этим минимумом; при нескольких
// карточках — список (chip.list) для выпадающего меню.
function ozonChip(weight, entries, ctx) {
  const isOld = e => !!e.checkedAt && ctx.now - new Date(e.checkedAt) > OUTDATED_DAYS * DAY;
  const eff = e => {
    const p = cents(e.price), o = othersOf(e);
    return o && (p === null || cents(o.from) < p) ? cents(o.from) : p;
  };
  const fresh = entries.filter(e => !isOld(e) && eff(e) !== null);
  const pool = fresh.length ? fresh : entries;
  const priced = pool.filter(e => eff(e) !== null).sort((a, b) => eff(a) - eff(b));
  const best = priced[0] || pool[0];
  const price = eff(best);
  // продавцы из окошка «другие продавцы» (без своих карточек — ссылка на карточку, где окошко)
  const key = s => String(s || '').trim().toLowerCase();
  const saved = new Set(entries.map(e => key(e.seller)).filter(Boolean));
  const derived = [];
  for (const e of entries) {
    for (const s of (othersOf(e) && othersOf(e).sellers) || []) {
      if (!s || cents(s.price) === null || saved.has(key(s.seller)) || derived.some(d => key(d.seller) === key(s.seller))) continue;
      derived.push({ seller: String(s.seller), _c: cents(s.price), url: e.url, old: isOld(e) });
    }
  }
  const named = new Set([...saved, ...derived.map(d => key(d.seller))]).size;
  const n = Math.max(pool.length, named, ...pool.map(e => (othersOf(e) ? Number(othersOf(e).count) + 1 : 1)));
  const notes = [];
  if (n > 1) notes.push(sellersLabel(n));
  const card = cents(best.cardPrice);
  if (entries.length === 1 && card !== null) notes.push(`с Ozon Картой ${rubComma(card)} BYN`);
  const chip = makeChip(weight, { shop: 'Ozon', price, inStock: price !== null, url: best.url, via: 'ozon',
    note: notes.join(', ') || undefined, fromPrice: n > 1, checkedAt: best.checkedAt, manual: true }, ctx);
  if (entries.length > 1 || derived.length) {
    const http = u => (/^https?:\/\//i.test(String(u || '')) ? u : null);
    const own = entries.map(e => {
      const p = cents(e.price), c = cents(e.cardPrice);
      const item = { seller: e.seller || 'Ozon', price: p !== null ? money(p) : null,
        url: /^https?:\/\//i.test(String(e.url || '')) ? e.url : null };
      const ns = [];
      if (c !== null) ns.push(`с Ozon Картой ${rubComma(c)} BYN`);
      if (isOld(e)) ns.push(`устарела, проверено ${ddmm(e.checkedAt)}`);
      if (ns.length) item.note = ns.join(', ');
      return [p ?? Infinity, item];
    });
    const fromModal = derived.map(d => [d._c, { seller: d.seller, price: money(d._c), url: http(d.url),
      note: d.old ? 'из «других продавцов» на карточке, устарела' : 'из «других продавцов» на карточке' }]);
    chip.list = [...own, ...fromModal].sort((a, b) => a[0] - b[0]).map(x => x[1]);
    if (n > chip.list.length) chip.more = n - chip.list.length;  // остальные — в «других продавцах» на карточке
  }
  return chip;
}

function makeChip(weight, x, ctx) {
  const chip = {
    shop: x.shop,
    price: x.price !== null ? money(x.price) : null,
    perKg: x.price !== null ? money(perKgCents(x.price, weight.kg)) : null,
    url: /^https?:\/\//i.test(String(x.url || '')) ? x.url : null,   // только http(s): ссылки идут в href
    via: x.via,
    fromPrice: !!x.fromPrice,
    top: false,
    inStock: x.inStock,
  };
  const notes = x.note ? [x.note] : [];
  const outdated = x.checkedAt && ctx.now - new Date(x.checkedAt) > OUTDATED_DAYS * DAY;
  if (outdated) notes.push('устарела');
  if (notes.length) chip.note = notes.join(', ');
  if (x.checkedAt && minskDate(x.checkedAt).key !== ctx.collectedKey) {
    chip.checkedLabel = `проверено ${x.manual ? 'вручную ' : ''}${ddmm(x.checkedAt)}`;
  }
  Object.defineProperty(chip, '_c', { value: x.price, enumerable: false });
  Object.defineProperty(chip, '_outdated', { value: !!outdated, enumerable: false });
  return chip;
}

function bestOf(weights) {
  let best;
  for (const w of weights) {
    if (w.set) continue;
    for (const c of w.chips) {
      if (!c.inStock || c._outdated || c._c === null) continue;
      const p = perKgCents(c._c, w.kg);
      if (!best || p < best._p) best = { _p: p, label: w.label, shop: c.shop };
    }
  }
  return best;
}

// подпись вкуса без повтора названия: «Renal» + «Renal Canine (RF14)» → «Canine (RF14)»
function subOf(f) {
  const en = f.en || '';
  return f.name && en.startsWith(f.name + ' ') ? en.slice(f.name.length + 1) : en;
}

export function buildView(catalog, prices, manual, now) {
  if (!prices || !catalog) return { error: 'цены не загрузились', general: [], dogs: [], stale: false };
  now = now instanceof Date ? now : new Date(now);
  const collected = minskDate(prices.collected_at);
  const ctx = { now, collectedKey: collected.key };

  const bySlot = new Map();
  for (const o of prices.offers || []) {
    if (!bySlot.has(o.slot)) bySlot.set(o.slot, []);
    bySlot.get(o.slot).push(o);
  }

  // Ozon: слот из записи, из привязок manual.json или из карточек ozon в каталоге
  const ozonSlot = new Map();
  for (const line of catalog.lines) for (const f of line.flavors) for (const w of f.weights) {
    for (const url of w.ozon || []) { const id = ozonId(url); if (id) ozonSlot.set(id, w.slot); }
  }
  const oz = (manual && manual.ozon) || {};
  for (const b of oz.bindings || []) ozonSlot.set(String(b.productId), b.slot);
  const ozonBySlot = new Map();
  for (const e of oz.prices || []) {
    const slot = e.slot || ozonSlot.get(String(e.productId));
    if (!slot) continue;
    if (!ozonBySlot.has(slot)) ozonBySlot.set(slot, []);
    ozonBySlot.get(slot).push(e);
  }

  const lines = catalog.lines.map(line => {
    const flavors = line.flavors.map(f => {
      const weights = f.weights.map(w => {
        const view = { slot: w.slot, label: w.label || kgLabel(w.kg), kg: w.kg, set: !!w.set, chips: [] };
        view.chips = chipsFor(view, bySlot.get(w.slot) || [], ozonBySlot.get(w.slot) || [], ctx);
        return view;
      });
      const b = bestOf(weights);
      return { name: f.name, en: f.en, weights, _b: b };
    });
    let lb;
    for (const f of flavors) if (f._b && (!lb || f._b._p < lb._p)) lb = { ...f._b, flavor: f.name };
    const pub = b => (b ? { perKg: money(b._p), label: b.label, shop: b.shop, flavor: b.flavor } : undefined);
    const fv = flavors.map(f => {
      const out = { name: f.name, en: f.en, sub: subOf(f), weights: f.weights };
      if (f._b) out.best = pub({ ...f._b, flavor: f.name });
      return out;
    });
    const view = { id: line.id, title: line.title, note: line.note, dog: line.dog || null, flavors: fv };
    if (lb) view.best = pub(lb);
    return view;
  });

  return {
    collectedAt: prices.collected_at,
    collectedLabel: `${Number(collected.d)} ${MONTHS[Number(collected.m) - 1]} ${collected.y}`,
    stale: now - new Date(prices.collected_at) > STALE_DAYS * DAY,
    general: lines.filter(l => !l.dog),
    dogs: lines.filter(l => l.dog),
  };
}
