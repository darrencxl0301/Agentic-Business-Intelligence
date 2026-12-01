"""Stage 3 (code + optional small-model fallback): map the words in a question to the values in the database."""
import difflib
import re

from semantics import ISO_COUNTRIES, STATUSES, VALUE_ALIASES
from sql_tool import execute_sql

CANDIDATE_SQL = {
    "country": "SELECT DISTINCT country_code FROM provider_dim WHERE country_code IS NOT NULL",
    "region": "SELECT DISTINCT region FROM provider_dim WHERE region IS NOT NULL",
    "provider_type": "SELECT DISTINCT provider_type FROM provider_dim WHERE provider_type IS NOT NULL",
    "specialty": "SELECT DISTINCT specialty FROM doctor_dim WHERE specialty IS NOT NULL",
    "visit_type": "SELECT DISTINCT descr FROM lookup WHERE type='VISIT_TYPE'",
    "currency": "SELECT DISTINCT currency_code FROM claim_current",
    "drug_type": "SELECT DISTINCT descr FROM lookup WHERE type='DRUG_TYPE'",
}
FREE_TEXT = {"provider", "diagnosis", "drug"}   # matched with ILIKE, no candidate list


class Unresolved(Exception):
    def __init__(self, field, raw, candidates):
        self.field, self.raw, self.candidates = field, raw, candidates
        super().__init__(f"could not match {raw!r} to a known {field}; known values: {', '.join(candidates)}")


def candidates(field, as_of):
    if field == "status":
        return list(STATUSES)
    return [r[0] for r in execute_sql(CANDIDATE_SQL[field], as_of)["rows"]]


def _norm(s):
    return re.sub(r"[^a-z0-9 ]", "", str(s).lower()).strip()


def match_value(field, raw, cands, pick=None):
    """pick(field, raw, cands) -> value | None : optional small-model tie-breaker."""
    r = _norm(raw)
    by_norm = {_norm(c): c for c in cands}
    if r in by_norm:
        return by_norm[r]
    if field == "country" and r in ISO_COUNTRIES and ISO_COUNTRIES[r] in cands:
        return ISO_COUNTRIES[r]
    alias = VALUE_ALIASES.get(r)
    if alias and alias in cands:
        return alias
    if field == "status":                                    # "rejected"/"rejections"/"reject"
        for c in cands:
            if r.startswith(c[:5]):
                return c
    hits = [c for n, c in by_norm.items() if r and (r in n or n in r)]
    if len(hits) == 1:
        return hits[0]
    close = difflib.get_close_matches(r, list(by_norm), n=1, cutoff=0.75)
    if close:
        return by_norm[close[0]]
    if pick:
        got = pick(field, raw, cands)
        if got in cands:
            return got
    raise Unresolved(field, raw, cands)


def normalize_filters(plan, as_of, pick=None):
    out = []
    for f in plan.get("filters", []):
        field, vals = f["field"], f.get("values") or []
        if not vals:
            continue
        if field in FREE_TEXT:
            out.append({"field": field, "values": [str(v) for v in vals], "free": True})
            continue
        cands = candidates(field, as_of)
        out.append({"field": field, "values": [match_value(field, v, cands, pick) for v in vals]})
    return out
