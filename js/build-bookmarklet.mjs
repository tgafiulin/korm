// Собирает однострочную закладку из js/bookmarklet.js и вписывает её в index.html (ссылка id="bm").
// Запуск после правки закладки: node js/build-bookmarklet.mjs
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

export function bookmarkletHref(src) {
  const code = src
    .split(/\r?\n/)
    .filter(line => !/^\s*\/\//.test(line))   // строки-комментарии
    .map(line => line.trim())
    .filter(Boolean)
    .join(' ');
  return 'javascript:' + encodeURIComponent(code);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const root = new URL('../', import.meta.url);
  const href = bookmarkletHref(readFileSync(new URL('js/bookmarklet.js', root), 'utf8'));
  const indexUrl = new URL('index.html', root);
  const html = readFileSync(indexUrl, 'utf8');
  const next = html.replace(/(<a id="bm"[^>]*href=")[^"]*(")/, `$1${href}$2`);
  if (next === html && !html.includes(href)) throw new Error('в index.html нет ссылки <a id="bm" href="…">');
  writeFileSync(indexUrl, next);
  console.log('закладка обновлена в index.html');
}
