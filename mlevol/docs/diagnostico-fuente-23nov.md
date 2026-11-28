# Diagnóstico de Source sin modelo (23-nov, fase 1)

Objetivo: que el agente dependa menos del modelo. Este informe mide qué encuentra el agente sin modelo, revisa qué líneas de los diffs hablan de procedencia y propone reglas deterministas para Source, simuladas sobre los 28 pares. **No se ha cambiado código.**

Corridas usadas:
- **Referencia:** `resultados_referencia/` (qwen2.5:7b, respuestas guardadas).
- **Desde cero:** `agente_c100_prueba/resultados_desde_cero_23nov/`. Es copia de lo que había en `agente_c100_prueba/resultados/` (respuestas nuevas del modelo, 22 y 23-nov) antes de correr sin modelo.
- **Sin modelo:** `agente_c100_prueba/resultados/`, con `analizar todos --backend ninguno` (P01–P20 y N01–N08) y `evaluar`. El `agente/` de la carpeta de prueba ya era idéntico al actual; se copió también `agente_c100.py`. La caché de la carpeta de prueba no cambió.

## 1. Piso sin modelo del grupo A: 5 de 7

| Par | Fila | Elemento | Referencia | Desde cero | Sin modelo |
|---|---|---|---|---|---|
| P01 | 4 | fuente (anonymous.4open.science → huggingface.co) | sí · modelo | **no** (el modelo lo propuso sin cita y se descartó) | **no** |
| P03 | 17 | split (`pooled`) | sí · ambos | sí · ambos | sí · regla (cabecera YAML) |
| P04 | 32 | split (`dataset_split_thresholds.json`) | sí · modelo | sí · regla | sí · regla (documentos) |
| P04 | 33 | fuente (nombre y modelos generadores) | sí · modelo | **no** | **no** |
| P07 | 61 | formato (parquet) | sí · ambos | sí · ambos | sí · inventario |
| P15 | 108 | licencia | sí · ambos | sí · ambos | sí · regla (cabecera YAML) |
| P19 | 124 | formato (jsonl → parquet) | sí · ambos | sí · ambos | sí · inventario |

- **Solo con reglas:** 5 filas (P03-17, P04-32, P07-61, P15-108, P19-124).
- **Dependen del modelo:** 2 filas, las dos de Source (P01-4 y P04-33). En la referencia las encontró el modelo; en la corrida desde cero, no.
- **P04-32:** en la referencia salía del modelo. Sin modelo la encuentra la regla de documentos, porque el nombre del archivo dice "split". Cuando el modelo cita el archivo, esa regla se calla.
- **Fuera del grupo A:** sin modelo, el grupo C reconocido baja de 5/5 a 2/5 (P01, P07 y P11 dependen del modelo). Lo dejo anotado; no es parte de esta tarea.

## 2. Líneas exactas del cambio de fuente

**P01, fila 4** (`croissant.json`, archivo en las dos versiones):
```
A  48 -   "@id": "https://anonymous.4open.science/r/croissantminer-F87C/tree/main/data/annotations",
B  48 +   "@id": "https://huggingface.co/datasets/bearda/croissantminer",
A  52 -   "url": "https://anonymous.4open.science/r/croissantminer-F87C",
B  52 +   "url": "https://huggingface.co/datasets/bearda/croissantminer",
A1119 -   "rai:dataReleaseMaintenancePlan": "... Maintained at https://anonymous.4open.science/r/croissantminer-F87C. ..."
B2126 +   "rai:dataReleaseMaintenancePlan": "Maintained at https://huggingface.co/datasets/bearda/croissantminer with code at https://github.com/berkearda/croissantminer. ..."
```
`anonymous.4open.science` desaparece de todos los metadatos de B. En el README, B añade `**Version reviewed at NeurIPS:** [croissantminer/croissantminer](https://huggingface.co/datasets/croissantminer/croissantminer)`.

**P04, fila 33** (`README.md`):
```
A  17 - pretty_name: Bayan DeepSeek Synthetic Simplification Corpus
B  17 + pretty_name: Bayan Synthetic Simplification Corpus
A  45 - - **Generator**: DeepSeek V4.1 Flash (`deepseek/deepseek-flash`), `NUM_CANDIDATES=5` per source,
A  46 -   temperature 0.7, `max_tokens=4096`. **Judge**: same model, temperature 0, `max_tokens=8192`,
B  22 + > **Versions.** `main` and the `v1` tag hold v1 (Gemma 4 31B generator, Qwen3.8 27B judge). The previous
B  37 + | Generator | DeepSeek V4.1 Flash | Gemma 4 31B (`google/gemma-4-31B-it-qat-w4a16-ct`) |
B  38 + | Judge | DeepSeek V4.1 Flash (same model as the generator) | Qwen3.8 27B (`RedHatAI/Qwen3.8-27B-INT4`), a different model family |
B  93 + 2. **Generation.** Gemma 4 writes 5 candidates per source (...)
```
A además quita la sección `## Source and licence` (líneas 36–52, con `BAREC-Shared-Task-2025-sent`). En la referencia, el modelo citó esa línea.

## 3. Líneas de procedencia en los diffs de los 28 pares

**URL y dominios** (líneas cambiadas con una URL):
- **P01:** cambia el dominio de alojamiento (`url` y `@id` de `croissant.json`).
- **P06:** el bibtex pasa de `url = {https://doi.org/...}` a `url = {https://huggingface.co/...}`. Es Citation, no Source.
- **P07:** "Raw Data Source" y "Legal Codes Source" se reescriben con los mismos dominios (lawspot.gr, search.et.gr).
- **P09, P20:** misma página de HF con otro dueño en la ruta (`jrc-poindexterlabs` → `Poindexter-Labs`; `villekuosmanen` → `armnet`).
- **P17:** "Source repository" y "Official site" se juntan en una línea, con los mismos dominios.
- **N02:** `source_url` cambia de tipo en la tabla, con el mismo dominio.
- **P15:** README nuevo en B, con todas sus URL.
- **Enlaces sin relación con la procedencia:** P05, P08, P10, P13, P16, N01 y N03 (spec, badges, redes, paper, leaderboard).

**Secciones de la plantilla de HF** (Source Data, Dataset Creation, Data Collection…):
- **P03:** "Data collection and processing" cambia el número de instancias y añade "Pooled Data". La referencia lo cuenta como split.
- **P07:** "Source data" añade el corpus de leyes y "Data collection" añade cómo se resolvieron los artículos. La referencia no tiene fila de Source.
- **P15:** "Dataset Creation" en un README nuevo.
- **Ningún otro par toca estas secciones.**

**Nombres de modelos** (gpt, deepseek, llama, qwen, gemini, claude, mistral, gemma…):
- **P01:** Claude Sonnet 4.5 y GPT-5.4 como pre-relleno de anotaciones (ya estaba Claude en A).
- **P03:** se añade Gemini 3.1 Pro junto a GPT-5 para validar y redactar descripciones.
- **P04:** DeepSeek → Gemma 4 (generador) y Qwen3.8 (juez).
- **P07:** gpt-4.1-mini sin cambios de fondo.
- **Pares N:** ninguno tiene líneas con modelos.

## 4. Reglas propuestas y simulación sobre los 28 pares

La referencia (`referencia_c100.csv`) tiene 2 filas de Source: P01-4 y P04-33. Todas las reglas miran solo archivos de metadatos que están **en las dos versiones**: un README nuevo (P15, N05) no dispara nada.

### Propuestas (0 extras)

**F1 · Cambia el dominio donde se aloja el dataset** (caso P01). Salta si se cumplen las tres cosas:
1. en un archivo de metadatos, una línea quitada y una añadida tienen la **misma clave de ubicación** (`url`, `@id`, `homepage`, `repository`, `download_url`, `sameAs`, como clave JSON/YAML o como `**Repository:**` en Markdown);
2. los dominios de las dos líneas son distintos;
3. el dominio de A ya no aparece en ningún metadato de B.

| Salta en | Coincide | Extras | No salta (bien) |
|---|---|---|---|
| P01 (`@id` y `url` de `croissant.json`) | P01-4 | — | P06: bibtex `url = {...}`, que es Citation. P09, P20: mismo dominio, otro dueño. P17, N02: mismo dominio. P15: README nuevo. |

**F2 · El nombre del dataset gana o pierde un modelo** (caso P04). Salta si `pretty_name` de la cabecera o el título `# ...` del README cambian y cambia el conjunto de familias de modelos que nombran.

| Salta en | Coincide | Extras |
|---|---|---|
| P04 ("Bayan **DeepSeek** Synthetic…" → "Bayan Synthetic…") | P04-33 | — |

**F3 · Cambia el modelo declarado como generador** (caso P04). Salta si cambia el conjunto de familias de modelos en las líneas etiquetadas como generador (`**Generator**:`, `| Generator |`, `generator:`, `Generated by:`, `Generated with:`, `Generation model:`).

| Salta en | Coincide | Extras | No salta (bien) |
|---|---|---|---|
| P04 (A: deepseek; B: deepseek, gemma) | P04-33 | — | P03 (Gemini nuevo, pero en texto libre, sin etiqueta de generador) |

Juntas: **2 de 2 filas de Source, 0 extras.** El grupo A sin modelo pasaría de 5 a 7 de 7.

### Descartadas

| Regla | Salta en | Coincide | Extras | Por qué no |
|---|---|---|---|---|
| R1 amplia: un dominio de A desaparece de B y aparece otro (sin mirar la clave) | P01 | P01 | — | Aquí da lo mismo que F1, pero a escala saltaría con badges, enlaces a papers o redes que cambian. |
| R2 amplia: familia de modelo nueva o ausente en cualquier línea que diga "generat…/synthetic" | P03, P04 | P04 | **P03** | Gemini en P03 redacta descripciones y valida; la revisión manual no lo cuenta como Source. |
| R3: líneas cambiadas dentro de Source Data, Dataset Creation, Data Collection… | P03, P07 | — | **P03, P07** | 0 aciertos y 2 extras. Esas secciones cambian por muchas razones (recuentos, redacción). |

### Límites (léelos antes de aprobar)
- **Pocos casos:** hay solo 2 casos positivos, y F2 y F3 salen los dos de P04. Las reglas son conservadoras, pero su precisión con datasets nuevos no está medida.
- **Lo que no cubren:** F1 no ve un cambio de alojamiento que solo esté en prosa ("now hosted at…") ni una mudanza dentro del mismo dominio (otro dueño en HF). F3 no ve un generador que solo se nombra en texto libre.

## Cómo se unirían con el modelo (fase 2, si apruebas)
- **Dónde va:** `agente/reglas/fuente.py`, como una clase más del pipeline.
- **Qué produce:** un cambio `fuente` por par, con `origen: regla`. Si saltan F2 y F3 a la vez (P04), se juntan en un solo cambio con las dos evidencias.
- **Con el modelo:** si el modelo también reporta `fuente` en ese par, el cambio pasa a `origen: ambos`, como en las demás reglas.
- **Qué lleva el cambio:** descripción ("Cambia el dominio de alojamiento: anonymous.4open.science → huggingface.co"), `valor_A` y `valor_B`, el archivo y la línea de B como evidencia, y un comentario con el caso (P01 o P04).
