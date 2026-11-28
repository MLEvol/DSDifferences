"""Regla: Un cambio del modelo tiene que citar texto que realmente cambió entre A y B."""

from agente.recoleccion.hechos_version import diff_metadatos
from agente.reglas.base import Contexto, Regla
from agente.util import tiene_respaldo


class Respaldo(Regla):
    """Un cambio del modelo tiene que citar texto que realmente cambió entre A y B."""
    nombre = "respaldo"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA DE RESPALDO: un cambio del modelo tiene que citar texto que realmente cambió
        # (líneas +/- del diff o archivo nuevo/eliminado). Si no, es una diferencia entre sus propios
        # resúmenes de A y B, no un cambio en los archivos: se descarta.
        _, _, ctx.texto_cambiado = diff_metadatos(ctx.par, ctx.hA, ctx.hB)
        medidos_inv = {c["elemento"] for c in ctx.cambios_inv}   # formato/separador ya medidos: no necesitan cita
        sin_respaldo = [c for c in ctx.cambios_llm if c["elemento"] not in medidos_inv
                        and not tiene_respaldo(c.get("evidencia"), ctx.texto_cambiado)]
        for c in sin_respaldo:
            c["motivo"] = "la evidencia no aparece en lo que cambió entre A y B"
        ctx.cambios_llm = [c for c in ctx.cambios_llm if c not in sin_respaldo]
        ctx.sin_respaldo = sin_respaldo
        return ctx

