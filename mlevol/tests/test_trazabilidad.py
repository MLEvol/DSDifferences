"""Semilla de Ollama y trazabilidad de las respuestas nuevas (23-nov). Sin red: Ollama está simulado."""

import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _ayuda  # noqa: F401  (añade la raíz del proyecto a sys.path)

from agente import config
from agente.llm import backends, respuestas


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _urlopen_falso(url, timeout=None):
    if url.endswith("/api/tags"):
        return _Resp(json.dumps({"models": [{"name": "qwen2.5:7b", "digest": "abc123"},
                                            {"name": "otro:latest", "digest": "zzz"}]}).encode())
    if url.endswith("/api/version"):
        return _Resp(b'{"version": "0.40.17"}')
    raise AssertionError(url)


class TestTrazabilidad(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="agente_test_"))
        self.antes = (config.OLLAMA_VERSION, config.OLLAMA_DIGEST, os.environ.get("OLLAMA_SEED"))
        os.environ.pop("OLLAMA_SEED", None)

    def tearDown(self):
        config.OLLAMA_VERSION, config.OLLAMA_DIGEST, seed = self.antes
        if seed is not None:
            os.environ["OLLAMA_SEED"] = seed
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_semilla_en_las_opciones_de_ollama(self):
        enviado = {}

        def post_falso(url, cabeceras, cuerpo, timeout=600):
            enviado.update(cuerpo)
            return {"message": {"content": "{}"}}
        with mock.patch.object(backends, "_post", post_falso):
            backends.llamar_modelo("ollama", "qwen2.5:7b", "hola")
            self.assertEqual(enviado["options"]["seed"], 42)
            os.environ["OLLAMA_SEED"] = "7"
            backends.llamar_modelo("ollama", "qwen2.5:7b", "hola", temperatura=0.3)
            self.assertEqual(enviado["options"]["seed"], 7)
            self.assertEqual(enviado["options"]["temperature"], 0.3)

    def test_comprobar_ollama_guarda_version_y_digest(self):
        with mock.patch.object(backends.urllib.request, "urlopen", _urlopen_falso):
            backends.comprobar_ollama("qwen2.5:7b")
        self.assertEqual((config.OLLAMA_VERSION, config.OLLAMA_DIGEST), ("0.40.17", "abc123"))

    def test_respuesta_nueva_de_ollama_lleva_trazabilidad(self):
        config.OLLAMA_VERSION, config.OLLAMA_DIGEST = "0.40.17", "abc123"
        ruta = self.tmp / "1_version_A.json"
        with mock.patch.object(respuestas, "llamar_modelo", return_value=('{"a": 1}', {})):
            self.assertEqual(respuestas.preguntar("ollama", "qwen2.5:7b", "p", ruta), {"a": 1})
        g = json.loads(ruta.read_text(encoding="utf-8"))
        self.assertEqual((g["ollama_version"], g["modelo_digest"], g["seed"]), ("0.40.17", "abc123", 42))

    def test_otros_backends_guardan_null(self):
        config.OLLAMA_VERSION, config.OLLAMA_DIGEST = "0.40.17", "abc123"
        ruta = self.tmp / "r.json"
        with mock.patch.object(respuestas, "llamar_modelo", return_value=('{"a": 1}', {})):
            respuestas.preguntar("hf", "openai/gpt-oss-120b", "p", ruta)
        g = json.loads(ruta.read_text(encoding="utf-8"))
        self.assertEqual((g["ollama_version"], g["modelo_digest"], g["seed"]), (None, None, None))

    def test_la_cache_sigue_dependiendo_solo_de_modelo_y_prompt(self):
        """Una respuesta guardada antes del 23-nov (sin esos campos) se reutiliza sin reescribirla."""
        ruta = self.tmp / "viejo.json"
        texto = json.dumps({"backend": "ollama", "modelo": "qwen2.5:7b", "prompt": "p", "respuesta": {"vieja": True}})
        ruta.write_text(texto, encoding="utf-8")
        config.OLLAMA_VERSION, config.OLLAMA_DIGEST = "otra", "otro"
        with mock.patch.object(respuestas, "llamar_modelo", side_effect=AssertionError("no debe llamar")):
            self.assertEqual(respuestas.preguntar("ollama", "qwen2.5:7b", "p", ruta), {"vieja": True})
        self.assertEqual(ruta.read_text(encoding="utf-8"), texto)


if __name__ == "__main__":
    unittest.main()
