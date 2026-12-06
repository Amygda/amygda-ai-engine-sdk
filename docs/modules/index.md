# Modules

Each module groups related analyses. Reach them from a session, for example
`session.change_detection.tune(...)`.

| Module | Use it to | In Python |
|---|---|---|
| [Data Understanding](data_understanding.md) | check whether data is good enough to analyse | `session.data_understanding` |
| [Change Detection](change_detection.md) | find when equipment started behaving differently | `session.change_detection` |
| [Equipment State Mapping](state_mapping.md) | find the operating states in the data | `session.state_mapping` |
| [State Explainability](explainability.md) | see which sensors set each state apart | `session.explainability` |
| [Feature Intelligence](feature_intelligence.md) | find redundant sensors and pick a smaller set | `session.feature_intelligence` |
| [Feature Trendability](trendability.md) | find the sensors that trend before a failure | `session.trendability` |
| [Pattern Search](pattern_search.md) | find where a pattern happened before | `session.pattern_search` |
| [Prognostics (RUL)](prognostics_rul.md) | forecast the days until a sensor crosses its limit | `session.prognostics.rul` |
| [Prognostics (RCT)](prognostics_rct.md) | forecast the cycles and days until a wearing sensor reaches its limit | `session.prognostics.rct` |

Each page lists every analysis in the module with:

- the data it needs,
- every setting, its allowed values and its default,
- what the result holds: summary values, tables and charts.

Every setting is optional. To let the AI Engine pick settings for your data, see
[Let the AI Engine choose the settings](../guide/analyses.md#let-the-ai-engine-choose-the-settings).
