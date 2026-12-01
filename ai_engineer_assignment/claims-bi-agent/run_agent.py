"""Agent command (brief, section 4.1):  python3 run_agent.py --question "..." --as-of 2026-11-30"""
import argparse
import traceback

from contract import log, to_json


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--question", required=True)
    ap.add_argument("--as-of", required=True)
    a = ap.parse_args()
    try:
        from agent import answer_question
        result = answer_question(a.question, a.as_of)
    except Exception as e:                      # always emit valid JSON, keep the traceback on stderr
        log(traceback.format_exc())
        result = {"answer": f"Internal error: {e}", "sql": []}
    print(to_json(result))


if __name__ == "__main__":
    main()
