"""
Resultados del agente en el formato de la herramienta de Joan (4-dic), para que su interfaz los muestre.

Joan guarda los códigos de cada par en `change_classification.csv` con las columnas
`dataset_id, version_from, version_to, code, description` (src/diffengine/output.py, CLASSIFICATION_COLUMNS), y su
warehouse (dbt) lo lee con read_csv. Aquí se escriben, en la carpeta de salida de `python -m mlevol` (nunca en las
carpetas de Joan), tres archivos:
  - change_classification.csv          TODO junto por par: las filas de Joan de esta ejecución + las nuestras;
  - change_classification_mlevol.csv   solo las nuestras (mismas columnas);
  - change_evidence.csv                una fila por cambio del agente, con evidencia, origen e interés (incluye
                                       "C000/C100" sin decidir y lo que no cuenta, para la trazabilidad).
En change_classification*.csv solo van códigos que cuentan y que existen en la taxonomía v0.1 (sin "C000/C100").

Regla de derivadas con Joan (4-dic): lo DECLARADO en la tarjeta (split, configs, formato o separador declarados) que
el agente dio como C100 deja de contar si Joan da C421/C422 en el mismo par (refleja un cambio real de filas).
Solo biblioteca estándar, como integracion/informe.py.
"""
import csv
import json
import os
from pathlib import Path

CLASSIFICATION_COLUMNS = ["dataset_id", "version_from", "version_to", "code", "description"]
EVIDENCE_COLUMNS = ["dataset_id", "version_from", "version_to", "code", "elemento", "description", "evidence", "file",
                    "origin", "interes"]
CARPETA = "formato_joan"


def cargar_taxonomia(ruta=None):
    """(datos de taxonomia.json, {código: nombre para Joan}). C000 y C100 llevan su nombre corto delante."""
    if ruta is None:
        ruta = os.environ.get("MLEVOL_TAXONOMIA") or Path(__file__).resolve().parents[1] / "taxonomia.json"
    datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    nombres = {n["codigo"]: (f"{n['corto']} ({n['nombre']})" if n.get("corto") else n["nombre"])
               for n in datos["arbol_v01"]}
    return datos, nombres


def _cuenta(c):
    return str(c.get("interes") or "").startswith("sí")


def cambios_del_par(res, codigos_joan=(), taxonomia=None):
    """[(código, cambio, interés final, cuenta)] de un resultado del agente, con la regla de derivadas de Joan."""
    datos, _ = taxonomia or cargar_taxonomia()
    cod = datos["codigos"]
    filas_joan = {cod["filas_anadidas"], cod["filas_eliminadas"]} & set(codigos_joan or ())
    out = []
    for c in (res or {}).get("cambios_c100") or []:
        interes, cuenta = c.get("interes") or "", _cuenta(c)
        codigo = c.get("codigo") or cod["sin_codigo"]
        if cuenta and c.get("declarado") == "sí" and codigo == cod["interna"] and filas_joan:
            codigo, cuenta = cod["sin_codigo"], False
            interes = (f"no (derivada, P2: lo declarado refleja {'/'.join(sorted(filas_joan))} de la herramienta "
                       f"de Joan en el mismo par)")
        out.append((codigo, c, interes, cuenta))
    return out


def codigos_que_cuentan(res, codigos_joan=(), taxonomia=None):
    """Códigos del agente que cuentan en un par (con la regla de derivadas de Joan), sin repetir, en orden."""
    vistos = []
    for codigo, _, _, cuenta in cambios_del_par(res, codigos_joan, taxonomia):
        if cuenta and codigo not in vistos:
            vistos.append(codigo)
    return vistos


def _clave(q):
    return q["repo"], q["version_a"], q["version_b"]


def codigos_joan_por_par(clasificacion_joan):
    """{(dataset_id, version_from, version_to): {códigos}} de las filas de change_classification.csv de Joan."""
    out = {}
    for r in clasificacion_joan or []:
        out.setdefault((r["dataset_id"], r["version_from"], r["version_to"]), set()).add(r["code"])
    return out


def filas_mlevol(pares, resultados, clasificacion_joan=(), taxonomia=None):
    """Filas de change_classification_mlevol.csv: un código por par (los que cuentan y existen en la v0.1)."""
    taxonomia = taxonomia or cargar_taxonomia()
    _, nombres = taxonomia
    joan = codigos_joan_por_par(clasificacion_joan)
    out = []
    for q in pares:
        res = resultados.get(q["par"])
        if not res:
            continue
        for codigo in codigos_que_cuentan(res, joan.get(_clave(q), ()), taxonomia):
            if codigo in nombres:                  # "C000/C100" (sin decidir) no es un código: va solo en evidencia
                out.append({"dataset_id": q["repo"], "version_from": q["version_a"], "version_to": q["version_b"],
                            "code": codigo, "description": nombres[codigo]})
    return ordenar(out)


def filas_evidencia(pares, resultados, clasificacion_joan=(), taxonomia=None):
    """Filas de change_evidence.csv: una por cambio del agente (cuente o no)."""
    taxonomia = taxonomia or cargar_taxonomia()
    joan = codigos_joan_por_par(clasificacion_joan)
    out = []
    for q in pares:
        res = resultados.get(q["par"])
        if not res:
            continue
        for codigo, c, interes, _ in cambios_del_par(res, joan.get(_clave(q), ()), taxonomia):
            out.append({"dataset_id": q["repo"], "version_from": q["version_a"], "version_to": q["version_b"],
                        "code": codigo, "elemento": c.get("elemento", ""),
                        "description": _texto(c.get("descripcion")), "evidence": _texto(c.get("evidencia")),
                        "file": _texto(c.get("archivo")), "origin": c.get("origen", ""), "interes": interes})
    return out


def _texto(x):
    return "" if x is None else " ".join(str(x).split())


def ordenar(filas):
    """Sin duplicados (como classification_frame de Joan) y en un orden fijo: par y código."""
    vistas, out = set(), []
    for f in sorted(filas, key=lambda f: (f["dataset_id"], f["version_from"], f["version_to"], f["code"])):
        k = tuple(f[c] for c in CLASSIFICATION_COLUMNS[:4])
        if k not in vistas:
            vistas.add(k)
            out.append({c: f[c] for c in CLASSIFICATION_COLUMNS})
    return out


def filas_juntas(clasificacion_joan, mlevol):
    """change_classification.csv con todo: las filas de Joan (con su description) más las nuestras."""
    return ordenar([{c: r.get(c, "") for c in CLASSIFICATION_COLUMNS} for r in clasificacion_joan or []] + list(mlevol))


def _escribir_csv(ruta, filas, columnas, bom=False):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", newline="", encoding="utf-8-sig" if bom else "utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columnas, lineterminator="\n")
        w.writeheader()
        w.writerows(filas)
    return ruta


def escribir(carpeta, pares, resultados, clasificacion_joan=(), taxonomia=None, bom=False):
    """Escribe los tres CSV en `carpeta` (la carpeta de salida de mlevol, p. ej. <salida>/formato_joan). bom=True:
    UTF-8 con BOM, para abrirlos con Excel (el exportador de mlevol escribe sin BOM, como Joan)."""
    carpeta = Path(carpeta)
    mlevol = filas_mlevol(pares, resultados, clasificacion_joan, taxonomia)
    rutas = {
        "change_classification.csv": _escribir_csv(carpeta / "change_classification.csv",
                                                   filas_juntas(clasificacion_joan, mlevol), CLASSIFICATION_COLUMNS, bom),
        "change_classification_mlevol.csv": _escribir_csv(carpeta / "change_classification_mlevol.csv", mlevol,
                                                          CLASSIFICATION_COLUMNS, bom),
        "change_evidence.csv": _escribir_csv(carpeta / "change_evidence.csv",
                                             filas_evidencia(pares, resultados, clasificacion_joan, taxonomia),
                                             EVIDENCE_COLUMNS, bom),
    }
    return rutas
