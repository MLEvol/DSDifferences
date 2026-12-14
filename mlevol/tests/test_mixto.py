"""Backend "mixto" (escenario 3): reglas en todos los pares y el modelo solo si cambia el texto de los metadatos.

Sin Ollama ni red: el modelo es simulado (agente.llm.respuestas.llamar_modelo) y los pares son sintéticos, en una
cache/ temporal. Se comprueba:
  - texto de metadatos igual (o con solo espacios y finales de línea distintos): mixto da lo mismo que ninguno y
    no llama al modelo;
  - texto distinto: mixto llama al modelo (extracción A, B y comparación) y da lo mismo que ollama;
  - la definición de "texto de metadatos cambiado" (archivo nuevo, eliminado, solo espacios);
  - las medidas por par (texto_metadatos_cambia, usa_modelo, seg_modelo) con cualquier backend;
  - `python -m mlevol --sin-conexion --backend mixto` sobre prueba_sep.zip (en un subproceso, modelo simulado).
"""
import json
import shutil
import socket
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

import _ayuda  # noqa: F401  (pone mlevol/ en sys.path)
import _integracion as I
from agente import config
from agente.config import ELEMENTOS
from agente.hf.cache import dir_version
from agente.llm import mixto, respuestas
from agente.pipeline import analizar

README_A = "---\nlicense: mit\npretty_name: Prueba\n---\n# Prueba\n\nDatos de sensores recogidos en 2020.\n"
README_A_ESPACIOS = "---\r\nlicense: mit\r\npretty_name:   Prueba\r\n---\r\n# Prueba\r\n\r\nDatos de sensores  recogidos\ten 2020.   \r\n"
README_B = "---\nlicense: apache-2.0\npretty_name: Prueba\n---\n# Prueba\n\nDatos de sensores recogidos en 2020 y 2021.\n"


def respuesta_simulada(backend, modelo, prompt, temperatura=0):
    """El modelo simulado: una respuesta fija, de extracción o de comparación según el prompt."""
    if prompt.startswith("Comparo dos versiones"):
        r = {"cambios": [{"elemento": "licencia", "descripcion": "la licencia cambia de MIT a Apache 2.0",
                          "valor_A": "mit", "valor_B": "apache-2.0", "evidencia": "license: apache-2.0",
                          "archivo": "README.md"}],
             "otros_cambios_no_c100": []}
    else:
        r = {e: {"valor": None, "evidencia": None, "archivo": None} for e in ELEMENTOS}
        r["licencia"] = {"valor": "simulada", "evidencia": "license:", "archivo": "README.md"}
    return json.dumps(r), {"prompt_tokens": 1, "completion_tokens": 1}


class ParSintetico(unittest.TestCase):
    """Un par en una cache/ temporal: inventario, historial, columnas y meta/ de A y B (nada se baja)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mixto_"))
        self.cache_real, self.res_real = config.CACHE, config.RESULTADOS
        config.CACHE = self.tmp / "cache"
        self.sin_red = mock.patch.object(socket.socket, "connect", side_effect=AssertionError("conexión de red"))
        self.sin_red.start()
        self.llamadas = []

    def tearDown(self):
        self.sin_red.stop()
        config.CACHE, config.RESULTADOS = self.cache_real, self.res_real
        shutil.rmtree(self.tmp, ignore_errors=True)

    def crear_par(self, par, meta_a, meta_b):
        """meta_a / meta_b: {ruta: texto} de los archivos de metadatos de cada versión."""
        for lado, meta, sha in (("A", meta_a, "a" * 40), ("B", meta_b, "b" * 40)):
            d = dir_version(par, lado)
            (d / "meta").mkdir(parents=True)
            for ruta, texto in meta.items():
                (d / "meta" / ruta).parent.mkdir(parents=True, exist_ok=True)
                (d / "meta" / ruta).write_bytes(texto.encode("utf-8"))
            archivos = [{"ruta": r, "tam": len(t), "id": f"id-{lado}-{r}"} for r, t in meta.items()]
            archivos.append({"ruta": "data/train.csv", "tam": 1000, "id": "datos-iguales"})
            inv = {"repo": "prueba/mixto", "revision": sha, "sha": sha, "archivos": archivos,
                   "cabeceras": {"data/train.csv": "a,b\n1,2\n3,4\n"}}
            (d / "inventario.json").write_text(json.dumps(inv), encoding="utf-8")
            (d / "columnas.json").write_text(json.dumps({"data/train.csv": ["a", "b"]}), encoding="utf-8")
            (d / "historial.json").write_text(json.dumps(
                {"commits": 3, "autores": ["x"], "fecha_version": f"2026-01-0{1 if lado == 'A' else 2} 10:00:00",
                 "primer_commit": "2025-12-01 10:00:00", "actual": {}}), encoding="utf-8")
        return {"par": par, "repo": "prueba/mixto", "version_a": "a" * 40, "version_b": "b" * 40}

    def analizar_con(self, backend, par, fila):
        """Analiza con `backend` en una carpeta de resultados propia; devuelve (resultado, .md, medidas, llamadas)."""
        config.RESULTADOS = self.tmp / f"resultados_{backend}"
        llamadas = []

        def falso(*a, **k):
            llamadas.append(a[0])
            return respuesta_simulada(*a, **k)

        medidas = {}
        with mock.patch.object(respuestas, "llamar_modelo", falso):
            r = analizar(par, fila, backend, "qwen2.5:7b" if backend != "ninguno" else None, medidas=medidas)
        md = (config.RESULTADOS / f"{par}.md").read_text(encoding="utf-8")
        guardado = json.loads((config.RESULTADOS / f"{par}.json").read_text(encoding="utf-8"))
        self.assertEqual(guardado, json.loads(json.dumps(r)))
        return guardado, md, medidas, llamadas


def sin_backend(r):
    return {k: v for k, v in r.items() if k not in ("backend", "mixto")}


class TestDefinicion(ParSintetico):
    def test_solo_espacios_y_finales_de_linea_no_es_cambio(self):
        self.crear_par("X01", {"README.md": README_A}, {"README.md": README_A_ESPACIOS})
        from agente.recoleccion.hechos_version import hechos_version
        self.assertFalse(mixto.texto_metadatos_cambia("X01", hechos_version("X01", "A"), hechos_version("X01", "B")))

    def test_contenido_distinto_es_cambio(self):
        self.crear_par("X02", {"README.md": README_A}, {"README.md": README_B})
        from agente.recoleccion.hechos_version import hechos_version
        self.assertTrue(mixto.texto_metadatos_cambia("X02", hechos_version("X02", "A"), hechos_version("X02", "B")))

    def test_archivo_de_metadatos_nuevo_o_eliminado_es_cambio(self):
        from agente.recoleccion.hechos_version import hechos_version
        self.crear_par("X03", {"README.md": README_A}, {"README.md": README_A, "LICENSE": "MIT License\n"})
        self.assertTrue(mixto.texto_metadatos_cambia("X03", hechos_version("X03", "A"), hechos_version("X03", "B")))
        self.crear_par("X04", {"README.md": README_A, "LICENSE": "MIT License\n"}, {"README.md": README_A})
        self.assertTrue(mixto.texto_metadatos_cambia("X04", hechos_version("X04", "A"), hechos_version("X04", "B")))

    def test_es_el_texto_que_recibe_el_modelo(self):
        """El texto de cada archivo de metadatos está entero en el prompt de extracción y la definición lo usa."""
        from agente.llm.prompts import contexto_version
        from agente.recoleccion.hechos_version import hechos_version
        self.crear_par("X05", {"README.md": README_A}, {"README.md": README_B})
        hA = hechos_version("X05", "A")
        self.assertIn(README_A.strip(), contexto_version("X05", "A", hA))
        self.assertEqual(mixto.texto_metadatos("X05", "A", hA), {"README.md": mixto.normalizar(README_A)})


class TestMixto(ParSintetico):
    def test_texto_igual_da_lo_mismo_que_ninguno_y_no_llama_al_modelo(self):
        fila = self.crear_par("X10", {"README.md": README_A}, {"README.md": README_A_ESPACIOS})
        r0, md0, m0, ll0 = self.analizar_con("ninguno", "X10", fila)
        r3, md3, m3, ll3 = self.analizar_con("mixto", "X10", fila)
        self.assertEqual(ll3, [])                                   # el modelo no se llama
        self.assertEqual(sin_backend(r3), sin_backend(r0))          # exactamente el resultado de ninguno
        self.assertEqual(md3, md0)
        self.assertEqual((r0["backend"], r3["backend"]), ("ninguno", "mixto"))
        self.assertNotIn("mixto", r0)
        self.assertEqual(r3["mixto"], {"texto_metadatos_cambia": False, "usa_modelo": False})
        self.assertIsNone(r3["modelo"])
        self.assertEqual(m3, {"texto_metadatos_cambia": False, "usa_modelo": False, "seg_modelo": 0.0})
        self.assertFalse((config.RESULTADOS / "X10_llm").exists())

    def test_texto_distinto_llama_al_modelo_y_da_lo_mismo_que_ollama(self):
        fila = self.crear_par("X11", {"README.md": README_A}, {"README.md": README_B})
        r1, md1, m1, ll1 = self.analizar_con("ollama", "X11", fila)
        r3, md3, m3, ll3 = self.analizar_con("mixto", "X11", fila)
        self.assertEqual(ll3, ["ollama", "ollama", "ollama"])       # extracción A, B y comparación, con Ollama
        self.assertEqual(ll1, ll3)
        self.assertEqual(sin_backend(r3), sin_backend(r1))
        self.assertEqual(md3, md1)
        self.assertEqual(r3["modelo"], "qwen2.5:7b")
        self.assertEqual(r3["mixto"], {"texto_metadatos_cambia": True, "usa_modelo": True})
        self.assertTrue(m3["usa_modelo"] and m3["texto_metadatos_cambia"])
        self.assertGreaterEqual(m3["seg_modelo"], 0)
        # las respuestas se guardan como las de ollama (misma caché: se reutilizan entre los dos backends)
        guardada = json.loads((config.RESULTADOS / "X11_llm" / "3_comparacion.json").read_text(encoding="utf-8"))
        self.assertEqual(guardada["backend"], "ollama")
        # y con la caché de ollama, mixto no vuelve a llamar al modelo
        shutil.rmtree(config.RESULTADOS)
        shutil.copytree(self.tmp / "resultados_ollama", self.tmp / "resultados_mixto")
        r3b, _, _, ll3b = self.analizar_con("mixto", "X11", fila)
        self.assertEqual(ll3b, [])
        self.assertEqual(sin_backend(r3b), sin_backend(r1))

    def test_medidas_con_los_otros_backends(self):
        fila = self.crear_par("X12", {"README.md": README_A}, {"README.md": README_B})
        _, _, m0, ll0 = self.analizar_con("ninguno", "X12", fila)
        _, _, m1, _ = self.analizar_con("ollama", "X12", fila)
        self.assertEqual(ll0, [])
        self.assertEqual(m0, {"texto_metadatos_cambia": True, "usa_modelo": False, "seg_modelo": 0.0})
        self.assertEqual((m1["texto_metadatos_cambia"], m1["usa_modelo"]), (True, True))

    def test_sin_medidas_el_resultado_de_ninguno_no_cambia(self):
        """analizar() sin medidas (como agente_c100.py y test_regresion) no calcula nada nuevo ni cambia el .json."""
        fila = self.crear_par("X13", {"README.md": README_A}, {"README.md": README_B})
        config.RESULTADOS = self.tmp / "r_sin"
        with mock.patch.object(mixto, "texto_metadatos_cambia", side_effect=AssertionError("no debe llamarse")):
            r = analizar("X13", fila, "ninguno", None)
        self.assertNotIn("mixto", r)
        self.assertEqual(r["backend"], "ninguno")


SCRIPT_MLEVOL = textwrap.dedent("""
    # python -c SCRIPT <salida> <backend>: python -m mlevol --sin-conexion con el modelo simulado
    import json, sys
    sys.path.insert(0, "mlevol")
    sys.path.insert(0, "mlevol/tests")
    from agente.llm import backends, respuestas
    from test_mixto import respuesta_simulada
    llamadas = []

    def falso(*a, **k):
        llamadas.append(a[0])
        return respuesta_simulada(*a, **k)

    respuestas.llamar_modelo = falso
    backends.comprobar_ollama = lambda modelo: None        # sin Ollama: el modelo es simulado
    from integracion import ejecutar
    codigo = ejecutar.main(["--sin-conexion", "--salida", sys.argv[1], "--backend", sys.argv[2]])
    print("LLAMADAS" + json.dumps(llamadas))
    sys.exit(codigo)
""")


class TestMixtoEnMlevol(unittest.TestCase):
    """`python -m mlevol --sin-conexion --backend mixto` sobre prueba_sep (4 pares), con el modelo simulado."""

    def setUp(self):
        self.carpeta = I.carpeta_corta()

    def tearDown(self):
        I.borrar(self.carpeta)

    def correr(self, backend):
        salida = I.extraer_prueba_sep(self.carpeta / backend)
        # en prueba_sep el texto de metadatos cambia en los 4 pares: en J0002, B tiene los metadatos de A
        # (el mismo cambio en las dos ejecuciones), para tener también un par sin texto cambiado
        cache = salida / "agente" / "cache" / "J0002"
        for archivo in (cache / "A" / "meta").rglob("*"):
            if archivo.is_file() and ".cache" not in archivo.parts:
                destino = cache / "B" / "meta" / archivo.relative_to(cache / "A" / "meta")
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(archivo, destino)
        p = I.python("-c", SCRIPT_MLEVOL, salida, backend, env=I.entorno(sin_token=True))
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        llamadas = json.loads(p.stdout.split("LLAMADAS", 1)[1].splitlines()[0])
        return salida, llamadas

    def test_mixto_sin_conexion(self):
        s3, ll3 = self.correr("mixto")
        s0, ll0 = self.correr("ninguno")
        self.assertEqual(ll0, [])
        filas = {f["par"]: f for f in I.leer_csv(s3 / "informe_comun_sin_conexion.csv")}
        filas0 = {f["par"]: f for f in I.leer_csv(s0 / "informe_comun_sin_conexion.csv")}
        self.assertEqual(sorted(filas), sorted(I.ESPERADO_PRUEBA_SEP))
        con_modelo = [p for p, f in filas.items() if f["usa_modelo"] == "sí"]
        for par, f in filas.items():
            self.assertIn(f["texto_metadatos_cambia"], ("sí", "no"), f)
            self.assertEqual(f["usa_modelo"], f["texto_metadatos_cambia"], f)          # modelo solo si cambia
            self.assertEqual(f["texto_metadatos_cambia"], filas0[par]["texto_metadatos_cambia"])
            self.assertEqual(filas0[par]["usa_modelo"], "no")
            self.assertEqual(f["estado_agente"], "ok", f)
            self.assertEqual(f["intentos_conexion"], "0", f)
            self.assertNotIn("seg_modelo", f)                                          # el informe no lleva tiempos
            if f["usa_modelo"] == "no":                                                # = ninguno
                r3 = json.loads((s3 / "agente" / "resultados" / f"{par}.json").read_text(encoding="utf-8"))
                r0 = json.loads((s0 / "agente" / "resultados" / f"{par}.json").read_text(encoding="utf-8"))
                self.assertEqual(sin_backend(r3), sin_backend(r0), par)
                # (4-dic) igual que con ninguno (en J0002 B tiene los metadatos de A: no hay texto libre que clasificar)
                self.assertEqual(f["codigos_agente"], filas0[par]["codigos_agente"])
        self.assertEqual(filas["J0002"]["texto_metadatos_cambia"], "no")
        self.assertEqual(filas["J0002"]["codigos_agente"], "")          # (8-dic) su C000 eran los commits: ya no cuentan
        self.assertTrue(con_modelo)                                                    # las dos ramas
        # 3 preguntas por par con modelo + la 4ª (clasificar el texto libre, v0.1) en los que tienen otros_metadatos
        cuartas = [p for p in con_modelo if (s3 / "agente" / "resultados" / f"{p}_llm" / "4_clasificacion.json").exists()]
        self.assertEqual(len(ll3), 3 * len(con_modelo) + len(cuartas))
        self.assertEqual(set(ll3), {"ollama"} if con_modelo else set())
        tiempos = {t["par"]: t for t in I.leer_csv(s3 / "agente" / "tiempos_agente_sin_conexion.csv")}
        self.assertEqual(sorted(tiempos), sorted(filas))
        for par, t in tiempos.items():
            self.assertEqual((t["backend"], t["usa_modelo"]), ("mixto", filas[par]["usa_modelo"]))
            self.assertGreaterEqual(float(t["seg_modelo"]), 0)
            if t["usa_modelo"] == "no":
                self.assertEqual(float(t["seg_modelo"]), 0)
        info = json.loads((s3 / "informe_comun_sin_conexion.json").read_text(encoding="utf-8"))
        self.assertEqual(info["agente_modelo"]["pares_con_modelo"], len(con_modelo))
        self.assertEqual(info["intentos_conexion"], 0)


if __name__ == "__main__":
    unittest.main()
