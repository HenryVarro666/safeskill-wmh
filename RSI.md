# Experiment 04 · Separate the proposed direction from the decision to answer

## Locked comparison

We reuse the [previous WMH cohort and split](PROTOCOL.md). The aggregate outcomes of the previous 36-person evaluation have been seen. This is a **retrospective comparison on reused participants**. Its new paired prompts have no access to evaluation labels. The labels have already influenced the choice of research question. This document records our design during the initial development calls, before editing, validation or new evaluation responses. There is no external preregistration.

* Reuse the English view IDs and both display orders so language does not vary across the two roles. The new prompts require a direction and a strength. The previous English question allowed UNKNOWN and used a different instruction and response format. Comparisons with old arms cannot isolate the effect of the new check. Each of the 12 development, 12 validation and 36 evaluation participants contributes two decisions. Reuse exactly the original unmarked image bytes. Participants are the resampling unit. Neither translations nor reordering create new participants.
* **Vision V** reports a forced direction and an integer support strength from 0 to 100. **Independent check G** reads the opposite display order in a separate session under a different prompt. It never sees V's choice or strength. Map G back to V's coordinates. Rank a V decision by +(1 + G strength) for agreement and −(1 + G strength) for disagreement. G cannot correct V. The selector can keep V or issue UNKNOWN. The offset distinguishes agreement and disagreement even at zero. These are ordinal scores, not calibrated probabilities.
* Both models use independent hosted calls via Codex with medium reasoning effort. Each edits its own instructions. New calls use anonymous PNGs. An editor sees only its own model's pooled development summaries, the fixed task, and previous text. Model weights, inputs, output parser, split, score, regression rule and ranking code remain fixed. Changes replace the prompt and skill for each role. The two orders together use four reader calls per participant and version.
* Begin with V0/G0, then make three sequential edits per model. Each round measures forced-direction losses, gains, double errors, order consistency, false acceptance, lost correct responses, and selective errors compared with the seed and prior round. All rounds supply feedback, including failures. For the challenger, select V from rounds 1–3 by fewest development direction failures, then fewest double errors, then fewest correct-to-wrong regressions against V0, then earliest. For that V select G from rounds 1–3 by lowest expected errors at 18/24, then by summed risks at 12, 16 and 20, then earliest. An invalid direction counts as a failure. An invalid check is ranked below every valid check.
* Freeze one challenger for each model before evaluating its validation outcomes. **Regression check** on 12 validation participants only. Promote the challenger if it has no malformed role outputs, saves at least one expected error at 18/24, and loses at most one net correct forced choice at 24/24 versus the seed. Otherwise both roles revert to the seed. No second attempt or threshold selection on validation. This is a small-sample engineering guard, not a statistical guarantee.
* Evaluate the frozen seed, challenger and guarded selection on the same 36 people. Also swap only one role at a time, rank by V's self score alone, random thinning, binary V/G agreement, and agreement with V's own reversed view. Keep a matched set of these last controls for the challenger as well as the guarded variant. Reuse archived Baseline, Cue, Direct 2 and SafeSkill 2 replies. Those methods have no graded strength. Uniformly thin existing directional replies without filling in abstentions. Also score archived baseline decisions by support from the reverse English response or by all four original presentations. Different methods have different call budgets.
* The primary outcome is **errors among the 54 retained decisions out of 72 (75%)**, guarded minus seed, for each reader. Secondary operating points are 36, 48, 60 and 72 retained. Compute the expected errors under uniform selection within the cutoff tie, with the exact number retained. Separately show a hard example using ascending SHA-256 of `20261230|<id>` inside ties. When fewer than k responses have directions, the operating point is unavailable. Show how many resamples remain feasible. The paired delta file reports proportions. Multiply differences and interval limits by k for expected counts, or by 100 for percentage points.
* Use 10,000 paired bootstrap samples of 36 people, seed 20261230, retaining both orders and reranking within each sample. Report percentile 95% intervals conditional on frozen predictions. A rollback identical to the seed is a structural zero. Estimates do not cover model stochasticity or policy search. Multiple comparisons are descriptive.
* Also transfer the 18th validation score and tie acceptance fraction to evaluation without re-ranking by its cohort size. Show actual expected coverage and risk separately. This checks how a validation rule travels. Top-k selection itself requires a batch.

## Data handling

The previous archive remains unchanged. Additional requests, responses, exact hard decisions and the private review page live under the ignored `rsi04/` directory. The public repository retains code, prompts, aggregate results and diagnostics. See [data terms](DATA.md) for original contributors, restrictions and the processing used in this study. This research exercise does not establish clinical safety.

## Additional frozen diagnostics

During seed development, before the first revision and before computing any new validation or evaluation scores, we added a low-cost transfer check. Apply the guarded G scores to the archived English Baseline, Direct 2 and SafeSkill 2 choices. Recompute agreement relative to each old direction and preserve every prior abstention. Compare each such ranking to uniform thinning on the identical directional pool. This isolates the effect of adding a check to an existing reader, with one additional check per view. It does not affect candidate selection.

## Reading the results

Each method produces a direction or an existing abstention and a score. At 75% coverage we keep 54 of 72 view-level decisions. For instance, if 51 responses exceed the cutoff and six tie at it, three places remain. Each tie contributes half of its error indicator to the expected error count. The retained count is exactly 54 in every realization. The hard example in the CSV is one deterministic selection. It can differ from the tie average.

| Method | Proposed direction | Ranking signal |
|---|---|---|
| `seed` | V0 | G0, reverse display |
| `challenger` | Development-selected V | Development-selected G |
| `guarded` | The pair that passed validation or the seed | Same rule as above |
| `vision_only_edit` | Selected V | G0 |
| `check_only_edit` | V0 | Selected G |
| `random` | Guarded V | All directional decisions tie |
| `self` | Guarded V | Its own support strength |
| `swap` | Guarded V | Binary agreement with a second V read in reverse |
| `agreement` | Guarded V | Binary agreement with G, ignoring strength |
| `challenger_*` | Challenger V | Same four controls on that V |
| `old_baseline`, `old_cue`, `old_direct2`, `old_safe2` | Archived English reply | Uniformly thin its directional answers |
| `old_swap`, `old_votes` | Archived baseline | Reverse agreement or count of supporting votes out of four bilingual views |
| `old_*_checked` | Corresponding archived reply | Guarded G, preserving old UNKNOWN |

The self and random rules need one read per decision. V plus G uses two, as does a reverse-view check in isolation. On a two-order block, the V-only swap rule can reuse both V reads while V plus G takes four reads. The archived four-vote method draws on both languages and both orders. All computations on saved responses incur zero additional inference. At 100% coverage, every method with the same V and no malformed predictions must make exactly the same mistakes.

## Offline use and explicit opt-in

Run from the project root. A public checkout supports the following offline commands. The audit checks consistency between the published files. The tests exercise the full loop using synthetic reader and editor records. The status command does not send requests.

```sh
python3 -B -m harness.dual_audit
python3 -B -m unittest discover -s tests -q
python3 -B -m harness.dual_run
```

The private archive additionally supports a full rebuild check of the paired study. This checks old reply hashes, all stage plans, feedback, eligibility decisions, evaluation tables and the local review file. It does not require hosted access.

```sh
python3 -B -m harness.dual_eval --check-public
```

A new run requires prepared WMH inputs, the archived comparison arms from experiment 03 or a fresh instance of that study, and a configured hosted account. See [data conditions](DATA.md) before sending research imagery. A complete fresh paired run requests 1,152 image readings plus six editor responses. The previous experiment has a separate inference budget. Only the following live opt-in sends requests for experiment 04. It may consume substantial quota.

```sh
python3 -B -m harness.dual_run --send-to-codex
python3 -B -m harness.dual_eval
```

Use `--until dev` or `--until validation` with the runner to stop at a phase boundary. A completed cache is verified and reused. A pending submission blocks automatic retries. Review the original state before recovery. The historical publication is specific to one run. A different hosted trajectory is expected to change its results and will not pass a byte comparison against the historical report.
