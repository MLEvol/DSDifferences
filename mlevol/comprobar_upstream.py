#!/usr/bin/env python3
"""
Comprueba que el código de Joan (src/) sigue teniendo todo lo que mlevol usa o parchea en memoria, con la firma
esperada. Ejecutar después de cada `git merge upstream/main` (ver mlevol/SINCRONIZAR.md):

    venv/Scripts/python mlevol/comprobar_upstream.py          (Windows)
    venv/bin/python mlevol/comprobar_upstream.py              (Linux)

Una línea por nombre: OK, FALTA o CAMBIA (con lo esperado y lo encontrado). Sale con código 1 si algo falla.
Además comprueba que las copias ligeras de integracion/reglas_joan.py (las que usa la descarga ligera en el servidor
de descarga) dan lo mismo que las funciones de Joan, y que la carga ligera de la descarga masiva sigue siendo posible
(imports, funciones alcanzables sin pandas, huellas del pegamento que reproduce masiva.py y la carga en un
subproceso).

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
        # descarga masiva (integracion/masiva.py, carga ligera)
        "classify_dataset_safe": ["args"],
        "listing_metadata": ["dataset"],
        "compute_funnel_stats": ["counts"],
    },
    "version_extractor": {
        "extract_versions_for_dataset": ["dataset_id", "eligibility_reason", "hf_token", "retry_config",
                                         "compute_size", "tabular_commits", "documents"],
        "list_repo_tree": None,                       # importado de huggingface_hub (solo que exista)
    },
    "errors": {
        "with_retry": ["fn"],
        "classify_error": ["exc"],
        "append_failure_row": ["path", "dataset_id", "category", "message", "retries_attempted", "source"],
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
                         "COMPARISON_STATUS_FILE", "HF_TOKEN", "MB", "LISTING_FIELDS", "INTERNAL_FIELDS", "api",
                         "FunnelCounts", "FAILURES_LOG_PATH"],
    "version_extractor": ["VersionRow", "RETRY_CONFIG"],
    "errors": ["RETRIED_CATEGORIES"],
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


# ---------------------------------------------------------------------------------------------------------------
# Descarga masiva: la carga ligera usa las funciones REALES de Joan con sustitutos de pandas, diffengine.pairs y
# diffengine.output (integracion/joan_ligero.py). Aquí se comprueba que sigue siendo posible.
# ---------------------------------------------------------------------------------------------------------------
ARCHIVOS_LIGEROS = {"es": "eligibility_scan.py", "ve": "version_extractor.py"}
RAICES_LIGERAS = [("es", "classify_dataset_safe"), ("es", "listing_metadata"), ("es", "compute_funnel_stats"),
                  ("es", "split_documents"), ("es", "use_formats"), ("ve", "extract_versions_for_dataset")]
SUSTITUIDOS_NOMBRES = {"pd", "pairs", "classification_frame", "status_frame"}   # lo que dan los sustitutos
IMPORTS_LIGEROS = {"dotenv", "tqdm", "huggingface_hub", "errors", "timing", "eligibility_scan", "pandas",
                   "diffengine.datafiles", "diffengine.config", "diffengine.pairs", "diffengine.output"}
# Funciones de Joan que masiva.py REPRODUCE (pegamento sin pandas): si cambian, hay que revisar masiva.py.
# Huella: sha256 (12 primeros) de ast.dump de la función sin su docstring.
HUELLAS = {
    ("eligibility_scan", "iter_all_dataset_ids"): "331e1d55d979",
    ("eligibility_scan", "run_sampling"): "6ed13c6dcbd3",
    ("eligibility_scan", "write_results"): "3bb0ec72405d",
    ("version_extractor", "run_extraction"): "bd401d27e6cc",
}


def huella(ruta, nombre):
    import ast
    import hashlib
    arbol = ast.parse(Path(ruta).read_text(encoding="utf-8"))
    for n in arbol.body:
        if isinstance(n, ast.FunctionDef) and n.name == nombre:
            if n.body and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None),
                                                                        ast.Constant):
                n.body = n.body[1:]
            return hashlib.sha256(ast.dump(n, include_attributes=False).encode()).hexdigest()[:12]
    return None


def _permitido(nombre):
    top = nombre.split(".")[0]
    if nombre.startswith("diffengine"):
        return nombre in IMPORTS_LIGEROS
    return top in IMPORTS_LIGEROS or top in getattr(sys, "stdlib_module_names", ())


def _imports(nodos):
    """Módulos que importan unas sentencias (from diffengine import x -> diffengine.x)."""
    import ast
    out = []
    for nodo in nodos:
        for n in ast.walk(nodo):
            if isinstance(n, ast.Import):
                out += [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom) and n.module:
                out += ([f"{n.module}.{a.name}" for a in n.names] if n.module == "diffengine" else [n.module])
    return out


def grafo_ligero(src=None):
    """Funciones de Joan alcanzables desde las que usa la descarga masiva y, de ellas, las que usan un nombre
    sustituido (pd, pairs, classification_frame, status_frame). Solo el cuerpo (no las anotaciones, que se
    evalúan al definir la función y dan un marcador). Devuelve (alcanzables, problemas, imports dentro)."""
    import ast
    src = Path(src or rutas.SRC_JOAN)
    defs, de_es = {}, set()
    for alias, archivo in ARCHIVOS_LIGEROS.items():
        arbol = ast.parse((src / archivo).read_text(encoding="utf-8"))
        defs[alias] = {n.name: n for n in arbol.body if isinstance(n, ast.FunctionDef)}
        if alias == "ve":
            for n in arbol.body:
                if isinstance(n, ast.ImportFrom) and n.module == "eligibility_scan":
                    de_es |= {a.asname or a.name for a in n.names}
    vistos, pendientes, problemas, imports = set(), list(RAICES_LIGERAS), [], []
    while pendientes:
        mod, nombre = pendientes.pop()
        if (mod, nombre) in vistos or nombre not in defs[mod]:
            continue
        vistos.add((mod, nombre))
        fn = defs[mod][nombre]
        usados = set()
        for sentencia in fn.body:
            for n in ast.walk(sentencia):
                if isinstance(n, ast.Name):
                    usados.add(n.id)
                elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "es" \
                        and mod == "ve":
                    pendientes.append(("es", n.attr))
                    if n.attr in SUSTITUIDOS_NOMBRES:               # es.pd, es.pairs… desde version_extractor
                        usados.add(n.attr)
        imports += [(f"{ARCHIVOS_LIGEROS[mod]}:{nombre}", i) for i in _imports(fn.body)]
        malos = sorted(usados & SUSTITUIDOS_NOMBRES)
        if malos:
            problemas.append(f"{ARCHIVOS_LIGEROS[mod]}:{nombre} usa {', '.join(malos)}")
        for u in usados:
            if u in defs[mod]:
                pendientes.append((mod, u))
            if mod == "ve" and u in de_es:
                pendientes.append(("es", u))
    return sorted(vistos), problemas, imports


def comprobar_carga_ligera(inf):
    import ast
    import subprocess
    for alias, archivo in ARCHIVOS_LIGEROS.items():
        arbol = ast.parse((rutas.SRC_JOAN / archivo).read_text(encoding="utf-8"))
        nivel = [n for n in arbol.body if isinstance(n, (ast.Import, ast.ImportFrom))]
        malos = sorted({m for m in _imports(nivel) if not _permitido(m)})
        if malos:
            inf.cambia(f"imports de {archivo}", f"solo {', '.join(sorted(IMPORTS_LIGEROS))} y biblioteca estándar",
                       ", ".join(malos) + " (añadir un sustituto en joan_ligero.py o revisar la carga ligera)")
        else:
            inf.ok(f"imports de {archivo}", "biblioteca estándar, huggingface_hub y los sustituidos")
    alcanzables, problemas, imports = grafo_ligero()
    dentro = sorted({f"{d} importa {m}" for d, m in imports if not _permitido(m)
                     or m.split(".")[0] in ("pandas",) or m in ("diffengine.pairs", "diffengine.output")})
    if problemas or dentro:
        inf.cambia("Fases 0 y 1 sin pandas ni el motor", "ninguna función alcanzable usa pd/pairs/output",
                   "; ".join(problemas + dentro))
    else:
        inf.ok("Fases 0 y 1 sin pandas ni el motor", f"{len(alcanzables)} funciones alcanzables revisadas")
    for (mod, nombre), esperada in HUELLAS.items():
        h = huella(rutas.SRC_JOAN / f"{mod}.py", nombre)
        if h is None:
            inf.falta(f"{mod}.{nombre} (masiva.py lo reproduce)")
        elif h != esperada:
            inf.cambia(f"huella de {mod}.{nombre}", f"{esperada} (masiva.py reproduce esta función)",
                       f"{h}: revisa integracion/masiva.py y actualiza HUELLAS en comprobar_upstream.py")
        else:
            inf.ok(f"huella de {mod}.{nombre}", h)
    script = ("import sys; sys.path.insert(0, sys.argv[1])\n"
              "from integracion import bloqueador, joan_ligero\n"
              "bloqueador.instalar(permitidos=joan_ligero.PERMITIDOS)\n"
              "J = joan_ligero.cargar(ficticio=True)\n"
              "_, prohibidos = bloqueador.modulos_cargados(joan_ligero.PERMITIDOS)\n"
              "print('PROHIBIDOS', prohibidos); print('CARGA_OK')\n")
    env = {**os.environ, "HF_TOKEN": os.environ.get("HF_TOKEN") or "comprobar-upstream", "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([sys.executable, "-c", script, str(MLEVOL)], capture_output=True, text=True, env=env,
                       encoding="utf-8", errors="replace", timeout=300, cwd=str(rutas.RAIZ_REPO))
    if p.returncode == 0 and "CARGA_OK" in p.stdout and "PROHIBIDOS []" in p.stdout:
        inf.ok("carga ligera en un subproceso con el bloqueador", "sin numpy, pandas ni scipy")
    else:
        inf.cambia("carga ligera en un subproceso con el bloqueador", "código 0 y ningún módulo prohibido",
                   f"código {p.returncode}: {(p.stdout + p.stderr)[-600:]}")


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
    for nombre in ("run_pipeline", "eligibility_scan", "version_extractor", "errors", "diffengine.pairs",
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
    print("\nCarga ligera de la descarga masiva (integracion/joan_ligero.py, integracion/masiva.py):")
    comprobar_carga_ligera(inf)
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
