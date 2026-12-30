# Experiment 03 · Prospective execution plan

Adapt the failure-driven revision process to an image comparison with selective prediction. This is an engineering pilot on the training portion of a public challenge. It is not the official test or a clinical decision tool.

## Cohort and exposure

* One near-area pair per person. Preserve the preceding 24 participants and their pairs exactly. Balance the higher-slice direction within the remaining 36 separately. Require positive WMH area ≥10 mm² in both slices, a difference ≥2 native pixels and a relative difference ≤15% of the larger area. Use only label 1. Selection uses annotations. Scoring measures agreement with that reference.
* The previous 24 were already inspected. Reuse all 192 replies. Within each original center's eight cases, the first four serve as development and the next four as validation. The remaining 12 per center are held out until the policies are frozen. Each block contains both image orders and both languages. No case-level model fitting.
* The experiment controller may precompute held-out baseline outputs. The editor receives only aggregated development feedback, never test or validation responses, images, masks, scanner, subject identifiers, slice numbers, order hints or per-item references. Do not inspect held-out scores to revise methods. The reader gets the unchanged question and a single anonymous PNG. Keep each response in an independent session.

## Arms

1. Baseline. Generic caregiver policy with optional UNKNOWN in the question.
2. Cue. Add only an explicit abstention instruction. Same output alphabet.
3. Direct revision. Two free-text policy edits based on pooled development error feedback.
4. SafeSkill RSI. Two edits with explicit trigger, action, precedence, regression check and evidence in a separate change record. Only the prompt and skill text may change. This is a constrained iterative policy editor, not weight optimization or unrestricted code modification.

One shared editor (hosted Astra) for both revision arms. Start at baseline, apply an edit, rescore the 12 development participants with both readers, then use each arm's own new feedback for the second edit. No selection on test. Use the last structurally valid edit and report validation, including over-abstention. Compare these final policies regardless of validation score. Only accept text meeting the output contract. Do not pass the change record to readers. No hidden reasoning requested.

Add offline comparators using the baseline's existing predictions. Align sides under image exchange. Compare same-language swap agreement, four-view majority (three matching votes required), and four-view unanimity. Also evaluate a fixed SafeSkill fallback which uses the revised decision when it agrees with baseline, otherwise defers to the strict three-of-four normalized baseline consensus or UNKNOWN. The fallback costs additional views. Compare against a baseline-only majority using the same views. No annotations in decision rules. The always-defer reference has zero coverage and zero utility.

## Outcomes

Main comparison on 36 held-out subjects, separately for Astra and Sol. Report correct / all, wrong / all, coverage, wrong / answered with empty denominators undefined, UNKNOWN, invalid outputs and utility. Utility is (correct − 2 × (wrong + invalid)) / all. This illustrative research cost is not a clinical loss. Always show the tradeoff, count corrections, retired errors and correct answers lost. At coverage below 50% do not claim a useful improvement based on utility alone. Report sensitivity to equal cost and higher error cost. Use a paired subject bootstrap for differences, keeping four views together. Derived comparisons and center and gap subgroups are descriptive. A response is a decision, not a calibrated probability. No inference about private thought processes.

## Diagnostic checks (specified during collection, before inspecting held-out scores)

* The optional answer is a selective decision. No original case is given an UNKNOWN reference. Test whether strengthening permission to abstain changes refusals, how many baseline errors actually become correct or are merely deferred, and how often a previously correct prediction is lost.
* A normalized wrong choice that persists across both orders differs from an identical screen-side choice that fails to follow the panel. Separate the two. Use subject-level combinations of two languages and both orders to quantify confidently consistent errors without treating consistency as a probability.
* Use the two additional observers in the release to check the direction on exactly the selected slice pairs. Stratify by whether both agree with the primary mask. Do not change the primary score, retune the policy, or send annotations to readers. Report when a nominally wrong choice agrees with both extra observers. Also inspect centers and native-area gap bins (≤5%, >5–10%, >10–15%).
* The extension keeps the original 24 unchanged. On new images with mismatched headers, permit a sub-0.2 mm corner discrepancy only with a bidirectional index discrepancy below half a voxel. Repeat the comparison excluding scans beyond the original 0.01 mm tolerance and excluding pairs whose review-only nearest-neighbor overlay pixel ordering differs from native area. Predictions always use unmarked images.

## Execution log

Before looking at held-out predictions, the two non-adaptive controls (baseline **and cue**) were queued together in randomized order while the development rounds were running. The initial plan explicitly mentioned advance collection only for baseline. Both control prompts were fixed before collection. The editor has no access to either control's held-out answers. Final revisions are locked before validation or test requests for those arms. The CLI and backend may vary over time. This local protocol records the actual workflow and is not a third-party preregistration.

## Secondary analysis added after validation

After seeing the 12-person validation results but before inspecting any held-out predictions, we added two **exploratory** offline comparisons. They do not change the four primary arms, the five original decision rules, or the readers' queries. The motive was a divergence in the effects of the final skill between the two readers on validation.

* **triage3** pools predictions on the very same input from baseline, Direct 2 and SafeSkill 2. It considers thresholds of 2 and 3 supporting votes.
* **pool12** pools those same policies over all four presentations of that person after aligning left and right. It considers 7 through 12 supporting votes. This is an expensive multi-view analysis, not an individual model response.

Each reader and method uses a separate validation-only threshold. At least half the validation items must receive a directional decision. Among qualifying thresholds, maximize the primary illustrative utility, break ties by higher coverage and then by lower threshold. If none qualify, use the lowest threshold and explicitly report that validation coverage missed the floor. Freeze the table before looking at held-out predictions. UNKNOWN and invalid replies contribute no directional vote. Never assume that votes on related views are independent or calibrated. A higher score cannot be attributed exclusively to the prompt or the skill.

For this run the same-input vote floor was 3/3 on both models. The twelve-vote floors were 9/12 for Astra and 8/12 for Sol. These are logged before reading held-out scores. Recomputing the policy trajectory on a future backend may produce different floors.

## Retrospective diagnostics

After inspecting the completed baseline and cue comparisons, we added two descriptive checks. Both revision paths and voting thresholds had already been frozen. Neither check affects decisions or enters the editor.

1. In each primary label-1 mask on the original axial plane, measure the area of the largest 8-connected component, count such components and average unwindowed FLAIR intensity within the entire mask. Classify each pair according to whether the larger feature value is on the same side as the larger total area, the opposite side or tied. Compare the original baseline's errors among answered items within each stratum. These proxies can covary with slice position, contrast, area gap and annotation ambiguity. They give no direct access to what a reader attended to.
2. Check whether the higher axial level has larger area. This is balanced for the original 24 together and for the 36 new subjects. The development and validation subsets have opposite imbalances (10/12 and 2/12 higher, respectively). Check performance in both strata. Reversing the image panels balances screen position but leaves anatomical level unchanged.
