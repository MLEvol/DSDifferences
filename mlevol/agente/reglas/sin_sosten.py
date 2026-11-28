"""Regla (16-nov, P20): split y temporal que SOLO da el modelo necesitan algo en los archivos que los sostenga."""

import re

from agente.reglas.base import Contexto, Regla


class SplitTemporalSinSosten(Regla):
    """Marca como sin sostén los split y temporal solo del modelo (se quitan en DescartarSinSosten)."""
    nombre = "split_temporal_sin_sosten"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA (16-nov): split y temporal que SOLO da el modelo necesitan algo en los archivos que los
        # sostenga (en P20 el modelo llamó "split" a la tabla de ramas del README y "temporal" a que haya
        # más episodios y horas con los mismos 20 fps).
        # - split: la cabecera YAML cambia configuraciones o splits, o la cita o el archivo hablan de
        #   particiones (train, test, validation, dev, split, partición, fold).
        # - temporal: la cita tiene un año o una fecha. Las frecuencias ya las compara regla_temporal;
        #   si esa regla no vio cambio, una frecuencia en la cita no basta.
        cambios = ctx.cambios
        hay_particion_yaml = any(c["elemento"] in ("configuraciones", "split") and
                                 (c.get("de_cabecera") or str(c.get("evidencia", "")).startswith("cabecera YAML"))
                                 for c in cambios)
        palabras_particion = re.compile(r"\b(train\w*|test\w*|valid\w*|dev|eval|splits?|partici\w*|folds?)\b", re.I)
        fecha = re.compile(r"\b(19|20)\d{2}\b|\b(january|february|march|april|june|july|august|september|october|november|december)\b|"
                           r"\b(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\b", re.I)
        sin_sosten = []
        for c in cambios:
            if c.get("origen") != "modelo":
                continue
            cita = f"{c.get('evidencia') or ''} {c.get('archivo') or ''}"
            if c["elemento"] == "split" and not hay_particion_yaml and not palabras_particion.search(cita):
                c["motivo"] = ("split solo del modelo, sin cambio de configuraciones o splits en la cabecera YAML "
                               "y sin texto de particiones en la cita")
                sin_sosten.append(c)
            elif c["elemento"] == "temporal" and not fecha.search(str(c.get("evidencia") or "")):
                c["motivo"] = ("temporal solo del modelo: la regla temporal no ve cambio de fechas ni de frecuencia "
                               "y la cita no tiene ninguna fecha")
                sin_sosten.append(c)
        ctx.sin_sosten = sin_sosten
        return ctx
