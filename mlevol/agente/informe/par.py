"""Informe .md de cada par (taxonomía v0.1)."""

from agente.config import COD, ELEMENTOS, TAXONOMIA
from agente.taxonomia import CODIGOS_AGENTE, NOMBRE, SIN_CODIGO, cuenta, nombre_codigo, ruta_codigo


def _celda(x, n=160):
    if x is None:
        return "—"
    s = str(x).replace("\n", " ").replace("|", "\\|")
    return s if len(s) <= n else s[:n] + "…"


def linea_datos_par(dp):
    """(8-dic) Fecha de cada versión, días y commits: datos del par que no cuentan como diferencia. None si no hay."""
    if not dp:
        return None
    partes = []
    if dp.get("fecha_version_A") or dp.get("fecha_version_B"):
        dias = dp.get("dias_entre")
        partes.append(f"versión A del {dp.get('fecha_version_A') or '—'}, B del {dp.get('fecha_version_B') or '—'}"
                      + (f" ({dias} días)" if dias is not None else ""))
    if dp.get("commits_A") is not None or dp.get("commits_B") is not None:
        entre = dp.get("commits_entre")
        partes.append(f"commits hasta cada versión {dp.get('commits_A', '—')} → {dp.get('commits_B', '—')}"
                      + (f" ({entre:+d})" if isinstance(entre, int) else ""))
    if not partes:
        return None
    return "Datos del par (no cuentan como diferencia, decisión del 8-dic): " + "; ".join(partes) + "."


def informe_par(r):
    """Texto del informe .md de un par a partir de su resultado (el mismo dict que el .json)."""
    L = [f"# {r['par']} · {r['repo']}", "",
         f"Versión A: `{r['version_A']}` ({r['sha_A'][:7]}) → versión B: `{r['version_B']}` ({r['sha_B'][:7]})"]
    dp = linea_datos_par(r.get("datos_par"))
    if dp:
        L.append(dp)
    L += [f"Modelo: {r['modelo'] or 'ninguno (solo inventario)'}", ""]
    cambios = r["cambios_c100"]
    como = TAXONOMIA["como"]
    # 1. Resumen por código de la taxonomía v0.1
    L += [f"## Resumen según la {TAXONOMIA['esquema']}", "",
          f"{TAXONOMIA['documento']}. Solo los códigos que puede dar el agente; los de los datos (C2xx–C5xx) los da la "
          "herramienta de Joan.", "",
          "| Código | ¿Cambia? | Qué cambia | Cómo lo obtiene el agente |", "|---|---|---|---|"]
    for cod in CODIGOS_AGENTE:
        cs = [c for c in cambios if c.get("codigo") == cod and cuenta(c)]
        if cod == COD["sin_decidir"] and not cs:
            continue
        L.append(f"| {nombre_codigo(cod)} | {'**sí**' if cs else 'no'} | "
                 f"{_celda('; '.join(str(c.get('descripcion')) for c in cs), 200) if cs else '—'} | {como.get(cod, '')} |")
    notas_v = (r.get("fragmentacion") or {}).get("vertical") or []
    L.append(f"| {nombre_codigo(COD['vertical'])} | {'anotado (no sale)' if notas_v else 'no'} | "
             f"{_celda('; '.join(notas_v), 200) if notas_v else '—'} | {como.get(COD['vertical'], '')} |")
    no_cuentan = [c for c in cambios if not cuenta(c)]
    if no_cuentan:
        L += ["", "### Detectado pero no cuenta", "",
              "| Código | Elemento | Qué cambia | Por qué no cuenta |", "|---|---|---|---|"]
        for c in no_cuentan:
            L.append(f"| {c.get('codigo', SIN_CODIGO)} | {c['elemento']} | {_celda(c.get('descripcion'), 160)} | "
                     f"{_celda(c.get('interes'), 140)} |")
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
        L += [f"## Fragmentación de cada versión ({ruta_codigo('C700')})", "",
              "Tablas tabulares (CSV, TSV, Parquet, JSONL, JSON) agrupadas por columnas, según el diagrama MultiFile: "
              f"mismas columnas = una tabla repartida en archivos (horizontal, {COD['horizontal']}); columnas distintas = no se unen "
              f"(vertical, {COD['vertical']}: no sale).", ""]
        for lado in ("A", "B"):
            L.append(f"- **Versión {lado}:** " + ("; ".join(fr.get(lado) or []) or "sin archivos tabulares"))
        for nota in fr.get("vertical") or []:
            L.append(f"- {COD['vertical']} / otras columnas (no sale): {nota}")
        for nota in fr.get("nuevas") or []:
            L.append(f"- Tabla nueva o eliminada entera (no sale como {NOMBRE['C700']}): {nota}")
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
    L += ["## Cambios detectados (con su código v0.1)", ""]
    if cambios:
        L += ["| Código | Nodo (v0.1) | ¿Cuenta? | Elemento | Cambio | A | B | Evidencia | Archivo | Origen |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for c in cambios:
            L.append(f"| {c.get('codigo', SIN_CODIGO)} | {c.get('nodo', '—')} | {c.get('interes', '—')} | {c['elemento']} | "
                     f"{_celda(c.get('descripcion'))} | {_celda(c.get('valor_A'), 90)} | "
                     f"{_celda(c.get('valor_B'), 90)} | {_celda(c.get('evidencia'), 120)} | "
                     f"{_celda(c.get('archivo'), 50)} | {c.get('origen', '')} |")
        clasif = [c for c in cambios if c.get("clasificacion_motivo")]
        if clasif:
            L += ["", "### Texto libre: clasificación C000/C100 del modelo (4ª pregunta)", ""]
            for c in clasif:
                L.append(f"- **{c.get('codigo')}** {_celda(c.get('descripcion'), 120)} — {_celda(c['clasificacion_motivo'], 200)}")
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
    L += ["", "## Cambios en los archivos que no salen como código del agente (tablas nuevas o eliminadas, archivos ajenos)", ""]
    if r["otros_cambios_no_c100"]:
        for c in r["otros_cambios_no_c100"]:
            L.append(f"- **{c['tipo']}** ({c.get('origen', '')}): {_celda(c.get('descripcion'), 300)}")
    else:
        L.append("Ninguno.")
    return "\n".join(L) + "\n"
