# `mlevol.un_par` — differences between two versions of a dataset (offline)

Core of the MLSToolbox tool **`mls_dsdifferences`**. The user uploads two versions of a dataset (two zip files,
version A = the old one and version B = the new one) and gets a table of differences in English.

Everything runs **offline and without a language model**:

- **Tables** (columns, rows, values): the table engine of the original project (`src/diffengine`), unchanged, through
  the same path as the fork's offline mode (`python -m mlevol --sin-conexion`). Same comparison status and same codes.
- **Metadata** (README and its YAML header, CITATION, CHANGELOG, `dataset_info.json`, Croissant, LeRobot
  `meta/info.json`, the list of files): the rules of the mlevol agent with backend `ninguno` (no model). Same rules,
  same order, same classification as the normal path. See [RULES.md](RULES.md) for every rule.

Nothing is downloaded and nothing connects to the network: no Hugging Face, no Ollama.

## Contract

```python
from mlevol.un_par import comparar_par

result = comparar_par("folder_A", "folder_B", nombre_a=None, nombre_b=None)
```

- `carpeta_a`, `carpeta_b`: the two versions, already uncompressed into two folders (use `zip_seguro.extraer_zip` for
  uploaded zips, see below).
- `nombre_a`, `nombre_b`: names shown in the header; by default, the folder names.
- Returns a `dict` that can be passed to `json.dumps` as it is:

```json
{"header": {...}, "differences": [{...}, ...]}
```

### `header`

| Field | Meaning |
|---|---|
| `version_a`, `version_b` | Names of the two versions. |
| `comparison_status` | Result of the table comparison: `ok`, `identical_content`, `too_large`, `mixed_columns`, `parse_failed`, `no_data`, `absent_old`, `absent_new`, `download_failed` (see [dictionary_en.json](dictionary_en.json)). |
| `n_files_a`, `n_files_b` | Number of tabular data files of each version (CSV, TSV, Parquet, JSON Lines, JSON tables), as the table engine sees them. |
| `n_rows_a`, `n_rows_b` | Rows of each version once its data files are read as one table; `null` if they were not read (identical content, no data, too large, read error). |
| `n_columns_a`, `n_columns_b` | Columns of each version; `null` if they were not read. |
| `n_differences` | Number of rows in `differences`. |
| `fork_version` | Version of the fork: the environment variable `DSD_VERSION` if it is set and not empty (the service sets the tag there); otherwise `git describe --tags --always --dirty`; otherwise `"unknown"`. |

### `differences`: exactly 7 columns, in this order

| Column | Meaning |
|---|---|
| `code` | Code of the difference in the taxonomy v0.1 (`C000`, `C100`, `C221`… `C710`). |
| `difference` | Name of the code in the taxonomy v0.1 (`Extra column`, `Absent row`, `Horizontal`…). For `C000` and `C100`: `Context (External)` and `Semantics (Internal)`. |
| `perspective` | Dimension of the code in the taxonomy v0.1: `Related Information`, `Schema`, `Instances` or `Storage`. |
| `column_or_file` | The column (table differences) or the file (metadata differences) where the difference is. Empty when it concerns the whole table (rows added or removed, order of the rows or columns) or the whole list of files (format, re-sharding). |
| `value_a` | Value in version A, when there is one (old name of a renamed column, previous licence…). |
| `value_b` | Value in version B. |
| `detail` | Short explanation in English. |

Only the differences that **count** are listed (the ones the taxonomy v0.1 reports; derived differences such as the
real size of the files do not count). Rows are sorted by code, in the order of the taxonomy, and then by
`column_or_file`. If `comparison_status` is not `ok`, there are no table rows (the metadata rows can still be there).

The names (`difference`) and dimensions (`perspective`) are read at run time from `mlevol/taxonomia.json`
(`arbol_v01`); there is no copy of them in this folder.

### What is not there

- Anything that needs the **commit history**: commit dates, commits, contributors. Downloads and likes neither. A zip
  has no history.
- What **only the language model** can classify: free text of the README, CHANGELOG or other documents that changed.
  Without a model it stays as `C000/C100` (related information, sub-code undecided) and it is **not shown**.
  See "What is lost without the model" in [RULES.md](RULES.md).

## One comparison at a time per process

`comparar_par` takes a `threading.Lock`: **within a process, comparisons run one at a time.** The agent keeps its cache
folder in module-level variables (`agente.config.CACHE` and `RESULTADOS`), which are switched to a temporary folder
during each call and restored afterwards. To compare in parallel, use several processes (for example, several
workers of the web server).

Importing `mlevol.un_par` appends `mlevol/` and `src/` to the **end** of `sys.path` (only if they are not there yet), so
it does not hide the service's own modules.

## Uploaded zips

```python
from mlevol.un_par.zip_seguro import extraer_zip, UnsafeZipError

root = extraer_zip("A.zip", "empty_folder", max_bytes=500 * 1024**2, max_archivos=5000)
```

Standard library only. It rejects absolute paths, paths with `..` (zip slip), symbolic links, encrypted entries and
repeated names; it stops when the uncompressed size goes over `max_bytes` (it counts the bytes really written, not the
size declared in the zip) or the number of files goes over `max_archivos`. `__MACOSX/` is ignored. If everything is
inside a single folder, that folder is returned as the root of the version. Errors are `UnsafeZipError` (a
`ValueError`) with a message in English that can be shown to the user.

## Command line

```bash
HF_TOKEN=sin_conexion python -m mlevol.un_par --a A.zip --b B.zip --salida out_folder [--nombre-a v1 --nombre-b v2]
```

`--a` and `--b` accept a zip file or a folder. Optional limits: `--max-mb` (default 500) and `--max-archivos`
(default 5000). It writes `out_folder/differences.json` (the whole result) and `out_folder/differences.csv` (the 7
columns, UTF-8), and prints a summary and the time. It sets `HF_HUB_OFFLINE=1` and installs a guard that stops the
process if anything tries to open a network connection. Errors with the input (unsafe zip, missing file) are printed
as `ERROR: ...` and the exit code is 2.

Example with the synthetic pair of the tests:

```bash
python -m mlevol.un_par --a mlevol/tests/fixtures/un_par/version_a.zip \
                        --b mlevol/tests/fixtures/un_par/version_b.zip --salida /tmp/out
```

```
code,difference,perspective,column_or_file,value_a,value_b,detail
C000,Context (External),Related Information,README.md,mit,apache-2.0,The declared licence changed (README YAML header: license).
C222,Absent column,Schema,legacy_code,legacy_code,,Column 'legacy_code' was removed.
C223,Renamed column,Schema,town,city,town,Column 'city' was renamed to 'town'.
C421,Extra row,Instances,,,,New rows were added.
```

## Files of this folder

| File | What it does |
|---|---|
| `__init__.py` | `comparar_par` (the contract) and `version_fork`. |
| `__main__.py` | The command line. |
| `zip_seguro.py` | Safe extraction of uploaded zips. |
| `carpeta.py` | List of files of a version folder (path, size, SHA-256). |
| `tablas.py` | The table engine on two folders (it gives the engine a local file instead of a download). |
| `metadatos.py` | The agent rules on two folders (it builds the agent's cache in a temporary folder). |
| `red.py` | Blocks every Hugging Face call during the agent rules. |
| `ingles.py` | English layer: names from `taxonomia.json`, sentences for the engine subtypes and for the agent rules. |
| `dictionary_en.json` | Meaning of every header field, status and column. |
| `RULES.md` | Every agent rule: what it reads, what it compares, the code it gives. |

Tests: `mlevol/tests/test_un_par_zip.py`, `test_un_par_sintetico.py` and `test_un_par_equivalencia.py` (same status
and codes as the normal path on the reference pairs of `mlevol/tests/fixtures/prueba_sep.zip`).
