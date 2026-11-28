"""Regla: "otro" fuera de C100 no es una categoría de datos (C/D/E): se trata como otros_metadatos."""

from agente.config import OTROS
from agente.reglas.base import Contexto, Regla


class OtroAOtrosMetadatos(Regla):
    """"otro" fuera de C100 no es una categoría de datos (C/D/E): se trata como otros_metadatos."""
    nombre = "otro_a_otros_metadatos"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # "otro" fuera de C100 no es una categoría de datos (C/D/E): se trata como otros_metadatos
        for c in [c for c in ctx.no_c100 if c["tipo"] == "otro"]:
            ctx.no_c100.remove(c)
            ctx.cambios_llm.append({"elemento": OTROS, "descripcion": c.get("descripcion"),
                                    "valor_A": None, "valor_B": None, "evidencia": c.get("evidencia"),
                                    "archivo": c.get("archivo"), "origen": "modelo"})
        return ctx

