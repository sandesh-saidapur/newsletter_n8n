const requests = $('Build check requests').all().map((e) => e.json);
const runId = $('Start run').first().json.id;
let tokens = $('Parse scores').isExecuted ? $('Parse scores').first().json.tokens : 0;

const entries = $input.all().map((entry, i) => {
  const item = requests[i];
  const reply = parseReply(entry.json);
  const checked = Array.isArray(reply?.unsupported);
  tokens += item.draft_tokens + tokensOf(entry.json);
  const unsupported = checked ? reply.unsupported.map(String) : [];
  const corrected = String(reply?.corrected_summary ?? '').trim();
  return {
    item_id: item.id,
    position: i + 1,
    title: item.title,
    url: item.url,
    summary: item.summary,
    // An empty correction means nothing in the summary survived; it is left out of the draft.
    summary_checked: unsupported.length ? corrected : item.summary,
    unsupported,
    checked,
    source_text: item.source_text,
  };
});

const render = (key) => {
  const blocks = entries
    .filter((e) => e[key])
    .map((e, n) => `${n + 1}. ${e.title}\n${e[key]}\n${e.url}`);
  return `Pit Wall Digest: AI and data in motorsport\n\n${blocks.join('\n\n')}`;
};

return [{
  json: {
    payload: JSON.stringify({
      run_id: runId,
      tokens,
      draft: render('summary_checked'),
      draft_unchecked: render('summary'),
      items: entries,
    }),
  },
}];
