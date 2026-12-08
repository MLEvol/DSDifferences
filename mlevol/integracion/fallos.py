"""
failures.csv de Joan (Fases 0, 1 y 2) leído con validación: lo usan armar_run_dir.py (failures.csv del run_dir que
lee dbt), la muestra de la descarga masiva y `masiva estado`.

Por qué: en la Fase 0 de srv_a_fork (25-nov), dos hilos de Joan escribieron a la vez en failures.csv (cada llamada a
errors.append_failure_row abre el archivo en modo "a" sin cerrojo) y una fila quedó reducida a su cola
(`ade to a PRO user or Team/Enterprise organizatio",5`). Leída con csv, salía una fila con source='5' y el resto
vacío, y la prueba accepted_values de stg_failures.phase falló en dbt. Aquí una fila así se DESCARTA y se apunta
(nunca llega a dbt), y lo que se escribe se vuelve a leer para comprobarlo.

Una fila es válida si:
  - tiene tantos campos como la cabecera;
  - `timestamp` es una fecha ISO 8601 (Joan: datetime.now(timezone.utc).isoformat());
  - la fase (`source`, que dbt lee como `phase`) es sampling, version_extraction o classification;
  - `dataset_id` no está vacío;
  - `retries_attempted` es un entero (o está vacío);
  - `error_message` tiene como mucho 500 caracteres (Joan lo recorta a 500 antes de escribirlo: uno más largo es
    que una comilla sin cerrar se tragó las filas de detrás).

Solo biblioteca estándar.
"""
import csv
import os
from datetime import datetime
from pathlib import Path

FASES = ("sampling", "version_extraction", "classification")      # stg_failures.phase (accepted_values)
CAMPOS_JOAN = ["timestamp", "source", "dataset_id", "error_category", "error_message", "retries_attempted"]
MAX_MENSAJE = 500                                                    # errors.append_failure_row: message[:500]


def _fase(fila):
    return fila.get("source") if "source" in fila else fila.get("phase")


def motivo_invalida(fila, n_campos, n_cabecera):
    """Por qué una fila no vale (None si vale)."""
    if n_campos != n_cabecera:
        return f"{n_campos} campos y la cabecera tiene {n_cabecera}"
    try:
        datetime.fromisoformat(str(fila.get("timestamp") or "").replace("Z", "+00:00"))
    except ValueError:
        return "timestamp no es una fecha ISO 8601"
    if "source" not in fila and "phase" not in fila:
        return "no hay columna source ni phase"
    if _fase(fila) not in FASES:
        return f"fase {_fase(fila)!r} fuera de {', '.join(FASES)}"
    if not (fila.get("dataset_id") or "").strip():
        return "dataset_id vacío"
    r = (fila.get("retries_attempted") or "").strip()
    if r and not r.lstrip("-").isdigit():
        return f"retries_attempted {r[:20]!r} no es un entero"
    if len(fila.get("error_message") or "") > MAX_MENSAJE:
        return (f"error_message de {len(fila['error_message'])} caracteres (> {MAX_MENSAJE}): una comilla sin cerrar "
                f"se tragó otras filas")
    return None


def leer_failures(ruta):
    """Lee un failures.csv separando lo válido de lo roto.

    :return: (filas válidas como dicts, columnas de la cabecera, descartadas). Cada descartada es
        {archivo, fila (1 = la primera tras la cabecera), linea (física, donde termina), motivo, texto (≤ 300)}.
        Si el archivo no existe: ([], [], [])."""
    ruta = Path(ruta)
    if not ruta.exists():
        return [], [], []
    validas, descartadas, cabecera = [], [], []
    with open(ruta, newline="", encoding="utf-8", errors="replace") as f:
        lector = csv.reader(f)
        try:
            cabecera = next(lector, [])
        except csv.Error as e:
            return [], [], [{"archivo": str(ruta), "fila": 0, "linea": lector.line_num, "motivo": f"cabecera: {e}",
                             "texto": ""}]
        n = 0
        while True:
            try:
                campos = next(lector)
            except StopIteration:
                break
            except csv.Error as e:
                n += 1
                descartadas.append({"archivo": str(ruta), "fila": n, "linea": lector.line_num,
                                    "motivo": f"CSV mal formado: {e}", "texto": ""})
                continue
            n += 1
            if not campos:
                continue
            fila = dict(zip(cabecera, campos))
            motivo = motivo_invalida(fila, len(campos), len(cabecera))
            if motivo:
                descartadas.append({"archivo": str(ruta), "fila": n, "linea": lector.line_num, "motivo": motivo,
                                    "texto": ",".join(campos)[:300]})
            else:
                validas.append(fila)
    return validas, cabecera, descartadas


def escribir_failures(ruta, filas, campos):
    """Escribe failures.csv (csv.DictWriter: entrecomilla comillas, comas y saltos de línea) de forma atómica, lo
    vuelve a leer y comprueba que salen las mismas filas, todas válidas. Si no, ValueError (y no queda nada)."""
    ruta = Path(ruta)
    tmp = ruta.with_name(ruta.name + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore", quoting=csv.QUOTE_MINIMAL)
        w.writeheader()
        w.writerows(filas)
    leidas, _, malas = leer_failures(tmp)
    iguales = len(leidas) == len(filas) and all(
        all((a.get(c) or "") == (str(b.get(c)) if b.get(c) is not None else "") for c in campos)
        for a, b in zip(leidas, filas))
    if malas or not iguales:
        tmp.unlink(missing_ok=True)
        raise ValueError(f"{ruta.name} no se releyó igual ({len(leidas)} de {len(filas)} filas, {len(malas)} rotas)")
    os.replace(tmp, ruta)
    return len(leidas)


def datasets_sin_fila(filas, informe):
    """Datasets con status error o access_restricted en eligibility_report.csv que no tienen ninguna fila en
    failures.csv (p. ej. la fila que se perdió al pisarse dos escrituras). Solo informativo."""
    con = {f.get("dataset_id") for f in filas}
    return sorted({r["dataset_id"] for r in informe if r.get("status") in ("error", "access_restricted")
                   and r.get("dataset_id") and r["dataset_id"] not in con})
