"""Plumbing test with a scripted fake OpenAI client (no network). Run: python3 tests/test_agent_plumbing.py"""
import json, os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("CLAIMS_DB", "../ai_engineer_assignment/claims.duckdb")
import agent
from tests.reference_sql import REF  # noqa

class Out:  # minimal stand-ins for SDK objects
    def __init__(self, **k): self.__dict__.update(k)

def text_resp(t, i): return Out(id=f"r{i}", output=[Out(type="message")], output_text=t)
def call_resp(sql, i): return Out(id=f"r{i}", output=[Out(type="function_call", name="run_sql", call_id=f"c{i}", arguments=json.dumps({"sql": sql}))], output_text="")

class Fake:
    def __init__(self, script):
        self.script, self.n, self.models = script, 0, []
        self.responses = self
    def create(self, **kw):
        self.models.append(kw["model"]); r = self.script[self.n]; self.n += 1
        return r(kw) if callable(r) else r

def run(script, q="x"):
    f = Fake(script); agent._client = lambda: f
    return agent.answer_question(q, "2026-11-30"), f

# 1. easy path: route easy -> sql -> answer on luna
r, f = run([text_resp('{"difficulty":"easy"}', 0), call_resp(REF["Q1"], 1), text_resp("1,791 approved claims in Oct 2026.", 2)])
assert r["answer"].startswith("1,791") and len(r["sql"]) == 1 and set(f.models) == {"gpt-6-luna"}, r
# 2. hard path uses sol
r, f = run([text_resp('{"difficulty":"hard"}', 0), call_resp(REF["Q8"], 1), text_resp("ok", 2)])
assert set(f.models) == {"gpt-6-luna", "gpt-6-sol"} and r["models"] == ["gpt-6-sol"], (r["models"], f.models)
# 3. blocked column -> error fed back, then recovery
r, f = run([text_resp('{"difficulty":"easy"}', 0), call_resp("select diagnosis_note from claim_diagnosis", 1), call_resp(REF["Q10"], 2), text_resp("Notes are not exposed; claim 14445.", 3)])
assert [p["ok"] for p in r["path"] if p["type"] == "sql"] == [False, True] and len(r["sql"]) == 1
# 4. escalation: three errors on luna -> restart on sol
bad = "select * from nope"
r, f = run([text_resp('{"difficulty":"easy"}', 0), call_resp(bad, 1), call_resp(bad, 2), call_resp(bad, 3), call_resp(REF["Q1"], 4), text_resp("fixed", 5)])
assert any(p["type"] == "escalate" for p in r["path"]) and r["models"] == ["gpt-6-luna", "gpt-6-sol"], r["models"]
print("plumbing tests passed")
