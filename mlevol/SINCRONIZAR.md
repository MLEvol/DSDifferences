# Sincronizar con el repositorio de Joan

`mlevol_fork` es un fork local de la herramienta de Joan. El remoto `upstream` es su repositorio, con el push
bloqueado (`NO_PUSH`). Joan sigue cambiando su código. Sus cambios se traen con `git merge`, y no nos rompen porque:

- **No tocamos ningún archivo suyo.** Todo lo nuestro está en `mlevol/`. Un merge solo puede chocar si Joan crea una
  carpeta `mlevol/` en la raíz, cosa que no tiene sentido.
- **Lo que necesitamos de su código se cambia en memoria, no en sus archivos** (`mlevol/integracion/joan.py`).
- **`mlevol/comprobar_upstream.py` comprueba, después de cada merge, que todo eso sigue ahí y con la misma firma.**

## Pasos

Desde la raíz del repositorio, en la rama `mlevol/integracion` y sin cambios pendientes (`git status` limpio):

```bash
git fetch upstream
git log --oneline HEAD..upstream/develop          # qué trae
git diff --stat HEAD...upstream/develop           # qué archivos cambian
git merge upstream/develop                        # nunca hay conflictos en mlevol/ (no es de Joan)
```

Después del merge:

```bash
# 1. dependencias, por si Joan cambió requirements.txt
venv/Scripts/python -m pip install -r requirements.txt -r mlevol/requirements.txt

# 2. ¿sigue ahí todo lo que usamos de Joan?
venv/Scripts/python mlevol/comprobar_upstream.py

# 3. pruebas de Joan (como en su CI: con un token ficticio)
HF_TOKEN=ci-dummy-token venv/Scripts/python -m pytest tests -q

# 4. pruebas del agente y de la integración (sin red)
venv/Scripts/python -m pytest mlevol/tests -q

# 5. con red (opcional; usa tu HF_TOKEN de mlevol/.env o del entorno)
RUN_NETWORK_TESTS=1 venv/Scripts/python -m pytest mlevol/tests/test_integracion_red.py -v

# 6. el punto de entrada sin conexión sobre la descarga de prueba (4 pares)
#    (la extraen las pruebas; a mano: descomprime mlevol/tests/fixtures/prueba_sep.zip en C:/mlv/ps)
venv/Scripts/python -m mlevol --sin-conexion --salida C:/mlv/ps --backend ninguno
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
| `datafiles.dataset_files`, `pair_datasets`, `version_pairs` (si cambia lo que hacen) | **copias ligeras** de `integracion/reglas_joan.py`, que usa la descarga en gessi2 (allí no se puede importar a Joan) | copiar el cambio en `reglas_joan.py`. La parte «Copias ligeras» de `comprobar_upstream.py` y `tests/test_integracion_reglas.py` lo comprueban |
| `STATUS_COLUMNS`, `VersionRow`, `LISTING_FIELDS`, `CODE_DESCRIPTIONS` | informe común (`integracion/informe.py`) | añadir o quitar columnas. Las nuevas se leen como opcionales |

## Qué revisar a mano en cada merge

- **`requirements.txt` de Joan, sobre todo `huggingface_hub`.**
  - `mlevol/requirements.txt` no fija huggingface_hub: manda el de Joan.
  - `mlevol/requirements-descarga.txt` (venv ligero de gessi2) sí lo fija y tiene que ser **la misma versión**,
    porque el servidor de GPU lee sin conexión la caché que se baja en gessi2.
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
