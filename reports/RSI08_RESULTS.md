# Study 08 · Do additional MRI slices help a verifier detect shared mistakes?

**Neither candidate established lower error than two blind readings.** At a new center Astra retained 1.25 fewer expected errors and Sol retained 1.625 more. The two revisions failed validation before the external test. The guarded harness continues to use the baseline. The findings describe a slice comparison against an annotation-derived reference. They do not measure diagnostic accuracy.

[Protocol](../RSI08.md) · [Pre-inference freeze](https://github.com/HenryVarro666/safeskill-wmh/tree/cd80357119115e955ebb70d96e108fec12310757) · [Prompts, skills and validation](context_lock.json) · [Primary results](context_results.json) · [Coverage table](context_risk.csv) · [Additional analyses](context_probes.json)

## Matched comparison in Wuhan

Which of two axial FLAIR slices has the larger total white matter hyperintensity (WMH) area? For each reader every two-call policy shared the first answer and received one check with the columns reversed. The check saw no earlier answer, directional suggestion, mask or area estimate. The selector mapped responses back to the first display and either retained the first choice or returned `UNKNOWN`. A correct check of a wrong answer could lead to deferral. It could never replace the first choice.

The prespecified endpoint was error among retained answers at **75% within the 73 near pairs**. Uniform randomization at the cutoff gives 54.75 expected answers per reader, including ties. This is a batch quota. The differences use unrounded estimates. Intervals use 10,000 paired resamples of scans with reranking (seed 81071). A reduction required a nondegenerate two-sided 97.5% interval below zero for each reader assessed separately.

| Reader | Two blind readings | Nominated revision with neighbors | Difference in percentage points (97.5% interval) | Wrong weight removed / added |
|---|---:|---:|---:|---:|
| Astra | 36.53% | 34.25% | −2.28 [−9.48, +5.57] | 3.25 / 2.00 |
| Sol | 39.04% | 42.01% | +2.97 [−7.00, +9.19] | 2.00 / 3.625 |

![Error versus coverage and paired differences](context_risk.svg)

The direction of both differences reversed at 50% coverage. At 100%, all arms have the same first choices. Transferring validation cutoffs directly to Wuhan gave coverage of 84.93% versus 83.56% for Astra and 79.45% versus 87.67% for Sol. That comparison no longer holds coverage fixed.

### What did the extra evidence add?

In the expanded check, the top row shows the two reversed targets. The two lower rows show their immediate inferior and superior neighbors. They provide 2, 3 or 4 distinct extra planes for 44, 18 and 11 pairs, respectively. These observations come from the same examination and can be correlated. We compared this display with the identical revised instructions and ranking on the targets alone. The number of calls is matched. Image dimensions, amount of information, latency and token use can differ.

| Control at 75% | Calls | Astra | Sol |
|---|---:|---:|---:|
| First support score | 1 | 38.36% | 44.35% |
| Revised ranking on old checks, uncertainty approximated by 100 minus support | 2 | 38.36% | 40.18% |
| Revised instructions on targets alone | 2 | 30.29% | 39.73% |
| Context score without uncertainty penalty | 2 | 36.53% | 41.78% |
| Context, ignoring direction using either alternative score (post hoc) | 2 | 36.53% | 41.55% |
| Guarded policy | 2 | 36.53% | 39.04% |

Adding neighbors changed risk by +3.96 points for Astra (descriptive 95% interval −3.20 to +9.13) and +2.28 for Sol (−4.11 to +9.13). The Astra target-only control had one invalid check on an incorrect initial choice. That case received zero weight. Its risk difference against the blind baseline was −6.24 points (−12.63 to +1.83). The target-only control was never eligible to replace the frozen candidate.

### What happens when agreement has no reserved places?

The baseline gives agreements first priority. The revision considers three scores with no agreement tier. Let s and t denote first and second support, u boundary uncertainty, and q be +1 for support of the same physical slice and −1 otherwise. All scores map invalid responses to last place. An invalid first answer counts as wrong.

- Development selected **s + q × t − u** for both models. A strong agreeing check raises the score and a strong contrary check lowers it. An agreement can rank below a disagreement.
- In Wuhan, 63 Astra checks and 62 Sol checks agreed with the first answer. Despite the continuous ranking, all selected answers still had agreement. The selector kept 18.75 of 21 Astra double misses and 23 of 25 Sol double misses. The median score on wrong versus correct agreements was 90 versus 79.5 for Astra and 104 versus 111 for Sol.
- As a post hoc check we ignored agreement completely. On the **same** nominated responses, **s − 2u** admitted five Astra and four Sol disagreements. **s + t − 2u** admitted four for each. Both retained 17 and 20.75 double misses, respectively. The newly admitted errors offset the reduction in shared mistakes. Neither rule beat the baseline in Wuhan.

## Why did the historical 16 errors survive?

In [Study 07](RSI07_RESULTS.md) both models picked the smaller annotated area on all three calls for 16 of 112 UDES2 pairs. This subset motivated the design. We evaluated every policy on all 112 before reading off the weights on those 16. No threshold was fitted to the failures. The UDES2 replay is diagnostic.

| Policy on UDES2 | Astra risk among 84 | Sol risk among 84 | Astra errors retained from 16 | Sol errors retained from 16 |
|---|---:|---:|---:|---:|
| Two blind readings | 32.58% | 48.81% | 14.27 | 16 |
| Study 07 nomination | 32.14% | 46.43% | 15 | 16 |
| New instructions on targets alone | 28.57% | 51.19% | 12 | 15 |
| New instructions with neighbors | 29.76% | 44.05% | 13 | 16 |

**Astra** selected the correct slice on two new checks. Scores of −45 and −61 put both below the cutoff of 19. One further wrong agreement scored 18 and was deferred. All other 13 scored at least 30. **Sol** agreed incorrectly on all 16. Their minimum score was 86 against a cutoff of 9. Median boundary uncertainty was 27 in these errors and 36 on 47 correct agreements. All 84 agreements qualified. Sol's four fewer retained errors came entirely from the other 96 pairs. Both direction-blind alternatives kept the same overall weight from the original 16 for each model.

Replacing the old third call with the context check in a post hoc recount leaves **14 persistent pairs plus 4 new pairs** with six incorrect choices. Both readers retained 17 of these 18 in full. In Wuhan a separate 14 of 73 had six errors, with 12 retained in full by both readers. These counts describe overlapping readings of each pair.

### Exploring the role of signal intensity

For 13 of the original 16 UDES2 pairs, the smaller annotated mask had higher mean windowed signal (49 of 96 other pairs). Subtracting local background gave 10 of 16 versus 46 of 96. One-pixel contour changes reversed the reference under at least one symmetric perturbation in 13 of 16 failures and also in 23 of 30 pairs with six correct choices. The median area gap was larger in the failures (11.13% versus 7.46%). No single feature identifies a cause.

Our [pre-inference exploratory comparison](context_exploration.md) in Wuhan grouped pairs by the **four blind calls** across the two readers. The smaller area was brighter in 7 of 16 such failures and 27 of 57 other pairs (difference −3.62 points, Newcombe 95% interval −27.87 to +22.57, two-sided Fisher p = 1.00). For the six-call grouping the counts were 6 of 14 and 28 of 59. The association did not replicate. The 16 four-call failures in Wuhan are separate from the historical UDES2 subset.

## How the revisions were chosen

The editors saw aggregate development feedback only. Each model revised its own prompt and procedural skill three times. We reused the [challenge](https://doi.org/10.34894/AECRSD) split of 60 development and 48 validation participants. The rule minimized invalid checks before errors retained at 75%, retained original double misses and average risk. Both readers produced a third-round nominee. The earlier cohorts had already been examined.

| Reader | Development progression, best rule per round · errors among 45 | Validation · errors among 36 | Original double misses retained in validation |
|---|---|---|---|
| Astra | 24 → 22 → 19 (one invalid) → 19 | 15 → 16 (one invalid) | 15 → 14 |
| Sol | 23 → 21 → 21 → 20 | 17 → 17 | 17 → 14 |

Astra moved from regional comparison to widths and then to mentally covering the most conspicuous lesion, comparing residual area and restoring the lesion. Sol moved from matched regions to checking scattered foci and finally summing occupied widths across horizontal bands. Promotion required all valid responses, at least one fewer expected error and no regression on either secondary guard. The prespecified external test evaluated each nominee even when promotion failed.

## Site and reference

The [Wuhan Tongji study](https://doi.org/10.3389/fnagi.2022.915009) released [skull-stripped scans and expert masks](https://github.com/haohaohuang-tj/WMH/tree/83a171074761a9c04b305ad3062644c5686b5907). Wuhan is distinct from the earlier challenge sites and [UDES2](https://doi.org/10.34894/KG5WBO). From 95 records in the first 20 archives we excluded one with a different annotation schema and five identical copies. Of 89 distinct volumes, 16 lacked an eligible pair. We used one pair per remaining volume as a proxy for one participant. Neither the voxel digests nor a translated correlation screen detected copies among 26,980 comparisons with prior scans. Repeat examinations and pretraining exposure cannot be ruled out.

The two areas had to be at least 10 mm², differ by at least two native pixels and be within 15% of the larger area. Median gap was 7.57%. Slice center spacing was 7–8 mm. The primary reference was the released WMH-only union. The source describes colors without an explicit numeric key. Codes 1 and 3 together reconstructed the union exactly. Treating 1 as observer overlap is consistent with the source protocol. This reversed 19 directions on the same 73 pairs, changing Astra risk from 31.05% to 32.42% and Sol from 33.56% to 36.07% for blind versus revised checks. Under the less supported code 3 assumption, 36 directions reversed, Astra stayed at 59.82% and Sol changed from 66.44% to 65.75%. Neither sensitivity had ties.

## Offline checks and compute

We reused 1,104 stored image responses, including 224 earlier UDES2 checks for the historical stratum. New hosted requests comprised 360 development, 96 validation, 448 UDES2 and 584 Tongji readings, plus six text edits. Collecting all three arms in Wuhan used one first and three separate second readings per model per pair. Each individual two-call policy had access to only one of the checks. No weights were trained or deployed.

These public checks need no images or model account. They verify the freeze, selection, aggregate arithmetic, chart, secondary counts and intensity intervals. They do not replay individual bootstrap draws.

```sh
python3 -B -m harness.context_audit --lock
python3 -B -m harness.context_audit
python3 -B -m harness.context_plot
python3 -B -m harness.context_probes --public
python3 -B -m unittest discover -s tests -q
```

Full cache verification uses `python3 -B -m harness.context_eval --verify` and `python3 -B -m harness.context_probes --verify` in the private workspace. The latter checks the frozen feature table against the mapped readings. Independent reconstruction of the measurements from voxels requires the private source files. The Tongji repository gives no separate dataset license. This repository contains code and aggregates only. It distributes no study scans, case identifiers, raw responses or private review pages.
