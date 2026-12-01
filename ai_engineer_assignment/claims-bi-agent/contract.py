"""Small helpers for the commands in section 4 of the brief. Optional: use, change or ignore."""
import datetime as dt, decimal, json, os, sys


def _load_dotenv():
    """Read KEY=VALUE lines from a .env file (repo folder, then the current folder) into os.environ.
    Variables that are already set always win, so a real environment (the evaluator's, or `export`) is never overridden."""
    for folder in dict.fromkeys((os.path.dirname(os.path.abspath(__file__)), os.getcwd())):
        path = os.path.join(folder, ".env")
        try:
            lines = open(path, encoding="utf-8-sig").read().splitlines()
        except OSError:
            continue
        for ln in lines:
            ln = ln.strip()
            if not ln or ln.startswith("#") or "=" not in ln:
                continue
            key, _, val = ln.removeprefix("export ").partition("=")
            key, val = key.strip(), val.strip()
            if val[:1] in ("\"", "'") and val[0] in val[1:]:
                val = val[1:val.index(val[0], 1)]                    # quoted value: take what is inside the quotes
            elif " #" in val:
                val = val.split(" #", 1)[0].strip()                  # trailing comment
            if key and val and not val.startswith("sk-your-key") and key not in os.environ:
                os.environ[key] = val


_load_dotenv()


def db_path():
    """We set CLAIMS_DB when we run your agent. The fallback is only for running locally."""
    return os.environ.get("CLAIMS_DB", "claims.duckdb")


def to_json(obj):
    """json.dumps for the command output: DuckDB decimals become JSON numbers, dates and times become ISO strings."""
    return json.dumps(obj, default=_plain)


def _plain(x):
    if isinstance(x, decimal.Decimal):
        return float(x)
    if isinstance(x, (dt.date, dt.datetime, dt.time)):
        return x.isoformat()
    return str(x)


def trace(kind, **fields):
    """Optional. Append one event as a JSON line to the file named in the TRACE_FILE environment variable, if it is set.
    Example: trace("tool_call", name="run_sql", args={"sql": sql})
    """
    path = os.environ.get("TRACE_FILE")
    if path:
        with open(path, "a") as f:
            f.write(to_json({"type": kind, **fields}) + "\n")


def log(*args):
    """Print to stderr. stdout is reserved for the single JSON object the command must print."""
    text = " ".join(str(a) for a in args)
    try:
        print(text, file=sys.stderr)
    except Exception:                      # e.g. a console that cannot encode the text
        print(text.encode("ascii", "replace").decode(), file=sys.stderr)
