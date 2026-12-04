# Results write-up template

Use this structure for any write-up longer than a chat answer (health reviews, handovers,
anything the user will share). Every number carries the run id it came from. Mark anything
computed outside ai-engine.

```markdown
# <Asset / fleet> - <question in the user's words>

<Date>. Data: <dataset name>, <rows> rows, <equipment count> equipment, <time range>
(fingerprint <first 12 chars of provenance.data_fingerprint>). ai-engine core <core_version>,
API <base URL host>.

## Answer

<2-5 sentences that answer the question directly, with the key numbers.>

## Findings

1. <Finding> - <number(s) with units> (run `<run_id>`, <module.operation>).
2. ...

| Equipment | Status | Key number | Evidence (run) |
|---|---|---|---|
| pump_2 | critical | 6.5 days to wear limit (4.1-9.0) | `run_...` rct.forecast_fleet |

## How it was analysed

| Step | Operation | Config choices (changed from suggestion) | Why | Run |
|---|---|---|---|---|
| 1 | data_understanding.quality_summary | defaults | first look | `run_...` |
| 2 | change_detection.tune | objective=f1 (suggested recall) | user wants few false alarms | `run_...` |

Seed: 42 unless stated. Reproduce any run with `python aie-work/reproduce/<run_id>.py`.

## Caveats

- <Every warning that affects a conclusion, in plain language.>
- <Thin evidence: few events, short history, placeholder thresholds, small states.>
- <Anything computed outside ai-engine, and how.>

## Next steps

- <2-3 concrete options, each naming the ai-engine operation that would answer it.>
```

The run log has everything the "How it was analysed" table needs:
`python SKILL_DIR/scripts/aie_log.py runs` lists runs, `... show <run_id>` prints one with its
config, `changed_from_suggestion` and reasons.

Short chat answers use the same rules in miniature: the answer, the numbers with run ids, the
caveats, and the next steps.
