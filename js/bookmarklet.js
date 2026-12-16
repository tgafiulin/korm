// Закладка «Цена Ozon → korm». Исходник; в ozon.html — его однострочная версия в href="javascript:…"
// (tests/js/bookmarklet.test.mjs следит, чтобы они совпадали; пересобрать: node js/build-bookmarklet.mjs).
// На карточке товара ozon.by собирает данные виджетов цены, названия, продавца и блоков
// продавцов/предложений (для «других продавцов»), открывает
// служебную страницу сайта и передаёт их через postMessage только ей.
(() => {
  const SITE = 'https://tgafiulin.github.io';
  const PAGE = SITE + '/korm/ozon.html';
  if (!/(^|\.)ozon\.by$/.test(location.hostname)) {
    alert('Откройте карточку товара на ozon.by');
    return;
  }
  const widgets = {};
  const ids = [];
  // цена, название, продавец и всё, что похоже на блоки продавцов/предложений (другие продавцы)
  const wanted = /^state-web(Price|ProductHeading|CurrentSeller)-|^state-.*(seller|offer)/i;
  document.querySelectorAll('div[id^="state-"]')
    .forEach(d => {
      ids.push(d.id);
      const s = d.getAttribute('data-state');
      if (s && wanted.test(d.id)) widgets[d.id] = s;
    });
  // открытое окошко (например, «Предложения продавцов»): видимый текст и ссылки на товары, без меток в адресе
  const modal = [];
  document.querySelectorAll('[role="dialog"],[aria-modal="true"],[data-widget*="odal"]').forEach(m => {
    const text = String(m.innerText || '').trim().slice(0, 20000);
    if (!text || modal.some(x => x.text === text) || modal.length >= 3) return;
    const links = [];
    m.querySelectorAll('a[href*="/product/"]').forEach(a => {
      const href = String(a.href || '').replace(/[?#].*$/, '');
      if (/\/product\//.test(href) && !links.some(l => l.href === href)) {
        links.push({ href, text: String(a.innerText || '').trim().slice(0, 300) });
      }
    });
    modal.push({ text, links });
  });
  // v — версия закладки; ids — имена всех блоков страницы (для починки разбора, без содержимого)
  const msg = { type: 'korm-ozon', v: 4, url: location.href, widgets, ids, modal };
  const w = window.open(PAGE, 'korm-ozon');
  if (!w) {
    alert('Браузер не дал открыть окно: разрешите всплывающие окна для ozon.by и нажмите закладку ещё раз');
    return;
  }
  const onMessage = e => {
    if (e.origin === SITE && e.source === w && e.data && e.data.type === 'korm-ready') {
      w.postMessage(msg, SITE);
      window.removeEventListener('message', onMessage);
    }
  };
  window.addEventListener('message', onMessage);
})();
