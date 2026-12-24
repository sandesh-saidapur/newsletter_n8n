"""A stand-in for the LLM API, for testing the pipeline without a key. Not a model.

It scores by keyword, "summarises" by copying the first sentences of the source,
and adds one invented claim to the first summary so the fact check has something to catch.
"""
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

INVENTED = "The team says this doubled its lap-time gains."
state = {"drafts": 0}


def reply(system, user):
    source = user.split("<source>\n", 1)[-1].rsplit("\n</source>", 1)[0]
    if system.startswith("You rate"):
        scores = []
        for line in source.splitlines():
            match = re.match(r"id (\d+) \| (.*)", line)
            if match:
                hit = re.search(r"\b(AI|data|simulat|model|learning|telemetry)", match[2], re.I)
                scores.append({"id": int(match[1]), "relevance": 8 if hit else 2,
                               "novelty": 5, "reason": "keyword match"})
        return {"scores": scores}
    if system.startswith("You write"):
        body = source.split("\n\n", 1)[-1]
        summary = " ".join(re.split(r"(?<=[.!?])\s+", body)[:2])[:300]
        state["drafts"] += 1
        return {"summary": f"{summary} {INVENTED}" if state["drafts"] % 5 == 1 else summary}
    summary = user.split("Summary:\n", 1)[1].split("\n\n<source>", 1)[0]
    found = [INVENTED] if INVENTED in summary else []
    return {"unsupported": found, "corrected_summary": summary.replace(INVENTED, "").strip()}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        system, user = (m["content"] for m in request["messages"])
        body = json.dumps({
            "choices": [{"message": {"content": json.dumps(reply(system, user))}}],
            "usage": {"total_tokens": (len(system) + len(user)) // 4},
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8877), Handler).serve_forever()
