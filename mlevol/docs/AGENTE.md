# Agente C000 y C100: cambios de metadatos y de fragmentación entre versiones de un dataset

Proyecto aparte de la herramienta de Joan. Detecta, entre dos versiones de un dataset de Hugging Face, los cambios de **metadatos (C000)** y de **fragmentación (C100)**, y los compara con la revisión manual del Excel.

Taxonomía del 20-nov (PostPaper, de Alberto): **"Dataset metadata (C000)"** es lo que antes llamábamos C100, y **"Storage › Fragmentation (C100)"** tiene **Horizontal (C110)** y **Vertical (C120)**. Las dos ramas son de este agente. C120 se descarta y no sale. La carpeta y los archivos conservan el nombre `c100`.

## Taxonomía (20-nov) y de dónde sale cada nodo

Cada cambio del informe lleva su **código**, su **nodo** de la taxonomía y si **interesa**. Cada informe empieza con un resumen nodo por nodo, una tabla con el valor de cada nodo en las dos versiones y la fragmentación de cada versión.

| Nodo | Cómo lo obtiene el agente | Elemento interno |
|---|---|---|
| License | Cabecera YAML (normalizada) y modelo | `licencia` |
| Language | Cabecera YAML (`language`, `multilinguality`) | `idioma` |
| Modality | Extensiones de los archivos de datos | `modalidad` |
| Format | Inventario de archivos | `formato` |
| Source | Modelo (texto del README) y cabecera YAML (`source_datasets`, creadores) | `fuente`, `procedencia` |
| Temporal › Data collection periods | Regla de rangos de años y modelo | `temporal` (subtipo `periodo`) |
| Temporal › Frecuencia de recolección o publicación | Regla de frecuencias: *updated monthly*, *scraped every day*, *se actualiza cada mes* | `temporal` (subtipo `frecuencia`) |
| Temporal › Sampling frequency | Regla de `fps`, `Hz`, `kHz`, `sampling_rate`, *hourly readings*, *5-minute intervals* | `temporal` (subtipo `muestreo`) |
| Field delimiter | Primeras líneas de los CSV/TSV (coma, punto y coma, tabulador, barra), separador declarado en el texto y separador decimal (3.14 o 3,14) | `separador` |
| Train/Test split | Modelo y cabecera YAML (`configs`, `dataset_info`) | `split` |
| Description of categorical values (Order and meaning) | Cabecera YAML (`class_label`): distingue "otras clases" de "las mismas clases en otro orden" | `valores_categoricos` |
| Other › Relevant › Creation date › Repository | No cambia entre versiones: aparece en los datos por versión | — |
| Other › Relevant › Creation date › Version | Fecha del commit de cada versión | `fecha_version` |
| Other › Relevant › Downloads y Likes | Hugging Face solo da el valor **actual**: aparece en los datos por versión, con la fecha de consulta | — |
| Other › Relevant › Commits y Contributors | Historial de commits hasta cada versión (sin modelo) | `commits`, `contribuidores` |
| Other › Relevant › Real size | Suma del tamaño de los archivos de datos de cada versión | `tamano_real` |
| Other › Irrelevant › Declared size | `size_categories` y filas o bytes de `dataset_info`. Se marca "no (irrelevante)" | `tamano_declarado` |
| Other › Irrelevant › Citation | Sección Citation del README (solo si tiene una cita de verdad), bloques BibTeX y `CITATION.cff`. Se marca "no (irrelevante)" | `cita` |
| Other › Irrelevant › Libraries, Hosting platforms, Regions | No se reportan | — |
| Storage › Fragmentation › Horizontal (C110) | Los mismos datos, con las mismas columnas, repartidos de otra forma (re-sharding, renombrar, reagrupar). Regla de fragmentación y regla de reorganización (grupo D) | `reorganizacion` |
| Archivos añadidos o quitados con las mismas columnas | **No es C110** (propuesta del 21-nov): el diagrama los une, así que son filas nuevas o eliminadas (C421/C422, herramienta de Joan). Se anotan, pero no salen | `fragmentos` |
| Storage › Fragmentation › Vertical (C120) | Columnas distintas entre archivos: se anota en el informe, pero no sale | — |
| Storage › Fragmentation (C100) › configuraciones | Configuraciones nuevas o eliminadas de la cabecera YAML: "sí" solo si el par tiene un C110 firme; si son tablas con otras columnas o con más filas, "no" | `configuraciones` |
| Fuera de la taxonomía (no sale) | Propuesta del 21-nov: tarea, etiquetas libres, nombre, columnas declaradas, acceso y otros cambios de texto (grupo B). Se detectan, pero no salen | — |

## Piezas reutilizadas de MLAssetSelection (22-nov)

`agente/externos/normalizacion_mlasset.py` trae código de MLAssetSelection (repositorio MLEvol, rama `main`, commit `7f17a3f`), con la cabecera que indica de qué archivo sale cada parte:

| Pieza | Archivo original | Para qué la usa el agente |
|---|---|---|
| Normalización de idiomas a ISO 639-3 (`classify_tag`, `resolve_language`) | `shared/utils/language_normalization.py` | **Language:** `en`, `eng` y `English` son el mismo idioma (`eng`); `und` se descarta. Los mismos códigos que MLAssetSelection. El agente añade que `fr-FR` o `pt_BR` cuenten como su idioma |
| Normalización y alias de valores (`_normalize_tag_value`, `CATEGORY_VALUE_ALIASES`) | `shared/utils/insert_new_datasets/openml/populate_openml_staging_from_raw.py` | **License:** `Llama 2 Community License` = `llama2`, `other-specified-in-description` = `other`, antes de la normalización del agente |
| `parse_tag` | `shared/utils/insert_new_models/upsert_from_staging.py` | Leer etiquetas `categoría:valor` |
| Reintentos (5 intentos, esperas de 25, 50 y 100 s) | `shared/utils/utils_funcs.py:fetch_page`, `shared/utils/commits/commit_operations.py` | **Todas las llamadas a Hugging Face** del agente: versiones, lista de archivos, metadatos, inicio de los CSV, columnas, historial de commits. Solo se reintenta lo que se arregla esperando (429, errores 5xx, cortes); un repositorio inexistente, privado o gated falla enseguida |

Necesita `pycountry` y `tenacity`. Si faltan, el agente funciona como antes: sin normalizar idiomas o sin reintentos.

## Fragmentación (C100) con el diagrama "MultiFile Management"

Para cada versión, con los archivos tabulares (CSV, TSV, Parquet, JSONL y JSON, los mismos de la herramienta de Joan):

1. **Columnas de cada archivo.** Se lee un archivo por patrón (los que solo cambian en números, como `train-00000-of-00003`, son trozos de lo mismo). CSV/TSV: la primera línea. Parquet: el esquema del final del archivo, que son unos KB. JSONL/JSON: las claves del primer registro. No se bajan los datos. Se guarda en `cache/<par>/<A o B>/columnas.json`.
2. **Tablas.** Los archivos con las mismas columnas son una tabla repartida en varios archivos (horizontal). Archivos de formatos distintos con las mismas columnas también son la misma tabla.
3. **Filas repetidas.** Si el archivo pequeño está casi entero dentro del grande (al menos el 90 % de sus filas, propuesta del 21-nov), **se ignora el más pequeño**; si solo comparten algunas filas, se unen. Solo se comprueba en las tablas que cambian de archivos entre A y B. Aquí sí se bajan los archivos, con un tope de 100 MB por archivo (`MAX_MB_FILAS`), a `cache/<par>/<A o B>/datos/`.
4. **Columnas distintas** (C120): no se unen y no salen. Se anotan en el informe.
5. **Comparar A y B.** Si los mismos datos están repartidos en otros archivos, es **C110**. Si solo se añaden o se quitan archivos, **no es C110**: son filas nuevas o eliminadas (C421/C422, de Joan; propuesta del 21-nov). Un cambio solo de formato (mismo nombre, otra extensión) es C000 › Format, no C110.

Si el par ya tenía una `reorganizacion` (grupo D), la descripción de la fragmentación se añade a ese mismo cambio.

Ajustes del 21-nov:
- Se decide por los **nombres** de los archivos: uno que conserva su nombre y cambia de contenido es un cambio de datos (herramienta de Joan), no de fragmentación (P03).
- Una reorganización que solo toca archivos **no tabulares** (PDF, vídeos, imágenes) queda como "pendiente": el diagrama MultiFile no la cubre (P09).
- Un `split` del modelo cuya cita son las líneas de `configs` de la cabecera se descarta: es el mismo cambio que las configuraciones, que se clasifican con la fragmentación (P07 y P09).
- El separador de campos se decide primero por la **cabecera** del archivo: en un TSV cuyos textos llevan comas, el detector elegía la coma y salía un cambio de Field delimiter falso (N08).
- Si una versión no tenía ningún archivo tabular y la otra sí, la tabla nueva no es C120: son filas nuevas o eliminadas (N05).
- (22-nov) Si el archivo de un cambio de licencia, fuente o cita no existe en una versión, el valor de esa versión pasa a "—": en P15 el LICENSE es nuevo en B y el modelo había puesto "CC BY 4.0" en A. Se ve en la sección "Valores corregidos por las reglas" del informe del par.

## Definición que usa

> "This category encompasses changes related to information that describes the dataset as a whole, including its source, licensing, file format, field delimiter, train/test split information, and temporal characteristics such as data collection periods or sampling frequency."

## Cómo funciona

| Paso | Qué hace | ¿Usa modelo? |
|---|---|---|
| 1. Recolectar | Para cada versión descarga solo los archivos de metadatos (README, JSON pequeños, YAML, LICENSE, CHANGELOG…), la lista completa de archivos y las primeras líneas de los CSV/TSV. No descarga los datos. | No |
| 2. Inventario | Mide directamente el **formato** (extensiones de los archivos de datos), el **separador** de los CSV/TSV y la **reorganización** de archivos (grupo D). | No |
| 3. Preguntar | Para cada versión pregunta al modelo por los 6 elementos de la definición: fuente, licencia, formato, separador, split y temporal. Cada respuesta trae una cita literal y el archivo del que sale. | Sí |
| 4. Comparar | Le pasa al modelo solo las **diferencias reales** entre los archivos de metadatos (líneas añadidas o eliminadas, archivos nuevos o eliminados) y lo medido en el inventario. El modelo devuelve la lista de cambios, clasificada en: los 6 elementos, `otros_metadatos` (versión, autores, descripción, documentación…) y cambios que **no** son de metadatos (tablas nuevas o eliminadas, archivos ajenos al dataset). | Sí |
| 5. Reglas | Filtran y completan lo del modelo (ver abajo). | No |
| 6. Evaluar | Compara lo encontrado con `referencia_c100.csv`, que son las 44 filas del Excel que revisamos como C100 (ahora C000 o C110) clasificadas en los grupos A–E de `revision_C100.md`. | No |
| Verificar | Comprueba que las versiones de `pares.csv` siguen existiendo y que ningún tag se ha movido. | No |

## Reglas (sin modelo)

| Regla | Qué hace |
|---|---|
| Respaldo | Un cambio del modelo tiene que citar texto que de verdad cambió entre A y B. Si no, se descarta. |
| Formato y separador | Los mide el inventario. Si solo los reporta el modelo, se descartan. |
| Licencia | Si la licencia de A y la de B son la misma (`CC-BY-4.0` = `cc by 4.0`), no hay cambio. |
| Temporal | Compara los rangos de años ("from 2015 to 2023", "between 2015 and 2024", "2015–2024") y las frecuencias de muestreo (`fps`, `Hz`) en las líneas que cambiaron. Solo cuenta la frecuencia nominal ("30 fps"), no un rango medido ("29.9 – 30.1 fps"). |
| Documentos | Cada archivo de metadatos que cambió y que ningún otro cambio cita se registra como `otros_metadatos`, o como `split` si su nombre contiene "split". |
| Reorganización (grupo D, C100) | Los mismos datos en otros archivos: re-sharding (`-of-00009` → `-of-00006`), archivos renombrados con el mismo contenido (mismo hash o mismo tamaño) y reagrupación (muchos archivos de una extensión pasan a pocos con un tamaño total parecido). Se reporta como `reorganizacion`. |
| Archivos ajenos (grupo E, fuera de C100) | Tokenizadores y pesos de modelos no son del dataset. Los `.py` son scripts, no datos. |
| Recursos | Imágenes y PDF (`.png`, `.gif`, `.pdf`…) no son tablas de datos si hay 5 o menos de esa extensión: son logos o figuras del README. |
| Caché limpia | Con `--forzar` se borra la caché de esa versión antes de descargar, para no mezclar archivos de dos versiones. |
| Cabecera YAML del README (15-nov) | Compara campo a campo, sin modelo y sin tener en cuenta el orden de las listas, los metadatos de las notas de Alberto que están en la cabecera: licencia, idioma (`language`, `multilinguality`), tareas (`task_categories`, `task_ids`), tamaño declarado (`size_categories` y filas o bytes de `dataset_info`), configuraciones y splits (`configs`, configuración por defecto), valores categóricos (`class_label`), columnas declaradas, procedencia (`source_datasets`, `annotations_creators`, `language_creators`), condiciones de acceso (`extra_gated_*`) y etiquetas libres (`tags`). El resto de campos (por ejemplo `pretty_name`) va a `otros_metadatos`. La regla de documentos ya no cuenta otra vez la cabecera del README. |
| Modalidad (15-nov) | Imagen, audio, vídeo o 3D según las extensiones de los archivos de datos. |
| Cambio del modelo sin archivo (17-nov) | Se asigna al archivo de metadatos cuyas líneas cambiadas contienen su cita, para que no se cuente dos veces el mismo cambio del README (par N03). |
| README nuevo (17-nov) | Si una configuración aparece o desaparece solo en `dataset_info` (por ejemplo, un README nuevo), se reportan su tamaño declarado, sus columnas y sus splits (par N01). |
| Temporal por subtipo (18-nov) | Además de los rangos de años y los fps/Hz, compara las frecuencias escritas con palabras en las líneas que cambiaron: de recolección o publicación (*updated monthly*, *scraped every day*, *se actualiza cada mes*) y de muestreo (*hourly readings*, *sampled at 16 kHz*, *5-minute intervals*). Un cambio por subtipo. |
| Separador declarado y decimal (18-nov) | Un separador escrito en el texto que cambia (*comma-separated* → *semicolon-separated*, `sep=';'`) y el separador decimal de los números en las primeras líneas de los CSV/TSV. |
| Citation (18-nov) | Lo que cambia en la sección Citation, en un bloque BibTeX o en `CITATION.cff` pasa a `cita` ("Other › Irrelevant"). Una sección "References" no cuenta como cita (P20). Si el mismo documento cambia también fuera de la cita, eso se registra aparte como `otros_metadatos` (P02, 19-nov). |
| Orden de las reglas (19-nov) | La regla de documentos va después de los filtros del modelo: un split o temporal del modelo que luego se descarta ya no tapa el README (P20). |
| Commits y contribuidores (18-nov) | Con el historial de commits de Hugging Face: cuántos commits y qué autores hay hasta cada versión, y los días entre A y B. Se guarda en `cache/<par>/<A o B>/historial.json`. |
| Cabecera YAML contada dos veces (19-nov) | Un `otros_metadatos` del modelo cuya cita solo está en la cabecera YAML del README se descarta si las reglas de la cabecera ya reportaron sus campos (par N01). |
| Split y temporal solo del modelo (16-nov) | Un split que solo da el modelo se descarta si la cabecera YAML no cambia configuraciones o splits y la cita no habla de particiones (train, test, validation, split…). Un temporal que solo da el modelo se descarta si la cita no tiene ningún año ni fecha (las frecuencias ya las compara la regla temporal). Corrige los dos errores de P20: la tabla de ramas del README tomada como split, y más episodios y horas con los mismos 20 fps tomados como temporal. |

Todo lo descartado queda en la sección "Descartados por las reglas" del informe de cada par, con el motivo.

Cada cambio indica su **origen**:
- `inventario`: lo midió el script en la lista de archivos.
- `regla`: lo encontró una de las reglas de arriba.
- `modelo`: lo encontró el modelo.
- `ambos`: lo encontraron el modelo y el inventario o una regla.

Los cambios de la cabecera YAML y de modalidad se reportan con su propia categoría (`idioma`, `tarea`, `tamano_declarado`, `configuraciones`, `valores_categoricos`, `esquema_declarado`, `procedencia`, `acceso`, `modalidad`, `etiquetas_libres`), salvo licencia y split, que son elementos de la definición.

## Archivos

| Archivo | Para qué |
|---|---|
| `agente_c100.py` | Envoltorio de la línea de comandos: llama al paquete `agente/` y re-exporta sus funciones (lo usa `servidor/estimar_servidor.py`). |
| `agente/` | El agente (ver "Estructura" y `docs/ARQUITECTURA.md`). |
| `agente/externos/normalizacion_mlasset.py` | Piezas reutilizadas de MLAssetSelection (idiomas, alias de licencias, reintentos), con su atribución en la cabecera. |
| `tests/` | Test de regresión y tests de reglas (ver "Tests"). |
| `resultados_referencia/` | Resultados de referencia del test de regresión (línea base del 22-nov). |
| `docs/` | `ARQUITECTURA.md` (flujo, módulos, cómo añadir una regla) y `decisiones/` (interpretaciones de la taxonomía). |
| `pares.csv` | Los 20 pares: repositorio y commits de A y B (fijados el 12-nov; el tag original queda en `etiqueta_a` y `etiqueta_b`). |
| `referencia_c100.csv` | La revisión manual de las 44 filas (43 + la 133 del 16-nov) (fila del Excel, par, grupo, elemento, subtipo B1–B8 y si es C100). |
| `cache/` | Se crea al correr: lo descargado de cada versión. |
| `resultados/` | Se crea al correr: `Pxx.md` (informe por par: resumen por nodo del esquema, datos de cada versión y cambios), `Pxx.json`, `Pxx_llm/` (cada pregunta y respuesta del modelo, completa), `evaluacion.md`, `verificacion_versiones.md` y `ultima_ejecucion.txt` (mensaje final de la última ejecución). |

## Estimación para el servidor (`servidor/`)

`servidor/estimar_servidor.py` responde a la pregunta de Alberto sobre las opciones a y b del servidor. Con una muestra aleatoria de datasets de Hugging Face, y sin descargar archivos, mide:
- cuántas versiones tiene cada dataset;
- cuántos pares saldrían según qué cuente como versión: cada commit, solo tags o solo commits que cambian metadatos o datos;
- cuánto pesan los archivos que no son de datos (opción b) y los de datos (herramienta de Joan);
- en qué parte de los pares cambian los metadatos.

```bash
python -u servidor/estimar_servidor.py --prueba   # prueba rápida -> servidor/resultados/prueba/
python -u servidor/estimar_servidor.py            # estimación de verdad -> servidor/resultados/estimacion.md
```

Todo lo que genera queda en `servidor/resultados/`, incluido el registro de pantalla (`estimar_servidor.txt`, o `estimar_prueba.txt` en la prueba), así que no hace falta `| tee`. Se puede cortar y volver a lanzar: lo medido queda en `servidor/resultados/cache/`.

## Estructura

```
agente_c100.py            envoltorio: los comandos de siempre (llama a agente.cli.main)
agente/
  cli.py                  comandos y argumentos
  config.py               rutas, umbrales y constantes (UMBRAL_REPETIDAS, MAX_*…)
  taxonomia.py            NODO, ARBOL, C110, C120, CONFIGS, FUERA_ESQUEMA, nodo_c000
  modelos.py              tipos de Cambio, HechosVersion y ResultadoPar
  pipeline.py             analizar(): el orden de las reglas (REGLAS), con el porqué de cada posición
  hf/                     cliente de Hugging Face (reintentos) y carpetas de cache/
  recoleccion/            inventario, metadatos, historial y hechos de cada versión
  llm/                    backends (ollama, hf, anthropic), prompts y normalización de respuestas
  reglas/                 una regla por archivo, con la misma interfaz: aplicar(contexto) -> contexto
  informe/                informe .md de cada par
  evaluacion/             evaluación contra referencia_c100.csv
  externos/               normalizacion_mlasset.py (MLAssetSelection)
tests/                    test_regresion.py, test_reglas_*.py y fixtures/
docs/                     ARQUITECTURA.md y decisiones/
```

## Requisitos e instalación

- **Python 3.10 o superior.**
- **Dependencias:** están en `requirements.txt` (versiones mínimas) y `requirements-lock.txt` (versiones exactas del entorno con el que se obtuvo la evaluación del 22-nov). `requirements-dev.txt` añade `pytest`, opcional: los tests corren con `unittest`, que viene con Python. Sin `pyarrow`, las columnas de los Parquet salen como "sin comprobar"; sin `pycountry`, los idiomas no se normalizan; sin `tenacity`, no hay reintentos.
- **Ollama** con el modelo `qwen2.5:7b` (`ollama pull qwen2.5:7b`), solo para `--backend ollama`.
- **Credenciales:** copia `.env.example` como `.env` y pon tu `HF_TOKEN`. El `.env` nunca se comparte ni se sube.

Instalación desde cero (Git Bash en Windows):

```bash
cd ~/Documents/agente_c100
python -m venv venv
source venv/Scripts/activate          # en Linux o en el servidor: source venv/bin/activate
pip install -r requirements-lock.txt  # mismas versiones exactas; si falla, pip install -r requirements.txt
cp .env.example .env                  # y edita .env con tu token
python agente_c100.py listar
```

## Uso

```bash
cd ~/Documents/agente_c100
source venv/Scripts/activate                         # Git Bash en Windows

python agente_c100.py listar                         # ver los 20 pares
python agente_c100.py analizar P15 --backend ninguno  # prueba sin modelo: solo descarga e inventario
python agente_c100.py analizar P15 P07 P12           # con modelo (por defecto, vía Hugging Face)
python agente_c100.py evaluar                         # compara con la revisión manual
python agente_c100.py verificar todos                 # ¿siguen existiendo los commits? ¿se movió algún tag?
python agente_c100.py recolectar P08 --forzar         # volver a descargar una versión desde cero
python agente_c100.py --pares-csv pares_nuevos.csv analizar todos --backend ollama --modelo qwen2.5:7b  # otros pares
```

Para ver la salida en pantalla y guardarla a la vez: `python -u agente_c100.py analizar todos --backend ollama --modelo qwen2.5:7b 2>&1 | tee ~/agente.txt`.

Antes de empezar con `--backend ollama`, el agente comprueba que Ollama esté abierto y que el modelo esté instalado. Al terminar dice cuántos pares acabaron bien y cuáles con error.

Para elegir el modelo:
- `--backend hf`, por defecto: usa tu `HF_TOKEN` con el router de Hugging Face. Modelo por defecto `openai/gpt-oss-120b`; se cambia con `--modelo`.
- `--backend anthropic`: necesita `ANTHROPIC_API_KEY`.
- `--backend ollama`: un modelo local con Ollama, por ejemplo `--modelo qwen2.5:14b`. El tamaño de contexto se fija con la variable `OLLAMA_NUM_CTX` (por defecto 16384). La semilla, con `OLLAMA_SEED` (por defecto 42). Con temperatura 0 la semilla solo influye en los reintentos (temperatura 0.3) y no garantiza respuestas idénticas. Cada respuesta nueva guarda la versión de Ollama, el digest del modelo y la semilla (`ollama_version`, `modelo_digest`, `seed`).
- `--backend ninguno`: solo descarga e inventario, sin modelo.

Las respuestas del modelo se guardan. Volver a correr un par no repite las llamadas, salvo que pongas `--rehacer` o cambies de modelo.

## Tests

```bash
venv/Scripts/python -m unittest discover -s tests -p "test_reglas_*.py"   # tests de reglas: sin red ni modelo, segundos
venv/Scripts/python tests/test_regresion.py                               # regresión: necesita Ollama abierto con qwen2.5:7b
venv/Scripts/python -m unittest discover -s tests                         # todos
```

- **Tests de reglas** (`tests/test_reglas_*.py`): pares sintéticos con inventarios y textos mínimos de `tests/fixtures/`. Cubren licencia y archivo inexistente (P15), separador por cabecera (N08), cita con marcas reales (P20), fragmentación C110 frente a filas nuevas y temporal por subtipo. Usan una `cache/` temporal: no tocan la de verdad.
- **Test de regresión** (`tests/test_regresion.py`): corre `analizar todos` con `pares.csv` y con `pares_nuevos.csv` (`--backend ollama --modelo qwen2.5:7b`) y `evaluar`, y compara `resultados/` con `resultados_referencia/`. Ignora las líneas con "consultado" y `ultima_ejecucion.txt`, y falla si cambia algo en `cache/`. Como las respuestas del modelo están guardadas, no llama al modelo; si un prompt cambia, sí lo llama y la diferencia aparece en `resultados/<par>_llm/`.

## Qué esperar en la evaluación

Decisiones: en la reunión del 10-nov, el grupo A se queda, el grupo D entra en C100 y el grupo E queda fuera. El 14-nov Alberto confirmó que el grupo B también es C100 (falta elegir qué metadatos interesan). El grupo C sigue pendiente.

- **Grupo A (6 filas):** P01 fuente, P04 split, P07 formato, P10 temporal (dudoso), P15 licencia y P19 formato. El agente debería encontrarlos.
- **Grupo D (4 filas, C110 desde el 20-nov):** P13 re-sharding, P19 de 50 archivos a pocos, P20 archivos renombrados y P09 (fila 133, añadida el 16-nov). El agente debería reportarlos como `reorganizacion` (C110).
- **Grupo E (1 fila, fuera):** P12 `tokenizer.json`. El agente debería dejarlo fuera de C100.
- **Grupo B (27 filas, C100):** el agente los reporta como `otros_metadatos` o, si están en la cabecera YAML, con su categoría (por ejemplo, `tamano_declarado`). La evaluación los muestra por subtipo (B1–B8).
- **Grupo C (6 filas):** según el diagrama MultiFile, las tablas nuevas o eliminadas con otras columnas no salen (C120) y, con las mismas columnas, son C110. La evaluación dice también si se ven en la cabecera como configuraciones o splits nuevos.
- **Extras:** lo que el agente reporte como uno de los 6 elementos, o como reorganización, sin estar en la revisión manual, se revisa a mano. Puede ser un hallazgo nuevo o un error del agente.