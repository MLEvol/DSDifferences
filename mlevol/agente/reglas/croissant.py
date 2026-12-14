"""Croissant (4-dic, fila 5 del Excel, P01): la versión declarada es C000.

Fechas declaradas (8-dic): `datePublished`, `dateModified` y `dateCreated` solo dicen cuándo se publicó la versión, así
que siguen el criterio de la fecha del commit (decisión de Alberto del 8-dic): elemento `fecha_declarada`, dato del par,
sin código y sin contar. Es una extensión de esa decisión, pendiente de confirmar con Alberto
(docs/decisiones/08dic-fecha-y-commits-no-son-c000.md). `version` sigue siendo C000 (`version_declarada`).

Campos RAI (4-dic, fila 8, P01): `rai:dataCollection*`, `rai:dataUseCases`, `rai:dataBiases`, `rai:dataLimitations`,
`rai:personalSensitiveInformation` y el resto de `rai:*` (anotación, mantenimiento, impacto…) describen la metodología
de recolección y el uso del dataset: ejemplos explícitos de C000 en la v0.1. Son C000 sin pasar por el modelo; lo que el
modelo diga de esos campos como texto libre se sustituye por esta regla.

Solo se comparan `version`, `dateModified`, `datePublished` y `dateCreated` del JSON-LD. El resto del croissant
(p. ej. `encodingFormat` de las tablas nuevas en P01) sigue con su regla ("posible diferencia derivada, a revisar").
Va antes de la regla de documentos: el croissant ya citado no se registra otra vez como documento.
"""

import json

from agente.config import OTROS
from agente.recoleccion.metadatos import textos_meta
from agente.reglas.base import Contexto, Regla

CAMPOS = ("version", "dateModified", "datePublished", "dateCreated")
FECHAS = ("dateModified", "datePublished", "dateCreated")    # (8-dic) dato del par, no cuentan
PREFIJO_RAI = "rai:"


def es_croissant(ruta):
    return str(ruta).rsplit("/", 1)[-1].lower().endswith("croissant.json")


def _json(texto):
    try:
        d = json.loads(texto) if texto else None
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def _campos(texto):
    d = _json(texto)
    return {k: d.get(k) for k in CAMPOS} if d is not None else None


def _rai(texto):
    d = _json(texto)
    return {k: d[k] for k in d if str(k).lower().startswith(PREFIJO_RAI)} if d is not None else None


def _corto(v, n=60):
    return json.dumps(v, ensure_ascii=False, sort_keys=True, default=str)[:n]


def regla_croissant(par, hA, hB):
    """Por archivo croissant: un cambio si cambia la versión declarada (C000), otro si cambian las fechas declaradas
    (dato del par, 8-dic) y otro si cambian sus campos RAI (C000)."""
    tA, tB = textos_meta(par, "A", hA), textos_meta(par, "B", hB)
    out = []
    for ruta in sorted(r for r in set(tA) | set(tB) if es_croissant(r)):
        a, b = _campos(tA.get(ruta)), _campos(tB.get(ruta))
        if a is None and b is None:
            continue
        a, b = a or {}, b or {}
        claves = [k for k in CAMPOS if a.get(k) != b.get(k)]
        version = [k for k in claves if k not in FECHAS]
        fechas = [k for k in claves if k in FECHAS]
        for elemento, ks, que in (("version_declarada", version, "la versión declarada"),
                                  ("fecha_declarada", fechas, "las fechas declaradas")):
            if ks:
                out.append({"elemento": elemento,
                            "descripcion": f"Cambian {que} en {ruta}: " +
                                           ", ".join(f"{k} {a.get(k) or '—'} → {b.get(k) or '—'}" for k in ks),
                            "valor_A": "; ".join(f"{k}: {a.get(k)}" for k in ks),
                            "valor_B": "; ".join(f"{k}: {b.get(k)}" for k in ks),
                            "evidencia": f"{ruta}: {', '.join(ks)}", "archivo": ruta, "origen": "regla"})
        ra, rb = _rai(tA.get(ruta)) or {}, _rai(tB.get(ruta)) or {}
        rai = sorted(k for k in set(ra) | set(rb) if _corto(ra.get(k), 10**9) != _corto(rb.get(k), 10**9))
        if rai:
            out.append({"elemento": "rai_croissant",
                        "descripcion": f"Cambian los campos RAI de {ruta} (recolección, anotación y uso del dataset): "
                                       + ", ".join(rai[:8]) + (f" … (+{len(rai) - 8})" if len(rai) > 8 else ""),
                        "valor_A": "; ".join(f"{k}: {_corto(ra.get(k))}" for k in rai[:4]),
                        "valor_B": "; ".join(f"{k}: {_corto(rb.get(k))}" for k in rai[:4]),
                        "evidencia": f"{ruta}: {', '.join(rai[:8])}", "archivo": ruta, "origen": "regla"})
    return out


class ReglaCroissant(Regla):
    """Versión y campos RAI del croissant -> C000 (4-dic); fechas -> dato del par (8-dic). Sin pasar por el modelo."""
    nombre = "croissant"

    def aplicar(self, ctx: Contexto) -> Contexto:
        nuevos = regla_croissant(ctx.par, ctx.hA, ctx.hB)
        if any(c["elemento"] == "rai_croissant" for c in nuevos):
            # texto libre del modelo sobre los campos RAI del croissant: lo sustituye la regla (C000 sin modelo)
            quitados = [c for c in ctx.cambios if c.get("origen") == "modelo" and c["elemento"] == OTROS
                        and es_croissant(c.get("archivo") or "") and PREFIJO_RAI in str(c.get("evidencia") or "").lower()]
            for c in quitados:
                c["motivo"] = "campos RAI del croissant: C000 por la regla del croissant, sin pasar por el modelo"
            ctx.cambios = [c for c in ctx.cambios if c not in quitados]
            ctx.descartados = ctx.descartados + quitados
        ctx.cambios.extend(nuevos)
        return ctx
