# Experiment 07 | Can a revised verifier flag two wrong readings?

This is a model-behavior study of a derived WMH area comparison. The plan is an internal lock. Earlier aggregate results motivated the design. The main external comparison tests the nominated challenger even if validation recommends rollback. We report rollout eligibility separately.

## Selection and inference units

* Reuse all original experiment 05 no-claim responses. In the historical audit, count each of the 430 displays per reader once. The original blind-swap comparator duplicated the same blind choice under both artificial claim labels.
* For the new comparison use **one** initial orientation per person and gap. The other order is reserved for verification. Shuffle sorted subject IDs independently by gap using Python Random seeds 71033/71034 for the original cohort and 71057/71058 externally. Alternate ascending and descending index order starting with ascending. The orientation assignment never uses the reference side. Every method sees exactly the same pairs.
* Divide the 108 old participants by shuffling sorted IDs with seed 71019. Use 60 for editing (60 near, 59 far), 48 for regression checks (48 per gap). These are retrospective partitions. Keep all images of a person together. The prior study already examined the original sample.
* The external dataset is the [UDES2 release](https://doi.org/10.34894/KG5WBO), a separately recruited Utrecht cohort. The original and new data share a center. Treat the public subject identifier as the sampling unit. Screen all 114 subjects with the prior same-person, axial, mask-based protocol and a single set of binary reference masks. Use all eligible near pairs (relative gap at most 15%) and available far pairs (at least 60%, shared larger slice). Both areas must be at least 10 square mm and differ by at least two native pixels. Select near pairs by anatomical balance then area and centrality, as in [05](EVIDENCE.md). Selection uses no model outcome. Freeze the view hashes and nominated verifier for each reader before any external inference.
* Both arms use exactly two image calls per decision, one per orientation. They share the initial direction V. Baseline G uses the same blind instructions as V in reverse order. Challenger G independently evaluates the reversed display using the revised instructions and adds an integer rating of boundary stability. G never sees V or its scores. Neither arm receives directional text, reference masks, area, participant IDs, or any other model output. The data label is used for evaluation only. Each arm still returns V or UNKNOWN. No rescue by changing the side. Three unique external calls per pair and model cover both arms with the shared V. Other analyses reuse these records.
* Use the hosted Astra and Sol readers independently at medium effort. Count edit calls separately. No local model deployment. No semantic repair or output-based retries. An invalid primary choice counts as wrong. An invalid reading in either role ranks last for the two-call rules. Invalid choices do not count as two wrong directions.

## Three rounds per reader

Each reader edits its own verifier prompt and operational skill using only that reader's development aggregates, including shared errors. Each round evaluates all development pairs. Use the fixed [instruction and score code](harness/rsi_rules.py). Revisions cannot alter the initial answer, request format or sampling. Prohibit identifiers and any access to tools. Store the original prompt, edit, returned text, input hashes and eligibility checks.

Let s and t be the two support scores, and u the revised stability score, each from 0 to 100. Map G back to the first order. The baseline ranks agreement by 200 + min(s,t), disagreement by s − t. Compare three candidate rules on the development set.

1. Joint uses the baseline rule with the new verifier.
2. Stability uses 200 + u for agreement and s − t otherwise.
3. Graded uses s + t + 2u less 100 on disagreement. A fragile agreement can rank below a disagreement.

Choose a revision and rule per model by minimizing invalids, expected near errors at 75%, retained near double errors, pooled errors, rule index and revision index in that order. Check the chosen pair once on validation. A candidate qualifies for promotion if it has no invalids, reduces near errors by at least one at the 75% quota, and increases neither near retained double errors nor pooled or far errors at the same quota. Otherwise the guarded policy rolls back to baseline. Do not use the external results to pick a model, change a rule, or alter the gate.

## Primary comparison and diagnostics

The primary estimand is the difference in retained error between the **nominated challenger and two blind readings at 75% within near pairs** on UDES2, separately by reader. A negative value favors the challenger. For each reader require the upper limit of its two-sided 97.5% paired percentile interval to be below zero to claim lower risk (Bonferroni allocation for two readers). Bootstrap subjects 10,000 times with seed 71071. Carry all included pairs together and recompute rankings and coverage each draw. Use fractional expected weights under a uniform tie at the cutoff and when quotas are nonintegral.

Report 50%, 75%, 90% and 100% coverage, near, far and pooled, and actual gap composition in the pooled quota. Secondary 95% intervals are descriptive. Include an unchanged ranking applied to revised readings, scoring-only control with old second support substituted for stability, first support alone, and guarded performance. Show the threshold fixed from validation at 75% with its realized external coverage. It cannot be used to claim an advantage at matched coverage.

A double miss means both choices are valid, coincide on the same physical slice and conflict with the reference. Track the original double misses under **both** selectors even when the new check disagrees. Report incorrect retained mass removed and added separately, new double misses, and correct answers lost or recovered. Also report agreement-only performance and strength ranking within agreement. UNKNOWN is a selector decision. A consistent reference disagreement does not establish that a model knew it was wrong or that the manual reference is definitive.
