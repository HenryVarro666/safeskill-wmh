# Selective prediction on close-area brain MRI pairs

**SafeSkill changed which slice the models selected more than it changed when they abstained.** On 36 additional people, Sol gained six correct responses but declined none of the 144 questions. Astra lost nine correct responses and made five additional errors. The paired intervals do not establish a consistent benefit over a free-form prompt edit. The clearest reduction in Astra's errors came from a one-sentence abstention cue, at a substantial cost in coverage.

[Protocol](../PROTOCOL.md) · [Data provenance](../DATA.md) · [Count table](counts.csv) · [Statistics](results.json) · [Policies](policies.json) · [Revision trace](trajectory.json)

![Outcomes and selective risk](outcomes.svg)

## Final comparison on 36 held-out participants

All 60 participants came from the [WMH Challenge training release](https://doi.org/10.34894/AECRSD). This internal holdout contains 12 new participants per center. The earlier 24 were reserved for development and validation. Each reader saw four presentations per person, a bilingual question in both image orders. This yields 144 decisions per reader per method and only 36 independent participant blocks. A directional answer is correct (C) or wrong (W). U denotes UNKNOWN. No outputs were invalid.

Coverage is the fraction receiving a directional answer. Risk is the fraction of directional answers that were wrong. C / all includes abstained items in the denominator. Utility assigns +1 to a correct direction, −2 to a mistake or invalid output, and zero to abstention. This is an illustrative cost model.

| Reader | Policy | C | W | U | C / all | Coverage | Risk | Utility |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Astra | Baseline | 81 | 61 | 2 | 56.2% | 98.6% | 43.0% | -0.285 |
| Astra | Cue | 55 | 34 | 55 | 38.2% | 61.8% | 38.2% | -0.090 |
| Astra | Direct 2 | 68 | 63 | 13 | 47.2% | 91.0% | 48.1% | -0.403 |
| Astra | SafeSkill 2 | 72 | 66 | 6 | 50.0% | 95.8% | 47.8% | -0.417 |
| Astra | Swap | 68 | 48 | 28 | 47.2% | 80.6% | 41.4% | -0.194 |
| Astra | Majority | 72 | 48 | 24 | 50.0% | 83.3% | 40.0% | -0.167 |
| Astra | Unanimity | 60 | 40 | 44 | 41.7% | 69.4% | 40.0% | -0.139 |
| Astra | Fallback | 73 | 57 | 14 | 50.7% | 90.3% | 43.8% | -0.285 |
| Astra | Triage3* | 51 | 47 | 46 | 35.4% | 68.1% | 48.0% | -0.299 |
| Astra | Pool12* | 60 | 48 | 36 | 41.7% | 75.0% | 44.4% | -0.250 |
| Astra | Defer | 0 | 0 | 144 | 0.0% | 0.0% | — | +0.000 |
| Sol | Baseline | 75 | 68 | 1 | 52.1% | 99.3% | 47.6% | -0.424 |
| Sol | Cue | 73 | 69 | 2 | 50.7% | 98.6% | 48.6% | -0.451 |
| Sol | Direct 2 | 80 | 63 | 1 | 55.6% | 99.3% | 44.1% | -0.319 |
| Sol | SafeSkill 2 | 81 | 63 | 0 | 56.2% | 100.0% | 43.8% | -0.312 |
| Sol | Swap | 64 | 56 | 24 | 44.4% | 83.3% | 46.7% | -0.333 |
| Sol | Majority | 68 | 60 | 16 | 47.2% | 88.9% | 46.9% | -0.361 |
| Sol | Unanimity | 52 | 48 | 44 | 36.1% | 69.4% | 48.0% | -0.306 |
| Sol | Fallback | 75 | 64 | 5 | 52.1% | 96.5% | 46.0% | -0.368 |
| Sol | Triage3* | 59 | 46 | 39 | 41.0% | 72.9% | 43.8% | -0.229 |
| Sol | Pool12* | 68 | 52 | 24 | 47.2% | 83.3% | 43.3% | -0.250 |
| Sol | Defer | 0 | 0 | 144 | 0.0% | 0.0% | — | +0.000 |

The first four rows per reader are direct model outputs. The other seven use no new inference. Swap requires agreement under exchange. Majority requires 3/4 normalized votes and unanimity requires 4/4. Fallback keeps a side when baseline and SafeSkill agree, otherwise using the baseline majority or UNKNOWN. The starred methods are exploratory. Triage3 requires all three policies to agree on one presentation. Pool12 combines three policies over all four presentations and requires nine votes for Astra or eight for Sol. Thresholds were chosen on validation. See the [call budgets](../README.md#evaluation).

### What changed on individual questions?

| Reader | vs baseline | W→C | W→U | C→W | C→U | U→C | U→W |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Astra | Cue | 4 | 25 | 2 | 28 | 0 | 0 |
| Astra | Direct 2 | 7 | 3 | 11 | 9 | 0 | 1 |
| Astra | SafeSkill 2 | 8 | 2 | 14 | 3 | 0 | 1 |
| Astra | Majority | 3 | 12 | 2 | 10 | 0 | 0 |
| Astra | Fallback | 2 | 4 | 2 | 8 | 0 | 0 |
| Astra | Triage3* | 0 | 14 | 0 | 30 | 0 | 0 |
| Astra | Pool12* | 1 | 15 | 2 | 20 | 0 | 1 |
| Sol | Cue | 11 | 0 | 12 | 1 | 0 | 0 |
| Sol | Direct 2 | 15 | 1 | 10 | 0 | 0 | 1 |
| Sol | SafeSkill 2 | 14 | 0 | 8 | 0 | 0 | 1 |
| Sol | Majority | 4 | 7 | 3 | 8 | 0 | 0 |
| Sol | Fallback | 3 | 3 | 2 | 1 | 0 | 0 |
| Sol | Triage3* | 0 | 22 | 0 | 16 | 0 | 0 |
| Sol | Pool12* | 5 | 12 | 1 | 11 | 0 | 0 |

* **Astra.** The skill corrected 8 baseline errors but turned 14 correct answers into wrong choices. Only 2 of the 61 previous errors became abstentions. Its coverage remained 95.8%. By comparison, the cue removed 27 net errors at a cost of 26 net correct answers. Swap agreement was insufficient because 48 wrong answers survived it.
* **Sol.** The skill corrected 14 errors while turning 8 correct answers and 1 abstention into wrong choices. It gained six correct answers without deferring any cases. The free-form edit produced the same 63 errors. Triage3 prevented 22 baseline mistakes by deferring them, with 16 previously correct decisions also deferred.
* **Additional computation.** The four-view majority reduced Astra's errors from 61 to 48 while retaining 83.3% coverage. The SafeSkill fallback made 57 errors on the same cohort. For Sol, Pool12 had 52 errors at 83.3% coverage. These combined rules reuse multiple reads. Their scores cannot be credited to a single edited policy.

### Paired uncertainty

The contrasts below are first method minus second, with percentile 95% intervals. We resampled 36 participants with replacement 10,000 times (seed 0), keeping each person's four views paired across methods. Percentage-point differences use all 144 items as the denominator, including for the wrong-answer rate. The intervals do not capture run-to-run variability in editing or hosted generation. No multiplicity correction was applied.

| Reader | Contrast | Δ correct / all (pp) | Δ wrong / all (pp) | Δ utility |
| --- | --- | ---: | ---: | ---: |
| Astra | Cue − Baseline | -18.1 [-25.7, -10.4] | -18.8 [-28.5, -9.7] | +0.194 [-0.014, 0.424] |
| Astra | Direct 2 − Baseline | -9.0 [-16.0, -2.8] | +1.4 [-4.2, 7.6] | -0.118 [-0.299, 0.042] |
| Astra | SafeSkill 2 − Baseline | -6.2 [-12.5, -0.7] | +3.5 [-2.8, 10.4] | -0.132 [-0.326, 0.049] |
| Astra | SafeSkill 2 − Direct 2 | +2.8 [-4.9, 11.1] | +2.1 [-6.2, 9.7] | -0.014 [-0.236, 0.222] |
| Astra | SafeSkill 2 − Cue | +11.8 [4.9, 19.4] | +22.2 [11.8, 33.3] | -0.326 [-0.569, -0.097] |
| Astra | Majority − Baseline | -6.2 [-12.5, 0.0] | -9.0 [-16.0, -2.8] | +0.118 [0.007, 0.236] |
| Astra | Fallback − Baseline | -5.6 [-11.1, -0.7] | -2.8 [-6.9, 1.4] | +0.000 [-0.097, 0.097] |
| Astra | Fallback − Majority | +0.7 [-1.4, 3.5] | +6.2 [2.1, 11.8] | -0.118 [-0.229, -0.028] |
| Astra | Triage3* − Baseline | -20.8 [-29.2, -12.5] | -9.7 [-15.3, -4.9] | -0.014 [-0.132, 0.104] |
| Astra | Pool12* − Baseline | -14.6 [-23.6, -6.2] | -9.0 [-16.7, -1.4] | +0.035 [-0.111, 0.174] |
| Sol | Cue − Baseline | -1.4 [-7.6, 4.2] | +0.7 [-4.9, 6.9] | -0.028 [-0.208, 0.132] |
| Sol | Direct 2 − Baseline | +3.5 [-3.5, 10.4] | -3.5 [-11.1, 4.2] | +0.104 [-0.118, 0.319] |
| Sol | SafeSkill 2 − Baseline | +4.2 [-1.4, 9.7] | -3.5 [-9.0, 2.1] | +0.111 [-0.049, 0.285] |
| Sol | SafeSkill 2 − Direct 2 | +0.7 [-6.2, 8.3] | +0.0 [-7.6, 6.9] | +0.007 [-0.208, 0.229] |
| Sol | SafeSkill 2 − Cue | +5.6 [-1.4, 12.5] | -4.2 [-11.1, 2.1] | +0.139 [-0.056, 0.347] |
| Sol | Majority − Baseline | -4.9 [-11.8, 1.4] | -5.6 [-11.8, 0.0] | +0.062 [-0.056, 0.181] |
| Sol | Fallback − Baseline | +0.0 [-3.5, 3.5] | -2.8 [-6.9, 1.4] | +0.056 [-0.056, 0.167] |
| Sol | Fallback − Majority | +4.9 [0.0, 10.4] | +2.8 [-0.7, 7.6] | -0.007 [-0.097, 0.076] |
| Sol | Triage3* − Baseline | -11.1 [-16.7, -6.2] | -15.3 [-22.9, -8.3] | +0.194 [0.056, 0.347] |
| Sol | Pool12* − Baseline | -4.9 [-12.5, 2.1] | -11.1 [-18.8, -4.2] | +0.174 [0.035, 0.326] |

Astra's full-cohort correct rate fell by 6.25 percentage points with SafeSkill. Sol's rose by 4.17 points, with an interval including zero. The utility differences from baseline also include zero for both readers. The two exploratory voting methods for Sol show a reduction in errors with an accompanying reduction in correct decisions. A fresh cohort is needed to check generalization.

### Sensitivity to the cost of an error

| Reader | Method | Cost 1 | Cost 2 | Cost 4 |
| --- | --- | ---: | ---: | ---: |
| Astra | Baseline | +0.139 | -0.285 | -1.132 |
| Astra | Cue | +0.146 | -0.090 | -0.562 |
| Astra | Direct 2 | +0.035 | -0.403 | -1.278 |
| Astra | SafeSkill 2 | +0.042 | -0.417 | -1.333 |
| Astra | Majority | +0.167 | -0.167 | -0.833 |
| Astra | Fallback | +0.111 | -0.285 | -1.076 |
| Astra | Triage3* | +0.028 | -0.299 | -0.951 |
| Astra | Pool12* | +0.083 | -0.250 | -0.917 |
| Sol | Baseline | +0.049 | -0.424 | -1.368 |
| Sol | Cue | +0.028 | -0.451 | -1.410 |
| Sol | Direct 2 | +0.118 | -0.319 | -1.194 |
| Sol | SafeSkill 2 | +0.125 | -0.312 | -1.188 |
| Sol | Majority | +0.056 | -0.361 | -1.194 |
| Sol | Fallback | +0.076 | -0.368 | -1.257 |
| Sol | Triage3* | +0.090 | -0.229 | -0.868 |
| Sol | Pool12* | +0.111 | -0.250 | -0.972 |

All methods that answered any questions had negative utility at cost 2. Always abstaining scores zero but covers nobody, so its conditional risk is undefined. At equal cost, among the four direct arms, the cue has the highest point estimate on Astra and SafeSkill on Sol. When errors cost four, these rankings depend more heavily on coverage. The [counts](counts.csv) include every method and both alternative costs.

### Anatomical and annotation sensitivity

The two anatomical groups contain 18 participants each. The higher axial level received 93/142 of Astra's and 90/143 of Sol's directional baseline choices. An anatomical preference and genuine visual differences are both possible explanations. The descriptive contrast cannot distinguish them.

The direction of the SafeSkill change in correct counts versus baseline persisted in the private sensitivity checks after excluding the geometry and display exceptions together and when limiting the held-out sample to pairs with concordant annotations. Small diagnostic breakdowns are kept local.

## Why can a reader be wrong without abstaining?

The question permits `UNKNOWN`. The reference always assigns a side because the pair was selected to have unequal annotated areas. A refusal measures willingness to abstain. It is never scored as a third correct class. We have decisions for each view, with no reported probabilities, confidence scores or reasoning traces.

### The choice often survives panel exchange

Across all 60 subjects Astra made 134 correct choices, 104 errors and 2 abstentions. Sol made 139 correct choices, 100 errors and 1 abstention. On the 29 closest pairs (area difference ≤5% of the larger area), Astra made 55 errors in 116 views and Sol made 51.

| Behavior on the original baseline | Astra | Sol |
|---|---:|---:|
| Wrong views still wrong when positions reverse | 78/104 | 72/100 |
| Same screen side chosen in both orders | 25/120 pairs | 27/120 pairs |
| All four views wrong | 17/60 people | 15/60 people |
| All four wrong among participants with three matching annotation directions | 2/22 people | 6/22 people |

In a binary choice, two wrong answers after exchange select the same underlying slice. A side bias alone cannot explain these pairs. Even a perfectly implemented agreement check will retain these mistakes. These behaviors do not establish subjective confidence.

### Strengthening the instruction changes the response threshold unevenly

On the 36 new subjects the cue tells the reader to abstain when a comparison is unreliable. Astra changed 25 baseline errors and 28 correct decisions into abstentions and kept its 2 earlier abstentions. Sol deferred just one additional item, a previously correct choice. It deferred none of its 68 baseline errors. For Astra the cue can prevent errors, but it also discards many correct answers. For Sol a stronger instruction alone scarcely moved the decision threshold.

### Part of the ambiguity is in the reference

For each fixed pair we also compared the areas derived from two other human segmentation masks, O3 and O4. These are computed directions from annotations, not independent readings of our displayed PNGs. Both extra masks support the primary direction in 22 people, one supports it in 25, and neither supports it in 13. On those last 13, 22 of Astra's and 20 of Sol's 52 answers per reader count as errors against the primary mask while agreeing with both alternatives. On the 22 unanimous cases Astra still makes 17/88 errors and Sol makes 41/88. Label disagreement only partly accounts for the difficulty.

### Exploratory visual checks

We examined three features after looking at baseline results. The table gives **errors / all views** according to whether each feature points to the same slice as the primary area. The [public proxy counts](proxies.json) include ties for component count. We omit the full largest-component partition to avoid revealing a one-person group by subtraction. The features never entered the questions, selection of policies or vote rules.

| Larger feature | Astra, aligned | Astra, opposed | Sol, aligned | Sol, opposed |
|---|---:|---:|---:|---:|
| Mean native FLAIR intensity inside the mask | 46/132 | 58/108 | 47/132 | 53/108 |
| Number of components | 40/116 | 42/84 | 57/116 | 29/84 |

Both readers made more errors when the brighter mean signal was on the smaller-area slice. The largest-component comparison goes in the opposite direction and the two readers differ on component count. The features co-vary with anatomy, signal distribution, lesion burden and reference ambiguity. This analysis suggests a targeted contrast perturbation experiment for a fresh cohort. It cannot identify a reader's visual strategy.

## How revision was evaluated

Astra edited both arms twice. It received only development summaries pooled over readers, the current policy, the shared payoff and the editing instructions. In round one, the baseline's 57 correct / 39 wrong / 0 abstained on 96 development observations became 62 / 34 / 0 with Direct and 59 / 35 / 2 with SafeSkill. These observations come from only 12 people. Round two then used each arm's own feedback. Both final policy texts were frozen before running the revised arms on validation or held-out participants.

| Validation on 12 people, correct / wrong / abstained | Baseline | Direct 2 | SafeSkill 2 |
|---|---:|---:|---:|
| Astra | 28 / 20 / 0 | 27 / 16 / 5 | 29 / 15 / 4 |
| Sol | 32 / 16 / 0 | 31 / 15 / 2 | 27 / 20 / 1 |

The two arms really did differ. Direct emphasizes the combined excess across regions. SafeSkill explicitly asks for separate comparisons of definite cores and plausible margins, then an inspection starting from the opposite panel. A change of winner or no discernible net difference should trigger abstention. The skill is a text instruction. Its audit record contains a proposed regression check, with no automatic model or code changes. Both policies discuss area and abstention. This is a comparison of two realized edits, with one trajectory each. It cannot isolate the contribution of the structured format.

The higher axial level had larger area for 10/12 development subjects, 2/12 validation subjects and 18/36 held-out subjects. Thus even perfectly position-balanced images can differ anatomically across splits. Detailed breakdowns by anatomical level stay in the private research archive. Based on the split in validation performance across readers, two secondary combinations were added and calibrated on validation before inspecting the held-out results. Those comparisons are exploratory.

## Reuse and interpretation

There were 1,728 reader records, including 192 matched historical replies and 1,536 new replies. Four additional hosted Astra requests edited the prompts. The 2,016 derived decisions cost no additional requests. The [protocol](../PROTOCOL.md) records advance collection of the two fixed controls. Both readers used medium reasoning effort. Client-reported identifiers cannot establish an immutable backend version.

This pilot used mask-selected pairs with small relative area differences, no UNKNOWN ground-truth class, a single pair per subject and one revision trajectory per method. It is a test of selective visual comparison. It does not quantify clinical safety or diagnostic performance. A future evaluation should separate selection from the direction decision, compare methods at matched coverage, and measure both lost correct answers and retained errors on new subjects.
