"""Ranking quality, accuracy, cost and speed.

`python service/metrics.py` writes docs/results.md from the database.
"""
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

# The model's top five among the items it scored in each run.
TOP5 = """
WITH ranked AS (
  SELECT scored_run_id AS run_id, human_pick,
         row_number() OVER (PARTITION BY scored_run_id
             ORDER BY 0.7 * relevance + 0.3 * novelty DESC, published_at DESC NULLS LAST, id) AS rank
  FROM items WHERE scored_run_id IS NOT NULL
)
SELECT run_id,
       count(*) FILTER (WHERE human_pick) AS picked,
       count(human_pick) AS labelled,
       count(*) AS size
FROM ranked WHERE rank <= 5 GROUP BY run_id ORDER BY run_id
"""

ISSUES = """
SELECT s.id, s.run_id, r.tokens,
       extract(epoch FROM r.finished_at - r.started_at)::int AS seconds,
       coalesce(sum(jsonb_array_length(ii.unsupported)), 0)::int AS flagged,
       count(*) FILTER (WHERE NOT ii.checked) AS unchecked_items,
       s.human_unsupported_unchecked AS human_before,
       s.human_unsupported_checked AS human_after
FROM issues s
JOIN runs r ON r.id = s.run_id
LEFT JOIN issue_items ii ON ii.issue_id = s.id
GROUP BY s.id, r.id ORDER BY s.id
"""


def collect(conn):
    ranking = conn.execute(TOP5).fetchall()
    # Only runs whose whole top five you have labelled count towards precision.
    complete = [r for r in ranking if r["labelled"] == r["size"]]
    total = sum(r["size"] for r in complete)
    return {
        "labelled_items": conn.execute(
            "SELECT count(*) AS n FROM items WHERE human_pick IS NOT NULL").fetchone()["n"],
        "precision_at_5": round(sum(r["picked"] for r in complete) / total, 3) if total else None,
        "runs_fully_labelled": len(complete),
        "ranking": ranking,
        "issues": conn.execute(ISSUES).fetchall(),
    }


def to_markdown(m):
    show = lambda v: "not measured" if v is None else v
    lines = [
        "# Results", "",
        f"- Items you labelled: {m['labelled_items']}",
        f"- Precision at 5: {show(m['precision_at_5'])} (over {m['runs_fully_labelled']} fully labelled runs)",
        "", "## Per issue", "",
        "| Issue | Tokens | Run time (s) | Flagged by checker | Items not checked | Unsupported before check (you) | After check (you) |",
        "|---|---|---|---|---|---|---|",
    ]
    for i in m["issues"]:
        lines.append("| " + " | ".join(str(show(i[k])) for k in (
            "id", "tokens", "seconds", "flagged", "unchecked_items", "human_before", "human_after")) + " |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as conn:
        out = Path(__file__).resolve().parent.parent / "docs" / "results.md"
        out.parent.mkdir(exist_ok=True)
        out.write_text(to_markdown(collect(conn)))
        print(f"wrote {out}")
