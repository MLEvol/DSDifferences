"""Carpetas del repositorio, salida por defecto y control de rutas largas en Windows.

Solo biblioteca estándar (se usa también en la descarga ligera).

En Windows sin LongPathsEnabled, Python no puede crear rutas de más de 260 caracteres, y la caché de Hugging
Face las alcanza enseguida (datasets--<owner>--<nombre>/snapshots/<sha de 40>/<ruta del archivo>). Por eso:
  - la salida por defecto no queda dentro del repositorio si las rutas largas no están activas (C:/mlv/<fecha>);
  - antes de bajar cada par se calcula la ruta más larga que va a crear y, si pasa de LIMITE, el par no se baja.
"""
import os
import sys
from datetime import datetime
from pathlib import Path

MLEVOL = Path(__file__).resolve().parents[1]          # mlevol/
RAIZ_REPO = MLEVOL.parent                             # el repositorio de Joan (fork)
SRC_JOAN = RAIZ_REPO / "src"
LIMITE = 240                                          # margen bajo los 260 de Windows (MAX_PATH)
BASE_CORTA_WINDOWS = Path("C:/mlv")
VARIABLE_SALIDA = "MLEVOL_SALIDA"

# Solo cuentan las rutas que se abren SIN el prefijo de rutas largas de Windows (\\?\): los archivos del agente
# (datos/ y meta/, que el agente abre por su ruta) y los de snapshots/ de la caché (try_to_load_from_cache,
# enlaces). Los archivos internos de huggingface_hub (.lock, .metadata, .incomplete, blobs/) no: huggingface_hub
# les pone ese prefijo cuando pasan de 255 caracteres (huggingface_hub/_local_folder.py y file_download.py).


def preparar_sys_path(joan=True):
    """mlevol/ (paquetes agente e integracion) y, si se pide, src/ de Joan."""
    for p in ([str(MLEVOL)] + ([str(SRC_JOAN)] if joan else [])):
        if p not in sys.path:
            sys.path.insert(0, p)


def rutas_largas_activas():
    """True si el sistema admite rutas de más de 260 caracteres (siempre fuera de Windows)."""
    if os.name != "nt":
        return True
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem") as k:
            return bool(winreg.QueryValueEx(k, "LongPathsEnabled")[0])
    except OSError:
        return False


def fecha_carpeta():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def salida_por_defecto(fecha=None, entorno=None, largas=None, windows=None):
    """La carpeta de una ejecución si no se da --salida:
      1. $MLEVOL_SALIDA/<fecha>;
      2. en Windows sin rutas largas, C:/mlv/<fecha>;
      3. si no, mlevol/resultados/<fecha>.
    Los argumentos con nombre solo sirven para las pruebas."""
    fecha = fecha or fecha_carpeta()
    entorno = os.environ if entorno is None else entorno
    if entorno.get(VARIABLE_SALIDA):
        return Path(entorno[VARIABLE_SALIDA]).expanduser() / fecha
    windows = (os.name == "nt") if windows is None else windows
    largas = rutas_largas_activas() if largas is None else largas
    if windows and not largas:
        return BASE_CORTA_WINDOWS / fecha
    return MLEVOL / "resultados" / fecha


def aviso_base(salida, largas=None):
    """Texto de aviso si la carpeta de salida ya es larga (deja poco sitio a la caché), o None."""
    largas = rutas_largas_activas() if largas is None else largas
    n = len(str(Path(salida).resolve()))
    if not largas and n > 60:
        return (f"AVISO: la carpeta de salida tiene {n} caracteres y las rutas largas de Windows no están activas "
                f"(LongPathsEnabled=0): los pares con rutas de archivo largas no se podrán bajar. Usa una --salida "
                f"corta (p. ej. C:/mlv/x) o define {VARIABLE_SALIDA}.")
    return None


def carpeta_hf(repo):
    """Nombre de la carpeta de un dataset en la caché de Hugging Face."""
    return "datasets--" + repo.replace("/", "--")


def rutas_de_un_par(hf_cache, cache_agente, par, repo, joan, agente):
    """Las rutas más largas que puede crear la descarga de un par.

    :param hf_cache: carpeta HF_HUB_CACHE compartida (la usa Joan: snapshots/<sha>/<ruta> y blobs/).
    :param cache_agente: config.CACHE del agente (<salida>/agente/cache): <par>/<lado>/datos|meta/<ruta>.
    :param joan: {sha: [archivos del dataset que bajaría Joan]}.
    :param agente: {lado: {"datos": [rutas], "meta": [rutas]}} que podría bajar el agente.
    :return: lista de (longitud, ruta de ejemplo), de la más larga a la más corta.
    """
    hf_cache, cache_agente = Path(hf_cache).resolve(), Path(cache_agente).resolve()
    base_ds = hf_cache / carpeta_hf(repo)
    out = [(len(str(base_ds)), str(base_ds))]
    for sha, rutas in joan.items():
        for ruta in rutas:
            snap = base_ds / "snapshots" / sha / Path(ruta)
            out.append((len(str(snap)), str(snap)))
    for lado, por_sub in agente.items():
        for sub, rutas in por_sub.items():
            local = cache_agente / par / lado / sub
            for ruta in rutas:
                out.append((len(str(local / Path(ruta))), str(local / Path(ruta))))
    out.sort(key=lambda x: -x[0])
    return out


def ruta_demasiado_larga(longitud, largas=None, limite=LIMITE):
    largas = rutas_largas_activas() if largas is None else largas
    return (not largas) and longitud > limite
