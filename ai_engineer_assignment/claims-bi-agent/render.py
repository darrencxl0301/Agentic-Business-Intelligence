"""Stage 6 (pure code): turn the result into the answer text. Numbers come only from the query result."""
import datetime as dt
import decimal

LABELS = {
    "claim_count": "Claims", "visit_count": "Visits", "amount_sgd_sum": "Claim amount (SGD)",
    "amount_sgd_avg": "Average claim (SGD)", "amount_sgd_max": "Largest claim (SGD)", "amount_sgd_min": "Smallest claim (SGD)",
    "grand_total_sgd_sum": "Grand total (SGD)", "provider_count": "Providers", "doctor_count": "Doctors",
    "drug_count": "Drugs", "drug_qty_sum": "Quantity", "drug_cost_sgd_sum": "Drug cost (SGD)", "drug_line_count": "Prescription lines",
    "provider_id": "Provider ID", "provider_type": "Provider type", "icd_code": "ICD", "claim_id": "Claim ID",
    "visit_date": "Visit date", "amount_sgd": "Amount (SGD)", "amount_local": "Amount (local)",
}
SUM_LIKE = {"claim_count", "visit_count", "amount_sgd_sum", "grand_total_sgd_sum", "drug_qty_sum", "drug_cost_sgd_sum", "drug_line_count"}


def label(c):
    return LABELS.get(c, c.replace("_", " ").capitalize())


def fmt(col, v):
    if v is None:
        return "—"
    if isinstance(v, (dt.date, dt.datetime)):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, (int,)) and not isinstance(v, bool):
        return str(v) if col.endswith("_id") or col == "provider_id" else f"{v:,}"
    if isinstance(v, (float, decimal.Decimal)):
        return f"{float(v):,.2f}"
    return str(v)


def table(columns, rows):
    head = "| " + " | ".join(label(c) for c in columns) + " |\n|" + "|".join("---" for _ in columns) + "|\n"
    return head + "\n".join("| " + " | ".join(fmt(c, v) for c, v in zip(columns, r)) + " |" for r in rows)


METRIC_COLS = ("count", "sum", "avg", "max", "min")


def insights(cols, rows, limit=None, order_dir="desc"):
    """Short, deterministic findings computed from the result set only."""
    mcols = [c for c in cols if c in LABELS and c.endswith(METRIC_COLS)]
    tcol = next((c for c in ("month", "quarter", "year") if c in cols), None)
    cat = [c for c in cols if c not in mcols and c != tcol and c not in ("provider_id", "icd_code")]
    ix = {c: i for i, c in enumerate(cols)}
    out = []
    if not rows or not mcols:
        return out
    if tcol and not cat and len(rows) >= 3:
        for m in mcols[:2]:
            s = sorted(((float(r[ix[m]]), r[ix[tcol]]) for r in rows if r[ix[m]] is not None))
            first, last = float(rows[0][ix[m]]), float(rows[-1][ix[m]])
            chg = f"; {rows[0][ix[tcol]]} to {rows[-1][ix[tcol]]}: {(last - first) / first * 100:+.1f}%" if first else ""
            out.append(f"{label(m)}: highest in {s[-1][1]} ({fmt(m, s[-1][0])}), lowest in {s[0][1]} ({fmt(m, s[0][0])}){chg}.")
    elif tcol and len(cat) == 1:
        groups = sorted({r[ix[cat[0]]] for r in rows})
        periods = sorted({r[ix[tcol]] for r in rows})
        if 2 <= len(groups) <= 6:
            for m in mcols[:2]:
                val = {(r[ix[cat[0]]], r[ix[tcol]]): float(r[ix[m]]) for r in rows if r[ix[m]] is not None}
                wins = {g: sum(1 for p in periods if all(val.get((g, p), -1) >= val.get((h, p), -1) for h in groups)) for g in groups}
                lead = max(wins, key=wins.get)
                peaks = ", ".join(f"{g} peaked in {max((p for p in periods if (g, p) in val), key=lambda p: val[(g, p)])}" for g in groups)
                out.append(f"{label(m)}: {lead} was higher in {wins[lead]} of {len(periods)} {tcol}s; {peaks}.")
    elif not tcol and len(cat) == 1 and len(rows) >= 2:
        m = mcols[0]
        vals = [(float(r[ix[m]]), r[ix[cat[0]]]) for r in rows if r[ix[m]] is not None and r[ix[cat[0]]] != "Unknown"]
        if len(vals) >= 2:
            hi, lo = max(vals), min(vals)
            show = (lambda v: f"{int(v):,}") if m.endswith("_count") else (lambda v: fmt(m, v))      # counts are whole numbers
            if limit:                                    # a top-N (or bottom-N) list: "lowest" is only the lowest of the rows shown
                part = f"top {len(rows)}" if order_dir != "asc" else f"bottom {len(rows)}"
                out.append(f"{label(m)}: highest for {hi[1]} ({show(hi[0])}), lowest among the {part} for {lo[1]} ({show(lo[0])})."
                           if order_dir != "asc" else
                           f"{label(m)}: lowest for {lo[1]} ({show(lo[0])}), highest among the {part} for {hi[1]} ({show(hi[0])}).")
            else:
                out.append(f"{label(m)}: highest for {hi[1]} ({show(hi[0])}), lowest for {lo[1]} ({show(lo[0])}).")
    return out


def render(plan, compiled, res, extra_notes=()):
    cols, rows = res["columns"], res["rows"]
    scope = "; ".join(compiled["scope"])
    notes = [n for n in list(compiled["notes"]) + list(extra_notes) if n]
    if not rows:
        body = "No matching data was found for this question."
    elif len(rows) == 1 and len(cols) <= 3 and all(c in LABELS and c.endswith(("count", "sum", "avg", "max", "min")) for c in cols):
        body = "; ".join(f"**{label(c)}: {fmt(c, v)}**" for c, v in zip(cols, rows[0]))
    else:
        body = table(cols, rows)
        sums = [i for i, c in enumerate(cols) if c in SUM_LIKE]
        if len(rows) > 1 and len(sums) == 1 and "diagnosis" not in cols and plan.get("subject") != "provider":
            i = sums[0]
            total = sum(float(r[i]) for r in rows if r[i] is not None)
            if len(rows) <= 60 and not plan.get("limit") and any(c in cols for c in ("month", "quarter", "year")):
                body += f"\n\nTotal {label(cols[i])}: {total:,.2f}" if "SGD" in label(cols[i]) else f"\n\nTotal {label(cols[i])}: {int(total):,}"
    out = body
    found = insights(cols, rows, plan.get("limit"), plan.get("order_dir")) if rows and len(rows) > 1 and plan.get("intent") != "detail" else []
    if found:
        out += "\n\nKey findings:\n" + "\n".join(f"- {x}" for x in found)
    if scope:
        out += f"\n\nScope: {scope}."
    if notes:
        out += "\nNotes: " + "; ".join(notes) + "."
    return out
