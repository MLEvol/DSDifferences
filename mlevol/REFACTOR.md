# Refactor de agente_c100.py al paquete `agente/` (22-nov)

**Estado actual (23-nov):** 47 tests OK · regresión con 0 diferencias · piso sin modelo (`--backend ninguno`): grupo A 7/7 y grupo C 5/5 · 0 extras.

`agente_c100.py` (2 963 líneas) pasó a ser un paquete Python, `agente/`, **sin cambiar el comportamiento**: los prompts, los informes `.md` y `.json` y la salida en pantalla son idénticos. `agente_c100.py` queda como envoltorio delgado (225 líneas, casi todas re-exportaciones) y los comandos del README son los mismos.

El original está en `../agente_c100_respaldo_2026-11-22.zip`.

## Resultado de los tests

| Prueba | Resultado |
|---|---|
| `tests/test_regresion.py` (analizar `pares.csv` + analizar `pares_nuevos.csv` + evaluar, `--backend ollama --modelo qwen2.5:7b`) | **0 diferencias** con `resultados_referencia/` después de cada paso (ver abajo) y al final; `cache/` sin cambios |
| `tests/test_reglas_*.py` (5 archivos) | **22 tests, todos OK** (0,1 s) |
| `venv/Scripts/python -m unittest discover -s tests` (comando oficial: reglas + regresión) | **23 tests, OK** (61 s) |
| `--backend ninguno`, original frente a nuevo, en copias de `cache/` en el directorio temporal: `analizar todos` (los 20 pares y los 8 nuevos) y `evaluar` | `resultados/` idénticos; salida de pantalla idéntica (salvo los minutos y la ruta de la carpeta) |
| `verificar P01`, original frente a nuevo (solo lectura en Hugging Face, en la copia temporal) | Misma salida |
| `listar` | Misma salida |
| `servidor/estimar_servidor.py` | Importa `agente_c100` y encuentra sus 7 funciones (`cargar_env`, `clasificar_metadatos`, `es_oculto`, `es_codigo`, `es_ajeno`, `extension`, `sin_cabecera`) |
| `servidor/elegir_pares_nuevos.py` | No importa `agente_c100`; sigue funcionando sin cambios |
| `cache/`, `.env`, `venv/`, zip de respaldo | Sin modificar (0 archivos de `cache/` modificados desde las 15:00) |

Pasos y test de regresión después de cada uno (todos con 0 diferencias):

1. Etapa 1: `config`, `util`, `hf/`, `externos/`.
2. Etapa 2: `recoleccion/`.
3. Etapa 3: `llm/`, `reglas/` (funciones) y `taxonomia`. Comprueba que los prompts no cambian y que los límites de Ollama se aplican igual.
4. Etapa 4: `pipeline`, `informe/`, `evaluacion/`, `cli`.
5. `agente_c100.py` como envoltorio delgado.
6. Fase 2: reglas como clases y `pipeline.REGLAS`.
7. Fase 3: `print` → `logging`.
8. Fase 3: docstrings.
9. Final, después de los tests de reglas y de la documentación.

## Diferencias que no se pudieron eliminar

**Ninguna en las salidas.** Las únicas diferencias de comportamiento son deliberadas:

- **`_es_transitorio` arreglado (paso previo, aprobado):** antes hacía `import requests`, que no está instalado (huggingface_hub 2.x usa httpx, que aquí se llama `httpx2`). Un error de Hugging Face durante un reintento acababa en `ModuleNotFoundError`. Ahora `requests` y `httpx2`/`httpx` son opcionales y se reconocen sus excepciones: `TransportError`, y `HTTPStatusError` con 429 o ≥ 500, se reintentan. Probado sin red con 11 errores simulados.
- **Mensajes con `logging`:** en la línea de comandos salen igual (mismo texto, por la salida estándar). Si alguien importa `agente_c100` como biblioteca sin llamar a `main()`, los mensajes de nivel INFO no se ven, salvo que configure el logger `agente_c100`. Las 7 funciones que usa `servidor/` no escriben mensajes.
- **`BASE`** ahora se calcula desde `agente/config.py` (`parents[1]`), así que sigue siendo la carpeta del proyecto: `.env`, `cache/` y `resultados/` no cambian de sitio.

## Línea base (fase 0)

- `resultados/` de antes del refactor se copió a `resultados_antes_22nov/` (respaldo; no se compara).
- Con el código de antes del refactor, más el arreglo de `_es_transitorio`, cambiaron 7 archivos respecto a `resultados_antes_22nov/`:
  - P01 y P11: solo el orden de las líneas C120, que ahora salen ordenadas.
  - P15: el informe de las 14:15 se había generado con un Python sin PyYAML, y ahora la cabecera YAML se lee. Cambió el prompt de P15-B, se volvió a preguntar al modelo y el informe incluye Language, Declared size y las configuraciones.
  - `evaluacion.md` no cambió.
- Aprobado así; ese `resultados/` es `resultados_referencia/`. El test de regresión dio 0 diferencias dos veces seguidas: la salida es determinista.

## Archivos creados

| Archivo | Qué es |
|---|---|
| `agente/` (52 archivos .py) | El paquete; ver la tabla de procedencia y `docs/ARQUITECTURA.md` |
| `agente/externos/normalizacion_mlasset.py` | **Movido** desde la raíz, con la cabecera de atribución intacta; solo cambian `_es_transitorio` (paso previo) y los 2 `print` añadidos por el agente (`log.info`) |
| `agente_c100.py` | Reescrito como envoltorio: docstring, `from agente.… import …` de todos los nombres de antes y `main()` |
| `tests/test_regresion.py` | Test de regresión (script, unittest o pytest) |
| `tests/_ayuda.py` | Cache temporal y hechos mínimos para los tests de reglas |
| `tests/test_reglas_licencia.py` | Licencia igual y archivo inexistente (P15), y el orden entre las dos reglas |
| `tests/test_reglas_separador.py` | Separador por cabecera (N08). El fixture reproduce el fallo: `csv.Sniffer` solo elige la coma |
| `tests/test_reglas_cita.py` | "Citation / links" y "References" no son cita (P20); el BibTeX sí; cambios fuera de la cita (P02) |
| `tests/test_reglas_fragmentacion.py` | Re-sharding = C110; archivos añadidos o quitados = filas nuevas o eliminadas; mismo nombre = sin cambio (P03) |
| `tests/test_reglas_temporal.py` | Periodo, frecuencia y muestreo; rango medido frente a nominal |
| `tests/fixtures/` | README mínimos (`cita_p20`, `cita_real`, `temporal`), TSV y CSV (`separador_n08`), inventarios (`fragmentacion`, `licencia_p15`) |
| `docs/ARQUITECTURA.md` | Flujo, módulos, valores que cambian en ejecución, reglas en orden y cómo añadir una regla |
| `docs/decisiones/` | Índice, las 10 interpretaciones del 21-nov (de `resultados/propuestas_C000_C100_21nov.pdf`) y la regla del 22-nov |
| `requirements.txt` | Antes `requeriments.txt`. Sin `requests`; `huggingface_hub>=1.0`; comentarios sobre httpx y urllib |
| `requirements-dev.txt` | `-r requirements.txt` + `pytest` (opcional) |
| `resultados_referencia/`, `resultados_antes_22nov/` | Línea base del test de regresión y respaldo de antes |
| `README.md` | Actualizado: archivos, estructura, dependencias y tests (los comandos no cambian) |

## Procedencia: función original → módulo nuevo

Copiadas tal cual, con un script que corta `agente_c100.py` por nodos del AST y escribe los imports. El texto de las funciones y de los prompts no cambia. Solo cambian dos cosas: las referencias a valores que cambian en ejecución (`MAX_*`, `PARES_CSV`, `CACHE`, `RESULTADOS`, `REFERENCIA_CSV`), que pasan a `config.NOMBRE`, y los `print`, que pasan a `log.info`. Las líneas (L) son las del original.

| Módulo | Viene de |
|---|---|
| `agente/cli.py` | `verificar` (L2839), `main` (L2892) |
| `agente/config.py` | `BASE` (L96), `CACHE` (L97), `RESULTADOS` (L98), `PARES_CSV` (L99), `REFERENCIA_CSV` (L100), `ELEMENTOS` (L102), `OTROS` (L103), `NO_C100` (L104), `EXT_META` (L107), `NOMBRES_META` (L108), `MAX_JSON_META` (L110), `MAX_META_BYTES` (L111), `MAX_ARCHIVOS_META` (L112), `MAX_POR_CARPETA` (L113), `EXT_CODIGO` (L114), `NOMBRES_AJENOS` (L116), `EXT_AJENOS` (L119), `NOMBRES_META_JSON` (L120), `EXT_TEXTO_TABULAR` (L122), `EXT_RECURSOS` (L125), `MAX_RECURSOS` (L126), `REORG` (L127), `FRAGMENTOS` (L128), `CODIGO` (L129), `CITA` (L130), `OTROS_ANALISIS` (L131), `TEMPORAL_SUB` (L132), `MAX_CABECERAS` (L137), `BYTES_CABECERA` (L138), `MAX_POR_ARCHIVO` (L141), `MAX_CONTEXTO` (L142), `MAX_DIFF_POR_ARCHIVO` (L143), `MAX_DIFF` (L144), `ajustar_limites_a_ollama` (L147), `MODELOS_POR_DEFECTO` (L164), `EXT_TABLA` (L644), `UMBRAL_REPETIDAS` (L645), `MAX_MB_FILAS` (L648), `MAX_COMPARACIONES` (L649) |
| `agente/evaluacion/evaluar.py` | `evaluar` (L2647) |
| `agente/hf/cache.py` | `dir_version` (L327) |
| `agente/hf/cliente.py` | `_hf` (L92) |
| `agente/informe/par.py` | `_celda` (L2548), `informe_par` (L2555) |
| `agente/llm/backends.py` | `_contexto_ssl` (L1106), `_post` (L1114), `llamar_modelo` (L1125), `comprobar_ollama` (L2809) |
| `agente/llm/prompts.py` | `DEFINICIONES` (L935), `PROMPT_SISTEMA` (L943), `contexto_version` (L949), `prompt_extraccion` (L993), `prompt_comparacion` (L1063) |
| `agente/llm/respuestas.py` | `extraer_json` (L1169), `preguntar` (L1182), `_lista_de_dicts` (L1209), `normalizar_cambios` (L1218), `licencia_normalizada` (L1236), `extraer_version` (L2195) |
| `agente/pipeline.py` | `analizar` (L2214) |
| `agente/recoleccion/hechos_version.py` | `hechos_version` (L437), `diff_metadatos` (L1016), `lineas_cambiadas` (L1367), `tamano_real` (L2061), `datos_version` (L2146) |
| `agente/recoleccion/historial.py` | `historial_version` (L1988) |
| `agente/recoleccion/inventario.py` | `clasificar_metadatos` (L232), `recolectar` (L331), `recolectar_version` (L354), `bajar_metadatos` (L419) |
| `agente/recoleccion/metadatos.py` | `detectar_separador` (L273), `nombre_sep` (L307), `front_matter` (L311), `textos_meta` (L1314), `sin_cabecera` (L1462), `MODALIDAD_EXT` (L1488), `_modalidades` (L1750), `detectar_decimal` (L1784), `es_readme` (L1917), `lineas_cabecera_readme` (L1921) |
| `agente/reglas/cabecera_yaml.py` | `CLAVES_YAML` (L1480), `CLAVES_PROPIAS` (L1487), `_licencia_norm` (L1513), `_configs` (L1523), `_clave_num` (L1549), `_buscar_clases` (L1553), `_tipo` (L1569), `_infos` (L1575), `regla_cabecera_yaml` (L1601) |
| `agente/reglas/cita.py` | `es_archivo_cita` (L1841), `MARCA_CITA` (L1846), `lineas_de_cita` (L1850), `regla_cita` (L1931) |
| `agente/reglas/documentos.py` | `regla_documentos` (L1417) |
| `agente/reglas/fragmentacion.py` | `patron_archivo` (L652), `sin_extension` (L660), `_abrir_dato` (L665), `leer_columnas` (L677), `_leer_columnas` (L687), `_leer_tabla` (L715), `filas_repetidas` (L737), `columnas_version` (L772), `tablas_version` (L796), `regla_fragmentacion` (L806) |
| `agente/reglas/historial.py` | `regla_historial` (L2024) |
| `agente/reglas/inventario.py` | `cambios_inventario` (L491) |
| `agente/reglas/modalidad.py` | `regla_modalidad` (L1755) |
| `agente/reglas/reorganizacion.py` | `regla_reorganizacion` (L557) |
| `agente/reglas/separador.py` | `CANON_SEP` (L1772), `PATRONES_SEP_DECL` (L1776), `separadores_declarados` (L1802), `regla_separador_extra` (L1815) |
| `agente/reglas/tamano_real.py` | `regla_tamano_real` (L2065) |
| `agente/reglas/temporal.py` | `ANIO` (L1251), `PATRONES_RANGO` (L1252), `PATRONES_FRECUENCIA` (L1258), `FREC` (L1266), `_PUB` (L1271), `_REC` (L1272), `_MUE` (L1273), `PATRONES_FREC_TEXTO` (L1275), `NORMA_FREC` (L1283), `UNIDADES` (L1291), `UNA_VEZ` (L1295), `_norma_frec` (L1299), `_numero` (L1319), `marcas_temporales` (L1327), `subtipo_temporal` (L1357), `regla_temporal` (L1386) |
| `agente/taxonomia.py` | `ETIQUETAS` (L1472), `NOMBRE_ETIQUETA` (L1474), `NODO` (L2079), `C110` (L2090), `C120` (L2091), `CONFIGS` (L2092), `ARBOL` (L2093), `FUERA_ESQUEMA` (L2118), `FILAS_ANADIDAS` (L2119), `nodo_c000` (L2122) |
| `agente/util.py` | `cargar_env` (L174), `leer_pares` (L188), `leer_texto` (L193), `extension` (L200), `carpeta` (L208), `raiz_nombre` (L212), `es_oculto` (L219), `es_ajeno` (L223), `es_codigo` (L228), `_conj` (L1496), `_txt` (L1508), `_mb` (L2057), `_palabras` (L2172), `tiene_respaldo` (L2176), `aviso_final` (L2827) |
| `agente/externos/__init__.py` | El `try: import normalizacion_mlasset as mla` (L86–89) |
| `agente/modelos.py` | Nuevo: `TypedDict` de `Cambio`, `HechosVersion` y `ResultadoPar` (solo tipos; en ejecución siguen siendo dicts) |
| `agente/reglas/base.py` | Nuevo: `Contexto` y `Regla` |

Bloques de `analizar()` (L2214–2545) convertidos en reglas, en este orden en `pipeline.REGLAS`:

| Regla (archivo) | Líneas originales |
|---|---|
| `OtroAOtrosMetadatos` (`otro_a_otros.py`) | L2238–2243 |
| `Respaldo` (`respaldo.py`) | L2245–2254 |
| `ArchivoPorCita` (`archivo_por_cita.py`) | L2256–2267 |
| `ReshardingEnCita` (`resharding_cita.py`) | L2269–2276 |
| `FormatoSeparadorMedidos` (`formato_separador.py`) | L2278–2289 |
| `LicenciaIgual` (`licencia.py`) | L2291–2300 |
| `ArchivoInexistente` (`archivo_inexistente.py`) | L2302–2324 |
| `FueraC100` (`fuera_c100.py`) | L2326–2339 |
| `UnirInventario` (`unir_inventario.py`) | L2341–2359 |
| `AgruparOtrosPorArchivo` (`agrupar_otros.py`) | L2360–2379 |
| `ReglaTemporal` (`temporal.py`) | L2381–2395 |
| `ReglaCabeceraYaml` (`cabecera_yaml.py`) y `ReglaModalidad` (`modalidad.py`) | L2397–2409 |
| `SplitTemporalSinSosten` (`sin_sosten.py`) | L2411–2436 |
| `CabeceraDuplicada` (`cabecera_duplicada.py`) | L2437–2465 |
| `DescartarSinSosten` (`descartar_sin_sosten.py`) | L2466–2467 |
| `ReglaDocumentos` (`documentos.py`) | L2469–2471 |
| `ReglaCita` (`cita.py`) | L2472–2473 |
| `ReglaReorganizacion` (`reorganizacion.py`) | L2475–2488 |
| `ReglaFragmentacion` (`fragmentacion.py`) | L2490–2512 |
| `ReglaHistorial` (`historial.py`) | L2514–2515 |
| `ReglaTamanoReal` (`tamano_real.py`) | L2516–2517 |
| `Finalizar` (`finalizar.py`) | L2519–2526 |

El resto de `analizar()` (recolectar si falta, hechos, preguntas al modelo, armar el resultado y escribir `.json` y `.md`) sigue en `pipeline.analizar`.

### Cambios respecto al plan

- **`aviso_final` está en `util.py`, no en `cli.py`:** la usan `cli.py` y `llm/backends.comprobar_ollama`. En `cli.py` habría creado un import circular.
- **`_modalidades`, `MODALIDAD_EXT` y `detectar_decimal` están en `recoleccion/metadatos.py`:** son mediciones que necesita `hechos_version`. Las reglas de modalidad y separador las importan desde ahí.
- **`ETIQUETAS` y `NOMBRE_ETIQUETA` están en `taxonomia.py`**, porque son nodos de la taxonomía. `taxonomia.nodo_c000` usa `subtipo_temporal` de `reglas/temporal.py`, igual que antes.
- **La regla de la cabecera YAML y la de modalidad son dos clases:** antes era un solo bucle sobre `regla_cabecera_yaml(hA, hB) + regla_modalidad(hA, hB)`. Es equivalente, porque `regla_modalidad` solo depende de los hechos, y comparten `unir_con_modelo`.
- **`cambios_inventario` (`reglas/inventario.py`) sigue siendo una función:** se usa antes de preguntar al modelo, porque el prompt de comparación la necesita, así que no puede ser una regla del pipeline.
- **`ultima_ejecucion.txt` no se compara** en el test de regresión: lleva la fecha, la hora y los minutos de cada ejecución.

## Pendiente

- **pytest no se probó:** no está instalado y `venv/` no se podía tocar. Los tests están escritos con `unittest`, que pytest también ejecuta, y `tests/_ayuda.py` añade la raíz a `sys.path`. Para probarlo: `pip install -r requirements-dev.txt && pytest tests`.
- **`requirements-lock.txt` no cambió:** no tiene `requests` (ya no hace falta) ni `pytest` (es de desarrollo).
- **`--backend hf` y `--backend anthropic`** no se ejecutaron, para no gastar llamadas. Su código (`llm/backends.llamar_modelo`) se movió sin cambios, y la caché y los prompts son comunes a todos los backends.
- **El test de regresión necesita Ollama abierto**, porque `comprobar_ollama` lo exige aunque todo esté en caché. Tarda unos 2 minutos.
- **`resultados_antes_22nov/`** es solo un respaldo de la fase 0; se puede borrar cuando ya no haga falta.
- **Las interpretaciones del 21-nov** siguen pendientes de confirmar por Alberto (`docs/decisiones/`).
- **Fuera del alcance:** `verificar_BC.py`, `terceros/` y `servidor/` no se tocaron.
- **Resumen de fragmentación estructurado:** evaluar lee las notas de texto de la fragmentación; a futuro, guardar el resumen de fragmentación como campo estructurado en los .json (cambia los P*.json, requiere actualizar la referencia).
- **Reglas de Source (23-nov):** falta validar F1 y F3 con pares nuevos; se diseñaron con los mismos 28 pares con los que se evalúan.

## 23-nov

Tres cambios pequeños, con el test de regresión después de cada uno: **0 diferencias** las tres veces. Ninguna respuesta guardada se reescribió y ningún prompt cambió.

1. **Semilla de Ollama** (`agente/llm/backends.py`): `options.seed` = `OLLAMA_SEED` (por defecto 42), con `semilla_ollama()`. Está documentado en el código que, con temperatura 0, la semilla solo influye en los reintentos con temperatura 0.3 y que no garantiza respuestas idénticas.
2. **Trazabilidad de las respuestas nuevas:**
   - `comprobar_ollama` consulta una vez por ejecución `GET /api/version` y el digest del modelo en `GET /api/tags`, y los guarda en `config.OLLAMA_VERSION` y `config.OLLAMA_DIGEST`.
   - `preguntar()` añade `ollama_version`, `modelo_digest` y `seed` solo cuando guarda una respuesta **nueva**; con otros backends, `null`.
   - La condición para reutilizar la caché sigue siendo modelo + prompt. Las respuestas guardadas de antes, sin esos campos, se reutilizan sin reescribirlas.
3. **Regla del split desde `dataset_info`** (`agente/reglas/cabecera_duplicada.py`, caso P11):
   - Descarta un split del modelo cuya cita son líneas de `dataset_info` (`splits:`, `num_bytes`, `num_examples`, `dataset_size`, `download_size`) y que solo está en la cabecera del README, si la regla de la cabecera no reportó un cambio de split.
   - Motivo: "el split citado viene de dataset_info (tamaño declarado), y la cabecera no declara splits nuevos".
   - **Condición añadida, aprobada:** la cabecera de B tampoco puede declarar ningún nombre de split que no estuviera en A (`nombres_split`, en `configs` y `dataset_info`). Con la condición literal, la regresión cambiaba **N05**. Allí el README es nuevo en B y declara `train` y `validation` dentro de una configuración nueva, que la cabecera reporta como "configuraciones", no como "split". El split se descartaba con un motivo falso.
   - Con la condición añadida: P11 se descarta; P03 (`pooled`), P04 (`dataset_split_thresholds.json`) y N05 se mantienen.
   - Decisión en `docs/decisiones/23nov-split-desde-dataset-info.md`.

Archivos: `agente/llm/backends.py`, `agente/llm/respuestas.py`, `agente/config.py`, `agente/reglas/cabecera_duplicada.py`, `agente_c100.py` (re-exporta `semilla_ollama`), `tests/test_reglas_split.py`, `tests/test_trazabilidad.py`, `tests/fixtures/split_p11`, `split_p03`, `split_p04` y `split_n05`, `docs/decisiones/` (archivo nuevo e índice), `docs/ARQUITECTURA.md` y `README.md` (`OLLAMA_SEED`).

Tests:
- `tests/test_regresion.py`: **0 diferencias**, `cache/` sin cambios.
- `tests/test_reglas_split.py`: **5 tests OK** (P11 se descarta; P03 de dos formas, N05 y P04 se mantienen). Comprobado que el de P11 falla sin la regla y el de N05 sin la condición de nombres de split.
- `tests/test_trazabilidad.py`: **5 tests OK**, sin red. Cubren la semilla en las opciones, la versión y el digest, `null` con otros backends y la caché sin cambios.
- `venv/Scripts/python -m unittest discover -s tests`: **33 tests OK** (27 de reglas y trazabilidad, más la regresión).
- Comprobación aparte: `cache/` coincide archivo por archivo con `../agente_c100_respaldo_2026-11-22.zip` (715 archivos). Solo cambió la fecha de la carpeta `cache/` (22-nov, 16:42), no la de ningún archivo.

## 23-nov: reglas de fuente

Objetivo: depender menos del modelo. El diagnóstico (fase 1, sin cambiar código) está en `docs/diagnostico-fuente-23nov.md`.
- **Sin modelo** (`--backend ninguno`, en `agente_c100_prueba`), el grupo A se quedaba en **5 de 7**.
- **Las 2 filas que faltaban** eran las de Source (P01-4 y P04-33), que solo encontraba el modelo y que no salieron en la corrida desde cero.

**Reglas aprobadas** (`agente/reglas/fuente.py`, `ReglaFuente`, regla 19 de `pipeline.REGLAS`, después de documentos y cita). Las dos miran solo archivos de metadatos presentes en A y en B.
- **F1 (P01): cambia el dominio donde se aloja el dataset.** Una línea quitada y una añadida tienen la misma clave de ubicación (`url`, `@id`, `homepage`, `repository`, `download_url`, `sameAs`) con dominios distintos, y el dominio de A ya no está en ningún metadato de B.
- **F3 (P04): cambia el modelo declarado como generador.** Cambian las familias de modelos en las líneas etiquetadas como generador (`**Generator**:`, `| Generator |`…).
- **Unión con el modelo:** como mucho un cambio `fuente` por par, con origen `regla`. Si el modelo ya lo reportó, el suyo pasa a `ambos` y se anota `regla`.
- **No aprobada:** F2 (el nombre del dataset gana o pierde un modelo), porque estaba hecha a la medida de P04, que ya cubre F3.
- **Límite:** las reglas se diseñaron con los mismos 28 pares con los que se evalúan. Su precisión con datasets nuevos no está medida (ver `docs/decisiones/23nov-reglas-fuente.md`).

**Evaluación:** columna "Origen" (regla / modelo / ambos) en el detalle del grupo A, y una línea con cuántas filas tienen origen regla o ambos.

**Regresión:** 5 diferencias a propósito, revisadas y aprobadas una a una.
- **P01.json/.md y P04.json/.md:** solo cambia el `fuente` del modelo; `origen` pasa de `modelo` a `ambos` y se añade `regla`.
- **evaluacion.md:** la línea nueva y la columna "Origen".
- **Referencia:** la vieja se guardó en `resultados_referencia_22nov/`, y en `resultados_referencia/` se copiaron solo esos 5 archivos. Después, la regresión volvió a **0 diferencias**.

Archivos: `agente/reglas/fuente.py` (nuevo), `agente/pipeline.py`, `agente/evaluacion/evaluar.py`, `tests/test_reglas_fuente.py` y `tests/fixtures/fuente_p01`, `fuente_p03`, `fuente_p04`, `fuente_p06`, `fuente_p09`, `fuente_p15` y `fuente_p20` (extractos literales de los metadatos), `docs/diagnostico-fuente-23nov.md`, `docs/decisiones/23nov-reglas-fuente.md` (más el índice) y `docs/ARQUITECTURA.md`.

Tests:
- `tests/test_reglas_fuente.py`: **10 tests OK**.
  - **Saltan:** P01 con F1 y P04 con F3.
  - **No saltan:** P06 (url del BibTeX), P09 y P20 (mismo dominio, otro dueño), P03 (Gemini en texto libre), P15 (README nuevo) y un caso inventado con la misma clave y el mismo dominio.
  - **Unión con el modelo:** "ambos" o "regla".
  - **Comprobación:** si F1 aceptara `url =`, falla el test de P06; si F3 mirara cualquier línea con "generat…", falla el de P03.
- `tests/test_regresion.py`: **0 diferencias** tras actualizar la referencia; `cache/` sin cambios.
- `venv/Scripts/python -m unittest discover -s tests`: **43 tests OK**.

**Piso sin modelo del grupo A** (`agente_c100_prueba`, `--backend ninguno`): **7 de 7**, todas con origen regla. Source solo sale en P01 y P04, sin extras.

### 23-nov: métrica del grupo C y nombre de la línea del grupo A (cambio aparte)

Solo cambia `agente/evaluacion/evaluar.py`; las reglas y los `P*.json` no cambian.
- **"Grupo C reconocido"** cuenta también lo que ve la regla de fragmentación, además de `tablas_nuevas_o_eliminadas` del modelo o del inventario (`tablas_vistas_por_fragmentacion`):
  - tabla solo en A o en B;
  - filas nuevas o eliminadas (`fragmentos`, y tablas sin tabulares en la otra versión, N05);
  - **definición amplia, aprobada:** una tabla que solo está en una versión, aunque la fragmentación la ignore por filas repetidas. La métrica mide si se reconoce, no qué se decide. En P09 se escribe "vista por la fragmentación; se ignora por filas repetidas (diagrama MultiFile)", así que P09 cuenta por sus parquet y no por los archivos no tabulares del inventario.
- **Sección nueva en `evaluacion.md`:** "Detalle del grupo C", con lo que ve la fragmentación y lo que dicen el modelo o el inventario en cada fila.
- **La línea del grupo A se renombró** a "Grupo A con respaldo de reglas en esta corrida: X de 7 (el piso sin modelo se mide con --backend ninguno)", para que no se confunda con el piso.
- **Regresión:** solo cambió `evaluacion.md`, revisado y aprobado. Se copió a `resultados_referencia/` y la regresión volvió a **0 diferencias**.
- **Tests:** `tests/test_evaluar_grupo_c.py`, **4 tests OK**. Lee las notas de texto, así que falla si cambia su redacción; ya encontró un destino repetido en el texto de P09, que se corrigió. `unittest discover -s tests`: **47 tests OK**.
- **Piso sin modelo** (`agente_c100_prueba`, `--backend ninguno`): **grupo C 5 de 5** (antes 2 de 5), y las 5 filas las ve la fragmentación. **Grupo A 7 de 7.**
