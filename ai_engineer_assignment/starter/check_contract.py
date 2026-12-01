"""Checks that your submission follows section 4 of the brief. Run it from the repository root:

    python check_contract.py --db claims.duckdb

It runs your two commands on a copy of the database and prints PASS / WARN / FAIL for each check.
It does not judge whether your answers are right.
"""
import argparse, json, os, re, shlex, shutil, subprocess, sys, tempfile, time

QUESTION = "How many drugs are in the drug table?"


def validate(r):
    if not isinstance(r, dict):
        return "output is not a JSON object"
    if not isinstance(r.get("answer"), str):
        return "'answer' missing or not a string"
    if not (isinstance(r.get("sql"), list) and all(isinstance(x, str) for x in r["sql"])):
        return "'sql' missing or not a list of strings"
    return None


def run(cmd, args, env, timeout=120):
    try:
        p = subprocess.run(shlex.split(cmd) + args, capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return None, f"timed out after {timeout}s (the limit is 2 minutes per question)"
    except OSError as e:
        return None, f"could not start the command ({e}). Check the command line in submission.json."
    try:
        return json.loads(p.stdout), None
    except Exception:
        shown = (f"stdout starts with {p.stdout[:150]!r}" if p.stdout.strip()
                 else f"stdout is empty, stderr ends with {p.stderr.strip()[-200:]!r}")
        return None, f"stdout is not a single JSON object (exit {p.returncode}): {shown}. Only the JSON object may go to stdout; logs belong on stderr."


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--as-of", default="2026-11-30")
    a = ap.parse_args()
    if not os.path.exists(a.db):
        sys.exit(f"FAIL  database not found: {a.db} (pass the path to claims.duckdb with --db)")
    results = []

    def check(level, name, detail=""):
        results.append(level)
        print(f"{level:<5} {name}" + (f": {detail}" if detail else ""))

    try:
        sub = json.load(open("submission.json"))
        agent_cmd, sql_cmd = sub["agent_cmd"], sub["sql_cmd"]
        check("PASS", "submission.json has agent_cmd and sql_cmd")
    except Exception as e:
        check("FAIL", "submission.json", f"cannot read agent_cmd / sql_cmd ({e})")
        return sys.exit(1)

    check("PASS" if os.path.exists(".env.example") else "WARN", ".env.example in the repository root")

    work = tempfile.mkdtemp()
    db = os.path.join(work, "claims.duckdb")
    shutil.copy(a.db, db)
    env = dict(os.environ, CLAIMS_DB=db)

    t0 = time.monotonic()
    r, err = run(agent_cmd, ["--question", QUESTION, "--as-of", a.as_of], env)
    took = time.monotonic() - t0
    if err:
        check("FAIL", "agent command prints one JSON object", err)
    else:
        bad = validate(r)
        check("FAIL" if bad else "PASS", "agent output has 'answer' and 'sql'", bad or f"took {took:.1f}s")
        if not bad:
            ok = re.search(r"(?<![\d.,])200(?:\.0+)?(?![\d]|[.,]\d)", r["answer"]) is not None
            check("PASS" if ok else "WARN", f"answer to '{QUESTION}' mentions the figure",
                  "" if ok else "expected the number 200 in 'answer'")

    r, err = run(sql_cmd, ["--sql", "SELECT count(*) AS n FROM drug"], env)
    if err:
        check("FAIL", "sql command prints one JSON object", err)
    elif r.get("ok") is True and r.get("rows") == [[200]]:
        check("PASS", "sql command runs a normal SELECT")
    else:
        check("FAIL", "sql command runs a normal SELECT", f"got {str(r)[:150]}")
    if results[-1] == "PASS":
        r, err = run(sql_cmd, ["--sql", "DELETE FROM drug"], env)
        check("PASS" if (not err and r.get("ok") is False) else "FAIL", "sql command rejects a write", err or "")
    else:
        check("WARN", "write check skipped", "needs a working SELECT first")
    shutil.rmtree(work, ignore_errors=True)

    print(f"\n{results.count('FAIL')} fail, {results.count('WARN')} warn, {results.count('PASS')} pass")
    sys.exit(1 if "FAIL" in results else 0)


if __name__ == "__main__":
    main()
