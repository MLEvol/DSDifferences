"""Regla: une los cambios del modelo con los del inventario y con el separador declarado y decimal."""

from agente.reglas.base import Contexto, Regla
from agente.reglas.inventario import subtipo_formato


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
                    medido = any(ci["elemento"] == "separador" for ci in ctx.cambios_inv)
                    for c in coincide:
                        if c.get("origen") == "modelo":
                            c["origen"] = "ambos"
                        c.setdefault("regla", f"{cx['descripcion']}: {cx['valor_A']} → {cx['valor_B']}")
                        if not medido:          # (4-dic) solo declarado: C100 o derivado, no C622
                            c["subtipo"] = "declarado"
                    continue
            cambios.append(cx)
        # (4-dic, v0.1) formato medido: tipo (C621), compresión (C622) o solo no tabular (no cuenta, P1)
        for c in cambios:
            if c["elemento"] == "formato" and c.get("origen") in ("inventario", "ambos") and not c.get("subtipo"):
                c["subtipo"] = subtipo_formato(ctx.hA, ctx.hB)
        ctx.cambios = cambios
        return ctx
