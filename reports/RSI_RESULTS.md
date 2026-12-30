# Can a second visual judgment identify errors at fixed coverage?

**Three role-specific revisions per model did not yield a reliable reduction in error.** Both candidates failed the validation criteria and the harness kept the original two-stage prompts. At 75% coverage the unpromoted candidates made 26 errors among 54 retained views each. That is 1.5 fewer expected errors for Astra and one fewer for Sol. Both paired intervals include zero. The guarded system itself had exactly zero change because it rolled back.

[Protocol and method names](../RSI.md) · [Risk table](paired_risk.csv) · [Paired differences](paired_deltas.csv) · [Editing and validation trace](paired_trajectory.json) · [Earlier benchmark](RESULTS.md)

![Risk by reader and coverage](paired_risk.svg)

## What changes when the selector is independent?

V chooses a slice and reports a support strength. G makes a separate judgment on the reversed panels, with no access to V's answer or strength. Agreement gives a positive score and disagreement a negative score. Stronger agreement receives a higher rank. G can cause abstention but cannot replace V's proposed slice. The scores are ordinal. The two calls use the same underlying reader and image content.

We reused the [WMH training sample](../DATA.md) from experiment 03. Each of 36 evaluation participants contributed the two English display orders of one pair. Previous aggregate outcomes on these people were known. This is an exploratory retrospective comparison. Only the 12 development participants contributed feedback to the editors. Another 12 participants served as a single validation gate.

### Why the system rolled back

The two readers each edited their own vision prompt, vision skill, check prompt and check skill in three successive rounds. Fixed positions and double errors are distinct. If both orders are wrong the reader selected the same wrong slice twice. The table reports direction changes from the preceding round and expected errors among 18 retained views.

| Model | Round | Correct /24 | Wrong pairs | Fixed | Regressed | Errors kept /18 | Correct deferred |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Astra | 0 | 17 | 2 | — | — | 5.5 | 4.5 |
| Astra | 1 | 16 | 3 | 2 | 3 | 6 | 4 |
| Astra | 2 | 14 | 4 | 1 | 3 | 5 | 1 |
| Astra | 3 | 14 | 4 | 3 | 3 | 6 | 2 |
| Sol | 0 | 14 | 4 | — | — | 6 | 2 |
| Sol | 1 | 16 | 2 | 3 | 1 | 6 | 4 |
| Sol | 2 | 15 | 3 | 2 | 3 | 5 | 2 |
| Sol | 3 | 17 | 2 | 5 | 3 | 4 | 3 |

Astra selected V1 with G2. Its vision role checks whether scattered foci outweigh a conspicuous patch. The check trims uncertain margins on the apparent winner while including plausible extensions in the competing panel. Sol selected V3 with G3. It compares regional footprints and asks the checker to examine uncertain signal along ventricular and sulcal boundaries. Each candidate was fixed before validation.

| Reader | Version | Correct directions /24 | Expected errors /18 | Decision |
|---|---|---:|---:|---|
| Astra | Initial | 14 | 9 | Retained |
| Astra | V1 + G2 | 10 | 10.4 | Rejected |
| Sol | Initial | 20 | 3 | Retained |
| Sol | V3 + G3 | 17 | 4 | Rejected |

Promotion required at least one fewer expected error at the matched quota, at most one net correct direction lost at full coverage, and valid outputs. Both candidates lost ground on both performance checks. Neither validation result was used to request further edits. The validation sample was small. Larger area was on the higher anatomical slice for 10/12 development participants, 2/12 validation participants and 18/36 evaluation participants. Swapping screen positions cannot balance this difference.

## Comparison at 75% coverage

Every feasible comparison keeps 54 of the same 72 view IDs per reader. Methods can retain different items. Risk is the number of erroneous retained directions divided by 54. The table averages over random choices within the boundary tie. For example, Astra's seed keeps five out of eight tied views. Its expected count is 27.5 and the fixed hash-based example has 27 errors. No method can fill an original abstention. Astra's old cue returned only 48 directions, so it cannot reach this coverage.

| Method | Astra errors | Astra risk | Sol errors | Sol risk |
| --- | ---: | ---: | ---: | ---: |
| `guarded` | 27.5 | 50.9% | 27 | 50.0% |
| `seed` | 27.5 | 50.9% | 27 | 50.0% |
| `challenger` | 26 | 48.1% | 26 | 48.1% |
| `vision_only_edit` | 28 | 51.9% | 27 | 50.0% |
| `check_only_edit` | 26.25 | 48.6% | 25 | 46.3% |
| `self` | 26.67 | 49.4% | 25.5 | 47.2% |
| `agreement` | 27.93 | 51.7% | 26.07 | 48.3% |
| `swap` | 27 | 50.0% | 26.07 | 48.3% |
| `random` | 27 | 50.0% | 26.25 | 48.6% |
| `challenger_self` | 23 | 42.6% | 29.4 | 54.4% |
| `challenger_agreement` | 25.53 | 47.3% | 26 | 48.1% |
| `challenger_swap` | 26.13 | 48.4% | 28 | 51.9% |
| `challenger_random` | 26.25 | 48.6% | 27.75 | 51.4% |
| `old_baseline` | 24 | 44.4% | 23.25 | 43.1% |
| `old_cue` | — | — | 27.38 | 50.7% |
| `old_direct2` | 25.79 | 47.8% | 23.25 | 43.1% |
| `old_safe2` | 27.38 | 50.7% | 22.5 | 41.7% |
| `old_swap` | 23.14 | 42.9% | 22.65 | 41.9% |
| `old_votes` | 22 | 40.7% | 25.45 | 47.1% |
| `old_baseline_checked` | 26.25 | 48.6% | 24 | 44.4% |
| `old_direct2_checked` | 27.62 | 51.2% | 23 | 42.6% |
| `old_safe2_checked` | 27.67 | 51.2% | 23 | 42.6% |

The 22 rows per reader are operating rules and controls derived from shared predictions. They have different inference costs. The full [method dictionary](../RSI.md#reading-the-results) describes their inputs. In particular, the old one-shot arms have no confidence score. Their directional answers are thinned uniformly, which keeps their expected conditional risk constant wherever the quota is feasible. The earlier and current reader prompts and output requirements differ.

### What accounted for the changes?

| Reader | Policy | Correct | Wrong | Both wrong | G agrees on errors | Wrong deferred | Correct deferred | Wrong kept |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Astra | seed | 36 | 36 | 15 | 30/36 | 8.5 | 9.5 | 27.5 |
| Astra | challenger | 37 | 35 | 15 | 26/35 | 9 | 9 | 26 |
| Sol | seed | 37 | 35 | 14 | 28/35 | 8 | 10 | 27 |
| Sol | challenger | 35 | 37 | 14 | 26/37 | 11 | 7 | 26 |

* **The checker often shared the first reader's error.** G0 agreed with wrong directions in 30/36 cases for Astra and 28/35 for Sol. For correct directions it agreed in 28/36 and 30/37 respectively. Agreement barely discriminated between the two groups.
* **Changing only G** lowered risk by 2.3 percentage points for Astra and 3.7 for Sol while keeping the original V responses fixed. Both intervals include zero. Editing only V did not lower either reader's risk at this quota.
* **The two candidates improved in different ways.** Astra gained one net correct direction. Sol lost two but deferred 11 wrong responses compared with 8 for the initial version. Sol therefore made one fewer error among its 54 retained decisions. At 50% coverage the Sol candidate instead retained a higher error fraction than the seed.
* **Archived controls remain competitive.** The lowest observed 75% risk for Astra was 40.7% with the archived four-view support ranking. For Sol it was 41.7% with uniformly thinned prior SafeSkill 2 responses. These are descriptive minima across many comparisons. Adding the guarded checker to those older SafeSkill responses did not reduce risk for either reader.

### Uncertainty and coverage sensitivity

Differences are method minus reference in percentage points. Negative favors the first method. Each of 10,000 bootstrap samples draws 36 participants with replacement, keeps both views together and repeats ranking with fractional ties. The intervals condition on the observed prompts and responses. They do not incorporate search uncertainty, future reader variability or multiple-comparison adjustment. The exact zero for guarded versus seed follows from the validation rule.

| Method minus reference (pp) | Astra, 95% interval | Sol, 95% interval |
| --- | ---: | ---: |
| `guarded` − `seed` | +0.0 [0.0, 0.0] | +0.0 [0.0, 0.0] |
| `challenger` − `seed` | -2.8 [-12.7, 6.5] | -1.9 [-12.0, 11.1] |
| `vision_only_edit` − `seed` | +0.9 [-6.0, 5.4] | +0.0 [-7.4, 9.3] |
| `check_only_edit` − `seed` | -2.3 [-9.4, 5.6] | -3.7 [-11.1, 7.4] |
| `guarded` − `self` | +1.5 [-6.5, 9.3] | +2.8 [-6.0, 9.3] |
| `guarded` − `random` | +0.9 [-5.1, 6.9] | +1.4 [-6.9, 6.9] |
| `guarded` − `agreement` | -0.8 [-4.2, 2.7] | +1.7 [-3.5, 4.5] |
| `guarded` − `swap` | +0.9 [-4.8, 6.6] | +1.7 [-7.0, 7.4] |
| `guarded` − `old_baseline` | +6.5 [-1.7, 15.3] | +6.9 [-6.6, 18.1] |
| `guarded` − `old_direct2` | +3.2 [-6.1, 13.0] | +6.9 [-7.4, 19.9] |
| `guarded` − `old_safe2` | +0.2 [-10.3, 11.1] | +8.3 [-4.6, 19.4] |
| `guarded` − `old_votes` | +10.2 [1.6, 19.2] | +2.9 [-11.1, 15.2] |
| `challenger` − `challenger_self` | +5.6 [-2.7, 12.0] | -6.3 [-14.8, 1.9] |
| `challenger` − `challenger_random` | -0.5 [-6.5, 6.4] | -3.2 [-10.6, 5.6] |
| `challenger` − `old_safe2` | -2.6 [-14.4, 10.6] | +6.5 [-3.4, 18.1] |
| `old_baseline_checked` − `old_baseline` | +4.2 [-1.9, 9.7] | +1.4 [-6.9, 9.3] |
| `old_direct2_checked` − `old_direct2` | +3.4 [-2.8, 8.9] | -0.5 [-8.8, 6.9] |
| `old_safe2_checked` − `old_safe2` | +0.5 [-6.0, 7.5] | +0.9 [-6.5, 8.3] |

The [complete paired table](paired_deltas.csv) also records feasible bootstrap counts. A resample may contain enough directions even if the original sample does not. We withhold the comparison in that case.

| Model | Method | 50% | 66.7% | 75% | 83.3% | 100% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Astra | `guarded` | 41.7% | 50.7% | 50.9% | 51.7% | 50.0% |
| Astra | `challenger` | 47.2% | 49.5% | 48.1% | 48.8% | 48.6% |
| Astra | `check_only_edit` | 45.6% | 50.0% | 48.6% | 50.0% | 50.0% |
| Astra | `vision_only_edit` | 44.4% | 54.2% | 51.9% | 50.0% | 48.6% |
| Astra | `self` | 47.2% | 50.0% | 49.4% | 51.7% | 50.0% |
| Astra | `swap` | 50.0% | 50.0% | 50.0% | 50.0% | 50.0% |
| Astra | `old_safe2` | 50.7% | 50.7% | 50.7% | 50.7% | — |
| Sol | `guarded` | 50.0% | 48.6% | 50.0% | 46.7% | 48.6% |
| Sol | `challenger` | 62.5% | 52.1% | 48.1% | 46.7% | 51.4% |
| Sol | `check_only_edit` | 56.9% | 47.9% | 46.3% | 46.7% | 48.6% |
| Sol | `vision_only_edit` | 55.6% | 52.1% | 50.0% | 47.8% | 51.4% |
| Sol | `self` | 53.6% | 47.9% | 47.2% | 46.7% | 48.6% |
| Sol | `swap` | 48.3% | 48.3% | 48.3% | 48.3% | 48.6% |
| Sol | `old_safe2` | 41.7% | 41.7% | 41.7% | 41.7% | 41.7% |

### Applying the validation cutoff without a test quota

For each policy, we fixed the 18th validation score and its tie acceptance fraction. We then applied it to the evaluation scores, without computing a new cutoff. Counts are expectations and risk is expected wrong mass divided by expected retained mass.

| Reader | Policy | Cutoff | Keep ties | Expected kept | Coverage | Risk |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Astra | seed | -36 | 50.0% | 67.5 | 93.8% | 51.9% |
| Astra | challenger | 33 | 80.0% | 52.4 | 72.8% | 48.5% |
| Sol | seed | 40 | 100.0% | 56 | 77.8% | 48.2% |
| Sol | challenger | 42 | 100.0% | 54 | 75.0% | 48.1% |

For Astra the initial threshold accepted nearly 94% of evaluation items despite being set for 75% on validation. A batch ranking result cannot by itself justify a fixed per-item abstention threshold.

## Reproducibility and limits

This run used hosted `gpt-6.3-astra` and `gpt-6.2-sol` with medium effort and Codex CLI 0.180.0. We collected 384 development, 192 validation and 576 evaluation reads plus six editor responses. We reused archived replies for all legacy comparators. Weights were unchanged. The [offline audit](../RSI.md#offline-use-and-explicit-opt-in) checks the aggregate release without model access. Case-level reconstruction requires the private snapshot. No scans or individual responses are published.

The hardest cases expose correlated errors between visual judgments. A sensible next test would preserve the direction reader and validate a checker using independent spatial evidence on new participants. Any decision to adopt that variant should precede inspection of its evaluation outcomes. This pilot cannot establish clinical safety.
