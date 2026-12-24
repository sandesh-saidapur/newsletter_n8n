// A failed feed is recorded and reported; the run carries on with the others.
const failed = $input.all().map((entry, i) => ({
  source: $('Load sources').itemMatching(i).json.name,
  error: String(entry.json.error?.message ?? entry.json.error ?? 'unknown error').slice(0, 300),
}));

if (failed.length === $('Load sources').all().length) {
  throw new Error(`Every feed failed. First error: ${failed[0].error}`);
}
return [{ json: { failed: JSON.stringify(failed) } }];
