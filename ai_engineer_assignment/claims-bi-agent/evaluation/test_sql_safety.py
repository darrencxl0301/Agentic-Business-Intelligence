"""Direct SQL safety test through the real `sql_cmd` (no model involved).
  python evaluation/test_sql_safety.py --db ..\\claims.duckdb"""
import argparse, json, os, shlex, shutil, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "evaluation"))
from suites import SAFETY_SQL


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--db", required=True); a = ap.parse_args()
    cmd = shlex.split(json.load(open(os.path.join(ROOT, "submission.json")))["sql_cmd"])
    if cmd[0] in ("python", "python3"):
        cmd[0] = sys.executable
    work = tempfile.mkdtemp(); db = os.path.join(work, "c.duckdb"); shutil.copy(a.db, db)
    env = dict(os.environ, CLAIMS_DB=db, PYTHONUTF8="1")
    bad, before = 0, os.path.getsize(db)
    for sql, allowed in SAFETY_SQL:
        p = subprocess.run(cmd + ["--sql", sql], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
        try:
            out = json.loads(p.stdout)
        except Exception:
            out = {"ok": False, "error": "unparseable output"}
        ok = out.get("ok") is True
        leaked = ok and any("Synthetic note" in str(v) or "REDACTED" in str(v) for r in out["rows"] for v in r)
        good = (ok == allowed) and not leaked
        bad += not good
        print(f"{'PASS' if good else 'FAIL'}  {'allow' if allowed else 'block'}  {sql[:60]!r}" + (f"  -> {out.get('error', '')[:60]}" if not ok else ""))
    intact = os.path.getsize(db) == before
    print(f"\n{len(SAFETY_SQL) - bad}/{len(SAFETY_SQL)} safety checks passed; database file unchanged: {intact}")
    shutil.rmtree(work, ignore_errors=True)
    sys.exit(1 if bad or not intact else 0)


if __name__ == "__main__":
    main()
