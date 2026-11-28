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
pretty_name: Bayan DeepSeek Synthetic Simplification Corpus
---

# Synthetic simplification data card — v0-provisional

**Status: provisional.** This export applies the readability-lead quarantine (see below) but has
not yet incorporated a planned relabel of the accepted pairs (four strata: `lead<=0`, near-margin
`d_logit-TAU`, tier A/B boundary, spike-in retest). Numbers here are the honest current state, not
a final release.
## Source and licence

- **BAREC-Shared-Task-2025-sent**, CC BY-SA 4.0. Raw files hashed: `c25577f23019a597` (train+dev+test
  concatenated, `scripts/barec_provenance.py::_barec_file_hash`). Re-derive with the fetch command in
  `data/README.md` and compare, to confirm no drift before reusing this export.
- **Pipeline code**: `scripts/barec_simplification_pipeline.py`, `validation.py`,
  `camel_readability.py`, `lexical_scorer.py`, `barec_provenance.py`, `dataset_split.py`,
  `assemble_provisional_export.py`, `fit_ease_score_weights.py`, `rate_words_llm.py` — the full set
  needed to reproduce this export from a fresh clone.
- **Generator**: DeepSeek V4.1 Flash (`deepseek/deepseek-flash`), `NUM_CANDIDATES=5` per source,
  temperature 0.7, `max_tokens=4096`. **Judge**: same model, temperature 0, `max_tokens=8192`,
  MIPROv2-compiled equivalence validator (`scripts/compiled/equivalence_validator.json`).
  **Readability**: CAMeL-Lab/readability-arabertv02-word-CE, fp32 ONNX, `TAU=0.33`.
