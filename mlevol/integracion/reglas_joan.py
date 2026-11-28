"""Copias LIGERAS (solo biblioteca estándar) de tres reglas de la herramienta de Joan.

Las usa la descarga ligera, que en gessi2 no puede importar ningún módulo de Joan (diffengine importa pandas).
En la máquina completa se usan las funciones de Joan; estas copias solo deciden qué se baja. Las pruebas
(tests/test_integracion_reglas.py) y comprobar_upstream.py comprueban que dan lo mismo que las de Joan:

  dataset_files    <- src/diffengine/datafiles.py: dataset_files (qué archivos forman el dataset)
  estado_inicial   <- src/diffengine/pairs.py: pair_datasets y el tope de compare_datasets (too_large)
  pares_de_versiones <- src/eligibility_scan.py: version_pairs (qué versiones se comparan)

Si Joan cambia alguna de ellas, comprobar_upstream.py lo dice y hay que copiar el cambio aquí.
"""
import math
import os
import re

FORMATOS_JOAN = ("csv", "tsv", "parquet", "jsonl", "json")         # DEFAULT_CONFIG.formats y config/formats.toml
METADATA_PREFIXES = ("meta/", "meta_data/", ".github/")
METADATA_FILES = {"dataset_info.json", "dataset_infos.json", "dataset_dict.json", "state.json", "info.json",
                  "stats.json", "changelog.json"}
MB = 1024 ** 2                                                      # como eligibility_scan.MB
ESTADOS_SIN_DESCARGA = ("no_data", "absent_old", "absent_new", "identical_content", "too_large")
_NUMEROS = re.compile(r"(\d+)")


def _formato(path):
    return os.path.splitext(path)[1].lower().lstrip(".")


def _orden_natural(path):
    return [int(p) if p.isdigit() else p for p in _NUMEROS.split(path)]


def dataset_files(paths, formatos=FORMATOS_JOAN):
    """Lo mismo que diffengine.datafiles.dataset_files de Joan.

    :param paths: todos los archivos de la revisión.
    :param formatos: formatos tabulares de la ejecución.
    :return: (archivos del dataset en orden natural, formatos que aparecen, en el orden de `formatos`).
    """
    files = sorted((p for p in paths if _formato(p) in formatos and not (
        p.startswith(METADATA_PREFIXES) or os.path.basename(p) in METADATA_FILES)), key=_orden_natural)
    presentes = {_formato(p) for p in files}
    return tuple(files), tuple(f for f in formatos if f in presentes)


def id_contenido(entrada):
    """Identificador de contenido de un archivo del árbol guardado (como pairs.list_revision)."""
    return entrada.get("lfs_sha256") or entrada.get("blob_id")


def estado_inicial(arbol_viejo, arbol_nuevo, formatos, max_bytes):
    """pairs.pair_datasets + el tope de pairs.compare_datasets, sobre los árboles guardados.

    :param arbol_viejo: entradas del árbol de la revisión antigua ({path, size, blob_id, lfs_sha256}).
    :param arbol_nuevo: lo mismo, de la nueva.
    :return: (estado, archivos viejos, archivos nuevos, tamaño). El estado es no_data, absent_old,
        absent_new, identical_content, too_large o "pending" (Joan bajará y comparará).
    """
    viejo = {e["path"]: e for e in arbol_viejo if e.get("size") is not None}
    nuevo = {e["path"]: e for e in arbol_nuevo if e.get("size") is not None}
    fa, _ = dataset_files(list(viejo), formatos)
    fb, _ = dataset_files(list(nuevo), formatos)
    size = sum(viejo[f]["size"] for f in fa) + sum(nuevo[f]["size"] for f in fb)
    if not fa and not fb:
        estado = "no_data"
    elif not fa:
        estado = "absent_old"
    elif not fb:
        estado = "absent_new"
    elif fa == fb and all(id_contenido(viejo[f]) == id_contenido(nuevo[f]) for f in fa):
        estado = "identical_content"
    elif size > max_bytes:
        estado = "too_large"
    else:
        estado = "pending"
    return estado, fa, fb, size


def _orden(v):
    """Clave de orden de version_order: los vacíos o NaN al final, como pandas.sort_values."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return (1, 0.0)
    return (1, 0.0) if math.isnan(x) else (0, x)


def pares_de_versiones(filas):
    """La misma regla que eligibility_scan.version_pairs de Joan: por dataset, las versiones con commit_sha,
    ordenadas por version_order, cada una con la siguiente, sin las parejas con el mismo SHA.

    :param filas: filas de versions.csv (dicts).
    :return: lista de (dataset_id, fila de la versión antigua, fila de la nueva), en el orden del archivo.
    """
    por_dataset = {}
    for r in filas:
        por_dataset.setdefault(r["dataset_id"], []).append(r)
    out = []
    for ds, versiones in por_dataset.items():
        vs = sorted((v for v in versiones if (v.get("commit_sha") or "").strip()),
                    key=lambda v: _orden(v.get("version_order")))
        out += [(ds, a, b) for a, b in zip(vs, vs[1:]) if a["commit_sha"] != b["commit_sha"]]
    return out
