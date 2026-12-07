# From analysis to pipeline

When the user's goal is answered (its last step done, the report current), offer once to turn
the analysis into scripts they keep:

> Shall I turn this into a pipeline? You get a script that recreates this analysis, and one
> that runs the alerts on new readings with the settings fixed, ready to schedule.

Two files, both in `aie-work/`:

| File | What it is for | How it is made |
|---|---|---|
| `rerun.py` | Recreates the whole analysis from the original data in a new session, every recorded step with its final settings and seed. For audit and handover. | Written by `aie_log` after every recorded step. Check it once: run it and compare the numbers. |
| `pipeline.py` | Runs only the steps that produce the answer, on new data, with every setting fixed. Exit codes for a scheduler. | `aie_log.write_pipeline(...)`, below. |

## Writing `pipeline.py`

Ask which result they want each run to produce, if the goal leaves it open (for alerts: the
alerts and the alert score per unit), and what should count as needing attention.

```python
aie_log.write_pipeline(
    {"scores": detect_result, "alerts": alerts_result},
    freeze={"alerts": ["prediction_threshold", "counter_threshold"]},
    outputs={"alerts": ["alerts", "score_series"]},
    attention='(results["alerts"].table("alerts")["end_time"] >= latest).any()',
    attention_note="a door is alerting on the latest day",
    title="Door fault alerts",
    description="Raises an alert when a door's warning score stays at 5 or above for 3 days.",
)
```

- **Steps**: label to the recorded result, in the order they run. Only the steps that make the
  answer: never the health check, tuning or exploration runs. A step that reads a dataset
  another step saved needs that step listed before it (`detect` before `generate_alerts`);
  `write_pipeline` says which one is missing.
- **Nothing is searched again.** Steps run with their recorded config, so settings found by
  tuning (copied into `detect`'s config) stay as they are. Values a step searched for itself
  are fixed with `freeze`, copied from its summary: for `change_detection.generate_alerts`,
  `prediction_threshold` and `counter_threshold`. A search that cannot be fixed this way is
  replaced by a run with its found settings, recorded, and that run goes in the pipeline: for
  `state_mapping.optimise`, `embed_and_cluster` with the found `n_neighbors`, `min_dist` and
  `metric` (it maps each run's data afresh, so state numbers can change between runs; say so).
  A fixed step scores against events only when an event log is given, so it also runs on new
  data without one.
- **Outputs**: label to the result tables written as CSV, plus summary.json (status, each
  step's summary, the last timestamp in the data). Name the tables the user acts on.
- **Attention**: a Python expression over `results` (label to result), `data` and `latest`
  (the last timestamp in the data, UTC). When it is true the script exits with code 2 and
  summary.json carries `attention_note`. Typical: a unit alerting on the latest day; a
  forecast crossing the limit within N days
  (`(results["rul"].table("<table>")["<days column>"] < 14).any()`, column names from
  `describe()`).

Then run it once on the original data and check the outputs match the analysis (same alerts,
same numbers), and once more with `--data <label>=<file>` if the user has newer data. Tell the
user, for their profile:

- how to run it (`python pipeline.py --data <label>=<new file>`), what it writes, and the exit
  codes: 0 nothing needs attention, 2 needs attention, 1 failed;
- that it needs the SDK and `AIENGINE_API_KEY` where it runs, and works in a temporary session
  it deletes;
- that settings are fixed: when the equipment or its use changes, redo the analysis rather
  than edit the numbers.

Data the user loaded with code (a database query) is loaded the same way by the pipeline, so
read passwords from environment variables, as in the analysis. Add a "Running it on new data"
section to the report with the same points in two or three sentences.
