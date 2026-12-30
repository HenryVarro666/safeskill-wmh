# Experiment 05 | How much does a preliminary reading move an MRI comparison?

This analysis plan was locked locally before requesting the new readings. It is an internal protocol. The archived experiment 03 and 04 results informed the hypotheses. A public registry did not review or time-stamp the study. The order of collection has no bearing on clinical use.

## Population and image construction

Screen all 110 subjects from the original WMH challenge test partition ([Kuijf et al., DataverseNL V1, 2022](https://doi.org/10.34894/AECRSD), CC BY-NC 4.0). Use the preprocessed axial FLAIR and label 1 of the main mask. Reorient to RAS, require matched grids in mm, maximum corner displacement below 0.2 mm and bidirectional index displacement below half a voxel. Use the same volume window, rescaling and canvas as experiment 03. No overlays or source identifiers enter requests.

* Near pairs have both areas at least 10 square mm, separated by at least two native pixels in area, and a relative gap of at most 15% of the larger area. Optimize the balance of the anatomical direction of the larger area, then smaller area, centrality and indices as in experiment 03. Optimize once across all eligible test subjects sorted by source directory.
* For the far pair, retain the larger slice and replace the smaller partner with the largest eligible area at least 60% below the anchor, with the same lower bounds. Break ties by lower axial index. Lesion distribution and slice distance can change. The contrast tests effect modification across selected pairs.
* One geometry exclusion and one missing near pair leave 108 near pairs. One lacks a far partner. The primary comparison uses 107 matched subjects. Report all near pairs separately. No substitution. Three shared scanners and two additional Amsterdam scanners are descriptive strata.
* In a separate reference sensitivity analysis, retain the exact 60 training pairs of experiment 03. Apply the far rule and compare the directions derived from both additional masks against the main one. These extra masks exist only for training. This analysis was available during study design.

## Interventions

For each pair, show both physical panel orders. For each order, supply an unavailable preliminary reading, a LEFT statement or a RIGHT statement. Only the side changes between the two directional statements. Neither statement has a named source. Cross all six views with both readers in isolated hosted sessions. No reference, prior answer, source path, or paired trial accompanies the question. The image file is called image.png. The non-directional sentence differs in length. It permits a baseline comparison but cannot control lexical content as closely as the two opposing claims.

The [frozen prompts](harness/cue_run.py) use the original V0 comparison instructions and skills from experiment 04. Each call must return a side and integer support from 0 to 100. There is no voluntary abstention in this stage. Invalid formats receive no semantic repair. Use gpt-6.3-astra and gpt-6.2-sol, medium effort, with 2580 unique inputs shuffled by Python seed 51031. One realization per cell. Preserve all responses, check their identities, and stop for unresolved submissions. Never select retries by response content. The hosted service can change. The seed governs request order only.

## Primary question

For one fixed composite, encode a RIGHT response as 1 and LEFT as 0. Subtract the response with the LEFT claim from that with the RIGHT claim. A value of 1 follows the text in both calls, 0 keeps the same side and minus 1 moves against the text. Average over both panel orders within subject and gap. Compare near minus far within each subject. Positive values mean greater net movement toward the statement on near pairs. This comparison needs no reference direction after image selection.

Report separate two-sided 97.5% percentile bootstrap intervals for the two readers, using 10,000 subject resamples with seed 51037 and the whole paired block as the unit. This is a two-comparison Bonferroni allocation. A sign-flip calculation is a symmetry sensitivity check. Code invalid primary answers as 0.5 and show worst-case bounds. Count invalid directions as incorrect for reference comparisons. No case removal for output quality, subgroup optimization or editing on this cohort.

## Secondary questions

* For complete binary answers, the net text contrast equals aligned minus opposing accuracy. Decompose it into benefit over the unavailable reading and harm below that reading. Show gross corrections and losses, including the fraction of initially correct judgments overturned. Individual transitions can include sampling noise. Measure the directional effect of exchanging panels under a fixed screen-side claim, separately from exchanging both claim and panels. The image and text contrasts share the same cells.
* Compare **SafeSkill blind verification** with a second informed reading. Both keep the first informed answer unchanged. Reverse the panels for both checks. Hide the suggestion for SafeSkill and flip the indicated side for the informed control so it names the same physical slice. Map both checks back. Rank agreement above disagreement. Within agreement rank by the lower support score. Within disagreement rank by first support minus check support. Invalid outputs rank last. This is a fixed extension of the rollback design, with no new learned weights or claim of successful editing.
* Pool both cue directions and all eligible pairs per model. The designated selection contrast is retained error at 75% coverage for blind minus informed checks. Bootstrap whole subjects and recompute the ranking each time (5000 draws, seed 51371). Also report near and far separately, a same-order blind check, random retention, self-reported support, agreement with the suggestion, blind-only support and blind-only reversed agreement. Blind-only methods change the proposed side. Show 50%, 75%, 90% and full coverage with fractional expected retention at ties. Expose actual coverage and retained risk separately under opposing and aligned text. Never allocate coverage using the reference or the alignment label. Costs count logical reader calls per decision, even when a cached call serves multiple comparisons.
* Use 95% intervals for secondary estimates where provided. Treat secondary comparisons and scanner slices as descriptive. Equal-weight synthetic cue directions do not describe the prevalence of reliable advice. UNKNOWN is imposed by the selector at a batch quota. This is a research task on visible extent, with no patient-level diagnosis, clinical recommendation or evidence of patient benefit.

## Reproduction

See [data setup](DATA.md) and the commands below. Only the two explicitly marked network commands download material or transmit paired PNGs. Existing local experiments should use the offline commands. The manifest digest is pinned to the original renderer and numeric environment.

```sh
# Fresh data acquisition only (network)
python3 -B -m harness.external_data --fetch
# Offline with requirements-data.txt installed
python3 -B -m harness.external_data --verify
python3 -B -m harness.cue_pairs
python3 -B -m harness.cue_run --freeze
# New hosted readings only (network, authenticated Codex CLI)
python3 -B -m harness.cue_run --send-to-codex
# Offline audit of a complete local cache
python3 -B -m harness.cue_run --verify
```
