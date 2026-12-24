// Second pass: compare each summary with its own source text.
const drafts = $('Build draft requests').all().map((e) => e.json);
const system = `You are a strict fact checker. Compare the summary with the source.
List every claim in the summary that the source does not support. Then write corrected_summary: the same summary with those claims removed or corrected, adding nothing new. If all claims are supported, return an empty list and the summary unchanged.
${UNTRUSTED}
Reply with JSON only: {"unsupported":["..."],"corrected_summary":"..."}`;

const out = [];
$input.all().forEach((entry, i) => {
  const summary = String(parseReply(entry.json)?.summary ?? '').trim();
  if (!summary) return;
  const { body, ...item } = drafts[i];
  out.push({
    json: {
      ...item,
      summary,
      draft_tokens: tokensOf(entry.json),
      body: chatBody(system, `Summary:\n${summary}\n\n${fence(`${item.title}\n\n${item.source_text}`)}`),
    },
  });
});
if (!out.length) throw new Error('The model returned no usable summaries.');
return out;
