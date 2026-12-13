"""Tablas: el motor de Joan (src/diffengine) sobre dos carpetas, sin modificarlo y sin parches.

El mismo camino que la Fase 2 (eligibility_scan.compare_change_units -> pairs.compare_revisions), cambiando solo de
dónde salen la lista de archivos y los archivos:
  1. formatos tabulares de config/formats.toml (como eligibility_scan.load_formats / check_formats);
  2. config del motor = eligibility_scan.engine_config(500): DEFAULT_CONFIG con el tope de 500 MB y esos formatos;
  3. documentos JSON (decisión T-47 de Joan) con el algoritmo de eligibility_scan.json_documents, leyendo el principio
     de cada archivo del disco en lugar de pedirlo al Hub;
  4. una pairs.Revision por carpeta (tamaños, sha256 como identificador de contenido y datafiles.dataset_files), en
     lugar de pairs.list_revision (que llama a list_repo_tree);
  5. pairs.pair_datasets y pairs.compare_datasets. compare_datasets baja cada archivo con
     `call(hf_hub_download, filename=..., revision=...)`: `call` es el punto de inyección que ofrece Joan y aquí
     devuelve la ruta local. Así se usan su load_files, su diff_tables, sus estados y su status_row tal cual.
No se importa eligibility_scan: al importarse carga .env, sale si no hay HF_TOKEN y configura el logging.
Las pruebas (test_un_par_equivalencia) comprueban que 1 y 3 dan lo mismo que las funciones de Joan.
"""
import tomllib
from dataclasses import replace
from pathlib import Path

from . import RAIZ_REPO
from .red import NetworkAccessError

ARCHIVO_FORMATOS = RAIZ_REPO / "config" / "formats.toml"     # eligibility_scan.FORMATS_FILE
MB = 1024 ** 2                                               # eligibility_scan.MB
MAX_DATASET_MB = 500                                         # eligibility_scan.DEFAULT_MAX_DATASET_MB
MAX_JSON_PROBES = 20                                         # eligibility_scan.MAX_JSON_PROBES
REPO = "local"
LADOS = ("A", "B")


def formatos_joan(ruta=ARCHIVO_FORMATOS):
    """Los formatos tabulares de config/formats.toml, con las comprobaciones de eligibility_scan.check_formats."""
    from diffengine import datafiles
    with open(ruta, "rb") as f:
        orden = tomllib.load(f).get("order")
    if not isinstance(orden, list) or not orden or not all(isinstance(x, str) for x in orden):
        raise ValueError(f"{ruta}: `order` must be a non-empty list of formats")
    formatos = tuple(x.strip().lower().lstrip(".") for x in orden)
    desconocidos = [x for x in formatos if x not in datafiles.READABLE_FORMATS]
    if desconocidos or len(set(formatos)) < len(formatos):
        raise ValueError(f"{ruta}: unknown or repeated formats in `order`: {formatos}")
    return formatos


def config_motor(formatos, max_mb=MAX_DATASET_MB):
    """eligibility_scan.engine_config(max_mb) sin importar eligibility_scan."""
    from diffengine.config import DEFAULT_CONFIG
    return replace(DEFAULT_CONFIG, max_dataset_bytes=int(max_mb * MB), formats=formatos,
                   c530_min_distance=DEFAULT_CONFIG.c530_min_distance)


def documentos_json(rutas, leer_prefijo, formatos):
    """eligibility_scan.json_documents con otra forma de leer el principio de cada archivo.

    Los .json/.jsonl que son tabulares por el nombre se agrupan por document_pattern; de cada grupo (como mucho
    MAX_JSON_PROBES) se mira el principio del primer archivo en orden natural. Los que no se pueden leer o decidir
    cuentan como tablas.
    Para los JSON, eligibility_scan.is_tabular_data_path es lo mismo que datafiles.is_tabular_path: lo que añade
    is_substantive_path (dataset_infos.json, changelog.json, carpetas de metadatos) ya lo excluye datafiles.

    :param rutas: archivos (de las dos versiones: en un zip no hay "versión actual").
    :param leer_prefijo: ruta -> primeros bytes (datafiles.JSON_PROBE_BYTES).
    :param formatos: formatos tabulares.
    :return: los grupos que son documentos (frozenset).
    """
    from diffengine import datafiles
    candidatos = sorted((p for p in set(rutas) if datafiles.file_format(p) in datafiles.JSON_FORMATS
                         and datafiles.is_tabular_path(p, formatos)), key=datafiles.natural_order)
    grupos = {}
    for p in candidatos:
        grupos.setdefault(datafiles.document_pattern(p), p)
    documentos = set()
    for patron, p in list(grupos.items())[:MAX_JSON_PROBES]:
        try:
            tipo = datafiles.json_prefix_kind(leer_prefijo(p), datafiles.file_format(p))
        except Exception:
            continue
        if tipo == datafiles.DOCUMENT:
            documentos.add(patron)
    return frozenset(documentos)


def _ruta_local(raiz, ruta):
    return Path(raiz).joinpath(*ruta.split("/"))


def comparar_tablas(raiz_a, raiz_b, archivos_a, archivos_b, max_mb=MAX_DATASET_MB):
    """Compara las tablas de dos versiones con el motor de Joan.

    :param raiz_a: carpeta de la versión A (la antigua).
    :param raiz_b: carpeta de la versión B (la nueva).
    :param archivos_a: carpeta.archivos(raiz_a).
    :param archivos_b: carpeta.archivos(raiz_b).
    :return: {"estado": pairs.status_row(...) (status, n_files_from/to, n_rows_from/to, n_columns_from/to…),
              "cambios": [diffengine.output.Change] (vacía si el estado no es ok), "documentos": grupos T-47}.
    """
    from diffengine import datafiles, pairs
    raices = {"A": Path(raiz_a), "B": Path(raiz_b)}
    por_lado = {"A": archivos_a, "B": archivos_b}
    formatos = formatos_joan()
    config = config_motor(formatos, max_mb)

    en_b = {a["ruta"] for a in archivos_b}

    def leer_prefijo(ruta):
        lado = "B" if ruta in en_b else "A"
        with open(_ruta_local(raices[lado], ruta), "rb") as f:
            return f.read(datafiles.JSON_PROBE_BYTES)

    documentos = documentos_json([a["ruta"] for a in archivos_a + archivos_b], leer_prefijo, formatos)
    revs = {}
    for lado in LADOS:
        sizes = {a["ruta"]: a["tam"] for a in por_lado[lado]}
        ids = {a["ruta"]: a["id"] for a in por_lado[lado]}
        revs[lado] = pairs.Revision(lado, sizes, ids, datafiles.dataset_files(list(sizes), formatos, documentos))

    def llamada_local(funcion, *a, **k):
        """`call` de compare_datasets: la única llamada que hace es hf_hub_download(filename=, revision=)."""
        if "filename" in k and k.get("revision") in raices:
            return str(_ruta_local(raices[k["revision"]], k["filename"]))
        raise NetworkAccessError(f"Internal error: the table engine tried to call "
                                 f"{getattr(funcion, '__name__', funcion)}.")

    comparacion = pairs.pair_datasets(revs["A"], revs["B"])
    comparacion = pairs.compare_datasets(REPO, comparacion, revs["A"], revs["B"], None, call=llamada_local,
                                         config=config)
    estado = pairs.status_row(REPO, "A", "B", comparacion)
    cambios = list(comparacion.result.changes) if comparacion.status == "ok" and comparacion.result else []
    return {"estado": estado, "cambios": cambios, "documentos": sorted(documentos)}
