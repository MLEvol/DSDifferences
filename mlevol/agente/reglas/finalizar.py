"""Regla final: orden de los cambios, descripción por defecto y código v0.1 de cada cambio."""

from agente.config import CITA, ELEMENTOS, FRAGMENTOS, OTROS, OTROS_ANALISIS, REORG
from agente.reglas.base import Contexto, Regla
from agente.taxonomia import ETIQUETAS, LEROBOT, clasificar


class Finalizar(Regla):
    """Ordena por elemento y pone a cada cambio su código v0.1, su nodo y si cuenta (regla de derivadas incluida)."""
    nombre = "finalizar"

    def aplicar(self, ctx: Contexto) -> Contexto:
        cambios = ctx.cambios
        orden = {e: i for i, e in enumerate(ELEMENTOS + [REORG, FRAGMENTOS] + ETIQUETAS + LEROBOT + [CITA, "version_declarada", "fecha_declarada", "rai_croissant"]
                                            + OTROS_ANALISIS + [OTROS])}
        cambios.sort(key=lambda c: orden.get(c["elemento"], 99))
        for c in cambios:
            # (21-nov, N03) el modelo a veces no da descripción: se pone el archivo y la cita
            if str(c.get("descripcion") or "").strip() in ("", "None", "—", "-", "null"):
                c["descripcion"] = f"Cambio en {c.get('archivo') or 'los metadatos'}: {str(c.get('evidencia') or '')[:120]}"
        # código v0.1 de cada cambio; lo declarado que refleja un cambio real de archivos no cuenta (P2, 4-dic)
        ctx.fisicos = clasificar(cambios, ctx.no_c100, ctx.frag_resumen)
        return ctx
