"""Agent command (brief, section 4.1):  python run_agent.py --question "..." --as-of 2026-11-30   (prints one JSON object)"""
import argparse, traceback

from contract import log, to_json


def answer_question(question: str, as_of: str) -> dict:
    """YOUR AGENT. Return a dict with at least:

    answer:  str        the reply a business user reads, including the figures
    sql:     list[str]  the statements that produced the figures (empty list if none ran)

    Add any other keys you find useful. Treat as_of as today; never read the system clock.
    """
    # TODO: replace this placeholder with your agent.
    return {"answer": "Not implemented yet.", "sql": []}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--question", required=True)
    ap.add_argument("--as-of", required=True)
    a = ap.parse_args()
    try:
        result = answer_question(a.question, a.as_of)
    except Exception as e:                      # always emit valid JSON, but keep the traceback for you
        log(traceback.format_exc())
        result = {"answer": f"Internal error: {e}", "sql": []}
    print(to_json(result))


if __name__ == "__main__":
    main()
