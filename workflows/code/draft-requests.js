// Get source text for the best candidates and keep the first five that have enough of it.
const TOP = 5;
const MIN_CHARS = 200;
const candidates = $('Select candidates').all().map((e) => e.json);

function paragraphs(html) {
  const cleaned = String(html ?? '').replace(/<(script|style|nav|header|footer|aside)\b[\s\S]*?<\/\1>/gi, ' ');
  return (cleaned.match(/<(p|blockquote)\b[^>]*>[\s\S]*?<\/\1>/gi) ?? [])
    .map((p) => p.replace(/<[^>]*>/g, ' ').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&#8217;|&rsquo;/g, "'").replace(/\s+/g, ' ').trim())
    .filter((p) => p.length > 60)
    .join('\n');
}

const chosen = [];
$input.all().forEach((entry, i) => {
  if (chosen.length >= TOP) return;
  const item = candidates[i];
  const page = paragraphs(entry.json.page);
  const source_text = (page.length > item.content.length ? page : item.content).slice(0, 3500);
  if (source_text.length >= MIN_CHARS) chosen.push({ ...item, source_text });
});
if (!chosen.length) throw new Error('Nothing to draft: no unused candidate had enough source text to summarise.');

const system = `You write for a weekly newsletter about AI and data in motorsport.
Summarise the item in 2-3 plain sentences (under 70 words). Use only facts stated in the source. Do not add background, numbers or opinions that are not there. Do not include links.
${UNTRUSTED}
Reply with JSON only: {"summary":"..."}`;

return chosen.map((item) => ({
  json: { ...item, body: chatBody(system, fence(`${item.title}\n\n${item.source_text}`)) },
}));
