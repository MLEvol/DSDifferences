* **Manual Filtering:** Real-world candidates were manually filtered to ensure they met the strict definition of a "paper-code discrepancy" (excluding bugs and hyperparameter mismatches).
* **LLM Verification:** All manually filtered discrepancies were validated by GPT-5, which checked for the existence of the discrepancy given the original paper and code.
* **Standardized Phrasing:** GPT-5 generated standardized descriptions for all discrepancies to ensure a consistent format and level of verbosity.

#### Who are the annotators?

The annotation pipeline involved a combination of automated LLMs (Qwen3, GPT-5) and human verification by the dataset authors.
