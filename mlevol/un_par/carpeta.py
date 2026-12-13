"""Archivos de la carpeta de una versión, como los ven las dos herramientas en una revisión de Hugging Face.

Solo biblioteca estándar. Las rutas son relativas a la raíz de la versión y usan "/" (como las del árbol de un
repositorio). Se ignoran dos carpetas: `.git/` (el árbol de un repositorio nunca la lista) y `__MACOSX/` (lo que macOS
añade a los zips; zip_seguro tampoco la extrae). Los enlaces simbólicos no cuentan: una versión son archivos normales.
"""
import hashlib
import os
from pathlib import Path

IGNORADAS = (".git", "__MACOSX")
BLOQUE = 1024 * 1024


def sha256(ruta):
    """sha256 (hex) del contenido: el identificador de contenido del archivo (como el sha256 de LFS del Hub)."""
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(BLOQUE), b""):
            h.update(trozo)
    return h.hexdigest()


def archivos(raiz):
    """[{"ruta", "tam", "id"}] de todos los archivos normales bajo `raiz`, ordenados por ruta.

    :param raiz: carpeta de una versión.
    :return: ruta relativa con "/", tamaño en bytes y sha256 del contenido.
    """
    raiz = Path(raiz)
    if not raiz.is_dir():
        raise NotADirectoryError(f"Not a folder: {raiz}")
    out = []
    for actual, carpetas, nombres in os.walk(raiz, followlinks=False):
        carpetas[:] = sorted(c for c in carpetas if c not in IGNORADAS
                             and not os.path.islink(os.path.join(actual, c)))
        for n in nombres:
            p = Path(actual) / n
            if p.is_symlink() or not p.is_file():
                continue
            out.append({"ruta": p.relative_to(raiz).as_posix(), "tam": p.stat().st_size, "id": sha256(p)})
    out.sort(key=lambda a: a["ruta"])
    return out
