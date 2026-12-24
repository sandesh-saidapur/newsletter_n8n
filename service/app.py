"""Review, labelling and evaluation pages for Pit Wall Digest. Binds to localhost only."""
import os
from html import escape

import psycopg
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from psycopg.rows import dict_row

from metrics import collect, to_markdown

app = FastAPI(title="Pit Wall Digest")


def db():
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as conn:
        yield conn


def same_origin(request: Request):
    """Refuse form posts sent by other websites open in your browser."""
    origin = request.headers.get("origin")
    if origin and origin.split("//", 1)[-1] != request.headers.get("host"):
        raise HTTPException(403, "cross-site request refused")


@app.middleware("http")
async def local_hosts_only(request: Request, call_next):
    if request.url.hostname not in ("localhost", "127.0.0.1", "testserver"):
        return PlainTextResponse("unknown host", status_code=400)
    return await call_next(request)


def page(title, body):
    return HTMLResponse(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(title)}</title>
<style>
 body{{font:16px/1.5 system-ui,sans-serif;max-width:48rem;margin:2rem auto;padding:0 1rem}}
 textarea{{width:100%;box-sizing:border-box;font:14px/1.5 ui-monospace,monospace}}
 button{{font:inherit;padding:.4rem 1rem;margin-right:.5rem}}
 input[type=number]{{width:4rem}} .flag{{color:#b00020}} details{{margin:.3rem 0 1rem}}
 @media(prefers-color-scheme:dark){{body{{background:#111;color:#eee}} a{{color:#8ab4f8}} .flag{{color:#ff8a80}}}}
</style>
<nav><a href="/">Issues</a> · <a href="/label">Label items</a> · <a href="/results">Results</a></nav>
<h1>{escape(title)}</h1>{body}</html>""")


def link(url, text):
    safe = url if url.startswith(("http://", "https://")) else "#"
    return f'<a href="{escape(safe)}" rel="noreferrer noopener" target="_blank">{escape(text)}</a>'


@app.get("/health")
def health(conn=Depends(db)):
    conn.execute("SELECT 1")
    return {"ok": True}


@app.get("/")
def index(conn=Depends(db)):
    rows = conn.execute("SELECT id, status, created_at FROM issues ORDER BY id DESC").fetchall()
    items = "".join(
        f'<li><a href="/issues/{r["id"]}">Issue {r["id"]}</a> · {r["created_at"]:%d %b %Y} · {r["status"]}</li>'
        for r in rows
    )
    return page("Issues", f"<ul>{items}</ul>" if rows else "<p>No drafts yet. Run the workflow first.</p>")


@app.get("/issues/{issue_id}")
def review(issue_id: int, conn=Depends(db)):
    issue = conn.execute("SELECT * FROM issues WHERE id = %s", [issue_id]).fetchone()
    if not issue:
        raise HTTPException(404, "no such issue")
    entries = conn.execute(
        """SELECT ii.*, i.title, i.url FROM issue_items ii JOIN items i ON i.id = ii.item_id
           WHERE issue_id = %s ORDER BY position""", [issue_id]).fetchall()

    checks = ""
    for e in entries:
        if not e["checked"]:
            verdict = '<p class="flag">Not fact-checked: the check step failed. Verify this one yourself.</p>'
        elif e["unsupported"]:
            claims = "".join(f"<li>{escape(str(c))}</li>" for c in e["unsupported"])
            verdict = (f'<p class="flag">Flagged as unsupported:</p><ul class="flag">{claims}</ul>'
                       f"<p><b>Before the check:</b> {escape(e['summary'])}</p>")
        else:
            verdict = "<p>No unsupported claims found.</p>"
        checks += (f"<h3>{e['position']}. {link(e['url'], e['title'])}</h3>{verdict}"
                   f"<details><summary>Source text</summary><p>{escape(e['source_text'])}</p></details>")

    value = lambda v: "" if v is None else v
    pending = issue["status"] == "pending"
    buttons = ('<button name="action" value="approve">Approve</button>'
               '<button name="action" value="reject">Reject</button>') if pending else ""
    text = issue["approved_text"] or issue["draft"]
    body = f"""<p>Status: <b>{issue["status"]}</b></p>
<form method="post" action="/issues/{issue_id}">
<textarea name="text" rows="24" {"" if pending else "readonly"}>{escape(text)}</textarea>
<p>Optional audit for the accuracy metric. Unsupported claims you count yourself:
before the check <input type="number" min="0" name="unchecked" value="{value(issue["human_unsupported_unchecked"])}">
after it <input type="number" min="0" name="checked" value="{value(issue["human_unsupported_checked"])}"></p>
<p>{buttons}<button name="action" value="save">Save audit</button></p></form>
<p>After approving, copy the text above and post it to LinkedIn yourself.</p>
<details><summary>Draft before the fact check</summary><pre style="white-space:pre-wrap">{escape(issue["draft_unchecked"])}</pre></details>
<h2>Fact check</h2>{checks}"""
    return page(f"Issue {issue_id}", body)


@app.post("/issues/{issue_id}", dependencies=[Depends(same_origin)])
def decide(issue_id: int, action: str = Form(), text: str = Form(""),
           unchecked: str = Form(""), checked: str = Form(""), conn=Depends(db)):
    if action not in ("approve", "reject", "save"):
        raise HTTPException(422, "unknown action")
    try:
        audit = [int(v) if v.strip() else None for v in (unchecked, checked)]
    except ValueError:
        raise HTTPException(422, "claim counts must be whole numbers")
    if any(v is not None and v < 0 for v in audit):
        raise HTTPException(422, "claim counts cannot be negative")

    row = conn.execute(
        """UPDATE issues SET human_unsupported_unchecked = %s, human_unsupported_checked = %s
           WHERE id = %s RETURNING status""", [*audit, issue_id]).fetchone()
    if not row:
        raise HTTPException(404, "no such issue")

    if action != "save":
        if row["status"] != "pending":
            raise HTTPException(409, "this issue has already been decided")
        text = text.replace("\r\n", "\n").strip()
        if action == "approve" and not text:
            raise HTTPException(422, "cannot approve an empty draft")
        conn.execute(
            "UPDATE issues SET status = %s, approved_text = %s, decided_at = now() WHERE id = %s",
            ["approved" if action == "approve" else "rejected",
             text if action == "approve" else None, issue_id])
    return RedirectResponse(f"/issues/{issue_id}", status_code=303)


@app.get("/label")
def label(conn=Depends(db)):
    """Blind labelling: the model's scores are deliberately not shown."""
    done = conn.execute("SELECT count(*) AS n FROM items WHERE human_pick IS NOT NULL").fetchone()["n"]
    item = conn.execute(
        """SELECT id, title, url, source, content FROM items
           WHERE human_pick IS NULL AND relevance IS NOT NULL
           ORDER BY scored_run_id DESC, md5(url) LIMIT 1""").fetchone()
    if not item:
        return page("Label items", f"<p>Nothing left to label. {done} labelled so far.</p>")
    return page("Label items", f"""<p>{done} labelled. Target: about 100.</p>
<h2>{link(item["url"], item["title"])}</h2><p>{escape(item["source"])}</p><p>{escape(item["content"][:600])}</p>
<form method="post" action="/label/{item["id"]}"><p>Would you put this in your newsletter?</p>
<button name="pick" value="yes">Yes</button><button name="pick" value="no">No</button></form>""")


@app.post("/label/{item_id}", dependencies=[Depends(same_origin)])
def save_label(item_id: int, pick: str = Form(), conn=Depends(db)):
    if pick not in ("yes", "no"):
        raise HTTPException(422, "pick must be yes or no")
    conn.execute("UPDATE items SET human_pick = %s WHERE id = %s", [pick == "yes", item_id])
    return RedirectResponse("/label", status_code=303)


@app.get("/metrics")
def metrics(conn=Depends(db)):
    return collect(conn)


@app.get("/results")
def results(conn=Depends(db)):
    return page("Results", f'<pre style="white-space:pre-wrap">{escape(to_markdown(collect(conn)))}</pre>')
