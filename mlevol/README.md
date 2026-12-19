# mlevol: el agente C000/C100 integrado con la herramienta de Joan

Esta carpeta contiene todo lo del agente C000/C100: el paquete `agente/`, el kit de medición `servidor/`, las
pruebas y la documentación. También tiene la integración con la herramienta de Joan, que está en la raíz del
repositorio (`src/`, `tests/`, `warehouse/`, `ui/`).

Las dos herramientas funcionan juntas, sobre los **mismos pares de versiones** y la **misma caché de Hugging Face**
(sin descargar dos veces), y dan un **informe común por par**: los códigos de Joan (cambios en los datos,
C2xx–C5xx) al lado de los del agente (taxonomía v0.1: C000, C100, C610, C621, C622, C710). También siguen funcionando por
separado.

- **Herramienta de Joan:** igual que siempre. Ningún archivo suyo se modifica.
  - `python src/run_pipeline.py …`
  - `python src/eligibility_scan.py …`
  - `streamlit run ui/app.py`
- **Agente solo:** `python mlevol/agente_c100.py …` (comandos en [docs/AGENTE.md](docs/AGENTE.md)).
- **Integración:** `python -m mlevol …`, desde la raíz del repositorio.
- **Descarga masiva:** `python -m mlevol masiva …` recorre todos los datasets de Hugging Face por bloques, en un
  orden aleatorio fijo, con la Fase 0/1 de Joan y la descarga de pares; reanudable, y cualquier prefijo es una
  muestra aleatoria ([docs/descarga_masiva.md](docs/descarga_masiva.md)).
- **Códigos para el almacén de Joan:** `python -m mlevol metadatos_joan …` (ver «Códigos de metadatos para las parejas
  de Joan»).

## Instalación (un solo venv para las dos)

```bash
python -m venv venv                                    # Python 3.12, como Joan
venv/Scripts/python -m pip install -r requirements.txt -r mlevol/requirements.txt     # Windows (venv/bin/python en Linux)
cp mlevol/.env.example mlevol/.env                     # y pon tu HF_TOKEN (el .env nunca se sube)
```

`mlevol/requirements.txt` solo añade `pycountry` y `tenacity`. Las demás versiones (huggingface_hub 1.18.0,
pandas, pyarrow…) son las de `requirements.txt` de Joan. Versiones de huggingface_hub probadas con las dos
herramientas: **1.18.0** (la de Joan) y **2.4.0** (la que usaba el agente). Ver «Pruebas».

Para `--backend ollama` o `--backend mixto`: Ollama con `ollama pull qwen2.5:7b`.

## Uso

```bash
# Joan (fases 0 y 1b) + pares + descarga + Joan (fase 2) + agente + informe común, con conexión
venv/Scripts/python -m mlevol -n 2000 --seed 42 --backend ninguno
venv/Scripts/python -m mlevol --datasets ids.txt --backend ollama        # fases 0 y 1b solo sobre esos datasets
venv/Scripts/python -m mlevol --versiones versions.csv --backend ninguno  # salta las fases 0 y 1b (como --classify-versions)
venv/Scripts/python -m mlevol --versiones versions.csv --backend mixto    # Ollama solo si cambia el texto de los metadatos

# en dos tiempos: bajar ahora y analizar después sin conexión (p. ej. en otra máquina)
venv/Scripts/python -m mlevol --solo-descargar --versiones versions.csv --salida C:/mlv/x
venv/Scripts/python -m mlevol --sin-conexion --salida C:/mlv/x --backend ollama   # o --backend mixto

# Servidor de descarga: solo descarga, en un venv LIGERO (sin numpy, pandas ni pyarrow), a partir de pares ya elegidos
python3 -m venv venv_descarga && venv_descarga/bin/python -m pip install -r mlevol/requirements-descarga.txt
venv_descarga/bin/python -m mlevol descargar --versiones versions.csv --salida /ruta/x --min-libre-gb 20 --pausa-seg 2
```

| Opción | Efecto |
|---|---|
| `--salida DIR` | carpeta de la ejecución (ver «Rutas largas en Windows») |
| `-n/-m/--seed/-t`, `--datasets`, `--versiones`, `--pares` | entrada: muestreo de Joan, una lista de datasets, un `versions.csv` o un `pares.csv` |
| `--horas H` (24) | umbral del criterio B y de las sesiones. Es un parche en memoria (`integracion/joan.py`, el mismo que usa `servidor/medir_joan.py`); en el código de Joan es 6 h. Se anota el criterio con las dos. Si Joan cambia ese valor, aquí solo se avisa y el informe común dice el valor real (`umbral_base_h`) |
| `--max-dataset-mb MB` (500) | tope de Joan (`engine_config`) y tope de descarga del agente |
| `--solo-descargar` | fases de Joan si hacen falta, pares y descarga; no analiza |
| `--sin-conexion` | analiza lo que hay en `--salida`: `HF_HUB_OFFLINE=1`, árboles guardados y guardia de sockets (solo deja pasar el Ollama local) |
| `--incluir-grandes` | el agente también analiza los pares `too_large` |
| `--backend ninguno\|ollama\|mixto`, `--modelo` | modelo del agente (por defecto `ninguno`): `ninguno` solo reglas; `ollama` reglas y modelo en todos los pares; `mixto` reglas en todos y el modelo (Ollama, `--modelo`) solo en los pares con texto de metadatos cambiado (ver «Backend mixto») |
| `--hf-cache DIR` | caché de HF compartida (por defecto `<salida>/descarga/joan_hf_cache`) |

`python -m mlevol descargar` acepta además:
- `--pares`/`--versiones`, `--max-dataset-mb`, `--formatos` e `--incluir-grandes`;
- `--max-pares` y `--pausa-seg`;
- `--min-libre-gb` (20): para limpiamente si queda poco disco; se reanuda al relanzar;
- `--rehacer`.

### Qué hace, paso a paso

1. **Fases 0 y 1b de Joan.** Usa su orquestador (`run_full_pipeline`, sin las fases 2 y 3) y escribe en
   `<salida>/joan/run_N/`. Se salta con `--versiones` o `--pares`.
2. **Pares.** Salen de `version_pairs` de Joan, la misma regla de su Fase 2, y se guardan en `<salida>/pares.csv`
   con los nombres J0001…
3. **Descarga, una vez por par** (`integracion/descarga.py`, la misma que `python -m mlevol descargar`):
   - **Joan:** guarda los árboles (`descarga/joan_arboles/`) y baja los archivos del dataset a la caché compartida.
   - **Agente:** baja metadatos, historial y columnas. De los Parquet solo lee el final (sin pyarrow).
   - Si un archivo que necesita el agente ya está en la caché, lo **enlaza** en vez de bajarlo otra vez.
   - Todo queda apuntado en `descarga/manifiesto.json`.
4. **Fase 2 de Joan.** `run_classification` con `engine_config(MB)`. Sin conexión, los árboles salen de
   `joan_arboles/`.
5. **Agente.** `analizar` en cada par, con los resultados en `<salida>/agente/resultados/`. Los tiempos por par
   (con `texto_metadatos_cambia`, `usa_modelo` y `seg_modelo`) van en `<salida>/agente/tiempos_agente.csv`
   (`tiempos_agente_sin_conexion.csv` sin conexión) y el total de segundos de modelo en `informe_comun*.json`.
6. **Informe común:** `<salida>/informe_comun.csv` y `.md`. Sin conexión se llaman `informe_comun_sin_conexion.*`.
   Además, **en el formato de Joan** (4-dic), en `<salida>/formato_joan/` (sin conexión, `formato_joan_sin_conexion/`):
   `change_classification.csv` (las filas de Joan y las nuestras, con sus columnas `dataset_id, version_from,
   version_to, code, description`), `change_classification_mlevol.csv` (solo las nuestras) y `change_evidence.csv`
   (una fila por cambio del agente, con evidencia, archivo, origen e interés). Solo códigos que cuentan; el texto libre
   sin decidir (`C000/C100`) y lo que no cuenta van solo en la evidencia. Para que su interfaz muestre nuestros
   códigos hace falta un cambio de su lado: `docs/propuesta_joan_interfaz/`.

El paso 4 deja en `<salida>/joan/run_N/` los archivos de siempre de Joan: `comparison_status.csv` y
`change_classification.csv`.

### Informe común (una fila por par)

- **El par:** `par`, `dataset_id`, `version_from`, `version_to`, las etiquetas, el origen y `horas_entre`.
- **Joan:**
  - `estado_joan`, `n_codes_joan` y `codigos_joan`;
  - `format_*`, `n_files_*` y `n_files_dropped_*`;
  - `n_rows_*` y `n_columns_*`: filas y columnas de cada versión (develop);
  - `size_bytes`;
  - `approx_size_bytes_*`, y también `data_size_bytes_*`, `metadata_size_bytes_*`, `n_data_files_*` y
    `n_metadata_files_*`: tamaño de cada versión separado en datos y metadatos (develop);
  - `created_at`, `license` y `downloads`: muestreo (develop);
  - `criterio_codigo` y `criterio_umbral`: el criterio con el umbral del código de Joan (6 h) y con `--horas`;
  - `umbral_base_h` y `umbral_aplicado_h`: esos dos umbrales, con su valor real (también en el `.md`).
- **Agente:**
  - `estado_agente` y `n_cambios_agente`;
  - `codigos_agente`: solo los que salen en el informe;
  - `codigos_agente_todos`;
  - `nodos_agente`;
  - `texto_metadatos_cambia` (sí/no) y `usa_modelo` (sí/no): ver «Backend mixto». Los segundos de modelo no van
    aquí (el informe no lleva tiempos: dos ejecuciones iguales dan el mismo archivo), sino en
    `agente/tiempos_agente*.csv`.
- **Integración:**
  - `aviso_json`: Joan no leyó como datos algún `.json` (desde develop, un `.json` solo es datos si es una lista de
    registros);
  - `estado_descarga`;
  - `intentos_conexion`: sin conexión tiene que ser 0.

Las columnas nuevas de develop se leen como opcionales: con ejecuciones antiguas quedan vacías.

### Backend mixto (escenario 3)

`--backend mixto` aplica las reglas en todos los pares y llama al modelo (Ollama, el de `--modelo`) solo en los pares
cuyo **texto de metadatos cambia**. En los demás, el resultado es exactamente el de `ninguno` (el `.json` solo se
diferencia en `"backend": "mixto"` y en la clave `"mixto"`). En los pares con modelo, es el de `ollama`: los mismos
prompts y la misma caché de respuestas (`<par>_llm/`), así que reutiliza las respuestas de una ejecución con `ollama`.

**Texto de metadatos** (`agente/llm/mixto.py`): el texto de los archivos de metadatos de la versión (`h["meta"]`:
README con su cabecera YAML, `croissant.json`, `LICENSE`, `dataset_infos.json`…), que es lo que el modelo recibe en
las preguntas de extracción (A y B) y en el diff de la comparación. **Cambia** si ese texto, normalizado (los
espacios, tabuladores y finales de línea no cuentan), es distinto entre A y B; un archivo de metadatos nuevo,
eliminado o con otra ruta también cuenta. No cuentan la lista de archivos de datos ni los formatos o separadores
medidos (el modelo también los ve, pero de eso se ocupan las reglas del inventario y de la fragmentación).

Calidad en los pares de referencia (P01–P20, N01–N08, con las respuestas de `ollama` de `resultados_referencia/`; desde el 4-dic, la referencia del test de regresión es `resultados_referencia_v01/`):
el texto cambia en 23 de 28 pares; en esos, `mixto` da lo mismo que `ollama`. En los 5 restantes (P12, P14, P18,
N07, N08) no se pierde ningún cambio C000/C110 ni cambia `evaluacion.md` (solo la columna «Modelo»). La única
diferencia: en N08 `ollama` añadía, fuera de C000, un `tablas_nuevas_o_eliminadas` que solo veía el modelo en la
lista de archivos de datos (un `.tsv` nuevo); la regla de fragmentación ya lo reporta como `fragmentos`. En N07 el
mismo cambio pasa de `ambos` a `inventario`.

### Códigos de metadatos para las parejas de Joan (`metadata_<id>`)

`python -m mlevol metadatos_joan` pone los códigos del agente (solo reglas, sin modelo) a las parejas que ya comparó la
herramienta de Joan, en la carpeta que carga su `build_warehouse.py --metadata-dir`:

```bash
venv/Scripts/python -m mlevol metadatos_joan --runs /ruta/run_931 /ruta/run_932 --salida /ruta/metadata --id 1
venv/Scripts/python -m mlevol metadatos_joan --runs /ruta/run_931 /ruta/run_932 --salida /ruta/metadata --id 1 --validar
```

- **Entrada** (solo lectura): `comparison_status.csv` (todas las parejas, sea cual sea su estado) y
  `change_classification.csv` (sus C421/C422, para la regla de derivadas) de cada `run_<id>`.
- **Salida:** `<salida>/metadata_<id>/` con `change_classification.csv` (solo códigos que cuentan: C000, C100, C610,
  C621, C622, C710 y C720) y `change_evidence.csv`. Al acabar se valida como lo hace Joan, y se comprueba que cada pareja
  existe en la entrada.
- **Red:** no baja tablas; solo el árbol, los metadatos, el historial y las columnas de un archivo por patrón. Como
  mucho 4 hilos (`--hilos`) y `--max-peticiones-min` (180) llamadas por minuto.
- **Parar y seguir:** crea un archivo `PARAR` en `<salida>` (para entre parejas) y relanza el mismo comando. El estado
  está en la caché (`--cache`, por defecto `<salida>/cache_metadatos`).
- **`parejas_marcadas.csv`:** parejas con códigos en las que una regla no pudo leer todo lo que quería:
  - `filas_sin_comprobar`: no se leyeron las tablas para ver si un archivo repite filas de otro; puede sobrar o faltar
    un C710 o un C610. `--comprobar-filas` rehace solo esas parejas, bajando las tablas.
  - `demasiados_archivos`: habría que leer las columnas de más de `--max-lecturas-par` (5000) archivos. Se salta solo la
    regla de fragmentación: puede faltar un C710 y sobrar un C100 que venga de lo declarado en la tarjeta
    (`c100_solo_declarado`).
- **`parejas_no_exportadas.csv`:** parejas con un error o con algún metadato que no se pudo bajar. No llevan códigos (un
  README que falta parecería eliminado) y se reintentan al relanzar.

### Pares en los que Joan no descarga nada

En `identical_content`, `absent_old`, `absent_new`, `no_data` y `too_large` (este, con `--incluir-grandes`), Joan
no baja nada. Lo que necesita el agente se calcula solo a partir de lo que leerá su análisis, sin depender de Joan.

En una medición anterior, J0017 (`identical_content`) fallaba sin conexión. El agente lee el esquema de los Parquet
con una lectura parcial del final del archivo. La descarga, en cambio, intentaba bajar el archivo entero, y pasaba
del tope. Ahora la descarga lee ese mismo final sin pyarrow (`integracion/parquet_ligero.py`) y guarda las columnas
en `columnas.json`.

`--sin-conexion` revisa el manifiesto antes de analizar y dice par por par lo que falta.

### Rutas largas en Windows

Si Windows no tiene activadas las rutas largas (`LongPathsEnabled=0`), Python no puede crear rutas de más de 260
caracteres, y la caché de HF las alcanza enseguida. Por eso, si no se da `--salida`:

1. se usa `$MLEVOL_SALIDA/<fecha>`;
2. si no está definida, en Windows sin rutas largas, `C:/mlv/<fecha>`;
3. si no, `mlevol/resultados/<fecha>`.

Antes de bajar cada par se calcula la ruta más larga que va a crear. Si pasa de 240 caracteres:
- el par se marca `ruta_larga` y no se baja;
- se sigue con los demás;
- al final se avisa y el código de salida es 2.

## Códigos de la taxonomía: `mlevol/taxonomia.json`

Es el **único sitio** de los códigos del agente (taxonomía v0.1, 4-dic): el árbol del documento con sus nombres
(`arbol_v01`; nombre corto solo para C000 "Context" y C100 "Semantics"), el papel de cada elemento (`elementos`), los
motivos de lo que no cuenta (P1, P2) y la etiqueta de filas `C421/C422 (Joan)`. Lo leen el agente (`agente/config.py`,
`agente/taxonomia.py`, reglas, informes y evaluación), el informe común y el exportador al formato de Joan. Criterios
en `docs/decisiones/04dic-taxonomia-v01.md`.

Los textos llevan `{horizontal}`, `{vertical}`… y se completan con los códigos. Así, reorganizar los códigos es editar
ese archivo y las pruebas que comprueban los valores (`tests/test_integracion_taxonomia.py`). `MLEVOL_TAXONOMIA`
permite usar otra copia.

Los códigos de Joan (C210…C530) son suyos, en `src/diffengine/output.py`.

## Pruebas

```bash
HF_TOKEN=ci-dummy-token venv/Scripts/python -m pytest tests -q        # Joan, sin cambios (como su CI)
venv/Scripts/python -m pytest mlevol/tests -q                         # agente (47) + integración
venv/Scripts/python -m unittest discover -s mlevol/tests -t mlevol/tests   # lo mismo, con unittest
RUN_NETWORK_TESTS=1 venv/Scripts/python -m pytest mlevol/tests/test_integracion_red.py -v   # con red (HF_TOKEN)
```

- **`test_mixto.py`:** backend `mixto` con un modelo simulado (sin Ollama ni red): da lo mismo que `ninguno` si el
  texto de metadatos no cambia y no llama al modelo; si cambia, llama (A, B y comparación) y da lo mismo que
  `ollama`; y `python -m mlevol --sin-conexion --backend mixto` sobre prueba_sep.
- **`test_estimar_total.py`:** escenario 3 y horas de GPU de `servidor/estimar_total.py` con mediciones sintéticas
  (con `mixto` medido, con f de la medición y con CSV antiguos).
- **`test_regresion.py` (agente):** necesita Ollama con `qwen2.5:7b`, `mlevol/cache/` y la caché de respuestas del
  modelo en `mlevol/resultados/*_llm/`. Las dos carpetas se copian del agente y no se suben (`.gitignore`).
- **`test_metadatos_joan.py`:** `python -m mlevol metadatos_joan` con un Hub falso (sin red).
- **`test_integracion_*.py`:**

  | Prueba | Qué comprueba |
  |---|---|
  | `upstream` | `comprobar_upstream.py`, y su mensaje si algo falta o cambia |
  | `horas` | el parche de 24 h con las funciones de Joan; que `python -m mlevol` y `servidor/medir_joan.py` aplican el mismo parche (sesiones con 6 h y 24 h); que medir_joan se detiene si el umbral base de Joan deja de ser 6 h (salvo `--aceptar-umbral-base-distinto`) |
  | `informe` | con y sin las columnas de develop |
  | `reglas` | que las copias ligeras dan lo mismo que las de Joan |
  | `parquet` | que el lector ligero da lo mismo que pyarrow |
  | `taxonomia` | el archivo único de códigos |
  | `rutas` | la salida por defecto y las rutas largas |
  | `descarga` | Hub simulado: `identical_content`, `absent_new` y `too_large` sin descarga de Joan; el bloqueador de imports |
  | `sin_conexion` | los 4 pares de prueba_sep sin red: códigos de Joan y del agente por par, 0 intentos |
  | `red` | con conexión frente a sin conexión, J0017 y descarga en venv ligero |

- Lo que parchea módulos de Joan se ejecuta en subprocesos, para no afectar a sus pruebas si se ejecutan en la misma
  sesión.

## Sincronizar con Joan

Ver [SINCRONIZAR.md](SINCRONIZAR.md) y `python mlevol/comprobar_upstream.py`.

## Estructura

```
mlevol/
  __main__.py            python -m mlevol (y python -m mlevol descargar / masiva / metadatos_joan)
  integracion/           ejecutar.py, descarga.py, joan.py (parches en memoria), reglas_joan.py (copias ligeras),
                         informe.py, manifiesto.py, sin_conexion.py, parquet_ligero.py, rutas.py, bloqueador.py, comun.py,
                         masiva.py, masiva_muestra.py, joan_ligero.py (descarga masiva, docs/descarga_masiva.md),
                         metadatos_joan.py (códigos para el almacén de Joan)
  comprobar_upstream.py  SINCRONIZAR.md  taxonomia.json  requirements.txt  requirements-descarga.txt  .env.example
  agente/  agente_c100.py                el agente (docs/AGENTE.md, docs/ARQUITECTURA.md)
  servidor/                              kit de medición (LEEME_medicion.md); descargar_pares.py usa integracion/descarga.py
  tests/                                 47 del agente + test_integracion_*.py; fixtures/prueba_sep.zip
  pares.csv  pares_nuevos.csv  referencia_c100.csv  resultados_referencia/  resultados_referencia_v01/
```

## Código reutilizado de MLAssetSelection

El agente reutiliza piezas del repositorio **MLEvol/MLAssetSelection** (rama **main**, commit **7f17a3f**), con
permiso del proyecto MLEvol. Los asesores autorizan incluirlas en este repositorio indicando su origen. Están
todas en un solo archivo, `agente/externos/normalizacion_mlasset.py`, cuya cabecera repite esta información:

| Pieza | Archivo original en MLAssetSelection | Qué se adaptó |
|---|---|---|
| Normalización de idiomas a ISO 639-3 | `shared/utils/language_normalization.py` (todo el módulo) | pycountry opcional (sin él, `resolve_language` devuelve None y se compara en minúsculas, con aviso); sin el docstring del módulo; listas en menos líneas. Misma lógica |
| Normalización de valores de etiquetas (`CATEGORY_NAME_NORMALIZATION`, `NULL_LIKE_TAG_VALUES`, `CATEGORY_VALUE_ALIASES`, `_normalize_tag_value`, `_normalize_category_name`, `_normalize_value_for_category`) | `shared/utils/insert_new_datasets/openml/populate_openml_staging_from_raw.py` | solo esas piezas (no `ALLOWED_DATASET_TAG_CATEGORIES` ni la carga a la base de datos); listas en menos líneas. Misma lógica |
| `parse_tag` ("categoría:valor") | `shared/utils/insert_new_models/upsert_from_staging.py` | nada (copiada sin cambios) |
| Reintentos ante el límite de Hugging Face (5 intentos; espera exponencial `multiplier=25, min=25, max=100`) | `shared/utils/utils_funcs.py` (`@retry` de `fetch_page`) y `shared/utils/commits/commit_operations.py` (`@retry` de `fetch_commits_from_hf`) | función genérica `llamar_hf` en vez de decorador; no reintenta lo que no se arregla esperando (repositorio inexistente, privado o gated, archivo o revisión inexistente, 401/403/404), que en el original sí se reintentaba; reconoce los errores de httpx/httpx2 (huggingface_hub ≥ 1.0) además de requests; tenacity opcional |

Las funciones del final del archivo (`normalizar_idiomas`, `nombre_idioma`, `normalizar_licencia`) son del agente y
usan esas piezas. Las copias de referencia de los originales no se incluyen en este repositorio.
