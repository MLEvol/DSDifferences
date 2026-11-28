"""Regla: quita de los cambios lo marcado sin sostén y lo pasa a los descartados."""

from agente.reglas.base import Contexto, Regla


class DescartarSinSosten(Regla):
    """Aplica lo que marcaron SplitTemporalSinSosten y CabeceraDuplicada."""
    nombre = "descartar_sin_sosten"

    def aplicar(self, ctx: Contexto) -> Contexto:
        ctx.cambios = [c for c in ctx.cambios if c not in ctx.sin_sosten]
        ctx.descartados = ctx.descartados + ctx.sin_sosten
        return ctx
