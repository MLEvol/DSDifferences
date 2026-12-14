# Arquitectura del agente C000/C100

El agente compara dos versiones (A y B) de un dataset de Hugging Face y reporta los cambios de **información relacionada (C000, C100)** y de **almacenamiento (C610, C621, C622, C710)**, cada uno con su código de la taxonomía v0.1 (ver [decisiones/04dic-taxonomia-v01.md](decisiones/04dic-taxonomia-v01.md)). Esta página explica el flujo, qué hace cada módulo y cómo añadir una regla.

## Flujo

```
recolectar ──> hechos ──> modelo ──> reglas ──> informe ──> evaluar
 (HF, cache/)   (sin modelo)  (3 preguntas)  (REGLAS, en orden)  (Pxx.md/.json)  (evaluacion.md)
```

| Paso | Qué hace | Módulos |
|---|---|---|
| 1. Recolectar | Para cada versión: lista de archivos, archivos de metadatos (README, JSON pequeños, YAML, LICENSE…) y primeras líneas de los CSV/TSV. No baja los datos. Todo queda en `cache/<par>/<A o B>/`. | `recoleccion/inventario.py`, `hf/cliente.py`, `hf/cache.py` |
| 2. Hechos | Lo que se mide sin modelo: formatos, separadores, cabecera YAML, modalidades, historial de commits, diff de los metadatos. Se recalcula en cada análisis (las reglas pueden cambiar sin volver a recolectar). | `recoleccion/hechos_version.py`, `recoleccion/metadatos.py`, `recoleccion/historial.py` |
| 3. Modelo | Tres preguntas por par: las 6 preguntas de la definición para A, lo mismo para B y la comparación A → B con las diferencias reales. Las respuestas se guardan en `resultados/<par>_llm/` y se reutilizan si el prompt y el modelo son los mismos. | `llm/prompts.py`, `llm/backends.py`, `llm/respuestas.py` |
| 4. Reglas | Filtran y completan lo del modelo, en el orden fijo de `pipeline.REGLAS`. | `pipeline.py`, `reglas/*` |
| 5. Informe | `resultados/<par>.json` (el resultado completo) y `resultados/<par>.md` (resumen por nodo, datos de cada versión, cambios y descartados). | `informe/par.py`, `taxonomia.py` |
| 6. Evaluar | Compara los `P*.json` con la revisión manual (`referencia_c100.csv`) y escribe `resultados/evaluacion.md`. | `evaluacion/evaluar.py` |

El comando `verificar` (en `cli.py`) comprueba que las revisiones de `pares.csv` siguen existiendo y que ningún tag se ha movido.

## Módulos

```
agente_c100.py            envoltorio: llama a agente.cli.main y re-exporta las funciones de antes
agente/
  cli.py                  comandos (listar, recolectar, analizar, evaluar, verificar) y logging
  config.py               rutas, umbrales y constantes (UMBRAL_REPETIDAS, MAX_*…); carga ../taxonomia.json (TAXONOMIA, COD)
  taxonomia.py            ARBOL_V01, codigo_v01, clasificar, cambios_fisicos: código v0.1 y regla de derivadas (valores en ../taxonomia.json)
  modelos.py              tipos (TypedDict) de Cambio, HechosVersion y ResultadoPar
  util.py                 .env, pares, lectura de texto, rutas, tiene_respaldo, aviso_final
  pipeline.py             analizar(): hechos -> modelo -> REGLAS -> informe
  hf/                     cliente.py (_hf, con los reintentos de MLAssetSelection) y cache.py (dir_version)
  recoleccion/            inventario, metadatos, historial y hechos de cada versión
  llm/                    prompts, backends (hf, ollama, anthropic) y normalización de respuestas
  reglas/                 una regla por archivo (base.py: Contexto y Regla)
  informe/                informe .md de cada par
  evaluacion/             evaluación contra referencia_c100.csv
  externos/               normalizacion_mlasset.py (código de MLAssetSelection, con su atribución)
tests/                    test de regresión y tests de reglas con fixtures
docs/                     esta página y decisiones/
```

### Valores que cambian en ejecución

`config.MAX_POR_ARCHIVO`, `MAX_CONTEXTO`, `MAX_DIFF_POR_ARCHIVO` y `MAX_DIFF` los recorta `config.ajustar_limites_a_ollama()` con `--backend ollama`. `config.PARES_CSV` lo cambia `--pares-csv`. Los módulos los leen siempre como `config.NOMBRE` en el momento de usarlos, nunca con `from agente.config import MAX_DIFF`. Si se copiaran al importar, el prompt se recortaría en otro sitio y se perdería la caché del modelo. Lo mismo vale para `config.CACHE`, `RESULTADOS` y `REFERENCIA_CSV`, que los tests cambian a carpetas temporales.

### Prompts

El texto de `llm/prompts.py` debe quedar idéntico carácter por carácter: `llm/respuestas.preguntar` reutiliza una respuesta guardada solo si el prompt es el mismo. Cualquier cambio en un prompt (o en lo que se le pasa: hechos, diff, límites) obliga a volver a preguntar al modelo.

## Las reglas

Cada regla es una clase de `reglas/` con la interfaz de `reglas/base.py`:

```python
class Regla:
    nombre = "..."
    def aplicar(self, ctx: Contexto) -> Contexto: ...
```

`Contexto` lleva el par, los hechos (`hA`, `hB`), el historial (`hisA`, `hisB`), las respuestas del modelo (`respA`, `respB`), los cambios del inventario, los del modelo (`cambios_llm`), los cambios finales (`cambios`), lo de fuera de C100 (`no_c100`), los descartados y algunos intermedios que una regla deja para otra (`texto_cambiado`, `sep_extra`, `sin_sosten`, `frag_resumen`).

Los cambios son dicts (ver `modelos.Cambio`). Su orden de claves y las claves opcionales que añaden las reglas deciden cómo sale el `.json`.

El orden está en `pipeline.REGLAS`, con un comentario por regla que dice por qué va ahí:

| # | Regla | Archivo | Origen |
|---|---|---|---|
| 1 | "otro" → otros_metadatos | `otro_a_otros.py` | |
| 2 | Respaldo: la cita tiene que estar en lo que cambió | `respaldo.py` | |
| 3 | Archivo de un cambio sin archivo, por su cita | `archivo_por_cita.py` | 17-nov, N03 |
| 4 | Citas con nombres de trozos → re-sharding | `resharding_cita.py` | |
| 5 | Formato y separador solo si los midió el inventario | `formato_separador.py` | 18-nov |
| 6 | Misma licencia escrita de otra forma | `licencia.py` | |
| 7 | Archivo del cambio que no existe en una versión | `archivo_inexistente.py` | 22-nov, P15 |
| 8 | Archivos ajenos y fuera de C100 del inventario | `fuera_c100.py` | |
| 9 | Unión con el inventario y el separador declarado | `unir_inventario.py` | |
| 10 | Agrupar otros_metadatos del mismo archivo | `agrupar_otros.py` | P06 |
| 11 | Temporal por subtipo | `temporal.py` | 18-nov |
| 12 | Cabecera YAML del README | `cabecera_yaml.py` | 15-nov |
| 13 | Modalidad | `modalidad.py` | 15-nov |
| 14 | Split y temporal sin sostén | `sin_sosten.py` | 16-nov, P20 |
| 15 | Cabecera contada dos veces, split de `configs` y split desde `dataset_info` | `cabecera_duplicada.py` | 19-nov N01; 21-nov P07/P09; 23-nov P11 |
| 16 | Descartar lo marcado sin sostén | `descartar_sin_sosten.py` | |
| 17 | LeRobot: `meta/info.json` campo a campo, `meta/stats.json` y formato solo en `meta/` (no cuenta) | `lerobot.py` | 4-dic, v0.1 (antes de documentos) |
| 17b | Croissant: versión, fechas y campos RAI (`rai:*`) → C000, sin modelo | `croissant.py` | 4-dic, filas 5 y 8 (antes de documentos) |
| 18 | Documentos que cambiaron y nadie cita | `documentos.py` | 19-nov, P20 (va después de los filtros) |
| 19 | Citation | `cita.py` | 18-nov; P02, P20 |
| 20 | Source sin modelo: dominio de alojamiento (F1) y modelo generador (F3) | `fuente.py` | 23-nov, P01 y P04 (va después de documentos y cita) |
| 21 | Reorganización (grupo D: C610 renombrar, C710 repartir; no tabular: no cuenta) | `reorganizacion.py` | 4-dic, v0.1 |
| 22 | Fragmentación (diagrama MultiFile) | `fragmentacion.py` | 20-nov; 21-nov P03, P09, N05 |
| 23 | Contribuidores (C000); fecha y commits pasan a `datos_par`, no cuentan | `historial.py` | 18-nov; 8-dic |
| 24 | Tamaño real (no cuenta: P2) | `tamano_real.py` | 20-nov |
| 25 | Texto libre → C000 o C100 (4ª pregunta al modelo) | `clasificar.py` | 4-dic, v0.1 |
| 26 | Orden, descripción por defecto, código v0.1 y regla de derivadas | `finalizar.py` | 21-nov, N03; 4-dic |

Las reglas que comparan archivos (temporal, cabecera YAML, cita, fragmentación…) tienen además una función `regla_*` que devuelve los cambios nuevos y que se puede probar sola. La clase decide cómo se unen con lo que ya hay.

Las interpretaciones de la taxonomía están en [decisiones/](decisiones/README.md).

## Cómo añadir una regla

1. Crea `agente/reglas/<nombre>.py` con una clase que herede de `Regla`, con `nombre`, una docstring y `aplicar(ctx) -> ctx`. Pon en un comentario el caso que la originó (par y fecha), como las demás.
2. Si la regla necesita un dato que no está en `Contexto`, añádelo en `reglas/base.py` con un valor por defecto.
3. Añádela a `pipeline.REGLAS` en su sitio, con un comentario que diga por qué va ahí (qué necesita de las reglas anteriores y qué deja a las siguientes).
4. Si la regla crea un elemento nuevo, dale papel en `elementos` de `mlevol/taxonomia.json` (el único sitio de los códigos; ver mlevol/README.md) y su sitio en el orden de `reglas/finalizar.py`. Si no, es texto libre: C000 o C100 según el modelo (P4: no hay lista cerrada).
5. Escribe un test pequeño en `tests/test_reglas_<nombre>.py` con fixtures mínimos en `tests/fixtures/` (ver `tests/_ayuda.py`: cache temporal y hechos mínimos).
6. Corre los tests de reglas y el de regresión. Si el test de regresión muestra diferencias, revísalas a mano: una regla nueva **debe** cambiar algunos informes. Cuando estén bien, regenera `resultados_referencia/` a propósito, nunca para tapar una diferencia que no se entiende.

## Tests

```bash
venv/Scripts/python -m unittest discover -s tests -p "test_reglas_*.py"   # reglas, sin red ni modelo (segundos)
venv/Scripts/python tests/test_regresion.py                               # regresión completa (Ollama abierto)
venv/Scripts/python -m unittest discover -s tests                         # todo
```

El test de regresión corre `analizar todos` con `pares.csv` y con `pares_nuevos.csv` (`--backend ollama --modelo qwen2.5:7b`) y `evaluar`, y compara `resultados/` con `resultados_referencia/`. Ignora las líneas con "consultado" y `ultima_ejecucion.txt`, y falla si cambia algo en `cache/`.
