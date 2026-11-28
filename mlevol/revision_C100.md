# Revisión de las filas C100 (metadatos)

Hoja **Cambios** del Excel `comparacion_pares`: 43 filas con código C100. Los números de fila son los del Excel del 09-nov-2026. 40 están marcadas como ambiguas.

## Definición usada

> "This category encompasses changes related to information that describes the dataset as a whole, **including** its source, licensing, file format, field delimiter, train/test split information, and temporal characteristics such as data collection periods or sampling frequency."

La definición dice *including*, así que la lista se puede leer como ejemplos y no como una lista cerrada. Por eso clasifiqué cada fila según dos criterios:

1. si encaja en un elemento de la lista;
2. si, sin estar en la lista, describe el dataset en su conjunto.

## Resumen

| Grupo | Qué es | Filas | ¿Es C100? |
|---|---|---|---|
| **A** | Encaja en un elemento de la lista | 6 | Sí |
| **B** | Describe el dataset, pero no está en la lista | 27 | **Sí** (Alberto, 14-nov). Falta elegir qué metadatos interesan |
| **C** | Tabla entera que se añade o se elimina | 6 | **Pendiente** (Alberto excluye la opción b y duda de C100; consulta a Cristina, Claudia y Lidia) |
| **D** | Reorganización de archivos sin cambio en los datos | 3 | **Sí** (reunión del 10-nov) |
| **E** | Archivo que no es del dataset | 1 | **No** (reunión del 10-nov) |
| **Total** | | **43** | |

En los 20 pares no apareció ningún cambio de **separador de campos**.

## Grupo A: encajan en un elemento de la lista (6)

| Fila | Par | Elemento | Cambio |
|---|---|---|---|
| 4 | P01 | Fuente | La ubicación del dataset pasa de anonymous.4open.science a huggingface.co |
| 32 | P04 | Split train/test | `dataset_split_thresholds.json`: los estratos pasan de 19 a 36 y cambian los tamaños de train/dev/test |
| 61 | P07 | Formato de archivo | Los mismos datos se publican también en `.parquet` (antes, CSV) |
| 91 | P10 | Temporal (dudoso) | README nuevo con fecha de última actualización |
| 108 | P15 | Licencia | README nuevo con licencia: `license: other` en la cabecera y MIT en el texto |
| 124 | P19 | Formato de archivo | Los metadatos pasan de jsonl a parquet |

## Grupo B: describen el dataset, pero no están en la lista (27)

| Fila | Par | Subtipo | Cambio |
|---|---|---|---|
| 5 | P01 | B1 versión y fechas | Versión y `dateModified` |
| 12 | P02 | B1 versión y fechas | Versión y fecha |
| 14 | P02 | B1 versión y fechas | Sección "Versions" del README |
| 105 | P13 | B1 versión y fechas | Versión, documentación y CHANGELOG |
| 6 | P01 | B2 autoría | Cambio de autores |
| 13 | P02 | B2 autoría | Orden de los autores |
| 7 | P01 | B3 descripción y tamaño declarado | Descripción, palabras clave y tamaño declarado |
| 90 | P10 | B3 descripción y tamaño declarado | `dataset_infos.json`: versión, builder y `num_examples` |
| 97 | P11 | B3 descripción y tamaño declarado | Tamaños declarados en el README |
| 8 | P01 | B4 procedencia | Textos RAI (procedencia y uso responsable) |
| 33 | P04 | B4 procedencia | Nombre y modelos que generan los datos |
| 18 | P03 | B5 README que describe los datos | Totales |
| 47 | P05 | B5 README que describe los datos | Conteos |
| 58 | P06 | B5 README que describe los datos | Cambios de texto |
| 63 | P07 | B5 README que describe los datos | Cambian los conteos (288 → 284 preguntas públicas, 310 en total) y la descripción. Corregida el 09-nov (ver nota) |
| 71 | P08 | B5 README que describe los datos | Cambios de texto |
| 80 | P09 | B5 README que describe los datos | Cambios de texto |
| 96 | P11 | B5 README que describe los datos | Configuraciones (`configs`) |
| 117 | P17 | B5 README que describe los datos | README reescrito |
| 127 | P20 | B5 README que describe los datos | Cambios de texto |
| 112 | P16 | B6 enlaces | Enlaces |
| 46 | P05 | B7 documentos aparte | `eval.yaml` nuevo |
| 59 | P06 | B7 documentos aparte | `BENCHMARK.md` nuevo |
| 72 | P08 | B7 documentos aparte | `BENCHMARK.md` reescrito |
| 106 | P13 | B8 metadatos de release | `MANIFEST.json` |
| 118 | P17 | B8 metadatos de release | `release-v1.1.json` |
| 119 | P17 | B8 metadatos de release | `task_release_statuses.json` |

Versión y fecha de modificación no encajan en "temporal": la definición habla de periodo de recolección y frecuencia de muestreo, no de cuándo se publicó el dataset.

**Nota sobre la fila 63 (corregida el 09-nov-2026).** Antes estaba en el grupo A como "temporal: los exámenes pasan a cubrir 2015–2024". Al revisar los dos README se vio que el periodo **no cambió**. A ya decía "Greek Bar exams held between 2015 and 2024" y "split into public (2015-2023 exams) and semi-private (2024 exams)", y B dice lo mismo. Lo que cambia son los conteos y la descripción, así que pasa al grupo B.

## Grupo C: tablas enteras que se añaden o se eliminan (6)

| Fila | Par | Cambio |
|---|---|---|
| 3 | P01 | 7 tablas parquet nuevas |
| 17 | P03 | `pooled.parquet` nuevo |
| 62 | P07 | Tablas de retrieval nuevas |
| 78 | P09 | 9 archivos parquet eliminados |
| 79 | P09 | 6 archivos parquet nuevos |
| 95 | P11 | 15 archivos parquet nuevos |

Son datos, no metadatos. C221/C421 y C222/C422 se aplican a columnas y filas de una tabla que ya existe, así que la taxonomía no tiene un código para "tabla nueva" ni para "tabla eliminada".

## Grupo D: reorganización de archivos sin cambio en los datos (3)

| Fila | Par | Cambio |
|---|---|---|
| 100 | P13 | Los parquet pasan de 9 a 6 archivos (re-sharding) |
| 123 | P19 | De 50 archivos (uno por episodio) a 4 |
| 128 | P20 | 103 archivos que solo cambian de nombre por renumeración |

No cambia ninguna fila ni columna. La herramienta no lo reporta como cambio porque une los trozos antes de comparar. En sentido amplio se podría leer como "formato de archivo".

## Grupo E: archivo que no es del dataset (1)

| Fila | Par | Cambio |
|---|---|---|
| 98 | P12 | `tokenizer.json` nuevo |

Es un artefacto de modelo, no información del dataset. Es el único cambio de P12: si se quita, P12 queda sin cambios.

## Decisiones

1. **Grupo B (27 filas): C100** (Alberto, 14-nov: "todo eso son metadatos"). Falta decidir cuáles son "interesantes", en coordinación con el equipo de MLassetSelection. Según las notas de Alberto del 14-nov: B4 (procedencia) va con *Source*; B3 (tamaño declarado) con *Size*, como dato derivado; B1 y B8 (versión, fechas, release) solo interesan para el análisis; B6 (enlaces) no interesa.
2. **Grupo C (6 filas): pendiente.** Alberto excluye la opción b (C421/C422) y no ve clara la C100 por la normalización. Lo está consultando con Cristina, Claudia y Lidia. Dato a favor de "partitioning, in general": en P01, P03, P07, P09 y P11 las tablas nuevas o eliminadas aparecen también en la cabecera YAML del README como configuraciones o splits nuevos.
3. **Grupo D (3 filas): C100** (reunión del 10-nov).
4. **Grupo E (1 fila): fuera de C100** (reunión del 10-nov).

## Relación con el agente (siguiente paso)

El agente recibirá los archivos de metadatos de cada versión y se le preguntará por los elementos de la definición: fuente, licencia, formato, separador, split y características temporales.

- El **grupo A** es lo que debería encontrar sí o sí: sirve como referencia para validarlo.
- El **grupo B** es C100: el agente lo reporta como `otros_metadatos` o, si está en la cabecera YAML del README, con su categoría (idioma, tareas, tamaño declarado, configuraciones, valores categóricos…).
