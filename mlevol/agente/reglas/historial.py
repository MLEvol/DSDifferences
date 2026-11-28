"""Fecha de la versión, commits y contribuidores (Other › Relevant for analysis)."""

from agente.util import _txt
from agente.reglas.base import Contexto, Regla


def regla_historial(hisA, hisB):
    """Cambios de fecha de la versión, commits y contribuidores entre A y B."""
    if not (hisA and hisB):
        return []
    a, b = hisA["commits"], hisB["commits"]
    dias = ""
    try:
        from datetime import datetime
        fa, fb = (datetime.fromisoformat(x["fecha_version"][:19]) for x in (hisA, hisB))
        dias = f"; {(fb - fa).days} días entre las dos versiones"
    except Exception:
        pass
    salida = []
    if hisA.get("fecha_version") and hisB.get("fecha_version") and hisA["fecha_version"][:10] != hisB["fecha_version"][:10]:
        salida.append({"elemento": "fecha_version",
                       "descripcion": f"Fecha de creación de la versión: {hisA['fecha_version'][:10]} → {hisB['fecha_version'][:10]}",
                       "valor_A": hisA["fecha_version"][:10], "valor_B": hisB["fecha_version"][:10],
                       "evidencia": "fecha del commit de cada versión", "archivo": "(historial)", "origen": "regla"})
    salida += [{"elemento": "commits",
               "descripcion": f"Commits hasta cada versión: {a} → {b} ({b - a:+d} entre A y B){dias}",
               "valor_A": f"{a} (versión del {str(hisA.get('fecha_version') or '—')[:10]})",
               "valor_B": f"{b} (versión del {str(hisB.get('fecha_version') or '—')[:10]})",
               "evidencia": "historial de commits de Hugging Face", "archivo": "(historial)", "origen": "regla"}]
    aa, ab = set(hisA.get("autores") or []), set(hisB.get("autores") or [])
    if aa != ab:
        salida.append({"elemento": "contribuidores",
                       "descripcion": f"Contribuidores hasta cada versión: {len(aa)} → {len(ab)}"
                                      + (f"; nuevos: {_txt(ab - aa, 5)}" if ab - aa else "")
                                      + (f"; ya no aparecen: {_txt(aa - ab, 5)}" if aa - ab else ""),
                       "valor_A": _txt(aa, 5), "valor_B": _txt(ab, 5),
                       "evidencia": "autores de los commits de Hugging Face", "archivo": "(historial)", "origen": "regla"})
    return salida


class ReglaHistorial(Regla):
    """Fecha de la versión, commits y contribuidores (18-nov)."""
    nombre = "historial"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA (18-nov): fecha de la versión, commits y contribuidores (Other › Relevant for analysis)
        ctx.cambios.extend(regla_historial(ctx.hisA, ctx.hisB))
        return ctx
