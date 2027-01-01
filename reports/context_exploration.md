# Study 08 | Exploratory check of the intensity pattern

Motivated by 13 of the 16 historical UDES2 pairs in which both readers chose the smaller annotated area in all three calls, we defined an exploratory comparison before any Tongji inference. It has no effect on candidate selection, the core comparison or ranking.

On the fixed 73 Tongji pairs, ask whether the smaller WMH mask has a higher mean within-mask windowed FLAIR intensity more often in cases where both readers made the same error on both blind calls than in the remaining cases. Count a tie in intensity as a non-event. Use the difference in proportions, a descriptive Newcombe 95% interval and a two-sided Fisher exact test. Report undefined comparisons for empty groups. Include local contrast using a two-pixel neighborhood, raw intensity and a six-choice grouping with the new context checks as secondary diagnostics. The endpoint tests association with an annotation-derived feature. It does not identify the mechanism of a response.

The masks enter these offline features only. No brightness measurements, labels or subject metadata are shown to a reader. The private protocol, measurement script and precomputed features are covered by the following pre-inference manifest.

```json
{
  "cohort_size": 73,
  "features_sha256": "1f306e81eca72e4cf6ae03ffbce68a42f1e36760957896682b9d6120c69fe023",
  "manifest": "3dc05c704343186e4ab6c86ca25308f87f9993edc6bb6cebf0d9144562a90a36",
  "packages": {
    "nibabel": "5.5.0",
    "numpy": "2.5.5"
  },
  "primary": "four_wrong / mean_window",
  "protocol_sha256": "f148a4c450269c832c19bd6a75de88dfd2b6aa51329184c6ebe4f7be4b705518",
  "script_sha256": "0023d6f2d3883a63390d31f82edddd4d8e6cea96dffcab0e97884fab939bf180",
  "sources_sha256": {
    "flow": "97e96fe3e15a6c9f820bbcb1b7ec4b7442360c8b615d1b8e0fbd4e6b08963abf",
    "inventory": "dd19a57ac5145646bdc1bea5f709e6c78ddf704aa1dbc8cd1a63a9c886ce7d19",
    "pairs": "725e14645b85cedb0e89238ec2e0b65e3b77fe721bd47697e5de12fb8671a98c"
  }
}
```
