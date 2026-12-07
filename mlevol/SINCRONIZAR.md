# Sincronizar con el repositorio de Joan

Este repositorio (`origin` = https://github.com/MLEvol/DSDifferences, rama `mlevol/integracion`) es un fork de la
herramienta de Joan. El remoto `upstream` es su repositorio (https://github.com/JoanFerrer99/hf-dataset-version-analysis),
con el push bloqueado (`git remote set-url --push upstream NO_PUSH`). Joan sigue cambiando su código y desde el 6-dic
lo publica en `main` (antes en `develop`). Sus cambios se traen con `git merge` (nunca `pull --rebase`, `rebase` ni
el botón «Sync fork» de GitHub), y no nos rompen porque:

- **No tocamos ningún archivo suyo.** Todo lo nuestro está en `mlevol/`. Un merge solo puede chocar si Joan crea una
  carpeta `mlevol/` en la raíz, cosa que no tiene sentido.
- **Lo que necesitamos de su código se cambia en memoria, no en sus archivos** (`mlevol/integracion/joan.py`).
- **`mlevol/comprobar_upstream.py` comprueba, después de cada merge, que todo eso sigue ahí y con la misma firma.**

## Pasos

Desde la raíz del repositorio, en la rama `mlevol/integracion` y sin cambios pendientes (`git status` limpio):

```bash
git fetch upstream
git log --oneline HEAD..upstream/main             # qué trae
git diff --stat HEAD...upstream/main              # qué archivos cambian
git merge --no-commit --no-ff upstream/main       # nunca hay conflictos en mlevol/ (no es de Joan)
git diff --cached --stat                          # solo archivos de Joan; después, las comprobaciones de abajo
```

La fusión va en un commit propio («Merge upstream/main …»), y los ajustes de `mlevol/` que pida, en otro.

> **Con una descarga masiva en marcha** (`mlevol/docs/descarga_masiva.md`), no mezcles `upstream` en el clon que la
> ejecuta sin decidirlo con el asesor: los bloques siguientes se clasificarían con otro código de Joan. Si se
> mezcla, `comprobar_upstream.py` (sección «Carga ligera de la descarga masiva») dice si la carga ligera sigue
> siendo posible; si cambia una huella, revisa `integracion/masiva.py` y actualiza `HUELLAS`.

Después del merge:

```bash
# 1. dependencias, por si Joan cambió requirements.txt
venv/Scripts/python -m pip install -r requirements.txt -r mlevol/requirements.txt

# 2. ¿sigue ahí todo lo que usamos de Joan?
venv/Scripts/python mlevol/comprobar_upstream.py

# 3. pruebas de Joan (como en su CI: con un token ficticio; dbt tiene que estar en el PATH)
PATH="$PWD/venv/Scripts:$PATH" HF_TOKEN=ci-dummy-token venv/Scripts/python -m pytest tests -q
#    En Windows, tests/test_figures.py::test_make_all_writes_every_figure falla (rutas absolutas): ya se sabe.

# 4. pruebas del agente y de la integración (sin red; test_regresion necesita Ollama con qwen2.5:7b)
venv/Scripts/python -m pytest mlevol/tests -q

# 5. con red (opcional; usa tu HF_TOKEN de mlevol/.env o del entorno)
RUN_NETWORK_TESTS=1 venv/Scripts/python -m pytest mlevol/tests/test_integracion_red.py -v

# 6. el punto de entrada sin conexión sobre la descarga de prueba (4 pares)
#    (la extraen las pruebas; a mano: descomprime mlevol/tests/fixtures/prueba_sep.zip en una carpeta de ruta
#    corta, por ejemplo PS=$(mktemp -d), y analízala)
venv/Scripts/python -m mlevol --sin-conexion --salida "$PS" --backend ninguno
```

En Linux, `venv/bin/python` en lugar de `venv/Scripts/python`.

## Si `comprobar_upstream.py` falla

Escribe una línea por cada nombre que **FALTA** o que **CAMBIA**, con lo esperado y lo encontrado. Qué revisar según
el nombre:

| Lo que cambia en Joan | Dónde lo usamos | Qué hacer |
|---|---|---|
| `MIN_SUBSTANTIVE_GAP_HOURS`, `cluster_commit_times`, `has_time_dispersed_substantive_commits`, `eligibility_criterion`, `classify_dataset` | parche de horas (`integracion/joan.py: aplicar_umbral`) y `servidor/medir_joan.py` | adaptar el parche. Si Joan pasa a leer la constante al llamar (propuesta 1 de abajo), basta con cambiar la constante |
| `run_full_pipeline`, `use_formats`, `new_run_dir`, `run_classification`, `engine_config`, `version_pairs`, `iter_all_dataset_ids`, `DATA_DIR` | `integracion/ejecutar.py` (pasos 1, 2 y 4) y `integracion/joan.py` | adaptar la llamada |
| `pairs.list_revision`, `pair_datasets`, `compare_datasets`, `_load_files`, `list_repo_tree`, `hf_hub_download` | árboles guardados o leídos sin conexión (`joan.py`) y reglas de la descarga | adaptar `joan.py` |
| `datafiles.dataset_files`, `pair_datasets`, `version_pairs` (si cambia lo que hacen) | **copias ligeras** de `integracion/reglas_joan.py`, que usa la descarga en el servidor de descarga (allí no se puede importar a Joan) | copiar el cambio en `reglas_joan.py`. La parte «Copias ligeras» de `comprobar_upstream.py` y `tests/test_integracion_reglas.py` lo comprueban |
| `STATUS_COLUMNS`, `VersionRow`, `LISTING_FIELDS`, `CODE_DESCRIPTIONS` | informe común (`integracion/informe.py`) | añadir o quitar columnas. Las nuevas se leen como opcionales |
| `report_documents`, `split_documents`, `datafiles.document_pattern`, el parámetro `documents` (T-47) | copia ligera `reglas_joan.documentos_del_informe` y `dataset_files(…, documentos)`; `eligibility_report.csv` copiado junto a `<salida>/versions.csv` (`descarga.copiar_informe_elegibilidad`) | copiar el cambio en `reglas_joan.py` |

## Última sincronización: 6-dic-2026, `upstream/main` = `7ac3513`

- Base anterior: `e34c25c` (PR #43). Trae 11 commits de Joan (PR #44 y #45): `src/eligibility_scan.py`,
  `src/diffengine/datafiles.py`, `src/diffengine/pairs.py`, `src/version_extractor.py`, sus pruebas, `docs/` y
  `data/run_13/`. No toca `ui/` ni `warehouse/`.
- **Conflictos: ninguno** (la rama solo cambia `mlevol/`).
- `comprobar_upstream.py`: todo sigue ahí, 0 avisos. El parche de horas (`aplicar_umbral`) y `medir_joan.py` siguen
  detectando 6 h como umbral base; los envoltorios de `compare_revisions` aceptan el `documents=` nuevo; `list_repo_tree`
  y `hf_hub_download` siguen en `diffengine.pairs` (árboles guardados y modo sin conexión).
- **T-46** (`version_extractor`): en un tag anotado se guarda el SHA del commit, no el del objeto tag. No pide nada a
  mlevol. Los `versions.csv` hechos antes con el código viejo pueden llevar el SHA del objeto tag en esos casos.
- **T-47** (JSON que son documentos): la Fase 0 guarda en `eligibility_report.csv` (columna `json_documents`) los
  grupos de rutas `.json/.jsonl` que son documentos; las Fases 1 y 2 no los cuentan como datos y la Fase 2 los lee de
  `eligibility_report.csv` junto a `versions.csv`. En mlevol: `ejecutar.py` y `descarga.preparar_pares` copian
  ese informe junto a `<salida>/versions.csv`; la descarga ligera usa las copias con `documentos`. Sin el informe o
  sin la columna (una Fase 0 anterior a T-47, como las mediciones de noviembre) todo funciona como antes y solo se
  avisa en el registro. Pruebas: `tests/test_integracion_documentos.py`.
- Pruebas después de la fusión y los ajustes: Joan 385 pasan (y `test_figures`, que falla en Windows); mlevol todas
  pasan; `test_regresion` 0 diferencias.
- `test_regresion` ya no compara los `analizar_*.txt` de `resultados/`: son capturas de consola hechas a mano
  (17-nov), con tiempos y el texto de la taxonomía vieja, que no genera ninguna prueba. La regresión se comprueba
  con los `.json`, los `.md`, `evaluacion.md`, las carpetas `Pxx_llm/` y la caché.

## Qué revisar a mano en cada merge

- **`requirements.txt` de Joan, sobre todo `huggingface_hub`.**
  - `mlevol/requirements.txt` no fija huggingface_hub: manda el de Joan.
  - `mlevol/requirements-descarga.txt` (venv ligero del servidor de descarga) sí lo fija y tiene que ser **la misma versión**,
    porque el servidor de GPU lee sin conexión la caché que se baja en el servidor de descarga.
  - El agente funciona con huggingface_hub 1.18.0 (la de Joan hoy) y con 2.4.0. Si Joan pasa a otra versión,
    ejecuta las pruebas con red.
- **`src/diffengine/output.py`:** columnas nuevas en `comparison_status` (como `n_rows_*` y `n_columns_*`) o
  códigos nuevos.
- **`src/version_extractor.py` (`VersionRow`):** campos nuevos en `versions.csv` (como `data_size_bytes` y
  `metadata_size_bytes`).
- **`src/eligibility_scan.py`:** campos nuevos del muestreo (`LISTING_FIELDS`, `listing_metadata`), cambios en
  `classify_dataset` o en el criterio B.
- **`src/diffengine/load.py`:** qué se lee como datos (por ejemplo, el arreglo de JSON: un `.json` solo es datos si
  es una lista de registros). Cambia lo que el informe común marca en `aviso_json`.
- **`config/formats.toml`:** la descarga ligera lee los formatos de ahí, igual que la Fase 2 de Joan.

Si algo cambia, actualiza `mlevol/integracion/` y las pruebas de `mlevol/tests/test_integracion_*.py`. No toques
nada fuera de `mlevol/`.

## Cambios que se podrían proponer a Joan

Ninguno hace falta para que mlevol funcione; solo simplificarían los parches.

1. **`cluster_commit_times` y `has_time_dispersed_substantive_commits`:** que lean `MIN_SUBSTANTIVE_GAP_HOURS` al
   llamarse, con valor por defecto `None` y luego `gap_hours = MIN_SUBSTANTIVE_GAP_HOURS if gap_hours is None else
   gap_hours`. Hoy el valor queda copiado al importar, y el parche tiene que cambiar `__defaults__`.
2. **`eligibility_scan.py`:** que no haga `sys.exit(1)` al importarse si falta `HF_TOKEN` (podría avisar al usarlo).
   Hoy, sin conexión, se pone un token ficticio solo en memoria.
