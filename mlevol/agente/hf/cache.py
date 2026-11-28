"""Carpetas de cache/ de cada versión de un par."""

from agente import config


def dir_version(par, lado):
    """Carpeta de cache/ de una versión: cache/<par>/<A o B>."""
    return config.CACHE / par / lado
