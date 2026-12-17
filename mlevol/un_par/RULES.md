# Rules of `mls_dsdifferences` without a language model

This page lists **every rule** that `mlevol.un_par` applies to the metadata, taken from the code of the mlevol agent
(`mlevol/agente/reglas/`, order in `mlevol/agente/pipeline.py`, codes in `mlevol/agente/taxonomia.py` and
`mlevol/taxonomia.json`). The tool runs the agent with backend `ninguno`: **no language model**. Nothing in the agent
is changed for this tool: the same rules run in the same order as in the normal path
(`python -m mlevol --backend ninguno`), and `mlevol/tests/test_un_par_equivalencia.py` checks that both give the same
codes.

The tables (columns, rows, values) are compared by the table engine (`src/diffengine`); its codes are summarised at the
end.

**Codes** (names of the taxonomy v0.2). C000 = Context Information, C100 = Content Information, both in *Related Information*. C610 Storage location,
C621 Format type, C622 Format configuration, C710 Horizontal (fragmentation), all in *Storage*. "Does not count" means
the taxonomy does not report it (it is derived from another difference, P2, or it concerns non-tabular files, P1):
it is not shown in the table.

## What the rules read

| Input | How the tool gets it from the two folders |
|---|---|
| List of files | Every file of each version folder: path, size and SHA-256 of the content (`.git/` and `__MACOSX/` are ignored). |
| Metadata files | Chosen by the agent (`clasificar_metadatos`): always `README`, `LICENSE`, `LICENCE`, `COPYING`, `NOTICE`, `CITATION`, `CHANGELOG`, `AUTHORS`, `datasheet`, `MANIFEST` (any extension), `croissant.json`, `dataset_info.json`, `dataset_infos.json`, `info.json`, `metadata.json`, `datapackage.json`, `dataset_card.json`; also small `.md .yaml .yml .cff .bib .toml .cfg .rst` files and `.json` files up to 200 KB, unless there are more than 5 of the same extension in the folder (then they are data). Hidden files, code and model files are never metadata; a file name repeated in more than 5 folders is data. Files larger than 1 MB are skipped; at most 40 per version. |
| README YAML header | The YAML block between the first two `---` lines of the root `README.md`. |
| Data files | Every other file that is not code (`.py .ipynb .sh .bat .r .js`), not a model file (tokenizer, weights) and not a README picture (5 or fewer images or PDFs of an extension). |
| First lines of CSV/TSV | The first 4096 bytes of up to 6 `.csv .tsv .psv .tab` files per version (first one per folder). |
| Columns of the data files | The tabular files (`.csv .tsv .parquet .jsonl .json`) are read by the fragmentation rule. |
| Changed lines | For each metadata file, the lines only in A and the lines only in B (a new or removed file counts whole). |

## Rules that produce differences

In the order they run. The "Code" column is what the rule gives **without a model**.

| # | Rule (code) | What it reads | What it compares | Code | Example |
|---|---|---|---|---|---|
| 1 | Measured format (`inventario.cambios_inventario` + `UnirInventario`) | List of data files | The set of file extensions. A change if an extension disappears, or a new one appears for a file whose name already existed in A. Sub-type: *tipo* (the tabular type changes), *compresion* (same tabular type, other compression), *no_tabular* (only non-tabular extensions change), *lerobot_meta* (only files in LeRobot `meta/` change). A new extension with no equivalent in A is a "new table" note, not shown. | *tipo* → **C621**; *compresion* → **C622**; *no_tabular*, *lerobot_meta* → does not count | `data.json` → `data.parquet` (C621); `t.csv` → `t.csv.gz` (C622) |
| 2 | Measured field delimiter (`inventario.cambios_inventario`) | First lines of CSV/TSV | Delimiter detected in each file: the same file with another delimiter, or different sets of delimiters. | **C622** | comma (,) → semicolon (;) |
| 3 | Declared field delimiter (`separador.regla_separador_extra`) | Changed lines of metadata files | Sentences such as "comma-separated", "sep=';'", "delimited by tabs", "separado por comas", in the lines removed from A and added in B. | **C100** if no file changes (see rule 17); otherwise does not count | README: "comma-separated" → "semicolon-separated" |
| 4 | Decimal separator (`separador.regla_separador_extra`) | First lines of CSV/TSV | Decimal point or comma of the numbers. | Does not count here (the table engine gives it as C323) | 3.14 → 3,14 |
| 5 | Temporal (`ReglaTemporal`) | Changed lines of metadata files | Year ranges ("from 2015 to 2023", "2015–2023"); collection or publication frequency (daily, monthly, every 10 minutes… next to words such as *updated*, *released*, *collected*); sampling frequency (30 fps, 50 Hz, 16 kHz, *sampling rate*). One difference per kind. | **C100** | "collected 2015–2020" → "collected 2015–2023" |
| 6 | License (`ReglaCabeceraYaml`) | README YAML header | `license`, `license_name`, `license_link`, normalised ("CC-BY-4.0" = "cc by 4.0", known aliases). | **C000** | mit → apache-2.0 |
| 7 | Languages (`ReglaCabeceraYaml`) | README YAML header | `language` (normalised to ISO 639-3: en = eng), `multilinguality`. | **C100** | language: (none) → est |
| 8 | ML tasks (`ReglaCabeceraYaml`) | README YAML header | `task_categories`, `task_ids`. | **C000** | (none) → text-generation |
| 9 | Provenance (`ReglaCabeceraYaml`) | README YAML header | `source_datasets`, `annotations_creators`, `language_creators`. | **C000** | source_datasets: extended\|copa |
| 10 | Tags (`ReglaCabeceraYaml`) | README YAML header | `tags`. | **C000** | tags: [legal] → [legal, finance] |
| 11 | Access (`ReglaCabeceraYaml`) | README YAML header | Keys that start with `extra_gated` or `gated`. | **C000** | the dataset starts to ask for access conditions |
| 12 | Name (`ReglaCabeceraYaml`) | README YAML header | `pretty_name`. | **C000** | (none) → XCOPA |
| 13 | Configurations and splits (`ReglaCabeceraYaml`) | README YAML header | `configs`: configurations added or removed, default configuration, files of a configuration (*configuraciones*); split names of a configuration (*split*). If `configs` did not change, the split names of `dataset_info` (*split*). | **C100** if no file changes (see rule 17); otherwise does not count | configs: default → default, extra |
| 14 | Categorical values (`ReglaCabeceraYaml`) | README YAML header | `class_label` names of the `dataset_info` features (order and values). | **C100** | [neg, pos] → [pos, neg] |
| 15 | Declared size and schema (`ReglaCabeceraYaml`) | README YAML header | `size_categories`; rows and bytes of `dataset_info`; columns and types of `dataset_info`. | Does not count (P2) | num_examples: 100 → 120 |
| 16 | Other YAML keys (`ReglaCabeceraYaml`) | README YAML header | Any other key. | Free text: `C000/C100` (undecided), **not shown** | annotations: … |
| 17 | Modality (`ReglaModalidad`) | List of data files | Image, audio, video and 3D extensions of the data files. | **C100** | audio → audio, image |
| 18 | LeRobot (`ReglaLeRobot`) | `meta/info.json` (when it has `codebase_version` or `total_episodes`), `meta/stats.json` | Key by key. `total_*` and `splits`: counters. `fps`, `robot_type`, `features`, `codebase_version`: descriptive. `data_path`, `video_path`, `chunks_size`, `files_size_in_mb`, `data_files_size_in_mb`, `video_files_size_in_mb`: paths. `meta/stats.json`: statistics. Other keys: free text. | Descriptive → **C100**; paths → **C100** only if there is no C610/C710 in the pair, otherwise does not count; counters and statistics → does not count; other keys → `C000/C100`, not shown | fps: 30 → 50 (C100) |
| 19 | Croissant (`ReglaCroissant`) | `*croissant.json` | `version`, `dateModified`, `datePublished`, `dateCreated` (*version_declarada*); every `rai:*` key (*rai_croissant*). | **C000** | version 1.0.0 → 1.1.0 |
| 20 | Documents (`ReglaDocumentos`) | Metadata files (README without its YAML header) | A metadata file that changed (ignoring spaces) and that no other difference cites. If its path contains "split": *split*; otherwise free text. | *split* → **C100** if no file changes, otherwise does not count; free text → `C000/C100`, not shown; `dataset_info(s).json` → does not count (P2) | `splits.yaml` modified (C100); `CHANGELOG.md` modified (not shown) |
| 21 | Citation (`ReglaCita`) | Changed lines of metadata files | Lines that are a citation: BibTeX blocks and entries (`@article{…}`), a "Citation", "How to cite" or "BibTeX" section that really contains a citation (BibTeX, "please cite", a DOI, arXiv, "X et al. 2024"), and the whole of `CITATION*`, `.bib`, `.cff` files. Changes outside the citation in the same file are free text. | **C000** (outside the citation: `C000/C100`, not shown) | BibTeX entry with a new author |
| 22 | Source (`ReglaFuente`) | Metadata files present in both versions | F1: a line with a location key (`@id`, `url`, `homepage`, `repository`, `download_url`, `sameAs`) points to another domain, and the old domain no longer appears in B. F3: the lines labelled as generator ("Generator:", "Generated by", "Generation model") name another model family (gpt, llama, qwen, gemini, claude, mistral…). At most one per pair. | **C000** | homepage: old-host.org → new-host.org |
| 23 | Reorganisation (`ReglaReorganizacion`) | List of data files with SHA-256 | Re-sharding: the same table in another number of shards (`-00000-of-00009` → `-of-00006`). Renaming: the same content (same hash) under another path. Regrouping: 5 or more files of an extension disappear and at most half as many appear (or the reverse), with a total size between ×0.5 and ×2. Only tabular files count. | Re-sharding, regrouping → **C710**; renaming → **C610**; non-tabular → does not count | `dummy/et/1.0.0/test.jsonl` → `dummy/et/1.1.0/test.jsonl` (C610) |
| 24 | Fragmentation (`ReglaFragmentacion`) | Columns of each tabular data file | Files with the same columns are one table (MultiFile diagram). The same table split differently → C710; only renamed → C610 (joined with rule 23 when it is the same code). Files only added or removed → new or removed rows, which the table engine reports (C421/C422). Tables with other columns (C720) are only noted. | **C710**, **C610**; rows → does not count here; C720 → not shown | `train.csv` → `train-1.csv` + `train-2.csv` |
| 25 | History (`ReglaHistorial`) | Commit history | Date of the version, commits, contributors. | C000, **not available** (a zip has no history) | — |
| 26 | Real size (`ReglaTamanoReal`) | List of data files | Sum of the sizes of the data files. | Does not count (P2) | 0.9 KB → 0.9 KB (+2%) |
| 27 | Free text (`ClasificarTextoLibre`) | — | Asks the model whether free text is C000 or C100. | Without a model: `C000/C100`, **not shown** | — |
| 28 | Final codes (`Finalizar`) | All the differences | Gives each difference its code. **Rule of derived differences:** what is only *declared* (rules 3, 13 and 20 *split*; a declared format can only come from the model) is C100 only if the files do not change; if the pair also has C610, C621, C622, C710, new or removed tables, or new or removed rows from rule 24, it does not count. LeRobot paths (rule 18) only look at C610 and C710. | — | — |
| 29 | Derived from the table engine (`integracion/formato_joan.cambios_del_par`) | Codes of the table engine in the pair | Same rule as 28 for what is declared and was C100: if the table engine gives C421 or C422 in the pair, it does not count. (The common report of the normal path applies it too.) | — | declared splits change and rows are added → only C421 |

## Rules that only filter the model's answers (no effect without a model)

They run, but without a model there is nothing for them to filter: `OtroAOtrosMetadatos`, `Respaldo`,
`ArchivoPorCita`, `ReshardingEnCita`, `FormatoSeparadorMedidos` (filter part; it also prepares rules 3 and 4),
`LicenciaIgual`, `ArchivoInexistente`, `FueraC100` (it notes new or removed tables and model files, which are outside
the taxonomy and not shown), `AgruparOtrosPorArchivo`, `SplitTemporalSinSosten`, `CabeceraDuplicada`,
`DescartarSinSosten`.

## Which rules give C000 or C100 without a model

**C000 — Context Information:**

1. License of the README YAML header: `license`, `license_name`, `license_link` (rule 6).
2. ML tasks: `task_categories`, `task_ids` (rule 8).
3. Provenance: `source_datasets`, `annotations_creators`, `language_creators` (rule 9).
4. Tags: `tags` (rule 10).
5. Access conditions: `extra_gated*`, `gated*` (rule 11).
6. Name: `pretty_name` (rule 12).
7. Version and dates declared in a Croissant file: `version`, `dateModified`, `datePublished`, `dateCreated` (rule 19).
8. Responsible AI fields of a Croissant file: `rai:*` (rule 19).
9. Citation: BibTeX, Citation section, `CITATION*`, `.bib`, `.cff` (rule 21).
10. Source: hosting domain (F1) and generator model (F3) (rule 22).

(Date of the version, commits and contributors are also C000, but they need the commit history: not available.)

**C100 — Content Information:**

1. Languages: `language`, `multilinguality` (rule 7).
2. Categorical values: `class_label` of the `dataset_info` in the README YAML header (rule 14).
3. Modality of the data files: image, audio, video, 3D (rule 17).
4. Temporal: collection period, collection or publication frequency, sampling frequency (rule 5).
5. Descriptive fields of LeRobot `meta/info.json`: `fps`, `robot_type`, `features`, `codebase_version` (rule 18).
6. Declared — only when the data files do not change (rules 28 and 29): configurations and splits of the README YAML
   header (rule 13), a metadata file with "split" in its path (rule 20), a declared field delimiter (rule 3), LeRobot
   paths and chunk sizes (rule 18, only against C610/C710).

## What is lost without the model

- **Free text.** Changes in the text of the README (below the YAML header), CHANGELOG, documentation and any other
  metadata file, other YAML keys (rule 16), other LeRobot keys (rule 18) and the text around a citation (rule 21):
  with a model they are classified as C000 or C100; without one they stay `C000/C100` and **are not shown**. A
  README that only changes its prose therefore gives no row.
- **What the model would find and the rules confirm:** a license, format, split, temporal or source change written
  only in prose (the model reads it; the rules only read the fields and patterns above).
- **History** (rule 25): no commit dates, commits or contributors; no downloads or likes.

## Table engine codes (`src/diffengine`)

Only when `comparison_status` is `ok`. All data files of a version (CSV, TSV, Parquet, JSON Lines, JSON tables) are read
as one table. The `detail` column explains the sub-type of the engine in English.

| Code | Difference | Sub-types in `detail` |
|---|---|---|
| C210 | Columns order | — |
| C221 | Extra column | derived from other columns / unexplained |
| C222 | Absent column | mostly empty / duplicate of another column / unexplained |
| C223 | Renamed column | old name → new name (`column_or_file` is the old name, as for C222; the new name is in `value_b`) |
| C311 | Categorical column type | to numerical, to categorical, one-hot |
| C312 | Allowed categorical column values | recoded, relabelled, anonymised, merged, split, representation, cell edits |
| C321 | Numerical column type | to categorical, to numerical, real to integer |
| C322 | Allowed numerical column values | renumbered, noise, cell edits, factor, linear, min-max, standardisation, normalisation, log, square root, reciprocal, exponential, rounding |
| C323 | Numerical column format | representation (decimal comma, scientific notation) |
| C410 | Rows order | sorted by a column |
| C421 | Extra row | new rows / repeated rows, with the rows of each version (see below) |
| C422 | Absent row | duplicates removed, all rows, rows with missing values, extreme values, a filter, unexplained, with the rows of each version (see below) |
| C510 | Extra missing value | share of missing values grows / values deleted |
| C520 | Absent missing value | share of missing values falls / filled in (mean, median, mode, constant) |
| C530 | Value update not involving missing | distribution of a column / correlation between two columns |

**Renamed columns (C223).** `column_or_file` is the name of the column in version A (the old name), as for a removed
column (C222); `value_a` repeats it and `value_b` is the new name.

**Rows added or removed (C421, C422).** The engine reads all the data files of a version as one table and does not
say how many rows each change adds or removes, nor from which file. `value_a` and `value_b` are the total rows of each
version and `column_or_file` is empty. `detail` gives the number of rows only when it can be known exactly: the engine
pairs the rows one to one, so with a single C421 and no C422 the added rows are `n_rows_b − n_rows_a` (and the reverse
for C422), as in `6 new rows were added (30 → 36).`. With rows added and removed in the same pair, or two sub-types of
the same code, `detail` gives only the totals: `New rows were added (30 → 36).`
