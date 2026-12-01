import os
os.environ["AGENT_DEBUG"] = "1"          # this test inspects the event trace
"""Fallback test: when planning says 'unsupported', the large model writes SQL itself. Run: python3 tests/test_fallback.py"""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["AGENT_MODE"] = "staged"
os.environ.setdefault("CLAIMS_DB", os.path.join(ROOT, "..", "ai_engineer_assignment", "claims.duckdb"))
import agent

class O:
    def __init__(self, **k): self.__dict__.update(k)

class Fake:
    def __init__(self): self.responses, self.models, self.n = self, [], 0
    def create(self, **kw):
        if kw.get("text", {}).get("format", {}).get("type") == "json_object":
            assert "json" in str(kw.get("input", "")).lower(), "json_object mode needs the word json in the input"
        self.models.append(kw["model"])
        if "TABLE SELECTOR" in kw["instructions"]:
            return O(output_text=json.dumps({"subject": "claim", "metrics": [], "supported": False, "reason": "needs a ratio"}), output=[], id="a")
        if "TABLE SELECTOR" not in kw["instructions"] and "BI analyst agent" not in kw["instructions"]:
            return O(output_text="{}", output=[], id="x")
        self.n += 1
        if self.n == 1:
            return O(id="b", output_text="", output=[O(type="function_call", call_id="c1", name="run_sql", arguments=json.dumps({"sql": "SELECT count(*) AS n FROM claim_current"}))])
        return O(id="c", output=[], output_text="There are 60,000 claims.")
f = Fake(); agent._client = lambda: f
r = agent.answer_question("what share of claims is rejected?", "2026-11-30")
assert r["pipeline"] == "free-sql-fallback" and r["answer"].startswith("There are") and len(r["sql"]) == 1, r
assert "gpt-6-sol" in f.models and any(p["type"] == "fallback" for p in r["trace"])
print("fallback test passed")