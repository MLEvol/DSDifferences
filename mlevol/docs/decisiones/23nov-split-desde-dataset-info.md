# 23-nov · Split del modelo citado desde `dataset_info`

**Estado:** regla del 23-nov (caso P11).

**Caso (P11):** el modelo reportó un cambio de Train/Test split citando líneas de `dataset_info` de la cabecera YAML del README (`splits:`, `num_bytes`, `num_examples`, `dataset_size`, `download_size`). Lo que cambió es el **tamaño declarado** de los splits, no los splits: son los mismos (`test`, `train`, `validation`).

**Decisión:** se descarta un split **del modelo** cuando se cumple todo esto:
1. su cita contiene líneas de `dataset_info` (`splits:`, `num_bytes`, `num_examples`, `dataset_size` o `download_size`);
2. la cita solo está en la cabecera YAML del README (no en otras líneas que cambiaron);
3. la regla de la cabecera YAML **no** reportó un cambio de split en el par;
4. la cabecera de B **no declara ningún nombre de split que no estuviera en A**, ni en `configs` ni en `dataset_info`.

Motivo en el informe: "el split citado viene de dataset_info (tamaño declarado), y la cabecera no declara splits nuevos". El cambio de tamaño ya lo reporta la regla de la cabecera como `tamano_declarado` (Other › Irrelevant › Declared size).

**Lo que no cambia:**
- **P03 (`pooled`):** la cabecera declara un split nuevo, así que el split se mantiene (además sale como "ambos": la cabecera lo vio también).
- **P04 (`dataset_split_thresholds.json`):** la cita es de otro archivo, no de la cabecera del README, así que el split se mantiene.
- **N05 (README nuevo en B):** la cabecera declara `train` y `validation` dentro de una configuración nueva. La regla de la cabecera lo reporta como "configuraciones" y no como "split", así que la condición 3 sola no bastaba. Por eso se añadió la condición 4, que no estaba en la propuesta original: son splits nuevos y el split se mantiene.

**Por qué:** un cambio de tamaño de un split no es un cambio de "train/test split information". Es el tamaño declarado, que en el árbol es irrelevante. Contarlo como split lo duplicaría.

**En el código:** `agente/reglas/cabecera_duplicada.py` · `CabeceraDuplicada` (después del bloque del 21-nov para `configs`), `RE_DATASET_INFO` y `nombres_split`. Va en `pipeline.REGLAS` después de la cabecera YAML, porque necesita saber si esa regla reportó un split.

**Test:** `tests/test_reglas_split.py` (P11 se descarta; P03, N05 y P04 se mantienen).

**Efecto en los 28 pares con las respuestas guardadas (qwen2.5:7b):** ninguno. El test de regresión da 0 diferencias: en esas respuestas, P11 no tiene un split del modelo; el caso salió con otro modelo.
