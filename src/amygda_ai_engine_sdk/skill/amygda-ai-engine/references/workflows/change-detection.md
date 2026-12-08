# Workflow: when did this asset change, and what changed?

Module `change_detection`. An EWMA control chart gives every row a confidence score per feature;
a *change* is a run of rows whose confidence is at or beyond +1 (signal moved up) or -1 (down).
Events (failures, maintenance) are optional; with events linked, changes and alerts are scored
against them.

```
tune (or detect) --save change_scores--> generate_alerts       (alerts, scored against events)
                                     \-> cluster_change_types  (what kind of change: step, ramp)
```

## Ask first

- Which signal(s)? One feature is univariate; two to five are tuned together (multivariate).
  If the user does not know, use `trendability` or `explainability` results, or ask.
- Are there events? If yes, upload and link them (`dataset.link_events(events)`).
- What matters more: catching every event (recall), few false alarms (precision), or a balance
  (F1)? Without events: roughly how many changes per fleet would be useful to review?

## Steps

```python
suggestion = session.change_detection.suggest_config("tune", dataset, features=["temperature"])
print(suggestion.explain())
tuned = session.change_detection.tune(
    dataset, suggestion, objective="f1", save_derived=["change_scores"]
)
for issue in tuned.warnings:
    print(issue)
print(tuned.summary["total_changes"], tuned.summary["best_score"], tuned.summary["objective"])
print(
    tuned.summary.get("holdout_f1_pct"), tuned.summary.get("lead_time_median_days")
)  # with events
parameters = tuned.table("parameters")  # EWMA settings chosen per feature
changes = tuned.table("changes")  # one row per change: equipment, direction, start/end
aie_log.record(
    tuned,
    question="When did temperatures shift?",
    suggestion=suggestion,
    reasons={"objective": "user wants a short list of credible changes"},
)
scores = session.dataset(tuned.run.saved_datasets["change_scores"])
aie_log.save_state(session, scores=scores)
```

Turn the scores into alerts (combines the chosen features into one score; threshold and
persistence are tuned unless fixed):

```python
alerts = session.change_detection.generate_alerts(scores, objective="f1")
print(alerts.summary["alerts_total"], alerts.summary["recall_pct"], alerts.summary["precision_pct"])
print(alerts.summary["lead_time_median_days"])
alerts.table("alerts")  # one row per alert, with outcome when events exist
alerts.table("score_contributions")  # which feature drives each alert
```

Classify the changes by shape:

```python
types = session.change_detection.cluster_change_types(scores, feature="temperature")
types.summary["n_clusters"], types.summary["silhouette_avg"]
types.table("cluster_summary")
named = session.change_detection.cluster_change_types(
    scores, feature="temperature", tags={"1": "step_up", "2": "ramp_down"}
)
```

Clustering is repeatable, so re-running with `tags` labels the same clusters. Assign tags only
from what the cluster shapes show (`cluster_shapes` chart) and say who named them.

## Choosing the config (tuning operations)

| Goal | Setting | Why |
|---|---|---|
| Balanced (default with events) | `objective="f1"` | catches failures without flooding with changes |
| Catch every failure | `objective="recall"` | maximises events detected; expect many changes, many of them noise |
| Few false alarms | `objective="precision"` or `"f1"` | penalises changes that are not followed by an event |
| No events, review workload | `objective="change_count"` with `min_/max_positive_changes`, `min_/max_negative_changes` | finds the most changes inside the range the user can review |
| Only rises (or falls) matter | `direction="positive"` / `"negative"` | the target counts only that direction |
| Failures foreseeable N days ahead | `min_days_to_event=N` | a change counts as detecting an event up to N days after it ends |
| Stable search on noisy data | larger `n_trials` (e.g. 300) | more settings tried; say it took longer |

- After `tune`, if the user wants a different sensitivity, call `detect` with explicit settings
  instead of guessing a new objective: smaller `forget_factor` / `weight` react only to
  sustained shifts, larger ones to short ones.

```python
manual = session.change_detection.detect(
    dataset,
    ewma=[{"feature": "temperature", "pre_n": 14, "forget_factor": 0.05, "weight": 0.1}],
    save_derived=["change_scores"],
)
```

- `generate_alerts`: `objective` as above (`alert_count` without events), `min_alerts` /
  `max_alerts` bound the count, `prediction_threshold` and `counter_threshold` fix the search
  when the user already knows them, `evaluation_window` merges alerts closer than N rows.
- Recall near 100 % with hundreds of one-row changes means the detector is over-sensitive, not
  that the problem is solved. Report changes per equipment per month and suggest F1.
- Long changes can no longer wrap around events: a change matches an event only when it starts
  at most `max_lead_days` before it (suggested from the data), and `suggest_config` sets the
  minimum number of changes to the number of events. Still check the `changes` table
  (`status`, `lead_time_days`, `n_points`) and `events_evaluated`.
- `direction` is the run's default; a per-feature `direction` inside `ewma=[...]` overrides it.
  When signals move in opposite directions before a failure, tune each feature with its own
  direction, then `detect(ewma=[{..., "direction": ...}, ...])`, then `generate_alerts`.
- Tuned scores are measured on the same events they were tuned on. Report the held-out
  figures next to them (`holdout_recall_pct`, `holdout_precision_pct`, `holdout_f1_pct`, from
  leave-one-event-out) and say how often the settings changed across folds
  (`holdout_parameter_changes`). Heed a `few_events` warning, and report how many alerts give
  2 days or less of warning.

## Reading the outputs

- `best_score` is a percentage (0-100) for recall/precision/F1, a count for change count. With
  several features it is the mean over features. With events, `tune` and `detect` also give
  `tp`, `fn`, `fp`, `recall_pct`, `precision_pct`, `f1_pct`, lead-time percentiles and a
  `performance_by_equipment` table (false alarms per equipment-month).
- Negative values in `trials.score` are trials outside the change- or alert-count limits: minus the number
  of changes outside them. Any trial inside the limits beats them.
- In `generate_alerts`, `tp` and `fn` count **events**, `fp` counts **alerts**; `tp + fp` is not
  the number of alerts. Lead times are days from alert start to event.
- With several features, `tune` and `detect` count `tp`, `fn` and `events_detectable` **per
  feature** (3 features and 23 events give 69). Report per-feature counts ("lock force warned
  before 23 of 23 faults"), never the pooled total as faults. `generate_alerts` counts each
  event once.
- Settings found by `tune` apply to all equipment.
- With few events (under five or so), metrics swing with a single event; say so and quote the
  counts, not just percentages.
- `silhouette_avg` near 1: changes fit their clusters well; near 0 or below: no clear shapes.

## Charts

Show `ewma_series` with the answer, for `tune` and `detect`: the sensor reading with its
smoothed trend, each upward change marked in green and each downward one in red (a line where
it starts, a band while it lasts), and the events as lines. Draw it per feature:
`aie_log.fleet_figure(result, "ewma_series", feature="<feature>")` for a fleet (one panel per
equipment, so no unit is left out), `aie_log.figure(result, "ewma_series",
equipment_id=..., feature=...)` for one unit. In the report use
`view(result, chart="ewma_series")`, or the overview, whose "Signal" part opens on it. For
`generate_alerts` show `alerts_timeline`; for `cluster_change_types`, `cluster_shapes`.

Add when they help: `confidence_series` (the score behind each change against the ±1 limits;
for the main-ideas and methods profiles), `alert_contributions` (which signal raised each
alert), `confusion` (alerts against events), and for a data-science profile `tuning_history`.
For `cluster_change_types`, `silhouette_by_k` shows how clearly the types separate. The changes
themselves are a table (`changes`), not a chart.

## What to tell the user

Use the answer format in `../../SKILL.md`, in the language of the user's profile.

- Headline: when and on which equipment the changes happened, and in which direction.
- The alert score has no unit. For plain language call it a warning score and give its alert
  level and how many days in a row it must hold ("alerts when the score stays at 5 or above for
  3 days").
- Say in one line that the settings were tuned automatically and for what ("tuned to catch
  failures with few false alarms", "tuned to about 10 changes per train to review"), or which
  settings the user fixed. Record the same in the reasons, so the report's "How it was
  analysed" says it.
- Bullets: how they relate to events (recall, precision, lead time, with counts); which feature
  drives alerts; a warning only if it changes the conclusion.
- Closing question, one recommendation: pattern search on a striking change, state mapping to
  see whether a change is a new operating state, or prognostics if a signal is drifting.
