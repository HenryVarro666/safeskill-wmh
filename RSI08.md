# Study 08 | Can adjacent slices help with shared mistakes?

## Locked question

Test a nominated two-call policy against two pure visual readings with identical prompts at **75% coverage within near pairs**, separately for Astra and Sol. Use the WMH data released by the Wuhan Tongji group as a new center, subject to availability of analyzable expert masks. The prior centers were Utrecht, Amsterdam and Singapore. Use no external predictions in development. Keep each center separate. A small independent sample supports an imprecise estimate.

A decision always uses a fixed first reading V from the 07 protocol and one blind, reversed verification G. The selector either answers V or emits UNKNOWN. No direction repair. No claims about spontaneous abstention. Use only the hosted models and medium effort, with no tool use or answer retries. Score an invalid first answer as an error. Rank invalid inputs to a selector last. Map every check to first-display coordinates.

## Images and peers

Use one near pair per subject. Reuse the 07 directions, orders and first and second blind responses for 108 challenge and 112 UDES2 subjects. Challenge dev has 60 people and validation has 48. Both sets were previously examined. Reuse the previous nominated UDES2 checks to define the 16 pairs with six wrong directions across the two models. These 16 cases motivated the design and are a fixed diagnostic subset. Never compute the quota on those cases alone. Do not pass them to an editor or use them for nomination.

The intervention adds new visual observations from the same FLAIR acquisition. The two original target slices appear across the top. Middle and bottom show the immediate inferior and superior planes of each column. The observer should estimate WMH on the top only. Keep the window, scale, field of view and target pixels the same across checks. Adjacent targets may repeat as neighbors. Count distinct extra planes and examine this overlap. The neighbors are correlated with the targets. Neither a new acquisition nor a second expert is implied. The geometry-only UDES2 anterior mask extends through index 9 for context. Use no reference mask to construct these images.

At the external site use the released union of WMH without other lesions as the primary target and the observer intersection on the **same** slices as a sensitivity check. Include all available subjects with a valid FLAIR and matching grids, visible context on both sides, and two native axial mask areas each at least 10 square mm, separated by at least two pixels and at most 15% of the larger area. Use the previous balanced selection (minimize imbalance of anatomical direction, maximize smaller area, prefer central slices, then index). Alternate initial order after shuffling sorted eligible identifiers with Python Random seed 81057, independent of the answer. Report all exclusions. Treat an intersection tie as indeterminate and report sensitivity among nonties. No tuning by external results or reference stability.

## Revision and selection

Each reader independently edits its verification prompt and skill for three rounds. Supply only its earlier instructions and aggregate challenge development statistics. Keep the instructions for the first reading, input geometry, exact reply format and metrics fixed. The revised check supplies a forced direction, strength t and boundary uncertainty u (both integer 0 to 100). Let s be V strength and sign be +1 if G supports V and −1 otherwise. No candidate awards a fixed agreement bonus, blocks disagreements or reserves slots for agreements. Rank by one of the following continuous scores, largest first.

1. Signed evidence, s + sign × t − u.
2. Boundary evidence, s − 2u.
3. Strength and boundary, s + t − 2u.

An agreement may rank below a disagreement under every rule. Agreement-first ranks remain only in the historical comparator. Choose by lexicographically minimizing invalid checks, expected errors retained at 75%, retained weight of **fixed original** double misses, average risk at 50%, 75% and 90%, rule index and round index. Validate the nominated policy once. Promotion requires valid readings, at least one fewer expected error at 75%, no increase in original retained double misses, and no increase in mean risk over the three quotas. Otherwise guard by retaining the old baseline. Test the nomination regardless of the gate. Freeze both candidates and the new-center input hashes before external inference.

## Comparisons and uncertainty

The baseline is experiment 07 two-blind joint ranking. For the UDES2 replay and external test, add a target-only control using the identical revised prompt, format and ranking with lower rows absent. A score-only control uses old blind readings with 100 minus second strength substituted for missing uncertainty. Include first strength alone, the guarded policy and a descriptive ranking without an uncertainty penalty. The four distinct calls per model and pair are V, blind G, context G and target-only G. A deployed policy would use only V and one G. Number of calls is matched, image size, information and token cost can differ. Track incorrect weight removed/added and correct weight lost/recovered. For the 16, distinguish a new contrary check from actual deferral, and count wrong checks retained with full or fractional weight.

Rank within cohort at 50%, 75%, 90% and 100%, assigning uniform expected weights at ties and fractional quotas. At 75%, draw subjects with replacement 10,000 times with seed 81071, rerank and calculate paired differences for each reader. A negative candidate-minus-blind difference favors revision. Require a two-sided 97.5% percentile interval wholly below zero to claim lower risk per reader (two readers). Treat all other intervals as descriptive. A degenerate bootstrap cannot establish superiority. Also report the fixed validation cutoff and realized external coverage. Do not select another version on the basis of the test.

### Intake checks before any new reading

Wuhan released numbered archives with multiple scans. Deduplicate exact FLAIR copies, retain the first in source order, and do not mix the silver-only variant with the standard WMH union. The numeric codes for the agreement map require an interpretation of the color convention. If no direct numeric key is available, label the sensitivity as an assumed core (class 1) and also tabulate class 3 as the alternative. No conversion of a sensitivity result into the main endpoint. The old blind profile shown to the editors uses 100 minus support as an uncertainty proxy.
