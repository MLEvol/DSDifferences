"""
Lo que comparten medir_joan.py, medir_agente.py y estimar_total.py.

Solo usa la biblioteca estándar (y las copias ligeras de mlevol/integracion/reglas_joan.py): se importa en el
venv completo de mlevol_fork y en el venv ligero de la descarga (servidor de descarga).
"""
import csv
import math
import os
import platform
import re
import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent                                   # mlevol/ (carpeta del agente dentro del fork)
MEDICION = AQUI / "resultados" / "medicion"          # una subcarpeta por medición (etiqueta)

UMBRAL_CODIGO_JOAN = 6.0                             # MIN_SUBSTANTIVE_GAP_HOURS en eligibility_scan.py


def texto_umbral(horas, base=UMBRAL_CODIGO_JOAN):
    """Frase que tiene que quedar escrita en fases_joan.json y en estimacion_total.md. `base`: el valor de
    MIN_SUBSTANTIVE_GAP_HOURS en el código de Joan (6 h; otro solo con --aceptar-umbral-base-distinto)."""
    if horas == base:
        return (f"umbral aplicado: {base:g} h, el del código de Joan, sin parche (MIN_SUBSTANTIVE_GAP_HOURS, sin "
                "argumento)")
    return (f"umbral aplicado: {horas:g} h mediante parche en memoria; en el código de Joan es {base:g} h fijo "
            "(MIN_SUBSTANTIVE_GAP_HOURS, sin argumento)")


def columna_criterio_base(base=UMBRAL_CODIGO_JOAN):
    """Columna de tiempos_joan.csv con el criterio calculado con el umbral del código de Joan: criterio_6h (o
    criterio_<base>h si Joan cambia el valor y se acepta con --aceptar-umbral-base-distinto)."""
    return f"criterio_{float(base):g}h"


def raiz_mediciones(raiz=None):
    """La carpeta que contiene las mediciones: --raiz-mediciones o, si no se da, servidor/resultados/medicion."""
    return Path(raiz).expanduser().resolve() if raiz else MEDICION


def carpeta_medicion(x, raiz=None):
    """Una etiqueta (srv_a), dentro de la raíz de las mediciones, o una ruta a la carpeta de una medición."""
    p = Path(x)
    if p.is_dir():
        return p.resolve()
    return raiz_mediciones(raiz) / x


def maquina():
    """En qué máquina se mide: nombre, CPU, núcleos, sistema y Python."""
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


def texto_maquina(m):
    return f"{m.get('nombre', '?')} ({m.get('cpu', '?')}, {m.get('nucleos', '?')} núcleos)" if m else "?"


def nombre_repo(repo):
    """Nombre de carpeta para un repositorio (owner/name -> owner__name)."""
    return repo.replace("/", "__")


# --------------------------------------------------------------------------------
# Reglas de Joan en versión ligera (sin pandas ni módulos de Joan, para el servidor de descarga): están UNA sola vez, en
# mlevol/integracion/reglas_joan.py, y las pruebas comprueban que dan lo mismo que las de Joan.
# --------------------------------------------------------------------------------
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
from integracion.reglas_joan import FORMATOS_JOAN, dataset_files, pares_de_versiones  # noqa: E402,F401


def datafiles_joan(paths, formatos=FORMATOS_JOAN):
    """Lo mismo que diffengine.datafiles.dataset_files de Joan (ver integracion/reglas_joan.py)."""
    return dataset_files(paths, formatos)


def leer_csv(ruta):
    with open(ruta, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def escribir_csv(ruta, filas, campos):
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)


def horas_entre(fecha_a, fecha_b):
    """Horas de la versión A a la B (commit_date ISO 8601), o None si falta alguna fecha."""
    try:
        a = datetime.fromisoformat(str(fecha_a).replace("Z", "+00:00"))
        b = datetime.fromisoformat(str(fecha_b).replace("Z", "+00:00"))
    except ValueError:
        return None
    return round((b - a).total_seconds() / 3600, 2)


class Tee:
    """Escribe a la vez en pantalla y en el registro de la medición."""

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
    log = open(ruta, "a", encoding="utf-8")
    log.write(f"\n\n######## {datetime.now():%Y-%m-%d %H:%M} · {' '.join(sys.argv)}\n")
    sys.stdout, sys.stderr = Tee(sys.stdout, log), Tee(sys.stderr, log)
    return log
