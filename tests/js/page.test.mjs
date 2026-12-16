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
