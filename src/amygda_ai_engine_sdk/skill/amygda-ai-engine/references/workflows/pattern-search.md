# Workflow: has this pattern happened before?

Module `pattern_search`, query by example. Given a time window on one equipment and the signals
that define the behaviour, it returns the most similar windows of the same length across the
fleet's history. Events are not used; nothing is "recommended", the result is a ranked list.

## Ask first (or take from a previous run)

- Which equipment and which window? Good sources: a change from `change_detection`
  (`changes.start_time`/`end_time`), an alert, a period the user remembers, a state episode.
- Which signals define the pattern? Use the ones the change or state was about; 1-3 is typical.
- Search the whole fleet, or only some equipment / a period (`equipment_ids`, `search_start`,
  `search_end`)?

## Steps

```python
suggestion = session.pattern_search.suggest_config(
    "search",
    dataset,
    query_equipment_id="pump_1",
    query_start="2025-01-20T00:00:00",
    query_end="2025-01-22T00:00:00",
    features=["vibration", "temperature"],
)
print(suggestion.explain())
found = session.pattern_search.search(dataset, suggestion, top_k=10)
for issue in found.warnings:
    print(issue)
print(
    found.summary["matches_found"], found.summary["method_used"], found.summary["best_correlation"]
)
matches = found.table("matches")  # best first: equipment_id, start_time, end_time, score_pct
found.table("match_feature_scores")  # which signal matches well, which not
aie_log.record(
    found,
    question="Has the pump_1 vibration episode of 20 Jan happened elsewhere?",
    suggestion=suggestion,
    reasons={"top_k": "user wants a longer shortlist"},
)
```

Two datasets (experimental): `session.pattern_search.search_joint(dataset,
inputs={"secondary": other}, features=[...], secondary_features=[...])` finds times where a
pattern in each dataset occurs together on the same equipment. Say it is experimental.

## Choosing the config

| Goal | Setting | Why |
|---|---|---|
| Same shape regardless of level | `normalise=True` (default) | compares shapes, not absolute values |
| Same level matters (e.g. a temperature limit) | `normalise=False` | absolute values compared |
| Comparable scores across runs | fix `similarity_method="euclidean"` or `"dtw"` | `auto` may choose differently by data length |
| Drop weak matches | `min_correlation` (default 0.5) | removes matches whose shape correlates less with the query; `score_pct` alone does not separate real matches from noise |
| Include earlier occurrences on the same asset | keep `exclude_query_window=True` | only the overlapping window itself is excluded |

Windows are compared by sample count, so data should be sampled at a similar rate everywhere;
if `sampling_interval_seconds` differs across equipment (check `dataset.stats()`), say that
matches on differently sampled assets are less reliable.

## Reading the outputs

- Scores are similarity measures, not probabilities, and are not comparable between Euclidean
  and DTW. Talk about rank and relative score.
- `best_equipment_id` / `best_start_time` locate the top match; `match_timeline` (chart) shows
  where matches cluster in time.
- Check what happened after each match (events, changes, states) before suggesting it is the
  same situation; that is a new question, answered by other modules.

## Charts

Show `match_overlay` (`aie_log.figure(result, "match_overlay")`): the query and its best matches
on one axis.

Add when they help: `after_match` (what happened after each match), `match_timeline` (when matches occur across the fleet) and `feature_contributions` (which signals make the match).

## What to tell the user

Use the answer format in `../../SKILL.md`, in the language of the user's profile.

- Headline: the best match (equipment and dates) and how close it is.
- Bullets: the next matches; which signals match best; caveats (sampling, method) only if they
  change the conclusion.
- Closing question, one recommendation: change detection around the matches, or a check of
  the events after each match.

## What happened next

Matches carry `correlation` and `percentile_vs_all_windows`; `after_series` and
`match_outcomes` show the `horizon` rows after each match (and the time to the next event or
state change when those exist). Report what followed past matches before calling a pattern a
precursor.
