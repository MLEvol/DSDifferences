"""Lectura de metadatos: cabecera YAML del README, separador de los CSV/TSV y textos."""

import csv
import re

from agente.hf.cache import dir_version
from agente.util import extension, leer_texto


def detectar_separador(muestra, ext=None):
    """Separador de un trozo de CSV/TSV. Devuelve el carácter o None.
    Primero mira la CABECERA (21-nov, par N08): en un TSV con textos que llevan comas, csv.Sniffer elegía la
    coma. Si la cabecera solo tiene un separador posible, es ese; si tiene varios, gana el que da el mismo
    número de campos en la cabecera y en las filas."""
    lineas = [l for l in muestra.lstrip("\ufeff").splitlines() if l.strip()][:20]
    if len(lineas) > 1:
        lineas = lineas[:-1]  # la última puede estar cortada
    if not lineas:
        return None
    cab = lineas[0]
    cands = [d for d in [",", ";", "\t", "|"] if d in cab]
    if ext == ".tsv" and "\t" in cands:
        return "\t"
    if len(cands) == 1:
        return cands[0]
    if len(cands) > 1:
        def coinciden(d):
            n = len(next(csv.reader([cab], delimiter=d)))
            return sum(1 for l in lineas[1:] if len(next(csv.reader([l], delimiter=d))) == n)
        return max(cands, key=lambda d: (coinciden(d), cab.count(d)))
    texto = "\n".join(lineas)
    try:
        return csv.Sniffer().sniff(texto, delimiters=",;\t|").delimiter
    except csv.Error:
        pass
    mejor, puntos = None, 0
    for d in [",", ";", "\t", "|"]:
        cuentas = [l.count(d) for l in lineas]
        if min(cuentas) > 0 and len(set(cuentas)) == 1 and cuentas[0] > puntos:
            mejor, puntos = d, cuentas[0]
    return mejor


def nombre_sep(d):
    """Nombre legible de un separador (coma, punto y coma, tabulador…)."""
    return {",": "coma (,)", ";": "punto y coma (;)", "\t": "tabulador (\\t)", "|": "barra (|)"}.get(d, repr(d))


def front_matter(readme_txt):
    """Cabecera YAML del README de Hugging Face (entre las primeras líneas ---)."""
    m = re.match(r"^﻿?---\s*\n(.*?)\n---\s*(\n|$)", readme_txt, re.S)
    if not m:
        return {}
    try:
        import yaml
        datos = yaml.safe_load(m.group(1))
        return datos if isinstance(datos, dict) else {}
    except Exception:
        return {}


def textos_meta(par, lado, h):
    """Texto de cada archivo de metadatos descargado de una versión: {ruta: texto}."""
    d = dir_version(par, lado) / "meta"
    return {r: leer_texto(d / r) for r in h["meta"] if (d / r).exists()}


def sin_cabecera(texto):
    """README sin la cabecera YAML (lo que hay entre las primeras líneas ---)."""
    return re.sub(r"^﻿?---\s*\n.*?\n---\s*(\n|$)", "", texto, count=1, flags=re.S)
MODALIDAD_EXT = {
    "imagen": {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".heic"},
    "audio": {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".opus", ".aac"},
    "vídeo": {".mp4", ".avi", ".mov", ".mkv", ".webm"},
    "3D": {".ply", ".obj", ".glb", ".gltf", ".stl", ".pcd", ".off"},
}


def _modalidades(h):
    ext = {extension(x["ruta"]) for x in h["datos"]}
    return {m for m, exts in MODALIDAD_EXT.items() if ext & exts}


def detectar_decimal(muestra, sep):
    """Separador decimal de los números de un trozo de CSV/TSV: "punto (.)", "coma (,)" o None."""
    if not sep:
        return None
    lineas = [l for l in muestra.splitlines() if l.strip()][1:-1]   # sin cabecera ni la última (cortada)
    punto = coma = 0
    for l in lineas:
        for campo in next(csv.reader([l], delimiter=sep), []):
            c = campo.strip().strip('"')
            if re.fullmatch(r"-?\d+\.\d+", c):
                punto += 1
            elif sep != "," and re.fullmatch(r"-?\d+,\d+", c):
                coma += 1
    if punto + coma < 3:
        return None
    return "coma (,)" if coma > punto else "punto (.)"


def es_readme(ruta):
    """¿La ruta es un README.md?"""
    return ruta.rsplit("/", 1)[-1].lower() == "readme.md"


def lineas_cabecera_readme(tA, tB):
    """Líneas (sin espacios a los lados) de la cabecera YAML del README en A y en B."""
    cab = set()
    for t in (tA, tB):
        for r, tx in t.items():
            if es_readme(r):
                cab |= {l.strip() for l in tx[:len(tx) - len(sin_cabecera(tx))].splitlines() if l.strip()}
    return cab
