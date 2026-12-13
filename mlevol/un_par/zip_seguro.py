"""Descompresión segura de un zip subido por un usuario (la reutiliza el servicio de MLSToolbox).

Solo biblioteca estándar (`zipfile`). Antes de escribir nada se revisan todas las entradas:
  - rutas absolutas, con unidad (C:) o con `..` -> error (zip slip);
  - enlaces simbólicos -> error;
  - entradas cifradas o repetidas -> error;
  - más archivos que `max_archivos` -> error.
Al escribir se cuentan los bytes que salen de verdad (no se fía del tamaño que declara la cabecera) y se corta en
cuanto se pasa de `max_bytes`. `__MACOSX/` se ignora. Si todo el zip cuelga de una sola carpeta, esa carpeta es la raíz
de la versión. Los errores son `UnsafeZipError` (ValueError) con un mensaje en inglés para el usuario.
Los topes por defecto son los de la descarga masiva (500 MB y 5 000 archivos).
"""
import os
import shutil
import stat
import zipfile
from pathlib import Path, PurePosixPath

MAX_BYTES = 500 * 1024 ** 2
MAX_ARCHIVOS = 5000
IGNORADAS = ("__MACOSX",)
BLOQUE = 1024 * 1024


class UnsafeZipError(ValueError):
    """El zip no se puede usar; el mensaje (en inglés) se le puede enseñar al usuario."""


def _partes(nombre):
    """Partes de la ruta de una entrada, o error si es absoluta, tiene unidad o sube con `..`."""
    n = nombre.replace("\\", "/")
    if n.startswith("/") or (len(n) > 1 and n[1] == ":"):
        raise UnsafeZipError(f"The zip contains an absolute path, which is not allowed: {nombre!r}")
    partes = [p for p in PurePosixPath(n).parts if p not in ("", ".")]
    if ".." in partes:
        raise UnsafeZipError(f"The zip contains a path that goes outside the folder ('..'): {nombre!r}")
    if os.name == "nt" and any(":" in p for p in partes):       # en Windows, ':' abre otro flujo del archivo
        raise UnsafeZipError(f"The zip contains a file name with ':', which is not allowed: {nombre!r}")
    return partes


def _es_enlace(info):
    return stat.S_ISLNK(info.external_attr >> 16)


def _mb(n):
    return f"{n / 1024 ** 2:g} MB"


def revisar(z, max_archivos=MAX_ARCHIVOS):
    """Revisa las entradas de un ZipFile abierto. Devuelve [(info, partes)] de los archivos a extraer."""
    archivos, vistos = [], set()
    for info in z.infolist():
        partes = _partes(info.filename)
        if not partes or partes[0] in IGNORADAS:
            continue
        if _es_enlace(info):
            raise UnsafeZipError(f"The zip contains a symbolic link, which is not allowed: {info.filename!r}")
        if info.flag_bits & 0x1:
            raise UnsafeZipError(f"The zip contains an encrypted file, which is not supported: {info.filename!r}")
        if info.is_dir():
            continue
        clave = "/".join(partes).lower()
        if clave in vistos:
            raise UnsafeZipError(f"The zip contains the same file twice: {info.filename!r}")
        vistos.add(clave)
        archivos.append((info, partes))
        if len(archivos) > max_archivos:
            raise UnsafeZipError(f"The zip contains more than {max_archivos} files (the limit).")
    if not archivos:
        raise UnsafeZipError("The zip contains no files.")
    return archivos


def raiz_unica(archivos):
    """Nombre de la carpeta de la que cuelga todo el zip, o None si hay archivos en la raíz o varias carpetas."""
    primeras = {partes[0] for _, partes in archivos}
    if len(primeras) == 1 and all(len(partes) > 1 for _, partes in archivos):
        return next(iter(primeras))
    return None


def extraer_zip(ruta_zip, destino, max_bytes=MAX_BYTES, max_archivos=MAX_ARCHIVOS):
    """Extrae `ruta_zip` en `destino` (una carpeta nueva o vacía) con todas las comprobaciones.

    :param ruta_zip: el zip.
    :param destino: carpeta donde se extrae; se crea si no existe y tiene que estar vacía.
    :param max_bytes: tope de bytes descomprimidos (suma de todos los archivos).
    :param max_archivos: tope de archivos.
    :return: la raíz de la versión: `destino`, o su única carpeta si el zip trae una sola carpeta raíz.
    :raises UnsafeZipError: si el zip no es válido o no pasa alguna comprobación (lo extraído se borra).
    """
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    if any(destino.iterdir()):
        raise UnsafeZipError("Internal error: the extraction folder is not empty.")
    try:
        with zipfile.ZipFile(ruta_zip) as z:
            archivos = revisar(z, max_archivos)
            declarado = sum(info.file_size for info, _ in archivos)
            if declarado > max_bytes:
                raise UnsafeZipError(f"The zip is too large once uncompressed ({_mb(declarado)}; "
                                     f"the limit is {_mb(max_bytes)}).")
            base = destino.resolve()
            total = 0
            for info, partes in archivos:
                salida = base.joinpath(*partes)
                if base not in salida.resolve().parents:          # segunda barrera contra zip slip
                    raise UnsafeZipError(f"The zip contains a path that goes outside the folder: {info.filename!r}")
                salida.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as origen, open(salida, "wb") as f:
                    for trozo in iter(lambda: origen.read(BLOQUE), b""):
                        total += len(trozo)
                        if total > max_bytes:
                            raise UnsafeZipError(f"The zip is too large once uncompressed (more than "
                                                 f"{_mb(max_bytes)}, the limit).")
                        f.write(trozo)
    except UnsafeZipError:
        _vaciar(destino)
        raise
    except (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError) as e:
        _vaciar(destino)
        raise UnsafeZipError(f"The file is not a valid zip: {e}") from e
    except (OSError, RuntimeError, NotImplementedError) as e:
        _vaciar(destino)
        raise UnsafeZipError(f"The zip could not be extracted: {e}") from e
    unica = raiz_unica(archivos)
    return destino / unica if unica else destino


def _vaciar(carpeta):
    for p in Path(carpeta).iterdir():
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p, ignore_errors=True)
        else:
            try:
                p.unlink()
            except OSError:
                pass
