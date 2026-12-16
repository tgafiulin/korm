import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const page = name => readFileSync(new URL(`../../${name}`, import.meta.url), 'utf8');

test('плашки не повторяют площадку подписью «на Wildberries» / «через Onliner»', () => {
  const html = page('index.html');
  assert.doesNotMatch(html, /через Onliner|на Wildberries'|сайт магазина/);
});

test('в окне «?» про «от» сказано и про Ozon', () => {
  const p = page('index.html').match(/<p><b>«от».*?<\/p>/s)[0];
  assert.match(p, /Ozon/);
});

test('ozon.html ведёт на главную и на README', () => {
  const html = page('ozon.html');
  assert.match(html, /href="\.\/"/);
  assert.match(html, /href="https:\/\/github\.com\/tgafiulin\/korm#/);
});

test('вкусы внутри линии не сворачиваются — одно нажатие раскрывает всё', () => {
  const html = page('index.html');
  assert.doesNotMatch(html, /<details class="fl"/);
});

test('у кормов Тумана нет мелкой подписи', () => {
  const c = JSON.parse(page('data/catalog.json'));
  const renal = c.lines.find(l => l.id === 'rc-renal');
  assert.deepEqual(renal.flavors.map(f => [f.name, f.en]), [['Renal', ''], ['Renal Select', '']]);
});

test('у плашек Ozon нет выпадающего списка', () => {
  assert.doesNotMatch(page('index.html'), /details\.sx|class="s sx/);
});
