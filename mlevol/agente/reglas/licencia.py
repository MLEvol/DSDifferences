"""Regla: La licencia de A y B ya normalizada ("CC-BY-4.0" = "cc by 4.0"): si es la misma, no hay cambio."""

from agente.llm.respuestas import licencia_normalizada
from agente.reglas.base import Contexto, Regla


class LicenciaIgual(Regla):
    """La licencia de A y B ya normalizada ("CC-BY-4.0" = "cc by 4.0"): si es la misma, no hay cambio."""
    nombre = "licencia_igual"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA: licencia. Se compara la licencia de A y B ya normalizada ("CC-BY-4.0" = "cc by 4.0").
        # Primero la cabecera YAML del README; si falta, las respuestas a la pregunta de licencia.
        descartados = ctx.descartados_medidos
        lic_a, lic_b = licencia_normalizada(ctx.hA, ctx.respA), licencia_normalizada(ctx.hB, ctx.respB)
        if lic_a and lic_b and lic_a == lic_b:
            for c in ctx.cambios_llm:
                if c["elemento"] == "licencia" and c not in descartados:
                    c["motivo"] = f"la licencia es la misma en A y B ({lic_a}); solo cambia cómo está escrita"
                    descartados.append(c)
        ctx.cambios_llm = [c for c in ctx.cambios_llm if c not in descartados]
        ctx.descartados = ctx.sin_respaldo + descartados
        return ctx

