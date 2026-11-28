"""Temporal: rangos de años, frecuencias de recolección o publicación y de muestreo."""

import re

from agente.config import TEMPORAL_SUB
from agente.recoleccion.hechos_version import lineas_cambiadas
from agente.reglas.base import Contexto, Regla


# ================================================================================
# REGLAS sin modelo sobre los archivos de metadatos
# ================================================================================
ANIO = r"((?:19|20)\d{2})"
PATRONES_RANGO = [
    # "from 2015 to 2023", "between 2015 and 2024", "de 2015 a 2023", "entre 2015 y 2024"
    rf"(?:from|between|desde|entre|de)\s+{ANIO}\s+(?:to|and|until|through|till|a|y|hasta)\s+{ANIO}",
    # "2015-2023", "2015–2024", "2015 to 2024"
    rf"\b{ANIO}\s*(?:-|–|—|to)\s*{ANIO}\b",
]
PATRONES_FRECUENCIA = [                          # frecuencia de muestreo nominal: 30 fps, 50 Hz, 16 kHz
    (r'"fps"\s*:\s*(\d+(?:\.\d+)?)', "fps", 1),     # meta/info.json de LeRobot
    (r"\b(\d+(?:\.\d+)?)\s*fps\b", "fps", 1),
    (r"\b(\d+(?:\.\d+)?)\s*hz\b", "Hz", 1),
    (r"\b(\d+(?:\.\d+)?)\s*khz\b", "Hz", 1000),
    (r"\b(?:sampling|sample)[_ ]rate\W{0,5}(\d{3,6})\b", "Hz", 1),
]
# Frecuencias con palabras (18-nov, notas de Carlos: "cada cuánto se recolectan y se publican, y el muestreo")
FREC = (r"(?P<f>hourly|daily|weekly|bi-?weekly|monthly|quarterly|yearly|annually|"
        r"every\s+(?:\d+\s+)?(?:seconds?|minutes?|mins?|hours?|days?|weeks?|months?|years?)|"
        r"each\s+(?:day|week|month|year)|once\s+a\s+(?:day|week|month|year)|"
        r"diari[oa]s?|diariamente|semanal(?:es|mente)?|mensual(?:es|mente)?|trimestral(?:es|mente)?|anual(?:es|mente)?|"
        r"cada\s+(?:\d+\s+)?(?:segundos?|minutos?|horas?|d[ií]as?|semanas?|mes(?:es)?|años?))")
_PUB = r"(?:updated?|updates|refreshed|refresh(?:es)?|released?|releases|published|publish(?:es)?|snapshots?|new\s+data|actualiza\w*|publica\w*)"
_REC = r"(?:collected|collects?|collection|scraped|scrapes?|crawled|gathered|fetched|retrieved|recolecta\w*|recopila\w*|obtenid\w*)"
_MUE = (r"(?:sampled|sampling|samples?|intervals?|resolution|granularity|readings?|measurements?|observations?|"
        r"records?|data\s+points?|bars?|candles?|prices?|time\s+series|muestre\w*|intervalos?|resoluci[oó]n|lecturas?|mediciones?)")
PATRONES_FREC_TEXTO = [   # (subtipo, patrón con el grupo f); el orden importa: una frecuencia se asigna una sola vez
    ("frecuencia", rf"\b{_PUB}\b[^.\n,;]{{0,40}}?\b{FREC}"),
    ("frecuencia", rf"\b{FREC}\s+(?:updates?|releases?|snapshots?|refresh(?:es)?|actualizaci\w*|publicaci\w*)\b"),
    ("frecuencia", rf"\b{_REC}\b[^.\n,;]{{0,40}}?\b{FREC}"),
    ("muestreo", rf"\b{_MUE}\b[^.\n,;]{{0,30}}?\b{FREC}"),
    ("muestreo", rf"\b{FREC}\s+(?:[\w&-]+\s+){{0,2}}?{_MUE}\b"),
    ("muestreo", r"\b(?P<f>\d+[- ]?(?:seconds?|sec|s|minutes?|min|hours?|h|days?))[- ](?:intervals?|resolution|granularity|bars?|candles?)\b"),
]
NORMA_FREC = {"hourly": "cada hora", "daily": "diaria", "weekly": "semanal", "biweekly": "quincenal", "bi-weekly": "quincenal",
              "monthly": "mensual", "quarterly": "trimestral", "yearly": "anual", "annually": "anual",
              "diario": "diaria", "diaria": "diaria", "diarios": "diaria", "diarias": "diaria", "diariamente": "diaria",
              "semanal": "semanal", "semanales": "semanal", "semanalmente": "semanal", "mensual": "mensual",
              "mensuales": "mensual", "mensualmente": "mensual", "trimestral": "trimestral", "trimestrales": "trimestral",
              "trimestralmente": "trimestral", "anual": "anual", "anuales": "anual", "anualmente": "anual"}


UNIDADES = {"second": "segundos", "sec": "segundos", "s": "segundos", "minute": "minutos", "min": "minutos",
            "mins": "minutos", "hour": "horas", "h": "horas", "day": "días", "week": "semanas", "month": "meses",
            "year": "años", "segundo": "segundos", "minuto": "minutos", "hora": "horas", "dia": "días", "día": "días",
            "semana": "semanas", "mes": "meses", "año": "años"}
UNA_VEZ = {"segundos": "cada segundo", "minutos": "cada minuto", "horas": "cada hora", "días": "diaria",
           "semanas": "semanal", "meses": "mensual", "años": "anual"}


def _norma_frec(t):
    """'monthly', 'every month', 'cada mes' -> 'mensual'; 'every 10 minutes', '10-minute' -> 'cada 10 minutos'."""
    t = re.sub(r"\s+", " ", t.strip().lower())
    if t in NORMA_FREC:
        return NORMA_FREC[t]
    m = re.fullmatch(r"(?:every|each|once a|cada)?\s*(\d+)?[- ]?([a-zíáñ]+)", t)
    if m:
        palabra = m.group(2)
        for cand in (palabra, palabra[:-1], palabra[:-2]):
            if cand in UNIDADES:
                u = UNIDADES[cand]
                return f"cada {m.group(1)} {u}" if m.group(1) and m.group(1) != "1" else UNA_VEZ[u]
    return t


def _numero(x):
    """50, 50.0 y 50.00 son el mismo número."""
    try:
        return f"{float(x):g}"
    except ValueError:
        return x


def marcas_temporales(lineas_por_archivo):
    """{etiqueta: (archivo, línea)} con lo temporal de esas líneas. La etiqueta empieza por el subtipo:
    - "periodo: años 2015–2023"            (Data collection periods)
    - "frecuencia: mensual"                 (cada cuánto se recolectan o se publican los datos)
    - "muestreo: 30 fps", "muestreo: cada hora"   (Sampling frequency)"""
    marcas = {}
    for ruta, lineas in lineas_por_archivo.items():
        for linea in lineas:
            for pat in PATRONES_RANGO:
                for m in re.finditer(pat, linea, re.I):
                    a, b = int(m.group(1)), int(m.group(2))
                    if a < b <= a + 100:
                        marcas.setdefault(f"periodo: años {a}–{b}", (ruta, linea.strip()))
            for pat, unidad, factor in PATRONES_FRECUENCIA:
                for m in re.finditer(pat, linea, re.I):
                    # "29.9 – 30.1 fps" es un rango MEDIDO, no la frecuencia nominal: no cuenta
                    if re.search(r"\d(?:\.\d+)?\s*(?:-|–|—|~|to)\s*$", linea[:m.start()]):
                        continue
                    marcas.setdefault(f"muestreo: {_numero(float(m.group(1)) * factor)} {unidad}", (ruta, linea.strip()))
            usados = []      # una misma frecuencia de la línea cuenta para un solo subtipo
            for sub, pat in PATRONES_FREC_TEXTO:
                for m in re.finditer(pat, linea, re.I):
                    ini, fin = m.span("f")
                    if any(ini < b and a < fin for a, b in usados):
                        continue
                    usados.append((ini, fin))
                    marcas.setdefault(f"{sub}: {_norma_frec(m.group('f'))}", (ruta, linea.strip()))
    return marcas


def subtipo_temporal(texto):
    """Subtipo de un cambio temporal según su texto: periodo, frecuencia, muestreo o None."""
    m = marcas_temporales({"": [str(texto or "")]})
    if m:
        return sorted(m)[0].split(":", 1)[0]
    if re.search(r"\b(19|20)\d{2}\b", str(texto or "")):
        return "periodo"
    return None


def regla_temporal(par, hA, hB):
    """Periodos (rangos de años), frecuencias de recolección o publicación y frecuencias de muestreo
    en las líneas que CAMBIARON entre A y B. Si una frase solo se reescribe con el mismo valor, no hay
    cambio; si el de las líneas quitadas no es el mismo que el de las añadidas, sí. Un cambio por subtipo."""
    quitadas, anadidas = lineas_cambiadas(par, hA, hB)
    ma, mb = marcas_temporales(quitadas), marcas_temporales(anadidas)
    salida = []
    for sub in TEMPORAL_SUB:
        qa = sorted(k.split(": ", 1)[1] for k in set(ma) - set(mb) if k.startswith(sub + ":"))
        nb = sorted(k.split(": ", 1)[1] for k in set(mb) - set(ma) if k.startswith(sub + ":"))
        if not (qa or nb):
            continue
        clave = next((k for k in sorted(mb) if k.startswith(sub + ":") and k not in ma), None) or \
                next(k for k in sorted(ma) if k.startswith(sub + ":") and k not in mb)
        ruta_ev, linea_ev = mb.get(clave) or ma[clave]
        salida.append({
            "elemento": "temporal",
            "subtipo": sub,
            "descripcion": "Cambia " + {"periodo": "el periodo de recolección", "frecuencia": "la frecuencia de recolección o publicación",
                                        "muestreo": "la frecuencia de muestreo"}[sub]
                           + (f"; deja de aparecer: {', '.join(qa)}" if qa else "")
                           + (f"; aparece: {', '.join(nb)}" if nb else ""),
            "valor_A": ", ".join(qa) or "—",
            "valor_B": ", ".join(nb) or "—",
            "evidencia": linea_ev[:200],
            "archivo": ruta_ev,
            "origen": "regla",
        })
    return salida


class ReglaTemporal(Regla):
    """Une los temporal del modelo con los de regla_temporal del mismo subtipo (periodo, frecuencia, muestreo)."""
    nombre = "temporal"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLAS sin modelo: temporal (rangos de años, frecuencias) y documentos que cambiaron
        # Un cambio temporal del modelo se une al de la regla del mismo subtipo (periodo, frecuencia, muestreo).
        cambios = ctx.cambios
        for c in cambios:
            if c["elemento"] == "temporal" and c.get("origen") == "modelo":
                c["subtipo"] = subtipo_temporal(f"{c.get('evidencia') or ''} {c.get('valor_B') or ''} {c.get('valor_A') or ''}")
        for cr in regla_temporal(ctx.par, ctx.hA, ctx.hB):
            mismos = [c for c in cambios if c["elemento"] == "temporal" and c.get("origen") != "regla"
                      and c.get("subtipo") in (cr["subtipo"], None)]
            if mismos:
                for c in mismos:
                    c["origen"] = "ambos" if c.get("origen") == "modelo" else c.get("origen")
                    c["subtipo"] = cr["subtipo"]
                    c.setdefault("regla", cr["descripcion"])
            else:
                cambios.append(cr)
        return ctx
