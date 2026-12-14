"""Ayudas de las pruebas de integración (tests/test_integracion_*.py).

- Las carpetas temporales tienen ruta corta (tempfile.mkdtemp en %TEMP%): en Windows sin LongPathsEnabled la caché
  de Hugging Face pasa enseguida de 260 caracteres dentro de las carpetas de pytest.
- Lo que parchea módulos de Joan en memoria (horas, árboles…) se ejecuta en un SUBPROCESO: así no cambia nada en los
  módulos que comparten las pruebas de Joan si se ejecutan en la misma sesión de pytest.
- Las pruebas con red solo corren con RUN_NETWORK_TESTS=1 y HF_TOKEN (la misma convención que las de Joan).
"""
import csv
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent
MLEVOL = TESTS.parent
RAIZ = MLEVOL.parent
FIXTURES = TESTS / "fixtures"
ZIP_PRUEBA_SEP = FIXTURES / "prueba_sep.zip"
VERSIONS_PRUEBA_SEP = FIXTURES / "prueba_sep_versions.csv"
PYTHON = sys.executable

for p in (str(MLEVOL), str(TESTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

# Lo que dio la medición prueba_sep (Joan en be3645e y el agente sin modelo); el informe sin conexión tiene que dar esto.
ESPERADO_PRUEBA_SEP = {      # (4-dic) taxonomía v0.1; sin modelo, el texto libre es "C000/C100" (cuenta, sin decidir)
    "J0001": {"estado_joan": "ok", "codigos_joan": "C221;C322;C421;C422;C530", "codigos_agente": "C000;C000/C100"},
    "J0002": {"estado_joan": "ok", "codigos_joan": "", "codigos_agente": "C000;C000/C100;C100"},
    "J0003": {"estado_joan": "ok", "codigos_joan": "", "codigos_agente": "C000;C000/C100;C100;C610;C710"},
    # J0004: su único texto libre es dataset_infos.json, que no cuenta (P2, decisión del 4-dic sobre P13)
    # (8-dic) su único C000 eran los commits, que ya no cuentan (son datos del par)
    "J0004": {"estado_joan": "absent_new", "codigos_joan": "", "codigos_agente": "C621"},
}


def carpeta_corta(prefijo="mlv_"):
    return Path(tempfile.mkdtemp(prefix=prefijo))


def borrar(carpeta):
    shutil.rmtree(carpeta, ignore_errors=True)


def extraer_prueba_sep(destino):
    with zipfile.ZipFile(ZIP_PRUEBA_SEP) as z:
        z.extractall(destino)
    return Path(destino)


def entorno(sin_token=False, **extra):
    env = dict(os.environ)
    env.pop("HF_HUB_OFFLINE", None)
    env.pop("HF_HUB_CACHE", None)
    env.pop("HF_HOME", None)
    if sin_token:
        env.pop("HF_TOKEN", None)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.update(extra)
    return env


def mlevol(*args, env=None, timeout=1800):
    """`python -m mlevol …` desde la raíz del repositorio. Devuelve el CompletedProcess."""
    return subprocess.run([PYTHON, "-m", "mlevol", *map(str, args)], cwd=RAIZ, env=env or entorno(),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def python(*args, env=None, timeout=600):
    return subprocess.run([PYTHON, *map(str, args)], cwd=RAIZ, env=env or entorno(), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def leer_csv(ruta):
    with open(ruta, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def con_red():
    return bool(os.environ.get("RUN_NETWORK_TESTS")) and bool(os.environ.get("HF_TOKEN"))


def salida_de(proc):
    return f"--- código {proc.returncode}\n--- stdout:\n{proc.stdout[-6000:]}\n--- stderr:\n{proc.stderr[-6000:]}"
