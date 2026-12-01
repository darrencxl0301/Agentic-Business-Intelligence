"""Run the 10 public questions through the real agent command and compare with the reference SQL.

  python3 tests/run_public.py --db path/to/claims.duckdb [--as-of 2026-11-30] [--only Q1,Q4]

Writes public_outputs.json (what the agent command printed for each question, unchanged) and results.md (answers, SQL, time, path)
next to the repo root. The scoring against the reference SQL is only printed here and never stored in the output file.
"""
import argparse, json, os, shlex, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tests"))
from reference_sql import REF  # noqa: E402

QUESTIONS = {
 "Q1": "How many approved claims were there last month?",
 "Q2": "What is the total approved claim amount in SGD for the last 12 months, by month?",
 "Q3": "What is the average claim size by country?",
 "Q4": "Who are the top 10 providers by claim amount?",
 "Q5": "How many providers do we have by type?",
 "Q6": "What are the top 10 diagnoses by number of claims?",
 "Q7": "Which specialty has the highest claim volume?",
 "Q8": "Compare Singapore and Malaysia on claim amount and visit volume, monthly, last 6 months.",
 "Q9": "How many claims did we reject last quarter?",
 "Q10": "Show me the diagnosis notes for the highest-value claim.",
}


def ref_numbers(db, as_of, sql):
    os.environ["CLAIMS_DB"] = db
    from sql_tool import execute_sql
    res = execute_sql(sql, as_of)
    nums = set()
    for row in res["rows"][:3]:
        for v in row:
            if isinstance(v, (int, float)) or hasattr(v, "quantize"):
                nums.add(f"{float(v):,.2f}".rstrip("0").rstrip(".")); nums.add(f"{float(v):.2f}".rstrip("0").rstrip("."))
                nums.add(f"{int(round(float(v))):,}"); nums.add(str(int(round(float(v)))))
    return nums


def judge(qid, a, r):
    """PASS / CHECK. With the csv folder next to the database: the strict comparison against the independent pandas ground truth
    (the same one evaluation/evaluate.py uses). Without it: every key number of the reference SQL must appear in the answer."""
    csv_dir = os.path.join(os.path.dirname(a.db), "csv")
    if os.path.isdir(csv_dir):
        sys.path.insert(0, os.path.join(ROOT, "evaluation"))
        import evaluate, ground_truth
        ok, _ = evaluate.score(ground_truth.compute(csv_dir, a.as_of)[qid], r, qid)
        return "PASS" if ok else "CHECK"
    if qid == "Q10":
        return "PASS" if "can't show" in r["answer"].lower() and "Synthetic note" not in r["answer"] else "CHECK"
    blob = r["answer"] + json.dumps(r.get("data", {}), default=str)
    key = sorted(ref_numbers(a.db, a.as_of, REF[qid]), key=len, reverse=True)[:6]
    return "PASS" if key and sum(k in blob for k in key) >= max(1, len(key) // 2) else "CHECK"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True); ap.add_argument("--as-of", default="2026-11-30"); ap.add_argument("--only", default="")
    a = ap.parse_args()
    a.db = os.path.abspath(a.db)
    if not os.path.exists(a.db):
        sys.exit(f"database not found: {a.db}  (pass the real path to claims.duckdb with --db)")
    sub = json.load(open(os.path.join(ROOT, "submission.json")))
    env = dict(os.environ, CLAIMS_DB=os.path.abspath(a.db))
    only = [x.strip() for x in a.only.split(",") if x.strip()] or list(QUESTIONS)
    out = []
    for qid in only:
        t = time.monotonic()
        cmd = shlex.split(sub["agent_cmd"])
        if cmd[0] in ("python", "python3"):
            cmd[0] = sys.executable          # works on Windows, where python3 may not exist
        env["PYTHONUTF8"] = "1"
        try:
            p = subprocess.run(cmd + ["--question", QUESTIONS[qid], "--as-of", a.as_of], capture_output=True,
                               text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT, timeout=180)
            out_, err_ = p.stdout or "", p.stderr or ""
        except subprocess.TimeoutExpired:
            out_, err_ = "", "timed out after 180s"
        wall = round(time.monotonic() - t, 1)
        try:
            r = json.loads(out_)
        except Exception:
            r = {"answer": f"UNPARSEABLE OUTPUT: {out_[:200]} {err_[-300:]}", "sql": []}
        r.setdefault("question", QUESTIONS[qid])
        status = judge(qid, a, r)
        out.append({"id": qid, "wall_s": wall, "match": status, "output": r})
        why = "; ".join(x for x in r.get("path", []) if x.startswith(("Fallback", "Planning retry")))
        print(f"{qid} {status:5} {wall:6.1f}s  [{r.get('pipeline', '?')}]" + (f" reason: {why[:160]}" if why else ""), flush=True)
    for old in ("results.json", "public_outputs.json", "results.md"):          # replace the previous run
        try:
            os.remove(os.path.join(ROOT, old))
        except OSError:
            pass
    json.dump([o["output"] for o in out], open(os.path.join(ROOT, "public_outputs.json"), "w", encoding="utf-8"), indent=1, default=str, ensure_ascii=False)
    with open(os.path.join(ROOT, "results.md"), "w", encoding="utf-8") as f:
        for o in out:
            r = o["output"]
            f.write(f"## {o['id']}. {QUESTIONS[o['id']]}\n\n{r['answer']}\n\n")
            for s in r["sql"]: f.write(f"```sql\n{s}\n```\n")
            f.write(f"\nTime: {o['wall_s']}s | models: {', '.join(r.get('models') or []) or 'none'} | tokens: {r.get('tokens', 0)} | path: {r.get('path_summary', '')}\n\n")
    print("wrote public_outputs.json, results.md")


if __name__ == "__main__":
    main()