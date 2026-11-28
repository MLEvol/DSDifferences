"""Regla: Formato y separador se miden en el inventario: si solo los reporta el modelo, se descartan."""

from agente.reglas.base import Contexto, Regla
from agente.reglas.separador import regla_separador_extra


class FormatoSeparadorMedidos(Regla):
    """Formato y separador se miden en el inventario: si solo los reporta el modelo, se descartan."""
    nombre = "formato_separador_medidos"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA: formato y separador se miden en el inventario. Si el modelo los reporta y el
        # inventario no vio ningún cambio, se descartan (quedan anotados en el informe).
        # Field delimiter (18-nov): separador declarado en el texto y separador decimal. Un separador
        # declarado que cambia también sostiene un "separador" del modelo.
        ctx.sep_extra = regla_separador_extra(ctx.par, ctx.hA, ctx.hB)
        medidos = {c["elemento"] for c in ctx.cambios_inv}
        if any(c.get("subtipo") == "declarado" for c in ctx.sep_extra):
            medidos.add("separador")
        descartados = [c for c in ctx.cambios_llm if c["elemento"] in ("formato", "separador")
                       and c["elemento"] not in medidos]
        for c in descartados:
            c["motivo"] = f"el inventario no midió ningún cambio de {c['elemento']}"
        ctx.descartados_medidos = descartados
        return ctx

