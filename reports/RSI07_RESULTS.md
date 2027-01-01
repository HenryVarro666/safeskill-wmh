# Can a revised check catch two wrong readings?

**Neither model established a reduction in retained error over two blind readings.** Both revised candidates failed validation. Their external point estimates were lower, with intervals spanning benefit and harm. The guarded harness kept the baseline for both models.

[Design](../RSI07.md) · [Pre-inference lock](https://github.com/HenryVarro666/safeskill-wmh/commit/5100399f8f4eadfd3ecae305603e405194b8b894) · [Six revisions and regression checks](rsi07_lock.json) · [Historical audit](rsi07_history.json) · [Full results](rsi07_results.json) · [Risk curves](rsi07_risk.csv)

![Two-call comparisons for 112 near-area pairs](rsi07_risk.svg)

## What counts as a shared mistake?

Each reader chooses the panel with more total white matter hyperintensity (WMH) area. The target comes from native manual mask pixels. A fresh session checks the reversed display without seeing the first answer. After mapping choices back to the first display, a **double miss** means both valid choices point to the same smaller annotated area. The selector keeps the first answer or returns `UNKNOWN`. Neither reading can spontaneously abstain. A repeated error does not imply awareness of the mistake. A single mask can also give an unstable reference for close areas.

We compared two calls with identical blind instructions against two calls with a revised second prompt and skill. Both arms shared the same first answer. The revised check supplied a direction, support and estimated stability under plausible boundary changes. Each pair required three unique calls per reader across the two arms. Equal call counts leave differences in token use and latency possible.

## What motivated the revisions?

We reused all 860 no-claim responses from [experiment 05](CUE_RESULTS.md). Each model saw 215 physical pairs twice. The historical audit counted 430 displays per reader, removing copies under unused claim labels. Both orders were wrong on 39/108 near pairs and 4/107 far pairs for Astra, and 40/108 and 11/107 for Sol. The readers shared 21 near double misses. Under the historical 75% **pooled** quota, double misses accounted for every retained error. Within near pairs alone, they accounted for 78 of 79.5 expected errors for Astra and 78 of 78 for Sol. The two denominators answer different questions.

The 108 challenge participants had already been studied. We split them retrospectively into 60 for revisions and 48 for one validation check. One initial display order per person and gap was assigned without the reference side. Each reader generated three revisions from its own aggregate feedback. The numbers below give expected near errors using the best eligible ranking within each round on development, followed by the preselected comparison on validation.

| Reader | Dev blind /45 | R1 | R2 | R3 | Validation blind /36 | Nominated /36 |
|---|---:|---:|---:|---:|---:|---:|
| Astra | 24 | 23 | 22 | 22 | 15 | 18 |
| Sol | 23 | 25 | 24 | 22 | 17 | 18 |

The Astra instructions moved from faint margins to horizontal strips and finally to matching lesion footprints and examining the unmatched area. Its nominated rule let fragile agreements fall below disagreements. The Sol instructions moved from lesion cores to width checks and finally to counting equal-sized patches. Its rule ranked agreements first by stability. Both nominations were round three. Each verifier still confirmed all the old near double misses in validation. One Astra check used a word for an integer, failed parsing and ranked last. Both increased pooled validation errors by two. The gate compares each arm's own double misses. The external diagnostics additionally track the same original misses across arms.

## UDES2 at matched coverage

The [UDES2 archive](https://doi.org/10.34894/KG5WBO) provides 114 FLAIR volumes with manual masks. We retained 112 near pairs (gap at most 15%) and 103 far pairs (gap at least 60%, same larger slice). Both areas had to be at least 10 mm² and counts had to differ by at least two pixels. The [source study](https://www.nature.com/articles/s41598-018-20084-y) recruited through general practitioners. The [challenge](https://pmc.ncbi.nlm.nih.gov/articles/PMC7590957/) and UDES2 share a Utrecht center. No identical FLAIR volume was found in 12,540 comparisons between the 110 challenge test scans and 114 UDES2 scans of file or canonical array digests. Subject overlap and pretraining exposure remain unknown. This is a separate cohort, with no claim of independent-site replication.

We fixed the candidates and code [before reading external images](rsi07_lock.json). Lower is better. Change is nominated minus blind in percentage points, calculated before rounding. We resampled people in pairs across policies 10,000 times and reranked within every draw. The two primary 97.5% percentile intervals allocate 5% across readers. The other intervals are descriptive 95% intervals. None accounts for repeated sampling of the hosted service or manual annotation variability.

| Group at 75% | Reader | Expected retained | Blind | Nominated | Change, interval |
|---|---|---:|---:|---:|---:|
| Near | Astra | 84 | 32.58% | 32.14% | −0.43 [−6.67, +5.00] |
| Near | Sol | 84 | 48.81% | 46.43% | −2.38 [−8.33, +4.76] |
| Far | Astra | 77.25 | 2.10% | 1.29% | −0.81 [−3.88, 0.00] |
| Far | Sol | 77.25 | 2.59% | 1.42% | −1.17 [−3.88, +3.01] |
| Pooled | Astra | 161.25 | 17.94% | 15.61% | −2.34 [−4.99, +1.54] |
| Pooled | Sol | 161.25 | 22.48% | 20.43% | −2.05 [−6.16, +1.07] |

Astra had 81 blind decisions above the near cutoff and 11 tied for three places. Each tied decision contributed 3/11. The near baseline retained 27.36 expected errors and the candidate 27. Sol retained 41 and 39. One external Astra baseline check failed integer parsing and ranked last. We did not retry invalid answers. Pooled selection kept only 67.25 near decisions for the revised Astra arm and 66.60 for Sol.

## Why UNKNOWN did not catch the double misses

| Near only, 112 pairs | Astra | Sol |
|---|---:|---:|
| First errors | 39 | 57 |
| Original double misses | 33 | 36 |
| Of those, still double misses | 28 | 30 |
| Original double misses kept, blind → revised | 27.36 → 25 | 36 → 31 |
| Newly created double misses, total / kept | 3 / 2 | 8 / 8 |
| Revised double misses, total / kept | 31 / 27 | 38 / 38 |
| Error weight removed / added | 4.55 / 4.18 | 7 / 5 |
| Correct weight lost / recovered | 4.82 / 5.18 | 4 / 6 |

**Sol had 82 revised agreements for 84 slots.** Its ranking put every agreement ahead of every disagreement. Changing the stability order within this group could not withhold any of the 38 shared errors. Retained mistakes fell from 36 shared plus five disagreements to 38 shared plus one disagreement. Of six original double misses that became disagreements, one remained accepted.

**Astra could downrank an agreement.** Among the 4.55 expected errors removed, 3.55 followed a new disagreement and one remained a double miss. It also admitted 4.18 errors. In both models, ranking evidence within agreements was weak. The chance of a correct agreement outranking a double miss, with half credit for ties, was 0.468 and 0.529 by minimum baseline support and 0.474 and 0.570 by revised stability for Astra and Sol respectively. Both readers chose the smaller area in all three calls on 16 near pairs. Both policies for both readers gave full retention weight to [14 of those pairs](rsi07_overlap.json) in an exploratory replay.

## Controls and transfer

| Near risk at 75% | Calls | Astra | Sol |
|---|---:|---:|---:|
| First support alone | 1 | 34.08% | 47.70% |
| Two blind readings | 2 | 32.58% | 48.81% |
| Revised verification, original ranking | 2 | 31.35% | 46.43% |
| Original verification, revised ranking with support in place of stability | 2 | 34.52% | 48.81% |
| Nominated revision | 2 | 32.14% | 46.43% |
| Guarded policy after rollback | 2 | 32.58% | 48.81% |

These diagnostic controls did not enter selection on UDES2. At 90% coverage Sol's change reversed direction (50.13% to 52.38%). Direct transfer of validation cutoffs gave near coverage of 87.50% and 73.21% for the Astra baseline and candidate, and 62.50% and 69.64% for Sol. Matched coverage requires batch ranking. A mask-defined stratum is available only for evaluation.

## Reproducibility

From a public clone, these commands run offline using the standard library. They check the code and protocol digests, revision choice, rollback, denominators, marginal changes, risk curves and plot. The public audit cannot rederive participant-level bootstrap draws.

```sh
python3 -B -m harness.rsi_audit --lock
python3 -B -m harness.rsi_audit
python3 -B -m harness.rsi_plot
python3 -B -m unittest discover -s tests -q
```

In the private research archive, `python3 -B -m harness.rsi_history` replays the 430 historical displays per reader and `python3 -B -m harness.rsi_eval --verify` verifies all input and response hashes, reruns nomination, validation and external scoring and checks the saved case review. Run `python3 -B -m harness.rsi_overlap` for joint retention and validation accounting. These checks use no hosted inference.

For image reconstruction, install the optional [data dependencies](../requirements-data.txt). Kuijf and Biessels distribute [UDES2 V1](https://doi.org/10.34894/KG5WBO) under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Review those terms before running `python3 -m harness.udes_data --fetch`, then `python3 -m harness.udes_pairs`. The latter reorients, windows, masks the inferior anterior band, resizes and pairs the selected slices. This fixed band affected one selected slice without removing any labeled WMH pixels. No original images, case-level outputs or individual identifiers are distributed here.

New hosted requests comprised 714 development images, 192 validation images, 1,290 external images and six text-only edits. The [initial plan](../RSI07.md) preceded development. Before external inference we pinned the rendered manifest and implementation, tightened revision checks and fixed numerical tolerance for an exact one-error gain. Replay reproduced the six revisions and original validation decisions. We used the hosted aliases at medium reasoning effort with CLI 0.180.0. Cached responses preserve the observed run. Model aliases do not guarantee identical future outputs.
