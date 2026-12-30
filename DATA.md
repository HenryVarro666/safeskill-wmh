# Data provenance and boundaries

This project uses both released partitions of Kuijf et al. (2022), [Data of the White Matter Hyperintensity (WMH) Segmentation Challenge, V1](https://doi.org/10.34894/AECRSD), DataverseNL. The [dataset landing page](https://dataverse.nl/dataset.xhtml?persistentId=doi:10.34894/AECRSD) provides the access conditions and the [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) license. Consult those terms before use. The [challenge paper](https://doi.org/10.1109/TMI.2019.2905770) describes the underlying segmentation task. This repository evaluates a derived slice comparison task. Experiments 03 and 04 used the training partition. Experiment 05 uses the original test partition to evaluate responses to synthetic statements. The results do not measure official segmentation performance.

No scans, annotations, individual replies, case-level outcome tables or rendered review pages are included here. The public catalog lists the release's training-file identifiers and published checksums. Use the data only within your permissions. The optional live path sends individual research PNGs to a hosted provider. Keep restricted or identifiable data out of that path.

## Experiment 05

[The locked plan](EVIDENCE.md) describes selection in the original challenge test partition. The 2022 [release description](https://b2find.eudat.eu/dataset/12e7d6de-278d-59e4-b68a-c2516fecbb03) includes the formerly held-out images and annotations. The [release guide](https://dataverse.nl/api/access/datafile/326371) preserves historical competition instructions and flags them as potentially outdated. Consult the V1 metadata and the terms applicable to the intended processing, especially before hosted transfer or redistribution. The public release alone cannot establish institutional review status.

We screened all 110 test participants from five scanners. One exceeded the 0.2 mm geometry tolerance and one had no eligible near pair. Of the remaining 108, one lacked a far partner using the same larger slice. The 107 complete cases support the within-person comparison. The extra Amsterdam scanners contribute 19 of these cases. Only the 60 training subjects have extra O3 and O4 annotations. The [paired reference audit](reports/reference_gap.json) uses those training annotations and the historical near pairs. It cannot directly validate the test references.

The near and far pairs differ in anatomy as well as area. In the matched set the median separation changes from one slice to six. The larger slice is superior to the smaller slice in 75 of the 107 far pairs. Reversing the display balances screen position. It leaves the anatomy unchanged.

## Training selection and display

1. Resolve the three centers from the public V1 release. Verify file checksums. Load the 60 preprocessed FLAIR volumes and primary masks, as well as the additional O3 and O4 annotations for sensitivity analyses. Reorient to RAS. Check dimensions, units, geometry and finite pixel values. The [release guide](https://dataverse.nl/api/access/datafile/326371) describes label 1 as WMH in the primary masks. Other labels do not enter the area calculation.
2. Compute native axial area as the label-1 pixel count times the magnitude of the cross product of the in-plane affine vectors. Ignore the scaled image when scoring. Enumerate same-person pairs with both areas at least 10 mm², a difference of at least two native pixels, and a relative difference up to 15% of the larger area.
3. The first eight numerical training IDs at each center form the historical cohort. Preserve that group's selection. Optimize the other 12 per center separately. Within each cohort, minimize the imbalance in which anatomical level has larger area, maximize the sum of the smaller areas, prefer central slices, then break ties deterministically. This favors cases with appreciable lesions. Masks define the task, so it cannot estimate performance on an unscreened cohort.
4. Display both slices using the same within-volume intensity window and physical scale. Each panel is centered on a 384 × 384 canvas. Concatenate two panels. The model sees just the image, question and policy. It does not receive the annotated overlay, subject ID, area, slice index or feedback. Use both orders and both languages in independent sessions.
5. For the review page only, render the primary mask in red via nearest-neighbor interpolation. On four pairs this changes the visual ordering of colored pixel counts. The stored reference is always computed on native pixels. The private report includes a sensitivity check omitting these pairs.
6. In two of the 36 new cases, maximum corner disagreement exceeds the historical 0.01 mm tolerance. For the extension we require less than 0.2 mm at all corners **and** less than 0.5 voxel in each index coordinate under the forward and inverse transforms. The maximum absolute deviations for those two scans are approximately 0.145 and 0.015 voxel. The nearest index remains the same. No mask was resampled for scoring.

## Extra annotations

For each selected pair, use the same axial indices in the two extra masks and derive the larger side by native label-1 area. Keep all three directions separately. These are calculated comparisons of human markings, not people answering the displayed question. Across 60 pairs, both extra directions match the primary reference on 22, one matches on 25, and neither matches on 13. No extra comparison is tied. These differences are especially relevant because selected areas were deliberately close under the primary mask. O3 and O4 never determine the prompt, selected pair, policy edit or primary outcome.

## Local artifacts

| Directory under `wmh60/` | Contents |
|---|---|
| `raw/`, `observers/` | Checksum-verified numeric inputs and dataset metadata |
| `images/`, `overlays/` | Unmarked input pairs and separate review layers |
| `items.jsonl`, `screening.json` | Selection details and bilingual items |
| `observer_checks.json`, `diagnostics.json` | Native reference comparisons and diagnostic strata |
| `plans/`, `edits/` | Frozen prompts, request hashes, editor inputs and revised skills |
| `results/` | One client record per direct prediction |
| `private/` | Derived row-level results for offline inspection |
| `aggregate/` | Full local statistics, including small diagnostic subsets |
| `release/` | Reduced aggregate tables and policies for manual review |

The repository uses an allowlist for public files. Check staged content before publishing. Keep all clinical data outside public paths.

The public release omits geometry and display subsets, the entire largest-component breakdown and detailed anatomical strata. Proxy, area-gap and annotation subgroups report wrong decisions per total views only. This avoids linking rare abstentions across subgroup tables. Publishing both a total and a subtotal can expose a small group through subtraction. The checks reduce this risk but do not provide a formal privacy guarantee. The imaging data license applies to the original research data. No additional license for the code has been assigned.

## Paired follow-up

[Experiment 04](RSI.md) reuses the same English display orders. All new prompts, responses, guard decisions, per-view scores and the review page remain under the ignored `rsi04/` directory. The four numeric and graphic outputs for public review contain aggregated data and policy text. The local follow-up ZIP includes original paired image inputs, review overlays, historical response records and the new run. It excludes the larger source volumes, which remain in the earlier local study archive. The private archive is sufficient for offline re-scoring.
