"""Código de terceros reutilizado (con su atribución en la cabecera de cada archivo).

`mla` es normalizacion_mlasset (piezas de MLAssetSelection) o None si no se puede importar:
en ese caso el agente funciona sin normalizar idiomas ni reintentar, como antes.
"""

try:   # piezas reutilizadas de MLAssetSelection (22-nov): idiomas ISO 639-3, alias de licencias y reintentos
    from agente.externos import normalizacion_mlasset as mla
except ImportError:
    mla = None
