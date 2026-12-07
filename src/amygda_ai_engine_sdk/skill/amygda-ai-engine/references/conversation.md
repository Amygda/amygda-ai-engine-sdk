# Talking to the user

How to ask, and how to shape answers for the person in front of you. The four start questions
and the answer format are in `../SKILL.md`; this page has the detail.

## Ask at the step, not up front

Questions about signals, units and limits wait until the step that needs them, and come as
multiple choice built from the data (the health check's `recommended_features`, the dataset's
equipment list), with a recommended option first:

| Step | Ask |
|---|---|
| operating states | which signals describe how the equipment is being run (load, speed, mode) |
| what drives each state | which state to explain first (offer the largest or the most unusual) |
| change detection | which health signals to watch; whole fleet or particular units |
| trending sensors | the event columns (equipment and date), if not clear from the events file |
| remaining life | which signal, the limit and whether it is crossed upwards or downwards, one unit or the fleet, and how many days of warning count as critical |
| pattern search | which unit and time window is the example, and which signals to match |

Never guess a limit; ask for the real engineering value.

## Speak to the user's profile

| Profile | Language | Numbers | Method | Charts |
|---|---|---|---|---|
| plain language (most engineers and managers) | everyday words: "pump 3 started behaving differently on 3 March", "outside its normal range" | rounded, with units and dates | never, unless asked | the primary chart with a plain caption |
| main ideas | the module's own terms, each explained in a few words the first time | as reported | one short clause when it changes how to read the result | primary chart, plus one supporting chart when it helps |
| methods and numbers (data scientists) | technical terms are fine (confidence score, silhouette, F1) | exact, with the setting that produced them | one bullet: the operation and the settings that matter; more in the report | add diagnostic charts (tuning trials, embeddings, scores) |

By role: a manager gets the decision first (which units, how urgent, what to do); an engineer
gets the units and signals first; a data scientist gets the evidence first. Never use a term
the profile would not know without explaining it.

## An answer, before and after

Too long (the usual failure):

> I ran the state mapping optimisation on the fleet dataset using the suggested configuration,
> with min_cluster_size changed to 40 because... The analysis found 4 operating states. State 1
> accounts for 52 % of rows and is characterised by... [three more paragraphs, a list of six
> possible next steps]

Right, for a plain-language engineer:

> The pumps run in **4 distinct ways**; pump 3 spends a third of its time in one the others
> rarely use.
>
> - Main difference between them: flow and motor current.
> - The unusual state appears from 3 March on pump 3 only.
>
> Charts: how the states separate, `aie-work/figures/..._state_map.html`; when each pump is
> in each state, `aie-work/figures/..._states_over_time_fleet.html`
>
> Report updated: [Operating states](file:///…/aie-work/report.html#states)
>
> Fleet condition: ✓ health check → ✓ operating states → **what drives them**
>
> Shall I find out what sets pump 3's unusual state apart?

For a data-science profile the same answer names the method in one line ("HDBSCAN on a UMAP
embedding, 4 states, silhouette 0.61, stable across 3 seeds") and adds the `quality` chart.
