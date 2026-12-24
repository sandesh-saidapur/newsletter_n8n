// Turn raw feed entries into one clean list and drop duplicate links.
// n8n's Code node sandbox has no URL global (NODE_FUNCTION_ALLOW_BUILTIN=url allows this).
const URL = globalThis.URL ?? require('url').URL;
const TRACKING = /^(utm_|fbclid$|gclid$|mc_cid$|mc_eid$|ref$|source$)/i;

function cleanUrl(raw) {
  try {
    let url = new URL(String(raw).trim());
    // Bing News wraps the real article link in a redirect.
    if (url.hostname.endsWith('bing.com') && url.searchParams.get('url')) {
      url = new URL(url.searchParams.get('url'));
    }
    if (!['http:', 'https:'].includes(url.protocol)) return null;
    url.hash = '';
    for (const key of [...url.searchParams.keys()]) {
      if (TRACKING.test(key)) url.searchParams.delete(key);
    }
    return url.toString();
  } catch {
    return null;
  }
}

const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };
const text = (value) =>
  String(value ?? '')
    .replace(/<[^>]*>/g, ' ')
    .replace(/&#(x?)([0-9a-f]+);/gi, (_, hex, n) => String.fromCodePoint(parseInt(n, hex ? 16 : 10)))
    .replace(/&(amp|lt|gt|quot|apos|nbsp);/g, (_, name) => ENTITIES[name])
    .replace(/\s+/g, ' ')
    .trim();

const seen = new Map();
$input.all().forEach((entry, i) => {
  const e = entry.json;
  const url = cleanUrl(e.link || e.guid || e.id);
  const title = text(e.title);
  if (!url || !title || seen.has(url)) return;
  const source = $('Load sources').itemMatching(i).json.name;
  const date = new Date(e.isoDate || e.pubDate || e.updated || '');
  seen.set(url, {
    url,
    // Release feeds use bare version numbers as titles.
    title: source.endsWith('releases') ? `${source.replace(' releases', '')} ${title}` : title,
    content: text(e['content:encodedSnippet'] || e.contentSnippet || e.content || e.summary).slice(0, 4000),
    source,
    published_at: isNaN(date) ? null : date.toISOString(),
  });
});

// Feeds that returned entries but yielded nothing means this node is broken.
if ($input.all().length && !seen.size) throw new Error('Every feed entry was dropped during cleaning.');

return [{ json: { items: JSON.stringify([...seen.values()]) } }];
