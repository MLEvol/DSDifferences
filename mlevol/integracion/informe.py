"""
Informe común por par: los códigos de Joan y los del agente C000/C100, uno al lado del otro.

Lee (solo biblioteca estándar; las columnas nuevas de develop se leen como OPCIONALES, como hace Joan en
warehouse/models/staging, para que también funcione con ejecuciones antiguas):
  - pares.csv                          los pares (par, repo, version_a, version_b…)
  - <run Fase 2>/comparison_status.csv estado de Joan; n_rows_*/n_columns_* (develop, b546a1c)
  - <run Fase 2>/change_classification.csv  códigos de Joan
  - versions.csv                       tamaño de cada versión en datos y metadatos (develop, 8bf52ff)
  - eligibility_report.csv             created_at, license, downloads (develop, ff348fd), si hubo Fase 0
  - agente/resultados/<par>.json       códigos del agente (cambios_c100[].codigo)
Los nombres de los códigos del agente salen de mlevol/taxonomia.json (taxonomía v0.1); los de Joan, de su
CODE_DESCRIPTIONS, con el nombre v0.1 al lado (son los mismos códigos: las hojas C2xx–C5xx de la v0.1, sin mapeo).
"""
import json
from pathlib import Path

from integracion import comun, formato_joan

CAMPOS = ["par", "dataset_id", "version_from", "version_to", "etiqueta_from", "etiqueta_to", "origen", "horas_entre",
          # Joan
          "estado_joan", "n_codes_joan", "codigos_joan",
          "format_from", "format_to", "n_files_from", "n_files_to", "n_files_dropped_from", "n_files_dropped_to",
          "n_rows_from", "n_rows_to", "n_columns_from", "n_columns_to", "size_bytes",
          "approx_size_bytes_from", "data_size_bytes_from", "metadata_size_bytes_from", "n_data_files_from",
          "n_metadata_files_from", "approx_size_bytes_to", "data_size_bytes_to", "metadata_size_bytes_to",
          "n_data_files_to", "n_metadata_files_to",
          "created_at", "license", "downloads", "criterio_codigo", "criterio_umbral", "umbral_base_h",
          "umbral_aplicado_h",
          # agente
          "estado_agente", "n_cambios_agente", "codigos_agente", "codigos_agente_todos", "nodos_agente",
          "texto_metadatos_cambia", "usa_modelo",
          # integración
          "aviso_json", "estado_descarga", "intentos_conexion"]
TIEMPOS = ()                      # el informe no lleva tiempos: dos ejecuciones iguales dan el mismo archivo
                                  # (los segundos de modelo van en agente/tiempos_agente*.csv e informe_comun*.json)
STATUS_OPCIONALES = ("n_rows_from", "n_rows_to", "n_columns_from", "n_columns_to", "n_files_dropped_from",
                     "n_files_dropped_to", "format_from", "format_to", "n_files_from", "n_files_to", "size_bytes")
VERSION_OPCIONALES = ("approx_size_bytes", "data_size_bytes", "metadata_size_bytes", "n_data_files", "n_metadata_files")
MUESTREO_OPCIONALES = ("created_at", "license", "downloads")


def cargar_taxonomia(ruta=None):
    """(taxonomia.json, {código: nombre}) — el mismo archivo que lee el agente; MLEVOL_TAXONOMIA para otra copia.
    Los nombres son los del documento v0.1 (C000 y C100 con su nombre corto delante)."""
    import os
    from integracion import rutas
    ruta = Path(ruta or os.environ.get("MLEVOL_TAXONOMIA") or rutas.MLEVOL / "taxonomia.json")
    datos, nombres = formato_joan.cargar_taxonomia(ruta)
    cod = datos["codigos"]
    nombres[cod["sin_decidir"]] = "External o Internal, sin decidir (texto libre sin modelo)"
    nombres[datos["codigo_filas"].format(**cod)] = "filas añadidas o quitadas (herramienta de Joan)"
    return datos, nombres


def _leer(ruta):
    ruta = Path(ruta) if ruta else None
    if not ruta or not ruta.exists() or ruta.stat().st_size == 0:
        return []
    return comun.leer_csv(ruta)


def _unicos(xs, sin_codigo=None):
    return ";".join(sorted({x for x in xs if x and x != sin_codigo}))


def _horas(x):
    return "" if x is None else f"{float(x):g}"


def _num(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return 0


def filas_informe(pares, status, clasificacion, versiones, muestreo, resultados_agente, estados_agente,
                  criterios=None, manifiesto=None, json_por_par=None, umbrales=None):
    """Una fila por par (función pura: la usan las pruebas con CSV sintéticos).

    :param pares: filas de pares.csv.
    :param status: filas de comparison_status.csv.
    :param clasificacion: filas de change_classification.csv.
    :param versiones: filas de versions.csv.
    :param muestreo: filas de eligibility_report.csv (o []).
    :param resultados_agente: {par: resultado .json del agente}.
    :param estados_agente: {par: {"estado": …, "intentos": n}}.
    :param criterios: {dataset_id: {"criterio_codigo", "criterio_umbral"}} del parche de horas.
    :param manifiesto: manifiesto de la descarga (estado_descarga por par).
    :param json_por_par: {par: (n .json de datos en A, n en B)} según los árboles, para el aviso de JSON.
    :param umbrales: {"umbral_base_h": MIN_SUBSTANTIVE_GAP_HOURS del código de Joan, "umbral_aplicado_h": --horas}:
        criterio_codigo es el criterio con umbral_base_h (el valor real, no siempre 6 h) y criterio_umbral con el
        aplicado.
    """
    umbrales = umbrales or {}
    criterios, manifiesto, json_por_par = criterios or {}, manifiesto or {"pares": {}}, json_por_par or {}
    taxonomia = formato_joan.cargar_taxonomia()
    sin_codigo = taxonomia[0]["codigos"].get("sin_codigo")      # lo que no cuenta: no es un código
    st = {(r["dataset_id"], r["version_from"], r["version_to"]): r for r in status}
    cods = {}
    for r in clasificacion:
        cods.setdefault((r["dataset_id"], r["version_from"], r["version_to"]), set()).add(r["code"])
    ver = {(r.get("dataset_id"), r.get("commit_sha")): r for r in versiones}
    mue = {r.get("dataset_id"): r for r in muestreo}
    out = []
    for q in pares:
        ds, a, b = q["repo"], q["version_a"], q["version_b"]
        s = st.get((ds, a, b), {})
        va, vb, m = ver.get((ds, a), {}), ver.get((ds, b), {}), mue.get(ds, {})
        res = resultados_agente.get(q["par"]) or {}
        cambios = res.get("cambios_c100") or []
        # (4-dic) lo que cuenta, con la regla de derivadas: lo declarado no cuenta si Joan da C421/C422 en el par
        del_par = formato_joan.cambios_del_par(res, cods.get((ds, a, b), set()), taxonomia)
        salen = [c for _, c, _, cuenta in del_par if cuenta]
        est = estados_agente.get(q["par"], {})
        fila = {"par": q["par"], "dataset_id": ds, "version_from": a, "version_to": b,
                "etiqueta_from": q.get("etiqueta_a", ""), "etiqueta_to": q.get("etiqueta_b", ""),
                "origen": q.get("origen", ""), "horas_entre": q.get("horas_entre", ""),
                "estado_joan": s.get("status", "sin_estado"), "n_codes_joan": s.get("n_codes", ""),
                "codigos_joan": _unicos(cods.get((ds, a, b), set()))}
        for c in STATUS_OPCIONALES:
            fila[c] = s.get(c, "")
        for c in VERSION_OPCIONALES:
            fila[f"{c}_from"], fila[f"{c}_to"] = va.get(c, ""), vb.get(c, "")
        for c in MUESTREO_OPCIONALES:
            fila[c] = m.get(c, "")
        fila.update(criterios.get(ds, {}))
        fila.update(umbral_base_h=_horas(umbrales.get("umbral_base_h")),
                    umbral_aplicado_h=_horas(umbrales.get("umbral_aplicado_h")))
        fila.update(estado_agente=est.get("estado", "sin_analizar" if not res else "ok"),
                    n_cambios_agente=len(salen) if res else "",
                    codigos_agente=_unicos((c.get("codigo") for c in salen), sin_codigo),
                    codigos_agente_todos=_unicos((cod for cod, _, _, _ in del_par), sin_codigo),
                    nodos_agente=_unicos(c.get("nodo") for c in salen),
                    intentos_conexion=est.get("intentos", ""),
                    texto_metadatos_cambia=est.get("texto_metadatos_cambia", ""),
                    usa_modelo=est.get("usa_modelo", ""),
                    estado_descarga=(manifiesto.get("pares", {}).get(q["par"]) or {}).get("estado_descarga", ""))
        n_json = json_por_par.get(q["par"])
        caidos = _num(s.get("n_files_dropped_from")) + _num(s.get("n_files_dropped_to"))
        if n_json and sum(n_json) and caidos:
            fila["aviso_json"] = (f"Joan no leyó como datos {caidos} archivo(s) del par (hay {n_json[0]}+{n_json[1]} "
                                  f".json de datos: desde develop un .json solo es datos si es una lista de registros)")
        else:
            fila["aviso_json"] = ""
        out.append(fila)
    return out


def json_de_datos(salida, pares, formatos=("csv", "tsv", "parquet", "jsonl", "json"), documentos=None):
    """{par: (n .json del dataset en A, n en B)} según los árboles guardados (para el aviso de JSON).
    documentos: {dataset_id: grupos de documentos JSON} de la Fase 0 (T-47; reglas_joan.documentos_del_informe)."""
    from integracion.reglas_joan import dataset_files
    out = {}
    for q in pares:
        n = []
        for rev in (q["version_a"], q["version_b"]):
            ruta = Path(salida) / "descarga" / "joan_arboles" / comun.nombre_repo(q["repo"]) / f"{rev}.json"
            if not ruta.exists():
                n.append(0)
                continue
            fa, _ = dataset_files([e["path"] for e in json.loads(ruta.read_text(encoding="utf-8"))], formatos,
                                  (documentos or {}).get(q["repo"], frozenset()))
            n.append(sum(1 for f in fa if f.lower().endswith(".json")))
        out[q["par"]] = tuple(n)
    return out


def escribir(salida, filas, descripciones_joan=None, taxonomia=None, titulo="Informe común por par", umbrales=None):
    """informe_comun.csv y informe_comun.md en <salida>. umbrales: como en filas_informe (se escriben en el .md)."""
    salida = Path(salida)
    comun.escribir_csv(salida / "informe_comun.csv", filas, CAMPOS)
    _, nombres = taxonomia or cargar_taxonomia()
    descripciones_joan = descripciones_joan or {}
    L = [f"# {titulo}", "",
         "Una fila por par de versiones: lo que dice la herramienta de Joan (cambios en los datos, C2xx–C5xx) y lo "
         "que dice el agente (información relacionada C000/C100 y almacenamiento C6xx/C7xx), con la taxonomía v0.1. "
         "Detalle en informe_comun.csv; los mismos códigos en el formato de Joan, en formato_joan/.", ""]
    if umbrales and umbrales.get("umbral_base_h") is not None:
        L += [f"Umbral entre sesiones de commits: en el código de Joan {_horas(umbrales['umbral_base_h'])} h "
              f"(MIN_SUBSTANTIVE_GAP_HOURS; columna criterio_codigo); aplicado "
              f"{_horas(umbrales.get('umbral_aplicado_h'))} h (columna criterio_umbral).", ""]
    L += ["| Par | Dataset | Versiones | Joan: estado | Joan: códigos | Agente: estado | Agente: códigos |",
          "|---|---|---|---|---|---|---|"]
    for f in filas:
        L.append(f"| {f['par']} | {f['dataset_id']} | {f['version_from'][:7]} → {f['version_to'][:7]} | "
                 f"{f['estado_joan']} | {f['codigos_joan'] or '—'} | {f['estado_agente']} | "
                 f"{f['codigos_agente'] or '—'} |")
    usados_j = sorted({c for f in filas for c in f["codigos_joan"].split(";") if c})
    usados_a = sorted({c for f in filas for c in f["codigos_agente"].split(";") if c})
    if usados_j or usados_a:
        L += ["", "## Códigos", ""]
        L += [f"- **{c}** (Joan): {descripciones_joan.get(c, '')}" + (f" — v0.1: {nombres[c]}" if c in nombres else "")
              for c in usados_j]
        L += [f"- **{c}** (agente): {nombres.get(c, '')}" for c in usados_a]
    avisos = [f for f in filas if f["aviso_json"]]
    if avisos:
        L += ["", "## Avisos", ""] + [f"- {f['par']}: {f['aviso_json']}" for f in avisos]
    (salida / "informe_comun.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return salida / "informe_comun.csv"
