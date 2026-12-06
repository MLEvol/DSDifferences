#!/usr/bin/env python3
"""
Comprobaciones de una ejecución real (`python -m mlevol --sin-conexion` sobre una medición; ver
mlevol/docs/ejecucion_real_servidor.md). Escribe un resumen en Markdown en pantalla y, con --informe, lo añade a
ese archivo (el informe de resultados, que NO va al repositorio).

  1. Número de pares: los de <salida>/pares.csv frente a --esperados.
  2. Intentos de conexión: tienen que ser 0. Los pares de --conocidos (p. ej. J0017) se anotan, no fallan.
  3. Estados: los de Joan y los del agente (errores del agente fuera de --conocidos: fallo).
  4. Frente a una ejecución anterior (--previo, p. ej. la del 1-dic): por par (dataset, versión de, versión a),
     el estado y los códigos de Joan tienen que ser los mismos (cualquier diferencia se lista y hay que explicarla);
     los del agente solo se comparan para informar (la taxonomía cambió el 4-dic y el modelo no es determinista
     entre versiones de Ollama).
  5. dbt: cada registro de --dbt-log tiene que terminar con "Completed successfully" y ERROR=0.

Sale con 0 si todo está bien y con 1 si algo hay que revisar. Solo biblioteca estándar.

Uso:
    python mlevol/servidor/comprobar_ejecucion_real.py --salida <resultados srv_a_fork> --esperados 31 \\
        --previo <medición srv_a_fork> --conocidos J0017 --dbt-log <registro de dbt> --informe <informe.md>
"""
import argparse
import csv
import json
import re
import sys
from pathlib import Path

INFORMES = ("informe_comun_sin_conexion", "informe_comun")


def leer_csv(ruta):
    with open(ruta, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def codigos(texto):
    return frozenset(c for c in re.split(r"[;,\s]+", texto or "") if c)


def informe_de(carpeta):
    """(filas del informe común, datos del .json) de una carpeta de resultados, o (None, {})."""
    for nombre in INFORMES:
        if (carpeta / f"{nombre}.csv").exists():
            js = carpeta / f"{nombre}.json"
            return leer_csv(carpeta / f"{nombre}.csv"), (json.loads(js.read_text(encoding="utf-8"))
                                                         if js.exists() else {})
    return None, {}


def clave(r):
    return r.get("dataset_id"), r.get("version_from"), r.get("version_to")


def joan_previo(previo):
    """{clave: (estado, códigos)} de Joan en una ejecución anterior y de dónde sale, o ({}, motivo)."""
    filas, _ = informe_de(previo)
    if filas is not None:
        return {clave(r): (r.get("estado_joan", ""), codigos(r.get("codigos_joan"))) for r in filas}, \
            f"{previo.name}/informe_comun*.csv"
    for base in sorted(previo.glob("analisis_joan/run_*")) + sorted(previo.glob("joan/run_*")):
        if (base / "comparison_status.csv").exists() and (base / "change_classification.csv").exists():
            por = {}
            for r in leer_csv(base / "change_classification.csv"):
                por.setdefault(clave(r), set()).add(r["code"])
            return {clave(r): (r.get("status", ""), frozenset(por.get(clave(r), ())))
                    for r in leer_csv(base / "comparison_status.csv")}, f"{base.relative_to(previo)}"
    return {}, "no hay informe común ni comparison_status.csv"


def agente_previo(previo):
    filas, _ = informe_de(previo)
    if filas is None:
        return {}
    return {clave(r): codigos(r.get("codigos_agente")) for r in filas if r.get("estado_agente", "").startswith("ok")}


def comprobar(salida, esperados=None, previo=None, conocidos=(), dbt_logs=()):
    """Devuelve (líneas de Markdown, número de problemas)."""
    salida = Path(salida)
    L, problemas = [f"## Comprobaciones: {salida.name}", ""], 0

    def mal(texto):
        nonlocal problemas
        problemas += 1
        L.append(f"- **REVISAR** {texto}")

    pares = leer_csv(salida / "pares.csv") if (salida / "pares.csv").exists() else []
    if esperados is not None and len(pares) != esperados:
        mal(f"pares: {len(pares)}, se esperaban {esperados}")
    else:
        L.append(f"- Pares: {len(pares)}" + (f" (esperados {esperados})" if esperados is not None else ""))

    filas, info = informe_de(salida)
    if filas is None:
        mal("no hay informe_comun_sin_conexion.csv: ¿terminó python -m mlevol?")
        filas = []
    por_par = {r["par"]: r for r in filas}
    total = info.get("intentos_conexion")
    con_intentos = {r["par"]: int(r.get("intentos_conexion") or 0) for r in filas
                    if int(r.get("intentos_conexion") or 0) > 0}
    otros = {p: n for p, n in con_intentos.items() if p not in conocidos}
    if otros or (total and sum(con_intentos.values()) < total):
        mal(f"intentos de conexión: {total} en total; pares: {otros or '(sin par asignado)'}")
    else:
        L.append(f"- Intentos de conexión: {total if total is not None else 'sin dato'}"
                 + (f"; en pares conocidos: {con_intentos}" if con_intentos else ""))
    L.append(f"- Estados de Joan: {info.get('estados_joan', {})}")
    L.append(f"- Estados del agente: {info.get('estados_agente', {})}")
    for r in filas:
        estado = r.get("estado_agente", "")
        if not estado.startswith(("ok", "no_aplica")):
            if r["par"] in conocidos:
                L.append(f"- Caso conocido {r['par']} ({r['dataset_id']}, Joan {r.get('estado_joan')}): "
                         f"agente «{estado}»")
            else:
                mal(f"agente en {r['par']} ({r['dataset_id']}): {estado}")
    for p in conocidos:
        if p in por_par and p not in con_intentos and por_par[p].get("estado_agente", "").startswith("ok"):
            L.append(f"- Caso conocido {p}: esta vez no falló")

    if previo is not None:
        previo = Path(previo)
        antes, fuente = joan_previo(previo)
        L.append(f"- Ejecución anterior: {previo.name} ({fuente})")
        if antes:
            ahora = {clave(r): (r.get("estado_joan", ""), codigos(r.get("codigos_joan"))) for r in filas}
            comunes = sorted(set(antes) & set(ahora), key=str)
            difs = [k for k in comunes if antes[k] != ahora[k]]
            L.append(f"- Joan frente a la anterior: {len(comunes)} pares en las dos, {len(comunes) - len(difs)} "
                     f"iguales; solo ahora {len(set(ahora) - set(antes))}, solo antes {len(set(antes) - set(ahora))}")
            for k in difs:
                mal(f"Joan distinto en {k[0]} {k[1][:7]}→{k[2][:7]}: antes {antes[k][0]} "
                    f"[{';'.join(sorted(antes[k][1]))}], ahora {ahora[k][0]} [{';'.join(sorted(ahora[k][1]))}]")
            ag_antes = agente_previo(previo)
            ag_ahora = {clave(r): codigos(r.get("codigos_agente")) for r in filas
                        if r.get("estado_agente", "").startswith("ok")}
            comunes_ag = set(ag_antes) & set(ag_ahora)
            if comunes_ag:
                iguales = sum(1 for k in comunes_ag if ag_antes[k] == ag_ahora[k])
                L.append(f"- Agente frente a la anterior (solo informativo): {iguales} de {len(comunes_ag)} pares "
                         f"con los mismos códigos")
        else:
            L.append("- (sin datos de la ejecución anterior para comparar)")

    for log in dbt_logs:
        texto = Path(log).read_text(encoding="utf-8", errors="replace") if Path(log).exists() else ""
        m = re.findall(r"PASS=(\d+)\s+WARN=(\d+)\s+ERROR=(\d+)", texto)
        if not m or m[-1][2] != "0" or "Completed successfully" not in texto:
            mal(f"dbt ({Path(log).name}): {('PASS=%s WARN=%s ERROR=%s' % m[-1]) if m else 'sin resumen'}")
        else:
            L.append(f"- dbt ({Path(log).name}): PASS={m[-1][0]} WARN={m[-1][1]} ERROR=0")
    L += ["", f"Resultado: {'todo bien' if not problemas else f'{problemas} punto(s) para revisar'}", ""]
    return L, problemas


def main(argv=None):
    p = argparse.ArgumentParser(description="Comprobaciones de una ejecución real de python -m mlevol --sin-conexion.")
    p.add_argument("--salida", required=True, help="carpeta de resultados de la medición")
    p.add_argument("--esperados", type=int, default=None, help="número de pares esperado")
    p.add_argument("--previo", default=None, help="carpeta con una ejecución anterior (p. ej. la medición del 1-dic)")
    p.add_argument("--conocidos", default="", help="pares conocidos que pueden fallar, separados por comas (J0017)")
    p.add_argument("--dbt-log", action="append", default=[], help="registro de build_warehouse.py (se repite)")
    p.add_argument("--informe", default=None, help="archivo Markdown al que se añade el resumen")
    args = p.parse_args(argv)
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    conocidos = tuple(x.strip() for x in args.conocidos.split(",") if x.strip())
    lineas, problemas = comprobar(args.salida, args.esperados, args.previo, conocidos, args.dbt_log)
    texto = "\n".join(lineas)
    print(texto)
    if args.informe:
        with open(args.informe, "a", encoding="utf-8") as f:
            f.write(texto + "\n")
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
