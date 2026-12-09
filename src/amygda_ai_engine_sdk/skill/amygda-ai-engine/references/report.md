# The report

`aie-work/report.html` is the analysis as the user would send it to colleagues: a summary, one
section per question that still matters, each with the result boards and charts the app shows,
and the steps behind it. It is one file that opens offline in any browser, and it keeps working
after the session ends.

Keep it current: after every answer that changes what the user knows, update the sections it
touches and the summary, then write the file. It is not a log of the conversation. When a step
is redone, its section is replaced; when a question stops mattering, its section goes.

## The report never stands in for the answer

The chat answer must be complete on its own: the lead, the numbers, the charts and the next
question, as in `../SKILL.md`. Never answer "see the report". The report adds what chat cannot
hold: the app's interactive boards, the full tables and how it was analysed. Mention it in one
line the first time it is written and whenever a section is added or its conclusion changes,
as a link that opens the report at that section, so the reader does not scroll for it:

```python
print(aie_log.report_link("attention"))  # [Which doors need attention](file:///…/report-links/attention.html)
```

Paste the printed link as it is. `report_link()` alone opens the summary (once
`report_header` has set one); `"method"` opens "How it was analysed"; `text=` changes the words. Link the section the answer is about; when an
answer touched two sections, link both.

## Writing it

```python
aie_log.report_header(
    "Train doors: which need attention?",
    subtitle="Five doors, daily readings from 6 Jan 2025 to 1 Mar 2026, against 23 door faults.",
    summary=(
        "**Inspect EMU-403-D3A first.** Its close time has run above normal since 20 February.\n\n"
        "- Before every one of the 23 past faults, motor current and close time rose.\n"
        "- Alerts built on that pattern caught 21 of 23 faults, typically 8 days ahead.\n\n"
        "The data is complete and regular: one reading a day per door, no gaps."
    ),
)
aie_log.report_section(
    "attention", "Which doors need attention",
    "Doors ranked by today's alert score; an alert is raised when the score stays at or above "
    "4.5 for four days.\n\n| Rank | Door | Status |\n|---|---|---|\n| 1 | EMU-403-D3A | Inspect |",
    [aie_log.view(alerts, caption="Alert score over time for each door, faults marked")],
    based_on=[tune_rising, tune_falling],
)
aie_log.write_report(session)  # after every change; returns the path
```

- `report_header(title, subtitle=..., summary=...)`: pass only what changes. The summary is
  Markdown.
- `report_section(id, title, body, views, based_on=..., after=..., before=...)`: the same `id`
  replaces the section in place; `after=` / `before=` another section's id places it (and moves
  an existing one). `body` is Markdown with pipe tables. To change one part of a section, read
  it from `aie_log.report()["sections"]` and pass it back whole with the change.
- `view(result)` shows the result's overview, as on the app's first tab: headline, summary
  tiles, the module's boards and its main chart. `view(result, chart="<id>")` shows one chart
  (ids are in `result.charts`). `view(result, tab="<title>")` shows an explorer tab:
  "Each equipment" (`prognostics.rct`), "Full profile" (`explainability`), "Matches"
  (`pattern_search`). `caption=` says what to look for, in one line.
- `based_on`: steps the section rests on without showing them, such as the tuning behind an
  alert run or the labelling behind a trend ranking. They are listed under "How it was
  analysed".
- `report_remove(id)` drops a section.

"How it was analysed" is built from the run log: one row per step behind a section, with its
question, the settings that differ from the defaults (as titled in the app) and the reasons
recorded with `aie_log.record`. The reasons are what readers see, so write them for the
user's profile.

## What goes in it

**Summary.** It is rewritten every time, never appended to. The answer to the user's goal
comes first, in bold, with the key number. Then at most five bullets on the findings that
matter and one line on whether the data can be trusted. A reader who stops here has the
conclusion.

**Sections**, in this order: the answer (which units, how urgent), the evidence that supports
it, the context (usage, operating states), and the data. One section per question, titled as
the question's answer or topic, not the operation's name. Each body opens with what the
section shows in two or three sentences, and adds a table when units are compared (every
unit, not the top few).

**Views.** One or two per section. Use the overview for the step's main result; pick single
charts when the overview carries more than the section needs. The primary chart each workflow
page names is usually the right one.

**Caveats.** When evidence is thin (few events, short history, placeholder limits, small
states) or a warning changes a conclusion, add a "What to keep in mind" section at the end.
Mark anything computed outside ai-engine there and in its section.

**Language.** Write for the user's profile (`aie_log.profile()`), as in chat: plain words,
rounded numbers with units and dates for engineers and managers; terms and exact values for a
data-science profile. No internal ids (runs, sessions, datasets), no config field names in the
prose, no account of the conversation ("you asked", "next I ran").
