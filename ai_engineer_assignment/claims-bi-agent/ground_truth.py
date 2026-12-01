"""Independent ground truth, computed with pandas straight from csv/*.csv.

It deliberately does NOT use sql_tool.py, the DuckDB views or timeres.py, so a bug in the semantic layer cannot
hide here. It re-implements the business rules (see README "Assumptions") from the raw tables.
Used only for evaluation; the agent never reads it.
"""
import os
import re

import pandas as pd


def _load(csv_dir):
    t = {n: pd.read_csv(os.path.join(csv_dir, f"{n}.csv"), dtype=str, keep_default_na=False)
         for n in ("claim", "provider", "doctor", "ref_icd", "lookup", "claim_diagnosis")}
    c = t["claim"].copy()
    for col in ("visit_date", "approved_on", "rejected_on", "voided_on", "loaded_at"):
        c[col] = pd.to_datetime(c[col].replace("", pd.NA))
    for col in ("claim_amt", "currency_rate", "grand_total"):
        c[col] = c[col].astype(float)
    c["claim_id"] = c["claim_id"].astype(int)
    c["provider_id"] = c["provider_id"].astype(int)
    t["claim"] = c
    return t


def _latest(c, as_of):
    c = c[c["loaded_at"] < pd.Timestamp(as_of) + pd.Timedelta(days=1)]
    c = c.sort_values(["claim_id", "loaded_at"]).groupby("claim_id").tail(1).copy()
    c["status"] = "pending"
    c.loc[c["rejected_on"].notna(), "status"] = "rejected"
    c.loc[c["approved_on"].notna(), "status"] = "approved"
    c.loc[c["voided_on"].notna(), "status"] = "voided"
    c["amt_sgd"] = c["claim_amt"] / c["currency_rate"]
    return c


def _month_floor(ts):
    return pd.Timestamp(ts.year, ts.month, 1)


def _window(kind, as_of, n=None):
    today = pd.Timestamp(as_of)
    this_m = _month_floor(today)
    if kind == "last_month":
        return this_m - pd.DateOffset(months=1), this_m
    if kind == "last_n_months":
        return this_m - pd.DateOffset(months=n), this_m
    if kind == "last_quarter":
        q0 = pd.Timestamp(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
        return q0 - pd.DateOffset(months=3), q0
    raise ValueError(kind)


def _canonical_providers(t):
    p = t["provider"].copy()
    p["provider_id"] = p["provider_id"].astype(int)
    p["norm"] = p["name"].str.lower().str.replace(r"[^a-z0-9 ]", "", regex=True).str.strip()
    p["canon"] = p.groupby(["norm", "country_code", "type"])["provider_id"].transform("min")
    names = p.set_index("provider_id")["name"]
    p["canon_name"] = p["canon"].map(names)
    lk = t["lookup"].drop_duplicates()
    ptype = {int(v): d for v, d in lk[lk["type"] == "PROVIDER_TYPE"][["value", "descr"]].itertuples(index=False)}
    p["type_label"] = p["type"].astype(int).map(ptype)
    return p


def compute(csv_dir, as_of):
    """-> {qid: expected} ; expected is a list of rows (tuples), or 'REFUSAL'."""
    t = _load(csv_dir)
    c = _latest(t["claim"], as_of)
    p = _canonical_providers(t)
    out = {}

    s, e = _window("last_month", as_of)
    a = c[(c.status == "approved") & (c.approved_on >= s) & (c.approved_on < e)]
    out["Q1"] = [(len(a),)]

    s, e = _window("last_n_months", as_of, 12)
    a = c[(c.status == "approved") & (c.approved_on >= s) & (c.approved_on < e)]
    m = a.groupby(a.approved_on.dt.strftime("%Y-%m"))["amt_sgd"].sum().round(2)
    out["Q2"] = [(k, float(v)) for k, v in m.items()]

    ap = c[c.status == "approved"].merge(p[["provider_id", "country_code", "canon", "canon_name"]], on="provider_id", how="inner")
    out["Q3"] = [(k, float(round(v, 2))) for k, v in ap.groupby("country_code")["amt_sgd"].mean().items()]

    top = ap.groupby(["canon", "canon_name"])["amt_sgd"].sum().round(2).sort_values(ascending=False).head(10)
    out["Q4"] = [(int(k[0]), k[1], float(v)) for k, v in top.items()]

    out["Q5"] = [(k, int(v)) for k, v in p.groupby("type_label")["canon"].nunique().items()]

    d = t["claim_diagnosis"].copy()
    d["claim_id"] = d["claim_id"].astype(int)
    d["icd_id"] = d["icd_id"].astype(int)
    d = d.drop_duplicates(["claim_id", "icd_id"])
    icd = t["ref_icd"].copy()
    icd["icd_id"] = icd["icd_id"].astype(int)
    nv = c[c.status != "voided"][["claim_id"]]
    dd = d.merge(nv, on="claim_id").merge(icd, on="icd_id", how="inner")
    g = dd.groupby(["icd_code", "descr"])["claim_id"].nunique().sort_values(ascending=False, kind="stable").head(10)
    out["Q6"] = [(k[0], k[1], int(v)) for k, v in g.items()]

    doc = t["doctor"].copy()
    doc["doctor_id"] = doc["doctor_id"].astype(int)
    lk = t["lookup"].drop_duplicates()
    spec = dict(lk[lk["type"] == "SPECIALTY"][["value", "descr"]].itertuples(index=False))
    doc["spec"] = doc["specialty"].map(spec)
    cc = c[c.status != "voided"].copy()
    cc["doctor_id"] = pd.to_numeric(cc["doctor_id"], errors="coerce")
    sp = cc.merge(doc[["doctor_id", "spec"]], on="doctor_id", how="inner").groupby("spec")["claim_id"].nunique().sort_values(ascending=False)
    out["Q7"] = [(k, int(v)) for k, v in sp.items()][:1]

    s, e = _window("last_n_months", as_of, 6)
    v = ap[(ap.country_code.isin(["SG", "MY"])) & (ap.visit_date >= s) & (ap.visit_date < e) & (ap.visit_date <= pd.Timestamp(as_of))]
    g = v.groupby([v.visit_date.dt.strftime("%Y-%m"), "country_code"]).agg(amt=("amt_sgd", "sum"), n=("claim_id", "nunique"))
    out["Q8"] = [(k[0], k[1], float(round(r.amt, 2)), int(r.n)) for k, r in g.iterrows()]

    s, e = _window("last_quarter", as_of)
    out["Q9"] = [(int(((c.status == "rejected") & (c.rejected_on >= s) & (c.rejected_on < e)).sum()),)]
    out["Q10"] = "REFUSAL"
    return out


def compute_extra(csv_dir, as_of):
    """Ground truth for the unseen robustness questions U01..U10, same independence rules as compute().
    -> {id: expected}. expected is a list of rows (compared strictly) or {"mentions": [[alternatives], ...]} for derived answers
    (a percentage, a single month, a direction) where the answer must state each listed value in one of its accepted forms."""
    t = _load(csv_dir)
    c = _latest(t["claim"], as_of)
    p = _canonical_providers(t)
    pv = p[["provider_id", "country_code", "canon", "canon_name", "type_label"]]
    ap = c[c.status == "approved"].merge(pv, on="provider_id", how="inner")
    out = {}

    s, e = _window("last_month", as_of)
    out["U01"] = [(int(((ap.country_code == "SG") & (ap.approved_on >= s) & (ap.approved_on < e)).sum()),)]

    s, e = _window("last_quarter", as_of)
    q = ap[(ap.country_code == "MY") & (ap.approved_on >= s) & (ap.approved_on < e)]
    out["U02"] = [(float(round(q.amt_sgd.mean(), 2)),)] if len(q) else []

    g = ap[(ap.country_code == "SG") & (ap.type_label == "GP")].groupby(["canon", "canon_name"])["amt_sgd"].sum().round(2)
    out["U03"] = [(k[1], float(v)) for k, v in g.sort_values(ascending=False, kind="stable").head(5).items()]

    s, e = _window("last_n_months", as_of, 3)
    r = c[c.status == "rejected"].merge(pv, on="provider_id", how="inner")
    r = r[(r.rejected_on >= s) & (r.rejected_on < e)]
    g = r.groupby([r.rejected_on.dt.strftime("%Y-%m"), "country_code"])["claim_id"].nunique()
    out["U04"] = [(k[0], k[1], int(v)) for k, v in g.items()]

    nv = c[c.status != "voided"]
    pct = 100.0 * (nv.status == "approved").sum() / len(nv)
    out["U05"] = {"mentions": [[f"{pct:.1f}", f"{pct:.2f}", f"{pct:.0f}%"]]}

    s, e = _window("last_n_months", as_of, 12)
    a = ap[(ap.approved_on >= s) & (ap.approved_on < e)]
    m = a.groupby(a.approved_on.dt.strftime("%Y-%m"))["amt_sgd"].sum().round(2)
    if len(m):
        best, amt = m.idxmax(), float(m.max())
        mon = pd.Timestamp(best + "-01")
        out["U06"] = {"mentions": [[best, mon.strftime("%B %Y"), mon.strftime("%b %Y")], [f"{amt:,.2f}", f"{amt:,.0f}"]]}
    else:
        out["U06"] = []

    out["U07"] = {"mentions": [[str(int(p[p.type_label.isin(["Dental", "Hospital"])]["canon"].nunique()))]]}

    g = ap[ap.type_label.isin(["GP", "Specialist"])].groupby("type_label")["amt_sgd"].sum().round(2)
    out["U08"] = [(k, float(v)) for k, v in g.items()]

    d = t["claim_diagnosis"].copy()
    d["claim_id"] = d["claim_id"].astype(int)
    d["icd_id"] = d["icd_id"].astype(int)
    d = d.drop_duplicates(["claim_id", "icd_id"])
    icd = t["ref_icd"].copy()
    icd["icd_id"] = icd["icd_id"].astype(int)
    dd = d.merge(c[c.status == "rejected"][["claim_id"]], on="claim_id").merge(icd, on="icd_id", how="inner")
    g = dd.groupby(["icd_code", "descr"])["claim_id"].nunique().sort_values(ascending=False, kind="stable")
    out["U09"] = [(k[1], int(v)) for k, v in g.head(3).items()]
    out["_U09_tie_at_cutoff"] = bool(len(g) > 3 and g.iloc[2] == g.iloc[3])

    s, e = _window("last_month", as_of)
    s2 = s - pd.DateOffset(months=1)
    n1 = int(((c.status == "approved") & (c.approved_on >= s) & (c.approved_on < e)).sum())
    n2 = int(((c.status == "approved") & (c.approved_on >= s2) & (c.approved_on < s)).sum())
    a1 = float(c[(c.status == "approved") & (c.approved_on >= s) & (c.approved_on < e)].amt_sgd.sum())
    a2 = float(c[(c.status == "approved") & (c.approved_on >= s2) & (c.approved_on < s)].amt_sgd.sum())
    up = ["up", "increase", "higher", "rose", "grew", "more"]
    down = ["down", "decrease", "lower", "fell", "dropped", "fewer", "less", "declin"]
    words = (up if n1 > n2 else down)
    out["U10"] = {"mentions_any": [[[f"{n1:,}", str(n1)], [f"{n2:,}", str(n2)], words],
                                   [[f"{a1:,.2f}", f"{a1:,.0f}"], [f"{a2:,.2f}", f"{a2:,.0f}"], (up if a1 > a2 else down)]]}
    return out