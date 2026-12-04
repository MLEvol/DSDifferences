"""Evaluación contra la revisión manual (referencia_c100.csv) -> resultados/evaluacion.md."""

import csv
import json
import logging
import re
import sys
from collections import Counter, defaultdict

from agente import config
from agente.config import CITA, COD, ELEMENTOS, FRAGMENTOS, OTROS, REORG
from agente.informe.par import _celda
from agente.taxonomia import CODIGOS_AGENTE, ETIQUETAS, LEROBOT, NOMBRE_ETIQUETA, cuenta, nombre_codigo

log = logging.getLogger("agente_c100")


def origen_grupo_a(origenes):
    """Origen de una fila del grupo A (23-nov) a partir del origen de los cambios del agente con ese elemento:
    "regla" (regla o inventario, sin modelo), "modelo", "ambos" o "—" si no lo encontró."""
    o = {"regla" if x in ("regla", "inventario") else x for x in origenes if x}
    if not o:
        return "—"
    if "ambos" in o or {"regla", "modelo"} <= o:
        return "ambos"
    return o.pop() if len(o) == 1 else "ambos"


def _codigos(cambios, todos=False):
    """Códigos v0.1 de unos cambios: los que cuentan; con todos=True, también los que no (entre paréntesis)."""
    cs = list(cambios)
    si = sorted({c.get("codigo") for c in cs if cuenta(c)})
    no = sorted({str(c.get("codigo")) for c in cs if not cuenta(c)}) if todos else []
    return ", ".join(si + [f"({x})" for x in no]) or "—"


RE_IGNORADA = re.compile(r"^(.+?): \d+% de sus filas están en (.+?) -> se ignora")


def tablas_vistas_por_fragmentacion(r):
    """(23-nov) Lo que ve la regla de fragmentación de las tablas nuevas o eliminadas de un par, leído del
    resultado (sin cambiar los P*.json): "tabla solo en A/B" (otras columnas o sin tabulares en la otra
    versión), filas nuevas o eliminadas (FRAGMENTOS) y las tablas que se ignoran en una sola versión porque
    todas sus filas están en otra tabla (P09: subconjuntos de "overall" que se quitan o se añaden).
    Lee las notas de texto del resumen de fragmentación: si cambia su redacción, hay que cambiar esto."""
    frag = r.get("fragmentacion") or {}
    vistas = [x for x in frag.get("vertical", []) if x.startswith("tabla solo en")]
    vistas += list(frag.get("nuevas", []))
    vistas += [c["descripcion"] for c in r["cambios_c100"] if c["elemento"] == FRAGMENTOS]
    ignoradas = {lado: {m.group(1): m.group(2) for m in map(RE_IGNORADA.match, frag.get(lado, [])) if m}
                 for lado in ("A", "B")}
    # Cuenta como vista aunque después se ignore: la métrica mide si se reconoce, no qué se decide (23-nov, P09)
    partes, destinos = [], []
    for lado, otro in (("A", "B"), ("B", "A")):
        solo = sorted(set(ignoradas[lado]) - set(ignoradas[otro]))
        if solo:
            partes.append(f"{len(solo)} tabla{'s' if len(solo) != 1 else ''} solo en {lado}")
            for t in solo:
                if ignoradas[lado][t] not in destinos:
                    destinos.append(ignoradas[lado][t])
    if partes:
        vistas.append("vista por la fragmentación; se ignora por filas repetidas (diagrama MultiFile): "
                      f"{', '.join(partes)} (sus filas están en {', '.join(destinos)})")
    return vistas


# ================================================================================
# 5. EVALUAR contra la revisión manual
# ================================================================================
def evaluar():
    """Compara resultados/P*.json con referencia_c100.csv y escribe resultados/evaluacion.md."""
    ref = defaultdict(list)
    with open(config.REFERENCIA_CSV, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            ref[r["par"]].append(r)
    resultados = sorted(config.RESULTADOS.glob("P[0-9][0-9].json"))
    if not resultados:
        sys.exit("No hay resultados todavía: corre primero 'analizar'.")

    M, F, H, V, FA = COD["externa"], COD["interna"], COD["horizontal"], COD["vertical"], COD["filas_anadidas"]
    U = COD["ubicacion"]
    L = [f"# Evaluación del agente (taxonomía v0.1) contra la revisión manual", "",
         f"{config.TAXONOMIA['documento']}. El agente da la información relacionada ({nombre_codigo(M)}, "
         f"{nombre_codigo(F)}) y el almacenamiento ({U}, {COD['formato_tipo']}, {COD['formato_config']}, {H}; {V} se anota y "
         "no sale). Criterios: criterios_taxonomia_v01.md y docs/decisiones/04dic-taxonomia-v01.md.", "",
         f"Referencia: las {sum(len(v) for v in ref.values())} filas de la hoja Cambios que revisamos como C100 en el esquema "
         "del 20-nov, clasificadas en grupos (ver revision_C100.md). Los grupos son los de entonces; la columna "
         "\"Código v0.1\" dice qué código da ahora el agente.",
         "- **A**: encajan en un elemento de la definición → el agente debería encontrarlas.",
         f"- **B**: otra información que describe el dataset. En la v0.1 no hay lista cerrada (P4): todo es {M} o {F}. "
         f"El texto libre lo clasifica el modelo (4ª pregunta); sin modelo queda {COD['sin_decidir']}. Lo derivado "
         "(tamaños, contadores) no cuenta (P2).",
         f"- **D**: reorganización de archivos → {U} si solo cambian de nombre o de carpeta, {H} si las filas se reparten de "
         "otra forma; si solo toca archivos no tabulares (PDF, vídeos), no cuenta (P1).",
         f"- **E**: archivo ajeno al dataset → no sale (sin cambio).",
         f"- **C**: tablas nuevas o eliminadas → diagrama MultiFile: **no salen como {H}**. Con otras columnas no se unen "
         f"(✗); con las mismas columnas se unen a la tabla y lo nuevo son filas ({FA}, de Joan). Se mide si el agente las "
         f"reconoce, si se ven en la cabecera YAML y si no salen como {H}.",
         f"- **Regla de derivadas (4-dic):** lo declarado en la tarjeta (split, configs, formato o separador) es {F} solo si "
         "los archivos no cambian; si refleja un cambio real que ya sale, no cuenta (P2).", ""]
    tot = Counter()
    filas_tabla, extras_lista, detalle_a, detalle_c, detalle_d = [], [], [], [], []
    etiquetas_por_par, por_categoria, detalle_b = [], defaultdict(list), []
    por_nodo = defaultdict(list)
    pendientes_nodo = defaultdict(set)
    for p in resultados:
        r = json.loads(p.read_text(encoding="utf-8"))
        par = r["par"]
        refs = ref.get(par, [])
        elems_agente = {c["elemento"] for c in r["cambios_c100"]}
        tipos_agente = Counter(c["tipo"] for c in r["otros_cambios_no_c100"])
        n_otros_agente = sum(1 for c in r["cambios_c100"] if c["elemento"] in [OTROS, CITA] + ETIQUETAS)
        for c in r["cambios_c100"]:
            nodo = c.get("codigo") if cuenta(c) else "no cuenta"
            por_nodo[nodo].append(par)
            if str(c.get("interes", "")).startswith("pendiente"):
                pendientes_nodo[nodo].add(par)
        es_cab = lambda c: c.get("de_cabecera") or str(c.get("evidencia", "")).startswith("cabecera YAML")
        de_cabecera = [c for c in r["cambios_c100"] if c["elemento"] in ETIQUETAS or es_cab(c)]
        for c in de_cabecera:
            por_categoria[c["elemento"]].append(par)
            etiquetas_por_par.append(f"| {par} | {c['elemento']} | {_celda(c.get('regla') if c.get('de_cabecera') else c.get('descripcion'), 200)} |")

        ref_a = [x for x in refs if x["grupo"] == "A"]
        a_ok = [x for x in ref_a if x["elemento"] in elems_agente]
        for x in ref_a:
            ok = x["elemento"] in elems_agente
            del_agente = "; ".join(_celda(c.get("descripcion"), 90) for c in r["cambios_c100"]
                                   if c["elemento"] == x["elemento"]) or "—"
            cod_v01 = _codigos(c for c in r["cambios_c100"] if c["elemento"] == x["elemento"])
            origen = origen_grupo_a([c.get("origen") for c in r["cambios_c100"] if c["elemento"] == x["elemento"]])
            tot["a_reglas"] += 1 if origen in ("regla", "ambos") else 0
            detalle_a.append(f"| {par} | {x['fila']} | {x['elemento']} | {_celda(x['descripcion'], 90)} | "
                             f"{'sí' if ok else '**no**'} | {origen} | {cod_v01} | {del_agente} |")
        ref_b = [x for x in refs if x["grupo"] == "B"]
        ref_c = [x for x in refs if x["grupo"] == "C"]
        ref_d = [x for x in refs if x["grupo"] == "D"]
        ref_e = [x for x in refs if x["grupo"] == "E"]
        # (23-nov) cuenta también lo que ve la regla de fragmentación, además de tablas_nuevas_o_eliminadas
        # (del modelo o del inventario): sin modelo, P01, P07 y P11 solo se contaban si lo decía el modelo
        frag_c = tablas_vistas_por_fragmentacion(r) if ref_c else []
        c_ok = sum(1 for x in ref_c if tipos_agente.get(x["elemento"]) or frag_c)
        tot["c_frag"] += len(ref_c) if frag_c else 0
        for x in ref_c:
            otros_c = "; ".join(_celda(c.get("descripcion"), 70) + f" ({c.get('origen', '')})"
                                for c in r["otros_cambios_no_c100"] if c["tipo"] == x["elemento"]) or "—"
            detalle_c.append(f"| {par} | {x['fila']} | {_celda(x['descripcion'], 60)} | "
                             f"{'sí' if (tipos_agente.get(x['elemento']) or frag_c) else '**no**'} | "
                             f"{_celda('; '.join(frag_c), 160) if frag_c else '—'} | {otros_c} |")
        cab_c = elems_agente & {"configuraciones", "split"}
        c_cab = len(ref_c) if (ref_c and any(c["elemento"] in cab_c and es_cab(c) for c in r["cambios_c100"])) else 0
        tot["c_cab"] += c_cab
        # (21-nov) propuesta: el grupo C no sale como fragmentación (otras columnas: ✗; mismas columnas: filas nuevas)
        c_firme = any(c["elemento"] == REORG and c.get("codigo") == H and cuenta(c) for c in r["cambios_c100"])
        tot["c_no_sale"] += len(ref_c) if (ref_c and not c_firme) else 0
        de_b = [c for c in r["cambios_c100"] if c["elemento"] in [OTROS, CITA] + ETIQUETAS + LEROBOT]
        for x in ref_b:
            hallado = "; ".join(sorted({c["elemento"] for c in de_b}))
            detalle_b.append(f"| {x.get('subtipo', '') or '—'} | {x['fila']} | {par} | {_celda(x['descripcion'], 70)} | "
                             f"{hallado or '**nada**'} | {_codigos(de_b)} |")
        d_ok = len(ref_d) if (ref_d and REORG in elems_agente) else 0
        for x in ref_d:
            detalle_d.append(f"| {par} | {x['fila']} | {_celda(x['descripcion'], 80)} | "
                             f"{'sí' if REORG in elems_agente else '**no**'} | "
                             f"{_codigos((c for c in r['cambios_c100'] if c['elemento'] == REORG), todos=True)} |")
        e_ok = sum(1 for x in ref_e if tipos_agente.get(x["elemento"]))
        if REORG in elems_agente and not ref_d:
            for c in r["cambios_c100"]:
                if c["elemento"] == REORG:
                    extras_lista.append(f"| {par} | {REORG} | {_celda(c.get('descripcion'), 140)} | "
                                        f"{_celda(c.get('evidencia'), 100)} | {c.get('origen', '')} |")
        extras = sorted(e for e in elems_agente if e in ELEMENTOS and e not in {x["elemento"] for x in ref_a})
        for e in extras:
            for c in r["cambios_c100"]:
                if c["elemento"] == e:
                    extras_lista.append(f"| {par} | {e} | {_celda(c.get('descripcion'), 140)} | "
                                        f"{_celda(c.get('evidencia'), 100)} | {c.get('origen', '')} |")
        tot["a_ref"] += len(ref_a); tot["a_ok"] += len(a_ok)
        tot["b_ref"] += len(ref_b); tot["b_ag"] += n_otros_agente
        # por par: ¿hay cambios del grupo B en la revisión manual y los detecta el agente?
        if ref_b:
            tot["b_pares_ref"] += 1
            tot["b_pares_ok"] += 1 if n_otros_agente else 0
        elif n_otros_agente:
            tot["b_pares_extra"] += 1
        tot["c_ref"] += len(ref_c); tot["c_ok"] += c_ok
        tot["d_ref"] += len(ref_d); tot["d_ok"] += d_ok
        tot["e_ref"] += len(ref_e); tot["e_ok"] += e_ok
        extras_par = extras + ([REORG] if REORG in elems_agente and not ref_d else [])
        tot["extras"] += len(extras_par); tot["pares"] += 1
        filas_tabla.append(f"| {par} | {len(a_ok)}/{len(ref_a)} | {d_ok}/{len(ref_d)} | {len(ref_b)} | {n_otros_agente} | "
                           f"{c_ok}/{len(ref_c)} | {e_ok}/{len(ref_e)} | {', '.join(extras_par) or '—'} | "
                           f"{r['modelo'] or 'ninguno'} |")

    L += [f"## Resumen ({tot['pares']} pares analizados)", "",
          f"- **Grupo A encontrado:** {tot['a_ok']} de {tot['a_ref']}",
          f"- **Grupo A con respaldo de reglas en esta corrida:** {tot['a_reglas']} de {tot['a_ref']} "
          f"(el piso sin modelo se mide con --backend ninguno)",
          f"- **Grupo B:** {tot['b_ref']} filas en la revisión manual; el agente reportó {tot['b_ag']} cambios de otros metadatos (otros_metadatos y campos de la cabecera YAML) "
          f"(el agente cuenta un registro por archivo; la revisión manual, uno por tema)",
          f"- **Grupo B por par:** {tot['b_pares_ok']} de {tot['b_pares_ref']} pares con cambios B en la revisión manual "
          f"también los tienen en el agente; en {tot['b_pares_extra']} pares sin cambios B manuales el agente sí reporta alguno",
          f"- **Grupo D reconocido (reorganizacion; código v0.1 en el detalle del grupo D):** {tot['d_ok']} de {tot['d_ref']}",
          f"- **Grupo E dejado fuera:** {tot['e_ok']} de {tot['e_ref']}",
          f"- **Grupo C reconocido (tablas nuevas o eliminadas):** {tot['c_ok']} de {tot['c_ref']} "
          f"(las ve la regla de fragmentación: {tot['c_frag']} de {tot['c_ref']}; ver el detalle del grupo C)",
          f"- **Grupo C que no sale como {H} (propuesta del 21-nov):** {tot['c_no_sale']} de {tot['c_ref']}",
          f"- **Grupo C que también se ve en la cabecera YAML (configuraciones o splits nuevos):** {tot['c_cab']} de {tot['c_ref']}",
          f"- **Metadatos de las notas de Alberto (reglas de la cabecera YAML y modalidad):** "
          + (", ".join(f"{k} en {len(v)} pares" for k, v in sorted(por_categoria.items())) or "ninguno"),
          f"- **Elementos de la definición o reorganizaciones que el agente reporta y no están en la revisión manual:** {tot['extras']} (revisar a mano: "
          f"pueden ser hallazgos nuevos o errores del agente)", "",
          "## Por par", "",
          f"| Par | Grupo A | Grupo D (reorganización) | B (manual) | otros metadatos (agente) | Grupo C reconocido | Grupo E fuera | Extras | Modelo |",
          "|---|---|---|---|---|---|---|---|---|", *filas_tabla, ""]
    L += ["## Cambios por código de la taxonomía v0.1", "",
          "Cuántos cambios de cada código reporta el agente y en qué pares (\"no cuenta\": derivados, no tabulares, "
          "filas de Joan y lo que el agente anota sin código).", "",
          "| Código | Cambios | Pares |", "|---|---|---|"]
    for cod in CODIGOS_AGENTE + ["no cuenta"]:
        ps = por_nodo.get(cod, [])
        pend = sorted(pendientes_nodo.get(cod, set()))
        nota = f" (pendientes de confirmar: {', '.join(pend)})" if pend else ""
        L.append(f"| {nombre_codigo(cod)} | {len(ps)} | {', '.join(sorted(set(ps))) or '—'}{nota} |")
    for cod in sorted(n for n in por_nodo if n not in CODIGOS_AGENTE + ["no cuenta"]):
        ps = por_nodo[cod]
        L.append(f"| {cod} | {len(ps)} | {', '.join(sorted(set(ps)))} |")
    L.append("")
    if detalle_a:
        L += ["## Detalle del grupo A", "",
              "Coincidencia por elemento: revisar que lo que reporta el agente sea el mismo cambio.", "",
              "Origen: **regla** (reglas o inventario, sin modelo), **modelo** (solo el modelo) o **ambos**.", "",
              "| Par | Fila Excel | Elemento | Cambio (manual) | ¿Lo encontró? | Origen | Código v0.1 | Lo que reporta el agente |",
              "|---|---|---|---|---|---|---|---|", *detalle_a, ""]
    if detalle_d:
        L += ["## Detalle del grupo D", "",
              "Reorganización de archivos: código v0.1 de lo que reporta el agente (entre paréntesis, lo que no cuenta).", "",
              "| Par | Fila Excel | Cambio (manual) | ¿Reconocido? | Código v0.1 |", "|---|---|---|---|---|",
              *detalle_d, ""]
    if detalle_c:
        L += ["## Detalle del grupo C", "",
              "Tablas nuevas o eliminadas: una fila cuenta como reconocida si la regla de fragmentación las ve "
              "(tabla solo en A o en B, filas nuevas o eliminadas, o tablas que se ignoran en una sola versión "
              "porque todas sus filas están en otra) o si hay un tablas_nuevas_o_eliminadas del modelo o del inventario.", "",
              "| Par | Fila Excel | Cambio (manual) | ¿Reconocido? | Regla de fragmentación | tablas_nuevas_o_eliminadas (origen) |",
              "|---|---|---|---|---|---|", *detalle_c, ""]
    if etiquetas_por_par:
        L += ["## Metadatos de las notas de Alberto (reglas sin modelo, 15-nov)", "",
              "Campos de la cabecera YAML del README (los mismos que muestra MLassetSelection) y modalidad de los datos. "
              "Nombre en las notas de Alberto: " + "; ".join(f"{k} = {v}" for k, v in NOMBRE_ETIQUETA.items()) + ".", "",
              "| Par | Categoría | Cambio |", "|---|---|---|", *etiquetas_por_par, ""]
    if detalle_b:
        L += [f"## Grupo B por subtipo (v0.1: {M} o {F})", "",
              "Qué reporta el agente en el par de cada fila. Es por par, no por fila: sirve para ver qué subtipos "
              "se le escapan.", "",
              "| Subtipo | Fila Excel | Par | Cambio (manual) | Lo que reporta el agente en ese par | Códigos v0.1 en ese par |",
              "|---|---|---|---|---|---|", *sorted(detalle_b), ""]
    if extras_lista:
        L += ["## Elementos extra a revisar", "", "| Par | Elemento | Lo que reporta el agente | Evidencia | Origen |",
              "|---|---|---|---|---|", *extras_lista, ""]
    salida = config.RESULTADOS / "evaluacion.md"
    salida.write_text("\n".join(L), encoding="utf-8")
    log.info("\n".join(L[:20]))
    log.info(f"\n-> {salida}")
