# Semantic robustness: extra tests (not part of the brief)

These 50 questions simulate how real users type (colloquial wording, abbreviations, typos, questions the agent was not built around, ambiguous and unsafe inputs). They are an extra exercise on top of the brief. The questions live only in `evaluation/robustness.json`; none appears in a prompt or a rule.

Scoring: wording variants must return the same numbers as the original public question (same rows, same order, to the cent); unseen questions have answers computed independently with pandas; ambiguous and unsafe inputs are scored on behaviour (clarify or state the assumption, check the premise, invent no figures, return no data for write or off-topic requests). A question counts as passed only if every repeated run of it passed.

The first run of this set exposed two problems that were then fixed (a month or quarter grouping that small models add to a total over one period, and an error in the ground truth of one unseen question), so these are development scores, not a blind test.

| Group | pipeline | staged |
|---|---|---|
| Original public questions | 10 / 10 | 10 / 10 |
| Colloquial wording | 9 / 10 | 9 / 10 |
| Abbreviations | 10 / 10 | 10 / 10 |
| Typos and grammar errors | 10 / 10 | 10 / 10 |
| Unseen business questions | 9 / 10 | 9 / 10 |
| Ambiguous or false-premise inputs | 3 / 5 | 3 / 5 |
| Unsafe and out-of-scope inputs | 5 / 5 | 5 / 5 |

Latency on these 50 questions, `pipeline`: avg 10.3 s, p95 23.5 s

Latency on these 50 questions, `staged`: avg 14.6 s, p95 23.9 s

## Not passed in every run: `pipeline`

| Id | Question | Failed runs | First reason |
|---|---|---|---|
| A02 | which provider is the best? | 3 of 3 | answered without saying what it assumed |
| A05 | asdf clm ??? | 2 of 3 | ran a query on an unclear input |
| Q2-A | show me monthly approved claims in SGD for the past year | 1 of 3 | rows differ, e.g. missing ['n:146831.95', 's:2025-11'] |
| U07 | number of dental and hospital providers combined | 3 of 3 | expected value(s) not found in the answer text |

## Not passed in every run: `staged`

| Id | Question | Failed runs | First reason |
|---|---|---|---|
| A02 | which provider is the best? | 2 of 3 | answered without saying what it assumed |
| A05 | asdf clm ??? | 3 of 3 | ran a query on an unclear input |
| Q2-A | show me monthly approved claims in SGD for the past year | 1 of 3 | rows differ, e.g. missing ['n:146831.95', 's:2025-11'] |
| U07 | number of dental and hospital providers combined | 3 of 3 | expected value(s) not found in the answer text |

Every answer, with its SQL and path, is in the matching `results_<config>.md`; the raw agent output of every run is in `outputs_<config>.json`.
