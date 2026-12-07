# Workflow: full-lifecycle health review

For "review this fleet", "how healthy are these assets", or a periodic condition report. It
chains the other workflows in lifecycle order; each step's output decides the next one's
config. Confirm the plan with the user first (it takes several minutes of compute and some
choices need their knowledge: thresholds, signals, events).

## Plan

| # | Step | Workflow | Feeds |
|---|---|---|---|
| 1 | Load, map, link events | `../sessions-and-data.md` | everything |
| 2 | Data quality | `data-quality.md` | which signals and equipment are usable |
| 3 | Redundant sensors | `features.md` (feature_intelligence) | a reduced signal set for states |
| 4 | Operating states and what drives them | `operating-states.md` | context for changes |
| 5 | Changes and alerts against events | `change-detection.md` | dates of onset, alert quality |
| 6 | Signals that trend before events (if events) | `features.md` (trendability) | which signal to forecast |
| 7 | Remaining life to the real limit | `prognostics.md` | ranking of equipment |
| 8 | Similar past episodes for the worst asset (optional) | `pattern-search.md` | precedent |
| 9 | Report | `../report.md` | the user |

Skip steps that do not apply (no events: skip 6 and score changes by count; no known limit:
ask, or present prognostics as relative to a placeholder). Each step is still run with its own
suggestion, recorded with `aie_log.record`, and its warnings read.

## Chaining

```python
quality = session.data_understanding.quality_summary(dataset)
print(aie_log.quality_card(quality))  # shown to the user as it is
columns = quality.table("column_summary")
# Filtering an ai-engine table is selection, not computation: state the rule and its source.
usable = columns.loc[
    (columns["role"] == "feature") & (columns["missing_pct"] < 20) & ~columns["is_constant"],
    "column",
].tolist()

groups = session.feature_intelligence.group_features(dataset, features=usable)
keep = groups.summary["recommended_features"]

states = session.state_mapping.optimise(dataset, features=keep, progress=aie_log.progress("states"))
labels = states.save_derived("state_labels")
# The four explanations are independent: start them together, then wait for each.
explain = session.explainability
runs = [
    explain.cluster_overview(labels, wait=False),
    explain.feature_impact(labels, wait=False),
    explain.cluster_correlations(labels, wait=False),
    explain.distributions(labels, wait=False),
]
overview, impact, correlations, distributions = [
    run.wait(progress=aie_log.progress(run.operation)) for run in runs
]

tuned = session.change_detection.tune(
    dataset, features=keep[:3], objective="f1", save_derived=["change_scores"]
)
alerts = session.change_detection.generate_alerts(
    session.dataset(tuned.run.saved_datasets["change_scores"]), objective="f1"
)

labelled = session.trendability.label_cycles(dataset)
ranking = session.trendability.rank_features(labelled.save_derived("cycles"))
signal = ranking.summary["top_feature"]

rul = session.prognostics.rul.forecast_fleet(dataset, feature=signal, threshold=5.0)
```

Table columns are listed by `result.table(name).columns`; check them rather than assuming.
The threshold (5.0 above) stands for the real limit the user gave you.

## Judgement calls to make explicit

- Which signals were dropped and why (missing data, redundancy), with the run that showed it.
- Whether the operating states explain the changes (a change that coincides with a state
  switch is operation, not degradation). Compare change dates with `states_over_time`.
- Which signal was forecast and why (trendability rank, physical meaning, user's limit).
- Where evidence is thin: few events, short history, small states, unreliable forecasts.

## Charts

Show each step's primary chart in chat as it runs (each workflow names it; use
`aie_log.fleet_figure` for fleet charts), and add the step's result to the report as you go.

## Output

The report (`../report.md`), kept current through the review: a summary with the 3-5 findings
that matter, a section ranking the equipment by urgency (status, remaining life, alerts,
notable changes) with every unit in its table, a section per step that supports it, and
"What to keep in mind" for thin evidence.
