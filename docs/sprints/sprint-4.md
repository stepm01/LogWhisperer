# Sprint 4: plan and report

| | |
|---|---|
| **Sprint goal** | Ship the release by Sunday, November 29 with BGL logs working end to end (Story 8), and finish the Sprint 3 carry-over (Stories 5, 6 and 7). Story 10 is next. |
| **Scrum Master** | Stanley (@stanleys12) |
| **Product Owner** | Stepan (@stepm01) |
| **Stories** | Story 8: anomalies in a second log format (8 pts); Story 9: customize dashboard charts (5 pts); Story 10: use our fine-tuned model and compare it (8 pts); carry-over Stories 5, 6, 7 (15 pts) |
| **Dates** | November 19 – December 1, 2026 (first planned to end November 29) |
| **Planning sources** | [Sprint 4 kickoff guide](../sprint-4-kickoff.md), planning issue [#137](https://github.com/stepm01/LogWhisperer/issues/137), [Scrum notes](../sprint-4-scrum.md), [burnup](../sprint-4-burnup.csv) |

## Sprint plan

**Committed scope.** 22 issues at planning (November 19), then 23 when #161 was added.

- **Story 8, BGL:** download BGL and cut a demo sample (#139), a spike on grouping BGL lines (#140), BGL parser (#141), BGL event matching (#142), train and evaluate the detector on a BGL test split (#144), score BGL uploads (#145), make the log view work for BGL (#146).
- **Story 9, charts:** group by (#147), chart settings (#148), keep choices (#149). Unassigned at planning.
- **Story 10, our model:** training pairs (#150), LoRA fine-tune (#151), serve our model (#152), model toggle (#153), comparison (#154).
- **Carry-over:** timeline (#99, #100, #101), flagged count per bucket (#143), CI (#114), Compose settings (#115), accuracy page (#105), "Explain this block" (#109), a block's lines (#126).
- **Release:** demo script, release notes and the v1.0 tag (#155).

**Cut order:** Story 10 first, then Story 9 ([decisions §1](../decisions.md)).

**Capacity.** Assigned estimates totaled 71 hours, including 3 hours each for Scrum and Product Owner work. Capacity was about 60 hours: 10 days including Thanksgiving, at about 10 hours per person per week, minus a 15% reserve. The plan started slightly over capacity before Story 9 (9 h), which had no owner.

**Graded course tasks.** At least two per person: US-5-T-3/4/6, US-8-T-1 to T-6, US-9-T-2, US-10-T-1/2/4/5, US-6-T-6, US-7-T-3 and US-4-T-8. Task files are in [`docs/tasks/sprint-4/`](../tasks/sprint-4/).

| Issue | Item | Owner | Estimate | Status (checked Nov 29) |
|---|---|---|---|---|
| #99 | Task 5.3 – Timeline chart with anomaly markers | Austin | 5 h | Done 2026-11-21 |
| #100 | Task 5.4 – Drag on the timeline to filter the log list | Austin | 3 h | Done 2026-11-23 |
| #101 | Task 5.5 – Tests and a speed check for the timeline | Andre | 3 h | Done 2026-11-23 |
| #114 | Setup 9 – Run eval/ and scripts/ tests in CI | Gantamir | 1 h | Done 2026-11-23 |
| #115 | Setup 10 – Language model settings in .env.example and Docker Compose | Gantamir | 1 h | Done 2026-11-29 |
| #143 | Task 5.6 – Flagged count per histogram bucket | Gantamir | 3 h | Done 2026-11-21 |
| #139 | Setup 14 – Download BGL logs and cut a demo sample | Gantamir | 2 h | Done 2026-11-23 |
| #140 | Spike 5 – How to group BGL lines and match their events | Andre | — | Done 2026-11-21 |
| #141 | Task 8.1 – Parse BGL log lines into fields | Andre | 3 h | Done 2026-11-21 |
| #142 | Task 8.2 – Match BGL messages to event templates | Austin | 3 h | Done 2026-11-25 |
| #144 | Task 8.3 – Train and evaluate the detector on a BGL test split | Stepan | 4 h | Done 2026-11-29 |
| #145 | Task 8.4 – Score BGL uploads for anomalies in the backend | Gantamir | 3 h | Done 2026-11-29 |
| #146 | Task 8.5 – Make the log view work for BGL files | Stanley | 2 h | Done 2026-11-29 |
| #184 | Task 8.6 – Lookup rule v2 for BGL: ignore unseen events, cap counts | Stepan | 3 h | Done 2026-11-29 |
| #147 | Task 9.1 – Group the histogram by a chosen field | Gantamir | 3 h | Done 2026-11-30 (#195) |
| #148 | Task 9.2 – Chart settings: group by, line or bar, bucket size | Stepan | 4 h | Done 2026-11-30 (#186) |
| #149 | Task 9.3 – Keep chart choices while using the app | Austin | 2 h | Open |
| #150 | Task 10.1 – Training pairs: questions to verified OpenSearch queries | Stanley | 4 h | Done 2026-11-20 |
| #151 | Task 10.2 – Fine-tune a small open model with LoRA | Stepan | 5 h | Done 2026-11-30 |
| #152 | Task 10.3 – Answer questions with our model in the backend | Stepan (from Gantamir, Nov 29) | 4 h | Done 2026-11-30 |
| #153 | Task 10.4 – Model toggle in the question box | Austin | 2 h | Done 2026-11-29 |
| #154 | Task 10.5 – Compare our model with the API model on the evaluation set | Stanley | 2 h | Done 2026-11-29 |
| #161 | Task 4.8 – Answer from totals and aggregations with real supporting lines | Stepan | 3 h | Done 2026-11-21 |
| #105 | Task 6.4 – Accuracy page in the app | Stepan | 4 h | Closed, not planned |
| #170 | Task 6.6 – Accuracy page in the app (redo of Task 6.4) | Stepan | 4 h | Done 2026-11-28 |
| #109 | Task 7.3 – "Explain this block" in the Unusual blocks panel | Andre | 4 h | Done 2026-11-29 |
| #126 | Task 3.11 – Show only a block's lines in the log table | Andre | 3 h | Closed 2026-11-30, already done by #120 |
| #155 | Setup 15 – Release: demo script, release notes and v1.0 tag | Austin | 2 h | Open |

## Sprint report

**Status on November 29: goal met for BGL and the carry-over.** Stories 5–8 were accepted on November 29, checked on `main` at `d0e9cb7`. Story 10 was accepted on November 30 after #182 and #192 merged. Story 9 continues until the sprint ends on Tuesday, December 1; this report is updated then.

**Delivered.**

- **Story 5:** the timeline chart of lines per bucket with WARN and ERROR series and flagged-block markers, drag (or keyboard) to filter the log list to a range, and a speed check on the full sample.
- **Story 6:** the Accuracy page shows the latest report, 64/65 (98.5%) on the 65-question set (61/65 in the November 20 run), next to detector precision, recall and F1.
- **Story 7:** "Explain this block" shows a checked summary with clickable cited lines. The hand check of 10 flagged blocks is recorded in [results](../results.md) and #111.
- **Story 8:**
  - BGL uploads are detected and parsed and matched to 120 templates (B1–B120).
  - They're scored per node with `lookup-rule-bgl-v2`: on `bgl_demo.log`, 3,091 of 7,047 nodes are flagged.
  - The log screens show BGL's own levels and "Unusual nodes".
  - The detector was evaluated on the chronological `bgl_v1` test split. Rule v1 scored F1 0.107; v2 scores 0.678 (precision 0.829, recall 0.574).
- **Story 4 improvement (#161):** answers from totals and aggregations now cite real supporting lines, which raised v1 accuracy from 19/30 to 30/30.
- **Story 10 (accepted November 30):**
  - Verified question-to-query training pairs (#150).
  - A LoRA fine-tune of Qwen2.5-Coder-1.5B on a free GPU for $0, trained on 128 pairs, which scored 32/32 on its small validation set (#182).
  - A **Query model** selector in the question box (#187), and `/api/ask` answering with our model when it's chosen (#192).
  - The comparison on the 65 questions (#193, using the tool from #168): API 64/65, 4.9 s, $0.089 per 100; ours 33/65, 8.8 s, $0.028 per 100. The API model stays the default ([results](../results.md#our-model-vs-the-api-model)).

**Product Owner decisions (#137).**

| Date | Decision |
|---|---|
| Nov 19 | Added #161 (aggregation answers), scope 22 → 23 |
| Nov 21 | Story 6 target is 65 questions; Story 4 closed at 30/30; #112 (LSTM in backend) not planned |
| Nov 23 | Fine-tuning runs on free Kaggle/Colab GPUs; cap $0 for GPUs and $5 for API calls |
| Nov 25 | Added #184 (BGL lookup rule v2) after rule v1 drowned in false alarms (155,855 normal units flagged on test) |
| Nov 25 | Story 9 ships partially: line or bar and bucket size (#148 / #186); group by (#147) and saved choices (#149) go to the backlog |
| Nov 29 | Stories 5–8 accepted. Sprint 4 runs until Tuesday, December 1, so Stories 9 and 10 continue: #147 and #149 assigned again, and #152 reassigned to Stepan |
| Nov 30 | Story 10 accepted; the API model stays the default. #126 closed as already done by #120 |
| Dec 2 | Story 9 closed after #149 merged on December 1; v1.0 released from `2cbd96e` |

**Not finished.**

- **Story 9:** the backend grouping (#195, Gantamir) merged on November 30 and passed its system test. #186 (bucket size, lines or bars, and a flagged-block strip) merged on November 30 after Stanley's and Austin's reviews, and passed scenario 12 on `86f8e2a`. #149 (Austin) merged on December 1, and Story 9 was closed on December 2. The group-by picker on the chart is in the backlog.

**Review bottleneck.** On November 28, nine pull requests were waiting for review or merge. Most were reviewed and merged on November 29.

**Sprint review and retrospective.** To be held on release day, Tuesday, December 1; the agenda and the record are in [sprint-4-review-retro.md](../sprint-4-review-retro.md) (#194). This report doesn't record their outcome in advance.
