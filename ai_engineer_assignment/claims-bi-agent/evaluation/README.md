# Extra material: evaluation

Nothing in this folder is needed to run the agent, and the agent never reads it. It holds the tests I used to check the work beyond the brief.

| Path | What it is |
|---|---|
| `evaluate.py` | Runs the real agent command on every case, scores it against the independent ground truth, writes the files below. |
| `ground_truth.py` | The expected answers, recomputed with pandas straight from `csv/*.csv` (no DuckDB views, no agent code). |
| `suites.py`, `robustness.json` | The cases: the 10 public questions, paraphrases, five other reference dates, 30 unseen questions, and 50 user-style inputs. |
| `test_sql_safety.py` | 30 attack and edge-case statements through the SQL command. |
| `results/outputs_<config>.json` | What the agent command printed for every run, unchanged. |
| `results/results_<config>.json`, `.csv`, `.md` | The evaluation record per run: expected value, verdict, reason, time, and every answer with its SQL. |
| `results/ROBUSTNESS.md` | The 50 user-style inputs per group, with the questions that did not pass. |
| `results/agreement.md` | The rule planner against the model planner on the 30 unseen questions. |

Run: `python evaluation/evaluate.py --db ..\claims.duckdb --suite full --repeat 3 --config pipeline:gpt-6-luna:gpt-6-sol --config staged:gpt-6-luna:gpt-6-sol`
(about 15 to 20 minutes; `--suite public` takes about a minute, `--suite robustness` runs the public questions plus the 50 inputs).
