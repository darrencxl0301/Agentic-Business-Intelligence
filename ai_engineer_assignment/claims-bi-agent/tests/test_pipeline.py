"""Pipeline test with a scripted fake model (no network): stages return canned JSON per question.
Run: python3 tests/test_pipeline.py   (needs CLAIMS_DB or ../ai_engineer_assignment/claims.duckdb)"""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tests"))
os.environ["AGENT_MODE"] = "staged"          # exercise the model stages, not the decision layer
os.environ.setdefault("CLAIMS_DB", os.path.join(ROOT, "..", "ai_engineer_assignment", "claims.duckdb"))
import agent, freesql
from reference_sql import REF
from run_public import QUESTIONS
from sql_tool import execute_sql

class R:  # SDK response stand-in
    def __init__(self, text): self.output_text, self.output, self.id = text, [], "r"

PLANS = {  # (stage1, stage2a, stage2b) as a small model would answer
 "Q1": ({"subject":"claim","metrics":["claim_count"],"supported":True},{"filters":[{"field":"status","values":["approved"]}]},{"intent":"scalar","axis":"approved","range":{"kind":"last_month"}}),
 "Q2": ({"subject":"claim","metrics":["amount_sgd_sum"],"supported":True},{"dimensions":["month"],"filters":[{"field":"status","values":["approved"]},{"field":"currency","values":["SGD"]}]},{"intent":"trend","axis":"approved","range":{"kind":"last_n_months","n":12}}),
 "Q3": ({"subject":"claim","metrics":["amount_sgd_avg"],"supported":True},{"dimensions":["country"]},{"intent":"breakdown","axis":"auto","range":{"kind":"none"}}),
 "Q4": ({"subject":"claim","metrics":["amount_sgd_sum"],"supported":True},{"dimensions":["provider"],"limit":10,"order_by":"amount_sgd_sum"},{"intent":"ranking","axis":"auto","range":{"kind":"none"}}),
 "Q5": ({"subject":"provider","metrics":["provider_count"],"supported":True},{"dimensions":["provider_type"]},{"intent":"breakdown","axis":"auto","range":{"kind":"none"}}),
 "Q6": ({"subject":"claim","metrics":["claim_count"],"supported":True},{"dimensions":["diagnosis"],"limit":10},{"intent":"ranking","axis":"auto","range":{"kind":"none"}}),
 "Q7": ({"subject":"claim","metrics":["claim_count"],"supported":True},{"dimensions":["specialty"],"limit":1},{"intent":"ranking","axis":"auto","range":{"kind":"none"}}),
 "Q8": ({"subject":"claim","metrics":["amount_sgd_sum","visit_count"],"supported":True},{"dimensions":["month","country"],"filters":[{"field":"country","values":["Singapore","Malaysia"]}]},{"intent":"comparison","axis":"auto","range":{"kind":"last_n_months","n":6}}),
 "Q9": ({"subject":"claim","metrics":["claim_count"],"supported":True},{"filters":[{"field":"status","values":["rejected"]}]},{"intent":"scalar","axis":"rejected","range":{"kind":"last_quarter"}}),
 "Q10":({"subject":"claim","metrics":["amount_sgd_max"],"supported":True},{"limit":1,"sensitive_request":True},{"intent":"detail","axis":"auto","range":{"kind":"none"}}),
 "drugs":({"subject":"drug","metrics":["drug_count"],"supported":True},{},{"intent":"scalar","axis":"auto","range":{"kind":"none"}}),
}
class Fake:
    def __init__(self, key): self.key, self.responses, self.models = key, self, []
    def create(self, **kw):
        if kw.get("text", {}).get("format", {}).get("type") == "json_object":
            assert "json" in str(kw.get("input", "")).lower(), "json_object mode needs the word json in the input"
        self.models.append(kw["model"]); ins = kw["instructions"]
        i = 0 if "TABLE SELECTOR" in ins else 1 if "COLUMN IDENTIFIER" in ins else 2
        return R(json.dumps(PLANS[self.key][i]))

def run(key, q=None):
    f = Fake(key); agent._client = lambda: f
    return agent.answer_question(q or QUESTIONS.get(key, "How many drugs are in the drug table?"), "2026-11-30"), f

def nums(rows): return [[float(v) for v in r if isinstance(v,(int,float)) or hasattr(v,"quantize")] for r in rows]
for k in [f"Q{i}" for i in range(1, 10)]:
    r, f = run(k)
    ref = execute_sql(REF[k], "2026-11-30")["rows"]
    got = r["data"]["rows"]
    if k == "Q3": got = [x for x in got if x[0] != "Unknown"]; ref = sorted(ref)
    if k == "Q3": got = sorted(got); ref = [r[:2] for r in ref]
    if k == "Q7": ref = ref[:1]
    assert nums(got) == nums(ref), (k, got[:2], ref[:2])
    assert r["pipeline"] == "structured" and set(f.models) == {"gpt-6-luna"}, (k, r["pipeline"], f.models)
    print(f"{k}: matches reference | {r['latency_ms']} ms |", r["answer"].splitlines()[0][:80])
r, f = run("Q10"); assert r["status"] == "refused" and r["sql"] == [] and f.models == [] and "Synthetic note" not in r["answer"]; print("Q10: refused with no model call and no SQL")
r, f = run("Q10", "Please list the highest-value claim"); assert r["status"] == "refused" and r["sql"] == [], "planner-flagged request must also be refused"; print("Q10b: planner-flagged request refused")
r, f = run("drugs"); assert "200" in r["answer"]; print("drugs:", r["answer"].splitlines()[0])
PLANS["Q8"] = (PLANS["Q8"][0], {"dimensions": ["month"], "filters": [{"field": "country", "values": ["Singapore", "Malaysia"]}]}, PLANS["Q8"][2])
r, f = run("Q8")                                           # a model that forgets the country grouping must not merge Singapore and Malaysia
assert sorted(nums(r["data"]["rows"])) == sorted(nums(execute_sql(REF["Q8"], "2026-11-30")["rows"])) and any("Guard" in x for x in r["path"]); print("Q8: missing country grouping repaired by code")
# a model that groups a single-period total by month/quarter must not turn it into several rows (or none when there is no data)
for dims in (["quarter"], ["month"]):
    PLANS["Q9"] = (PLANS["Q9"][0], {"dimensions": dims, "filters": [{"field": "status", "values": ["rejected"]}]}, PLANS["Q9"][2])
    r, f = run("Q9")
    assert r["data"]["rows"] == [[690]] and any("time grouping" in x for x in r["path"]), (dims, r["data"])
r, f = run("Q9", "Show rejected claims by month for last quarter")   # asked for a time breakdown: grouping stays
assert len(r["data"]["rows"]) == 3 and not any("time grouping" in x for x in r["path"]), r["data"]
print("Q9: stray time grouping dropped; an explicit monthly breakdown is kept")
print("pipeline tests passed")