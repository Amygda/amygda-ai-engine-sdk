# Workflow: what operating states exist, and what drives them?

Modules `state_mapping` (find states) then `explainability` (explain them). State mapping lays
a balanced sample of readings out on a 2-D (or 3-D) UMAP map and cuts it into states with
HDBSCAN; every other row then takes the state of its nearest sampled rows. Events are not used.

```
state_mapping.optimise --save state_labels--> explainability.cluster_overview
                       \                     -> explainability.feature_impact
                        -> state_mapping.recluster (coarser/finer states, same map)
```

## Ask first

- Which signals describe the operating state? Operating signals (load, speed, flow, pressure)
  give operating regimes; including degradation signals mixes "how it is run" with "how worn it
  is". Default is every non-constant numeric feature; redundant sensors (see
  `feature_intelligence.group_features`) add weight to one aspect, so consider one per group.
- Which equipment? All, or a subset to compare.

## Steps

```python
suggestion = session.state_mapping.suggest_config(
    "optimise", dataset, features=["flow", "pressure", "vibration"]
)
print(suggestion.explain())
check = session.state_mapping.validate("optimise", dataset, suggestion, max_rows=2000)
print(check.ok, [str(issue) for issue in check.issues])
run = session.state_mapping.optimise(dataset, suggestion, max_rows=2000, wait=False)
result = run.wait(progress=aie_log.progress("states"))
for issue in result.warnings:
    print(issue)
print(result.summary["n_clusters"], result.summary["noise_pct"], result.summary["score"])
result.table("clusters")  # one row per state, noise (-1) last
result.table("quality")  # score and its four components
labels = result.save_derived("state_labels")
aie_log.record(
    result,
    question="Which operating states does the fleet show?",
    suggestion=suggestion,
    reasons={"max_rows": "2000 rows cover every pump in every shift"},
)
aie_log.save_state(session, states=labels)
```

Explain the states (all run on the `state_labels` dataset):

```python
overview = session.explainability.cluster_overview(labels)
overview.table("cluster_feature_means")  # how each feature sits in each state vs the rest
impact = session.explainability.feature_impact(labels)
impact.table("importance")  # per state: features ranked by SHAP importance
impact.table("model_quality")  # can the features separate each state at all?
correlations = session.explainability.cluster_correlations(labels, clusters=[1, 2])
correlations.table("correlation_differences")  # relationships that hold in one state only
spread = session.explainability.distributions(labels, features=["flow", "pressure"])
spread.table("box_stats")
```

To change how finely the same map is split (no new embedding, fast):

```python
coarser = session.state_mapping.recluster(labels, min_cluster_size=25)
coarser.summary["n_clusters"]
# Or straight from a map run, without saving its labels first; let it pick the size:
best = session.state_mapping.recluster(result.derived_input("state_labels"), find_state_size=True)
```

## Choosing the config

| Goal | Setting | Why |
|---|---|---|
| Map quality on a large fleet | `max_rows` up (e.g. 2000-5000) | more rows represent rare states; runtime grows with its square |
| Fewer, broader states | `min_cluster_size` up | small groups merge or become noise |
| Fewer noise points | `min_samples` down | less density required |
| More thorough search | `n_trials` up (e.g. 50) | more UMAP settings tried |
| Reproduce a found map by hand | `embed_and_cluster` with the found `n_neighbors`, `min_dist`, `metric` | same settings + seed give the same map |
| Every equipment represented | `min_rows_per_equipment` | guaranteed rows per asset |

Validate first: state mapping runs take minutes, and `estimated_runtime` warns when they will be
long. A `score` (0-1) compares maps of the same data only.

## Reading the outputs

- `n_clusters` excludes noise (`-1`); `noise_pct` above roughly 20 % means many readings fit no
  state; try a smaller `min_cluster_size` or fewer features.
- `cluster_structure` is `distinct` (separated groups) or `continuous` (a gradient). For a
  continuous map, say that states are slices of a continuum rather than separate regimes.
- `feature_impact`: low `model_quality` accuracy for a state means its bars are unreliable;
  `small_cluster` warnings mark states with too few rows to trust.
- States are numbered, not named. Name them only from what the profile shows (for example
  "high flow, high pressure" = high load) and say that the naming is your interpretation.
- `states_over_time` (chart) shows when each asset was in which state; use it to answer "when".

## Charts

Show `state_map` (`aie_log.figure(result, "state_map")`); when the question is about when or
how long, show `states_over_time` as a fleet figure instead (`aie_log.fleet_figure(result,
"states_over_time")`). For explainability, show `feature_importance`.

Add when they help: `cluster_sizes` and `time_in_state` (how much time each state takes), `state_transitions` (how units move between states); for explainability `distributions` (how the top signals differ by state); for a data-science profile `quality`.

## What to tell the user

Use the answer format in `../../SKILL.md`, in the language of the user's profile.

- Headline: how many states, and what sets each apart (top features with direction).
- Bullets: how distinct and stable they are (score, noise share, stability when checked); when
  assets are in each state; a warning only if it changes the conclusion.
- Closing question, one recommendation: change detection on the signals of an unusual state,
  pattern search for an episode, or feature selection if redundant sensors drive the states.

## Every row, stability and trust

- `state_labels` covers every row (`in_sample` marks the fitted sample; `membership_probability`
  how firmly a row belongs). Read `state_timeline`, `state_dwell`, `state_transitions` and
  `time_in_state` to answer "how long and how often".
- Set `stability_runs` (e.g. 3) to check the states repeat with other seeds; report
  `stability_ari_mean` and heed a `states_unstable` warning.
- In explainability, trust a state's explanation only when its `holdout_balanced_accuracy` is
  at least `min_holdout_accuracy` (warning `explanation_unreliable`); `state_descriptions` gives a
  plain-language line per state. In `correlation_differences` use `q_value` / `significant`.
