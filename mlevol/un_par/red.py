"""Sin red durante una comparación: cualquier intento de llamar a Hugging Face es un error.

En este modo todo se lee de las dos carpetas. Si alguna función del agente intentara bajar algo (porque falta un
archivo en la caché temporal), sería un fallo del adaptador, no algo que se pueda tapar: `NetworkAccessError` hereda de
BaseException para que no la traguen los `except Exception` del agente ni los reintentos.

`sin_red()` sustituye, solo mientras dura el bloque, los puntos de entrada de huggingface_hub que usa el agente (los
importa dentro de cada función: HfApi, HfFileSystem, hf_hub_download, list_repo_tree) y los restaura al salir. El motor
de Joan no se toca: sus descargas pasan por el parámetro `call` de compare_datasets (ver tablas.py).
"""
from contextlib import contextmanager

PUNTOS = ("HfApi", "HfFileSystem", "hf_hub_download", "list_repo_tree", "dataset_info", "list_repo_commits")


class NetworkAccessError(BaseException):
    """Algo intentó conectarse a Hugging Face en una comparación local (error interno)."""


def _prohibido(nombre):
    def llamada(*a, **k):
        raise NetworkAccessError(f"Internal error: the comparison tried to access the network ({nombre}).")
    llamada.__name__ = nombre
    return llamada


@contextmanager
def sin_red():
    import huggingface_hub
    originales = {}
    try:
        for p in PUNTOS:
            originales[p] = getattr(huggingface_hub, p)
            setattr(huggingface_hub, p, _prohibido(p))
        yield
    finally:
        for p, f in originales.items():
            setattr(huggingface_hub, p, f)
