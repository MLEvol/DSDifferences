"""Regla: formato y separador. Lo medido en el inventario es C621/C622; lo que solo DECLARA un archivo de metadatos
(sin cambio medido) se mantiene como "declarado" (C100 o derivado, v0.1); el resto se descarta."""

import re

from agente.recoleccion.metadatos import textos_meta
from agente.reglas.base import Contexto, Regla
from agente.reglas.separador import regla_separador_extra

# (4-dic) una cita que habla de .gitignore, de scripts o que es una lista de archivos no declara el formato del dataset
RE_NO_DECLARA = re.compile(r"\.gitignore|\.py\b|\.sh\b|\.ipynb\b|^[\s+\-]*[\w./*{}-]+\.(csv|tsv|parquet|jsonl|json|arrow)"
                           r"[\s,]*$", re.I)


def _limpia(linea):
    """Línea citada sin la marca +/- del diff, las comillas y los espacios de los extremos."""
    return re.sub(r"^[+\-]\s?", "", str(linea or "").strip()).strip().strip('"').strip()


def declarado_o_motivo(c, hA, hB, tA, tB):
    """None si el formato/separador del modelo es una declaración nueva en un archivo de metadatos (se mantiene como
    "declarado"); si no, el motivo para descartarlo."""
    archivo = str(c.get("archivo") or "")
    if archivo not in set(hA.get("meta") or []) | set(hB.get("meta") or []):
        return f"el inventario no midió ningún cambio de {c['elemento']} y la cita no es de un archivo de metadatos"
    ev = _limpia(c.get("evidencia"))
    if not ev or RE_NO_DECLARA.search(ev):
        return (f"el inventario no midió ningún cambio de {c['elemento']} y la cita habla de .gitignore, de un script "
                "o es una lista de archivos: no declara el formato del dataset")
    if ev in (tA.get(archivo) or "") and ev in (tB.get(archivo) or ""):
        # (4-dic, P01) el valor declarado ya estaba en A: las líneas nuevas solo repiten la declaración para archivos
        # nuevos (p. ej. entradas `distribution` del croissant de tablas nuevas). Posible diferencia derivada: a revisar.
        return (f"posible diferencia derivada (a revisar): lo declarado ({ev[:80]}) ya estaba en A y en B; las líneas "
                "nuevas acompañan a archivos nuevos, no a un cambio de formato declarado")
    return None


class FormatoSeparadorMedidos(Regla):
    """Formato y separador: medidos (inventario), declarados en metadatos (v0.1) o descartados."""
    nombre = "formato_separador_medidos"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA (18-nov): formato y separador se miden en el inventario. Si el modelo los reporta y el inventario no
        # vio ningún cambio, antes se descartaban. (4-dic, v0.1) "Formato o separador solo declarado en la tarjeta,
        # sin cambiar los archivos -> C100": si la cita es una declaración nueva en un archivo de metadatos, se mantiene
        # con subtipo "declarado" (la regla de derivadas de Finalizar decide C100 o no cuenta); si no, se descarta.
        # Field delimiter (18-nov): separador declarado en el texto y separador decimal. Un separador
        # declarado que cambia también sostiene un "separador" del modelo.
        ctx.sep_extra = regla_separador_extra(ctx.par, ctx.hA, ctx.hB)
        medidos = {c["elemento"] for c in ctx.cambios_inv}
        if any(c.get("subtipo") == "declarado" for c in ctx.sep_extra):
            medidos.add("separador")
        sin_medir = [c for c in ctx.cambios_llm if c["elemento"] in ("formato", "separador")
                     and c["elemento"] not in medidos]
        descartados = []
        if sin_medir:
            tA, tB = textos_meta(ctx.par, "A", ctx.hA), textos_meta(ctx.par, "B", ctx.hB)
            for c in sin_medir:
                motivo = declarado_o_motivo(c, ctx.hA, ctx.hB, tA, tB)
                if motivo:
                    c["motivo"] = motivo
                    descartados.append(c)
                else:
                    c["subtipo"] = "declarado"
        ctx.descartados_medidos = descartados
        return ctx
