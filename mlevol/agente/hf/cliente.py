"""Llamadas a Hugging Face con los reintentos de MLAssetSelection."""

from agente.externos import mla


def _hf(funcion, *args, **kwargs):
    """Llamada a Hugging Face con los reintentos de MLAssetSelection (25 s, 50 s, 100 s…) ante 429, 5xx o cortes."""
    return mla.llamar_hf(funcion, *args, **kwargs) if mla else funcion(*args, **kwargs)
