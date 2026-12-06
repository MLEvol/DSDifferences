#!/usr/bin/env python3
"""
Comprueba que el código de Joan (src/) sigue teniendo todo lo que mlevol usa o parchea en memoria, con la firma
esperada. Ejecutar después de cada `git merge upstream/main` (ver mlevol/SINCRONIZAR.md):

    venv/Scripts/python mlevol/comprobar_upstream.py          (Windows)
    venv/bin/python mlevol/comprobar_upstream.py              (Linux)

Una línea por nombre: OK, FALTA o CAMBIA (con lo esperado y lo encontrado). Sale con código 1 si algo falla.
Además comprueba que las copias ligeras de integracion/reglas_joan.py (las que usa la descarga ligera en el servidor
de descarga) dan lo mismo que las funciones de Joan.

Importa los módulos de Joan con un HF_TOKEN ficticio SOLO en memoria (si no hay uno): importar eligibility_scan
sin token termina el proceso. No se conecta a nada.
"""
import inspect
import os
import sys
from pathlib import Path

MLEVOL = Path(__file__).resolve().parent
sys.path.insert(0, str(MLEVOL))
from integracion import rutas  # noqa: E402

# nombre -> parámetros esperados al principio de la firma (los que pasamos o de los que dependemos)
FUNCIONES = {
    "eligibility_scan": {
        "cluster_commit_times": ["commit_times", "gap_hours"],
        "has_time_dispersed_substantive_commits": ["commit_times", "min_gap_hours"],
        "eligibility_criterion": ["n_tags", "n_branches", "tabular_commits", "tags_only"],
        "classify_dataset": ["dataset_id", "tags_only", "metadata"],
        "use_formats": ["formats"],
        "tabular_formats": [],
        "new_run_dir": ["parent"],
        "run_classification": ["versions_csv", "config"],
        "engine_config": ["max_dataset_mb", "min_distribution_distance"],
        "version_pairs": ["versions"],
        "iter_all_dataset_ids": [],
        "sample_entry": ["item"],
        "report_documents": ["run_dir"],              # T-47: documentos JSON de la Fase 0 (copia en reglas_joan)
        "split_documents": ["text"],
    },
    "version_extractor": {
        "extract_versions_for_dataset": ["dataset_id"],
        "list_repo_tree": None,                       # importado de huggingface_hub (solo que exista)
    },
    "diffengine.pairs": {
        "list_revision": ["repo_id", "revision", "token", "call", "config", "documents"],
        "pair_datasets": ["old", "new"],
        "compare_datasets": ["repo_id", "comparison", "old", "new", "token", "call", "config"],
        "compare_revisions": ["repo_id", "old_rev", "new_rev", "token", "call", "config", "documents"],
        "_load_files": ["repo_id", "revision", "files", "token", "call", "config"],
        "hf_hub_download": None,
        "list_repo_tree": None,
    },
    "diffengine.datafiles": {
        "dataset_files": ["paths", "formats", "documents"],
        "document_pattern": ["path"],
    },
    "run_pipeline": {
        "run_full_pipeline": ["sample_size", "max_scanned", "num_threads", "tags_only", "input_csv",
                              "skip_version_extraction", "skip_classification", "skip_size", "skip_warehouse",
                              "max_dataset_mb"],
    },
}
CONSTANTES = {
    "eligibility_scan": ["MIN_SUBSTANTIVE_GAP_HOURS", "MAX_COMMITS", "ELIGIBILITY_REASONS", "DATA_DIR",
                         "COMPARISON_STATUS_FILE", "HF_TOKEN", "MB"],
    "diffengine.output": ["STATUS_COLUMNS", "CLASSIFICATION_COLUMNS", "TABULAR_CODES", "CODE_DESCRIPTIONS"],
    "diffengine.datafiles": ["METADATA_PREFIXES", "METADATA_FILES"],
}
# columnas que lee el informe común (las de develop, opcionales: si faltan, se avisa pero no falla)
COLUMNAS_STATUS = ["dataset_id", "version_from", "version_to", "status", "n_codes"]
COLUMNAS_STATUS_DEVELOP = ["n_rows_from", "n_rows_to", "n_columns_from", "n_columns_to", "n_files_dropped_from",
                           "n_files_dropped_to"]
CAMPOS_VERSION_DEVELOP = ["data_size_bytes", "metadata_size_bytes", "n_data_files", "n_metadata_files"]
CAMPOS_REVISION = ["revision", "sizes", "content_ids", "data"]
CAMPOS_COMPARISON = ["old", "new", "size_bytes", "status", "result"]
HF = ["hf_hub_download", "list_repo_tree", "try_to_load_from_cache", "HfFileSystem", "HfApi"]
HF_ERRORES = ["OfflineModeIsEnabled", "LocalEntryNotFoundError"]


class Informe:
    def __init__(self):
        self.fallos, self.avisos = 0, 0

    def ok(self, nombre, detalle=""):
        print(f"  OK      {nombre}" + (f"  ({detalle})" if detalle else ""))

    def falta(self, nombre, detalle=""):
        self.fallos += 1
        print(f"  FALTA   {nombre}" + (f"  {detalle}" if detalle else ""))

    def cambia(self, nombre, esperado, encontrado):
        self.fallos += 1
        print(f"  CAMBIA  {nombre}\n            esperado:   {esperado}\n            encontrado: {encontrado}")

    def aviso(self, nombre, detalle):
        self.avisos += 1
        print(f"  AVISO   {nombre}  {detalle}")


def comprobar_firma(inf, modulo, nombre, obj, esperados):
    if esperados is None:
        inf.ok(f"{modulo}.{nombre}")
        return
    try:
        params = list(inspect.signature(obj).parameters)
    except (TypeError, ValueError):
        inf.cambia(f"{modulo}.{nombre}", f"función con ({', '.join(esperados)})", repr(obj))
        return
    if params[:len(esperados)] != esperados:
        inf.cambia(f"{modulo}.{nombre}", f"({', '.join(esperados)}, …)", f"({', '.join(params)})")
    else:
        inf.ok(f"{modulo}.{nombre}", f"({', '.join(params)})")


def comprobar_copias(inf, datafiles, pairs, es):
    """Las copias ligeras de integracion/reglas_joan.py dan lo mismo que las funciones de Joan."""
    import pandas as pd
    from integracion import reglas_joan as rj
    casos = [
        ["data/train-00010.csv", "data/train-2.csv", "meta/episodes.jsonl", "info.json", "x.parquet", "README.md",
         "a/b/stats.json", "z.JSON", ".github/w.csv", "t.tsv", "d.jsonl"],
        ["only.txt", "README.md"], [], ["a.json", "b.json", "dataset_info.json", "meta_data/x.csv"],
    ]
    formatos = [("csv", "tsv", "parquet", "jsonl", "json"), ("json", "csv"), ("parquet",)]
    documentos = [frozenset(), frozenset({"a.json", "data/train-#.csv"}), frozenset({"d.jsonl", "z.JSON"})]
    for paths in casos:
        for f in formatos:
            for docs in documentos:
                j = datafiles.dataset_files(paths, f, docs)
                c = rj.dataset_files(paths, f, docs)
                if (j.files, j.formats) != c:
                    inf.cambia("reglas_joan.dataset_files", f"{(j.files, j.formats)} con {set(docs)}", f"{c}")
                    return
        for p in paths:
            if datafiles.document_pattern(p) != rj.document_pattern(p):
                inf.cambia("reglas_joan.document_pattern", datafiles.document_pattern(p), rj.document_pattern(p))
                return
    inf.ok("reglas_joan.dataset_files = diffengine.datafiles.dataset_files (también con documentos JSON)")
    for celda in ("", "a.json", "a.json;data/x-#.json", ";b.json;", None, float("nan")):
        if es.split_documents(celda) != rj.separar_documentos(celda):
            inf.cambia("reglas_joan.separar_documentos", es.split_documents(celda), rj.separar_documentos(celda))
            return
    inf.ok("reglas_joan.separar_documentos = eligibility_scan.split_documents")

    def arbol(entradas):
        return [{"path": p, "size": s, "blob_id": b, "lfs_sha256": None} for p, s, b in entradas]
    casos_par = [
        ([], []), ([("a.csv", 10, "x")], []), ([], [("a.csv", 10, "x")]),
        ([("a.csv", 10, "x")], [("a.csv", 10, "x")]), ([("a.csv", 10, "x")], [("a.csv", 12, "y")]),
        ([("a.csv", 10 ** 9, "x")], [("a.csv", 10 ** 9, "y")]), ([("a.csv", 10, "x")], [("b.csv", 10, "x")]),
    ]
    from types import SimpleNamespace
    for viejo, nuevo in casos_par:
        rv = [SimpleNamespace(path=p, size=s, blob_id=b, lfs=None) for p, s, b in viejo]
        rn = [SimpleNamespace(path=p, size=s, blob_id=b, lfs=None) for p, s, b in nuevo]
        orig = pairs.list_repo_tree
        try:
            pairs.list_repo_tree = lambda *a, _e=rv, **k: _e
            old = pairs.list_revision("r/x", "a", None)
            pairs.list_repo_tree = lambda *a, _e=rn, **k: _e
            new = pairs.list_revision("r/x", "b", None)
        finally:
            pairs.list_repo_tree = orig
        cmp = pairs.pair_datasets(old, new)
        estado_j = cmp.status
        if estado_j == "pending" and cmp.size_bytes > pairs.DEFAULT_CONFIG.max_dataset_bytes:
            estado_j = "too_large"
        estado_c = rj.estado_inicial(arbol(viejo), arbol(nuevo), pairs.DEFAULT_CONFIG.formats,
                                     pairs.DEFAULT_CONFIG.max_dataset_bytes)[0]
        if estado_j != estado_c:
            inf.cambia("reglas_joan.estado_inicial", f"{estado_j} (Joan) en {viejo} -> {nuevo}", estado_c)
            return
    inf.ok("reglas_joan.estado_inicial = pairs.pair_datasets + tope de compare_datasets")

    filas = [
        {"dataset_id": "a", "version_order": "2", "commit_sha": "s2"}, {"dataset_id": "a", "version_order": "1",
                                                                      "commit_sha": "s1"},
        {"dataset_id": "a", "version_order": "3", "commit_sha": "s2"}, {"dataset_id": "a", "version_order": "4",
                                                                      "commit_sha": ""},
        {"dataset_id": "a", "version_order": "5", "commit_sha": "s5"}, {"dataset_id": "b", "version_order": "1",
                                                                      "commit_sha": "t1"},
        {"dataset_id": "b", "version_order": "2", "commit_sha": "t2"},
    ]
    df = pd.DataFrame(filas)
    df["version_order"] = df["version_order"].astype(int)
    df["commit_sha"] = df["commit_sha"].replace("", None)
    joan = [(ds, a, b) for ds, g in df.groupby("dataset_id", sort=False) for a, b in es.version_pairs(g)]
    copia = [(ds, a["commit_sha"], b["commit_sha"]) for ds, a, b in rj.pares_de_versiones(filas)]
    if joan != copia:
        inf.cambia("reglas_joan.pares_de_versiones", joan, copia)
    else:
        inf.ok("reglas_joan.pares_de_versiones = eligibility_scan.version_pairs")


def main():
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    print("Comprobando el código de Joan que usa mlevol (src/ de este repositorio)\n")
    rutas.preparar_sys_path(joan=True)
    ficticio = not os.environ.get("HF_TOKEN")
    if ficticio:
        os.environ["HF_TOKEN"] = "comprobar-upstream"           # solo en memoria
    sys.dont_write_bytecode = True
    inf = Informe()
    import importlib
    modulos = {}
    for nombre in ("run_pipeline", "eligibility_scan", "version_extractor", "diffengine.pairs",
                   "diffengine.datafiles", "diffengine.output"):
        try:
            modulos[nombre] = importlib.import_module(nombre)
        except BaseException as e:                     # SystemExit incluido
            inf.falta(f"módulo {nombre}", f"no se puede importar: {type(e).__name__}: {e}")
    print("Funciones (y los primeros parámetros de su firma):")
    for mod, funciones in FUNCIONES.items():
        m = modulos.get(mod)
        if m is None:
            continue
        for nombre, esperados in funciones.items():
            if not hasattr(m, nombre):
                inf.falta(f"{mod}.{nombre}")
            else:
                comprobar_firma(inf, mod, nombre, getattr(m, nombre), esperados)
    print("\nConstantes:")
    for mod, nombres in CONSTANTES.items():
        m = modulos.get(mod)
        if m is None:
            continue
        for nombre in nombres:
            (inf.ok if hasattr(m, nombre) else inf.falta)(f"{mod}.{nombre}")
    es = modulos.get("eligibility_scan")
    if es is not None and hasattr(es, "MIN_SUBSTANTIVE_GAP_HOURS"):
        h = es.MIN_SUBSTANTIVE_GAP_HOURS
        if not isinstance(h, (int, float)):
            inf.cambia("eligibility_scan.MIN_SUBSTANTIVE_GAP_HOURS", "un número", repr(h))
        else:
            for f in ("cluster_commit_times", "has_time_dispersed_substantive_commits"):
                d = getattr(getattr(es, f, None), "__defaults__", None)
                if d != (h,):
                    inf.cambia(f"eligibility_scan.{f}.__defaults__",
                               f"({h},) = MIN_SUBSTANTIVE_GAP_HOURS (el parche de horas cambia __defaults__)", d)
                else:
                    inf.ok(f"eligibility_scan.{f}.__defaults__", f"{d}")
            if h != 6.0:
                inf.aviso("eligibility_scan.MIN_SUBSTANTIVE_GAP_HOURS", f"ahora es {h:g} h (antes 6 h)")
        if "B" not in getattr(es, "ELIGIBILITY_REASONS", {}):
            inf.falta('eligibility_scan.ELIGIBILITY_REASONS["B"]')
    out = modulos.get("diffengine.output")
    if out is not None and hasattr(out, "STATUS_COLUMNS"):
        print("\nColumnas de comparison_status que lee el informe común:")
        for c in COLUMNAS_STATUS:
            (inf.ok if c in out.STATUS_COLUMNS else inf.falta)(f"STATUS_COLUMNS: {c}")
        for c in COLUMNAS_STATUS_DEVELOP:
            if c in out.STATUS_COLUMNS:
                inf.ok(f"STATUS_COLUMNS: {c}")
            else:
                inf.aviso(f"STATUS_COLUMNS: {c}", "no está (el informe la deja vacía)")
    ve = modulos.get("version_extractor")
    if ve is not None and hasattr(ve, "VersionRow"):
        import dataclasses
        campos = {f.name for f in dataclasses.fields(ve.VersionRow)} if dataclasses.is_dataclass(ve.VersionRow) \
            else set(getattr(ve.VersionRow, "__annotations__", {}))
        for c in CAMPOS_VERSION_DEVELOP:
            if c in campos:
                inf.ok(f"VersionRow.{c}")
            else:
                inf.aviso(f"VersionRow.{c}", "no está (el informe la deja vacía)")
    pairs = modulos.get("diffengine.pairs")
    if pairs is not None:
        import dataclasses
        for clase, campos in (("Revision", CAMPOS_REVISION), ("Comparison", CAMPOS_COMPARISON)):
            c = getattr(pairs, clase, None)
            if c is None:
                inf.falta(f"diffengine.pairs.{clase}")
                continue
            tiene = [f.name for f in dataclasses.fields(c)]
            faltan = [x for x in campos if x not in tiene]
            if faltan:
                inf.cambia(f"diffengine.pairs.{clase}", campos, tiene)
            else:
                inf.ok(f"diffengine.pairs.{clase}", ", ".join(tiene))
    print("\nhuggingface_hub:")
    import re
    fijadas = {}
    for nombre, ruta in (("Joan", rutas.RAIZ_REPO / "requirements.txt"),
                         ("descarga", MLEVOL / "requirements-descarga.txt")):
        m = re.search(r"(?im)^huggingface[_-]hub==([^\s#]+)", ruta.read_text(encoding="utf-8")) if ruta.exists() else None
        fijadas[nombre] = m.group(1) if m else None
    if fijadas["Joan"] != fijadas["descarga"]:
        inf.cambia("requirements-descarga.txt: huggingface_hub", f"=={fijadas['Joan']} (la de requirements.txt de Joan)",
                   f"=={fijadas['descarga']}")
    else:
        inf.ok("requirements-descarga.txt: huggingface_hub", f"=={fijadas['Joan']}, la misma que Joan")
    import huggingface_hub
    import huggingface_hub.errors as hf_errors
    for n in HF:
        (inf.ok if hasattr(huggingface_hub, n) else inf.falta)(f"huggingface_hub.{n}", huggingface_hub.__version__)
    for n in HF_ERRORES:
        (inf.ok if hasattr(hf_errors, n) else inf.falta)(f"huggingface_hub.errors.{n}")
    if all(modulos.get(m) for m in ("diffengine.datafiles", "diffengine.pairs", "eligibility_scan")):
        print("\nCopias ligeras (integracion/reglas_joan.py) frente a las funciones de Joan:")
        comprobar_copias(inf, modulos["diffengine.datafiles"], modulos["diffengine.pairs"], modulos["eligibility_scan"])
    if ficticio:
        del os.environ["HF_TOKEN"]
    print(f"\n{'=' * 70}")
    if inf.fallos:
        print(f"  {inf.fallos} PROBLEMA(S): el código de Joan cambió en algo que mlevol usa. Revisa los módulos de "
              f"mlevol/integracion/ que lo usan (joan.py, descarga.py, reglas_joan.py, informe.py) antes de "
              f"ejecutar nada. Ver mlevol/SINCRONIZAR.md.")
    else:
        print(f"  Todo lo que mlevol usa de Joan sigue ahí ({inf.avisos} aviso(s)).")
    print("=" * 70)
    return 1 if inf.fallos else 0


if __name__ == "__main__":
    sys.exit(main())
