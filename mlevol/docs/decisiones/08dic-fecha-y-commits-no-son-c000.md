# 8-dic · La fecha de la versión y los commits no son C000

**Estado:** aprobada por Alberto el 8-dic. Implementada el 14-dic. La extensión a las fechas declaradas del croissant
(abajo) está **pendiente de confirmar con Alberto**.

## Decisión

La **fecha de la versión** y el **número de commits** **no cuentan como C000** (Context, External). Son **datos del
par**: informativos, sin código de la taxonomía y fuera de las diferencias que cuentan.

| Sale de C000 (dato del par) | Sigue siendo C000 |
|---|---|
| Fecha de la versión que da Hugging Face (fecha del commit; también `lastModified`, `createdAt` o equivalentes) | Versión **declarada por los autores**: `version` de `croissant.json` (`1.0.0 → 1.1.0`), la versión en el README |
| Número de commits hasta cada versión y commits entre A y B | Campos RAI del croissant, cita, licencia, fuente… (sin cambios) |
| Cualquier cambio que solo refleje que hay un commit nuevo (hash, revisión): ninguna regla lo emitía | |

## Dónde quedan

- **`datos_par`** en el `.json` de cada par (campo nuevo, mínimo): `fecha_version_A`, `fecha_version_B`, `dias_entre`,
  `commits_A`, `commits_B`, `commits_entre` (`null` si falta el historial). Lo calcula `agente/reglas/historial.py` ·
  `datos_par`.
- **Cabecera del `.md`** del par, debajo de las versiones: «Datos del par (no cuentan como diferencia, decisión del
  8-dic): versión A del …, B del … (N días); commits hasta cada versión a → b (+n).»
- **«Datos de cada versión»** del `.md` (`datos_version`): las filas de commits, fecha de la versión y fecha de creación
  del repositorio dicen «dato del par, no cuenta» en lugar de «C000».
- No salen en `change_classification*.csv`, ni en `change_evidence.csv`, ni en el informe común: no son cambios. Las
  columnas de esos archivos no cambian (prueba `test_reglas_historial.TestCadenaSinCambiosDeColumnas`).

## En el código

- `mlevol/taxonomia.json`: papel nuevo `dato_par` (`fecha_version`, `commits`, `fecha_declarada`) y su motivo.
- `agente/taxonomia.py` · `codigo_v01`: `dato_par` → «—», no cuenta. Así un `.json` anterior al 8-dic que aún traiga
  esos cambios tampoco los cuenta.
- `agente/reglas/historial.py` · `regla_historial`: ya no emite `fecha_version` ni `commits`; solo `contribuidores`.
- `agente/pipeline.py`: guarda `datos_par`; `agente/informe/par.py`: la línea de la cabecera.
- Pruebas: `tests/test_reglas_historial.py`, `tests/test_reglas_croissant.py`, `tests/test_taxonomia_v01.py`.

## Extensión pendiente de confirmar con Alberto: fechas declaradas del croissant

`datePublished`, `dateModified` y `dateCreated` de `croissant.json` solo dicen cuándo se publicó la versión, así que se
les aplica el **mismo criterio que a la fecha del commit**: elemento nuevo `fecha_declarada` (papel `dato_par`, «—», no
cuenta; sale en «Detectado pero no cuenta» del `.md` y en `change_evidence.csv`). `version` sigue en
`version_declarada` (C000). Hasta ahora las cuatro claves iban juntas en `version_declarada` (decisión del 4-dic, punto
8). En P01 y P02 también cambia `version`, así que el recuento no cambia.

Las fechas que describen el **contenido** (periodo de recolección de los datos, frecuencia) siguen siendo C100
temporal (`agente/reglas/temporal.py`): no se tocan.

## Pendiente

1. **Fecha de «última actualización» del README (P10, fila 91).** La detecta el modelo como texto libre
   (`otros_metadatos`) y la 4ª pregunta la da como C000. Para tratarla como la fecha del commit habría que cambiar los
   prompts (`agente/llm/prompts.py`), y eso invalida la caché del modelo de la referencia (`test_prompts_sin_cambios`).
   Queda como está hasta decidirlo.
2. **Contribuidores (pregunta abierta para Alberto):** los autores de los commits hasta cada versión, ¿son C000 o dato
   del par? Hoy siguen siendo C000. Afectaría a N02, P10 y P19; en **P10 y P19 sería el único C000** que queda.
3. **Rama `mlevol/mlstoolbox`** (`mlevol/un_par`, MLSToolbox): sigue con la regla vieja del croissant, y la
   definición de C000 de `dictionary_en.json` menciona «dates». Se llevará allí cuando Alberto lo confirme.
4. **Regenerar `resultados_referencia_v01/`**: necesita Ollama (`test_regresion`). Hasta entonces `test_regresion`
   dará diferencias en los `.json` y `.md` de los 28 pares (solo por esta decisión).

## Efecto en la referencia (medido sin conexión, 14-dic)

Se reclasificaron en memoria los `.json` de `resultados_referencia_v01/` con el código nuevo (sin regenerar nada):
**96 → 49 cambios C000 que cuentan** (−47: 27 `commits` y 20 `fecha_version`). **11 pares se quedan sin ningún C000**
(11 filas C000 menos en `change_classification.csv`): N01, N04, N05, N06, N07, N08, P03, P12, P14, P18 y P20.

| Par | C000 antes → después | Salen | C000 que quedan |
|---|---|---|---|
| N01 | 1 → 0 | commits | ninguno |
| N02 | 7 → 5 | fecha_version, commits | cita, contribuidores, otros_metadatos, tarea |
| N03 | 2 → 1 | commits | otros_metadatos |
| N04 | 2 → 0 | fecha_version, commits | ninguno |
| N05 | 1 → 0 | commits | ninguno |
| N06 | 1 → 0 | commits | ninguno |
| N07 | 1 → 0 | commits | ninguno |
| N08 | 1 → 0 | commits | ninguno |
| P01 | 6 → 5 | commits | cita, etiquetas_libres, fuente, rai_croissant, version_declarada |
| P02 | 6 → 4 | fecha_version, commits | cita, otros_metadatos, version_declarada |
| P03 | 2 → 0 | fecha_version, commits | ninguno |
| P04 | 5 → 3 | fecha_version, commits | fuente, nombre, otros_metadatos |
| P05 | 3 → 1 | fecha_version, commits | otros_metadatos |
| P06 | 6 → 4 | fecha_version, commits | cita, nombre, otros_metadatos |
| P07 | 6 → 4 | fecha_version, commits | cita, etiquetas_libres, otros_metadatos, tarea |
| P08 | 5 → 3 | fecha_version, commits | cita, etiquetas_libres, nombre |
| P09 | 4 → 2 | fecha_version, commits | etiquetas_libres, otros_metadatos |
| P10 | 4 → 2 | fecha_version, commits | contribuidores, otros_metadatos |
| P11 | 3 → 2 | commits | cita, otros_metadatos |
| P12 | 2 → 0 | fecha_version, commits | ninguno |
| P13 | 4 → 3 | commits | cita, otros_metadatos |
| P14 | 2 → 0 | fecha_version, commits | ninguno |
| P15 | 7 → 5 | fecha_version, commits | etiquetas_libres, licencia, nombre, otros_metadatos, tarea |
| P16 | 3 → 1 | fecha_version, commits | otros_metadatos |
| P17 | 5 → 3 | fecha_version, commits | otros_metadatos |
| P18 | 2 → 0 | fecha_version, commits | ninguno |
| P19 | 3 → 1 | fecha_version, commits | contribuidores |
| P20 | 2 → 0 | fecha_version, commits | ninguno |
