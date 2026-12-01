"""Decision layer tests (no network, no model). Run: python3 tests/test_decision.py   (needs CLAIMS_DB or ../ai_engineer_assignment/claims.duckdb)

1. plans for known question shapes;  2. questions it must NOT claim (it has to hand them to the model stages);
3. end to end through agent.answer_question with a client that fails if it is ever used, scored against the pandas ground truth.
"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "evaluation"))
HERE_DB = os.path.join(ROOT, "..", "ai_engineer_assignment", "claims.duckdb")
os.environ.setdefault("CLAIMS_DB", HERE_DB)
os.environ.pop("AGENT_MODE", None)
import agent, ground_truth
from decision import decide
from evaluate import score
from suites import PARAPHRASE, PUBLIC, TEMPORAL

def key(p):
    return (p["subject"], tuple(p["metrics"]), tuple(p["dimensions"]), tuple((f["field"], tuple(f["values"])) for f in p["filters"]),
            p["limit"], p["range"]["kind"], p["range"]["n"] or p["range"]["value"], p["order_dir"])

CASES = [  # question -> (subject, metrics, dims, filters, limit, range kind, n/value, order_dir)
 ("How many approved claims were there last month?", ("claim", ("claim_count",), (), (("status", ("approved",)),), None, "last_month", None, "desc")),
 ("How many claims did we reject last quarter?", ("claim", ("claim_count",), (), (("status", ("rejected",)),), None, "last_quarter", None, "desc")),
 ("What is the average claim size by country?", ("claim", ("amount_sgd_avg",), ("country",), (), None, "none", None, "desc")),
 ("Who are the top 10 providers by claim amount?", ("claim", ("amount_sgd_sum",), ("provider",), (), 10, "none", None, "desc")),
 ("Which specialty has the highest claim volume?", ("claim", ("claim_count",), ("specialty",), (), 1, "none", None, "desc")),
 ("Compare Singapore and Malaysia on claim amount and visit volume, monthly, last 6 months.",
  ("claim", ("amount_sgd_sum", "visit_count"), ("month", "country"), (("country", ("Singapore", "Malaysia")),), None, "last_n_months", 6, "desc")),
 ("How many providers do we have by type?", ("provider", ("provider_count",), ("provider_type",), (), None, "none", None, "desc")),
 ("How many drugs are in the drug table?", ("drug", ("drug_count",), (), (), None, "none", None, "desc")),
 ("Show claim volume by month for 2025", ("claim", ("claim_count",), ("month",), (), None, "year", "2025", "desc")),
 ("How many claims were rejected in Q2 2026?", ("claim", ("claim_count",), (), (("status", ("rejected",)),), None, "quarter", "2026-Q2", "desc")),
 ("Bottom 5 providers by claim amount", ("claim", ("amount_sgd_sum",), ("provider",), (), 5, "none", None, "asc")),
 ("Top five specialties by number of claims last month", ("claim", ("claim_count",), ("specialty",), (), 5, "last_month", None, "desc")),
 ("Which country has the most approved claims?", ("claim", ("claim_count",), ("country",), (("status", ("approved",)),), 1, "none", None, "desc")),
 ("Which provider has the fewest rejected claims last quarter?", ("claim", ("claim_count",), ("provider",), (("status", ("rejected",)),), 1, "last_quarter", None, "asc")),
 ("Rejected claims by country last quarter", ("claim", ("claim_count",), ("country",), (("status", ("rejected",)),), None, "last_quarter", None, "desc")),
 ("What was the total approved amount for Malaysia over the last 3 months?", ("claim", ("amount_sgd_sum",), (), (("status", ("approved",)), ("country", ("Malaysia",))), None, "last_n_months", 3, "desc")),
 ("Who are the 5 providers with the lowest claim amount?", ("claim", ("amount_sgd_sum",), ("provider",), (), 5, "none", None, "asc")),
 ("approved claim amount by region for the past 3 months", ("claim", ("amount_sgd_sum",), ("region",), (("status", ("approved",)),), None, "last_n_months", 3, "desc")),
]
for q, want in CASES:
    p = decide(q)
    assert p is not None and key(p) == want, (q, p and key(p))
print(f"{len(CASES)} plans as expected")

MUST_DECLINE = [
 "What percentage of claims were rejected?", "How many claims for dental providers last month?", "How many claims in MYR?",
 "approved vs rejected claims last month", "What is the largest claim?", "Which providers have the most claims?",
 "How many claims were approved last month compared to the month before?", "Show me claims for the cardiology department",
 "Average claim size excluding voided claims", "Top providers by claim amount", "上个月有多少 approved claims",
 "Which claims were approved last month and rejected this month?", "total claim amount by age group", "How many distinct providers submitted claims?",
 "Compare last month with this month", "Show me approved claims last month", "List rejected claims", "How many visits did dentists have?", "How many claims in the last 3 weeks?",
]
for q in MUST_DECLINE:
    assert decide(q) is None, ("should hand over to the model stages", q, decide(q) and key(decide(q)))
print(f"{len(MUST_DECLINE)} questions correctly handed over")

class NoModel:                                   # the decision layer must never need the model for these
    @property
    def responses(self):
        raise AssertionError("model was called")
agent._client = lambda: NoModel()
truth = {}
def gt(as_of):
    if as_of not in truth:
        truth[as_of] = ground_truth.compute(os.path.join(ROOT, "..", "ai_engineer_assignment", "csv"), as_of)
    return truth[as_of]
cases = [(q, s, "2026-11-30", gt("2026-11-30")[q]) for q, s in PUBLIC.items()] + [(q, s, "2026-11-30", gt("2026-11-30")[q]) for q, s in PARAPHRASE]
for as_of, ids in TEMPORAL:
    cases += [(q, PUBLIC[q], as_of, gt(as_of)[q]) for q in ids]
fast = bad = 0
for qid, text, as_of, expected in cases:
    r = agent.answer_question(text, as_of)
    ok, why = score(expected, r)
    assert ok, (qid, text, as_of, why)
    fast += r["pipeline"] == "fast-path"
    assert r["pipeline"] in ("fast-path", "refused"), (text, r["pipeline"])      # these shapes must all be handled by the decision layer
print(f"{len(cases)} public / paraphrase / other-date questions: {fast} answered by the decision layer, notes requests refused, all match the ground truth, no model call")
print("decision layer tests passed")