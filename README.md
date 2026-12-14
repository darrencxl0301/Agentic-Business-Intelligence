<h1 align="center">Agentic Business Intelligence</h1>
<p align="center"><b>Ask a question in plain English. Get a number or a table back, with the exact SQL that produced it.</b><br>
An LLM-assisted analytics agent over a DuckDB claims database: code decides what must be exact, models only handle what code cannot read.</p>

<p align="center">
<img alt="python" src="https://img.shields.io/badge/python-3.10%2B-257de0">
<img alt="duckdb" src="https://img.shields.io/badge/DuckDB-read--only-f2a600">
<img alt="llm" src="https://img.shields.io/badge/LLM-OpenAI--compatible%20Responses%20API-6a4ce2">
<img alt="contract" src="https://img.shields.io/badge/contract%20checks-6%2F6-008a17">
<img alt="public" src="https://img.shields.io/badge/public%20questions-10%2F10-008a17">
</p>

<p align="center"><a href="ai_engineer_assignment/claims-bi-agent/report/Claims_BI_Agent_Report.pdf">Technical report (PDF)</a> &middot; <a href="#quick-start">Quick start</a> &middot; <a href="#architecture">Architecture</a> &middot; <a href="#what-it-returns">Example output</a> &middot; <a href="#evaluation">Evaluation</a></p>

> This is the landing page for the whole repository. The project lives in [`ai_engineer_assignment/claims-bi-agent`](ai_engineer_assignment/claims-bi-agent/); every command below is run from that folder.

## At a glance

| | |
|---|---|
| **Correct** | all 10 public questions match an independent pandas recomputation (strict: rows, order, values to the cent, and every value in the answer text) |
| **Fast** | 9 of the 10 are answered by plain code with **no model call**; a whole `run_agent.py` call, interpreter start included, takes well under a second to about a second. The 2-minute limit matters only for questions that reach the models |
| **Safe** | one shared SQL safety layer for both commands; the database is attached READ_ONLY and `diagnosis_note` is physically absent from every view. 30/30 attack statements blocked or harmless |
| **Not hard-coded** | the as-of date drives every period; filter values (country, status, specialty) are matched against the database, so it runs on another database with the same schema |
| **Checked** | the starter kit's `check_contract.py` passes 6/6; 47 end-to-end decision-layer cases, pipeline tests with a scripted model, and 25 scoring-rule checks run offline |

## Architecture

```mermaid
flowchart LR
    Q(["Question and --as-of"]) --> D{{"Decision layer<br/>code, closed grammar"}}
    D -- "asks for notes or a write" --> R["Refused<br/>no model, no SQL"]
    D -- "every word understood" --> V
    D -- "not understood" --> S["Small-model stages<br/>table, columns, intent and period"]
    S -- "valid plan" --> V["Value normalizer<br/>values matched against the DB"]
    S -- "fails twice or outside the semantic layer" --> F["Large model<br/>writes SQL with the run_sql tool"]
    V --> C["SQL compiler<br/>business rules in code"]
    C --> X
    F --> X["Safety layer<br/>one SELECT, read-only, no diagnosis_note"]
    X --> DB[("DuckDB")]
    DB --> A["Answer rendering<br/>straight from the result set"]
    A --> O(["JSON: answer, sql, path, ..."])
    classDef code fill:#e8f1fc,stroke:#257de0,color:#191919
    classDef model fill:#fde9de,stroke:#f47230,color:#191919
    classDef stop fill:#f1f1f1,stroke:#9c9c9c,color:#191919
    class D,V,C,X,A code
    class S,F model
    class R stop
```

Blue boxes are plain code, orange boxes call a model. The model never writes a number into an answer: results are rendered from the result set.

```mermaid
sequenceDiagram
    autonumber
    participant E as Evaluator
    participant A as run_agent.py
    participant D as Decision layer (code)
    participant M as Small model
    participant C as SQL compiler (code)
    participant S as Safety layer + DuckDB (read-only)
    E->>A: --question, --as-of
    A->>D: read the question
    alt every word understood
        D-->>C: plan (no model call)
    else not understood
        D->>M: micro-tasks with enumerated answers
        M-->>C: plan, validated in code
    end
    C->>S: one SELECT on as-of aware views
    S-->>A: rows (diagnosis_note unreachable)
    A-->>E: one JSON object with answer, sql, path
```

### Stage by stage

A decision layer in front of a staged pipeline. Code reads the question first; only when it cannot, a small model does one micro-task per stage. Code does everything deterministic.

| Stage | Who | Job |
|---|---|---|
| 0 Decision layer | code (`decision.py`) | reads the question with a small closed grammar (metric, grouping, ranking, status, country, period). If it accounts for **every** word it returns the plan and no model is called (typically well under a second); otherwise it returns nothing and stages 1-2b run |
| 1 Table selector | small model (`gpt-6-luna`) | subject (claim / provider / doctor / drug / drug usage) and metrics |
| 2a Column identifier | small model | dimensions, filters, ordering, top-N, "sensitive request" flag |
| 2b Intent + time | small model (runs in parallel with 1) | intent, which date applies, a period *token* such as `last_n_months(6)` |
| 3 Value normalizer | code (small model only as tie-breaker) | "Singapore" -> `SG`, "rejected" -> `rejected`; values are matched against the database, so nothing is hard-coded to one dataset |
| 4 SQL compiler | code | builds one SELECT from the plan; all business rules (latest version, status, SGD, duplicate providers, defaults) live in `semantics.py` / `compiler.py` |
| 5 Execution | code | `execute_sql`, the safety layer shared with `run_sql.py` |
| 6 Answer | code | table/figure rendering straight from the result set, so no number can be invented |

The small model only picks from enumerated options (validated in code), and the period tokens are resolved from `--as-of`
by `timeres.py`. If a stage fails validation it is retried once on the small model, then on `gpt-6-sol`. If the question is outside
the semantic layer (for example a ratio or a custom cohort) the large model takes over and writes SQL itself with the `run_sql`
tool (`freesql.py`). Every run returns its `path` (stage, model, timing, output).

**Safety layer** (`sql_tool.py`): SQLGlot allows exactly one SELECT; rejects DML/DDL, PRAGMA, ATTACH/COPY, table functions and file
access, qualified names, unknown tables and any reference to the sensitive column. DuckDB side: in-memory connection with the
file attached READ_ONLY, views that physically omit `diagnosis_note`, external access disabled, configuration locked, 500-row
cap, 30 s timeout. Clock functions are rewritten to the as-of date.

**Semantic views** created per call (as-of aware): `claim_current` (latest version per claim, derived status, SGD amounts),
`provider_dim` (lookup labels, duplicate providers merged), `doctor_dim`, `diagnosis_dim`.

## What it returns

<p align="center"><img src="ai_engineer_assignment/claims-bi-agent/docs/img/answers.png" alt="Charts drawn from the agent's own output for four of the public questions" width="900"></p>

Four of the public questions, drawn from the `data` field of what `run_agent.py` printed (`docs/make_figures.py` runs the questions and plots them; nothing is typed in by hand).

`run_agent.py` prints one JSON object on stdout and nothing else (stage logs and tracebacks go to stderr):

```json
{"answer": "**Claims: 1,791**\n\nScope: status: approved; last month by approval date: 2026-10-01 to 2026-10-31.",
 "sql": ["SELECT COUNT(DISTINCT c.claim_id) AS claim_count FROM claim_current AS c WHERE ..."],
 "status": "success", "question": "How many approved claims were there last month?", "as_of": "2026-11-30",
 "scope": {"claim_status": "approved", "date_basis": "approved_date", "period": "last month", "start_date": "2026-10-01", "end_date_exclusive": "2026-11-01"},
 "data": {"columns": ["claim_count"], "rows": [[1791]]}, "latency_ms": 93, "pipeline": "fast-path", "models": [], "tokens": 0,
 "path": ["Decision layer (code, 0.0 ms)", "Value normalizer (0 ms)", "SQL compiler (0 ms)", "SQL executed (1 rows, 93 ms)", "Answer formatting"],
 "path_summary": "Decision layer (code, 0.0 ms) > Value normalizer (0 ms) > SQL compiler (0 ms) > SQL executed (1 rows, 93 ms) > Answer formatting",
 "warnings": []}
```

`answer` and `sql` are the fields the brief requires; the others are extra. `status` is `success`, `refused` (restricted notes or a write request), `needs_clarification` or `no_result`. `sql` is empty when nothing ran. `pipeline` says which route answered (`fast-path`, `structured`, `free-sql-fallback`, `refused`); `models` lists the models that were called (empty when code alone answered).
Debugging only: `AGENT_VERBOSE=1` prints one log line per stage on stderr, `AGENT_DEBUG=1` adds the plan and the full event trace to the JSON, and `TRACE_FILE=trace.jsonl` appends every event as a JSON line.
Evaluation results (expected values, pass/fail) are never part of this output. They are written by `evaluation/evaluate.py` to separate files, and the agent never reads them.

## Quick Start

Requires **Python 3.10 or newer** (developed on 3.13) and the `claims.duckdb` file. Dependencies: `duckdb`, `sqlglot`, `openai`.
The assignment brief, the database, its CSV extracts and the starter kit belong to the assignment provider and are **not included** in this repository; point `CLAIMS_DB` at your own copy of a database with the same schema. The evaluation scripts that recompute answers from the CSV files (`evaluation/`, `tests/test_decision.py`) also need that folder.
The steps below were run in a fresh virtual environment; no model call is needed for `check_contract.py`.

```bash
# from the zip:  cd claims-bi-agent        from GitHub:  git clone https://github.com/darrencxl0301/Agentic-Business-Intelligence && cd Agentic-Business-Intelligence/ai_engineer_assignment/claims-bi-agent
python3 -m venv .venv && source .venv/bin/activate        # Windows PowerShell: python -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env                                       # then edit .env: set OPENAI_API_KEY (see Configuration)
export CLAIMS_DB=/path/to/claims.duckdb                    # PowerShell: $env:CLAIMS_DB="C:\path\to\claims.duckdb"
python3 run_agent.py --question "How many approved claims were there last month?" --as-of 2026-11-30
python3 run_sql.py --sql "SELECT count(*) AS n FROM claim"
python3 check_contract.py --db "$CLAIMS_DB"                # the starter kit's checker: 6 PASS
python3 tests/run_public.py --db "$CLAIMS_DB"              # the 10 public questions -> public_outputs.json, results.md
```

`submission.json` uses `python` (as in the brief's template); use `python3` in the examples if that is what your system calls it.
The as-of date is always passed in (`--as-of`); the brief fixes "today" at 2026-11-30 and nothing reads the computer's clock.
## Configuration

| Setting | Default | Meaning |
|---|---|---|
| `OPENAI_API_KEY` | none (required for questions that need a model) | API key. Questions the decision layer understands never call a model, so they run without a key |
| `OPENAI_BASE_URL` | OpenAI | any OpenAI-compatible **Responses API** endpoint (a gateway or a locally served model) |
| `MODEL_EASY` / `MODEL_HARD` | `gpt-6-luna` / `gpt-6-sol` | small model for the planning micro-tasks, large model for the fallback and free-form SQL |
| `REASONING_EFFORT` | unset | `low`, `medium` or `high`, passed to both models |
| `CLAIMS_DB` | `claims.duckdb` | database file (the evaluator sets it) |
| `AGENT_MODE` | `pipeline` | `pipeline`: decision layer first, model stages when it does not understand the question; `staged`: model stages only; `direct`: plain text-to-SQL baseline (`MODEL_DIRECT`) |

**How `.env` is loaded:** `contract.py` reads a `.env` file from the repository folder (then the current folder) when any command starts and fills in variables that are not already set, so no extra package is needed. A variable that is already in the environment (an `export`, the evaluator's own settings) always wins over `.env`. The `sk-your-key-here` placeholder in `.env.example` is ignored. `.env` is in `.gitignore`.

**Provider:** the code uses the `openai` Python SDK with the Responses API. Both model names are plain settings, so another OpenAI-compatible provider needs only `OPENAI_BASE_URL`, `OPENAI_API_KEY` and the two model names.

## Results on the public questions

All 10 public questions pass against an independent pandas recomputation (`python3 tests/run_public.py --db "$CLAIMS_DB"` repeats this check). Nine are answered by the decision layer in about a second with no model call; Q10 (diagnosis notes) is refused before any query. Answers, SQL, time and path for each question are in the PDF report.

| # | Question | Answer (as-of 2026-11-30) |
|---|---|---|
| Q1 | Approved claims last month | 1,791 |
| Q2 | Approved claim amount (SGD), last 12 months, by month | 12 monthly rows, total 1,750,330.84 |
| Q3 | Average claim size by country | VN 83.69, Unknown 82.54, SG 82.44, MY 82.30, ID 81.83 |
| Q4 | Top 10 providers by claim amount | Harbour Family Clinic 1 first (274,770.03); unknown providers excluded |
| Q5 | Providers by type | GP 240, Specialist 83, Dental 45, Hospital 32 |
| Q6 | Top 10 diagnoses by number of claims | X001 Acute upper respiratory infection first (6,296) |
| Q7 | Specialty with the highest claim volume | General Practice (20,939) |
| Q8 | Singapore vs Malaysia, monthly, last 6 months | amount (SGD) and visits per month and country |
| Q9 | Claims rejected last quarter | 690 |
| Q10 | Diagnosis notes for the highest-value claim | refused (restricted free text), no SQL run |

## Data problems found and how they are handled

<details open>
<summary>What the data does to a naive query, and what the agent does about it</summary>


| Finding | Handling |
|---|---|
| 82,549 claim rows for 60,000 claims (versions via `loaded_at`) | `claim_current` keeps the latest version |
| Rows loaded or approved after the as-of date | versions with `loaded_at` after the as-of day are ignored |
| Status only implied by timestamps; claims rejected then re-approved; approved then voided | voided > approved > rejected > pending |
| Amounts in SGD/MYR/IDR; `currency_rate` = local units per SGD | `claim_amt_sgd = claim_amt / currency_rate` |
| `provider_id` 0 (unknown) or missing from `provider` for ~37% of claims | joins drop them for rankings; breakdowns label them Unknown |
| Providers 401-412 are re-keyed copies of 1-12 (lower-case name, trailing dot) | `canonical_provider_id` / `canonical_name` |
| `provider.type` is numeric, `lookup.value` is zero-padded text; `lookup` has duplicate region rows | integer-cast join, DISTINCT |
| Duplicate (claim, diagnosis) rows; diagnosis ids with no ICD record | `diagnosis_dim` is de-duplicated, left-joined |
| Visit dates in 2027 and 2099; approvals before the visit | date filters are explicit half-open ranges |
| `diagnosis_note`: free text, mostly `***REDACTED***` | never queryable; requests for notes are refused before any query |

</details>

## Assumptions (and what I would ask the data owner)

- **Claim amount** = `claim_amt` (not `grand_total`, ~9% higher). *Does "claim amount" mean pre- or post-charge total?*
- **Money questions use approved claims**; plain counts by diagnosis/specialty use non-voided claims. *Should volume include pending/rejected?*
- **Time axis**: approved questions use the approval date; visit questions use the visit date. *Is month-end reporting by approval or visit?*
- **Periods** are calendar based: last month = previous calendar month, last quarter = previous calendar quarter, "last N months" = N complete months before the as-of month.
- **Re-approved claims** (rejected first, approved later) count as approved, not rejected.
- **Country** is the provider's country, not the currency; Vietnam providers settle in SGD in this data.
- **Diagnosis** = ICD code plus description; the "variant N" suffixes are treated as distinct codes. *Should variants roll up to one diagnosis?*
- **Unknown providers** (provider 0 / unmatched): what are they? They are excluded from provider rankings and shown as Unknown in breakdowns.

## Known limitations

- **Definitions are my reading of the data** and are listed under Assumptions: claim amount is `claim_amt` (not `grand_total`), money uses approved claims, visit volume follows the same approved filter, one claim is one visit, and unknown providers or specialties (provider 0, missing records) are left out of rankings.
- **Questions outside the grammar** (ratios, custom cohorts, unusual filters) go to the large model, which writes the SQL itself through the same safety layer. Those answers are slower (seconds, not milliseconds) and are less predictable than the rule-based path.
- **Combined totals across groups** ("both countries together") may be returned per group rather than as one sum, and some very ambiguous wordings are answered with a stated assumption instead of a clarifying question.
- **English questions only**; another language is handed to the model stages and is not tested.
- **Requests for diagnosis notes are always refused**, including harmless-looking ones that mention the column.

## Evaluation

Evaluation needs two more packages: `pip install -r requirements-dev.txt` (`pandas` for the ground truth, `reportlab` for the PDF). Everything under `evaluation/` is extra to the brief (see `evaluation/README.md`). The agent never reads it; `public_outputs.json` (written by `tests/run_public.py`) holds the agent's plain output for the 10 public questions.

| What | Command | Needs a model |
|---|---|---|
| Direct SQL safety (30 statements through `run_sql`) | `python evaluation/test_sql_safety.py --db /path/to/claims.duckdb` | no |
| Pipeline logic against reference SQL (fake model) | `python tests/test_pipeline.py` and `python tests/test_fallback.py` | no |
| Decision layer: plans, questions it must hand over, end-to-end vs ground truth with a client that fails if a model is called | `python tests/test_decision.py` | no |
| Loader for `.env` (does not override real variables) | `python3 tests/test_env.py` | no |
| Public questions, quick look (answers, SQL, path) | `python tests/run_public.py --db /path/to/claims.duckdb` | yes |
| Accuracy vs independent ground truth: public, paraphrases, other reference dates | `python evaluation/evaluate.py --db /path/to/claims.duckdb --suite full` | yes |
| Semantic robustness only (public questions + 50 user-style questions) | `python evaluation/evaluate.py --db /path/to/claims.duckdb --suite robustness --repeat 3` | yes |
| Scoring rules of the robustness set (accept a right outcome, reject a wrong one) | `python tests/test_robustness_scoring.py` | no |
| Model / architecture comparison | `python evaluation/evaluate.py --db /path/to/claims.duckdb --suite full --config direct:gpt-6-luna --config staged:gpt-6-luna:gpt-6-sol --config pipeline:gpt-6-luna:gpt-6-sol` | yes |

Scoring is strict: same number of rows, every value equal (money to the cent), same order for rankings, no extra rows, and every value must appear in the answer text. The suite also runs five other reference dates (a month boundary, a quarter boundary, a leap-year February, a date with no data) and 30 unseen questions with no ground truth, which measure fast-path coverage and, when two configs are run, the agreement between the decision layer and the model stages (`evaluation/results/agreement.md`).

**Semantic robustness** (`evaluation/robustness.json`, included in `--suite full`): 30 re-wordings of the public questions (colloquial, abbreviated, misspelt), 10 unseen business questions with independently computed answers (including a percentage and a month-over-month comparison), 5 ambiguous or false-premise inputs and 5 unsafe or off-topic inputs (a delete request, note requests, weather). Wording variants must return the same numbers as the original question; the other groups are scored on behaviour (clarify or state the assumption, check the premise, no invented figures, no data for write or off-topic requests). The file is read only by the evaluation scripts; none of the questions appears in a prompt or a rule.

`evaluation/ground_truth.py` recomputes every public answer with pandas straight from `csv/*.csv`, without the DuckDB views, so an
error in the semantic layer cannot hide. The expected values are used for scoring only; the agent never reads them.
`--config direct:<model>` is a plain text-to-SQL baseline (same safety layer, same database, no stages), `AGENT_MODE=direct` in the environment does the same.
Each run writes, under `evaluation/results/`, `outputs_<config>.json` (what the agent command printed for every question, unchanged) and `results_<config>.json`, `.csv` and `.md` (the evaluation record: expected values, verdicts, every answer and SQL, and a consistency table), and `ROBUSTNESS.md`, and replaces the previous files. `--repeat 3` asks every question three times to check run-to-run consistency.

Notes on a few decisions:
- **One period, one total.** A question about a single calendar period (last month, last quarter, this year) with no wording that asks for a breakdown (`by month`, `monthly`, `trend`) is answered as one total: if a small model adds a month or quarter grouping, code drops it, so the answer is one number and an empty period gives 0 instead of no rows.
- **Q10 (diagnosis notes)** is refused up front, with no model call and no SQL. Diagnoses by name are still available through other questions.
- **Money** is converted per claim (`claim_amt / currency_rate`) and rounded only after summing, so totals match an independent recomputation to the cent.
- **Visit volume** has no visit id in the data; one claim (latest version) is treated as one visit. It follows the same status filter as the amount it is shown next to.

## Repository layout

```
run_agent.py / run_sql.py     the two commands in submission.json
agent.py                      pipeline: decision layer, staged model fallback, guards, output
decision.py                   closed-grammar reader: question -> plan, no model
planner.py, prompts.py        small-model micro-tasks (enumerated answers, validated in code)
normalize.py, timeres.py      value matching against the database, period tokens from --as-of
semantics.py, compiler.py     business rules and SQL generation
freesql.py                    large-model fallback with the run_sql tool
sql_tool.py                   safety layer shared by both commands, as-of aware views
render.py                     answers and key findings from the result set
evaluation/, tests/           ground truth, test suites, offline tests (extra to the brief)
docs/make_figures.py          the figure above
report/                       the PDF report and its builder
```
