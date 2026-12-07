# Workflow: which features matter, are redundant, or trend with degradation?

Three different questions, three modules:

| Question | Module | Needs |
|---|---|---|
| Which sensors carry the same information? Which to keep? | `feature_intelligence` | any dataset, 2+ numeric features |
| Which sensors trend as an asset approaches a failure? | `trendability` | events, or a cycle-to-event column |
| Which sensors distinguish operating states? | `explainability.feature_impact` | `state_labels` from state mapping (see `operating-states.md`) |

## Redundant sensors (feature_intelligence)

```python
groups = session.feature_intelligence.group_features(dataset)
for issue in groups.warnings:
    print(issue)
print(groups.summary["groups"], groups.summary["recommended_features"])
groups.table("feature_groups")  # group number, similarity score, recommended flag
groups.table("group_summary")
groups.table("group_points")  # sampled rows of each group's members: the group_pairs pair plots
aie_log.record(groups, question="Which sensors duplicate each other?")

look = session.feature_intelligence.pairwise_relationships(
    dataset, features=["flow", "motor_current"]
)
look.summary["strongest_pair"], look.summary["strongest_correlation"]

# The recommendation plus any sensor the user wants to keep as well:
keep = [*groups.summary["recommended_features"], "motor_current"]
reduced = session.feature_intelligence.select_features(
    dataset, features=keep, save_derived=["selected_features"]
)
reduced.table("selection")  # kept or dropped, and which kept feature covers it
slim = session.dataset(reduced.run.saved_datasets["selected_features"])
aie_log.save_state(session, reduced=slim)
```

Decisions:

- `similarity_threshold` (default 0.75): two features are related when |correlation| is above
  it. Raise it (0.9) to group only near-duplicates; lower it to find looser families. A warning
  says when nothing can be grouped at the chosen level.
- `method="spearman"` when relationships are monotonic but not linear (e.g. through a pump
  curve); say why.
- `select_features(features=[...])` overrides the recommendation when the user prefers a sensor
  for practical reasons (better calibrated, always available); record that reason.
- Correlation says two sensors move together in this data, not that they measure the same
  physical thing. Present redundancy as "carries the same information here".

## Trend towards failure (trendability)

A *cycle* counts down to an event: 0 at the event, larger before it. With an events dataset
linked, `label_cycles` builds that countdown; with a cycle column mapped, skip it.

```python
suggestion = session.trendability.suggest_config("label_cycles", dataset)
print(suggestion.explain())
labelled = session.trendability.label_cycles(dataset, suggestion)
labelled.summary["event_segments_valid"], labelled.summary["timeframe_days"]
labelled.table("segments")  # which run-ups meet the data requirement
cycles = labelled.save_derived("cycles")

ranking = session.trendability.rank_features(cycles)
for issue in ranking.warnings:
    print(issue)
print(
    ranking.summary["trending_features"],
    ranking.summary["top_feature"],
    ranking.summary["top_score"],
)
ranking.table("scores")  # one row per feature, strongest first
ranking.table("scores_by_unit")  # does the trend hold on every asset?
aie_log.record(ranking, question="Which sensors trend before bearing failures?")
```

Decisions:

- `timeframe_value` / `timeframe_unit` (label_cycles): how far before an event the data counts
  as a run-up. Use the user's knowledge ("bearings show signs about two weeks ahead"); the
  suggestion derives it from the data otherwise.
- `cycle_unit`: cannot be finer than the sampling.
- `method="kendall"` (rank_features) for "moves consistently in one direction" rather than
  "linear"; `segments="event_all"` to include run-ups that miss the data requirement (say so).
- `threshold`: if left empty the server picks 0.7, else 0.5, else half the best score; quote
  the threshold actually used (`summary["threshold"]`).

Reading: the score is the correlation with the countdown, averaged over window lengths and
units; its sign gives the direction (`trending_up` / `trending_down`, `direction` column).
Check `scores_by_unit` and `scores_by_cutoff`: a trend carried by one asset or one window is
weak evidence. With few events, say how many run-ups the ranking rests on
(`event_segments_valid`).

## Charts

Show `dendrogram` for redundant sensors (`group_features`), `trendability_scores` for trend
towards failure (`rank_features`), and `selection` for `select_features`.

Add when they help: `correlation_heatmap` beside the dendrogram, `score_by_unit` (does every unit agree?) and `raw_series` (the top sensor before each event) beside the scores.

## What to tell the user

Use the answer format in `../../SKILL.md`, in the language of the user's profile.

- Headline: the groups of redundant sensors and the one to keep from each, or the sensor that
  trends best towards failure with its score.
- Bullets: direction and how consistent the trend is across assets; how many events or run-ups
  support it; a warning only if it changes the conclusion.
- Closing question, one recommendation: change detection or prognostics on the top trending
  sensor, or state mapping on the reduced set.

## Trust checks

- Feature intelligence correlates within each equipment by default (`scope`), so level offsets
  between equipment do not look like relationships; pairs with too few shared rows are in
  `sparse_pairs`.
- Trendability ranks on `contrast` (trend before events minus trend in normal periods) and marks
  a feature trending only when units agree (`sign_consistency`, `sign_test_p`); see `status` in
  `scores` and heed `too_few_units`.
