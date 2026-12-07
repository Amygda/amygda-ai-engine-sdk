# Workflow: how long until it crosses the limit? When will it fail?

Two modules, two models. Pick by the shape of the signal:

| | `prognostics.rul` (remaining useful life) | `prognostics.rct` (remaining cycle time) |
|---|---|---|
| Model | trend forecast (Prophet, no seasonality) per equipment over the last `data_window_days` | power-law degradation curve `start + a*t^b` over the current cycle, with 1000 Monte Carlo paths |
| Suits | a signal drifting towards a limit | a wear signal that rises (or falls) along a curve and is reset by maintenance |
| Answers | days until the forecast crosses the threshold (+ conservative/liberal from the 80 % interval) | readings and days until the threshold (median, 10th and 90th percentile) |
| Status | `critical` / `stale` / `warning` / `watch` / `ok` / `unknown` (both modules) | same |

Both: one numeric feature, data sampled at least daily and spanning at least two days,
sub-hourly data averaged to hourly, events unused. `forecast_single` studies one equipment
(with full forecast tables and charts); `forecast_fleet` ranks every equipment with the same
settings.

## Ask first: the threshold

The threshold must be the **real engineering limit** of the signal (alarm level, wear limit,
spec). Left empty, the server uses the highest (upper) or lowest (lower) value seen so far as a
placeholder; a forecast to the current maximum is not a remaining life. Ask the user; if they
cannot give one, say clearly that results are relative to a placeholder. Also ask
`threshold_type` (`"upper"` if the limit is reached by rising) and, for RCT, the warning period
that counts as critical (`critical_days`, default 20).

## Steps: RUL

```python
suggestion = session.prognostics.rul.suggest_config(
    "forecast_fleet", dataset, feature="bearing_wear", threshold=5.0, threshold_type="upper"
)
print(suggestion.explain())
fleet = session.prognostics.rul.forecast_fleet(dataset, suggestion)
for issue in fleet.warnings:
    print(issue)
print(
    fleet.summary["critical_count"], fleet.summary["warning_count"], fleet.summary["min_rul_days"]
)
ranking = fleet.table("rul")  # one row per equipment, shortest remaining life first
aie_log.record(
    fleet,
    question="Which pumps reach the wear limit first?",
    suggestion=suggestion,
    reasons={"threshold": "wear limit 5.0 given by the maintenance team"},
)

one = session.prognostics.rul.forecast_single(
    dataset, feature="bearing_wear", threshold=5.0, equipment_id="pump_3"
)
one.summary["rul_days"], one.summary["rul_to_threshold_days"], one.summary["fit_status"]
one.table("forecast")  # fitted model and forecast with its interval
```

`forecast_single` takes `equipment_id`, `forecast_fleet` takes `equipment_ids`; a suggestion
for one operation is not a valid config for the other, so pass the fields you need.

## Steps: RCT

```python
suggestion = session.prognostics.rct.suggest_config(
    "forecast_fleet", dataset, feature="bearing_wear", threshold=5.0, threshold_type="upper"
)
print(suggestion.explain())
fleet = session.prognostics.rct.forecast_fleet(dataset, suggestion, critical_days=14)
print(fleet.summary["critical_count"], fleet.summary["min_remaining_days"])
ranking = fleet.table("rct")  # remaining_cycles / remaining_days with lower and upper bounds
aie_log.record(
    fleet,
    question="How many days of bearing life remain per pump?",
    suggestion=suggestion,
    reasons={"critical_days": "parts lead time is 14 days"},
)

one = session.prognostics.rct.forecast_single(
    dataset, feature="bearing_wear", threshold=5.0, equipment_id="pump_2"
)
(
    one.summary["remaining_days"],
    one.summary["remaining_days_lower"],
    one.summary["remaining_days_upper"],
)
one.summary["cycle_start"], one.summary["cycle_start_detected"]
```

## Choosing the config

RUL:
- `data_window_days` (default 30): how much recent history the trend follows. Shorter follows
  the latest behaviour (after a repair), longer is steadier. "Too few readings" means widen it.
- `future_days` (default 14): the period the status refers to (`warning` = crossing inside it).
  Set it to the user's planning horizon.
- `apply_smoothing` + `smoothing_window` for noisy signals; record it.
- Uncertainty: both modules give the likely (P50), earliest (P10) and latest (P90) days to the
  threshold from simulated paths, plus `crossing_probability`. Quote the range and the
  probability, not just the central value; an empty percentile means beyond the look-ahead.
- `stale_after_days` (default 7): equipment without a reading for longer is `stale`, and its
  remaining life is counted from the fleet's latest reading (`remaining_days_from_as_of`).

RCT:
- `cycle_start` (single) / `cycle_starts` (fleet, equipment id to ISO timestamp): where the
  current degradation cycle began. It is detected as the last reset towards the baseline; if
  the user knows the maintenance date, set it and say why.
- `forecast_horizon_days` (default 90): `within_horizon` says whether the median crossing lies
  inside it; set it to the planning horizon.
- `critical_days`: the warning period that marks equipment as critical.
- `n_simulations`: more paths give steadier percentiles (slower); the seed keeps them
  repeatable.

## Reading the outputs

- RUL `rul_days` is empty when the forecast does not cross inside `future_days`;
  `rul_to_threshold_days` then looks further (horizon doubled until a crossing, unreliability
  or `max_forecast_days`). Quote conservative and liberal values as the range.
- `watch` means the likely crossing is beyond the period but the earliest bound falls inside it:
  report it as "watch: earliest crossing in N days", not as ok. Fleet tables are ranked by the
  earliest bound.
- Backtests (`backtest` tables; RUL `backtest_holdout_days`, RCT `include_backtest`) compare past
  forecasts with what happened: quote `backtest_coverage` and `backtest_mae_days` when the user
  will act on a date. RCT forecasts made early in a cycle overshoot; say so.
- The trend window (`data_window_days`) moves the answer. When the user will act on a date, run
  a second window (e.g. 30 and 60 days) and report both.
- RCT `remaining_cycles` counts readings from 0 (0 = the next reading crosses);
  `remaining_days` converts with the median sampling interval. Quote the 10-90 % range.
  `no_crossing` means fewer than 10 paths reach the threshold within the look-ahead.
- Equipment with insufficient data, flat signals or failed fits stay in the fleet table with
  `fit_status` and a message; list them separately rather than dropping them.
- RCT's known limitations (stated by the server): the curve is pinned to the first value of
  the cycle, only shifted down to the last reading, and percentiles are over crossing paths
  only. Mention them when the user will act on the number.
- Never extrapolate further yourself or average RUL and RCT into one number; if they disagree,
  report both with their assumptions.

## Charts

Show `forecast` for `rul.forecast_single`, `rul_by_equipment` for `rul.forecast_fleet`,
`history_forecast` for `rct.forecast_single` and `remaining_by_equipment` for
`rct.forecast_fleet`.

Add when they help: `history_forecast` for the most urgent unit beside a fleet chart, and `rct_timeline` (how the estimate moved as data arrived) to show how settled it is.

## What to tell the user

Use the answer format in `../../SKILL.md`, in the language of the user's profile.

- Headline: the equipment closest to its limit and its remaining time with its range, against
  the threshold the user gave.
- Bullets: the next most urgent equipment; equipment without an estimate and why; a warning
  only if it changes the conclusion.
- Closing question, one recommendation: `forecast_single` for the most critical asset, change
  detection to date the onset of degradation, or trendability to confirm the signal.
