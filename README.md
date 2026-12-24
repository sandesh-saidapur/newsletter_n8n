# Pit Wall Digest

An n8n pipeline for a weekly newsletter about AI and data in motorsport. It collects news, stores only what is new, ranks it, drafts an issue, fact-checks the draft against its sources and waits for your approval. You publish it yourself.

## How it works

```
Schedule (Mon 07:00)
  → 10 RSS/Atom feeds → normalise, drop duplicate links → Postgres
  → LLM scores relevance and novelty (JSON)
  → LLM summarises the top five, from the article or feed text
  → LLM checks each summary against that text and removes unsupported claims
  → draft saved as "pending" → Telegram message (optional)
  → you approve, edit or reject it on the review page
```

| Part | Used for |
|---|---|
| n8n (installed from npm) | Schedule and pipeline |
| Postgres (local) | Items, runs, issues, your labels |
| Groq free tier or Ollama | Scoring, drafting, checking |
| FastAPI service | Review page, labelling, metrics |

Everything runs on your machine and listens on `localhost` only. No Docker.

> n8n is pinned to 2.50.19 from npm. n8n has deprecated the npm package from version 3: the 2.x line gets security fixes only, and newer versions are distributed for Docker. Moving to n8n 3 will need Docker.

## Setup

You need Node 20.19 to 24, Python 3.10+ and Postgres ([Postgres.app](https://postgresapp.com) on macOS, or set `PG_BIN`).

```bash
npm run setup
```

This installs dependencies, creates a Postgres cluster in `.data/`, and imports the workflows into n8n. Then put your [Groq API key](https://console.groq.com/keys) in `.env` as `LLM_API_KEY` (for Ollama, use the commented block instead).

```bash
npm start
```

n8n is at <http://localhost:5678> (it asks you to create a local owner account the first time) and the review page at <http://localhost:8000>. To get a draft without waiting for Monday, in a second terminal:

```bash
npm run digest
```

On Groq's free tier a run takes several minutes, because calls are spaced out (`LLM_INTERVAL_MS`).

The schedule only fires while `npm start` is running and the machine is awake.

### Telegram (optional)

Create a bot with [@BotFather](https://t.me/BotFather), send it a message, then set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `.env`. You get each draft, a list of any failed feeds, and an alert if a scheduled run fails. The review link points to `localhost`, so open it on the machine running the pipeline.

## Sources

Racecar Engineering, PMW Magazine, Motorsport.com F1, The Race, FIA news, two Bing News searches (motorsport AI; F1 team data partners), an arXiv search, and FastF1 and OpenF1 releases. Teams have no dependable official feeds, so team news comes through the search. Edit the `sources` table (seeded in [db/schema.sql](db/schema.sql)) to change the list.

## Behaviour worth knowing

- A feed that fails is recorded on the run and reported; the others carry on. The run only fails if every feed does.
- Each link is stored once. Tracking parameters are stripped before comparing.
- Only items from the last 8 days are scored (35 days for research and tool releases), at most `MAX_ITEMS_TO_SCORE` per run, shared across sources.
- An item in a pending or approved issue is not drafted again. Reject an issue to release its items.
- Running again in the same week only drafts items not already used. If none qualify, the run stops with a "Nothing to draft" error.
- A candidate with under 200 characters of source text is skipped, so an issue can have fewer than five entries.
- The fact check is an LLM judging an LLM. It can miss things; read the draft before you approve it.
- Feed and article text is untrusted. The prompts mark it as data, and nothing is published without you.

## Measuring it

| Question | How |
|---|---|
| Ranking: would you pick the model's top five? | Label about 100 items at `/label` (model scores are hidden). Reported as precision at 5 over runs whose top five you have labelled. |
| Accuracy: unsupported claims with and without the check | On each issue page, count them yourself in both drafts and save. The checker's own flag count is reported separately. |
| Cost and speed | Tokens and run time are recorded per run. |

See the numbers at <http://localhost:8000/results>, or write them to `docs/results.md` for publishing:

```bash
npm run results
```

No results are published yet: they need real weekly runs and your labels.

## Development

The workflow JSON in `workflows/` is generated. Edit `scripts/build_workflows.py` or `workflows/code/*.js`, then run `npm run build:workflows` and `npm run setup` to re-import.

```bash
node --test tests/*.test.js
```

The service tests wipe their database, so point them at a disposable one:

```bash
TEST_DATABASE_URL=postgresql://USER:PASSWORD@127.0.0.1:5433/pitwall_test .venv/bin/pytest service/tests
```

To exercise the whole pipeline without an API key, run `python3 tests/mock_llm.py` and set `LLM_BASE_URL=http://127.0.0.1:8877/v1` and `LLM_INTERVAL_MS=0`. It is a keyword stub, not a model, so it says nothing about output quality.

## Still to do

- Add a real LLM key and check draft quality.
- Label items and publish `docs/results.md`.
- Record the demo video.
