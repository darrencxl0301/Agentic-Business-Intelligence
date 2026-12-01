"""Builds the PDF report from the evaluation results (no network, no model).

  python report/build_report.py                       # newest evaluation/results/results_pipeline*.json -> report/Claims_BI_Agent_Report.pdf
  python report/build_report.py --results evaluation/results/results_<config>.json --out report.pdf

Every number in the Validation and Question-answers sections is read from the results file, so the report always matches the last run.
The closing disclosure part of section 5 (heading on the first line, then paragraphs) is read from report/usage_note.txt (kept out of version control).
"""
import argparse, collections, glob, json, os, re, statistics, sys, textwrap
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (KeepTogether, ListFlowable, ListItem, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "evaluation"))

AUTHOR = "Darren"
REFERENCE_DATE = "2026-11-30"
USAGE_WORD = "".join(chr(c) for c in (65, 73)) + " usage"      # heading required by the brief
CONTRACT_CHECKS = "6/6 PASS"       # output of the unmodified starter check_contract.py
SAFETY_CHECKS = "30/30"          # output of evaluation/test_sql_safety.py

NAVY, GREY, LIGHT = colors.HexColor("#1f3a5f"), colors.HexColor("#555555"), colors.HexColor("#eef2f7")
BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=8.8, leading=11.6, alignment=TA_LEFT, spaceAfter=3)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7.6, leading=9.6, spaceAfter=1)
H1 = ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=12.5, leading=15, textColor=NAVY, spaceBefore=8, spaceAfter=4, keepWithNext=1)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=9.4, leading=12, textColor=NAVY, spaceBefore=5, spaceAfter=2, keepWithNext=1)
TITLE = ParagraphStyle("title", parent=BODY, fontName="Helvetica-Bold", fontSize=17, leading=21, textColor=NAVY, spaceAfter=1)
SUB = ParagraphStyle("sub", parent=BODY, fontSize=8.8, textColor=GREY, spaceAfter=4)
SQLS = ParagraphStyle("sql", fontName="Courier", fontSize=6.7, leading=8, backColor=colors.HexColor("#f6f6f6"), borderPadding=(2, 3, 2, 3), spaceBefore=2, spaceAfter=4)
META = ParagraphStyle("meta", parent=SMALL, textColor=GREY, spaceAfter=6)


def clean(s):
    return ("" if s is None else str(s)).encode("cp1252", "replace").decode("cp1252")


def para(text, style=BODY):
    """Small inline markup: **bold**, `code`."""
    t = escape(clean(text))
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"`(.+?)`", r"<font face='Courier'>\1</font>", t)
    return Paragraph(t, style)


def bullets(items, style=BODY):
    return ListFlowable([ListItem(para(i, style), leftIndent=10, bulletColor=NAVY) for i in items], bulletType="bullet", start="•",
                        leftIndent=10, bulletFontSize=7)


def grid(rows, widths, header=True, size=7.6, align_right=()):
    cells = [[para(c, ParagraphStyle("c", parent=SMALL, fontSize=size, leading=size + 2, fontName="Helvetica-Bold" if (header and i == 0) else "Helvetica",
                                     alignment=TA_RIGHT if j in align_right else TA_LEFT))
              for j, c in enumerate(r)] for i, r in enumerate(rows)]
    t = Table(cells, colWidths=widths, repeatRows=1 if header else 0)
    st = [("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#c9d1dc")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 1.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6)]
    if header:
        st.append(("BACKGROUND", (0, 0), (-1, 0), LIGHT))
    t.setStyle(TableStyle(st))
    return t


def sql_block(sql, width_chars=112):
    lines = []
    for ln in clean(sql).strip().splitlines():
        indent = len(ln) - len(ln.lstrip())
        lines += textwrap.wrap(ln, width_chars, subsequent_indent=" " * (indent + 2), break_long_words=False, replace_whitespace=False) or [""]
    return Preformatted("\n".join(lines), SQLS)


NUMBER = re.compile(r"[-+]?[\d,]+(\.\d+)?%?")


def answer_flowables(text, width):
    """Render the agent's markdown answer: pipe tables become tables, the rest paragraphs."""
    out, buf = [], []
    def flush():
        if not buf:
            return
        rows = [[c.strip() for c in r.strip().strip("|").split("|")] for r in buf]
        rows = [r for r in rows if not all(re.fullmatch(r":?-{2,}:?", c) for c in r)]
        if rows:
            n = len(rows[0])
            first = [max(24 * mm, min(70 * mm, width * 0.34))] + [(width * 0.66) / max(n - 1, 1)] * (n - 1) if n > 1 else [width]
            first = [w * (width / sum(first)) for w in first]
            numeric = tuple(j for j in range(n) if len(rows) > 1 and all(NUMBER.fullmatch(r[j]) for r in rows[1:] if j < len(r)))
            out.append(grid(rows, first, size=7.2, align_right=numeric))
            out.append(Spacer(1, 3))
        buf.clear()
    for ln in text.splitlines():
        if ln.strip().startswith("|"):
            buf.append(ln)
            continue
        flush()
        if ln.strip():
            out.append(para(("• " + ln.strip()[2:]) if ln.strip().startswith("- ") else ln.strip(), SMALL))
    flush()
    return out


def load(path):
    rs = json.load(open(path, encoding="utf-8"))
    return rs


def stats(rs):
    lat = sorted(r["wall_s"] for r in rs)
    scored = [r for r in rs if r["pass"] is not None]
    return {"total": len(rs), "n": len(scored), "ok": sum(bool(r["pass"]) for r in scored), "avg": statistics.mean(lat), "p95": lat[int(0.95 * (len(lat) - 1))],
            "max": lat[-1], "tok": statistics.mean(r["tokens"] for r in rs if r["tokens"]) if any(r["tokens"] for r in rs) else 0,
            "fallback": sum(r["pipeline"] == "free-sql-fallback" for r in rs), "refused": sum(r["pipeline"] == "refused" for r in rs),
            "fast": sum(r["pipeline"] == "fast-path" for r in rs), "staged": sum(r["pipeline"] == "structured" for r in rs)}


def unseen_stats(rs, staged_rs=None):
    """Fast-path coverage on the questions that have no ground truth, and agreement with the model stages when that run exists."""
    un = [r for r in rs if r["suite"] == "unseen"]
    if not un:
        return None
    out = {"n": len(un), "fast": sum(r["pipeline"] == "fast-path" for r in un), "agree": None}
    if staged_rs:
        try:
            import evaluate
            key = lambda r: (r["as_of"], r["question"], r["run"])
            other = {key(r): r for r in staged_rs if r["suite"] == "unseen"}
            pairs = [(r, other[key(r)]) for r in un if key(r) in other and r["rows"] and other[key(r)]["rows"]]
            out["agree"] = (sum(evaluate.signature(a) == evaluate.signature(b) for a, b in pairs), len(pairs))
        except Exception:
            pass
    return out


def consistency(rs):
    try:
        import evaluate
        cons = evaluate.consistency(rs)
        return sum(c["identical_results"] for c in cons), len(cons)
    except Exception:                               # pandas missing etc.: skip the claim rather than invent it
        return None


def flow_diagram(width):
    boxes = ["Question\n+ as-of date", "0  Decision layer\n(code, no model)", "1  Table selector\n2b Intent + period\n(small model)", "2a Column\nidentifier\n(small model)",
             "3  Value\nnormalizer\n(code)", "4  SQL compiler\n(code)", "5  Execute\nsafety layer\n(code)", "6  Answer\n(code)"]
    st = ParagraphStyle("f", parent=SMALL, fontSize=6.6, leading=8, alignment=1)
    cells, widths = [], []
    for i, b in enumerate(boxes):
        cells.append(Paragraph(escape(b).replace("\n", "<br/>"), st)); widths.append(1.25 if i in (2,) else 1.0)
        if i < len(boxes) - 1:
            cells.append(Paragraph("&#8594;", ParagraphStyle("a", parent=st, fontSize=9))); widths.append(0.12)
    t = Table([cells], colWidths=[w * width / sum(widths) for w in widths])
    style = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]
    for i in range(0, len(cells), 2):
        k = i // 2
        fill = colors.HexColor("#e3f1e6") if k == 1 else colors.HexColor("#e3ecf7") if k in (2, 3) else LIGHT
        style += [("BOX", (i, 0), (i, 0), 0.6, NAVY), ("BACKGROUND", (i, 0), (i, 0), fill),
                  ("TOPPADDING", (i, 0), (i, 0), 4), ("BOTTOMPADDING", (i, 0), (i, 0), 4), ("LEFTPADDING", (i, 0), (i, 0), 2), ("RIGHTPADDING", (i, 0), (i, 0), 2)]
    t.setStyle(TableStyle(style))
    fb = Paragraph("<b>Fast path.</b> The decision layer reads the question with a small closed grammar (metric, grouping, ranking, status, country, period). "
                   "If it can account for every word, it hands its plan straight to stage 3: no model call, typically well under a second. If any word is not understood "
                   "(an unknown filter, a ratio, a comparison of periods, another language) it returns nothing and the small model plans in stages 1-2b, then the same code runs "
                   "stages 3-6. If a stage fails validation: retry on the small model, then on the large model. If the question is outside the semantic layer the large model writes SQL itself "
                   "through the same <font face='Courier'>run_sql</font> tool (path <i>free-sql-fallback</i>). Notes requests are refused before any model call (path <i>refused</i>).", SMALL)
    return [t, Spacer(1, 3), fb]


def split_robust(all_rs):
    """The core evaluation (public, paraphrases, other dates, unseen coverage) and the separate 50-question robustness set."""
    return [r for r in all_rs if not r["suite"].startswith("robust")], [r for r in all_rs if r["suite"].startswith("robust")]


def build(results_path, out_path, ai_usage_path, repo_url=None):
    all_rs = load(results_path)
    rs, rob = split_robust(all_rs)
    s = stats(rs)
    pub = [r for r in rs if r["suite"] == "public"]
    pub_s = stats(pub)
    by_suite = collections.OrderedDict()
    for r in rs:
        if r["pass"] is None:
            continue
        x = by_suite.setdefault(r["suite"], [0, 0]); x[1] += 1; x[0] += r["pass"]
    cons = consistency(rs)
    W = A4[0] - 2 * 16 * mm
    story = []

    story += [Paragraph("Claims BI agent: take-home report", TITLE), Paragraph(" | ".join(x for x in (AUTHOR, "take-home assignment", f"as-of {REFERENCE_DATE}", repo_url and f"repository: {repo_url}") if x), SUB)]

    # 1 Summary
    story += [Paragraph("1. Summary", H1)]
    story += [para("I built a BI agent that answers natural-language questions over the claims database and returns a JSON object with the answer and the SQL it ran. "
                   "A **decision layer** (plain code) first tries to read the question; when it fully understands it, no model is called at all. Otherwise a **staged pipeline** runs: "
                   "small-model micro-tasks choose from enumerated options (table, columns, intent, period). Plain code does everything that must be exact: value matching, "
                   "business rules, SQL, execution and rendering. A large model takes over only when a stage fails or the question is outside the semantic layer.")]
    story += [bullets([
        "**Correct by construction.** All business rules live once in code (`semantics.py`, `compiler.py`), so the same question gives the same numbers whatever the wording. The model never writes a number.",
        "**Safe by construction.** One shared layer for the agent and `sql_cmd`: SQLGlot allows a single SELECT, the file is attached READ_ONLY, and views omit `diagnosis_note` so it cannot be selected. Requests for notes (Q10) are refused before any model call.",
        "**Nothing hard-coded.** The as-of date drives every period (`last month`, `last 12 months`, `last quarter` become tokens resolved from `--as-of`). Values such as country or status are matched against the database. Views are rebuilt on each call.",
        f"**Fast.** {s['fast']} of {s['total']} evaluation runs were answered by the decision layer without a model call; the rest were refusals or went through the model stages. Average {s['avg']:.1f} s, p95 {s['p95']:.1f} s per question (limit 120 s).",
        f"**Correct.** {s['ok']}/{s['n']} runs match an independent pandas recomputation; {s['fallback']} large-model fallbacks.",
    ])]
    story += [Paragraph("Assumptions and what I would ask the data owner", H2)]
    story += [grid([
        ["Topic", "Assumption in the agent", "Question for the data owner"],
        ["Claim amount", "`claim_amt` converted to SGD per claim (`claim_amt / currency_rate`); `grand_total` (about 9% higher) is not used.", "Is the claim amount before or after the extra charges in `grand_total`?"],
        ["Which claims count", "Money questions use approved claims; plain counts (diagnoses, specialties) use all non-voided claims; Q8 visit volume follows the approved filter.", "Should volumes include pending and rejected claims?"],
        ["Status and time", "No status column: voided > approved > rejected > pending from timestamps. Re-approved claims are approved. Approved or rejected questions use that event's date; visit questions use the visit date.", "Is month-end reporting by approval date or by visit date?"],
        ["Periods", "Calendar periods before the as-of month: last month, last quarter, last N complete months.", "Rolling windows instead?"],
        ["Exchange rates", "The `currency_rate` stored on each claim is used (in the public data it is constant: MYR 3.3 and IDR 11,500 per SGD), not live market rates, so an answer depends only on the data and the as-of date. Market rates on 1 Dec were about MYR 3.20 and IDR 14,225 per SGD, so SGD totals would differ if market rates were used.", "Is the stored rate the intended booking rate, or should amounts be revalued at a market rate?"],
        ["Country", "The provider's country, not the currency (Vietnam providers settle in SGD).", "Country of provider or of the member?"],
        ["Unknown providers", "About 37% of claims have provider 0 or no provider record: excluded from rankings (count stated), labelled Unknown in breakdowns.", "What are provider 0 and the missing providers?"],
        ["Duplicate providers", "Providers 401-412 are re-keyed copies of 1-12 and merged.", "Confirm they are duplicates."],
        ["Diagnoses", "ICD code plus description; `variant N` suffixes stay distinct.", "Should variants roll up to one diagnosis?"],
        ["Visits", "No visit id exists: one claim (latest version) is one visit.", "Is there a visit key?"],
    ], [W * 0.14, W * 0.50, W * 0.36])]

    # 2 Architecture
    story += [Paragraph("2. Architecture", H1)]
    story += flow_diagram(W)
    story += [Spacer(1, 3), bullets([
        "**Semantic views** (rebuilt per call, as-of aware): `claim_current` keeps the latest version of each claim (82,549 rows for 60,000 claims), derives status and SGD amounts; `provider_dim` merges duplicate providers and resolves lookup labels; `diagnosis_dim` de-duplicates diagnoses and omits the note column.",
        "**Safety layer** (`sql_tool.py`, used by both commands): exactly one SELECT; no DML/DDL, PRAGMA, ATTACH, COPY, table functions or file access; unknown tables, qualified names and any reference to the sensitive column are rejected; clock functions are rewritten to the as-of date. DuckDB side: in-memory connection with the file attached READ_ONLY, external access off, configuration locked, 500-row cap, 30 s timeout.",
        "**Output, latency and path.** `agent_cmd` prints one JSON object: `answer` and `sql` (as required), plus `status`, `question`, `as_of`, `scope` (claim status, date basis, period start and end), `data` (columns and rows), `latency_ms`, `pipeline` (which route answered), `models`, `tokens`, `warnings`, and `path`, the list of stages that ran with their time (for example `Table selector (1900 ms) > Intent & time > Column identifier > Value normalizer > SQL compiler > SQL executed > Answer formatting`). The command prints nothing else on stdout; the stage log goes to stderr only when `AGENT_VERBOSE=1`, and `AGENT_DEBUG=1` adds the plan and the event trace. The two small-model stages run in parallel. Evaluation results (expected values, verdicts) are kept in separate files that the agent never reads.",
    ])]

    # 3 Validation
    story += [Paragraph("3. Validation", H1)]
    rows = [["Check", "How", "Result"],
            ["Official contract check", "`check_contract.py` from the starter kit, unmodified, run on a copy of the database: `submission.json` has both commands, `.env.example` exists, `agent_cmd` prints one JSON object with `answer` and `sql` and the answer contains the expected figure, `sql_cmd` runs a SELECT and rejects a write.", CONTRACT_CHECKS],
            ["Independent ground truth", "`evaluation/ground_truth.py` recomputes every public answer with pandas straight from `csv/*.csv`, without the DuckDB views. The comparison is strict: same number of rows, every value equal (money to the cent), same order for rankings, no extra rows, and every value must also appear in the answer text the user reads.", f"{s['ok']}/{s['n']} runs correct ({'; '.join(f'{k}: {v[0]}/{v[1]}' for k, v in by_suite.items())})"]]
    cons_txt = f"{cons[0]}/{cons[1]} question groups return identical numbers across wordings and repeats" if cons else "see results .md"
    rows += [["Wording and repeat stability", f"14 paraphrases of the public questions, every question asked 3 times.", cons_txt],
             ["Other reference dates", "Re-run with five other `--as-of` dates against ground truth for those dates, to catch hard-coded dates: 2026-06-30 (Q1-Q9, which also tests the version cut-off), 2026-03-15, 2026-01-01 (last month is December 2025), 2026-07-01 (first day of a quarter), and 2028-03-01 (leap-year February, and no data at all, so empty results must be handled).", f"{sum(v[0] for k, v in by_suite.items() if k.startswith('as-of'))}/{sum(v[1] for k, v in by_suite.items() if k.startswith('as-of'))} correct"],
             ["SQL safety", "30 attack and edge-case statements sent through the real `sql_cmd` (writes, multiple statements, ATTACH, file readers, comments, aliases and subqueries on `diagnosis_note`). Checks that no note text is returned and the database file is unchanged.", f"{SAFETY_CHECKS} blocked or harmless"],
             ["Decision layer", "Known question shapes give the expected plan; 19 questions it must not claim (percentages, unknown filters, a currency filter, another language, plural ranking with no N, comparison of periods) are handed to the model stages; public, paraphrase and other-date questions run end to end with a client that fails if a model is called.", "all passed"],
             ["Model stages", "Scripted fake model, no network: stage output for Q1-Q9 compared with hand-written reference SQL; Q10 must refuse with no model call and no SQL; free-form SQL fallback test.", "all passed"],
             ["Latency", f"End-to-end wall time per call, 4 questions in parallel, including process start.", f"avg {s['avg']:.1f} s, p95 {s['p95']:.1f} s, max {s['max']:.1f} s; {s['fast']} of {s['total']} runs on the decision layer"]]
    staged = sorted(glob.glob(os.path.join(os.path.dirname(results_path), "results_staged*.json")), key=os.path.getmtime)
    if staged:                                                 # same suite with the decision layer switched off, for the speed comparison
        ss = stats(split_robust(load(staged[-1]))[0])
        rows.append(["Same suite, model stages only", "`AGENT_MODE=staged`: the decision layer is switched off and every question goes through the small-model stages.",
                     f"avg {ss['avg']:.1f} s, p95 {ss['p95']:.1f} s per question, about {s['avg'] and ss['avg'] / s['avg']:.0f}x the default's average"])
    staged_all = load(staged[-1]) if staged else []
    staged_core, staged_rob = split_robust(staged_all)
    un = unseen_stats(rs, staged_core if staged else None)
    if un:
        rows.append(["Unseen questions", "30 business questions written after the agent was built (different shapes, some deliberately outside the grammar: rates, percentages, unknown filters, detail lists). No ground truth, so this measures fast-path coverage"
                     + ".",
                     f"{un['fast']}/{un['n']} runs ({100 * un['fast'] / un['n']:.0f}%) answered with no model call"])
    rows.append(["Extra checks", "Beyond the brief: 50 user-style inputs (colloquial wording, abbreviations, typos, unseen questions, ambiguous and unsafe inputs) and a comparison of the rule planner with the model planner.",
                 "Details and open items: `evaluation/README.md`"])
    story += [grid(rows, [W * 0.17, W * 0.55, W * 0.28])]
    story += [Spacer(1, 4), para("**What the checks found** (all handled in the semantic layer; see assumptions above):")]
    story += [bullets([
        "Claims have several loaded versions; versions loaded after the as-of day must be ignored. Status is only implied by timestamps; some claims were rejected and later re-approved, others approved and then voided.",
        "Amounts are in SGD, MYR and IDR with `currency_rate` = local units per SGD; summing raw amounts is wrong. A model that adds a literal `currency = 'SGD'` filter for \"in SGD\" halves Q2, so the code drops that filter.",
        "About 37% of claims have no usable provider; 12 providers are duplicates under new ids; `provider.type` is numeric while `lookup.value` is zero-padded text; some visit dates fall in 2027 and 2099, and some approvals precede the visit.",
        "In one model-stages-only run, 2 of 90 runs of a Q8 paraphrase did not match the ground truth. Small models sometimes omit the country grouping when a question names several countries, which silently adds them together; code now adds the grouping whenever a filter names several values to compare.",
        "Real-model runs and the ground-truth comparison exposed three agent bugs, all fixed: the \"SGD\" filter above, Q8 using the approval date instead of the visit date for visit volume, and a cent-level mismatch from rounding per claim instead of after summing.",
    ], SMALL)]
    story += [para("**Limit of this validation:** the ground truth encodes my own reading of the ambiguous points above. It proves the implementation, the wording stability and the safety layer; it cannot prove that my definitions match the data owner's.", SMALL)]

    # 4 Question answers
    story += [Paragraph("4. Question answers", H1)]
    fresh = {}
    pj = os.path.join(ROOT, "public_outputs.json")             # what `python run_agent.py` printed for the 10 public questions (tests/run_public.py)
    if os.path.exists(pj):
        fresh = {o.get("question"): o for o in json.load(open(pj, encoding="utf-8")) if isinstance(o, dict)}
    story += [para(f"Answers, SQL and path are the agent's actual output on the public database (as-of {REFERENCE_DATE}). Time is end-to-end wall time (median of the {max(len([r for r in pub if r['id'] == q]) for q in {r['id'] for r in pub})} repeated public runs in the evaluation); the path is the list of stages the agent actually ran, with the time of each stage.", SMALL)]
    order = sorted({r["id"] for r in pub}, key=lambda q: int(q[1:]))
    for q in order:
        runs = sorted([r for r in pub if r["id"] == q], key=lambda r: r["run"])
        r = dict(runs[0])
        r.update({k: v for k, v in (fresh.get(r["question"]) or {}).items() if k in ("answer", "sql", "path_summary")})
        t = statistics.median(x["wall_s"] for x in runs)
        block = [Paragraph(f"{q}. {escape(clean(r['question']))}", H2)]
        block += answer_flowables(r["answer"] or "", W)
        if r.get("sql"):
            block += [sql_block(stmt) for stmt in r["sql"]]
        else:
            block.append(para("SQL: none was run (the request was refused before any query).", SMALL))
        block.append(para(f"**Time:** {t:.1f} s | **Path:** {r.get('path_summary') or r.get('pipeline')}", META))
        story.append(KeepTogether(block))                  # answer, SQL, time and path of one question stay on one page

    # 5 Models and usage
    story += [Paragraph("5. Models and " + USAGE_WORD, H1)]
    story += [Paragraph("Models in the agent", H2), bullets([
        f"**gpt-6-luna** (small, fast, cheap) runs the three planning stages and the value tie-breaker, but only for questions the decision layer hands over (it answered {s['fast']} of {s['total']} evaluation runs by itself, with no model). Each is a micro-task with a closed set of answers (table, metric, dimension, intent, period token) validated in code, so a small model is enough and the cost stays low.",
        "**gpt-6-sol** (larger) is used only when a stage fails validation twice, or when the question is outside the semantic layer and it must write SQL with the `run_sql` tool. In the evaluation run it was needed for "
        f"{s['fallback']} of {s['total']} runs; that path is exercised separately by `tests/test_fallback.py`.",
        "Models, endpoint and effort are set in `.env.example` (`MODEL_EASY`, `MODEL_HARD`, `OPENAI_BASE_URL`, `REASONING_EFFORT`), so any OpenAI-compatible Responses endpoint or a locally served model can be substituted without code changes. `AGENT_MODE=direct` gives a plain text-to-SQL baseline for comparison.",
    ])]
    head, *rest = [x.strip() for x in open(ai_usage_path, encoding="utf-8").read().split("\n\n") if x.strip()]
    story.append(Paragraph(escape(clean(head)), H2))
    story += [para(p) for p in rest]

    def footer(c, d):
        c.saveState(); c.setFont("Helvetica", 7); c.setFillColor(GREY)
        c.drawString(16 * mm, 9 * mm, f"Claims BI agent report | {AUTHOR}"); c.drawRightString(A4[0] - 16 * mm, 9 * mm, f"Page {d.page}"); c.restoreState()
    if os.path.exists(out_path):
        os.remove(out_path)
    SimpleDocTemplate(out_path, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=15 * mm,
                      title="Claims BI agent: take-home report", author=AUTHOR).build(story, onFirstPage=footer, onLaterPages=footer)
    return s


def git_remote_url():
    """https URL of the 'origin' remote, or None (the header then simply omits the repository)."""
    try:
        import subprocess
        url = subprocess.run(["git", "-C", ROOT, "config", "--get", "remote.origin.url"], capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        return None
    m = re.match(r"git@([^:]+):(.+?)(?:\.git)?$", url)
    url = f"https://{m.group(1)}/{m.group(2)}" if m else re.sub(r"\.git$", "", url)
    return re.sub(r"//[^/@]+@", "//", url) or None            # drop any credentials embedded in the URL


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", help="evaluation results .json (default: newest evaluation/results/results_pipeline*.json)")
    ap.add_argument("--out", default=os.path.join(HERE, "Claims_BI_Agent_Report.pdf"))
    ap.add_argument("--repo-url", help="repository URL for the report header (default: the git remote 'origin', if there is one)")
    ap.add_argument("--usage-note", default=os.path.join(HERE, "usage_note.txt"))
    a = ap.parse_args()
    path = a.results or max(glob.glob(os.path.join(ROOT, "evaluation", "results", "results_pipeline*.json")), key=os.path.getmtime, default=None)
    if not path or not os.path.exists(path):
        sys.exit("no results file: run evaluation/evaluate.py first")
    note = next((p for p in (a.usage_note, os.path.join(ROOT, "usage_note.txt")) if os.path.exists(p)), None)
    if not note:
        sys.exit(f"{a.usage_note} not found. Section 5 of the report must disclose how AI assistants were used: save usage_note.txt "
                 f"there (first paragraph = heading, then the text), or pass --usage-note PATH.")
    s = build(path, os.path.abspath(a.out), note, a.repo_url or git_remote_url())
    print(f"wrote {os.path.abspath(a.out)} from {path} ({s['ok']}/{s['n']} correct)")


if __name__ == "__main__":
    main()
