---
language:
- ar
license: cc-by-sa-4.0
license_name: cc-by-sa-4.0
license_link: https://creativecommons.org/licenses/by-sa/4.0/
task_categories:
- text-generation
tags:
- arabic
- text-simplification
- dyslexia
- synthetic-data
- barec
size_categories:
- 10K<n<100K
pretty_name: Bayan Synthetic Simplification Corpus
---

# Synthetic simplification data card — v1

> **Versions.** `main` and the `v1` tag hold v1 (Gemma 4 31B generator, Qwen3.8 27B judge). The previous
> DeepSeek release is kept at the `v0` tag: `load_dataset("Congi-libya/bayan-simplification-corpus", revision="v0")`.
> A full v0 vs v1 comparison is in [Cogni-Libya/Bayan#45](https://github.com/Cogni-Libya/Bayan/pull/45).
> Paths under `scripts/` and `docs/` refer to the [Bayan repository](https://github.com/Cogni-Libya/Bayan);
> paths under `data/processed/` are the project's working files and are not part of this dataset.
## What changed from v0 (changelog)

| | v0 (DeepSeek) | v1 |
|---|---|---|
| Source pool | ~20% stratified sample of the hard band | the **whole** non-test hard band (23,221 sources) |
| Generator | DeepSeek V4.1 Flash | Gemma 4 31B (`google/gemma-4-31B-it-qat-w4a16-ct`) |
| Judge | DeepSeek V4.1 Flash (same model as the generator) | Qwen3.8 27B (`RedHatAI/Qwen3.8-27B-INT4`), a different model family |
| Meaning threshold | 0.70 | **0.85** (tier A only); the new judge was recalibrated and 0.75 is its floor (below) |
| Readability gate | P(easy) rise ≥ 0.33 logit | **hardest-sentence CAMeL lead ≥ 2.0 levels** (below) |
1. **Routing.** Only non-test BAREC level 3–4 sentences of more than 5 words that are not protected reach
   the generator.
2. **Generation.** Gemma 4 writes 5 candidates per source (`SimplifyToEasyArabic` + `STRONG_SIMPLIFICATION`
   prompt). The prompt states the #44 rules: keep MCQ options, copy verses, keep honorifics, end a cut-off
