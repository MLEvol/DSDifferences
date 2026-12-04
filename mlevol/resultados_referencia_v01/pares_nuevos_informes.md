# N01 · CVasNLPExperiments/Caltech101_with_background_test_google_flan_t5_xxl_mode_T_SPECIFIC_ns_100

Versión A: `1c9e93bdc43900dfe33d1f039caabccb864f3770` (1c9e93b) → versión B: `9c2b66d2fabaa8a4936df294f5c96667e3e806e6` (9c2b66d)
Modelo: qwen2.5:7b

## Respuestas a las 6 preguntas

| Elemento | Versión A | Versión B |
|---|---|---|
| fuente | — | — |
| licencia | — | — |
| formato | .parquet | .parquet |
| separador | — | — |
| split | — | ["fewshot_0_clip_tags_ViT_L_14_Attributes_ViT_L_14_text_davinci_003_clip_tags_ViT_L_14_simple_specific_rices"] |
| temporal | — | — |

## Cambios de metadatos (C100) detectados

| Elemento | Cambio | A | B | Evidencia | Archivo | Origen |
|---|---|---|---|---|---|---|
| split | Se añadió una nueva partición 'fewshot_0_clip_tags_ViT_L_14_Attributes_ViT_L_14_text_davinci_003_clip_tags_ViT_L_14_simple_specific_rices' con 100 ejemplos y 14… | — | fewshot_0_clip_tags_ViT_L_14_Attributes_ViT_L_14_text_davinci_003_clip_tags_ViT_L_14_simpl… | - splits: - name: fewshot_0_clip_tags_ViT_L_14_Attributes_ViT_L_14_text_davinci_003_clip_tags_ViT_L_14_simple_specific_r… | README.md | modelo |
| otros_metadatos | Se añadió información sobre las características del dataset (features), el tamaño de descarga (download_size) y el tamaño del conjunto de datos (dataset_size). … | — | dataset_info:   features:   - name: id     dtype: int64   - name: prompt     dtype: string… | - dataset_info: - features: - name: id   dtype: int64 - name: prompt   dtype: string - name: true_label   dtype: string … | README.md | modelo |

## Descartados por las reglas

- **fuente**: — — motivo: la evidencia no aparece en lo que cambió entre A y B
- **licencia**: — — motivo: la evidencia no aparece en lo que cambió entre A y B
- **formato**: — — motivo: la evidencia no aparece en lo que cambió entre A y B
- **separador**: — — motivo: la evidencia no aparece en lo que cambió entre A y B
- **temporal**: — — motivo: la evidencia no aparece en lo que cambió entre A y B

## Cambios que el agente considera fuera de C100

Ninguno.
# N02 · electricsheepafrica/africa-mauritius-amb-retail-outlets-f79e4584

Versión A: `5ba53af1a0a75963207d4c66287ec3f8074d9c85` (5ba53af) → versión B: `8d37dcbb3a3336ee8587b6a6ef09f349b8a78f65` (8d37dcb)
Modelo: qwen2.5:7b

## Respuestas a las 6 preguntas

| Elemento | Versión A | Versión B |
|---|---|---|
| fuente | [MDPA](https://data.govmu.org/dataset/amb-retail-outlets) | [MDPA](https://data.govmu.org/dataset/amb-retail-outlets) |
| licencia | cc-by-sa-4.0 | cc-by-sa-4.0 |
| formato | .parquet | .parquet |
| separador | — | no aplica |
| split | [train] | train: 30 filas |
| temporal | 1970 - 1970 | — |

## Cambios de metadatos (C100) detectados

| Elemento | Cambio | A | B | Evidencia | Archivo | Origen |
|---|---|---|---|---|---|---|
| tarea | Cambian las tareas declaradas; aparece tabular-classification; desaparece time-series-forecasting | task_categories: tabular-regression, time-series-forecasting | task_categories: tabular-classification, tabular-regression | cabecera YAML del README: task_categories | README.md | regla |
| configuraciones | Cambian las configuraciones (subconjuntos) declaradas: configuraciones nuevas: default | — | default | cabecera YAML del README: configs | README.md | regla |
| otros_metadatos | README.md: modificado (+40 / −39 líneas) | — | — | +30 rows - 1 Africa country - not-applicable - Repackaged by [Electric Sheep Africa](https://huggingface.co/electricshee… | README.md | regla |
| otros_metadatos | metadata/source_snapshot.json: modificado (+23 / −23 líneas) | — | — | +    "source_record_id", | metadata/source_snapshot.json | regla |

## Descartados por las reglas

- **split**: Se cambió el modo de packaging del dataset — motivo: la evidencia no aparece en lo que cambió entre A y B
- **licencia**: Se cambió el valor de la licencia — motivo: la licencia es la misma en A y B (ccbysa40); solo cambia cómo está escrita

## Cambios que el agente considera fuera de C100

Ninguno.
# N03 · gjata-legacy/ess-mai-poc-004-gcl-law0-global-continuity

Versión A: `161faac9cb423495f859f09ea8efd21845df0535` (161faac) → versión B: `5f5358a79c572a537d8c8ee9918f743761d5ecbc` (5f5358a)
Modelo: qwen2.5:7b

## Respuestas a las 6 preguntas

| Elemento | Versión A | Versión B |
|---|---|---|
| fuente | — | — |
| licencia | Apache-2.0 | Apache-2.0 |
| formato | .jsonl | .jsonl |
| separador | — | — |
| split | collection_v1.1.1 | collection_v1.1.1 |
| temporal | 2026-08-23 a 2026-09-14 | 2026-09-14 |

## Cambios de metadatos (C100) detectados

| Elemento | Cambio | A | B | Evidencia | Archivo | Origen |
|---|---|---|---|---|---|---|
| otros_metadatos | — | — | [YouTube](https://www.youtube.com/@GjataLegacy) | +[YouTube](https://www.youtube.com/@GjataLegacy) | — | modelo |
| otros_metadatos | README.md: modificado (+2 / −1 líneas) | — | — | +[TikTok](https://www.tiktok.com/@gjata_legacy) · | README.md | regla |

## Cambios que el agente considera fuera de C100

Ninguno.
# N04 · gabrielsunhyuck/maritime_IALA_dataset

Versión A: `937519bde9fed9f85c6b26ae2b615a0e55db06f1` (937519b) → versión B: `d0a4d42409cede5387783f587b6ed41e0639f7b0` (d0a4d42)
Modelo: qwen2.5:7b

## Respuestas a las 6 preguntas

| Elemento | Versión A | Versión B |
|---|---|---|
| fuente | — | — |
| licencia | mit | mit |
| formato | — | — |
| separador | — | — |
| split | train | train |
| temporal | — | — |

## Cambios de metadatos (C100) detectados

| Elemento | Cambio | A | B | Evidencia | Archivo | Origen |
|---|---|---|---|---|---|---|
| tamano_declarado | Cambia el tamaño declarado: default: filas train 27 → train 76 | — | — | cabecera YAML del README: dataset_info | README.md | regla |

## Descartados por las reglas

- **split**: Se han cambiado los tamaños y nombres de las particiones. — motivo: split solo del modelo, sin cambio de configuraciones o splits en la cabecera YAML y sin texto de particiones en la cita

## Cambios que el agente considera fuera de C100

Ninguno.
# N05 · kowndinya23/flan2021-paraphrase-held-out

Versión A: `08f27ae38d891f6f7e2c27cad5dd0b1ad3387821` (08f27ae) → versión B: `b898b5a9879c4708754e8d79afb793fdd4303184` (b898b5a)
Modelo: qwen2.5:7b

## Respuestas a las 6 preguntas

| Elemento | Versión A | Versión B |
|---|---|---|
| fuente | — | — |
| licencia | — | — |
| formato | — | .parquet |
| separador | — | — |
| split | — | train/validation |
| temporal | — | — |

## Cambios de metadatos (C100) detectados

| Elemento | Cambio | A | B | Evidencia | Archivo | Origen |
|---|---|---|---|---|---|---|
| split | Se definen nuevas particiones y se proporciona información adicional sobre ellas. | — | se añaden las particiones 'train' con 100,000 ejemplos y 167,613,225 bytes; 'validation' c… | - splits: - name: train   num_bytes: 167613225.59223446   num_examples: 100000 - name: validation   num_bytes: 16761322.… | README.md | modelo |
| configuraciones | Cambian las configuraciones (subconjuntos) declaradas: configuraciones nuevas: default | — | default | cabecera YAML del README: configs | README.md | regla |

## Descartados por las reglas

- **formato**: Los archivos de datos pasan a ser en parquet. — motivo: la evidencia no aparece en lo que cambió entre A y B

## Cambios que el agente considera fuera de C100

- **tablas_nuevas_o_eliminadas** (ambos): Se añaden dos nuevas tablas (archivos) para los split 'train' y 'validation'.
# N06 · ReubenLim/dual_arm_pack_items_in_box

Versión A: `884114a5424906d076338ee20b909d1303983905` (884114a) → versión B: `f4063795605279f8ea6fa7cd37c6d8913451f122` (f406379)
Modelo: qwen2.5:7b

## Respuestas a las 6 preguntas

| Elemento | Versión A | Versión B |
|---|---|---|
| fuente | phospho starter pack (https://robots.phospho.ai) | — |
| licencia | — | — |
| formato | .parquet, .jsonl, .mp4 | .parquet, .jsonl, .mp4 |
| separador | — | — |
| split | train: 51 episodes | train: 52 episodes |
| temporal | Not specified in metadata. Episodes likely span multiple days given the number of frames and video files. | — |

## Cambios de metadatos (C100) detectados

Ninguno.

## Descartados por las reglas

- **temporal**: Se añadieron episodios y frames. — motivo: temporal solo del modelo: la regla temporal no ve cambio de fechas ni de frecuencia y la cita no tiene ninguna fecha

## Cambios que el agente considera fuera de C100

Ninguno.
# N07 · TurkuNLP/Turku-WebQA

Versión A: `c2fb55b96568a02c1eead5e2979bc1bd8ca02b4c` (c2fb55b) → versión B: `4da562c71381ff0420b4b6df9bb0bd766c76b06b` (4da562c)
Modelo: qwen2.5:7b

## Respuestas a las 6 preguntas

| Elemento | Versión A | Versión B |
|---|---|---|
| fuente | TurkuNLP | TurkuNLP |
| licencia | — | — |
| formato | — | .zip |
| separador | — | — |
| split | — | — |
| temporal | — | — |

## Cambios de metadatos (C100) detectados

Ninguno.

## Cambios que el agente considera fuera de C100

- **tablas_nuevas_o_eliminadas** (ambos): Se añadió un nuevo archivo 'all_pairs.zip'
# N08 · Fancy-MLLM/R1-Onevision-Bench

Versión A: `0613894f316fc4a00395c0c1bcc959622669df3e` (0613894) → versión B: `4b7e8133a300fd5287960472859f6db4e66a8878` (4b7e813)
Modelo: qwen2.5:7b

## Respuestas a las 6 preguntas

| Elemento | Versión A | Versión B |
|---|---|---|
| fuente | — | R1-Onevision-Bench |
| licencia | apache-2.0 | apache-2.0 |
| formato | .tsv | .tsv |
| separador | , | ,	ab |
| split | — | — |
| temporal | — | — |

## Cambios de metadatos (C100) detectados

| Elemento | Cambio | A | B | Evidencia | Archivo | Origen |
|---|---|---|---|---|---|---|
| separador | Cambia el separador de campos de los CSV/TSV | coma (,) | tabulador (\t), coma (,) | primeras líneas de los archivos | (inventario) | ambos |

## Descartados por las reglas

- **formato**: Se añadió un nuevo archivo con formato tsv — motivo: la evidencia no aparece en lo que cambió entre A y B

## Cambios que el agente considera fuera de C100

Ninguno.
