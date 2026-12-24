const issueId = $input.first().json.id;
const run = $('Run summary').first().json;
const lines = [
  `Draft #${issueId} is ready. Review it: ${$env.REVIEW_BASE_URL}/issues/${issueId}`,
  '',
  $input.first().json.draft,
];
if (run.failed_feeds.length) {
  lines.push('', `Feeds that failed this run: ${run.failed_feeds.map((f) => f.source).join(', ')}`);
}
// Telegram rejects messages over 4096 characters; the review page has the full text.
return [{ json: { text: lines.join('\n').slice(0, 4000) } }];
