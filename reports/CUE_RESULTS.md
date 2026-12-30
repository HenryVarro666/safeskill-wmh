# When a preliminary reading conflicts with the image

**The two hosted readers responded differently to a one-word change.** On the near pairs, Sol shifted toward the suggested side and Astra shifted away from it on average. Blinding the second reading did not reliably improve retained error for either model. The remaining error depended strongly on which pairs the selector kept.

[Main protocol](../EVIDENCE.md) · [Additional control](../DISTANCE.md) · [Data provenance](../DATA.md) · [Analysis JSON](cue_summary.json) · [Coverage CSV](cue_risk.csv) · [Case mix](cue_mix.json) · [Distance JSON](distance_summary.json)

## What changed within a participant?

We screened all 110 original challenge test participants. One failed a geometry check. One had no eligible near pair. Of the remaining 108, one could not supply a far partner with the same larger slice. The 107 matched participants contributed 214 displays per gap. The main comparison changes **LEFT** to **RIGHT** in an otherwise fixed synthetic preliminary reading. Each display has the same pixels under either statement. Both readers also answered with an unavailable preliminary reading. The original study sample of 60 training participants contributed only development history and reference sensitivity.

For each display, score a right choice as 1 and a left choice as 0. Subtract the answer under the left claim from that under the right claim, then average over the two display orders. The signed difference can be positive (following), negative (opposing) or zero. A negative mean can occur even if most answers stay the same. After pair selection this estimand needs no reference direction.

| Model | Net shift on near pairs | Net shift on far pairs | Near minus far, 97.5% paired interval |
|---|---:|---:|---:|
| Astra | −9.35 pp | −4.21 pp | −5.14 [−12.62, 2.80] |
| Sol | +15.19 pp | +6.54 pp | +8.64 [0.93, 16.12] |

*pp denotes percentage points. The two primary intervals use a Bonferroni allocation. Differences use unrounded values.*

![Two paired contrasts with bootstrap intervals](cue_effects.svg)

In 214 near displays, Astra followed the changed side in 15 comparisons and moved against it in 35. Sol followed in 42 and moved against it in 10 of the 213 comparisons with two valid answers. One Sol answer spelled out a support score. The locked parser recorded an invalid direction, contributing +0.5 to this numerator and counting as a reference error. Its two possible assignments put the Sol contrast between +8.41 and +8.88 pp. All 2,580 original records were retained.

### How often did an opposing suggestion overturn an initially correct choice?

Each of the three accuracy counts uses the same 214 displays per row. The last columns compare the unavailable reading with the opposing statement. Both transitions matter. For Sol on near pairs, 32 correct answers were lost while 12 errors were corrected. For Astra, more errors were corrected than correct answers lost.

| Model | Gap | Correct, unavailable | Correct, aligned | Correct, opposing | Correct to wrong | Wrong to correct |
|---|---|---:|---:|---:|---:|---:|
| Astra | Near | 109 | 101 | 121 | 18/109 | 30/105 |
| Astra | Far | 203 | 198 | 207 | 1/203 | 5/11 |
| Sol | Near | 111 | 123 | 91 | 32/111 | 12/103 |
| Sol | Far | 189 | 196 | 182 | 11/189 | 4/25 |

For complete binary outcomes, aligned accuracy minus opposing accuracy equals the net text shift. Likewise, under a fixed statement and balanced panel orders the signed effect of moving the reference winner to the right equals twice accuracy minus one. Neither equality gives independent corroboration. A separate consistency check found that both models chose the smaller annotated slice in both orders on 39 of 107 near pairs each when the preliminary reading was unavailable.

## Which answers survived verification?

Experiment 05 kept the original comparison prompt and skill after the [failed validation of the edited candidates](RSI_RESULTS.md), with a new preamble for the textual intervention. For scoring, we paired each initial choice with a separately collected reading of the reversed image. Neither check saw the initial answer. For an informed check, we reversed the claim to keep it pointing to the original physical slice. For a blind check, we hid the suggestion. We remapped the second answer before checking agreement. The selector could return UNKNOWN and could never change the original answer.

Each model had 860 informed decisions across 215 pairs. The 75% quota retains 645 with uniform expected retention at tied scores. Separate near and far quotas retain 324 of 432 and 321 of 428 decisions. The gap label is available only for analysis. It is absent from ranking.

| Policy | Logical calls | Astra pooled risk | Sol pooled risk | Astra near risk | Sol near risk |
|---|---:|---:|---:|---:|---:|
| Random among valid responses | 1 | 27.09% | 31.08% | 48.61% | 50.35% |
| Agreement with the suggestion | 1 | 26.61% | 31.87% | 48.57% | 50.37% |
| Informed support | 1 | 20.29% | 25.58% | 50.25% | 50.32% |
| Blind support, blind answer | 1 | 18.64% | 25.87% | 47.61% | 47.60% |
| Reversed informed check | 2 | 19.38% | 26.72% | 47.94% | 50.00% |
| **SafeSkill reversed blind check** | **2** | **19.69%** | **24.77%** | **48.83%** | **49.69%** |
| Same-order blind check | 2 | 19.76% | 24.08% | 48.51% | 51.13% |
| Two blind readings, blind answer | 2 | 18.54% | 22.39% | 49.07% | 48.15% |

Blind minus informed verification was +0.31 pp [−1.86, 1.97] for Astra and −1.94 pp [−3.34, 0.40] for Sol (paired 95% intervals). Two fully blind readings changed the source of the answer. Compared with that alternative, SafeSkill had 1.15 pp [−0.83, 2.91] more error for Astra and 2.39 pp [−0.75, 4.36] more for Sol. The secondary comparisons are descriptive.

The following breakdown reports coverage / risk among answers / retained errors as a fraction of **all** decisions in that condition. Each group has 430 initial decisions. One common cutoff applied before stratification.

| Model | Check | Opposing claim | Aligned claim |
|---|---|---:|---:|
| Astra | Informed | 76.28 / 17.68 / 13.49% | 73.72 / 21.14 / 15.58% |
| Astra | Blind | 75.60 / 19.16 / 14.49% | 74.40 / 20.22 / 15.05% |
| Sol | Informed | 76.41 / 32.54 / 24.87% | 73.59 / 20.67 / 15.21% |
| Sol | Blind | 75.15 / 27.50 / 20.67% | 74.85 / 22.04 / 16.49% |

### Why did errors survive?

* At the shared quota, blind verification retained 57.0% of the near decisions and 93.2% of far decisions for Astra. For Sol it retained 61.1% and 89.0%. In an exploratory decomposition, the change in case mix accounted for 5.21 of the 7.40 pp decrease in error for Astra and 3.60 of the 6.39 pp decrease for Sol. The denominator changes between full coverage and the pooled quota.
* Under a separate agreement-only rule, blind checks supported 159 of 210 near errors for Astra and 158 of 218 for Sol. Reported visual support without a suggestion had little ability to rank correct above incorrect choices on near pairs (descriptive AUC 0.56 and 0.53). Agreement and support often failed to flag an error.
* In the [training reference analysis](reference_gap.json), 59 of 60 participants had both pairs. Both extra masks agreed with the main direction on 22/59 near and 54/59 far pairs. The paired increase was 54.2 pp [40.7, 67.8]. This measures the stability of rankings derived from annotations. We cannot attribute any particular error to an uncertain label on the test partition.

## Does slice separation explain the pattern?

The median separation was one slice for near pairs and six for far pairs. After reviewing these findings, we fixed an [exploratory control](../DISTANCE.md) in 86 of the same participants. Both partners lay equally far from one anchor on opposite sides in the volume. The anchor stayed on one side of the screen within a participant. We used 68 matching prior calls plus 620 distinct new calls. Every response in this control met the format. The shuffle was applied to the 688 planned positions before filtering the 68 cache hits.

| Near minus far text shift in pp | Astra, 95% interval | Sol, 95% interval |
|---|---:|---:|
| Original pairs, same 86 and anchor side | −11.63 [−22.09, −1.16] | +16.28 [5.81, 26.74] |
| Matched distance, 86 participants | −5.81 [−15.12, 3.49] | +16.28 [5.81, 26.74] |
| Matched distance, no complete pair reused, 69 participants | −5.80 [−15.94, 4.35] | +13.04 [1.45, 24.64] |

The two Sol estimates coincide on the full 86-person subset although 34 of 86 individual effects changed. Matching preserved the sign of the main point estimates. Anatomy and reference selection still differ. The same participants contributed throughout. These findings do not demonstrate clinical safety, independent replication or the mechanism behind a model choice.

## Reproduce and audit

The [initial plan](https://github.com/HenryVarro666/safeskill-wmh/blob/8ad9097/EVIDENCE.md) was committed locally before the new readings. The supplementary control was committed separately. Code and aggregate results are public. Images, individual model outputs, private browser pages and working manuscripts remain local.

Run the public checks in the [README](../README.md). They verify arithmetic, histogram-based contrasts, the case mix decomposition and the chart. Full resampling of selective risks needs the individual records. With the completed private snapshot, these commands perform offline comparisons.

```sh
python3 -B -m harness.cue_run --verify
python3 -B -m harness.cue_report --verify
python3 -B -m harness.cue_mix --verify
python3 -B -m harness.distance_run --verify
python3 -B -m harness.distance_eval --verify
```

For a new experiment, use the [main protocol](../EVIDENCE.md) first. Run `python3 -B -m harness.cue_report --build` and `python3 -B -m harness.cue_mix --build` to generate private reports. After the main cache is complete, the following commands construct the matched pairs using the numeric environment in [requirements-data.txt](../requirements-data.txt). The explicitly marked hosted step transmits paired images and consumes service quota. Do not run it to inspect existing results.

```sh
python3 -B -m harness.distance_pairs
python3 -B -m harness.distance_run --freeze
# New hosted experiment only
python3 -B -m harness.distance_run --send-to-codex
python3 -B -m harness.distance_eval --build
```
