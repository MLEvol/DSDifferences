"""Tipos de los datos que se pasan entre módulos.

Son TypedDict: solo documentan las claves. En ejecución siguen siendo dicts normales, porque el
orden de las claves y las claves opcionales que las reglas añaden sobre la marcha (regla, ajuste,
agrupados, de_cabecera, estado_c100…) deciden cómo sale el .json de cada par.
"""

from typing import Any, Dict, List, Optional, TypedDict


class Cambio(TypedDict, total=False):
    """Un cambio entre A y B (con su código de la taxonomía v0.1, anotado sin código o descartado)."""
    elemento: str               # fuente, licencia, formato, separador, split, temporal, otros_metadatos, reorganizacion…
    descripcion: str
    valor_A: Optional[str]
    valor_B: Optional[str]
    evidencia: Optional[str]    # cita literal o "cabecera YAML del README: <campo>"
    archivo: Optional[str]
    origen: str                 # inventario | regla | modelo | ambos
    subtipo: str                # temporal: periodo | frecuencia | muestreo; separador/formato: declarado | decimal |
                                # tipo | compresion | no_tabular; reorganizacion: resharding | reagrupacion | renombrado |
                                # no_tabular; fragmentos: filas; LeRobot: lerobot
    regla: str                  # descripción de la regla que coincide con lo que vio el modelo
    de_cabecera: bool
    ajuste: str                 # valor corregido por una regla (sección "Valores corregidos por las reglas")
    agrupados: int              # otros_metadatos del mismo archivo juntados en uno
    interes_c100: str           # reorganización y fragmentos: sí | no… | pendiente…
    motivo: str                 # solo en los descartados
    tipo: str                   # solo en otros_cambios_no_c100
    clasificacion: str          # otros_metadatos: C000 | C100 según la 4ª pregunta al modelo (4-dic)
    clasificacion_motivo: str
    codigo: str                 # código v0.1 (C000, C100, C000/C100, C610, C621, C622, C710…; "—" si no cuenta)
    nodo: str                   # camino en el árbol v0.1 (taxonomia.codigo_v01)
    interes: str                # "sí…" si cuenta; "no (…)" con el motivo (P1, P2, Joan) si no


class HechosVersion(TypedDict):
    """Lo medido sin modelo en una versión (recoleccion.hechos_version.hechos_version)."""
    inv: Dict[str, Any]         # inventario.json: repo, sha, archivos…
    meta: List[str]             # archivos de metadatos descargados (rutas)
    meta_omitidos: List[str]
    datos: List[Dict[str, Any]]
    codigo: List[Dict[str, Any]]
    ajenos: List[Dict[str, Any]]
    recursos: List[Dict[str, Any]]
    formatos: Dict[str, int]    # extensión -> número de archivos
    separadores: Dict[str, Optional[str]]
    decimales: Dict[str, Optional[str]]
    yaml: Dict[str, Any]        # campos de la cabecera YAML que usan las preguntas
    cabecera: Dict[str, Any]    # cabecera YAML completa


class ResultadoPar(TypedDict):
    """Contenido de resultados/<par>.json (en este orden)."""
    par: str
    repo: str
    version_A: str
    version_B: str
    sha_A: str
    sha_B: str
    backend: str
    modelo: Optional[str]
    respuestas_A: Optional[Dict[str, Any]]
    respuestas_B: Optional[Dict[str, Any]]
    cambios_c100: List[Cambio]
    otros_cambios_no_c100: List[Cambio]
    descartados: List[Cambio]
    esquema: str
    fragmentacion: Dict[str, Any]
    datos_version: Dict[str, Dict[str, str]]
