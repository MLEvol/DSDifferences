"""Tamaño real de los archivos de datos (Other › Relevant › Real size)."""

from agente.recoleccion.hechos_version import tamano_real
from agente.util import _mb
from agente.reglas.base import Contexto, Regla


def regla_tamano_real(hA, hB):
    """Other › Relevant for analysis › Real size: lo que pesan de verdad los archivos de datos."""
    ta, tb = tamano_real(hA), tamano_real(hB)
    if ta == tb or not (ta or tb):
        return []
    var = f" ({(tb - ta) / ta:+.0%})" if ta else ""
    return [{"elemento": "tamano_real",
             "descripcion": f"Tamaño real de los archivos de datos: {_mb(ta)} → {_mb(tb)}{var}",
             "valor_A": _mb(ta), "valor_B": _mb(tb),
             "evidencia": "tamaño de los archivos de datos en la lista del repositorio",
             "archivo": "(inventario)", "origen": "regla"}]


class ReglaTamanoReal(Regla):
    """Tamaño real de los archivos de datos (20-nov)."""
    nombre = "tamano_real"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA (20-nov): tamaño real de los archivos de datos (Other › Relevant for analysis › Real size)
        ctx.cambios.extend(regla_tamano_real(ctx.hA, ctx.hB))
        return ctx
