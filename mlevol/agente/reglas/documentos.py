"""Documentos de metadatos que cambiaron y que ningún otro cambio cita."""

import difflib
import re

from agente.config import OTROS
from agente.recoleccion.metadatos import sin_cabecera, textos_meta
from agente.reglas.base import Contexto, Regla


def regla_documentos(par, hA, hB, cambios):
    """Cada archivo de metadatos que cambió y que ningún cambio cita ya, se registra:
    - si el nombre del archivo habla de 'split' -> elemento split
    - si no -> otros_metadatos (README, documentación, versión...)"""
    tA, tB = textos_meta(par, "A", hA), textos_meta(par, "B", hB)
    # La cabecera YAML del README la revisa regla_cabecera_yaml campo por campo: aquí solo cuenta
    # el texto del README (si solo cambia la cabecera, no se registra aquí otra vez).
    for t in (tA, tB):
        for ruta in list(t):
            if ruta.rsplit("/", 1)[-1].lower() == "readme.md":
                t[ruta] = sin_cabecera(t[ruta])
    # los cambios de las reglas de la cabecera YAML no cuentan: esta regla mira el texto, sin la cabecera
    citados = {str(c.get("archivo") or "").rsplit("/", 1)[-1].lower() for c in cambios
               if not str(c.get("evidencia", "")).startswith("cabecera YAML")}
    norm = lambda t: re.sub(r"\s+", " ", t).strip()
    nuevos = []
    for ruta in sorted(set(tA) | set(tB), key=lambda r: (r != "README.md", r)):
        if ruta.rsplit("/", 1)[-1].lower() in citados:
            continue
        a, b = tA.get(ruta), tB.get(ruta)
        if a is not None and b is not None and norm(a) == norm(b):
            continue
        if a is None:
            estado, ejemplo = "nuevo en B", next((l for l in b.splitlines() if l.strip() and l.strip() != "---"), "")
        elif b is None:
            estado, ejemplo = "eliminado en B", next((l for l in a.splitlines() if l.strip() and l.strip() != "---"), "")
        else:
            lineas = [l for l in difflib.unified_diff(a.splitlines(), b.splitlines(), lineterm="", n=0)
                      if l[:1] in "+-" and not l.startswith(("+++", "---")) and l[1:].strip()]
            mas = sum(1 for l in lineas if l.startswith("+"))
            menos = len(lineas) - mas
            estado = f"modificado (+{mas} / −{menos} líneas)"
            ejemplo = next((l for l in lineas if l.startswith("+")), lineas[0] if lineas else "")
        elemento = "split" if "split" in ruta.lower() else OTROS
        nuevos.append({
            "elemento": elemento,
            "descripcion": f"{ruta}: {estado}",
            "valor_A": None, "valor_B": None,
            "evidencia": ejemplo.strip()[:200],
            "archivo": ruta,
            "origen": "regla",
        })
    return nuevos


class ReglaDocumentos(Regla):
    """Documentos que cambiaron y que ningún cambio cita (otros_metadatos, o split si el nombre lo dice)."""
    nombre = "documentos"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA: documentos que cambiaron y que ningún cambio cita. Va DESPUÉS de los filtros (19-nov, P20):
        # antes, un split o temporal del modelo que luego se descartaba tapaba el README.
        ctx.cambios.extend(regla_documentos(ctx.par, ctx.hA, ctx.hB, ctx.cambios))
        return ctx
