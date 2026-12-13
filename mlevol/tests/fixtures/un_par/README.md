# Synthetic pair for `mlevol.un_par`

Two small hand-made versions of a dataset, used by `mlevol/tests/test_un_par_sintetico.py` (and reusable by the
MLSToolbox `mls_dsdifferences` service). Each zip has a single root folder (`version_a/`, `version_b/`).

| File | version_a | version_b |
|---|---|---|
| `README.md` | YAML header `license: mit` | `license: apache-2.0` (rest identical) |
| `data/people.csv` | 30 rows; columns `id, name, city, legacy_code, score` | the same 30 rows plus 6 new ones (ids 31–36); `city` renamed to `town`; `legacy_code` removed |

Expected differences (the ones that count):

| code | difference | column_or_file | value_a | value_b |
|---|---|---|---|---|
| C000 | Context (External) | README.md | mit | apache-2.0 |
| C222 | Absent column | legacy_code | legacy_code | |
| C223 | Renamed column | town | city | town |
| C421 | Extra row | | | |

The real size of the data file also changes; the agent marks it as derived ("does not count"), so it is not shown.
