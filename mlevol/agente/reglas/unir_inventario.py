"""Regla: une los cambios del modelo con los del inventario y con el separador declarado y decimal."""

from agente.reglas.base import Contexto, Regla


class UnirInventario(Regla):
    """Si el inventario y el modelo ven el mismo elemento, se marca "ambos". Desde aquí se usa ctx.cambios."""
    nombre = "unir_inventario"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # unir: si el inventario y el modelo ven el mismo elemento, se marca "ambos"
        cambios = list(ctx.cambios_llm)
        for ci in ctx.cambios_inv:
            coincide = [c for c in cambios if c["elemento"] == ci["elemento"]]
            if coincide:
                for c in coincide:
                    c["origen"] = "ambos"
            else:
                cambios.append(ci)
        for cx in ctx.sep_extra:
            if cx.get("subtipo") == "declarado":
                coincide = [c for c in cambios if c["elemento"] == "separador" and c.get("subtipo") != "decimal"]
                if coincide:
                    for c in coincide:
                        if c.get("origen") == "modelo":
                            c["origen"] = "ambos"
                        c.setdefault("regla", f"{cx['descripcion']}: {cx['valor_A']} → {cx['valor_B']}")
                    continue
            cambios.append(cx)
        ctx.cambios = cambios
        return ctx
