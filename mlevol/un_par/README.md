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
| `code` | Code of the difference in the taxonomy (`C000`, `C100`, `C221`… `C710`); the codes are the same in v0.1 and v0.2. |
| `difference` | Name of the code in the taxonomy v0.2 (`Context Information`, `Extra column`, `Absent row`, `Horizontal`…), read from `taxonomia.json`. |
| `perspective` | Dimension of the code in the taxonomy v0.2: `Related Information`, `Schema`, `Instances` or `Storage`. |
| `column_or_file` | The column (table differences) or the file (metadata differences) where the difference is. For a renamed column (`C223`) it is the **old name** (the name in version A), as for a removed column (`C222`); the new name is in `value_b`. Empty when it concerns the whole table (rows added or removed, order of the rows or columns) or the whole list of files (format, re-sharding). |
| `value_a` | Value in version A, when there is one (old name of a renamed column, previous license, total rows of version A for `C421`/`C422`…). |
| `value_b` | Value in version B (new name of a renamed column, new license, total rows of version B for `C421`/`C422`…). |
| `detail` | Short explanation in English. |

Only the differences that **count** are listed (the ones the taxonomy reports; derived differences such as the
real size of the files do not count). Rows are sorted by code, in the order of the taxonomy, and then by
`column_or_file`. If `comparison_status` is not `ok`, there are no table rows (the metadata rows can still be there).

The names (`difference`) and dimensions (`perspective`) are read at run time from `mlevol/taxonomia.json`
(`taxonomia_v02`, the taxonomy v0.2); there is no copy of them in this folder. The mlevol agent, the common report
and the exporter to Joan's format keep using `arbol_v01` (v0.1).

### Rows added or removed (`C421`, `C422`)

The table engine reads all the data files of a version as **one table**, and its changes do not say how many rows each
one adds or removes, nor from which file. So:

- `value_a` and `value_b` are the **total rows** of each version (`n_rows_a`, `n_rows_b` of the header), and
  `column_or_file` is empty (there is no count per file).
- `detail` gives the **number** of rows added or removed **only when it can be known exactly**: the engine pairs the
  rows one to one, so with a single `C421` and no `C422` the added rows are exactly `n_rows_b − n_rows_a` (and the
  reverse for `C422`). Example: `6 new rows were added (30 → 36).`
- When rows are added and removed in the same pair, or there are two sub-types of the same code (new rows and copies
  of existing rows, for example), the number of each row is not known and `detail` gives only the totals:
  `New rows were added (30 → 36).`

## Dictionary

```python
from mlevol.un_par import diccionario

d = diccionario()      # what GET /api/dsd/dictionary of the service returns
```

The texts of `dictionary_en.json` (the meaning of every header field, status and column; `{version}` is replaced by
the version of the taxonomy) plus what is computed at run time from `taxonomia_v02`: `perspective_values` (official
definition of every dimension), `codes` (official definition of every code that has one) and `taxonomy_tree`: for
every code, its `name`, `parent`, `dimension` and `path` (for example
`Schema › Columns Set › Columns › Renamed column`). Names and definitions are never copied into the JSON.

Three blocks explain `comparison_status`, all with the status as key: `comparison_status_values` (what happened with
the tables and with the metadata, which are always compared), `comparison_status_labels` (a short label) and
`comparison_status_sizes` (what to show instead of rows × columns when there is no count; `ok` always has one).

## Taxonomy

```python
from mlevol.un_par import taxonomia

t = taxonomia()        # what GET /api/dsd/taxonomy of the service returns
```

The taxonomy as it is in `taxonomia_v02`: `version` (`v0.2`), `document`, `about`, `dimensions` (`name`,
`definition`) and `nodes` in the order of the tree, each with `code`, `name` (the one of the diagram), `text_name` (the
form used in the text, when it is another one), `parent` (null on the first level: its parent is the dimension),
`dimension`, `level` (1 under the dimension), `is_leaf`, `path`, `definition` (official; null when the node is only in
the diagram), `examples`, `note` (how this tool shows the code: not official text) and `detected_by`, only in the 22
leaf codes: `tables` (table engine), `metadata` (metadata rules), `both` or `not_shown` (`C720`).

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

The heavy modules (pandas, the table engine, the agent) are imported inside `comparar_par`, so the first comparison of a
process pays for them. A service can call `precargar()` when it starts: it imports the same modules (listed in
`MODULOS_PESADOS`), reads no data, writes nothing and opens no connection, and returns the seconds it took.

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
C000,Context Information,Related Information,README.md,mit,apache-2.0,The declared license changed (README YAML header: license).
C222,Absent column,Schema,legacy_code,legacy_code,,Column 'legacy_code' was removed.
C223,Renamed column,Schema,city,city,town,Column 'city' was renamed to 'town'.
C421,Extra row,Instances,,30,36,6 new rows were added (30 → 36).
```

## Files of this folder

| File | What it does |
|---|---|
| `__init__.py` | `comparar_par` (the contract), `diccionario`, `taxonomia`, `precargar` and `version_fork`. |
| `__main__.py` | The command line. |
| `zip_seguro.py` | Safe extraction of uploaded zips. |
| `carpeta.py` | List of files of a version folder (path, size, SHA-256). |
| `tablas.py` | The table engine on two folders (it gives the engine a local file instead of a download). |
| `metadatos.py` | The agent rules on two folders (it builds the agent's cache in a temporary folder). |
| `red.py` | Blocks every Hugging Face call during the agent rules. |
| `ingles.py` | English layer: names and paths from `taxonomia.json`, sentences for the engine subtypes (with the row counts of `C421`/`C422`) and for the agent rules. |
| `dictionary_en.json` | Meaning of every header field, status and column (the definitions of the dimensions and codes come from `taxonomia.json`). |
| `RULES.md` | Every agent rule: what it reads, what it compares, the code it gives. |

Tests: `mlevol/tests/test_un_par_zip.py`, `test_un_par_sintetico.py`, `test_un_par_taxonomia_v02.py` (the taxonomy v0.2
and `detected_by` against the code of the core) and `test_un_par_equivalencia.py` (same status
and codes as the normal path on the reference pairs of `mlevol/tests/fixtures/prueba_sep.zip`).
