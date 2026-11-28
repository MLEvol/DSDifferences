"""Regla: Si la cita del modelo son nombres de trozos (test-00000-of-00009...), es reorganización, no metadatos."""

import re

from agente.reglas.base import Contexto, Regla


class ReshardingEnCita(Regla):
    """Si la cita del modelo son nombres de trozos (test-00000-of-00009...), es reorganización, no metadatos."""
    nombre = "resharding_en_cita"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA: si la cita del modelo son nombres de trozos (test-00000-of-00009...), es reorganización
        # de archivos, no un cambio de metadatos
        trozo = re.compile(r"\d{5}[-_]of[-_]\d{5}", re.I)
        resharding = [c for c in ctx.cambios_llm if trozo.search(str(c.get("evidencia", "")))]
        for c in resharding:
            c["motivo"] = "la cita son nombres de trozos de archivo: es reorganización (re-sharding), no un cambio de metadatos"
        ctx.cambios_llm = [c for c in ctx.cambios_llm if c not in resharding]
        ctx.sin_respaldo = ctx.sin_respaldo + resharding
        return ctx

