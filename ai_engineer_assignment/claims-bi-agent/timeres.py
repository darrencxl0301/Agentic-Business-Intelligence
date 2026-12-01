"""Deterministic period resolution. Never reads the system clock: everything is relative to as_of."""
import datetime as dt


def month_start(d):
    return d.replace(day=1)


def add_months(d, n):
    m = d.year * 12 + (d.month - 1) + n
    return dt.date(m // 12, m % 12 + 1, 1)


def quarter_start(d):
    return dt.date(d.year, ((d.month - 1) // 3) * 3 + 1, 1)


def resolve_range(rng: dict, as_of: dt.date):
    """-> (start_inclusive | None, end_exclusive | None, label). Raises ValueError on bad input."""
    kind = (rng or {}).get("kind", "none")
    n = rng.get("n") if rng else None
    cm, cq = month_start(as_of), quarter_start(as_of)
    if kind == "none":
        return None, None, ""
    if kind == "last_month":
        return add_months(cm, -1), cm, "last month"
    if kind == "this_month":
        return cm, as_of + dt.timedelta(days=1), "this month so far"
    if kind == "last_quarter":
        return add_months(cq, -3), cq, "last quarter"
    if kind == "this_quarter":
        return cq, as_of + dt.timedelta(days=1), "this quarter so far"
    if kind == "last_n_months":
        n = int(n or 1)
        return add_months(cm, -n), cm, f"last {n} complete months"
    if kind == "last_n_days":
        n = int(n or 1)
        return as_of - dt.timedelta(days=n - 1), as_of + dt.timedelta(days=1), f"last {n} days"
    if kind == "this_year":
        return dt.date(as_of.year, 1, 1), dt.date(as_of.year + 1, 1, 1), "this year"
    if kind == "ytd":
        return dt.date(as_of.year, 1, 1), as_of + dt.timedelta(days=1), "year to date"
    if kind == "last_year":
        return dt.date(as_of.year - 1, 1, 1), dt.date(as_of.year, 1, 1), "last calendar year"
    value = (rng.get("value") or "").strip()
    if kind == "month":
        y, m = value.split("-")[:2]
        s = dt.date(int(y), int(m), 1)
        return s, add_months(s, 1), s.strftime("%B %Y")
    if kind == "quarter":
        y, q = value.upper().replace(" ", "").split("-Q")
        s = dt.date(int(y), (int(q) - 1) * 3 + 1, 1)
        return s, add_months(s, 3), f"{y} Q{q}"
    if kind == "year":
        s = dt.date(int(value[:4]), 1, 1)
        return s, dt.date(s.year + 1, 1, 1), str(s.year)
    if kind == "between":
        s, e = dt.date.fromisoformat(rng["start"]), dt.date.fromisoformat(rng["end"])
        return s, e + dt.timedelta(days=1), f"{s} to {e}"
    raise ValueError(f"unknown range kind {kind!r}")
