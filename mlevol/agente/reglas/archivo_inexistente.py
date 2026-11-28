"""Regla: (22-nov, P15) Si el archivo del cambio no existe en una versión, el valor de esa versión pasa a "—"."""

from agente.config import CITA
from agente.reglas.base import Contexto, Regla


class ArchivoInexistente(Regla):
    """(22-nov, P15) Si el archivo del cambio no existe en una versión, el valor de esa versión pasa a "—"."""
    nombre = "archivo_inexistente"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA (22-nov): si el archivo del cambio no existe en una versión, el modelo no pudo leer
        # ningún valor ahí. En P15 el LICENSE es nuevo en B y el modelo puso "CC BY 4.0" en A:
        # el valor de esa versión pasa a "—". Solo para elementos cuyo valor se lee del texto del propio
        # archivo (licencia, fuente, cita): en formato, split o separador un archivo nuevo en B sí puede
        # tener un valor legítimo en A (P07: gbb_jme.parquet es nuevo y A era .csv).
        def _rutas(h):
            rutas = {a["ruta"].lower() for a in h["inv"]["archivos"]}
            return rutas, {r.rsplit("/", 1)[-1] for r in rutas}
        rutas_v = {"A": _rutas(ctx.hA), "B": _rutas(ctx.hB)}
        for c in ctx.cambios_llm:
            if c["elemento"] not in ("licencia", "fuente", "procedencia", CITA):
                continue
            arch = str(c.get("archivo") or "").strip().lower()
            if not arch or "," in arch or arch.startswith("("):
                continue
            falta = [l for l, (rs, bases) in rutas_v.items()
                     if arch not in rs and arch.rsplit("/", 1)[-1] not in bases]
            if len(falta) != 1:
                continue
            lado = falta[0]
            if str(c.get(f"valor_{lado}") or "—").strip() not in ("", "—", "-", "null", "None"):
                c[f"valor_{lado}"] = "—"
                c["ajuste"] = f"{c.get('archivo')} no existe en {lado}: se quitó el valor que el modelo dio para {lado}"
        return ctx

