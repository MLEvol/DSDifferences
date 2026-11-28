The `_*` is resolved to either `_gemini` or `_gpt`, depending on the model that verified (in case of real-world ) or genearted (synthetic) the exmaple. We used GPT-5 and Gemini 3.1 Pro Preview with their respective high reasoning settings.
* **Manual Filtering:** Real-world candidates were manually filtered to ensure they met the strict definition of a "paper-code discrepancy" (excluding bugs and hyperparameter mismatches).
* **LLM Verification:** All manually filtered discrepancies were validated by GPT-5, which checked for the existence of the discrepancy given the original paper and code.
* **Standardized Phrasing:** GPT-5 and Gemini 3.1 Pro generated standardized descriptions for all discrepancies to ensure a consistent format and level of verbosity.

#### Who are the annotators?

The annotation pipeline involved a combination of automated LLMs (Qwen3, GPT-5, Gemini 3.1 Pro) and human verification by the dataset authors.
