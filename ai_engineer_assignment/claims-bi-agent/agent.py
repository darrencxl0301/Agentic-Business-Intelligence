"""Claims BI agent: staged pipeline (small model per micro-task, code for everything deterministic).

  1  table selector      (small model)  -> subject + metrics
  2a column identifier   (small model)  -> dimensions, filters, order, limit      } 1 and 2b run in parallel
  2b intent + time       (small model)  -> intent, date axis, period token
  3  value normalizer    (code, small model only as tie-breaker) -> database values
  4  SQL compiler        (code)         -> one SELECT, business rules from semantics.py
  5  execution           (code)         -> safety layer shared with run_sql.py
  6  answer rendering    (code)         -> figures only from the result set
If planning fails or the question is outside the semantic layer, the large model writes SQL itself (freesql.py).
"""
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

from compiler import CompileError, compile_plan
from decision import decide
from freesql import Run, _client, _models, run_freesql
from normalize import Unresolved, normalize_filters
from semantics import DIMENSIONS
from planner import PlanError, pick_value_factory, stage1, stage2, stage2b
from render import render
from sql_tool import execute_sql

TOTAL_BUDGET_S = 100


def _plan(client, question, run, model):
    with ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(stage1, client, model, question, run)
        f2b = ex.submit(stage2b, client, model, question, run)
        s1, s2b = f1.result(), f2b.result()
    s2 = stage2(client, model, question, s1, run)
    plan = {**s1, **s2, **s2b}
    return plan


def _plan_with_retry(client, question, run):
    easy, hard = _models()
    last = None
    for model in (easy, easy, hard):                  # one retry on the small model, then the large one
        try:
            return _plan(client, question, run, model)
        except PlanError as e:
            last = e
            if str(e).startswith("unsupported"):
                raise
            run.add(type="retry", model=model, reason=str(e))
    raise last


_MONEY_WORDS = re.compile(r"amount|cost|total|average|avg|mean|size|spend|value|sum|revenue|paid|expens", re.I)


def _drop_spurious_currency(plan, question, run):
    """'amount in SGD' names the reporting currency, not a filter (all amounts are already converted)."""
    cur = [f for f in plan["filters"] if f["field"] == "currency"]
    if cur and all(str(v).strip().upper() == "SGD" for f in cur for v in f["values"]) and _MONEY_WORDS.search(question):
        plan["filters"] = [f for f in plan["filters"] if f["field"] != "currency"]
        run.add(type="guard", note="dropped currency=SGD filter: SGD is the reporting currency")


_NOTES_REQUEST = re.compile(r"\bnotes?\b|diagnosis_note|free[- ]?text|\bremarks?\b", re.I)   # the only free-text field is the diagnosis note
REFUSAL = ("Diagnosis notes are restricted free text, so I can't show them. I can answer from the structured data instead, "
           "for example: the diagnoses recorded on the highest-value claim, or top diagnoses by number of claims.")

_STAGE_NAMES = {"1-table-selector": "Table selector", "2a-column-identifier": "Column identifier",
                "2b-intent-time": "Intent & time", "3-value-normalizer": "Value normalizer",
                "4-sql-compiler": "SQL compiler", "0-decision-layer": "Decision layer"}


_PLAN_RANK = {"1-table-selector": 0, "2b-intent-time": 1, "2a-column-identifier": 2}


def _ordered(trace):
    """Planner stages 1 and 2b run in parallel and finish in any order; list them in a fixed order (1, 2b, 2a) per attempt."""
    out, seg = [], []
    def flush():
        slots = [i for i, e in enumerate(seg) if e["type"] == "stage" and e.get("stage") in _PLAN_RANK]
        ranked = sorted((seg[i] for i in slots), key=lambda e: _PLAN_RANK[e["stage"]])
        for i, e in zip(slots, ranked):
            seg[i] = e
        out.extend(seg); seg.clear()
    for ev in trace:
        seg.append(ev)
        if ev["type"] == "retry":
            flush()
    flush()
    return out


def path_labels(trace, pipeline):
    """The route taken, as readable stage names (what ran, on which model, how long)."""
    out = []
    for ev in _ordered(trace):
        t, ms = ev["type"], ev.get("ms")
        suffix = f" ({ms} ms)" if ms is not None else ""          # model names are reported once, in the "models" field
        if t == "stage" and ev["stage"] == "0-decision-layer":
            out.append("Decision layer (code, " + (f"{ms} ms)" if ev.get("ok") else f"{ms} ms: not a known question shape, handed to the model stages)"))
        elif t == "stage":
            out.append(_STAGE_NAMES.get(ev["stage"], ev["stage"]) + (" FAILED" if ev.get("ok") is False else "") + suffix)
        elif t == "sql":
            out.append(("SQL executed" if ev["ok"] else "SQL error") + (f" ({ev['rows']} rows, {ms} ms)" if ev["ok"] else suffix))
        elif t == "llm":
            out.append("Model call" + suffix)
        elif t == "retry":
            out.append("Planning retry")
        elif t == "guard":
            out.append("Guard: " + ("SGD is the reporting currency, not a filter" if "SGD" in ev.get("note", "") else ev.get("note", "rule applied")))
        elif t == "fallback":
            out.append("Fallback to free-form SQL")
        elif t == "refusal":
            out.append("Refused: restricted free-text notes (no model call, no SQL)")
        elif t == "clarify":
            out.append("Asked for clarification")
        elif t == "mode":
            out.append("Direct text-to-SQL baseline")
        elif t in ("route", "stop"):
            out.append(t.capitalize() + suffix)
        else:
            out.append(t)
    if pipeline in ("structured", "fast-path") and out and out[-1].startswith("SQL executed"):
        out.append("Answer formatting")
    return out


def path_summary(trace, pipeline="structured"):
    return " > ".join(path_labels(trace, pipeline))


def _unknown_note(plan, compiled, as_of):
    """How many claims were dropped because a ranking dimension is unknown (transparency, one cheap query)."""
    if plan["subject"] != "claim" or not any("excluded" in n for n in compiled["notes"]):
        return None, None
    base = compiled["sql"].split("\nGROUP BY")[0]
    from_where = base[base.index("\nFROM"):]
    # re-run the same FROM/WHERE without the "IS NOT NULL" exclusions, counting the excluded ones
    conds = [c for c in from_where.split("WHERE ", 1)[1].split("\n  AND ")]
    kept = [c for c in conds if "IS NOT NULL" not in c]
    excl = [c for c in conds if "IS NOT NULL" in c]
    joins = from_where.split("WHERE ", 1)[0]
    sql = (f"SELECT count(DISTINCT c.claim_id) AS excluded_claims {joins}WHERE "
           + " AND ".join(kept + ["NOT (" + " AND ".join(excl) + ")"]))
    try:
        return execute_sql(sql, as_of)["rows"][0][0], sql
    except Exception:
        return None, None


class _LazyClient:
    """The model client is only created when a stage actually needs a model (the decision layer needs none)."""
    def __init__(self):
        self._c = None

    @property
    def responses(self):
        if self._c is None:
            self._c = _client()
        return self._c.responses


class _Refused(Exception):
    pass


_SIDE_BY_SIDE = ("country", "region", "provider_type", "specialty", "visit_type")


def _side_by_side(plan, run):
    """'Singapore and Malaysia' names two groups to compare: a filter with several values needs its column in the output,
    otherwise the groups are silently added together. Small models sometimes forget the dimension, so code adds it."""
    for f in plan["filters"]:
        fld = f["field"]
        if fld in _SIDE_BY_SIDE and len(f["values"]) >= 2 and fld in DIMENSIONS[plan["subject"]] and fld not in plan["dimensions"]:
            plan["dimensions"] = plan["dimensions"] + [fld]
            if plan.get("intent") in ("scalar", None):
                plan["intent"] = "comparison"
            run.add(type="guard", note=f"added {fld} as a grouping: the question names several {fld} values to compare")


_SINGLE_PERIOD = {"last_month", "this_month", "last_quarter", "this_quarter", "last_year", "this_year", "month", "quarter", "year"}
_TIME_DIMS = {"month", "quarter", "year"}
_TIME_BREAKDOWN = re.compile(r"\b(?:by|per|each|every)\s+(?:month|quarter|year)\b|\b(?:monthly|quarterly|yearly|annual\w*|trend|over time|breakdown)\b|month[- ]by[- ]month", re.I)


def _one_period_one_total(plan, question, run):
    """'How many claims did we reject last quarter?' asks for one total over one calendar period. Small models often add a month or
    quarter grouping because the period is named in the question; that turns the total into one row per bucket (or no row at all when
    there is no data). Unless the question asks for a time breakdown, code drops a time-only grouping over a single period."""
    dims = plan.get("dimensions") or []
    if (plan.get("range") or {}).get("kind") in _SINGLE_PERIOD and dims and all(d in _TIME_DIMS for d in dims) and not _TIME_BREAKDOWN.search(question):
        plan["dimensions"] = []
        if plan.get("intent") in ("trend", "breakdown", "comparison"):
            plan["intent"] = "scalar"
        run.add(type="guard", note="dropped the time grouping: the question asks for one total over a single period")


def _execute_plan(question, plan, as_of, run, client, easy):
    """Stages 3-6 (all code): normalize values, compile, execute through the safety layer, render."""
    _drop_spurious_currency(plan, question, run)
    _side_by_side(plan, run)
    _one_period_one_total(plan, question, run)
    pick = pick_value_factory(client, easy, run)
    t = time.monotonic()
    if plan.get("sensitive_request"):                      # a notes request the regex missed
        run.add(type="refusal", reason="planner flagged a sensitive request")
        raise _Refused()
    plan["filters"] = normalize_filters(plan, as_of, pick)
    run.add(type="stage", stage="3-value-normalizer", ok=True, output=plan["filters"], ms=int((time.monotonic() - t) * 1000))
    compiled = compile_plan(plan, as_of)
    run.add(type="stage", stage="4-sql-compiler", ok=True, scope=compiled["scope"], ms=0)
    t = time.monotonic()
    res = execute_sql(compiled["sql"], as_of)
    run.sql.append(res["sql"]); run.last = res
    run.add(type="sql", ok=True, rows=len(res["rows"]), ms=int((time.monotonic() - t) * 1000), sql=res["sql"])
    extra_notes = []
    n_unknown, usql = _unknown_note(plan, compiled, as_of)
    if n_unknown:
        run.sql.append(execute_sql(usql, as_of)["sql"])
        dims = "/".join(compiled.get("unknown_dims", [])) or "ranking dimension"
        compiled["notes"] = [n for n in compiled["notes"] if "excluded" not in n]
        extra_notes.append(f"{n_unknown:,} claims with an unknown {dims} were left out of this ranking")
    answer = render(plan, compiled, res, extra_notes)
    extra = {"plan": plan, "scope": {**compiled.get("scope_info", {}), "description": "; ".join(compiled["scope"])},
             "warnings": compiled["notes"] + extra_notes}
    return answer, extra


def _clarify(run, e):
    run.add(type="clarify", field=e.field, raw=e.raw)
    return (f"I could not match \u201c{e.raw}\u201d to a known {e.field.replace('_', ' ')}. "
            f"Known values: {', '.join(map(str, e.candidates))}. Which one do you mean?")


def answer_question(question: str, as_of: str) -> dict:
    run = Run()
    run.question, run.as_of = question, as_of
    client = _LazyClient()
    easy, hard = _models()
    pipeline, answer, extra = "structured", None, {}
    mode = os.environ.get("AGENT_MODE", "pipeline")          # pipeline | staged (model stages only) | direct (plain text-to-SQL baseline)
    if mode == "direct":
        model = os.environ.get("MODEL_DIRECT", hard)
        run.add(type="mode", mode="direct text-to-SQL", model=model)
        answer = run_freesql(client, question, as_of, run, model)
        return _finish(run, answer, "direct", {})
    if _NOTES_REQUEST.search(question):                       # refuse before spending any model call or query
        run.add(type="refusal", reason="request for restricted free-text notes")
        return _finish(run, REFUSAL, "refused", {"status": "refused"})
    if mode != "staged":                                      # decision layer: code reads the question, no model call
        t = time.monotonic()
        fast = decide(question)
        run.add(type="stage", stage="0-decision-layer", ok=fast is not None, ms=round((time.monotonic() - t) * 1000, 1))
        if fast:
            try:
                answer, extra = _execute_plan(question, fast, as_of, run, client, easy)
                return _finish(run, answer, "fast-path", extra)
            except _Refused:
                return _finish(run, REFUSAL, "refused", {"status": "refused"})
            except Unresolved as e:
                return _finish(run, _clarify(run, e), "fast-path", {"status": "needs_clarification"})
            except (CompileError, KeyError, ValueError, TypeError) as e:
                run.add(type="retry", reason=f"decision-layer plan rejected: {str(e)[:120]}")
                run.sql.clear(); run.last = None              # hand the question to the model stages
    try:
        plan = _plan_with_retry(client, question, run)
        answer, extra = _execute_plan(question, plan, as_of, run, client, easy)
    except _Refused:
        return _finish(run, REFUSAL, "refused", {"status": "refused"})
    except Unresolved as e:
        answer = _clarify(run, e)
        extra = {"status": "needs_clarification"}
    except (PlanError, CompileError, KeyError, ValueError, TypeError) as e:
        run.add(type="fallback", reason=str(e)[:200], to_model=hard)
        pipeline = "free-sql-fallback"
        run.sql.clear()
        answer = run_freesql(client, question, as_of, run)
    return _finish(run, answer, pipeline, extra)


def _finish(run, answer, pipeline, extra):
    """The command output. Only what a reader needs; AGENT_DEBUG=1 adds the plan and the full event trace."""
    status = extra.pop("status", None) or ("success" if run.sql else "no_result")
    plan = extra.pop("plan", None)
    result = {"answer": answer.strip(), "sql": list(run.sql), "status": status,
              "question": getattr(run, "question", None), "as_of": getattr(run, "as_of", None),
              "scope": extra.pop("scope", None), "data": None, "latency_ms": int(run.elapsed() * 1000), "pipeline": pipeline,
              "models": sorted({p.get("model") for p in run.path if p.get("model")}), "tokens": run.tokens,
              "path": path_labels(run.path, pipeline), "path_summary": path_summary(run.path, pipeline),
              "warnings": extra.pop("warnings", []), **extra}
    if run.last and status == "success":
        result["data"] = {"columns": run.last["columns"], "rows": run.last["rows"][:50]}
    if os.environ.get("AGENT_DEBUG"):
        result["plan"], result["trace"] = plan, run.path
    return result