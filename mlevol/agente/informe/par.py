"""Informe .md de cada par."""

from agente.config import COD, CODIGO, ELEMENTOS
from agente.taxonomia import ARBOL, C120, CONFIGS, FILAS_ANADIDAS, FUERA_ESQUEMA


def _celda(x, n=160):
    if x is None:
        return "—"
    s = str(x).replace("\n", " ").replace("|", "\\|")
    return s if len(s) <= n else s[:n] + "…"


def informe_par(r):
    """Texto del informe .md de un par a partir de su resultado (el mismo dict que el .json)."""
    L = [f"# {r['par']} · {r['repo']}", "",
         f"Versión A: `{r['version_A']}` ({r['sha_A'][:7]}) → versión B: `{r['version_B']}` ({r['sha_B'][:7]})",
         f"Modelo: {r['modelo'] or 'ninguno (solo inventario)'}", ""]
    cambios = r["cambios_c100"]
    # 1. Resumen por nodo del esquema
    L += [f"## Resumen según la taxonomía del 20-nov: Dataset metadata ({COD['metadatos']}) y Fragmentation ({COD['fragmentacion']})", "",
          "| Nodo | ¿Cambia? | Qué cambia | Cómo lo obtiene el agente |", "|---|---|---|---|"]
    notas_c120 = (r.get("fragmentacion") or {}).get(COD["vertical"]) or []
    for nodo, como in ARBOL:
        cs = [c for c in cambios if c.get("nodo") == nodo]
        if nodo == C120 and notas_c120:
            L.append(f"| {nodo} | anotado (no sale) | {_celda('; '.join(notas_c120), 200)} | {como} |")
            continue
        L.append(f"| {nodo} | {'**sí**' if cs else 'no'} | "
                 f"{_celda('; '.join(str(c.get('descripcion')) for c in cs), 200) if cs else '—'} | {como} |")
    for nodo, como in ((FILAS_ANADIDAS, "regla de fragmentación: la misma tabla con más o menos archivos"),
                       (CONFIGS, "cabecera YAML (`configs`); se clasifica con la fragmentación"),
                       (FUERA_ESQUEMA, "tareas, etiquetas, nombre, columnas declaradas, acceso y texto: no salen")):
        cs = [c for c in cambios if c.get("nodo") == nodo]
        if cs:
            texto = "; ".join(f"{c['elemento']}: {c.get('descripcion')}" for c in cs)
            marca = ("detectado (no sale)" if nodo in (FUERA_ESQUEMA, FILAS_ANADIDAS)
                     or all(str(c.get("interes", "")).startswith("no") for c in cs) else "**sí**")
            L.append(f"| {nodo} | {marca} | {_celda(texto, 200)} | {como} |")
    sin_precisar = [c for c in cambios if c.get("nodo", "").endswith("sin precisar")]
    if sin_precisar:
        L.append(f"| Temporal characteristics › sin precisar | **sí** | "
                 f"{_celda('; '.join(str(c.get('descripcion')) for c in sin_precisar), 200)} | modelo |")
    L.append("")
    # 2. Valores por versión
    dv = r.get("datos_version") or {}
    if dv.get("A"):
        L += ["## Datos de cada versión", "", "| | Versión A | Versión B |", "|---|---|---|"]
        for k in dv["A"]:
            L.append(f"| {k} | {_celda(dv['A'].get(k), 120)} | {_celda(dv['B'].get(k), 120)} |")
        L.append("")
    fr = r.get("fragmentacion")
    if fr:
        L += [f"## Fragmentación de cada versión ({COD['fragmentacion']})", "",
              "Tablas tabulares (CSV, TSV, Parquet, JSONL, JSON) agrupadas por columnas, según el diagrama MultiFile: "
              f"mismas columnas = una tabla repartida en archivos (horizontal, {COD['horizontal']}); columnas distintas = no se unen "
              f"(vertical, {COD['vertical']}: no sale).", ""]
        for lado in ("A", "B"):
            L.append(f"- **Versión {lado}:** " + ("; ".join(fr.get(lado) or []) or "sin archivos tabulares"))
        for nota in fr.get(COD["vertical"]) or []:
            L.append(f"- {COD['vertical']} / otras columnas (no sale): {nota}")
        for nota in fr.get("nuevas") or []:
            L.append(f"- Tabla nueva o eliminada entera (no sale como {COD['fragmentacion']}): {nota}")
        if fr.get("error"):
            L.append(f"- No se pudo analizar: {fr['error']}")
        L.append("")
    if r["respuestas_A"]:
        L += ["## Respuestas a las 6 preguntas", "", "| Elemento | Versión A | Versión B |", "|---|---|---|"]
        for e in ELEMENTOS:
            a = (r["respuestas_A"] or {}).get(e) or {}
            b = (r["respuestas_B"] or {}).get(e) or {}
            L.append(f"| {e} | {_celda(a.get('valor'))} | {_celda(b.get('valor'))} |")
        L.append("")
    # 3. Cada cambio, con su nodo
    L += [f"## Cambios detectados ({COD['metadatos']} y {COD['fragmentacion']})", ""]
    if cambios:
        L += ["| Código | Nodo del esquema | ¿Interesa? | Elemento | Cambio | A | B | Evidencia | Archivo | Origen |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for c in cambios:
            L.append(f"| {c.get('codigo', CODIGO)} | {c.get('nodo', '—')} | {c.get('interes', '—')} | {c['elemento']} | "
                     f"{_celda(c.get('descripcion'))} | {_celda(c.get('valor_A'), 90)} | "
                     f"{_celda(c.get('valor_B'), 90)} | {_celda(c.get('evidencia'), 120)} | "
                     f"{_celda(c.get('archivo'), 50)} | {c.get('origen', '')} |")
    else:
        L.append("Ninguno.")
    if r.get("descartados"):
        L += ["", "## Descartados por las reglas", ""]
        for c in r["descartados"]:
            L.append(f"- **{c['elemento']}**: {_celda(c.get('descripcion'), 200)} — motivo: {c.get('motivo')}")
    ajustados = [c for c in r.get("cambios_c100", []) if c.get("ajuste")]
    if ajustados:
        L += ["", "## Valores corregidos por las reglas", ""]
        for c in ajustados:
            L.append(f"- **{c['elemento']}**: {c['ajuste']}")
    L += ["", f"## Cambios que el agente considera fuera de {COD['metadatos']} (no son metadatos)", ""]
    if r["otros_cambios_no_c100"]:
        for c in r["otros_cambios_no_c100"]:
            L.append(f"- **{c['tipo']}** ({c.get('origen', '')}): {_celda(c.get('descripcion'), 300)}")
    else:
        L.append("Ninguno.")
    return "\n".join(L) + "\n"
