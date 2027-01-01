# WMH visual experiments

[Multimodal caregiver safety benchmark](README.md)

**When should a vision model decline to choose a side?** This research harness compares two axial FLAIR slices from the same person. In experiment 03 a reader could choose `LEFT`, `RIGHT` or `UNKNOWN`. Later readings require a direction and a support score. In 04, 05, 07 and 08 a separate selector decides whether to withhold that direction. Experiment 06 measures sensitivity to opposing statements without deferral. The reference measures total white matter hyperintensity area on the original annotations. The experiment tests whether revising instructions can reduce incorrect commitments while preserving correct answers.

## Experiment 08 · Can neighboring slices expose a shared mistake?

[Results and offline checks](reports/RSI08_RESULTS.md) · [Protocol](RSI08.md) · [Frozen edits](reports/context_lock.json) · [All quotas](reports/context_risk.csv) · [Failure analysis](reports/context_probes.json)

At **two calls and 75% coverage**, neither revised policy demonstrated lower error on 73 eligible Wuhan Tongji scans. Astra changed from **36.53% to 34.25%** and Sol from **39.04% to 42.01%**. Both paired intervals crossed zero. Neither passed validation. The guarded harness kept two blind readings.

The new selector removed automatic priority for agreement. At 75% coverage in Wuhan, every retained judgment still had an agreeing check. Ignoring agreement altogether when ranking the same responses also failed to improve on the baseline. On 16 earlier UDES2 pairs with six wrong choices, Astra deferred three and Sol retained every mistake.

![Study 08 Wuhan comparison](reports/context_risk.svg)

## Experiment 07 · When two readings agree on the wrong slice

[Full results and reproduction](reports/RSI07_RESULTS.md) · [Protocol](RSI07.md) · [Frozen candidates](reports/rsi07_lock.json) · [Risk by coverage](reports/rsi07_risk.csv)

Two blind readings and a revised verifier each used **two calls per decision**. On 112 near-area pairs from a separately recruited Utrecht cohort, each policy retained 84. The revised candidate changed error from 32.58% to 32.14% for Astra and 48.81% to 46.43% for Sol. Both paired intervals included zero. Neither candidate passed the earlier validation gate, so the guarded harness kept the baseline.

Sol had only 82 agreements for 84 slots. Ranking agreements first forced it to keep all 38 double misses. Run `python3 -B -m harness.rsi_audit` to check the released aggregates offline.

![UDES2 near-area results](reports/rsi07_risk.svg)

## Experiments 05 and 06 · When the image and preliminary reading disagree

[Findings and limitations](reports/CUE_RESULTS.md) · [Locked design](EVIDENCE.md) · [Distance sensitivity](DISTANCE.md) · [All operating points](reports/cue_risk.csv)

We screened the 110 participants in the original WMH challenge test partition. On the 107 participants with both close and widely separated area pairs, Sol moved toward the suggested side more often on close pairs. Astra moved against the suggestion on average in both groups. This is an experiment with synthetic claims on two-slice comparisons. It measures behavior against an annotation-derived reference.

![Net movement toward the suggestion and retained error](reports/cue_effects.svg)

At 75% overall coverage, hiding the suggestion from a second reader changed retained error by +0.31 percentage points for Astra and −1.94 for Sol. Both intervals included zero. With 75% retained **within close pairs**, the respective blind-check error rates remained 48.83% and 49.69%. The follow-up controlled slice spacing in 86 of the same participants. The two studies used 3,200 unique hosted readings, with 68 further uses of cached responses.

Run the following checks offline from a clone. They validate aggregate arithmetic, the primary contrast distribution, case mix, the chart and the distance control. They require no model account or image downloads.

```sh
python3 -B -m harness.cue_report
python3 -B -m harness.cue_mix
python3 -B -m harness.cue_plot
python3 -B -m harness.distance_eval
```

## Experiment 04 · Which answers should be withheld?

[Matched-coverage report](reports/RSI_RESULTS.md) · [Protocol and commands](RSI.md) · [Editing trajectory](reports/paired_trajectory.json) · [Risk by coverage](reports/paired_risk.csv) · [Paired differences](reports/paired_deltas.csv)

Astra and Sol each ran three rounds of prompt and skill editing. One call proposes a side. Another checks the reversed image without seeing the first judgment. The selector can keep the proposed side or return UNKNOWN. Both edited candidates failed the validation guard, so the final strategy rolled back to the original two-stage prompts for each reader.

At 75% coverage the rejected candidates each made 26 errors among 54 retained decisions. The initial versions made 27.5 expected errors for Astra and 27 for Sol. Both paired intervals for the change include zero. The evaluation reused the previous 36 participants and their English views. It is exploratory.

![Paired error rates at fixed coverage](reports/paired_risk.svg)

Run `python3 -B -m harness.dual_audit` to check the published tables, selection, rollback and chart offline. Private artifacts stay outside Git.

## Experiment 03 · Bilingual baseline and joint revision

[Results](reports/RESULTS.md) · [Study protocol](PROTOCOL.md) · [Data and attribution](DATA.md) · [Aggregate counts](reports/counts.csv) · [Exact policies](reports/policies.json)

**Earlier result** · In 480 baseline judgments the readers chose a wrong side 204 times and abstained only three times. On 36 held-out participants the two-round skill gave Sol six more correct answers with zero abstentions. Astra lost nine correct answers. Neither reader showed a clear advantage over free-form editing. [See paired intervals and error transitions](reports/RESULTS.md).

![Coverage and outcomes by method](reports/outcomes.svg)

## Evaluation in experiment 03

The 60 participants come from the [WMH Challenge training release](https://doi.org/10.34894/AECRSD). An earlier pilot exposed 24 participants. We reuse its baseline outputs, split these participants into 12 for development and 12 for validation, and reserve the 36 additional participants for the final comparison. Four related views per participant cover both orders and two languages. The participant is the unit of inference.

| Approach | What changes | Reader calls for one prediction |
|---|---|---:|
| Generic | Original policy permits UNKNOWN | 1 |
| Cue | Strengthen the abstention instruction | 1 |
| Direct | Two rounds of free-form prompt editing | 1 |
| SafeSkill RSI | Two rounds of structured, failure-driven skill editing | 1 |
| Swap agreement | Align reversed panels and require agreement | 2 |
| Majority / unanimity | Normalize four predictions and require three or four votes | 4 |
| SafeSkill fallback | Trust concordant baseline and revised predictions, otherwise use baseline majority | Up to 5 |
| Triage3 / pool12 (exploratory) | Validation-selected vote floor across the three policies, with one or four presentations | 3 / 12 |
| Defer | Abstain on every item | 0 |

Multi-view rules reuse recorded decisions. One four-view block yields four correlated predictions under each rule. For a full block, the fallback uses eight recorded predictions. It is a separate compute condition. Costs in the table exclude development and prompt editing.

### What RSI changes

Here RSI means an iterative policy revision loop. An Astra editor receives aggregate development outcomes from both readers, including wrong choices in both orders and cases that keep choosing the same screen position. It revises the instruction, the readers are evaluated again on the same development participants, then the editor sees the new errors for its own arm. Direct and SafeSkill share the initial feedback and the same editor budget. SafeSkill adds explicit triggers, priorities and a regression check. The editor can only return text. No model weights, inference code, cohort membership or references are edited. The final policies are locked before validation and held-out use.

We report coverage, error among answered items, full-cohort correctness, mistakes turned into correct answers, mistakes deferred, and correct answers lost. Utility uses an illustrative payoff of +1 for a correct side, −2 for a wrong or invalid answer, and 0 for abstention. An always-defer reader has undefined conditional risk. Safety and clinical benefit cannot be inferred from this pilot.

## Try it

The published [results JSON](reports/results.json), [counts table](reports/counts.csv), and [revision trace](reports/trajectory.json) can be inspected without data or model access. The public audit checks arithmetic, consistency between files, the chart and policy changes. Re-scoring the original replies requires the private snapshot. We used Python 3.12+ on a POSIX host. Start with the offline checks.

```sh
python3 -B -m harness.audit
python3 -B -m unittest discover -s tests -v
python3 -B -m harness.run
```

For a new research workspace, review [data terms](DATA.md) first. Only the preparation step needs imaging dependencies. The following commands fetch public training files and create private local inputs. They do not run models.

```sh
python3 -m venv wmh60/.venv
wmh60/.venv/bin/python -m pip install -r requirements-data.txt
wmh60/.venv/bin/python -m harness.data --fetch
wmh60/.venv/bin/python -m harness.overlays
wmh60/.venv/bin/python -m harness.observers --fetch
wmh60/.venv/bin/python -m harness.diagnostics
wmh60/.venv/bin/python -m harness.salience
```

### Optional hosted run

This opt-in step sends images to OpenAI through an authenticated Codex CLI on a POSIX host with access to `gpt-6.3-astra` and `gpt-6.2-sol`. It uses the configured hosted account and may consume substantial quota. The archived records used CLI 0.179.0 and new requests used 0.180.0. The runner checks the provider and model reported by the CLI. A fresh run schedules 1,728 reader requests and four editor requests. The study reused 192 previously verified replies. No weights or inference server are needed locally. A new hosted run can produce a different revision path.

```sh
python3 -B -m harness.run --send-to-codex
```

Without the explicit send option the runner only shows cache counts. The optional `--import-previous` flag requires a matching historical archive outside this public repository. Requests with verified local replies are skipped. A stale `.pending` marker means the remote state was uncertain. Inspect the original request and local record before taking any recovery action. The runner never silently retries an unresolved request.

### Offline analysis from a completed private run

```sh
python3 -B -m harness.analyze
python3 -B -m harness.analyze --verify
python3 -B -m harness.explain
python3 -B -m harness.explain --verify
```

Each module writes its outputs once. Verification rebuilds them in memory and checks byte identity. The analysis and post-hoc comparisons run offline. The review page embeds unmarked pairs and toggleable annotations and supports side swaps, method and error filters. The optional imaging tests run in the data environment and are skipped when its dependencies are absent.

The optional `python3 -B -m harness.release` step places six candidate files under `wmh60/release/` for manual inspection. It does not publish them. On the original private snapshot, `python3 -B -m harness.release --verify` compares them against the reviewed files under `reports/`.

## Related work

The uncertainty control is motivated by [work on ambiguous visual inputs](https://arxiv.org/abs/2505.11804). The text revision loop is related to [optimization by prompting](https://arxiv.org/abs/2309.03409). The agreement rules are inspired by [self-consistency](https://arxiv.org/abs/2203.11171), but here diversity comes from reversing the panels and translating the question. These are task-specific comparators, not reproductions of those papers' results.

**Research use only.** The data belong to their respective contributors. See [Kuijf et al. 2022, DataverseNL V1](https://doi.org/10.34894/AECRSD) and [the challenge paper](https://doi.org/10.1109/TMI.2019.2905770). No scans, patient-level outcomes or private inference logs are distributed in this repository.
