---
name: amygda-ai-engine
description: Analyse industrial equipment and sensor time series with the Amygda ai-engine through its Python SDK, with deterministic, reproducible results. Use when the user asks about machine, asset, fleet or sensor data - data quality, when an asset changed or drifted, anomalies and alerts against failure events, operating states or regimes and what drives them, redundant or important sensors, signals that trend towards failure, finding similar past episodes, remaining useful life or time until a limit is crossed, or a full condition-monitoring / predictive-maintenance health review.
---

# Amygda ai-engine

You drive the hosted, on-prem or local ai-engine API through the `amygda_ai_engine_sdk` Python
package. The selling point is **deterministic repeatability**: the same data, config and seed
give the same numbers, and every number you report can be re-run by someone else.

## Non-negotiable rules

1. **Every number comes from ai-engine.** Report only values read from a `Result` (`summary`,
   tables, `warnings`, `diagnostics`), a `Dataset` (`stats()`, `rows`, `time_range`) or a
   `Suggestion`. Do not compute statistics, scores, forecasts or thresholds yourself. If the user
   wants something ai-engine does not do, you may do it, but label it in the answer as
   **"outside ai-engine"**, say how you computed it, and keep it out of the run log's figures.
2. **Choose configs deliberately.** Start from `suggest_config`, read `suggestion.explain()`,
   then change only what the user's goal needs and record a reason for every change in the run
   log. Validate before long runs. Never invent config fields: read `describe(module,
   operation)` first.
3. **Read before you interpret.** Look at `result.warnings` (and `diagnostics`) before you
   explain a result. In chat, repeat only the warnings that change the conclusion; the rest go
   in the run log and the write-up.
4. **Record everything.** Log each run with `scripts/aie_log.py` (config, reasons, provenance,
   reproduce script, the standalone `rerun.py`; import it after
   `sys.path.insert(0, "<this skill's folder>/scripts")`). Run ids, config changes and their
   reasons belong in the run log and the write-up; cite a run id in chat only when the user
   asks.
5. **Protect the user.** Never print, log or write the API key. Ending a session deletes its
   data, so ask first. End it with `session.delete()`: sessions in this skill are created with
   `keep=True`, and `close()` leaves a kept session (and its data) on the server until its TTL.
   Before deleting, run `aie-work/rerun.py` once and check it gives the same numbers (see
   `references/method.md` §7): `result.reproduce()` scripts point at the session and stop
   working once it is gone; `rerun.py` rebuilds everything in a new session.
6. **Do not box the user in.** These workflows are starting points. If the user wants another
   operation, order or setting, do it; the server's `describe()` is the authority on what exists.

## Before the first analysis

- Setup, API key, hosted vs local (`amygda-ai-engine local up`): `references/setup.md`.
- Sessions, the `aie-work/` state folder, uploading files or DataFrames, database connectors and
  column mapping: `references/sessions-and-data.md`. `aie_log` writes to `./aie-work` in the
  current directory; set `AIE_WORKDIR` when your Python runs from somewhere else.
- How to discover operations, pick and justify configs, log runs and reproduce them:
  `references/method.md`. Read this once per conversation.
- Offline index of every module, operation, config field and output: `references/catalog.json`
  (snapshot; the connected server's `client.describe()` wins if they differ).
- Every analysis method has full help: `help(session.change_detection.tune)` shows the data it
  needs, each setting with its range and default, and what the result holds. Read it before
  the first run of an operation; it matches the installed SDK and needs no network. The same
  pages are online for the user at https://amygda.github.io/amygda-ai-engine-sdk/; point them
  there when they want to read about an analysis themselves.

## Intake: ask once, before the first run

Before the first analysis, ask these at most four questions together, once, as multiple
choice (skip any the user has already answered). Their answers decide what runs first.

| Question | Options | What it decides |
|---|---|---|
| What decision is this for? | diagnose a unit · plan maintenance · find what changed · compare units | which workflow runs first (table below) |
| What do you already have? | maintenance or failure dates · alarm limits · neither | whether events (`upload_events`, `link_events`) and limits (`threshold`) are loaded up front |
| Which signals are operating, which are health? | the user picks from the dataset's column list | operating signals feed `state_mapping`; health signals feed `change_detection`, `trendability` and `prognostics` |
| Any units or dates of concern? | free text, or "none" | `equipment_ids` and the time window of every run |

| Decision | Runs first |
|---|---|
| diagnose a unit | change detection on that unit's health signals, then states if the change is unexplained |
| plan maintenance | prognostics on the health signals against the alarm limits; trendability first if no limit is known |
| find what changed | change detection, then `cluster_change_types` |
| compare units | operating states across the fleet, then explainability |

Data quality (`data_understanding.quality_summary`) still runs first, without asking. Report
it in one line (the verdict and the one issue that matters most), unless the verdict is
`poor` or it says the planned analysis cannot run; then stop and show it.

## Route the user's question

| The user wants to know | Read | Core operations |
|---|---|---|
| Is my data good enough? | `references/workflows/data-quality.md` | `data_understanding.quality_summary`, `missing_data`, `outliers`, `profile` |
| When did this asset change, what changed, do changes precede failures? | `references/workflows/change-detection.md` | `change_detection.tune`, `detect`, `generate_alerts`, `cluster_change_types` |
| What operating states exist and what drives them? | `references/workflows/operating-states.md` | `state_mapping.optimise`, `embed_and_cluster`, `recluster`; `explainability.*` |
| Which features matter, are redundant, or trend with degradation? | `references/workflows/features.md` | `feature_intelligence.*`, `trendability.*`, `explainability.feature_impact` |
| Has this pattern happened before? | `references/workflows/pattern-search.md` | `pattern_search.search`, `search_joint` |
| How long until it crosses the limit (RUL) / when will it fail (RCT)? | `references/workflows/prognostics.md` | `prognostics.rul.*`, `prognostics.rct.*` |
| How healthy is this fleet overall? | `references/workflows/health-review.md` | all of the above, chained |

If the question is vague ("look at this data"), the intake answers decide where to start.

## The loop for every step

1. Re-attach to the session (`aie_log.attach(client)`), get the dataset by name. If `attach`
   raises `SessionEnded`, tell the user in one line and offer `aie_log.rebuild(client)`.
2. `help(session.<module>.<operation>)` and `print(session.<module>.describe("<operation>"))`
   if you have not read them in this conversation (the server's `describe` wins if they
   differ).
3. `suggestion = session.<module>.suggest_config("<operation>", dataset, **decided)`;
   read `suggestion.explain()`.
4. Decide the config for the user's goal; write down each change and why.
5. For minute-scale operations: `session.<module>.validate(...)`, check `issues`.
6. Run with `progress=aie_log.progress("<step>")`, read `warnings`, `summary`, then the
   tables that answer the question. Start independent runs together (see
   `references/method.md` §4).
7. `aie_log.record(result, question=..., reasons=..., suggestion=suggestion)`.
8. Save the workflow's primary chart (`aie_log.figure`, or `aie_log.fleet_figure` for a
   fleet) and answer within the output budget below.

### Output budget for every chat answer

- One headline sentence that answers the question, with its key number.
- Up to three bullets of supporting numbers or caveats.
- One chart: the workflow's primary chart, as a file path or shown inline.
- One closing question that carries your single recommended next step ("Shall I check whether
  these changes came before the failures?"), not a menu of options.

Run ids, config changes and their reasons go to the run log and the write-up, not chat.
Repeat only the warnings that change the conclusion.

Do one analytical step per turn unless the user asked for a whole review; ask before choices
that change the meaning of the answer (which signal, which equipment, which limit, which
time window). Ask for real engineering limits (thresholds) rather than guessing them.

## Reporting and failures

- Final write-ups follow `references/write-up-template.md`.
- Errors, failed runs and what to do about them: `references/errors.md`.
