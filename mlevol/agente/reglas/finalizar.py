"""Regla final: orden de los cambios, descripción por defecto y nodo de la taxonomía de cada cambio."""

from agente.config import CITA, ELEMENTOS, FRAGMENTOS, OTROS, OTROS_ANALISIS, REORG
from agente.reglas.base import Contexto, Regla
from agente.taxonomia import ETIQUETAS, nodo_c000


class Finalizar(Regla):
    """Ordena por elemento y pone a cada cambio su código, su nodo y si interesa."""
    nombre = "finalizar"

    def aplicar(self, ctx: Contexto) -> Contexto:
        cambios = ctx.cambios
        orden = {e: i for i, e in enumerate(ELEMENTOS + [REORG, FRAGMENTOS] + ETIQUETAS + [CITA] + OTROS_ANALISIS + [OTROS])}
        cambios.sort(key=lambda c: orden.get(c["elemento"], 99))
        # Cada cambio lleva su código y su nodo del esquema del 18-nov
        for c in cambios:
            # (21-nov, N03) el modelo a veces no da descripción: se pone el archivo y la cita
            if str(c.get("descripcion") or "").strip() in ("", "None", "—", "-", "null"):
                c["descripcion"] = f"Cambio en {c.get('archivo') or 'los metadatos'}: {str(c.get('evidencia') or '')[:120]}"
            c["codigo"], c["nodo"], c["interes"] = nodo_c000(c)
        return ctx
