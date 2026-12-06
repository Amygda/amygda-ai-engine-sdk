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
2. **Choose configs deliberately.** Start from `suggest_config`, show `suggestion.explain()`,
   then change only what the user's goal needs and state a reason for every change. Validate
   before long runs. Never invent config fields: read `describe(module, operation)` first.
3. **Read before you interpret.** Look at `result.warnings` (and `diagnostics`) before you
   explain a result; repeat every warning that affects the conclusion.
4. **Record everything.** Log each run with `scripts/aie_log.py` (config, reasons, provenance,
   reproduce script; import it after `sys.path.insert(0, "<this skill's folder>/scripts")`).
   Cite the run id next to each number you report.
5. **Protect the user.** Never print, log or write the API key. Ending a session deletes its
   data, so ask first. End it with `session.delete()`: sessions in this skill are created with
   `keep=True`, and `close()` leaves a kept session (and its data) on the server until its TTL.
   Before deleting, write a standalone re-run script (see `references/method.md` §7):
   `result.reproduce()` scripts point at the session and stop working once it is deleted.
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
  needs, each setting with its range and default, and what the result holds. The same pages
  are online for the user at https://amygda.github.io/amygda-ai-engine-sdk/; point them there
  when they want to read about an analysis themselves.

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

If the question is vague ("look at this data"), start with data quality, then propose two or
three next steps from the table.

## The loop for every step

1. Re-attach to the session (`aie_log.attach(client)`), get the dataset by name.
2. `print(session.<module>.describe("<operation>"))` if you have not read it in this
   conversation.
3. `suggestion = session.<module>.suggest_config("<operation>", dataset, **decided)`;
   show `suggestion.explain()`.
4. Decide the config for the user's goal; write down each change and why.
5. For minute-scale operations: `session.<module>.validate(...)`, check `issues`.
6. Run, read `warnings`, `summary`, then the tables that answer the question.
7. `aie_log.record(result, question=..., reasons=..., suggestion=suggestion)`.
8. Explain in plain language with numbers and run ids, then offer 2-3 concrete next steps.

Do one analytical step per turn unless the user asked for a whole review; ask before choices
that change the meaning of the answer (which signal, which equipment, which limit, which
time window). Ask for real engineering limits (thresholds) rather than guessing them.

## Reporting and failures

- Final write-ups follow `references/write-up-template.md`.
- Errors, failed runs and what to do about them: `references/errors.md`.
