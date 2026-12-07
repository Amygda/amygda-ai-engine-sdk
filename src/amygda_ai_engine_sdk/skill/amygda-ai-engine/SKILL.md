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
   in the run log and the report.
4. **Record everything.** Log each run with `scripts/aie_log.py` (config, reasons, provenance,
   reproduce script, the standalone `rerun.py`; import it after
   `sys.path.insert(0, "<this skill's folder>/scripts")`). Run ids, config changes and their
   reasons belong in the run log; cite a run id in chat only when the user asks.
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

## Start: who the user is and what they want

Before the first analysis, ask these four questions together, once, as multiple choice (skip
any the user has already answered; "other" is always allowed). Save the answers with
`aie_log.set_profile(role=..., statistics=..., goal=..., extras=...)`; later steps and new
sessions read them back with `aie_log.profile()`.

1. **Your role?** maintenance or reliability engineer · operations or asset manager · data
   scientist or analyst
2. **How much statistics do you want to see?** plain language, no jargon · the main ideas ·
   the methods and the numbers behind them
3. **What do you want to achieve?** one of the goals below
4. **Besides sensor readings, do you have?** failure or maintenance dates · alarm limits · both · neither

| # | Goal | Steps, in order | Needs | Read |
|---|---|---|---|---|
| 1 | Understand the fleet's current condition | health check → operating states → what drives each state | sensor data | `references/workflows/operating-states.md` |
| 2 | Find when and how equipment changed | health check → changes per unit → types of change | sensor data; failure dates make it stronger | `references/workflows/change-detection.md` |
| 3 | Alerts that catch failures early | health check → change detection tuned on past failures → alerts | failure dates | `references/workflows/change-detection.md` |
| 4 | Choose which sensors to monitor | health check → redundant sensors → sensors that trend before failures | failure dates for the last step | `references/workflows/features.md` |
| 5 | Estimate remaining life | health check → trending sensors → time to the limit per unit | a limit, or failure dates | `references/workflows/features.md`, `references/workflows/prognostics.md` |
| 6 | Find past episodes like a recent one | health check → pattern search | a unit and a time window | `references/workflows/pattern-search.md` |
| 7 | Full health review of the fleet | all of the above, chained | sensor data; dates and limits if available | `references/workflows/health-review.md` |
| 8 | Just check the data | health check → gaps, outliers or a profile as needed | sensor data | `references/workflows/data-quality.md` |

Follow the goal's steps in order, one step per answer, unless the user asked for the chain. A goal whose need is missing gets one line saying
what it needs and the nearest goal that works without it. A direct question ("when did pump 3
change?") maps to the goal that answers it; start there after the health check.

### Ask at the step, not up front

Questions about signals, units, limits and time windows wait until the step that needs them,
as multiple choice built from the data, recommended option first. Which questions belong to
which step, and how to word answers for each profile: `references/conversation.md`. Never
guess a limit; ask for the real engineering value.

### Health check on new data

Every new dataset gets `data_understanding.quality_summary` without asking, right after the start
questions. Show `aie_log.quality_card(result, modules=[...])` as it is, with the goal's modules
only, then one sentence on what it means for the goal. If the verdict is `poor`, or the goal's
next step is "Not yet" in the card, stop there and ask how to proceed.

### Speak to the user's profile

Plain language by default for engineers and managers: everyday words, rounded numbers with
units and dates, no method unless asked. "Main ideas": the module's terms, each explained in a
few words. "Methods and numbers": technical terms, exact values, one line of method, diagnostic
charts. A manager gets the decision first; an engineer the units and signals; a data scientist
the evidence. Details and an example answer: `references/conversation.md`.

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
8. Save the charts that show the answer (`aie_log.figure`, or `aie_log.fleet_figure` for a
   fleet), update the report (`references/report.md`), then answer in the format below.

### Answer format: short enough to take in at a glance

- **Lead** with one sentence of at most 25 words that answers the question, with its key
  number. No preamble ("Great", "I ran..."), no restating the question.
- **At most three bullets**, each under 15 words. When comparing units, a table of at most six
  rows beats bullets; the full list goes in the report.
- **Charts**: as many as the answer needs, primary chart first (each workflow page names it).
  One line each: a caption that says what to look for, and the path.
- **Report**: one line with its path when a section was added or a conclusion changed. The
  answer stands without it; the report adds the boards and detail, never the answer.
- **Progress** through the goal on one line, for example
  `Fleet condition: ✓ health check → **operating states** → what drives them`.
- **Close** with one question carrying your recommended next step, normally the goal's next
  ("Shall I find what drives each state?"), not a menu; if that step needs a choice (signals, a
  limit), ask it here, recommended option first. After the goal's last step, offer a pipeline.

Leave out of chat: run ids, configs and their reasons, method narration beyond the profile's
level, warnings that do not change the conclusion, and lists of everything you could do next.
These go in the run log and the report. The limits hold for every profile: a technical profile
changes the words, not the length (the method is one of the three bullets). No paragraphs
between the parts; apart from tables, charts and the health card, stay under 100 words.

## Reporting and failures

- The report (`aie-work/report.html`): `references/report.md`; the pipeline: `references/pipeline.md`.
- Errors, failed runs and what to do about them: `references/errors.md`.
