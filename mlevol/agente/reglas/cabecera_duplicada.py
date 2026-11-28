"""Regla (19-nov, N01; 21-nov, P07 y P09; 23-nov, P11): lo que el modelo cita de la cabecera YAML ya lo cuentan sus reglas."""

import re

from agente.config import OTROS
from agente.recoleccion.hechos_version import lineas_cambiadas
from agente.recoleccion.metadatos import es_readme, lineas_cabecera_readme, textos_meta
from agente.reglas.base import Contexto, Regla
from agente.reglas.cabecera_yaml import _configs, _infos
from agente.util import tiene_respaldo

# (23-nov) líneas de dataset_info en la cabecera YAML: tamaño declarado de cada split
RE_DATASET_INFO = re.compile(r"\bsplits:|\bnum_bytes\b|\bnum_examples\b|\bdataset_size\b|\bdownload_size\b")


def nombres_split(h):
    """Nombres de split que declara la cabecera YAML de una versión, en `configs` y en `dataset_info`."""
    cab = h.get("cabecera") or {}
    nombres = {s for c in _configs(cab).values() for s in c["splits"]}
    return nombres | {s for c in _infos(cab).values() for s in c["filas"]}


class CabeceraDuplicada(Regla):
    """otros_metadatos y split del modelo cuya cita solo está en la cabecera YAML: se marcan sin sostén."""
    nombre = "cabecera_duplicada"

    def aplicar(self, ctx: Contexto) -> Contexto:
        par, hA, hB, cambios, sin_sosten = ctx.par, ctx.hA, ctx.hB, ctx.cambios, ctx.sin_sosten
        # REGLA (19-nov, par N01): un otros_metadatos del modelo cuya cita solo está en la cabecera YAML del
        # README sobra si las reglas de la cabecera ya reportaron sus campos (si no, se contaría dos veces).
        if any(str(c.get("evidencia", "")).startswith("cabecera YAML") or c.get("de_cabecera") for c in cambios):
            quit_l, anad_l = lineas_cambiadas(par, hA, hB)
            cab = lineas_cabecera_readme(textos_meta(par, "A", hA), textos_meta(par, "B", hB))
            en_cab, fuera_cab = [], []
            for r in set(quit_l) | set(anad_l):
                for l in quit_l.get(r, []) + anad_l.get(r, []):
                    if l.strip():
                        (en_cab if es_readme(r) and l.strip() in cab else fuera_cab).append(l)
            texto_cab, texto_resto = "\n".join(en_cab), "\n".join(fuera_cab)
            for c in cambios:
                if c.get("origen") == "modelo" and c["elemento"] == OTROS and c not in sin_sosten \
                        and tiene_respaldo(c.get("evidencia"), texto_cab) \
                        and not tiene_respaldo(c.get("evidencia"), texto_resto):
                    c["motivo"] = ("la cita solo está en la cabecera YAML del README, que ya revisan campo a campo "
                                   "las reglas de la cabecera")
                    sin_sosten.append(c)
            # (21-nov, P07 y P09) un split del modelo cuya cita son las líneas de `configs` de la cabecera es el
            # mismo cambio que las configuraciones nuevas o eliminadas, que se clasifican con la fragmentación (C100)
            if any(c["elemento"] == "configuraciones" for c in cambios):
                for c in cambios:
                    if c.get("origen") == "modelo" and c["elemento"] == "split" and c not in sin_sosten \
                            and re.search(r"config_name|data_files|path:", str(c.get("evidencia") or "")) \
                            and tiene_respaldo(c.get("evidencia"), texto_cab) \
                            and not tiene_respaldo(c.get("evidencia"), texto_resto):
                        c["motivo"] = ("la cita son las configuraciones (`configs`) de la cabecera YAML: es el mismo "
                                       "cambio que las configuraciones, que se clasifican con la fragmentación (C100)")
                        sin_sosten.append(c)
            # (23-nov, P11) un split del modelo cuya cita son líneas de `dataset_info` (splits:, num_bytes,
            # num_examples, dataset_size, download_size) es el tamaño declarado, no un split nuevo, SOLO si la
            # regla de la cabecera YAML no reportó un cambio de split en el par. Si lo reportó (P03, `pooled`), el
            # split del modelo se mantiene (además ya sale como "ambos"). Una cita de otro archivo (P04,
            # dataset_split_thresholds.json) no se toca: tiene que estar solo en la cabecera del README.
            # Además, la cabecera de B no puede declarar ningún NOMBRE de split que no estuviera en A (en configs o
            # dataset_info): en N05 el README es nuevo en B y declara train y validation dentro de una configuración
            # nueva, que la regla de la cabecera reporta como "configuraciones", no como "split".
            split_en_cabecera = any(c["elemento"] == "split" and (c.get("de_cabecera") or
                                                                  str(c.get("evidencia", "")).startswith("cabecera YAML"))
                                    for c in cambios)
            if not split_en_cabecera and not (nombres_split(hB) - nombres_split(hA)):
                for c in cambios:
                    if c.get("origen") == "modelo" and c["elemento"] == "split" and c not in sin_sosten \
                            and RE_DATASET_INFO.search(str(c.get("evidencia") or "")) \
                            and tiene_respaldo(c.get("evidencia"), texto_cab) \
                            and not tiene_respaldo(c.get("evidencia"), texto_resto):
                        c["motivo"] = ("el split citado viene de dataset_info (tamaño declarado), y la cabecera no "
                                       "declara splits nuevos")
                        sin_sosten.append(c)
        return ctx
