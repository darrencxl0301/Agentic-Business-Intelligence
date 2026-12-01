
"""Fallback path: free-form SQL tool loop for questions the structured pipeline cannot express."""
import json
import os
import time

from contract import log, trace
from prompts import CLASSIFIER, system_prompt
from sql_tool import execute_sql

TOTAL_BUDGET_S = 100          # the brief allows 2 minutes per question
MAX_TOOL_CALLS = 8
MAX_ROWS_TO_MODEL = 200

RUN_SQL_TOOL = {
    "type": "function",
    "name": "run_sql",
    "description": "Run ONE read-only DuckDB SELECT query on the claims database and get columns and rows back "
                   "(or an error message to fix).",
    "parameters": {
        "type": "object",
        "properties": {"sql": {"type": "string", "description": "A single SELECT or WITH query."}},
        "required": ["sql"],
        "additionalProperties": False,
    },
}


def _client():
    from openai import OpenAI
    return OpenAI(timeout=60, max_retries=2, default_headers={"Accept-Encoding": "gzip, deflate"})


def _kw():
    effort = os.environ.get("REASONING_EFFORT")
    return {"reasoning": {"effort": effort}} if effort else {}


def _models():
    return (os.environ.get("MODEL_EASY", "gpt-6-luna"), os.environ.get("MODEL_HARD", "gpt-6-sol"))


class Run:
    def __init__(self):
        self.t0 = time.monotonic()
        self.path = []
        self.sql = []
        self.last = None
        self.models = []
        self.tokens = 0

    def elapsed(self):
        return time.monotonic() - self.t0

    def add(self, **ev):
        ev["t"] = round(self.elapsed(), 2)
        self.path.append(ev)
        trace(ev["type"], **{k: v for k, v in ev.items() if k != "type"})
        if os.environ.get("AGENT_VERBOSE"):                   # stage log on stderr, off by default; TRACE_FILE still gets every event
            log(json.dumps(ev, default=str)[:300])


def route(client, question: str, run: Run) -> str:
    easy, _ = _models()
    t = time.monotonic()
    try:
        r = client.responses.create(model=easy, instructions=CLASSIFIER, input=question, **_kw())
        txt = r.output_text.strip()
        level = "hard" if "hard" in txt.lower() or "easy" not in txt.lower() else "easy"
    except Exception as e:
        log(f"router failed: {e}")
        level, txt = "hard", f"router error: {e}"
    run.add(type="route", model=easy, difficulty=level, ms=int((time.monotonic() - t) * 1000))
    return level


def _tok(resp):
    u = getattr(resp, "usage", None)
    return int(getattr(u, "total_tokens", 0) or 0)


def _tool_payload(res: dict) -> str:
    rows = res["rows"][:MAX_ROWS_TO_MODEL]
    out = {"columns": res["columns"], "rows": rows, "row_count": len(res["rows"])}
    if res["truncated"] or len(res["rows"]) > MAX_ROWS_TO_MODEL:
        out["note"] = "result truncated"
    return json.dumps(out, default=str)


def loop(client, model: str, question: str, as_of: str, run: Run) -> tuple[str | None, bool]:
    """Returns (final_text, gave_up_on_errors)."""
    run.models.append(model)
    instructions = system_prompt(as_of)
    kw = _kw()
    t = time.monotonic()
    resp = client.responses.create(model=model, instructions=instructions, input=question,
                                   tools=[RUN_SQL_TOOL], **kw)
    run.tokens += _tok(resp)
    run.add(type="llm", model=model, ms=int((time.monotonic() - t) * 1000))
    calls, errors_in_row = 0, 0
    while True:
        tool_calls = [o for o in resp.output if o.type == "function_call"]
        if not tool_calls:
            return resp.output_text, False
        outputs = []
        for tc in tool_calls:
            calls += 1
            try:
                sql = json.loads(tc.arguments)["sql"]
            except Exception:
                sql = ""
            t = time.monotonic()
            try:
                res = execute_sql(sql, as_of)
                run.sql.append(res["sql"])
                run.last = res
                errors_in_row = 0
                payload = _tool_payload(res)
                run.add(type="sql", ok=True, rows=len(res["rows"]), ms=int((time.monotonic() - t) * 1000), sql=res["sql"])
            except Exception as e:
                errors_in_row += 1
                payload = json.dumps({"error": str(e)[:400]})
                run.add(type="sql", ok=False, error=str(e)[:200], ms=int((time.monotonic() - t) * 1000), sql=sql)
            outputs.append({"type": "function_call_output", "call_id": tc.call_id, "output": payload})
        if calls >= MAX_TOOL_CALLS or run.elapsed() > TOTAL_BUDGET_S:
            run.add(type="stop", reason="tool-call or time budget reached")
            return None, errors_in_row > 0
        if errors_in_row >= 3:
            return None, True
        t = time.monotonic()
        resp = client.responses.create(model=model, instructions=instructions, previous_response_id=resp.id,
                                       input=outputs, tools=[RUN_SQL_TOOL], **kw)
        run.tokens += _tok(resp)
        run.add(type="llm", model=model, ms=int((time.monotonic() - t) * 1000))


def _fallback_text(run: Run) -> str:
    if run.last and run.last["rows"]:
        head = ", ".join(run.last["columns"])
        rows = "\n".join(" | ".join(str(v) for v in r) for r in run.last["rows"][:20])
        return f"I could not finish the explanation in time. Raw result of the last query ({head}):\n{rows}"
    return "I could not produce an answer for this question within the limits."


def run_freesql(client, question: str, as_of: str, run: Run, model: str | None = None) -> str:
    """Large model writes SQL itself. Returns the answer text."""
    _, hard = _models()
    text, _ = loop(client, model or hard, question, as_of, run)
    return text if text is not None else _fallback_text(run)