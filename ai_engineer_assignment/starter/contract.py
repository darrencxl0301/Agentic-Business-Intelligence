"""Small helpers for the commands in section 4 of the brief. Optional: use, change or ignore."""
import datetime as dt, decimal, json, os, sys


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
    print(*args, file=sys.stderr)
