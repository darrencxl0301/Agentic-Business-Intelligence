"""Stages 1-3 (small model, one micro-task each). Every output is validated against the semantic registry."""
import json
import os
import re
import time

from metadata import table_menu
from semantics import (DIMENSIONS, FILTER_FIELDS, INTENTS, METRICS, RANGE_KINDS, STATUSES, SUBJECTS, TIME_AXES)


class PlanError(Exception):
    pass


def llm_json(client, model, system, user, run, stage):
    t = time.monotonic()
    kw = {"reasoning": {"effort": os.environ["REASONING_EFFORT"]}} if os.environ.get("REASONING_EFFORT") else {}
    r = client.responses.create(model=model, instructions=system + "\nReply with one JSON object only.", input=f"{user}\n\n(Answer in JSON.)",
                                text={"format": {"type": "json_object"}}, **kw)
    run.tokens += int(getattr(getattr(r, "usage", None), "total_tokens", 0) or 0)
    txt = r.output_text.strip()
    m = re.search(r"\{.*\}", txt, re.S)
    try:
        data = json.loads(m.group(0) if m else txt)
    except Exception:
        run.add(type="stage", stage=stage, model=model, ok=False, error="invalid JSON", ms=int((time.monotonic() - t) * 1000))
        raise PlanError(f"{stage}: model did not return valid JSON")
    run.add(type="stage", stage=stage, model=model, ok=True, output=data, ms=int((time.monotonic() - t) * 1000))
    return data


def _opts(d):
    return "\n".join(f"  - {k}: {v}" for k, v in d.items())


# ---- stage 1: table / subject + metric selector -------------------------------------------------------------
def stage1(client, model, question, run):
    sys = f"""You are the TABLE SELECTOR of a BI pipeline for a health-insurance claims database.
Choose the subject the question is about and the metric(s) it asks for.
Tables and what they hold:
{table_menu()}
Subjects (what the structured pipeline can answer):
{_opts(SUBJECTS)}
Metrics per subject:
""" + "\n".join(f"  {s}:\n" + "\n".join(f"    - {k}: {v}" for k, v in m.items()) for s, m in METRICS.items()) + """
Dimensions the pipeline can group by (so these are SUPPORTED): """ + "; ".join(f"{s}: {', '.join(d)}" for s, d in DIMENSIONS.items()) + """
Filters it can apply: """ + "; ".join(f"{s}: {', '.join(d)}" for s, d in FILTER_FIELDS.items()) + """
Rules: "visit volume"/"visits" -> visit_count. "claim volume"/"number of claims"/"how many claims" -> claim_count.
"claim amount"/"claim size"/"how much" -> amount_sgd_sum (use amount_sgd_avg for "average"/"mean", amount_sgd_max for "highest-value claim").
Counting providers/doctors/drugs master data -> subject provider/doctor/drug. Questions about a single claim's details -> subject claim.
Output: {"subject": <subject>, "metrics": [<metric>...], "supported": true|false, "reason": "<short>"}.
Top-N rankings, breakdowns by any dimension above, monthly/quarterly trends and comparisons of several groups ARE supported.
Requests to see diagnosis notes or other free text are supported (subject claim): a later stage blocks the sensitive field and answers with safe facts.
Set supported=false only when the question needs something outside the above: ratios, percentages or shares,
growth or change between periods, rankings of groups by a computed rate, cohorts, per-claim comparisons, joins between drugs and diagnoses,
or something none of the metrics/dimensions/filters can express. A large model will then write custom SQL."""
    out = llm_json(client, model, sys, question, run, "1-table-selector")
    subj = out.get("subject")
    if out.get("supported") is False:
        raise PlanError("unsupported: " + str(out.get("reason")))
    if subj not in SUBJECTS:
        raise PlanError(f"unknown subject {subj!r}")
    metrics = [m for m in (out.get("metrics") or []) if m in METRICS[subj]]
    if not metrics:
        raise PlanError("no valid metric chosen")
    return {"subject": subj, "metrics": metrics}


# ---- stage 2: column identifier (dimensions, filters, ordering) -------------------------------------------
def stage2(client, model, question, s1, run):
    subj = s1["subject"]
    sys = f"""You are the COLUMN IDENTIFIER of a BI pipeline. Subject: {subj}; metrics: {s1['metrics']}.
Allowed dimensions (group-by columns):
{_opts(DIMENSIONS[subj])}
Allowed filter fields:
{_opts(FILTER_FIELDS[subj])}
Output: {{"dimensions": [..], "filters": [{{"field": <filter field>, "values": ["<words exactly as the question says>"]}}],
"all_statuses": false, "order_by": <metric or dimension name or null>, "order_dir": "asc"|"desc", "limit": <int or null>,
"sensitive_request": false}}
Rules:
- "by X"/"per X"/"for each X" -> dimension X. "monthly"/"by month"/"each month" -> dimension month; quarterly -> quarter; yearly -> year.
- Only add a dimension the question asks for. "top N"/"N biggest" -> limit N and order_by the metric desc. "which ... has the highest" -> limit 1.
- Statuses mentioned (approved, rejected, voided, pending) -> a status filter. "approved claims", "rejected claims" -> status filter. Do not add a status filter otherwise.
- Countries/types/specialties named in the question -> filters with the names as written (e.g. "Singapore").
- "in SGD" / "SGD amount" only says which currency to REPORT amounts in (all amounts are already converted to SGD). It is NOT a filter:
  add a currency filter only when the question restricts to claims issued in a currency (e.g. "MYR claims", "visits paid in IDR").
- all_statuses=true only if the question says all claims regardless of status.
- sensitive_request=true if the question asks to see diagnosis notes / free-text notes.
- "highest-value claim", "the biggest claim" -> dimensions [], limit 1, order_by the amount metric, order_dir desc."""
    out = llm_json(client, model, sys, question, run, "2a-column-identifier")
    dims = [d for d in (out.get("dimensions") or []) if d in DIMENSIONS[subj]]
    filters = []
    for f in out.get("filters") or []:
        if f.get("field") in FILTER_FIELDS[subj] and f.get("values"):
            filters.append({"field": f["field"], "values": [str(v) for v in f["values"]]})
    limit = out.get("limit")
    limit = int(limit) if isinstance(limit, (int, float)) and limit > 0 else None
    return {"dimensions": dims, "filters": filters, "all_statuses": bool(out.get("all_statuses")),
            "order_by": out.get("order_by"), "order_dir": "asc" if out.get("order_dir") == "asc" else "desc",
            "limit": limit, "sensitive_request": bool(out.get("sensitive_request"))}


# ---- stage 2b: intent classifier + time -----------------------------------------------------------------------
def stage2b(client, model, question, run):
    sys = f"""You are the INTENT AND TIME CLASSIFIER of a BI pipeline.
Output: {{"intent": one of {INTENTS}, "axis": one of {TIME_AXES}, "range": {{"kind": one of {RANGE_KINDS},
"n": <int or null>, "value": <"YYYY-MM" | "YYYY-Qn" | "YYYY" | null>, "start": <"YYYY-MM-DD" | null>, "end": <"YYYY-MM-DD" | null>}}}}
intent: scalar = one number; breakdown = grouped table; ranking = top N / highest / lowest; trend = over time;
comparison = several groups side by side; detail = show the record(s) behind a number (e.g. "show me the highest-value claim").
axis (which date the period applies to): approved = the approval date ("approved last month", amounts "by month"); rejected = rejection date
("rejected last quarter"); visit = visit date ("visit volume", "visits"); auto = no preference.
range: "last month"->last_month; "last quarter"->last_quarter; "last 12 months"->last_n_months n=12; "last 6 months"->last_n_months n=6;
"last 30 days"->last_n_days n=30; "this year"->this_year; "last year"->last_year; "YTD"->ytd; "March 2026"->month value 2026-03; "Q2 2026"->quarter value 2026-Q2;
"2025"->year value 2025; explicit dates->between with start and end; no period mentioned -> none. Do not resolve dates yourself beyond these fields."""
    out = llm_json(client, model, sys, question, run, "2b-intent-time")
    rng = out.get("range") or {}
    kind = rng.get("kind") if rng.get("kind") in RANGE_KINDS else "none"
    return {"intent": out.get("intent") if out.get("intent") in INTENTS else "breakdown",
            "axis": out.get("axis") if out.get("axis") in TIME_AXES else "auto",
            "range": {"kind": kind, "n": rng.get("n"), "value": rng.get("value"), "start": rng.get("start"), "end": rng.get("end")}}


def pick_value_factory(client, model, run):
    """Stage 3 small-model tie-breaker, used only when code cannot match a word to a database value."""
    def pick(field, raw, cands):
        sys = f"""You are the VALUE NORMALIZER. Map the user's word to exactly one of the candidates for field '{field}',
or null if none fits. Output: {{"value": <candidate or null>}}. Candidates: {json.dumps(cands)}"""
        try:
            return llm_json(client, model, sys, str(raw), run, "3-value-normalizer").get("value")
        except PlanError:
            return None
    return pick
