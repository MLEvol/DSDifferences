# Evaluación del agente (taxonomía v0.1) contra la revisión manual

Dataset Version Differences Taxonomy (v0.1, December 2026), A. Abelló, C. Gómez, L. López y C. Ayala. El agente da la información relacionada (C000 Context (External), C100 Semantics (Internal)) y el almacenamiento (C610, C621, C622, C710; C720 se anota y no sale). Criterios: criterios_taxonomia_v01.md y docs/decisiones/04dic-taxonomia-v01.md.

Referencia: las 44 filas de la hoja Cambios que revisamos como C100 en el esquema del 20-nov, clasificadas en grupos (ver revision_C100.md). Los grupos son los de entonces; la columna "Código v0.1" dice qué código da ahora el agente.
- **A**: encajan en un elemento de la definición → el agente debería encontrarlas.
- **B**: otra información que describe el dataset. En la v0.1 no hay lista cerrada (P4): todo es C000 o C100. El texto libre lo clasifica el modelo (4ª pregunta); sin modelo queda C000/C100. Lo derivado (tamaños, contadores) no cuenta (P2).
- **D**: reorganización de archivos → C610 si solo cambian de nombre o de carpeta, C710 si las filas se reparten de otra forma; si solo toca archivos no tabulares (PDF, vídeos), no cuenta (P1).
- **E**: archivo ajeno al dataset → no sale (sin cambio).
- **C**: tablas nuevas o eliminadas → diagrama MultiFile: **no salen como C710**. Con otras columnas no se unen (✗); con las mismas columnas se unen a la tabla y lo nuevo son filas (C421, de Joan). Se mide si el agente las reconoce, si se ven en la cabecera YAML y si no salen como C710.
- **Regla de derivadas (4-dic):** lo declarado en la tarjeta (split, configs, formato o separador) es C100 solo si los archivos no cambian; si refleja un cambio real que ya sale, no cuenta (P2).

## Resumen (20 pares analizados)

- **Grupo A encontrado:** 7 de 7
- **Grupo A con respaldo de reglas en esta corrida:** 6 de 7 (el piso sin modelo se mide con --backend ninguno)
- **Grupo B:** 27 filas en la revisión manual; el agente reportó 59 cambios de otros metadatos (otros_metadatos y campos de la cabecera YAML) (el agente cuenta un registro por archivo; la revisión manual, uno por tema)
- **Grupo B por par:** 14 de 14 pares con cambios B en la revisión manual también los tienen en el agente; en 2 pares sin cambios B manuales el agente sí reporta alguno
- **Grupo D reconocido (reorganizacion; código v0.1 en el detalle del grupo D):** 4 de 4
- **Grupo E dejado fuera:** 1 de 1
- **Grupo C reconocido (tablas nuevas o eliminadas):** 5 de 5 (las ve la regla de fragmentación: 5 de 5; ver el detalle del grupo C)
- **Grupo C que no sale como C710 (propuesta del 21-nov):** 5 de 5
- **Grupo C que también se ve en la cabecera YAML (configuraciones o splits nuevos):** 5 de 5
- **Metadatos de las notas de Alberto (reglas de la cabecera YAML y modalidad):** configuraciones en 5 pares, esquema_declarado en 1 pares, etiquetas_libres en 5 pares, idioma en 1 pares, licencia en 1 pares, nombre en 4 pares, split en 1 pares, tamano_declarado en 6 pares, tarea en 2 pares
- **Elementos de la definición o reorganizaciones que el agente reporta y no están en la revisión manual:** 0 (revisar a mano: pueden ser hallazgos nuevos o errores del agente)

## Por par

| Par | Grupo A | Grupo D (reorganización) | B (manual) | otros metadatos (agente) | Grupo C reconocido | Grupo E fuera | Extras | Modelo |
|---|---|---|---|---|---|---|---|---|
| P01 | 1/1 | 0/0 | 4 | 5 | 1/1 | 0/0 | — | qwen2.5:7b |
| P02 | 0/0 | 0/0 | 3 | 3 | 0/0 | 0/0 | — | qwen2.5:7b |
| P03 | 1/1 | 0/0 | 1 | 2 | 0/0 | 0/0 | — | qwen2.5:7b |
| P04 | 2/2 | 0/0 | 0 | 2 | 0/0 | 0/0 | — | qwen2.5:7b |
| P05 | 0/0 | 0/0 | 2 | 2 | 0/0 | 0/0 | — | qwen2.5:7b |
| P06 | 0/0 | 0/0 | 2 | 4 | 0/0 | 0/0 | — | qwen2.5:7b |
| P07 | 1/1 | 0/0 | 1 | 6 | 1/1 | 0/0 | — | qwen2.5:7b |
| P08 | 0/0 | 0/0 | 2 | 6 | 0/0 | 0/0 | — | qwen2.5:7b |
| P09 | 0/0 | 1/1 | 1 | 3 | 2/2 | 0/0 | — | qwen2.5:7b |
| P10 | 0/0 | 0/0 | 2 | 2 | 0/0 | 0/0 | — | qwen2.5:7b |
| P11 | 0/0 | 0/0 | 2 | 4 | 1/1 | 0/0 | — | qwen2.5:7b |
| P12 | 0/0 | 0/0 | 0 | 0 | 0/0 | 1/1 | — | qwen2.5:7b |
| P13 | 0/0 | 1/1 | 2 | 8 | 0/0 | 0/0 | — | qwen2.5:7b |
| P14 | 0/0 | 0/0 | 0 | 0 | 0/0 | 0/0 | — | qwen2.5:7b |
| P15 | 1/1 | 0/0 | 0 | 7 | 0/0 | 0/0 | — | qwen2.5:7b |
| P16 | 0/0 | 0/0 | 1 | 1 | 0/0 | 0/0 | — | qwen2.5:7b |
| P17 | 0/0 | 0/0 | 3 | 3 | 0/0 | 0/0 | — | qwen2.5:7b |
| P18 | 0/0 | 0/0 | 0 | 0 | 0/0 | 0/0 | — | qwen2.5:7b |
| P19 | 1/1 | 1/1 | 0 | 0 | 0/0 | 0/0 | — | qwen2.5:7b |
| P20 | 0/0 | 1/1 | 1 | 1 | 0/0 | 0/0 | — | qwen2.5:7b |

## Cambios por código de la taxonomía v0.1

Cuántos cambios de cada código reporta el agente y en qué pares ("no cuenta": derivados, no tabulares, filas de Joan y lo que el agente anota sin código).

| Código | Cambios | Pares |
|---|---|---|
| C000 Context (External) | 80 | P01, P02, P03, P04, P05, P06, P07, P08, P09, P10, P11, P12, P13, P14, P15, P16, P17, P18, P19, P20 |
| C100 Semantics (Internal) | 12 | P01, P04, P05, P08, P13, P15, P19, P20 |
| C000/C100 (External o Internal, sin decidir) | 0 | — |
| C610 Storage location | 0 | — |
| C621 Format type | 1 | P07 |
| C622 Format configuration | 0 | — |
| C710 Horizontal | 2 | P13, P19 |
| no cuenta | 47 | P01, P02, P03, P04, P05, P06, P07, P08, P09, P10, P11, P13, P14, P15, P16, P17, P18, P19, P20 |

## Detalle del grupo A

Coincidencia por elemento: revisar que lo que reporta el agente sea el mismo cambio.

Origen: **regla** (reglas o inventario, sin modelo), **modelo** (solo el modelo) o **ambos**.

| Par | Fila Excel | Elemento | Cambio (manual) | ¿Lo encontró? | Origen | Código v0.1 | Lo que reporta el agente |
|---|---|---|---|---|---|---|---|
| P01 | 4 | fuente | La ubicación del dataset pasa de anonymous.4open.science a huggingface.co | sí | ambos | C000 | URL de alojamiento del dataset cambió |
| P03 | 17 | split | Split nuevo pooled declarado en la cabecera (antes grupo C; reclasificada el 21-nov) | sí | ambos | — | Se añadió una nueva partición 'pooled' |
| P04 | 32 | split | dataset_split_thresholds.json: estratos de 19 a 36 y otros tamaños de train/dev/test | sí | modelo | C100 | Particiones de los datos |
| P04 | 33 | fuente | README: nombre y modelos que generan los datos (procedencia; en el árbol es Source, reclas… | sí | ambos | C000 | Origen de los datos |
| P07 | 61 | formato | Los mismos datos se publican también en parquet (antes solo CSV) | sí | ambos | C621 | Cambia el formato de los archivos de datos; aparece .parquet (p. ej. gbb_jme.parquet tiene… |
| P15 | 108 | licencia | README nuevo con licencia (license: other en la cabecera y MIT en el texto) | sí | ambos | C000 | Se cambió la licencia del dataset. |
| P19 | 124 | formato | Metadatos de jsonl a parquet | sí | ambos | — | Cambia el formato de los archivos de datos; desaparece .jsonl (solo en los metadatos de Le… |

## Detalle del grupo D

Reorganización de archivos: código v0.1 de lo que reporta el agente (entre paréntesis, lo que no cuenta).

| Par | Fila Excel | Cambio (manual) | ¿Reconocido? | Código v0.1 |
|---|---|---|---|---|
| P09 | 133 | 13 PDF de resultados pasan a v1/ y 5 adjuntos cambian de nombre con el mismo con… | sí | (—) |
| P13 | 100 | Parquet de 9 a 6 archivos (re-sharding) | sí | C710 |
| P19 | 123 | De 50 archivos (uno por episodio) a 4 | sí | C710, (—) |
| P20 | 128 | 103 archivos que solo cambian de nombre | sí | (—) |

## Detalle del grupo C

Tablas nuevas o eliminadas: una fila cuenta como reconocida si la regla de fragmentación las ve (tabla solo en A o en B, filas nuevas o eliminadas, o tablas que se ignoran en una sola versión porque todas sus filas están en otra) o si hay un tablas_nuevas_o_eliminadas del modelo o del inventario.

| Par | Fila Excel | Cambio (manual) | ¿Reconocido? | Regla de fragmentación | tablas_nuevas_o_eliminadas (origen) |
|---|---|---|---|---|---|
| P01 | 3 | 7 tablas parquet nuevas | sí | tabla solo en B (1 archivo, p. ej. judge_audit_200.parquet): otras columnas, no sale; tabla solo en B (1 archivo, p. ej. judge_selection.parquet): otras columna… | Se añadieron 7 nuevos archivos parquet (modelo) |
| P07 | 62 | Tablas de retrieval nuevas | sí | tabla solo en B (2 archivos, p. ej. retrieval/corpus.parquet): otras columnas, no sale; tabla solo en B (1 archivo, p. ej. retrieval/qrels.parquet): otras colum… | Se añaden nuevas tablas para subsets de GreekBarRetrieval (modelo) |
| P09 | 78 | 9 archivos parquet eliminados | sí | vista por la fragmentación; se ignora por filas repetidas (diagrama MultiFile): 9 tablas solo en A, 6 tablas solo en B (sus filas están en benchmark_dataset_ove… | Se han eliminado las tablas de categorías y se ha añadido una tabla co… (ambos) |
| P09 | 79 | 6 archivos parquet nuevos | sí | vista por la fragmentación; se ignora por filas repetidas (diagrama MultiFile): 9 tablas solo en A, 6 tablas solo en B (sus filas están en benchmark_dataset_ove… | Se han eliminado las tablas de categorías y se ha añadido una tabla co… (ambos) |
| P11 | 95 | 15 archivos parquet nuevos | sí | tabla solo en B (3 archivos, p. ej. re/test-00000-of-00001.parquet): otras columnas, no sale; tabla solo en B (3 archivos, p. ej. science_ie/test-00000-of-00001… | Se añadieron nuevas configuraciones y splits en el README.md (modelo) |

## Metadatos de las notas de Alberto (reglas sin modelo, 15-nov)

Campos de la cabecera YAML del README (los mismos que muestra MLassetSelection) y modalidad de los datos. Nombre en las notas de Alberto: idioma = Languages; tarea = ML Tasks; tamano_declarado = Size; configuraciones = partitioning, in general; valores_categoricos = Order/Meaning of categorical values; esquema_declarado = columnas declaradas (dataset_info); procedencia = Source; acceso = condiciones de acceso (gated); modalidad = Modalities; etiquetas_libres = Disciplines / Other; nombre = Name (pretty_name).

| Par | Categoría | Cambio |
|---|---|---|
| P01 | tamano_declarado | Cambia el tamaño declarado: size_categories n<1K → 10K<n<100K |
| P01 | configuraciones | Cambian las configuraciones (subconjuntos) declaradas: configuraciones nuevas: judge_audit_200, judge_selection, judge_verdicts, pilot_gold, pilot_ratings, silver_annotations, system_outputs |
| P01 | etiquetas_libres | Cambian las etiquetas libres (tags); aparece llm-as-a-judge, llm-evaluation; desaparece ml-datasets |
| P03 | split | Cambian las particiones (splits) declaradas: default: real, synthetic → pooled, real, synthetic |
| P03 | tamano_declarado | Cambia el tamaño declarado: default: filas real 81, synthetic 530 → real 92, synthetic 543, pooled 129 |
| P03 | esquema_declarado | Cambian las columnas declaradas en dataset_info: default: columnas nuevas discrepancy_description_gemini, discrepancy_description_gpt, discrepancy_description_pooled_gemini_2_5_pro, discrepancy_descri… |
| P04 | nombre | Cambia el nombre del dataset (pretty_name): Bayan DeepSeek Synthetic Simplification Corpus → Bayan Synthetic Simplification Corpus |
| P06 | nombre | Cambia el nombre del dataset (pretty_name): CLERC Épée v0.1 — Sign Language Data Layer → CLERC Épée v0.2 — Sign Language Data Layer |
| P07 | tarea | Cambian las tareas declaradas; aparece text-retrieval |
| P07 | tamano_declarado | Cambia el tamaño declarado: size_categories n<1K → 1K<n<10K |
| P07 | configuraciones | Cambian las configuraciones (subconjuntos) declaradas: configuraciones nuevas: corpus, qrels, queries; cambian los archivos de gbb-jme, greekbarbench |
| P07 | etiquetas_libres | Cambian las etiquetas libres (tags); aparece retrieval |
| P08 | tamano_declarado | Cambia el tamaño declarado: size_categories n<1K → 1K<n<10K |
| P08 | etiquetas_libres | Cambian las etiquetas libres (tags); aparece benchmark, deaf |
| P08 | nombre | Cambia el nombre del dataset (pretty_name): CLERC Épée v0.2 — Sign Language Data Layer → CLERC Épée v0.3 - Sign Language Data Layer |
| P09 | configuraciones | Cambian las configuraciones (subconjuntos) declaradas: configuraciones nuevas: advanced_science, business_operations, cyber_operations, life_administration, pure_mathematics, software_delivery; config… |
| P09 | etiquetas_libres | Cambian las etiquetas libres (tags); aparece security, software-engineering |
| P11 | tamano_declarado | Cambia el tamaño declarado: re: filas train 24558, validation 4838, test 6618 → train 24556, validation 4838, test 6618; subtask_a: bytes (descarga, total) (13704567, 1788834) → (384454, 1788822); sub… |
| P11 | configuraciones | Cambian las configuraciones (subconjuntos) declaradas: configuraciones nuevas: re, science_ie, subtask_a, subtask_b, subtask_c; la configuración por defecto pasa de ner a science_ie |
| P15 | licencia | Cambia la licencia declarada; aparece other |
| P15 | idioma | Cambian los idiomas declarados; aparece eng |
| P15 | tarea | Cambian las tareas declaradas; aparece text-classification, text-generation |
| P15 | tamano_declarado | Cambia el tamaño declarado: size_categories — → n<1K |
| P15 | configuraciones | Cambian las configuraciones (subconjuntos) declaradas: configuraciones nuevas: default |
| P15 | etiquetas_libres | Cambian las etiquetas libres (tags); aparece agent, gandalf, injection, jailbreak, prompt, safety, security, tools |
| P15 | nombre | Cambia el nombre del dataset (pretty_name): — → B3: AI Agent Security Benchmark |

## Grupo B por subtipo (v0.1: C000 o C100)

Qué reporta el agente en el par de cada fila. Es por par, no por fila: sirve para ver qué subtipos se le escapan.

| Subtipo | Fila Excel | Par | Cambio (manual) | Lo que reporta el agente en ese par | Códigos v0.1 en ese par |
|---|---|---|---|---|---|
| B1 versión y fechas | 105 | P13 | Versión, documentación y CHANGELOG | cita; otros_metadatos | C000, C100 |
| B1 versión y fechas | 12 | P02 | Versión y fecha | cita; otros_metadatos | C000 |
| B1 versión y fechas | 14 | P02 | README: sección Versions | cita; otros_metadatos | C000 |
| B1 versión y fechas | 5 | P01 | Versión y dateModified | cita; configuraciones; etiquetas_libres; otros_metadatos; tamano_declarado | C000, C100 |
| B1 versión y fechas | 91 | P10 | README nuevo con fecha de última actualización (no es temporal: es Cre… | otros_metadatos | C000 |
| B2 autoría | 13 | P02 | Orden de los autores | cita; otros_metadatos | C000 |
| B2 autoría | 6 | P01 | Cambio de autores | cita; configuraciones; etiquetas_libres; otros_metadatos; tamano_declarado | C000, C100 |
| B3 descripción y tamaño declarado | 7 | P01 | Descripción, palabras clave y tamaño declarado | cita; configuraciones; etiquetas_libres; otros_metadatos; tamano_declarado | C000, C100 |
| B3 descripción y tamaño declarado | 90 | P10 | dataset_infos.json: versión, builder y num_examples | otros_metadatos | C000 |
| B3 descripción y tamaño declarado | 97 | P11 | Tamaños declarados en el README | cita; configuraciones; otros_metadatos; tamano_declarado | C000 |
| B4 procedencia | 8 | P01 | Textos RAI (procedencia y uso responsable) | cita; configuraciones; etiquetas_libres; otros_metadatos; tamano_declarado | C000, C100 |
| B5 README que describe los datos | 117 | P17 | README reescrito | otros_metadatos | C000 |
| B5 README que describe los datos | 127 | P20 | README: cambios de texto | lerobot_contadores; otros_metadatos | C100 |
| B5 README que describe los datos | 18 | P03 | README: totales | esquema_declarado; tamano_declarado | — |
| B5 README que describe los datos | 47 | P05 | README: conteos | otros_metadatos | C000, C100 |
| B5 README que describe los datos | 58 | P06 | README: cambios de texto | cita; nombre; otros_metadatos | C000 |
| B5 README que describe los datos | 63 | P07 | README: cambian los conteos (288 -> 284 públicas, 310 en total) y la d… | cita; configuraciones; etiquetas_libres; otros_metadatos; tamano_declarado; tarea | C000 |
| B5 README que describe los datos | 71 | P08 | README: cambios de texto | cita; etiquetas_libres; nombre; otros_metadatos; tamano_declarado | C000, C100 |
| B5 README que describe los datos | 80 | P09 | README: cambios de texto | configuraciones; etiquetas_libres; otros_metadatos | C000 |
| B5 README que describe los datos | 96 | P11 | README: configuraciones (configs) | cita; configuraciones; otros_metadatos; tamano_declarado | C000 |
| B6 enlaces | 112 | P16 | README: enlaces | otros_metadatos | C000 |
| B7 documentos aparte | 46 | P05 | eval.yaml nuevo | otros_metadatos | C000, C100 |
| B7 documentos aparte | 59 | P06 | BENCHMARK.md nuevo | cita; nombre; otros_metadatos | C000 |
| B7 documentos aparte | 72 | P08 | BENCHMARK.md reescrito | cita; etiquetas_libres; nombre; otros_metadatos; tamano_declarado | C000, C100 |
| B8 metadatos de release | 106 | P13 | MANIFEST.json | cita; otros_metadatos | C000, C100 |
| B8 metadatos de release | 118 | P17 | release-v1.1.json | otros_metadatos | C000 |
| B8 metadatos de release | 119 | P17 | task_release_statuses.json | otros_metadatos | C000 |
