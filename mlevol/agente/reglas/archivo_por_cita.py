"""Regla: (17-nov, N03) Un cambio del modelo sin archivo se asigna al archivo cuyas líneas cambiadas tienen su cita."""

from agente.recoleccion.hechos_version import lineas_cambiadas
from agente.reglas.base import Contexto, Regla
from agente.util import tiene_respaldo


class ArchivoPorCita(Regla):
    """(17-nov, N03) Un cambio del modelo sin archivo se asigna al archivo cuyas líneas cambiadas tienen su cita."""
    nombre = "archivo_por_cita"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA (17-nov, par N03): un cambio del modelo sin archivo se asigna al archivo de metadatos cuyas
        # líneas cambiadas contienen su cita. Así la agrupación por archivo y la regla de documentos no
        # cuentan dos veces el mismo cambio del README.
        sin_archivo = [c for c in ctx.cambios_llm
                       if str(c.get("archivo") or "").strip() in ("", "—", "-", "None", "null")]
        if sin_archivo:
            quitadas_l, anadidas_l = lineas_cambiadas(ctx.par, ctx.hA, ctx.hB)
            por_archivo = {r: "\n".join(quitadas_l.get(r, []) + anadidas_l.get(r, []))
                           for r in set(quitadas_l) | set(anadidas_l)}
            for c in sin_archivo:
                candidatos = [r for r, t in por_archivo.items() if tiene_respaldo(c.get("evidencia"), t)]
                if len(candidatos) == 1:
                    c["archivo"] = candidatos[0]
        return ctx

