"""Regla: junta en uno los otros_metadatos del modelo que son del mismo archivo (P06)."""

from agente.config import OTROS
from agente.reglas.base import Contexto, Regla


class AgruparOtrosPorArchivo(Regla):
    """Los otros_metadatos del mismo archivo se juntan en uno solo, igual que hace la regla de documentos."""
    nombre = "agrupar_otros_por_archivo"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA: el modelo a veces parte un mismo documento en un registro por línea (P06: una por
        # cada fila de la tabla de estadísticas del README). Los otros_metadatos del mismo archivo
        # se juntan en uno solo, igual que hace la regla de documentos.
        juntos, vistos = [], {}
        for c in ctx.cambios:
            clave = str(c.get("archivo") or "").strip().lower()
            if c["elemento"] != OTROS or not clave:
                juntos.append(c)
                continue
            if clave in vistos:
                base = vistos[clave]
                base["descripcion"] = f"{base['descripcion']}; {c.get('descripcion') or ''}".strip("; ")
                base["agrupados"] = base.get("agrupados", 1) + 1
            else:
                vistos[clave] = dict(c)
                juntos.append(vistos[clave])
        for c in vistos.values():
            if c.get("agrupados"):
                c["descripcion"] = f"{c['archivo']}: {c['agrupados']} cambios — " + c["descripcion"][:400]
        ctx.cambios = juntos
        return ctx
