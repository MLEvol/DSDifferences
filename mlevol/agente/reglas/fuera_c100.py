"""Regla: corrige el tipo de lo que el modelo ve fuera de C100 y añade lo que vio el inventario."""

from agente.reglas.base import Contexto, Regla


class FueraC100(Regla):
    """Archivos de modelos (tokenizadores…) como archivo ajeno; lo del inventario fuera de C100 se añade."""
    nombre = "fuera_c100"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # si el modelo llama "tabla nueva" a un archivo de modelo (tokenizador...), se corrige el tipo
        nombres_ajenos = {a["ruta"].rsplit("/", 1)[-1].lower() for a in ctx.hA["ajenos"] + ctx.hB["ajenos"]}
        for c in ctx.no_c100:
            texto = str(c.get("descripcion", "")).lower()
            if nombres_ajenos and any(n in texto for n in nombres_ajenos):
                c["tipo"] = "archivo_ajeno_al_dataset"
        # lo que el inventario ve fuera de C100 se añade si el modelo no reportó ese mismo tipo
        for f in ctx.fuera_inv:
            iguales = [c for c in ctx.no_c100 if c["tipo"] == f["tipo"]]
            if iguales:
                for c in iguales:
                    c["origen"] = "ambos"
            else:
                ctx.no_c100.append(f)
        return ctx
