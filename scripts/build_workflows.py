"""Generate the n8n workflow JSON from this file and workflows/code/*.js.

The JSON holds no secrets: keys are read from environment variables at run time.
"""
import json
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CODE = ROOT / "workflows" / "code"
PG = {"postgres": {"id": "pitwallpg0000001", "name": "Pit Wall Postgres"}}


def node(name, type_, version, x, y, params, **extra):
    return {
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"pitwall/{name}")),
        "name": name,
        "type": f"n8n-nodes-base.{type_}",
        "typeVersion": version,
        "position": [x, y],
        "parameters": params,
        **extra,
    }


def code(name, x, y, file, llm=False, **extra):
    source = (CODE / file).read_text()
    if llm:
        source = (CODE / "lib-llm.js").read_text() + "\n" + source
    return node(name, "code", 2, x, y, {"jsCode": source}, **extra)


def sql(name, x, y, query, values=None, **extra):
    options = {"queryReplacement": values} if values else {}
    return node(
        name, "postgres", 2.6, x, y,
        {"operation": "executeQuery", "query": query, "options": options},
        credentials=PG, **extra,
    )


def llm(name, x, y):
    return node(
        name, "httpRequest", 4.2, x, y,
        {
            "method": "POST",
            "url": "={{ $env.LLM_BASE_URL }}/chat/completions",
            "sendHeaders": True,
            "headerParameters": {"parameters": [
                {"name": "Authorization", "value": "=Bearer {{ $env.LLM_API_KEY }}"},
            ]},
            "sendBody": True,
            "specifyBody": "json",
            "jsonBody": "={{ JSON.stringify($json.body) }}",
            "options": {
                "timeout": 180000,
                # One request at a time, spaced out for free-tier rate limits.
                "batching": {"batch": {"batchSize": 1, "batchInterval": "={{ Number($env.LLM_INTERVAL_MS) }}"}},
            },
        },
        retryOnFail=True, maxTries=3, waitBetweenTries=5000,
        onError="continueRegularOutput",
    )


def has_telegram(name, x, y):
    return node(name, "if", 2.2, x, y, {"conditions": {
        "options": {"caseSensitive": True, "typeValidation": "loose", "version": 2},
        "combinator": "and",
        "conditions": [{
            "id": "telegram", "leftValue": "={{ $env.TELEGRAM_BOT_TOKEN }}", "rightValue": "",
            "operator": {"type": "string", "operation": "notEmpty", "singleValue": True},
        }],
    }, "options": {}})


def telegram(name, x, y):
    return node(
        name, "httpRequest", 4.2, x, y,
        {
            "method": "POST",
            "url": "=https://api.telegram.org/bot{{ $env.TELEGRAM_BOT_TOKEN }}/sendMessage",
            "sendBody": True,
            "specifyBody": "json",
            "jsonBody": "={{ JSON.stringify({ chat_id: $env.TELEGRAM_CHAT_ID, text: $('%s').first().json.text, disable_web_page_preview: true }) }}"
            % ("Format message" if name == "Send Telegram" else "Format alert"),
            "options": {},
        },
        retryOnFail=True, maxTries=3, waitBetweenTries=5000,
    )


def connect(edges):
    out = {}
    for source, target, *index in edges:
        index = index[0] if index else 0
        main = out.setdefault(source, {"main": []})["main"]
        while len(main) <= index:
            main.append([])
        main[index].append({"node": target, "type": "main", "index": 0})
    return out


def digest():
    nodes = [
        node("Every Monday 07:00", "scheduleTrigger", 1.2, 0, 200, {"rule": {"interval": [
            {"field": "weeks", "triggerAtDay": [1], "triggerAtHour": 7}]}}),
        node("Run manually", "manualTrigger", 1, 0, 400, {}),
        sql("Start run", 220, 300, "INSERT INTO runs DEFAULT VALUES RETURNING id;"),
        sql("Load sources", 440, 300, "SELECT name, url FROM sources WHERE enabled ORDER BY name;"),
        node("Fetch feed", "rssFeedRead", 1.2, 660, 300, {"url": "={{ $json.url }}", "options": {}},
             onError="continueErrorOutput", retryOnFail=True, maxTries=2, waitBetweenTries=3000),
        code("Normalise and dedupe", 880, 300, "normalise.js"),
        code("Collect failed feeds", 880, 80, "failed-feeds.js"),
        sql("Record failed feeds", 1100, 80,
            "UPDATE runs SET failed_feeds = $1::jsonb WHERE id = $2;",
            "={{ [ $json.failed, $('Start run').first().json.id ] }}"),
        sql("Store new items", 1100, 300, """WITH inserted AS (
  INSERT INTO items (url, title, content, source, published_at, run_id)
  SELECT url, title, content, source, published_at, $2::int
  FROM jsonb_to_recordset($1::jsonb)
    AS r(url text, title text, content text, source text, published_at timestamptz)
  ON CONFLICT (url) DO NOTHING
  RETURNING 1
)
UPDATE runs SET new_items = (SELECT count(*) FROM inserted) WHERE id = $2::int
RETURNING new_items;""", "={{ [ $json.items, $('Start run').first().json.id ] }}"),
        # Round-robin across sources so one busy feed cannot fill the whole quota.
        sql("Select unscored", 1320, 300, """SELECT id, source, title, content FROM (
  SELECT *, row_number() OVER (PARTITION BY source ORDER BY published_at DESC NULLS LAST) AS rank
  FROM recent_items
  WHERE relevance IS NULL
) t
ORDER BY rank, published_at DESC NULLS LAST
LIMIT $1::int;""", "={{ [ Number($env.MAX_ITEMS_TO_SCORE) ] }}", alwaysOutputData=True),
        node("Anything to score?", "if", 2.2, 1540, 300, {"conditions": {
            "options": {"caseSensitive": True, "typeValidation": "loose", "version": 2},
            "combinator": "and",
            "conditions": [{
                "id": "has-id", "leftValue": "={{ $json.id }}", "rightValue": "",
                "operator": {"type": "number", "operation": "exists", "singleValue": True},
            }],
        }, "options": {}}),
        code("Build score requests", 1760, 200, "score-requests.js", llm=True),
        llm("LLM: score", 1980, 200),
        code("Parse scores", 2200, 200, "parse-scores.js", llm=True),
        sql("Save scores", 2420, 200, """UPDATE items i
SET relevance = s.relevance, novelty = s.novelty, score_reason = s.reason, scored_run_id = $2::int
FROM jsonb_to_recordset($1::jsonb) AS s(id int, relevance int, novelty int, reason text)
WHERE i.id = s.id;""", "={{ [ $json.scores, $('Start run').first().json.id ] }}"),
        sql("Select candidates", 2640, 300, """SELECT id, url, title, content FROM recent_items
WHERE relevance >= 4
  AND id NOT IN (
    SELECT ii.item_id FROM issue_items ii JOIN issues s ON s.id = ii.issue_id
    WHERE s.status <> 'rejected')
ORDER BY 0.7 * relevance + 0.3 * novelty DESC, published_at DESC NULLS LAST
LIMIT 10;""", executeOnce=True),
        node("Fetch article", "httpRequest", 4.2, 2860, 300, {
            "url": "={{ $json.url }}",
            "sendHeaders": True,
            "headerParameters": {"parameters": [{"name": "User-Agent", "value": "PitWallDigest/1.0"}]},
            "options": {
                "timeout": 20000,
                "response": {"response": {"responseFormat": "text", "outputPropertyName": "page"}},
            },
        }, onError="continueRegularOutput"),
        code("Build draft requests", 3080, 300, "draft-requests.js", llm=True),
        llm("LLM: draft", 3300, 300),
        code("Build check requests", 3520, 300, "check-requests.js", llm=True),
        llm("LLM: fact check", 3740, 300),
        code("Assemble issue", 3960, 300, "assemble.js", llm=True),
        sql("Save issue", 4180, 300, """WITH p AS (SELECT $1::jsonb AS j),
issue AS (
  INSERT INTO issues (run_id, draft, draft_unchecked)
  SELECT (j->>'run_id')::int, j->>'draft', j->>'draft_unchecked' FROM p
  RETURNING id, draft
),
links AS (
  INSERT INTO issue_items (issue_id, item_id, position, summary, summary_checked, unsupported, checked, source_text)
  SELECT issue.id, r.item_id, r.position, r.summary, r.summary_checked, r.unsupported, r.checked, r.source_text
  FROM issue, p, jsonb_to_recordset(p.j->'items')
    AS r(item_id int, position int, summary text, summary_checked text, unsupported jsonb, checked boolean, source_text text)
)
SELECT id, draft FROM issue;""", "={{ [ $json.payload ] }}"),
        sql("Run summary", 4400, 300,
            "UPDATE runs SET finished_at = now(), tokens = $2::int WHERE id = $1::int RETURNING failed_feeds;",
            "={{ [ $('Start run').first().json.id, JSON.parse($('Assemble issue').first().json.payload).tokens ] }}"),
        code("Format message", 4620, 300, "notify.js"),
        has_telegram("Telegram configured?", 4840, 300),
        telegram("Send Telegram", 5060, 280),
    ]
    # "Format message" reads the saved issue, not the run summary that feeds it.
    for n in nodes:
        if n["name"] == "Format message":
            n["parameters"]["jsCode"] = n["parameters"]["jsCode"].replace(
                "$input.first().json", "$('Save issue').first().json")
    edges = [
        ("Every Monday 07:00", "Start run"), ("Run manually", "Start run"),
        ("Start run", "Load sources"), ("Load sources", "Fetch feed"),
        ("Fetch feed", "Normalise and dedupe", 0), ("Fetch feed", "Collect failed feeds", 1),
        ("Collect failed feeds", "Record failed feeds"),
        ("Normalise and dedupe", "Store new items"), ("Store new items", "Select unscored"),
        ("Select unscored", "Anything to score?"),
        ("Anything to score?", "Build score requests", 0), ("Anything to score?", "Select candidates", 1),
        ("Build score requests", "LLM: score"), ("LLM: score", "Parse scores"),
        ("Parse scores", "Save scores"), ("Save scores", "Select candidates"),
        ("Select candidates", "Fetch article"), ("Fetch article", "Build draft requests"),
        ("Build draft requests", "LLM: draft"), ("LLM: draft", "Build check requests"),
        ("Build check requests", "LLM: fact check"), ("LLM: fact check", "Assemble issue"),
        ("Assemble issue", "Save issue"), ("Save issue", "Run summary"),
        ("Run summary", "Format message"), ("Format message", "Telegram configured?"),
        ("Telegram configured?", "Send Telegram", 0),
    ]
    return {
        "id": "pitwalldigest001",
        "name": "Pit Wall Digest",
        "active": False,
        "nodes": nodes,
        "connections": connect(edges),
        "settings": {"executionOrder": "v1", "errorWorkflow": "pitwallerrors001"},
    }


def error_alert():
    alert = """const e = $input.first().json;
const where = e.execution?.lastNodeExecuted ?? e.trigger?.error?.node?.name ?? 'unknown node';
const message = e.execution?.error?.message ?? e.trigger?.error?.message ?? 'unknown error';
return [{ json: { text: `Pit Wall Digest failed at "${where}": ${message}`.slice(0, 1000) } }];
"""
    nodes = [
        node("On workflow error", "errorTrigger", 1, 0, 0, {}),
        node("Format alert", "code", 2, 220, 0, {"jsCode": alert}),
        has_telegram("Telegram configured?", 440, 0),
        telegram("Send alert", 660, -20),
    ]
    edges = [("On workflow error", "Format alert"), ("Format alert", "Telegram configured?"),
             ("Telegram configured?", "Send alert", 0)]
    return {
        "id": "pitwallerrors001",
        "name": "Pit Wall Digest: error alert",
        "active": False,
        "nodes": nodes,
        "connections": connect(edges),
        "settings": {"executionOrder": "v1"},
    }


if __name__ == "__main__":
    for filename, workflow in [("pit-wall-digest.json", digest()), ("error-alert.json", error_alert())]:
        (ROOT / "workflows" / filename).write_text(json.dumps(workflow, indent=2) + "\n")
        print("wrote", filename)
