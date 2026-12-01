"""The .env loader in contract.py: fills missing variables, never overrides real ones.   python3 tests/test_env.py"""
import os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE = '# comment\nOPENAI_API_KEY=sk-your-key-here\nMODEL_EASY="m-easy"  # note\nexport MODEL_HARD=m-hard\nCLAIMS_DB=/from/dotenv\nEMPTY=\n'
PROBE = "import sys; sys.path.insert(0, sys.argv[1]); import os, contract; print([os.environ.get(k) for k in ('OPENAI_API_KEY','MODEL_EASY','MODEL_HARD','CLAIMS_DB','EMPTY')])"


def main():
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, ".env"), "w").write(ENV_FILE)
        env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "MODEL_EASY", "MODEL_HARD", "CLAIMS_DB", "EMPTY")}
        env["CLAIMS_DB"] = "/real/db"
        out = subprocess.run([sys.executable, "-c", PROBE, ROOT], cwd=d, env=env, capture_output=True, text=True).stdout.strip()
    expect = "[None, 'm-easy', 'm-hard', '/real/db', None]"      # placeholder key skipped, quotes/comments/export handled, real env wins
    print("PASS" if out == expect else f"FAIL: {out} != {expect}")
    sys.exit(0 if out == expect else 1)


if __name__ == "__main__":
    main()
