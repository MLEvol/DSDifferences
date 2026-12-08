"""
La herramienta de Joan dentro de mlevol: carga sus módulos de src/ y les aplica los cambios EN MEMORIA que necesita
la integración. Ningún archivo de Joan cambia.

Solo para el venv completo (importa pandas a través de los módulos de Joan).

Lo que se cambia en memoria, y por qué:
  - umbral de horas del criterio B y de las sesiones (MIN_SUBSTANTIVE_GAP_HOURS, 6 h en el código): el valor se
    copió como argumento por defecto de cluster_commit_times y has_time_dispersed_substantive_commits al importar,
    así que hay que cambiar sus __defaults__ (version_extractor importa cluster_commit_times por nombre);
  - eligibility_criterion se ejecuta con 6 h y con el umbral aplicado sobre los mismos commits, para anotar los
    dos resultados (sin llamadas nuevas al Hub);
  - classify_dataset se envuelve solo para saber qué dataset se está clasificando (acepta metadata= y lo que
    venga: develop añadió `metadata`);
  - pairs.list_repo_tree: con conexión se guarda cada árbol (descarga/joan_arboles/); sin conexión se lee de ahí;
  - pairs.hf_hub_download: se anotan los intentos de conexión sin conexión;
  - pairs.compare_datasets: los pares que la descarga dejó demasiados_archivos (más archivos que max_archivos_par
    de la descarga masiva, también los reclasificados con --aplicar-tope-a-intentados) quedan download_failed sin
    leer ningún archivo, como un par que nunca se bajó, aunque sus archivos estén en la caché de HF (el motivo real
    está en tiempos_descarga.csv y en el manifiesto);
  - es.DATA_DIR: las carpetas run_N/ van a <salida>/joan/ en lugar de data/.
Todo lo que se toca está en comprobar_upstream.py: si Joan lo cambia, ese script lo dice.
"""
import json
import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

from integracion import comun, rutas
from integracion.descarga import entradas_de_arbol

UMBRAL_CODIGO_JOAN = 6.0                    # MIN_SUBSTANTIVE_GAP_HOURS en eligibility_scan.py (develop)
TOKEN_FICTICIO = "sin-conexion"             # solo en memoria: importar eligibility_scan sin HF_TOKEN hace sys.exit


def cargar(sin_conexion=False):
    """Importa los módulos de Joan. Antes: preparar_entorno() (caché de HF) y cargar_env() (HF_TOKEN).

    Sin conexión, si no hay HF_TOKEN se pone uno ficticio en memoria (no se usa: no hay conexión)."""
    rutas.preparar_sys_path(joan=True)
    if sin_conexion and not os.environ.get("HF_TOKEN"):
        os.environ["HF_TOKEN"] = TOKEN_FICTICIO
    sys.dont_write_bytecode = True           # no dejar __pycache__ en src/ de Joan
    try:
        import run_pipeline as rp            # también carga .env de la raíz (load_dotenv, sin sobrescribir)
        import eligibility_scan as es
        import version_extractor as ve
        from diffengine import output, pairs
    finally:
        sys.dont_write_bytecode = False
    return SimpleNamespace(rp=rp, es=es, ve=ve, pairs=pairs, output=output)


class Registro:
    """Lo que anotan los parches: criterio de elegibilidad con 6 h y con el umbral, e intentos de conexión."""

    def __init__(self):
        self.local = threading.local()
        self.lock = threading.Lock()
        self.criterios = {}          # dataset_id -> {"criterio_codigo": ..., "criterio_umbral": ...}
        self.intentos = []           # (clave del par (repo, rev vieja, rev nueva) o None, texto)

    def anotar_intento(self, texto):
        with self.lock:
            self.intentos.append((getattr(self.local, "par", None), texto))

    def intentos_por_par(self):
        out = {}
        for clave, _ in self.intentos:
            out[clave] = out.get(clave, 0) + 1
        return out


def marcar_par(pairs, registro):
    """pairs.compare_revisions apunta qué par se está comparando (para atribuirle los intentos de conexión)."""
    orig = pairs.compare_revisions

    def comparar(repo_id, old_rev, new_rev, *a, **k):
        previo, registro.local.par = getattr(registro.local, "par", None), (repo_id, old_rev, new_rev)
        try:
            return orig(repo_id, old_rev, new_rev, *a, **k)
        finally:
            registro.local.par = previo

    pairs.compare_revisions = comparar


def aplicar_umbral(es, horas, registro):
    """Umbral de horas del criterio B y de las sesiones de la Fase 1b, en memoria. Devuelve el umbral que había."""
    actual = es.MIN_SUBSTANTIVE_GAP_HOURS
    defectos = (es.cluster_commit_times.__defaults__, es.has_time_dispersed_substantive_commits.__defaults__)
    if any(d != (actual,) for d in defectos):
        raise RuntimeError(f"El código de Joan cambió: los valores por defecto de cluster_commit_times y "
                           f"has_time_dispersed_substantive_commits ({defectos}) no son MIN_SUBSTANTIVE_GAP_HOURS "
                           f"({actual}). Revisa integracion/joan.py (python mlevol/comprobar_upstream.py).")
    if actual != UMBRAL_CODIGO_JOAN:
        print(f"AVISO: en el código de Joan MIN_SUBSTANTIVE_GAP_HOURS ahora es {actual:g} h (antes 6 h).")
    local = registro.local
    es.cluster_commit_times.__defaults__ = (horas,)
    orig_disperso = es.has_time_dispersed_substantive_commits
    orig_disperso.__defaults__ = (horas,)

    def disperso(commit_times, min_gap_hours=None):
        h = getattr(local, "umbral", None) or (min_gap_hours if min_gap_hours is not None else horas)
        return orig_disperso(commit_times, min_gap_hours=h)

    es.has_time_dispersed_substantive_commits = disperso
    es.MIN_SUBSTANTIVE_GAP_HOURS = horas
    if horas != actual:
        es.ELIGIBILITY_REASONS["B"] = (f"Criteri B: commits amb dades tabulars en >=2 sessions (separades "
                                       f">{horas:g}h; parche en memoria, en el codi {actual:g}h)")

    orig_criterio = es.eligibility_criterion

    def criterio(n_tags, n_branches, tabular_commits, tags_only=False):
        r = {}
        for h in (actual, horas):
            local.umbral = h
            try:
                r[h] = orig_criterio(n_tags, n_branches, tabular_commits, tags_only)
            finally:
                local.umbral = None
        ds = getattr(local, "dataset_id", None)
        if ds is not None:
            with registro.lock:
                registro.criterios[ds] = {"criterio_codigo": r[actual] or "", "criterio_umbral": r[horas] or ""}
        return r[horas]

    es.eligibility_criterion = criterio
    orig_clasificar = es.classify_dataset

    def clasificar(dataset_id, *args, **kwargs):          # develop: (dataset_id, tags_only=False, metadata=None)
        previo, local.dataset_id = getattr(local, "dataset_id", None), dataset_id
        try:
            return orig_clasificar(dataset_id, *args, **kwargs)
        finally:
            local.dataset_id = previo

    es.classify_dataset = clasificar
    return actual


def usar_carpeta_datos(es, carpeta):
    """Las carpetas run_N/ de Joan van a `carpeta` (en lugar de data/ del repositorio)."""
    Path(carpeta).mkdir(parents=True, exist_ok=True)
    es.DATA_DIR = str(carpeta)


def grabar_arboles(pairs, carpeta):
    """Con conexión: pairs.list_repo_tree guarda cada árbol que lista (el mismo formato que la descarga)."""
    orig = pairs.list_repo_tree

    def listar(repo_id, *a, revision=None, **k):
        entradas = list(orig(repo_id, *a, revision=revision, **k))
        destino = Path(carpeta) / comun.nombre_repo(repo_id) / f"{revision}.json"
        if not destino.exists():
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(json.dumps(entradas_de_arbol(entradas), ensure_ascii=False), encoding="utf-8")
        return entradas

    pairs.list_repo_tree = listar


def leer_arboles(pairs, carpeta, registro):
    """Sin conexión: pairs.list_repo_tree devuelve el árbol guardado; si falta, cuenta como intento de conexión."""
    def arbol_guardado(repo_id, *a, revision=None, **k):
        ruta = Path(carpeta) / comun.nombre_repo(repo_id) / f"{revision}.json"
        if not ruta.exists():
            texto = f"Joan: falta el árbol de {repo_id}@{str(revision)[:7]} (haría list_repo_tree)"
            registro.anotar_intento(texto)
            raise FileNotFoundError(texto)
        return [SimpleNamespace(path=e["path"], size=e["size"], blob_id=e.get("blob_id"),
                                lfs=SimpleNamespace(sha256=e["lfs_sha256"]) if e.get("lfs_sha256") else None)
                for e in json.loads(ruta.read_text(encoding="utf-8"))]

    pairs.list_repo_tree = arbol_guardado


def pares_demasiados(salida):
    """(repo, sha A, sha B) de los pares que el manifiesto de la descarga marca demasiados_archivos."""
    from integracion import descarga, manifiesto
    return {(e.get("repo"), e.get("version_a") or e.get("sha_A"), e.get("version_b") or e.get("sha_B"))
            for e in manifiesto.cargar(salida).get("pares", {}).values()
            if e.get("estado_descarga") == descarga.DEMASIADOS}


def no_comparar_demasiados(pairs, excluidos, registro=print):
    """pairs.compare_datasets da download_failed, sin leer nada, en los pares de `excluidos` que Joan iba a comparar
    (status pending): la misma salida que un par demasiados_archivos que nunca se bajó. Los demás, igual que siempre.
    compare_revisions la llama por el nombre del módulo, así que basta con sustituirla aquí."""
    excluidos = set(excluidos)
    ya = getattr(pairs.compare_datasets, "_demasiados_mlevol", None)
    if ya is not None:                                  # ya sustituida (otra salida en el mismo proceso)
        ya.clear()
        ya.update(excluidos)
    if not excluidos:
        return
    if ya is not None:
        registro(f"Joan: {len(excluidos)} par(es) demasiados_archivos quedan download_failed sin leer archivos.")
        return
    orig = pairs.compare_datasets

    def comparar(repo_id, comparison, old, new, *a, **k):
        if comparison.status == "pending" and (repo_id, old.revision, new.revision) in comparar._demasiados_mlevol:
            comparison.status = "download_failed"
            return comparison
        return orig(repo_id, comparison, old, new, *a, **k)
    comparar._demasiados_mlevol = excluidos
    pairs.compare_datasets = comparar
    registro(f"Joan: {len(excluidos)} par(es) demasiados_archivos quedan download_failed sin leer archivos "
             f"(el motivo, en tiempos_descarga.csv y en el manifiesto).")


def vigilar_descargas(pairs, registro):
    """Sin conexión: un hf_hub_download que no encuentra el archivo en la caché se anota como intento."""
    from huggingface_hub.errors import LocalEntryNotFoundError, OfflineModeIsEnabled
    orig = pairs.hf_hub_download

    def bajar(*a, **k):
        try:
            return orig(*a, **k)
        except (LocalEntryNotFoundError, OfflineModeIsEnabled) as e:
            registro.anotar_intento(f"Joan: {type(e).__name__}: {k.get('filename')}@{str(k.get('revision'))[:7]}")
            raise

    pairs.hf_hub_download = bajar


def pares_de_joan(es, versions_csv):
    """Los pares que comparará la Fase 2 de Joan, con SU función version_pairs y en su orden (groupby por
    dataset_id sin ordenar, como run_classification). Devuelve las filas de pares.csv del agente."""
    import pandas as pd
    try:
        versiones = pd.read_csv(versions_csv, dtype={"commit_sha": str})
    except pd.errors.EmptyDataError:
        return []
    triples = []
    for ds, grupo in versiones.groupby("dataset_id", sort=False):
        por_sha = {}
        for r in grupo.to_dict("records"):
            por_sha.setdefault(r["commit_sha"], {k: ("" if pd.isna(v) else v) for k, v in r.items()})
        for viejo, nuevo in es.version_pairs(grupo):
            triples.append((ds, por_sha[viejo], por_sha[nuevo]))
    return comun.pares_desde_versiones(triples)
