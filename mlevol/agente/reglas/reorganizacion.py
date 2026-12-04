"""Reorganización de archivos (grupo D): re-sharding y reagrupación (C710), renombrados (C610); lo no tabular no cuenta (P1)."""

import logging
import re
from collections import Counter, defaultdict

from agente.config import REORG
from agente.util import carpeta, extension, raiz_nombre
from agente.reglas.base import Contexto, Regla
from agente.taxonomia import es_tabular

log = logging.getLogger("agente_c100")


def regla_reorganizacion(hA, hB):
    """Grupo D: los mismos datos repartidos en otros archivos. Tres casos, todos medidos en la lista de
    archivos, sin modelo:
      1. re-sharding: la misma tabla en otro número de trozos (-00000-of-00009 -> -of-00006);
      2. renombrados: un archivo que solo está en A y otro que solo está en B con el mismo
         contenido (mismo hash);
      3. reagrupación: muchos archivos de una extensión desaparecen y aparecen bastantes menos
         (o al revés) con un tamaño total parecido (P19: un archivo por episodio -> pocos archivos).
    v0.1 (4-dic): un cambio por caso. Re-sharding y reagrupación de archivos tabulares -> C710 (subtipo resharding
    o reagrupacion); renombrados tabulares -> C610 (subtipo renombrado); lo mismo con archivos no tabulares (PDF,
    vídeos…) -> subtipo no_tabular, que no cuenta (P1)."""
    partes = {"resharding": [], "renombrado": [], "reagrupacion": [], "no_tabular": []}
    explicados = set()
    patron_trozo = re.compile(r"[-_]\d{5}[-_]of[-_]\d{5}", re.I)
    def trozos(h):
        g = defaultdict(set)
        for a in h["datos"]:
            if patron_trozo.search(a["ruta"]):
                g[(carpeta(a["ruta"]), raiz_nombre(a["ruta"]))].add(a["ruta"])
        return g
    ta, tb = trozos(hA), trozos(hB)
    reparto = [(k, len(ta[k]), len(tb[k])) for k in set(ta) & set(tb) if ta[k] != tb[k]]
    for tabular in (True, False):
        rep = [x for x in sorted(reparto) if all(es_tabular(r) for r in ta[x[0]] | tb[x[0]]) == tabular]
        if rep:
            ej = ", ".join(f"{k[0] + '/' if k[0] else ''}{k[1]}: {na} -> {nb} archivos" for k, na, nb in rep[:3])
            partes["resharding" if tabular else "no_tabular"].append(
                f"la misma tabla se reparte en otro número de archivos (re-sharding): {ej}")
    for k, _, _ in reparto:
        explicados |= ta[k] | tb[k]

    rutas_a = {a["ruta"] for a in hA["datos"]}
    rutas_b = {b["ruta"] for b in hB["datos"]}
    solo_a = [a for a in hA["datos"] if a["ruta"] not in rutas_b and a["ruta"] not in explicados]
    solo_b = [b for b in hB["datos"] if b["ruta"] not in rutas_a and b["ruta"] not in explicados]

    # Renombrados: el mismo contenido (mismo hash) en otra ruta. Se mira en TODOS los archivos,
    # no solo en los que existen en una sola versión: en P20 se insertan 10 archivos en medio y
    # file-007 pasa a llamarse file-008, file-008 pasa a file-009, etc. Las rutas existen en las
    # dos versiones, pero con otro contenido. Solo se usa el hash: el tamaño coincide por casualidad
    # (P08). Las cachés anteriores al 12-nov no tienen hash: hay que recolectar con --forzar.
    datos_a = [a for a in hA["datos"] if a["ruta"] not in explicados]
    datos_b = [b for b in hB["datos"] if b["ruta"] not in explicados]
    if (datos_a or datos_b) and not any(x.get("id") for x in datos_a + datos_b):
        log.info("    AVISO: la caché no tiene el hash de los archivos; para detectar renombrados "
              "vuelve a recolectar con --forzar")
    cuenta_a = Counter(a.get("id") for a in datos_a if a.get("id"))
    cuenta_b = Counter(b.get("id") for b in datos_b if b.get("id"))
    ruta_b = {b["id"]: b["ruta"] for b in datos_b if b.get("id") and cuenta_b[b["id"]] == 1}
    renombrados = [(a["ruta"], ruta_b[a["id"]]) for a in datos_a
                   if a.get("id") and cuenta_a[a["id"]] == 1 and a["id"] in ruta_b
                   and ruta_b[a["id"]] != a["ruta"]]
    for tabular in (True, False):
        ren = [x for x in renombrados if es_tabular(x[0]) == tabular]
        if ren:
            ej = ren[0]
            partes["renombrado" if tabular else "no_tabular"].append(
                f"{len(ren)} archivos de datos cambian de nombre sin cambiar de contenido (p. ej. {ej[0]} -> {ej[1]})")
    if renombrados:
        hechos = {x for par_r in renombrados for x in par_r}
        solo_a = [a for a in solo_a if a["ruta"] not in hechos]
        solo_b = [b for b in solo_b if b["ruta"] not in hechos]

    for ext in sorted({extension(a["ruta"]) for a in solo_a} | {extension(b["ruta"]) for b in solo_b}):
        va = [a for a in solo_a if extension(a["ruta"]) == ext]
        vb = [b for b in solo_b if extension(b["ruta"]) == ext]
        na, nb = len(va), len(vb)
        if not (na and nb) or max(na, nb) < 5 or min(na, nb) * 2 > max(na, nb):
            continue
        sa, sb = sum(a.get("tam") or 0 for a in va), sum(b.get("tam") or 0 for b in vb)
        if sa and sb and 0.5 <= sb / sa <= 2:
            partes["reagrupacion" if es_tabular("x" + ext) else "no_tabular"].append(
                f"los datos {ext} de {na} archivos pasan a {nb} archivos "
                f"(tamaño total {sa / 1e6:.1f} MB -> {sb / 1e6:.1f} MB)")
    salida = []
    for sub, ps in partes.items():
        if ps:
            salida.append({
                "elemento": REORG, "subtipo": sub,
                "descripcion": {"no_tabular": "Archivos no tabulares reorganizados (no cuenta, P1): ",
                                "renombrado": "Los mismos archivos de datos cambian de nombre o de carpeta (C610): "
                                }.get(sub, "Los mismos datos se reparten en otros archivos (C710): ") + "; ".join(ps),
                "valor_A": None, "valor_B": None,
                "evidencia": "lista de archivos del repositorio",
                "archivo": "(inventario)",
                "origen": "regla",
            })
    return salida


class ReglaReorganizacion(Regla):
    """Reorganización de archivos (grupo D): C610/C710; se une con la "reorganizacion_archivos" del modelo."""
    nombre = "reorganizacion"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA: reorganización de archivos (grupo D): C610 o C710 (v0.1). Si el modelo también la vio como
        # "fuera de C100", se marca "ambos" y se quita de fuera. Si solo la ve el modelo, queda sin código
        # ("pendiente"): la regla es la que distingue renombrar (C610) de repartir (C710).
        cambios, no_c100 = ctx.cambios, ctx.no_c100
        reorg = regla_reorganizacion(ctx.hA, ctx.hB)
        del_modelo = [c for c in no_c100 if c["tipo"] == "reorganizacion_archivos"]
        for c in del_modelo:
            no_c100.remove(c)
        if reorg:
            if del_modelo:
                for c in reorg:
                    c["origen"] = "ambos"
            cambios.extend(reorg)
        elif del_modelo:
            cambios.append({"elemento": REORG, "descripcion": del_modelo[0].get("descripcion"),
                            "valor_A": None, "valor_B": None, "evidencia": del_modelo[0].get("evidencia"),
                            "archivo": del_modelo[0].get("archivo"), "origen": "modelo"})
        return ctx
