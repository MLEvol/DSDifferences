"""Texto libre (otros_metadatos) -> C000 o C100 con la 4ª pregunta al modelo (4-dic, taxonomía v0.1).

criterios_taxonomia_v01.md: "Texto libre del README -> C000 o C100, según lo que diga (lo decide el modelo con estas
definiciones)". Sin modelo (backend ninguno, o mixto cuando el texto no cambia) el cambio queda como "C000/C100": cuenta
como información relacionada, sin decidir el subcódigo (decisión del 4-dic). Una respuesta inválida, igual.
"""

import logging

from agente.config import COD, OTROS
from agente.llm.prompts import prompt_clasificacion
from agente.recoleccion.hechos_version import lineas_cambiadas
from agente.recoleccion.metadatos import es_readme, lineas_cabecera_readme, textos_meta
from agente.reglas.base import Contexto, Regla

log = logging.getLogger("agente_c100")
MAX_LINEAS, MAX_CAR_LINEA = 12, 160


def items_a_clasificar(par, hA, hB, cambios):
    """(cambios, items) de texto libre que hay que clasificar; items es lo que se manda al modelo."""
    pendientes = [c for c in cambios if c["elemento"] == OTROS]
    if not pendientes:
        return [], []
    quitadas, anadidas = lineas_cambiadas(par, hA, hB)
    cab = lineas_cabecera_readme(textos_meta(par, "A", hA), textos_meta(par, "B", hB))
    items = []
    for i, c in enumerate(pendientes, 1):
        it = {"id": i, "archivo": c.get("archivo"), "descripcion": str(c.get("descripcion") or "")[:300],
              "valor_A": None if c.get("valor_A") is None else str(c["valor_A"])[:200],
              "valor_B": None if c.get("valor_B") is None else str(c["valor_B"])[:200],
              "evidencia": None if c.get("evidencia") is None else str(c["evidencia"])[:200]}
        # cambios de las reglas de documentos ("README.md: modificado"): unas líneas del diff para que el modelo
        # sepa qué dice el cambio (sin la cabecera YAML del README, que clasifican sus propias reglas)
        ruta = str(c.get("archivo") or "")
        if c.get("origen") == "regla" and (ruta in quitadas or ruta in anadidas):
            ls = [f"-{l.strip()}" for l in quitadas.get(ruta, []) if l.strip()] + \
                 [f"+{l.strip()}" for l in anadidas.get(ruta, []) if l.strip()]
            if es_readme(ruta):
                ls = [l for l in ls if l[1:] not in cab]
            if ls:
                it["lineas_cambiadas"] = [l[:MAX_CAR_LINEA] for l in ls[:MAX_LINEAS]]
        items.append(it)
    return pendientes, items


def aplicar_respuesta(pendientes, respuesta):
    """Pone 'clasificacion' (C000 o C100) y 'clasificacion_motivo' a cada cambio según la respuesta del modelo."""
    validos = (COD["externa"], COD["interna"])
    por_id = {}
    lista = (respuesta or {}).get("clasificacion") if isinstance(respuesta, dict) else None
    for r in lista if isinstance(lista, list) else []:
        if not isinstance(r, dict):
            continue
        try:
            i = int(r.get("id"))
        except (TypeError, ValueError):
            continue
        cod = str(r.get("codigo") or "").strip().upper()
        if cod in validos:
            por_id[i] = (cod, str(r.get("motivo") or "")[:300])
    for i, c in enumerate(pendientes, 1):
        if i in por_id:
            c["clasificacion"], c["clasificacion_motivo"] = por_id[i]
        else:
            c["clasificacion_motivo"] = "el modelo no dio un código válido (C000 o C100) para este cambio"


class ClasificarTextoLibre(Regla):
    """4ª pregunta al modelo (v0.1): cada otros_metadatos es C000 o C100. Sin modelo, queda "C000/C100"."""
    nombre = "clasificar_texto_libre"

    def aplicar(self, ctx: Contexto) -> Contexto:
        if ctx.preguntar_clasificacion is None:
            return ctx
        pendientes, items = items_a_clasificar(ctx.par, ctx.hA, ctx.hB, ctx.cambios)
        if not items:
            return ctx
        try:
            respuesta = ctx.preguntar_clasificacion(prompt_clasificacion(items))
        except Exception as e:      # el análisis sigue: quedan sin decidir
            log.info(f"  [{ctx.par}] no se pudo clasificar el texto libre: {type(e).__name__}: {e}")
            respuesta = None
        aplicar_respuesta(pendientes, respuesta)
        return ctx
