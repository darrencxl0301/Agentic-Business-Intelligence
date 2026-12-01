"""Stage 4 (pure code): turn a validated plan into one SQL statement. All business rules live here."""
import datetime as dt

from semantics import METRICS
from timeres import resolve_range

AMOUNT_METRICS = {"amount_sgd_sum", "amount_sgd_avg", "amount_sgd_max", "amount_sgd_min", "grand_total_sgd_sum",
                  "drug_cost_sgd_sum"}


class CompileError(Exception):
    pass


def q(s):
    return "'" + str(s).replace("'", "''") + "'"


def like(s):
    return q("%" + str(s).replace("%", "").replace("_", " ") + "%")


# ---- claim subject -------------------------------------------------------------------------------------------
CLAIM_JOINS = {
    "p": "LEFT JOIN provider_dim p ON p.provider_id = c.provider_id",
    "dd": "LEFT JOIN doctor_dim dd ON dd.doctor_id = c.doctor_id",
    "dg": "JOIN diagnosis_dim dg ON dg.claim_id = c.claim_id",
    "vt": "LEFT JOIN lookup vt ON vt.type = 'VISIT_TYPE' AND vt.value = c.visit_type",
}


def claim_dims(t):
    # name -> (list of (expr, alias), nullable_check_expr or None, join key)
    return {
        "month": ([(f"strftime(date_trunc('month', {t}), '%Y-%m')", "month")], None, None),
        "quarter": ([(f"strftime(date_trunc('quarter', {t}), '%Y') || '-Q' || CAST(quarter({t}) AS VARCHAR)", "quarter")], None, None),
        "year": ([(f"CAST(year({t}) AS VARCHAR)", "year")], None, None),
        "country": ([("COALESCE(p.country_code, 'Unknown')", "country")], "p.country_code", "p"),
        "region": ([("COALESCE(p.region, 'Unknown')", "region")], "p.region", "p"),
        "provider_type": ([("COALESCE(p.provider_type, 'Unknown')", "provider_type")], "p.provider_type", "p"),
        "provider": ([("p.canonical_provider_id", "provider_id"), ("p.canonical_name", "provider")], "p.canonical_provider_id", "p"),
        "specialty": ([("COALESCE(dd.specialty, 'Unknown')", "specialty")], "dd.specialty", "dd"),
        "diagnosis": ([("dg.icd_code", "icd_code"), ("COALESCE(dg.diagnosis, 'Unknown ICD')", "diagnosis")], None, "dg"),
        "visit_type": ([("COALESCE(vt.descr, 'Unknown')", "visit_type")], None, "vt"),
        "currency": ([("c.currency_code", "currency")], None, None),
        "status": ([("c.status", "status")], None, None),
    }


def claim_metrics(has_dg):
    s = "c.claim_amt_sgd"
    return {
        "claim_count": "count(DISTINCT c.claim_id)", "visit_count": "count(DISTINCT c.claim_id)",
        "amount_sgd_sum": f"round(sum({s}), 2)", "amount_sgd_avg": f"round(avg({s}), 2)",
        "amount_sgd_max": f"round(max({s}), 2)", "amount_sgd_min": f"round(min({s}), 2)",
        "grand_total_sgd_sum": "round(sum(c.grand_total_sgd), 2)",
        "provider_count": "count(DISTINCT p.canonical_provider_id)",
    }


def _filters_claim(plan, w, joins, as_of):
    for f in plan["filters"]:
        fld, vals = f["field"], f["values"]
        inl = ", ".join(q(v) for v in vals)
        if fld == "status":
            continue                                   # handled with the status scope
        if fld == "country":
            joins.add("p"); w.append(f"p.country_code IN ({inl})")
        elif fld == "region":
            joins.add("p"); w.append(f"p.region IN ({inl})")
        elif fld == "provider_type":
            joins.add("p"); w.append(f"p.provider_type IN ({inl})")
        elif fld == "provider":
            joins.add("p"); w.append("(" + " OR ".join(f"p.canonical_name ILIKE {like(v)}" for v in vals) + ")")
        elif fld == "specialty":
            joins.add("dd"); w.append(f"dd.specialty IN ({inl})")
        elif fld == "diagnosis":
            conds = " OR ".join(f"x.diagnosis ILIKE {like(v)} OR x.icd_code ILIKE {like(v)}" for v in vals)
            w.append(f"EXISTS (SELECT 1 FROM diagnosis_dim x WHERE x.claim_id = c.claim_id AND ({conds}))")
        elif fld == "visit_type":
            w.append(f"c.visit_type IN (SELECT value FROM lookup WHERE type = 'VISIT_TYPE' AND descr IN ({inl}))")
        elif fld == "currency":
            w.append(f"c.currency_code IN ({inl})")


def compile_claim(plan, as_of):
    metrics = plan["metrics"] or ["claim_count"]
    dims = plan["dimensions"]
    statuses = [v for f in plan["filters"] if f["field"] == "status" for v in f["values"]]
    has_amount = any(m in AMOUNT_METRICS for m in metrics) or plan.get("intent") == "detail"
    notes, scope = [], []

    axis = plan.get("axis", "auto")
    if axis == "auto":
        if "visit_count" in metrics:
            axis = "visit"
        elif statuses == ["rejected"]:
            axis = "rejected"
        elif statuses == ["approved"] or (not statuses and has_amount and not plan.get("all_statuses")):
            axis = "approved"
        else:
            axis = "visit"
    tcol = {"approved": "c.approved_date", "rejected": "c.rejected_date", "visit": "c.visit_date"}[axis]
    axis_label = {"approved": "approval date", "rejected": "rejection date", "visit": "visit date"}[axis]

    w, joins = [], set()
    if statuses:
        w.append("c.status IN (" + ", ".join(q(s) for s in statuses) + ")"); scope.append("status: " + ", ".join(statuses))
    elif plan.get("all_statuses"):
        scope.append("all statuses")
    elif has_amount:
        w.append("c.status = 'approved'"); scope.append("status: approved (default for amounts)")
    else:
        w.append("c.status <> 'voided'"); scope.append("status: all except voided (default for counts)")

    start, end, label = resolve_range(plan.get("range") or {"kind": "none"}, as_of)
    time_dim = any(d in ("month", "quarter", "year") for d in dims)
    if start is not None:
        w.append(f"{tcol} >= DATE {q(start)} AND {tcol} < DATE {q(end)}")
        scope.append(f"{label} by {axis_label}: {start} to {end - dt.timedelta(days=1)}")
    elif time_dim:
        w.append(f"{tcol} IS NOT NULL")
    if axis == "visit" and (start is not None or time_dim):
        w.append(f"c.visit_date <= DATE {q(as_of)}")

    D = claim_dims(tcol)
    M = claim_metrics("diagnosis" in dims)
    exclude_unknown = plan.get("intent") == "ranking" or plan.get("limit") is not None
    sel, group, nullable_checks = [], [], []
    for d in dims:
        exprs, null_chk, jn = D[d]
        if jn:
            joins.add(jn)
        for e, a in exprs:
            sel.append(f"{e} AS {a}"); group.append(a)
        if null_chk and (exclude_unknown or d == "provider"):
            w.append(f"{null_chk} IS NOT NULL"); nullable_checks.append(d)
    if "p" not in joins and "provider_count" in metrics:
        joins.add("p")
    _filters_claim(plan, w, joins, as_of)
    for m in metrics:
        sel.append(f"{M[m]} AS {m}")
    if "diagnosis" in dims and any(m in AMOUNT_METRICS for m in metrics):
        notes.append("claims with several diagnoses are counted under each diagnosis in amounts")
    if nullable_checks:
        notes.append("claims whose " + "/".join(nullable_checks) + " is unknown are excluded from this ranking")
    unknown_dims = list(nullable_checks)

    order = plan.get("order_by")
    direction = "ASC" if plan.get("order_dir") == "asc" else "DESC"
    order_sql = []
    if order in metrics:
        order_sql.append(f"{order} {direction}")
    elif order in dims:
        order_sql.append(f"{claim_dims(tcol)[order][0][-1][1]} {direction}")
    elif time_dim:
        order_sql += [claim_dims(tcol)[d][0][-1][1] for d in dims if d in ("month", "quarter", "year")]
    elif dims and metrics and plan.get("intent") in ("ranking", "breakdown", "comparison"):
        order_sql.append(f"{metrics[0]} DESC")
    for d in dims:                                           # deterministic tie-breaks
        a = D[d][0][-1][1]
        if f"{a}" not in " ".join(order_sql):
            order_sql.append(a)
    sql = "SELECT " + ", ".join(sel) + "\nFROM claim_current c"
    for k in ("p", "dd", "dg", "vt"):
        if k in joins:
            sql += "\n" + CLAIM_JOINS[k]
    if w:
        sql += "\nWHERE " + "\n  AND ".join(w)
    if group:
        sql += "\nGROUP BY " + ", ".join(str(i + 1) for i in range(len(group)))
    if order_sql:
        sql += "\nORDER BY " + ", ".join(order_sql)
    if plan.get("limit"):
        sql += f"\nLIMIT {int(plan['limit'])}"
    status_desc = ", ".join(statuses) if statuses else ("all statuses" if plan.get("all_statuses") else "approved (default)" if has_amount else "all except voided (default)")
    scope_info = {"claim_status": status_desc}
    if start is not None:
        scope_info.update(date_basis={"approved": "approved_date", "rejected": "rejected_date", "visit": "visit_date"}[axis],
                          period=label, start_date=str(start), end_date_exclusive=str(end))
    return {"sql": sql, "scope": scope, "scope_info": scope_info, "notes": notes, "axis": axis, "unknown_dims": unknown_dims}


def compile_claim_detail(plan, as_of):
    statuses = [v for f in plan["filters"] if f["field"] == "status" for v in f["values"]]
    w, joins, scope = [], {"p", "dd"}, []
    if statuses:
        w.append("c.status IN (" + ", ".join(q(s) for s in statuses) + ")"); scope.append("status: " + ", ".join(statuses))
    elif not plan.get("all_statuses"):
        w.append("c.status = 'approved'"); scope.append("status: approved (default)")
    axis = plan.get("axis", "auto")
    tcol = {"rejected": "c.rejected_date", "visit": "c.visit_date"}.get(axis, "c.approved_date")
    start, end, label = resolve_range(plan.get("range") or {"kind": "none"}, as_of)
    if start is not None:
        w.append(f"{tcol} >= DATE {q(start)} AND {tcol} < DATE {q(end)}"); scope.append(label)
    _filters_claim(plan, w, joins, as_of)
    direction = "ASC" if plan.get("order_dir") == "asc" else "DESC"
    sql = (
        "SELECT c.claim_id, c.visit_date, c.status, c.claim_amt_sgd AS amount_sgd, c.claim_amt AS amount_local, "
        "c.currency_code AS currency, p.canonical_name AS provider, p.country_code AS country, dd.specialty,\n"
        "  (SELECT string_agg(DISTINCT dg.diagnosis, '; ' ORDER BY dg.diagnosis) FROM diagnosis_dim dg WHERE dg.claim_id = c.claim_id) AS diagnoses\n"
        "FROM claim_current c\nLEFT JOIN provider_dim p ON p.provider_id = c.provider_id\n"
        "LEFT JOIN doctor_dim dd ON dd.doctor_id = c.doctor_id\n"
        + ("WHERE " + "\n  AND ".join(w) + "\n" if w else "")
        + f"ORDER BY c.claim_amt_sgd {direction}, c.claim_id\nLIMIT {int(plan.get('limit') or 1)}"
    )
    return {"sql": sql, "scope": scope, "notes": [], "axis": axis}


# ---- master-data subjects ------------------------------------------------------------------------------------
def compile_master(plan, as_of):
    subj, dims, metrics = plan["subject"], plan["dimensions"], plan["metrics"]
    cfg = {
        "provider": ("provider_dim p", "", {"provider_type": ("p.provider_type", "provider_type"), "country": ("p.country_code", "country"),
                     "region": ("p.region", "region")}, {"provider_count": "count(DISTINCT p.canonical_provider_id)"},
                     {"provider_type": "p.provider_type", "country": "p.country_code", "region": "p.region"}),
        "doctor": ("doctor_dim dd", "", {"specialty": ("dd.specialty", "specialty")}, {"doctor_count": "count(DISTINCT dd.doctor_id)"},
                   {"specialty": "dd.specialty"}),
        "drug": ("drug dr", "LEFT JOIN (SELECT DISTINCT value, descr FROM lookup WHERE type='DRUG_TYPE') lt ON lt.value = dr.type",
                 {"drug_type": ("lt.descr", "drug_type")}, {"drug_count": "count(DISTINCT dr.drug_id)"}, {"drug_type": "lt.descr"}),
    }[subj]
    frm, join, D, M, F = cfg
    sel, group, w = [], [], []
    for d in dims:
        e, a = D[d]; sel.append(f"COALESCE({e}, 'Unknown') AS {a}"); group.append(a)
    for m in metrics or list(M):
        sel.append(f"{M[m]} AS {m}")
    for f in plan["filters"]:
        w.append(f"{F[f['field']]} IN (" + ", ".join(q(v) for v in f["values"]) + ")")
    first = (metrics or list(M))[0]
    sql = "SELECT " + ", ".join(sel) + f"\nFROM {frm}" + (f"\n{join}" if join else "")
    if w:
        sql += "\nWHERE " + " AND ".join(w)
    if group:
        sql += "\nGROUP BY " + ", ".join(str(i + 1) for i in range(len(group))) + f"\nORDER BY {first} DESC, {group[0]}"
    if plan.get("limit"):
        sql += f"\nLIMIT {int(plan['limit'])}"
    return {"sql": sql, "scope": [f"source: {subj} master list"], "notes": [
        "duplicate provider records are merged" if subj == "provider" else ""], "axis": "none"}


def compile_drug_usage(plan, as_of):
    dims, metrics = plan["dimensions"], plan["metrics"] or ["drug_qty_sum"]
    statuses = [v for f in plan["filters"] if f["field"] == "status" for v in f["values"]]
    start, end, label = resolve_range(plan.get("range") or {"kind": "none"}, as_of)
    D = {"drug": [("dr.name", "drug")], "drug_type": [("COALESCE(lt.descr, 'Unknown')", "drug_type")],
         "month": [("strftime(date_trunc('month', c.visit_date), '%Y-%m')", "month")],
         "quarter": [("strftime(date_trunc('quarter', c.visit_date), '%Y') || '-Q' || CAST(quarter(c.visit_date) AS VARCHAR)", "quarter")],
         "year": [("CAST(year(c.visit_date) AS VARCHAR)", "year")]}
    M = {"drug_qty_sum": "sum(cd.qty)", "drug_cost_sgd_sum": "round(sum(cd.cost / c.currency_rate), 2)", "drug_line_count": "count(*)"}
    sel = [f"{e} AS {a}" for d in dims for e, a in D[d]]
    group = [a for d in dims for _, a in D[d]]
    sel += [f"{M[m]} AS {m}" for m in metrics]
    w = ["c.status IN (" + ", ".join(q(s) for s in statuses) + ")"] if statuses else (
        ["c.status = 'approved'"] if any(m == "drug_cost_sgd_sum" for m in metrics) else ["c.status <> 'voided'"])
    if start is not None:
        w.append(f"c.visit_date >= DATE {q(start)} AND c.visit_date < DATE {q(end)}")
    for f in plan["filters"]:
        if f["field"] == "drug_type":
            w.append("lt.descr IN (" + ", ".join(q(v) for v in f["values"]) + ")")
        elif f["field"] == "drug":
            w.append("(" + " OR ".join(f"dr.name ILIKE {like(v)}" for v in f["values"]) + ")")
    sql = ("SELECT " + ", ".join(sel) + "\nFROM claim_drug cd JOIN claim_current c ON c.claim_id = cd.claim_id\n"
           "JOIN drug dr ON dr.drug_id = cd.drug_id\n"
           "LEFT JOIN (SELECT DISTINCT value, descr FROM lookup WHERE type='DRUG_TYPE') lt ON lt.value = dr.type\n"
           "WHERE " + " AND ".join(w))
    if group:
        sql += "\nGROUP BY " + ", ".join(str(i + 1) for i in range(len(group)))
        tdim = [a for a in group if a in ("month", "quarter", "year")]
        sql += "\nORDER BY " + (", ".join(tdim) if tdim else f"{metrics[0]} DESC, {group[0]}")
    if plan.get("limit"):
        sql += f"\nLIMIT {int(plan['limit'])}"
    return {"sql": sql, "scope": [f"drug lines on claims; {label or 'all periods'} by visit date"], "notes": [], "axis": "visit"}


def compile_plan(plan, as_of_str):
    as_of = dt.date.fromisoformat(as_of_str)
    subj = plan["subject"]
    if subj == "claim":
        return compile_claim_detail(plan, as_of) if plan.get("intent") == "detail" else compile_claim(plan, as_of)
    if subj == "drug_usage":
        return compile_drug_usage(plan, as_of)
    return compile_master(plan, as_of)