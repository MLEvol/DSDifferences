"""Historial de commits: contribuidores (C000) y datos del par (fecha de la versión y commits, no cuentan).

Decisión del 8-dic (Alberto, docs/decisiones/08dic-fecha-y-commits-no-son-c000.md): la fecha de la versión y el número
de commits NO son C000. Ya no salen como cambios: quedan como datos del par (`datos_par` en el .json y la cabecera del
.md). Los contribuidores siguen siendo C000 (pregunta abierta para Alberto).
"""

from agente.util import _txt
from agente.reglas.base import Contexto, Regla


def datos_par(hisA, hisB):
    """Datos informativos del par (no cuentan como diferencia): fecha de cada versión, días entre ellas y commits
    hasta cada versión. None si falta el historial de alguna versión."""
    if not (hisA and hisB):
        return None
    fa, fb = (str(x.get("fecha_version") or "")[:10] or None for x in (hisA, hisB))
    dias = None
    try:
        from datetime import datetime
        da, db = (datetime.fromisoformat(x["fecha_version"][:19]) for x in (hisA, hisB))
        dias = (db - da).days
    except Exception:
        pass
    a, b = hisA.get("commits"), hisB.get("commits")
    return {"fecha_version_A": fa, "fecha_version_B": fb, "dias_entre": dias,
            "commits_A": a, "commits_B": b,
            "commits_entre": b - a if isinstance(a, int) and isinstance(b, int) else None}


def regla_historial(hisA, hisB):
    """Cambios de contribuidores entre A y B (C000). La fecha y los commits no son cambios (8-dic): ver datos_par()."""
    if not (hisA and hisB):
        return []
    salida = []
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
    """Contribuidores (18-nov). La fecha de la versión y los commits son datos del par (8-dic), no cambios."""
    nombre = "historial"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA (18-nov; 8-dic): solo los contribuidores son cambio (C000); fecha y commits van en datos_par
        ctx.cambios.extend(regla_historial(ctx.hisA, ctx.hisB))
        return ctx
