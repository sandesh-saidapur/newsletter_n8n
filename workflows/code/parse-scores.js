const requests = $('Build score requests').all();
const clamp = (n) => Math.max(0, Math.min(10, Math.round(Number(n))));
const scores = [];
let tokens = 0;

$input.all().forEach((entry, i) => {
  tokens += tokensOf(entry.json);
  const allowed = new Set(requests[i].json.ids);
  for (const s of parseReply(entry.json)?.scores ?? []) {
    const id = Number(s.id);
    if (!allowed.delete(id) || !Number.isFinite(Number(s.relevance)) || !Number.isFinite(Number(s.novelty))) continue;
    scores.push({ id, relevance: clamp(s.relevance), novelty: clamp(s.novelty), reason: String(s.reason ?? '').slice(0, 200) });
  }
});

if (!scores.length) {
  const first = $input.first().json;
  throw new Error(`Scoring returned nothing usable: ${JSON.stringify(first.error ?? first).slice(0, 400)}`);
}
return [{ json: { scores: JSON.stringify(scores), tokens } }];
