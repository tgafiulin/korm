// Закладка «Цена Ozon → korm». Исходник; в index.html — его однострочная версия в href="javascript:…"
// (tests/js/bookmarklet.test.mjs следит, чтобы они совпадали; пересобрать: node js/build-bookmarklet.mjs).
// На карточке товара ozon.by собирает данные виджетов цены, названия и продавца, открывает
// служебную страницу сайта и передаёт их через postMessage только ей.
(() => {
  const SITE = 'https://tgafiulin.github.io';
  const PAGE = SITE + '/korm/ozon.html';
  if (!/(^|\.)ozon\.by$/.test(location.hostname)) {
    alert('Откройте карточку товара на ozon.by');
    return;
  }
  const widgets = {};
  document.querySelectorAll('div[id^="state-webPrice-"],div[id^="state-webProductHeading-"],div[id^="state-webCurrentSeller-"]')
    .forEach(d => {
      const s = d.getAttribute('data-state');
      if (s) widgets[d.id] = s;
    });
  const msg = { type: 'korm-ozon', url: location.href, widgets };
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
