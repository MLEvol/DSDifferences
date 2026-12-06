"""Test de regresión del agente C000/C100.

Corre los comandos del README sobre los pares de `pares.csv` y de `pares_nuevos.csv`, y `evaluar`,
y compara todo `resultados/` con `resultados_referencia_v01/` (taxonomía v0.1, 4-dic):
  - se ignoran las líneas que contienen "consultado" (descargas y likes, que dependen del día);
  - se excluyen `ultima_ejecucion.txt` (lleva la fecha, la hora y los minutos de la ejecución) y los
    `analizar_*.txt` (capturas de consola a mano, con tiempos; ver EXCLUIDOS);
  - se comparan también las carpetas `Pxx_llm/`: si un prompt cambia, se pierde la caché del modelo,
    el archivo se reescribe y aparece como diferencia.
Además comprueba que `cache/` no cambie (huella de ruta, tamaño, mtime y sha1 de cada archivo).

Necesita Ollama abierto con qwen2.5:7b (el agente lo comprueba aunque todo esté en caché).

Uso:
    venv/Scripts/python tests/test_regresion.py                 (como script: lista las diferencias)
    venv/Scripts/python -m unittest tests.test_regresion        (como test)
"""

import difflib
import hashlib
import os
import subprocess
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RESULTADOS = RAIZ / "resultados"
# (4-dic) Referencia de la taxonomía v0.1 (aprobada el 4-dic). resultados_referencia/ (taxonomía del 20-nov) se
# conserva para el historial. MLEVOL_REFERENCIA elige otra carpeta (p. ej. MLEVOL_REFERENCIA=mlevol/resultados_referencia).
REFERENCIA = Path(os.environ.get("MLEVOL_REFERENCIA") or RAIZ / "resultados_referencia_v01")
CACHE = RAIZ / "cache"
# (6-dic) Excluidos:
#   - ultima_ejecucion.txt: lleva la fecha, la hora y los minutos de la ejecución;
#   - analizar_*.txt: capturas de consola hechas a mano (17-nov) con tiempos ("1.2 min") y el texto de la taxonomía
#     vieja ("2 cambios C100"); ninguna prueba los genera, así que no pueden ser una referencia estable. La regresión
#     se comprueba con los .json, los .md, evaluacion.md, las carpetas Pxx_llm/ y la caché.
EXCLUIDOS = {"ultima_ejecucion.txt", "analizar_filtro_p20.txt", "analizar_mejoras.txt", "analizar_pares_nuevos.txt",
             "analizar_reglas_yaml.txt"}
IGNORAR = "consultado"
MAX_LINEAS_DIFF = 40

COMANDOS = [
    ["analizar", "todos", "--backend", "ollama", "--modelo", "qwen2.5:7b"],
    ["--pares-csv", "pares_nuevos.csv", "analizar", "todos", "--backend", "ollama", "--modelo", "qwen2.5:7b"],
    ["evaluar"],
]


def huella(carpeta):
    """{ruta relativa: (tamaño, mtime_ns, sha1)} de todos los archivos de la carpeta."""
    salida = {}
    for p in sorted(carpeta.rglob("*")):
        if p.is_file():
            st = p.stat()
            salida[p.relative_to(carpeta).as_posix()] = (st.st_size, st.st_mtime_ns,
                                                         hashlib.sha1(p.read_bytes()).hexdigest())
    return salida


def _lineas(ruta):
    texto = ruta.read_bytes().decode("utf-8", errors="replace")
    return [l for l in texto.splitlines() if IGNORAR not in l]


def _archivos(carpeta):
    return {p.relative_to(carpeta).as_posix() for p in carpeta.rglob("*")
            if p.is_file() and p.name not in EXCLUIDOS}


def comparar(actual=RESULTADOS, referencia=REFERENCIA):
    """Lista de textos, uno por diferencia (archivo que falta, que sobra o con contenido distinto)."""
    difs = []
    a, r = _archivos(actual), _archivos(referencia)
    for f in sorted(r - a):
        difs.append(f"FALTA en {actual.name}/: {f}")
    for f in sorted(a - r):
        difs.append(f"SOBRA en {actual.name}/: {f}")
    for f in sorted(a & r):
        pa, pr = actual / f, referencia / f
        if pa.read_bytes() == pr.read_bytes():
            continue
        la, lr = _lineas(pa), _lineas(pr)
        if la == lr:
            continue
        diff = list(difflib.unified_diff(lr, la, f"{referencia.name}/{f}", f"{actual.name}/{f}", n=1, lineterm=""))
        recorte = diff[:MAX_LINEAS_DIFF]
        if len(diff) > MAX_LINEAS_DIFF:
            recorte.append(f"... ({len(diff) - MAX_LINEAS_DIFF} líneas más de diff)")
        difs.append(f"DISTINTO: {f}\n" + "\n".join(recorte))
    return difs


def correr_comandos():
    """Corre los comandos; devuelve [(comando, código de salida)]."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    codigos = []
    for args in COMANDOS:
        cmd = [sys.executable, "-u", str(RAIZ / "agente_c100.py")] + args
        print("$ python agente_c100.py " + " ".join(args), flush=True)
        r = subprocess.run(cmd, cwd=RAIZ, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           encoding="utf-8", errors="replace")
        ultimas = [l for l in r.stdout.splitlines() if l.strip()][-2:]
        print("\n".join("    " + l for l in ultimas), flush=True)
        codigos.append((" ".join(args), r.returncode))
    return codigos


def ejecutar():
    """Corre todo y devuelve (problemas, diferencias)."""
    if not REFERENCIA.is_dir():
        return [f"no existe {REFERENCIA.name}/"], []
    antes = huella(CACHE)
    codigos = correr_comandos()
    problemas = [f"el comando '{c}' terminó con código {rc}" for c, rc in codigos if rc != 0]
    despues = huella(CACHE)
    if antes != despues:
        cambiados = sorted(k for k in set(antes) | set(despues) if antes.get(k) != despues.get(k))
        problemas.append(f"cache/ cambió ({len(cambiados)} archivos): " + ", ".join(cambiados[:10]))
    return problemas, comparar()


class TestRegresion(unittest.TestCase):
    def test_resultados_identicos(self):
        problemas, difs = ejecutar()
        self.assertEqual(problemas + difs, [], "\n\n".join(problemas + difs))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # la consola de Windows (cp1252) no acepta "→"
    problemas, difs = ejecutar()
    for t in problemas + difs:
        print(t + "\n")
    print(f"== {len(problemas)} problemas, {len(difs)} archivos con diferencias")
    sys.exit(1 if problemas or difs else 0)
