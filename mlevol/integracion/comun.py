"""Utilidades comunes de la integración. Solo biblioteca estándar (también en la descarga ligera)."""
import csv
import os
import platform
import shutil
import sys
from datetime import datetime
from pathlib import Path

CAMPOS_PARES = ["par", "repo", "version_a", "version_b", "etiqueta_a", "etiqueta_b", "origen", "horas_entre",
                "estado_joan", "size_bytes_joan", "n_codes_joan"]


def leer_csv(ruta):
    with open(ruta, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def escribir_csv(ruta, filas, campos):
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)


def nombre_repo(repo):
    """Nombre de carpeta para un repositorio (owner/name -> owner__name), como el kit servidor/."""
    return repo.replace("/", "__")


def horas_entre(fecha_a, fecha_b):
    """Horas de la versión A a la B (commit_date ISO 8601), o None si falta alguna fecha."""
    try:
        a = datetime.fromisoformat(str(fecha_a).replace("Z", "+00:00"))
        b = datetime.fromisoformat(str(fecha_b).replace("Z", "+00:00"))
    except ValueError:
        return None
    return round((b - a).total_seconds() / 3600, 2)


def pares_desde_versiones(triples):
    """Filas de pares.csv (formato del agente, J0001…) a partir de (dataset_id, fila vieja, fila nueva)."""
    return [{"par": f"J{i:04d}", "repo": ds, "version_a": a["commit_sha"], "version_b": b["commit_sha"],
             "etiqueta_a": a.get("version_label", ""), "etiqueta_b": b.get("version_label", ""),
             "origen": b.get("version_source", ""), "horas_entre": horas_entre(a.get("commit_date"), b.get("commit_date")),
             "estado_joan": "sin_estado", "size_bytes_joan": "", "n_codes_joan": ""}
            for i, (ds, a, b) in enumerate(triples, 1)]


def versiones_desde_pares(pares):
    """Un versions.csv mínimo (dataset_id, version_order, commit_sha, version_label) a partir de pares.csv,
    para la Fase 2 de Joan. Solo si los pares de cada dataset forman una cadena (A->B, B->C…): si no, Joan
    compararía otros pares. Devuelve (filas, error o None)."""
    por_ds = {}
    for q in pares:
        por_ds.setdefault(q["repo"], []).append(q)
    filas = []
    for ds, qs in por_ds.items():
        cadena = [qs[0]["version_a"], qs[0]["version_b"]]
        etiquetas = [qs[0].get("etiqueta_a", ""), qs[0].get("etiqueta_b", "")]
        for q in qs[1:]:
            if q["version_a"] != cadena[-1]:
                return [], (f"los pares de {ds} no forman una cadena ({q['par']} empieza en {q['version_a'][:7]}, "
                            f"no en {cadena[-1][:7]}): pasa el versions.csv original con --versiones")
            cadena.append(q["version_b"])
            etiquetas.append(q.get("etiqueta_b", ""))
        filas += [{"dataset_id": ds, "version_order": i, "commit_sha": sha, "version_label": et}
                  for i, (sha, et) in enumerate(zip(cadena, etiquetas), 1)]
    return filas, None


def libre_gb(carpeta):
    carpeta = Path(carpeta)
    while not carpeta.exists() and carpeta != carpeta.parent:
        carpeta = carpeta.parent
    return shutil.disk_usage(carpeta).free / 1024 ** 3


def tamano(carpeta):
    """(bytes, archivos) de una carpeta, sin seguir enlaces simbólicos y contando una vez cada enlace duro."""
    vistos, total, n = set(), 0, 0
    carpeta = Path(carpeta)
    if not carpeta.exists():
        return 0, 0
    for raiz, _, archivos in os.walk(carpeta):
        for a in archivos:
            try:
                st = os.lstat(os.path.join(raiz, a))
            except OSError:
                continue
            clave = (st.st_dev, st.st_ino)
            if st.st_ino and clave in vistos:
                continue
            vistos.add(clave)
            total += st.st_size
            n += 1
    return total, n


def maquina():
    """En qué máquina se ejecuta: nombre, CPU, núcleos, sistema y Python."""
    cpu = platform.processor() or platform.machine()
    try:
        for linea in Path("/proc/cpuinfo").read_text(errors="replace").splitlines():
            if linea.lower().startswith("model name"):
                cpu = linea.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return {"nombre": platform.node(), "cpu": cpu, "nucleos": os.cpu_count(), "sistema": platform.platform(),
            "python": sys.version.split()[0]}


class Tee:
    """Escribe a la vez en pantalla y en un registro."""

    def __init__(self, *flujos):
        self.flujos = flujos

    def write(self, x):
        for f in self.flujos:
            f.write(x)

    def flush(self):
        for f in self.flujos:
            f.flush()

    def __getattr__(self, nombre):
        return getattr(self.flujos[0], nombre)


def registrar_salida(ruta):
    """Copia stdout y stderr en `ruta` (en modo añadir). Hay que llamarla antes de crear los loggers."""
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    log = open(ruta, "a", encoding="utf-8")
    log.write(f"\n\n######## {datetime.now():%Y-%m-%d %H:%M} · {' '.join(sys.argv)}\n")
    sys.stdout, sys.stderr = Tee(sys.stdout, log), Tee(sys.stderr, log)
    return log


def preparar_entorno(salida, hf_cache=None, sin_conexion=False, bajo_consumo=False):
    """Variables de entorno de Hugging Face. Hay que llamarla ANTES de importar huggingface_hub: la caché y el
    modo sin conexión se leen al importarlo. Devuelve la carpeta de la caché compartida (Joan y agente)."""
    cache = Path(hf_cache).resolve() if hf_cache else Path(salida).resolve() / "descarga" / "joan_hf_cache"
    if "huggingface_hub" in sys.modules:
        from huggingface_hub import constants
        if Path(constants.HF_HUB_CACHE).resolve() != cache or (
                sin_conexion and not constants.HF_HUB_OFFLINE):
            raise RuntimeError("huggingface_hub ya estaba importado con otra caché o con conexión: "
                               "preparar_entorno() tiene que ir antes de importarlo.")
    os.environ["HF_HUB_CACHE"] = str(cache)
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")   # solo el aviso (Windows sin enlaces)
    if sin_conexion:
        os.environ["HF_HUB_OFFLINE"] = "1"
    if bajo_consumo:      # gessi2 es compartido: concurrencia baja de hf_xet (nombres de hf_xet 1.8)
        for k, v in XET_BAJO.items():
            os.environ.setdefault(k, v)
    return cache


XET_BAJO = {"HF_XET_FIXED_DOWNLOAD_CONCURRENCY": "2", "HF_XET_CLIENT_AC_MAX_DOWNLOAD_CONCURRENCY": "2",
            "HF_XET_DATA_MAX_CONCURRENT_FILE_DOWNLOADS": "1", "HF_XET_HIGH_PERFORMANCE": "0"}
