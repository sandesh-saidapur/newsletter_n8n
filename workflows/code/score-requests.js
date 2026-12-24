// Score in small batches to stay inside free-tier token limits.
const BATCH = 12;
const items = $input.all().map((e) => e.json);
const system = `You rate news items for a weekly newsletter about AI and data in motorsport.
For every item give relevance 0-10 (is it about AI, data, simulation, telemetry, strategy modelling or related engineering in motorsport?) and novelty 0-10 (is it a new development rather than routine news or rehash?).
Driver gossip, race results and ticket news score 0-2 on relevance.
${UNTRUSTED}
Reply with JSON only: {"scores":[{"id":1,"relevance":0,"novelty":0,"reason":"under 15 words"}]}`;

const out = [];
for (let i = 0; i < items.length; i += BATCH) {
  const batch = items.slice(i, i + BATCH);
  const user = fence(batch.map((it) => `id ${it.id} | ${it.source} | ${it.title} | ${it.content.slice(0, 220)}`).join('\n'));
  out.push({ json: { ids: batch.map((it) => it.id), body: chatBody(system, user) } });
}
return out;
