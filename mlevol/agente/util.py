"""Utilidades generales: .env, pares, lectura de texto, rutas de archivos y respaldo de citas."""

import csv
import json
import logging
import os
import re
import time
from pathlib import Path

from agente import config
from agente.config import BASE, EXT_AJENOS, EXT_CODIGO, NOMBRES_AJENOS

log = logging.getLogger("agente_c100")


# ================================================================================
# utilidades
# ================================================================================
def cargar_env():
    """Lee .env de esta carpeta (si existe) sin sobrescribir variables ya definidas."""
    for ruta in (BASE / ".env", Path.cwd() / ".env"):
        if ruta.exists():
            for linea in ruta.read_text(encoding="utf-8", errors="ignore").splitlines():
                linea = linea.strip()
                if not linea or linea.startswith("#") or "=" not in linea:
                    continue
                k, v = linea.split("=", 1)
                k = k.strip().removeprefix("export ").strip()
                v = v.strip().strip('"').strip("'")
                os.environ.setdefault(k, v)


def leer_pares():
    """Lee config.PARES_CSV: {par: fila}."""
    with open(config.PARES_CSV, newline="", encoding="utf-8") as f:
        return {r["par"]: r for r in csv.DictReader(f)}


def leer_texto(ruta, limite=None):
    """Lee un archivo de texto, recortado a `limite` caracteres si se da."""
    t = Path(ruta).read_text(encoding="utf-8", errors="replace")
    if limite and len(t) > limite:
        t = t[:limite] + f"\n[... truncado: {len(t) - limite} caracteres más ...]"
    return t


def extension(ruta):
    """Extensión en minúsculas (.csv.gz si está comprimido; '(sin extensión)' si no tiene)."""
    nombre = ruta.rsplit("/", 1)[-1].lower()
    if nombre.endswith((".gz", ".bz2", ".zst", ".xz", ".zip")) and nombre.count(".") >= 2:
        partes = nombre.split(".")
        return "." + ".".join(partes[-2:])
    return ("." + nombre.rsplit(".", 1)[-1]) if "." in nombre else "(sin extensión)"


def carpeta(ruta):
    """Carpeta de una ruta ('' si está en la raíz)."""
    return ruta.rsplit("/", 1)[0] if "/" in ruta else ""


def raiz_nombre(ruta):
    """Nombre sin extensión ni sufijo de fragmento (train-00000-of-00003 -> train)."""
    nombre = ruta.rsplit("/", 1)[-1].lower()
    raiz = nombre.split(".")[0]
    return re.sub(r"[-_]\d{5}[-_]of[-_]\d{5}$", "", raiz)


def es_oculto(ruta):
    """¿Alguna parte de la ruta empieza por '.' (.gitattributes, .github/…)?"""
    return any(p.startswith(".") for p in ruta.split("/"))


def es_ajeno(ruta):
    """¿Archivo de un modelo (tokenizador, pesos), no del dataset?"""
    nombre = ruta.rsplit("/", 1)[-1].lower()
    return nombre in NOMBRES_AJENOS or extension(ruta) in EXT_AJENOS


def es_codigo(ruta):
    """¿Script (.py, .ipynb, .sh…), que no es ni datos ni metadatos?"""
    return extension(ruta) in EXT_CODIGO


def _conj(x):
    """Valor de la cabecera como conjunto de textos: el orden de una lista no es un cambio."""
    if x is None or x == "" or x == []:
        return set()
    if isinstance(x, (list, tuple, set)):
        return {json.dumps(v, sort_keys=True, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v).strip()
                for v in x}
    if isinstance(x, dict):
        return {json.dumps(x, sort_keys=True, ensure_ascii=False)}
    return {str(x).strip()}


def _txt(conjunto, n=8):
    v = sorted(conjunto)
    return (", ".join(v[:n]) + (f" … (+{len(v) - n})" if len(v) > n else "")) if v else "—"


def _mb(n):
    return f"{n / 1e9:.2f} GB" if n >= 1e9 else f"{n / 1e6:.1f} MB" if n >= 1e5 else f"{n / 1e3:.1f} KB"


def _palabras(texto):
    return [w for w in re.findall(r"\w+", str(texto).lower()) if len(w) >= 4]


def tiene_respaldo(evidencia, texto_cambiado):
    """¿La cita del modelo aparece en lo que cambió? Se compara por palabras (no letra a letra)
    porque el modelo a veces quita el Markdown o corta la cita con '...'."""
    if not evidencia or not texto_cambiado:
        return False
    norm = lambda t: re.sub(r"[\s*`_#>|\[\]()]+", " ", str(t).lower()).strip()
    cambiado_n = norm(texto_cambiado)
    for trozo in re.split(r"\.\.\.|…| vs ", str(evidencia)):
        t = norm(trozo)
        # cita de al menos 20 caracteres, o corta pero con números (versiones, tamaños, fechas)
        if (len(t) >= 20 or (len(t) >= 8 and re.search(r"\d", t))) and t[:60] in cambiado_n:
            return True
    palabras = _palabras(evidencia)
    if len(palabras) < 3:          # citas muy cortas ("split: train") no prueban nada
        return False
    vocab = set(_palabras(texto_cambiado))
    return sum(w in vocab for w in palabras) / len(palabras) >= 0.8


def aviso_final(texto):
    """Escribe el mensaje en pantalla y en resultados/ultima_ejecucion.txt (así queda
    constancia aunque la salida se haya redirigido a un archivo)."""
    log.info(texto)
    try:
        config.RESULTADOS.mkdir(parents=True, exist_ok=True)
        (config.RESULTADOS / "ultima_ejecucion.txt").write_text(
            time.strftime("%Y-%m-%d %H:%M") + "\n" + texto + "\n", encoding="utf-8")
    except Exception:
        pass
