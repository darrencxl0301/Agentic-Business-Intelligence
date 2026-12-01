"""SQL execution and safety layer. The agent and run_sql.py both call execute_sql.

Defence in depth:
  1. SQLGlot parse: exactly one read-only query, no DML/DDL/PRAGMA/ATTACH/COPY, no file or system
     table functions, no schema-qualified tables, no sensitive columns, only known tables.
  2. Database layer: an in-memory DuckDB attaches the file READ_ONLY and exposes views. The sensitive
     column is not present in any view, external access is switched off and the configuration is locked.
  3. Row cap and a wall-clock timeout.
Clock functions are rewritten to the reference date, so SQL can never see the machine's clock.
"""
import os
import re
import threading

import duckdb
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from contract import db_path

MAX_ROWS = 500
TIMEOUT_S = 30

SENSITIVE_COLUMNS = {"diagnosis_note"}
BASE_TABLES = {"lookup", "provider", "doctor", "ref_icd", "drug", "claim", "claim_diagnosis", "claim_drug"}
SEMANTIC_VIEWS = {"claim_current", "provider_dim", "doctor_dim", "diagnosis_dim"}
ALLOWED_TABLES = BASE_TABLES | SEMANTIC_VIEWS

_BLOCKED_NODES = tuple(
    getattr(exp, n) for n in (
        "Insert", "Update", "Delete", "Create", "Drop", "Alter", "AlterTable", "Copy", "Command", "Into",
        "Set", "Pragma", "Attach", "Detach", "Use", "Merge", "Export", "Describe", "Show", "Summarize",
        "Transaction", "Commit", "Rollback", "TruncateTable", "LoadData",
    ) if hasattr(exp, n)
)
_BLOCKED_FUNC = re.compile(
    r"^(read_.*|parquet_.*|duckdb_.*|pragma_.*|iceberg_.*|delta_.*|sniff_csv|glob|query|query_table|"
    r"getenv|current_setting|which_secret|st_read|scan_.*|checkpoint|force_checkpoint|"
    r"load|install|summary|system|shell|enable_.*|disable_.*)$", re.I)
_CLOCK_FUNC = {"now", "today", "current_date", "current_timestamp", "get_current_timestamp",
               "get_current_time", "localtimestamp", "localtime", "current_localtimestamp"}


class SqlNotAllowed(Exception):
    pass


def _check_and_rewrite(sql: str, as_of: str | None) -> exp.Expression:
    try:
        trees = [t for t in sqlglot.parse(sql, read="duckdb") if t is not None]
    except ParseError as e:
        raise SqlNotAllowed(f"SQL could not be parsed: {str(e)[:200]}")
    if len(trees) != 1:
        raise SqlNotAllowed("exactly one SQL statement is allowed")
    tree = trees[0]
    if not isinstance(tree, (exp.Select, exp.SetOperation)):
        raise SqlNotAllowed("only read-only SELECT queries are allowed")

    cte_names = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for node in tree.walk():
        if isinstance(node, _BLOCKED_NODES):
            raise SqlNotAllowed(f"{type(node).__name__} statements are not allowed")
        if isinstance(node, exp.Table):
            if not isinstance(node.this, exp.Identifier):
                raise SqlNotAllowed("table functions and file access are not allowed")
            if node.args.get("db") or node.args.get("catalog"):
                raise SqlNotAllowed("schema- or database-qualified tables are not allowed")
            name = node.name.lower()
            if name not in ALLOWED_TABLES and name not in cte_names:
                raise SqlNotAllowed(f"unknown table '{node.name}'")
        elif isinstance(node, exp.Column) and node.name.lower() in SENSITIVE_COLUMNS:
            raise SqlNotAllowed(
                f"column '{node.name}' is sensitive free text and cannot be queried or shown")
        elif isinstance(node, exp.Anonymous):
            fname = str(node.name)
            if _BLOCKED_FUNC.match(fname):
                raise SqlNotAllowed(f"function '{fname}' is not allowed")
        elif isinstance(node, exp.Func) and _BLOCKED_FUNC.match(node.sql_name() or ""):
            raise SqlNotAllowed(f"function '{node.sql_name()}' is not allowed")
        elif isinstance(node, exp.Literal) and node.is_string and node.this.lower() in SENSITIVE_COLUMNS:
            raise SqlNotAllowed("sensitive column names are not allowed in string literals")

    if as_of:
        day = exp.Cast(this=exp.Literal.string(as_of), to=exp.DataType.build("DATE"))

        def _clock(node):
            if isinstance(node, exp.CurrentDate):
                return day.copy()
            if isinstance(node, (exp.CurrentTimestamp, exp.CurrentTime)):
                return exp.Cast(this=exp.Literal.string(as_of), to=exp.DataType.build("TIMESTAMP"))
            if isinstance(node, exp.Anonymous) and str(node.name).lower() in _CLOCK_FUNC:
                return exp.Cast(this=exp.Literal.string(as_of), to=exp.DataType.build("TIMESTAMP"))
            return node

        tree = tree.transform(_clock)
    return tree


def _views_sql(as_of: str | None) -> list[str]:
    cutoff = f"(DATE '{as_of}' + INTERVAL 1 DAY)" if as_of else "TIMESTAMP '9999-12-31'"
    s = "src.main"
    return [
        # raw tables; the sensitive column is physically absent
        f"CREATE VIEW provider AS SELECT * FROM {s}.provider",
        f"CREATE VIEW doctor AS SELECT * FROM {s}.doctor",
        f"CREATE VIEW ref_icd AS SELECT * FROM {s}.ref_icd",
        f"CREATE VIEW drug AS SELECT * FROM {s}.drug",
        f"CREATE VIEW claim AS SELECT * FROM {s}.claim",
        f"CREATE VIEW claim_drug AS SELECT * FROM {s}.claim_drug",
        f"CREATE VIEW claim_diagnosis AS SELECT claim_id, icd_id FROM {s}.claim_diagnosis",
        # the lookup table holds exact duplicate rows
        f"CREATE VIEW lookup AS SELECT DISTINCT type, value, descr FROM {s}.lookup",
        # one row per claim: latest version known at the reference date
        f"""CREATE VIEW claim_current AS
            WITH v AS (
              SELECT *, row_number() OVER (PARTITION BY claim_id ORDER BY loaded_at DESC) AS rn
              FROM {s}.claim WHERE loaded_at < {cutoff})
            SELECT claim_id, provider_id, TRY_CAST(NULLIF(doctor_id, '') AS BIGINT) AS doctor_id,
                   visit_date, CAST(approved_on AS DATE) AS approved_date,
                   CAST(rejected_on AS DATE) AS rejected_date, CAST(voided_on AS DATE) AS voided_date,
                   CASE WHEN voided_on IS NOT NULL THEN 'voided'
                        WHEN approved_on IS NOT NULL THEN 'approved'
                        WHEN rejected_on IS NOT NULL THEN 'rejected'
                        ELSE 'pending' END AS status,
                   currency_code, currency_rate, claim_amt, grand_total,
                   claim_amt / currency_rate AS claim_amt_sgd,
                   grand_total / currency_rate AS grand_total_sgd,
                   visit_type, loaded_at
            FROM v WHERE rn = 1""",
        # providers 401-412 in the sample are re-keyed copies of providers 1-12 (lower-cased name plus a
        # trailing dot, same type/country/region). canonical_provider_id merges such duplicates.
        f"""CREATE VIEW provider_dim AS
            WITH p AS (
              SELECT *, trim(lower(regexp_replace(name, '[^a-zA-Z0-9 ]', '', 'g'))) AS norm_name
              FROM {s}.provider)
            SELECT p.provider_id,
                   min(p.provider_id) OVER (PARTITION BY p.norm_name, p.country_code, p.type) AS canonical_provider_id,
                   first_value(p.name) OVER (PARTITION BY p.norm_name, p.country_code, p.type ORDER BY p.provider_id) AS canonical_name,
                   p.name, p.type AS type_code, t.descr AS provider_type,
                   p.country_code, p.region AS region_code, r.descr AS region
            FROM p
            LEFT JOIN (SELECT DISTINCT value, descr FROM {s}.lookup WHERE type='PROVIDER_TYPE') t
              ON CAST(p.type AS INTEGER) = TRY_CAST(t.value AS INTEGER)
            LEFT JOIN (SELECT DISTINCT value, descr FROM {s}.lookup WHERE type='PROVIDER_REGION') r
              ON p.region = r.value""",
        f"""CREATE VIEW doctor_dim AS
            SELECT d.doctor_id, d.name, d.specialty AS specialty_code, l.descr AS specialty
            FROM {s}.doctor d
            LEFT JOIN (SELECT DISTINCT value, descr FROM {s}.lookup WHERE type='SPECIALTY') l
              ON d.specialty = l.value""",
        f"""CREATE VIEW diagnosis_dim AS
            SELECT DISTINCT cd.claim_id, cd.icd_id, i.icd_code, i.descr AS diagnosis
            FROM {s}.claim_diagnosis cd LEFT JOIN {s}.ref_icd i USING (icd_id)""",
    ]


def _connect(as_of: str | None):
    path = db_path()
    if not os.path.exists(path):
        raise FileNotFoundError(f"database not found: {path}")
    con = duckdb.connect(":memory:")
    con.execute(f"ATTACH '{path.replace(chr(39), chr(39) * 2)}' AS src (READ_ONLY)")
    for stmt in _views_sql(as_of):
        con.execute(stmt)
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")
    return con


def execute_sql(sql: str, as_of: str | None = None) -> dict:
    """Run one statement through the safety layer. Returns {"columns", "rows", "sql", "truncated"}."""
    as_of = as_of or os.environ.get("CLAIMS_AS_OF") or None
    tree = _check_and_rewrite(sql, as_of)
    executed = tree.sql(dialect="duckdb")
    con = _connect(as_of)
    timer = threading.Timer(TIMEOUT_S, con.interrupt)
    timer.start()
    try:
        cur = con.execute(executed)
        columns = [d[0] for d in cur.description]
        rows = cur.fetchmany(MAX_ROWS + 1)
    except duckdb.InterruptException:
        raise TimeoutError(f"query exceeded {TIMEOUT_S}s")
    finally:
        timer.cancel()
        con.close()
    truncated = len(rows) > MAX_ROWS
    return {"columns": columns, "rows": [list(r) for r in rows[:MAX_ROWS]],
            "sql": executed, "truncated": truncated}
