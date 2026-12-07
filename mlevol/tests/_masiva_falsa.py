"""Ayudas de las pruebas de la descarga masiva (test_masiva_*.py): una "Joan" falsa (Fases 0 y 1 deterministas, sin
red), un descargador falso (crea archivos como la descarga real: caché del agente y caché de HF) y una población."""
import hashlib
import os
import threading
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import _integracion  # noqa: F401  (sys.path: mlevol/ y tests/)
from integracion import comun, masiva, rutas


def elegible(ds):
    return int(hashlib.md5(ds.encode()).hexdigest(), 16) % 4 == 0


def ids_falsos(n):
    return [f"org{i % 7}/ds{i:05d}" for i in range(n)]


def poblacion(raiz, n=250, semilla=42, fecha="2026-12-07"):
    filas = [(ds, "2025-01-01T00:00:00+00:00", "mit", i) for i, ds in enumerate(ids_falsos(n))]
    return masiva.escribir_poblacion(raiz, filas, semilla, fecha, {"prueba": False})


@dataclass
class FilaVersion:
    dataset_id: str
    version_label: str
    version_order: int | None
    version_source: str
    commit_sha: str
    commit_date: str | None
    authors: str
    approx_size_bytes: int | None
    session_commit_count: int
    status: str


class EsFalso:
    INTERNAL_FIELDS = ("tabular_commits",)
    HF_TOKEN = "falso"

    def __init__(self, cortar_en=None, al_llegar=None, errores=()):
        self.FAILURES_LOG_PATH = ""
        self.llamadas = Counter()
        self.lock = threading.Lock()
        self.cortar_en, self.al_llegar, self.errores = cortar_en, al_llegar or {}, set(errores)

    def classify_dataset_safe(self, args):
        idx, ds, tags_only, meta = args
        with self.lock:
            self.llamadas[ds] += 1
        if ds == self.cortar_en:
            self.cortar_en = None
            raise KeyboardInterrupt
        if ds in self.al_llegar:
            self.al_llegar.pop(ds)()
        if ds in self.errores and self.llamadas[ds] == 1:          # error de límite la primera vez
            return {"dataset_id": ds, "num_tags": 0, "num_branches": 0, "num_tabular_commits": 0, "eligible": False,
                    "eligibility_reason": "", "status": "error", "error_category": "rate_limited",
                    "error": "429", "tabular_commits": [], "json_documents": "", **meta}
        e = elegible(ds)
        return {"dataset_id": ds, "num_tags": 3 if e else 0, "num_branches": 1, "num_tabular_commits": 2 if e else 0,
                "eligible": e, "eligibility_reason": "Criteri A: falso" if e else "no elegible: falso",
                "status": "classified", "error_category": "", "error": "", "tabular_commits": ["c1", "c2"] if e else [],
                "num_data_files": 2 if e else None, "tabular_file_share": 0.5 if e else None, "json_documents": "",
                **meta}

    @staticmethod
    def split_documents(texto):
        return frozenset()


class VeFalso:
    RETRY_CONFIG = {"max_retries": 1}
    VersionRow = FilaVersion

    def __init__(self, al_llegar=None):
        self.al_llegar, self.llamadas = al_llegar or {}, Counter()

    def extract_versions_for_dataset(self, ds, motivo, token, retry, size, commits, documentos):
        assert commits == ["c1", "c2"]
        self.llamadas[ds] += 1
        if ds in self.al_llegar:
            self.al_llegar.pop(ds)()
        return [FilaVersion(ds, f"v{i}", i, "tag", hashlib.sha1(f"{ds}{i}".encode()).hexdigest(),
                            f"2025-0{i}-01T00:00:00+00:00", "a", 10, 1, "ok") for i in (1, 2, 3)]


class ErrorsFalso:
    RETRIED_CATEGORIES = ()

    @staticmethod
    def classify_error(exc):
        return SimpleNamespace(value="unknown")

    @staticmethod
    def append_failure_row(path, **k):
        comun.escribir_csv(path, [k], list(k))


def joan_falsa(al_versionar=None, **k):
    return SimpleNamespace(es=EsFalso(**k), ve=VeFalso(al_versionar), errors=ErrorsFalso(),
                           registro=SimpleNamespace(lock=threading.Lock(), criterios={}), limitador=None)


class DescargadorFalso:
    """Lo que usa descarga.ejecutar_descarga de un Descargador; descargar_par crea archivos como la descarga real."""

    def __init__(self, bloque, raiz, llamadas, estado="completa"):
        self.salida = Path(bloque)
        self.base = self.salida / "descarga"
        self.base.mkdir(parents=True, exist_ok=True)
        self.formatos, self.max_mb, self.incluir_grandes, self.min_libre_gb = ("csv",), 500.0, False, 0.0
        self.cache_hf, self.largas, self.raiz, self.llamadas, self.estado = Path(raiz) / "hf_cache", True, raiz, \
            llamadas, estado

    def descargar_par(self, q, entrada):
        self.llamadas[q["par"]] += 1
        par, repo = q["par"], q["repo"]
        inv = self.salida / "agente" / "cache" / par / "A"
        inv.mkdir(parents=True, exist_ok=True)
        (inv / "inventario.json").write_text("{}", encoding="utf-8")
        repo_hf = self.cache_hf / rutas.carpeta_hf(repo)
        blob = repo_hf / "blobs" / "b1"
        blob.parent.mkdir(parents=True, exist_ok=True)
        blob.write_text("a,b\n1,2\n", encoding="utf-8")
        snap = repo_hf / "snapshots" / q["version_a"] / "datos.csv"
        snap.parent.mkdir(parents=True, exist_ok=True)
        if not snap.exists() and not snap.is_symlink():
            try:
                os.symlink(os.path.join("..", "..", "blobs", "b1"), snap)
            except OSError:
                snap.write_text("a,b\n1,2\n", encoding="utf-8")
        arbol = self.base / "joan_arboles" / comun.nombre_repo(repo) / f"{q['version_a']}.json"
        arbol.parent.mkdir(parents=True, exist_ok=True)
        arbol.write_text("[]", encoding="utf-8")
        entrada.update(par=par, repo=repo, version_a=q["version_a"], version_b=q["version_b"], agente={"aplica": False},
                       estado_joan="descargado", estado_descarga=self.estado)
        return {"par": par, "repo": repo, "version_a": q["version_a"], "version_b": q["version_b"],
                "estado_joan": "descargado", "estado_agente": "ok", "estado_descarga": self.estado, "bytes_joan": 10,
                "bytes_agente": 5, "seg_joan": 0.1, "seg_agente": 0.1, "error": ""}


def creador(raiz, llamadas, estado="completa"):
    return lambda bloque, registro: DescargadorFalso(bloque, raiz, llamadas, estado)


def opciones(**k):
    base = dict(tamano_bloque=100, horas=24.0, max_dataset_mb=500.0, formatos=["csv"], incluir_grandes=False, hilos=2,
                pausa_seg=0.0, max_peticiones_min=0, espera_reintento_seg=0.0, min_libre_gb=0.0, nice=None,
                hasta=None, max_bloques=None, max_pares=None)
    base.update(k)
    return SimpleNamespace(**base)


def informe_total(raiz):
    """dataset_id de todos los eligibility_report.csv de los bloques, en orden de bloque."""
    filas = []
    for b in sorted((Path(raiz) / "bloques").glob("*")):
        filas += [r["dataset_id"] for r in comun.leer_csv(b / "eligibility_report.csv")] \
            if (b / "eligibility_report.csv").exists() else []
    return filas


def orden(raiz, info):
    return [f["dataset_id"] for f in masiva.filas_orden(raiz, info, 1, info["n"])]


def nada(*a, **k):
    pass
