"""Decision layer: a deterministic planner that runs before any model.

It reads the question with a small closed grammar (metric, grouping, ranking, status, country, period) and, only when it can account
for every word of the question, returns the same plan the model stages would produce. Anything it does not fully understand
(an unknown filter, a ratio, a comparison between periods, a word it has no rule for) returns None, and the staged model pipeline
answers instead. So it can only make easy questions faster, never change what a hard question gets.
It never reads the clock: periods are returned as tokens and resolved from --as-of by timeres.py.
"""
import re

from semantics import DIMENSIONS, ISO_COUNTRIES, METRICS

_WORD_NUMS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
              "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "fifty": 50}
_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]

# words that carry no filter/metric meaning once everything meaningful has been consumed
_STOP = set("""a an the of for in on at to is are was were be been do does did we our us you your i me my show give list tell what which who
please can could would should there that this those these have has had with and or by per from as it its into over during within
claim claims total got get gets table tables data rank ranked ranking each every all appear appears account accounts breakdown""".split())

_BLOCK = re.compile(r"percent|%|\bratio|\bshare|\bgrowth|\bgrew|\bchange|\bincrease|\bdecrease|\btrend|\brate\b|\bproportion|\bmedian|\bforecast|"
                    r"\bpredict|\bwhy\b|\bcorrelat|\bdistribution|\boutlier|\bduplicate|compared to|\bthan\b|\bexcept|\bexclud|\bwithout\b|\bonly\b|"
                    r"\bbetween\b|average of|per claim|per member|\bcumulative|\brunning|\brolling|year over year|"
                    r"month over month|\byoy\b|\bmom\b|\bunique|\bdistinct|\bdifferent")

_PERIODS = [
    (r"(?:the )?(?:last|past|previous|prior) (\d+) months?", lambda m: {"kind": "last_n_months", "n": int(m.group(1))}),
    (r"(?:the )?(?:last|past|previous|prior) (\d+) days?", lambda m: {"kind": "last_n_days", "n": int(m.group(1))}),
    (r"(?:the )?(?:last|previous|prior) month", lambda m: {"kind": "last_month"}),
    (r"(?:the )?(?:last|previous|prior) quarter", lambda m: {"kind": "last_quarter"}),
    (r"(?:the )?(?:last|previous|prior) year", lambda m: {"kind": "last_year"}),
    (r"this quarter", lambda m: {"kind": "this_quarter"}),
    (r"this month", lambda m: {"kind": "this_month"}),
    (r"this year", lambda m: {"kind": "this_year"}),
    (r"ytd|year to date", lambda m: {"kind": "ytd"}),
    (r"(" + "|".join(_MONTHS) + r") (\d{4})", lambda m: {"kind": "month", "value": f"{m.group(2)}-{_MONTHS.index(m.group(1)) + 1:02d}"}),
    (r"q([1-4]) (\d{4})", lambda m: {"kind": "quarter", "value": f"{m.group(2)}-Q{m.group(1)}"}),
    (r"(\d{4}) q([1-4])", lambda m: {"kind": "quarter", "value": f"{m.group(1)}-Q{m.group(2)}"}),
    (r"(?:in|during|for) (20\d\d)", lambda m: {"kind": "year", "value": m.group(1)}),
]
_STATUS = {"approved": r"\bapprov(?:ed|e|es|al|als)\b", "rejected": r"\breject(?:ed|s|ion|ions)?\b",
           "voided": r"\bvoid(?:ed|s)?\b", "pending": r"\bpending\b"}
_COUNTRY = re.compile(r"\b(" + "|".join(sorted((re.escape(c) for c in ISO_COUNTRIES), key=len, reverse=True)) + r")\b")
_CURRENCY_WORDS = re.compile(r"\b(?:in |using |converted to )?(?:sgd|singapore dollars?)\b")
_COMPARE = re.compile(r"\b(?:compare|comparison|versus|vs|against|side by side)\b")

# dimension words (claim subject). Order matters: the most specific alternative first.
_DIM_ALT = (r"(?P<provider_type>provider types?|types? of providers?)|(?P<visit_type>visit types?)|"
            r"(?P<specialty>(?:doctor |medical )?(?:specialt(?:y|ies)|specialit(?:y|ies)))|(?P<provider>providers?)|"
            r"(?P<diagnosis>diagnos[ie]s)|(?P<country>countr(?:y|ies))|(?P<region>regions?)|(?P<currency>currenc(?:y|ies))|"
            r"(?P<status>status(?:es)?)|(?P<month>months?)|(?P<quarter>quarters?)|(?P<year>years?)")
_GROUP_PREFIX = r"(?:broken down by|split by|grouped by|group by|breakdown by|by each|for each|for every|per|across|by|each)"
_GROUP_RX = re.compile(rf"\b{_GROUP_PREFIX} (?:the )?(?:{_DIM_ALT})\b")
_TIME_ADV = re.compile(r"\b(monthly|quarterly|yearly|annually|month by month)\b")
_TIME_ADV_DIM = {"monthly": "month", "month by month": "month", "quarterly": "quarter", "yearly": "year", "annually": "year"}
_RANK_N = re.compile(rf"\b(?:the )?(top|bottom|best|highest|lowest) (\d+) (?:{_DIM_ALT})\b")
_RANK_WHICH_N = re.compile(rf"\b(?:which|what|who)(?: is| are)?(?: the)? (\d+) (?:{_DIM_ALT})\b")
_RANK_WHICH = re.compile(rf"\b(?:which|what|who)(?: is| are)? (?:the )?(?:{_DIM_ALT})\b")
_SUPERLATIVE = re.compile(r"\b(?:the )?(highest|most|largest|biggest|greatest|top|leading|best|lowest|fewest|least|smallest|bottom)\b")
_ASC = {"lowest", "fewest", "least", "smallest", "bottom"}

_VISIT = re.compile(r"\b(?:number of visits|visit volume|visit counts?|visit numbers?|visits)\b")
_AMOUNT = re.compile(r"\bclaims? (?:amounts?|values?|sizes?|costs?|totals?)\b|\bclaimed (?:amounts?|values?)\b|\bamounts?\b")
_COUNT = re.compile(r"\b(?:how many|number of|count of|counts?|volume of|volume)\b")
_AVG = re.compile(r"\b(?:average|avg|mean)\b")


def _prep(question):
    t = question.lower().replace("-", " ").replace("’", "'")
    t = re.sub(r"'s\b", "", t)
    t = re.sub(r"[?!.,;:()\"']", " ", t)
    t = " ".join(str(_WORD_NUMS.get(w, w)) for w in t.split())
    return t


def _take_all(rx, s):
    ms = list(rx.finditer(s))
    return ms, rx.sub(" ", s)


def _plural(word):
    return word.endswith("ies") or (word.endswith("s") and word not in ("diagnosis", "status", "analysis"))


def _decide_master(t):
    """Counts on the master lists: 'how many providers do we have by type'."""
    m = re.search(r"\b(provider|doctor|drug)s?\b", t)
    if not m or not re.search(r"\b(?:how many|number of|count)\b", t):
        return None
    subj = m.group(1)
    t = re.sub(r"\b(?:the )?(?:provider|doctor|drug)s? (?:table|list|master list|master|data)\b", " ", t)
    t = re.sub(r"\b(?:how many|number of|count of|count)\b", " ", t)
    t = re.sub(rf"\b(?:{subj}s?)\b", " ", t, count=1)
    filters, dims = [], []
    cs, t = _take_all(_COUNTRY, t) if subj == "provider" else ([], t)
    if cs:
        filters.append({"field": "country", "values": [" ".join(w.capitalize() for w in c.group(1).split()) for c in cs]})
    allowed = {"provider": {"type": "provider_type", "provider type": "provider_type", "country": "country", "countries": "country", "region": "region",
                            "regions": "region"},
               "doctor": {"specialty": "specialty", "specialties": "specialty"},
               "drug": {"type": "drug_type", "drug type": "drug_type", "types": "drug_type"}}[subj]
    rx = re.compile(rf"\b{_GROUP_PREFIX} (?:the )?({'|'.join(sorted(map(re.escape, allowed), key=len, reverse=True))})\b")
    for g in rx.finditer(t):
        d = allowed[g.group(1)]
        if d not in dims:
            dims.append(d)
    t = rx.sub(" ", t)
    if any(w not in _STOP for w in t.split()):
        return None
    metric = f"{subj}_count"
    return {"subject": subj, "metrics": [metric], "dimensions": dims, "filters": filters, "all_statuses": False, "order_by": None,
            "order_dir": "desc", "limit": None, "sensitive_request": False, "intent": "breakdown" if dims else "scalar", "axis": "auto",
            "range": {"kind": "none", "n": None, "value": None, "start": None, "end": None}}


def decide(question):
    """-> plan dict (same shape as the model stages produce) or None when the question is not fully understood."""
    t = _prep(question)
    if not t or _BLOCK.search(t) or not t.isascii():
        return None
    if not re.search(r"\bclaims?\b", t):
        master = _decide_master(t)
        if master is not None or not re.search(r"\b(?:amounts?|visits?)\b", t):
            return master

    # period (at most one)
    rng, found = {"kind": "none", "n": None, "value": None, "start": None, "end": None}, 0
    for pat, build in _PERIODS:
        rx = re.compile(r"\b(?:in |during |over |for |within )?" + pat + r"\b") if not pat.startswith("(?:in|during|for)") else re.compile(r"\b" + pat + r"\b")
        for m in rx.finditer(t):
            found += 1
            rng = {**rng, **build(m)}
        t = " ".join(rx.sub(" ", t).split())
    if found > 1:
        return None

    t = " ".join(_CURRENCY_WORDS.sub(" ", t).split())                        # "in SGD" names the reporting currency, never a filter

    # status
    statuses = []
    for name, rx in _STATUS.items():
        if re.search(rx, t):
            statuses.append(name)
            t = " ".join(re.sub(rx, " ", t).split())
    if len(statuses) > 1:
        return None

    # countries and comparison
    cs, t = _take_all(_COUNTRY, t)
    t = " ".join(t.split())
    countries = [" ".join(w.capitalize() for w in c.group(1).split()) for c in cs]
    compare = bool(_COMPARE.search(t))
    t = " ".join(_COMPARE.sub(" ", t).split())
    if compare and len(countries) < 2:
        return None

    dims, limit, order_dir = [], None, "desc"
    hits = []
    m2 = re.search(r"\b(most|fewest) claims\b", t)           # both the superlative and the metric: take it before superlatives are removed
    if m2:
        hits.append((m2.start(), "claim_count"))
        order_dir = "asc" if m2.group(1) == "fewest" else "desc"
        t = t.replace(m2.group(0), " most " if m2.group(1) == "most" else " fewest ")

    # ranking: "top 10 providers", "which 10 providers", "which specialty has the highest ..."
    rank_dim = None
    m = _RANK_N.search(t)
    if m:
        rank_dim, limit = m.lastgroup, int(m.group(2))
        order_dir = "asc" if m.group(1) in _ASC else "desc"
        t = _RANK_N.sub(" ", t, count=1)
    else:
        m = _RANK_WHICH_N.search(t)
        if m:
            rank_dim, limit = m.lastgroup, int(m.group(1))
            t = _RANK_WHICH_N.sub(" ", t, count=1)
        else:
            m = _RANK_WHICH.search(t)
            if m and _SUPERLATIVE.search(t):
                rank_dim = m.lastgroup
                word = m.group(0).split()[-1]
                top_n = re.search(r"\btop (\d+)\b", t)
                if top_n:
                    limit = int(top_n.group(1)); t = t.replace(top_n.group(0), " ")
                elif not _plural(word):
                    limit = 1
                else:
                    return None                            # plural with no N: how many?
                t = _RANK_WHICH.sub(" ", t, count=1)
    if rank_dim:
        if rank_dim in ("month", "quarter", "year", "status", "currency"):
            return None
        dims.append(rank_dim)
        for s in _SUPERLATIVE.finditer(t):
            if s.group(1) in _ASC:
                order_dir = "asc"
        t = " ".join(_SUPERLATIVE.sub(" ", t).split())

    # grouping: "by country", "per month", "monthly"
    for g in _GROUP_RX.finditer(t):
        if g.lastgroup not in dims:
            dims.append(g.lastgroup)
    t = " ".join(_GROUP_RX.sub(" ", t).split())
    for g in _TIME_ADV.finditer(t):
        d = _TIME_ADV_DIM[g.group(1)]
        if d not in dims:
            dims.append(d)
    t = " ".join(_TIME_ADV.sub(" ", t).split())
    if len(countries) >= 2 and "country" not in dims:
        dims.append("country")
    if len(dims) != len(set(dims)):
        return None

    # metrics, in the order the question gives them (all patterns read the same text; a span is claimed once)
    spans = []
    for metric, rx in (("visit_count", _VISIT), ("amount", _AMOUNT), ("claim_count", _COUNT)):
        for m in rx.finditer(t):
            if not any(m.start() < e and m.end() > b for b, e in spans):
                hits.append((m.start(), metric)); spans.append((m.start(), m.end()))
    for rx in (_VISIT, _AMOUNT, _COUNT):
        t = rx.sub(" ", t)
    avg = bool(_AVG.search(t))
    t = _AVG.sub(" ", t)
    metrics = []
    for _, mname in sorted(hits):
        if mname == "amount":
            mname = "amount_sgd_avg" if avg else "amount_sgd_sum"
            avg = False
        if mname not in metrics:
            metrics.append(mname)
    if avg:                                                # "average claim" with no amount noun
        if metrics or not re.search(r"\bclaim\b", t):
            return None
        metrics.append("amount_sgd_avg")
    if not metrics and statuses and not re.search(r"\b(?:show|list|display|see|find|give|get)\b", question.lower()):
        metrics.append("claim_count")                      # "rejected claims by country": a status with no other metric means how many
    if not metrics:
        return None
    if any(w not in _STOP for w in t.split()):             # a word nothing accounted for: let the model stages read it
        return None
    if limit is not None and not (1 <= limit <= 100):
        return None

    time_dims = {"month", "quarter", "year"}
    if limit is not None:
        intent = "ranking"
    elif compare or (len(countries) >= 2):
        intent = "comparison"
    elif dims and set(dims) <= time_dims:
        intent = "trend"
    elif dims:
        intent = "breakdown"
    else:
        intent = "scalar"
    filters = []
    if statuses:
        filters.append({"field": "status", "values": statuses})
    if countries:
        filters.append({"field": "country", "values": countries})
    plan = {"subject": "claim", "metrics": metrics, "dimensions": dims, "filters": filters, "all_statuses": False,
            "order_by": metrics[0] if limit is not None else None, "order_dir": order_dir, "limit": limit,
            "sensitive_request": False, "intent": intent, "axis": "auto", "range": rng}
    if not all(m in METRICS["claim"] for m in metrics) or not all(d in DIMENSIONS["claim"] for d in dims):
        return None
    return plan