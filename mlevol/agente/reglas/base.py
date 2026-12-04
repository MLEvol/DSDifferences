"""Interfaz común de las reglas y contexto que se pasan unas a otras.

Cada regla es una clase con `aplicar(ctx) -> ctx`. El orden en que se aplican está en
agente/pipeline.py (REGLAS) y no es intercambiable: varias reglas leen lo que dejaron las anteriores.

Los cambios son dicts (ver agente/modelos.py). Las listas se filtran con `c not in lista` igual que antes
del refactor, para que los descartados y los cambios salgan en el mismo orden.
"""

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional


@dataclass
class Contexto:
    """Estado del análisis de un par mientras pasa por las reglas."""
    par: str
    fila: Dict[str, str]
    hA: Dict[str, Any]                       # hechos de la versión A (recoleccion.hechos_version)
    hB: Dict[str, Any]
    hisA: Optional[Dict[str, Any]]           # historial de commits de A
    hisB: Optional[Dict[str, Any]]
    cambios_inv: List[dict]                  # medidos en el inventario (formato, separador)
    fuera_inv: List[dict]                    # vistos en el inventario fuera de C100
    respA: Optional[dict] = None             # respuestas del modelo a las 6 preguntas
    respB: Optional[dict] = None
    cambios_llm: List[dict] = field(default_factory=list)   # cambios del modelo (hasta UnirInventario)
    no_c100: List[dict] = field(default_factory=list)       # otros_cambios_no_c100
    cambios: List[dict] = field(default_factory=list)       # cambios finales (desde UnirInventario)
    # descartados: primero sin_respaldo (respaldo y re-sharding), luego descartados_medidos
    # (formato, separador, licencia) y al final sin_sosten (split, temporal, cabecera)
    sin_respaldo: List[dict] = field(default_factory=list)
    descartados_medidos: List[dict] = field(default_factory=list)
    sin_sosten: List[dict] = field(default_factory=list)
    descartados: List[dict] = field(default_factory=list)
    # intermedios que una regla deja para otra
    texto_cambiado: str = ""                 # líneas +/- del diff y archivos nuevos o eliminados
    sep_extra: List[dict] = field(default_factory=list)     # separador declarado y decimal
    frag_resumen: Dict[str, Any] = field(default_factory=dict)
    # (4-dic, v0.1) 4ª pregunta al modelo: clasificar el texto libre en C000 o C100. None si no hay modelo.
    preguntar_clasificacion: Optional[Callable[[str], Any]] = None
    fisicos: List[str] = field(default_factory=list)        # cambios reales de archivos del par (regla de derivadas)


class Regla:
    """Una regla: lee y modifica el contexto. `nombre` sale en la documentación y en los tests."""
    nombre = "regla"

    def aplicar(self, ctx: Contexto) -> Contexto:
        raise NotImplementedError
