// Runs the n8n Code node sources outside n8n.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../workflows/code/normalise.js'), 'utf8');

function normalise(entries) {
  const $input = { all: () => entries.map((json) => ({ json })) };
  const $ = () => ({ itemMatching: () => ({ json: { name: 'Test releases' } }) });
  return JSON.parse(new Function('$input', '$', source)($input, $)[0].json.items);
}

test('tracking parameters and redirects do not create duplicates', () => {
  const items = normalise([
    { title: 'v1.0', link: 'https://example.com/a?utm_source=x#top' },
    { title: 'v1.0', link: 'https://example.com/a' },
    { title: 'v1.0', link: 'http://www.bing.com/news/apiclick.aspx?url=https%3a%2f%2fexample.com%2fa' },
  ]);
  assert.deepStrictEqual(items.map((i) => i.url), ['https://example.com/a']);
  assert.strictEqual(items[0].title, 'Test v1.0');
});

test('entries with no usable link are dropped and markup is removed', () => {
  const items = normalise([
    { title: 'bad', link: 'javascript:alert(1)' },
    { title: 'A &amp; B', link: 'https://example.com/b', contentSnippet: '<p>Hello</p>', pubDate: 'nonsense' },
  ]);
  assert.strictEqual(items.length, 1);
  assert.deepStrictEqual([items[0].title, items[0].content, items[0].published_at], ['Test A & B', 'Hello', null]);
});
