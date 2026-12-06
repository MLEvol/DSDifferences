# Propuesta para la interfaz de Joan: mostrar los códigos del agente (taxonomía v0.1)

**Preparada, no aplicada.** Nada de esto toca `src/`, `warehouse/`, `ui/` ni `tests/` del repositorio: los cambios
están aquí (`taxonomy.csv`, `propuesta.diff`) para que Joan decida. Se probaron en una copia fuera del repositorio
(ver "Prueba"). **Cómo aplicarla a una copia y ver una ejecución real:** `mlevol/servidor/preparar_interfaz.sh` y
`mlevol/docs/ejecucion_real_servidor.md` (sección «La interfaz»).

## Qué entregamos y en qué formato

`python -m mlevol` escribe, en **su** carpeta de salida (`<salida>/formato_joan/`), los mismos archivos que Joan
lee en `data/run_<id>/`, con sus columnas:

| Archivo | Columnas | Contenido |
|---|---|---|
| `change_classification.csv` | `dataset_id, version_from, version_to, code, description` | Todo junto por par: las filas de Joan de la ejecución y las nuestras (C000, C100, C610, C621, C622, C710). Solo códigos que cuentan, sin duplicados |
| `change_classification_mlevol.csv` | las mismas | Solo las nuestras |
| `change_evidence.csv` | `dataset_id, version_from, version_to, code, elemento, description, evidence, file, origin, interes` | Una fila por cambio del agente, con su evidencia (incluye el texto libre sin decidir `C000/C100` y lo que no cuenta, con su motivo) |

Los códigos de Joan (C210…C530, incluido C323) son las hojas C2xx–C5xx de la v0.1: **no hace falta mapeo**; solo
cambian los nombres (los suyos en catalán; los del documento, en inglés).

## Por qué hoy no se ven

Con el warehouse actual, `dbt build` **falla** con nuestro `change_classification.csv` (probado):

```
[ERROR]: in test accepted_values_stg_change_classification_code__C210__…__C530 (models\staging\_staging.yml)
  Got 4 results, configured to fail if != 0
```

Y aunque no fallara, los códigos nuevos se perderían en los `inner join` con `dim_kind_of_change`
(`mart_version_codes`, `mart_changes_by_quarter`, `mart_criterion_comparison`, `dim_differences`) y no tendrían color
en la interfaz.

## Cambios propuestos (`propuesta.diff`, 10 archivos)

1. **`warehouse/seeds/taxonomy.csv`**: sus 15 filas sin tocar y 7 filas de la v0.1 (`taxonomy.csv` de esta carpeta):
   C000 "Context (External)", C100 "Semantics (Internal)", C610, C621, C622, C710, C720, con `perspective`
   = "Related Information" o "Storage" (las dimensiones del documento) y `level_1..3` con los nombres del documento
   (en inglés: Joan decide si los traduce). C720 está en el documento aunque no salga (diagrama MultiFile).
2. **`warehouse/seeds/_seeds.yml`**: `accepted_values` de `perspective` con las dos perspectivas nuevas (y la
   descripción "Els 14 codis…").
3. **`warehouse/models/staging/_staging.yml:107-109`**: en `stg_change_classification.code`, la lista fija de 15
   códigos pasa a ser una prueba `relationships` con el seed (`to: ref('taxonomy')`, `field: code`): un código vale si
   está en la taxonomía. La lista de `stg_census_validation` (línea 173) no cambia: Census solo tiene códigos tabulares.
4. **`warehouse/tests/reconcile_codes_are_in_the_taxonomy.sql`**: **sin cambios**; sigue valiendo (anti-join con el
   seed ampliado). Solo el comentario "cap codi fora dels 15".
5. **`warehouse/models/marts/core/dim_differences.sql:7-8`**: la lista de códigos con los 7 nuevos (genera
   `has_c0`, `has_c1`, `has_c6`, `has_c7`, `has_c00`…, `has_c000`…). Alternativa más limpia: leerla del seed con
   `run_query("select code from " ~ ref('taxonomy'))`, para no tener que tocarla otra vez.
6. **`ui/palette.py:35-37`**: 6 perspectivas, con su nombre y dos colores más en `series` (claro y oscuro).
   `charts.py:120-125,166` no necesita cambios: toma el dominio y los colores de `palette.perspective_scale`.
7. **Textos** "Els 15 codis de la taxonomia" (`ui/app_pages/home.py:18`, `ui/data.py:162`) y el comentario de
   `dim_kind_of_change.sql:1`.

8. **Los pares que no están en estado `ok` (6-dic, con datos reales).** El warehouse ata cada código a la
   comparación tabular del par, y eso deja fuera los cambios de metadatos, que no dependen de ella: un par
   `identical_content` (mismos datos), `absent_*` o `too_large` puede tener un cambio de licencia o de README. Con
   los datos sintéticos del 4-dic no se veía (todos los pares estaban en `ok`); con una ejecución real, `dbt build`
   fallaba en tres pruebas. Hacen falta dos cambios:
   - **`n_codes`** (no es del diff: lo hace `mlevol/servidor/armar_run_dir.py --variante combinado` en su copia de
     `comparison_status.csv`). `assert_change_units_cover_every_comparison` exige que `n_codes` sea igual al número
     de filas del par en `change_classification.csv`. Por eso `n_codes` pasa a contar todos los códigos del par, y el
     valor de Joan queda en una columna nueva, `n_codes_joan`, que dbt no lee. Estados, filas y tamaños no cambian.
   - **`warehouse/models/intermediate/int_version_measures.sql`**: un par con códigos los muestra sea cual sea su
     estado tabular. Antes solo los mostraba en `ok`, y en los demás estados salía `not_compared`
     (`reconcile_differences_with_classification`).
   - **`mart_code_frequency.sql` y `mart_criterion_comparison.sql`**: consecuencia del anterior. La proporción
     «sobre las comparaciones hechas» (`share_of_compared_units`) solo cuenta en el numerador las unidades
     comparadas (`ok`, `identical_content`), como dice su definición. Si no, salía más de 1
     (`assert_shares_are_proportions`). `n_changes` y `n_units` siguen contando todo.

   Comprobado con la descarga de prueba: la variante solo con los códigos de Joan da `PASS=145, ERROR=0` con el
   warehouse sin cambios, y la combinada da `PASS=145, ERROR=0` con la propuesta. Entre las dos, los números de Joan
   salen iguales: pares por estado, códigos de Joan por par y por versión, frecuencias de sus códigos, perspectivas y
   embudo. Solo cambia, como es lógico, `mart_change_share`: las unidades con algún cambio ahora incluyen los
   cambios de metadatos.

Opcional: un staging de `change_evidence.csv` (`stg_change_evidence`) y una columna "evidencia" en el Explorador, para
que los asesores vean de dónde sale cada C000/C100.

## Prueba (copia temporal, 4-dic; historia: las rutas `C:/mlv/...` eran de la laptop)

- Copia de `ui/`, `warehouse/` (sin `target/` ni `logs/`), `src/build_warehouse.py` y `data/census_income/run_2` en
  `C:/mlv/v01/prueba_ui/`; propuesta aplicada con `C:/mlv/v01/scripts/aplicar_propuesta.py`.
- Datos: carpeta **sintética** `data/run_mlevol28/` con nuestros códigos de los 28 pares de referencia (P01–P20,
  N01–N08) y `versions`, `comparison_status`, `eligibility_report`, `funnel_summary` mínimos (no es una ejecución de
  Joan: no hay sus C2xx–C5xx). La genera `C:/mlv/v01/scripts/exportar_28.py`.
- `python src/build_warehouse.py --run-dir data/run_mlevol28` → `dbt build`: **PASS=145, ERROR=0**.
- Nuestros códigos salen en `dim_kind_of_change`, `mart_code_frequency` (C000 28, C100 10, C621 1, C710 2),
  `mart_version_codes`, `mart_changes_by_quarter`, `fact_version`/`dim_differences` (p. ej. `C000+C100+C621+C710`).
- Las 6 páginas de la interfaz cargan sin excepciones (`streamlit.testing`), y C000, C100, C610, C621, C622 y C710
  aparecen en sus tablas.
- Sin la propuesta (copia sin cambios en `C:/mlv/v01/prueba_ui_sin_propuesta/`), `dbt build` falla (ver arriba).

Para abrirla hoy, con una copia nueva y sin rutas fijas: `bash mlevol/servidor/preparar_interfaz.sh copia`, `warehouse` y `abrir` (ver `mlevol/docs/ejecucion_real_servidor.md`, sección «La interfaz»).
