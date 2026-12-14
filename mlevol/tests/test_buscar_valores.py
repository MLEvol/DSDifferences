"""mlevol/servidor/buscar_valores.sh (encargo E, 14-dic): exclusiones, avisos de segmentos de ruta y --solo-nuevos.

Cada prueba crea un repositorio git temporal con una plantilla de valores INVENTADOS (nunca los reales) y ejecuta el
script con bash. Sin red. git corre con una configuración aislada y vacía (GIT_CONFIG_GLOBAL a un archivo vacío del
directorio temporal, GIT_CONFIG_NOSYSTEM=1): la configuración del usuario no se lee ni se toca."""

import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "servidor" / "buscar_valores.sh"
SERVIDOR = "zq-servidor.inventado.example"          # valor completo inventado
RARO = "zqcarpetarara"                              # segmento raro de una ruta inventada
VALORES = f'''export SERVIDOR_GPU="{SERVIDOR}"
export USUARIO=""
export CARPETA_MASIVA="/srv/datos/{RARO}/zq"
'''
# CARPETA_MASIVA: parte 2 "srv" (corta), parte 3 "datos" (corriente), parte 4 RARO (aviso), parte 5 "zq" (corta)


@unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "sin bash o sin git")
class TestBuscarValores(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="mlv_bv_"))
        self.repo = self.dir / "repo"
        self.repo.mkdir()
        self.valores = self.dir / "valores_inventados.sh"          # fuera del repositorio, como en los otros repos
        self.valores.write_text(VALORES, encoding="utf-8", newline="\n")
        vacia = self.dir / "gitconfig_vacia"
        vacia.write_text("", encoding="utf-8")
        self.env_git = {k: v for k, v in os.environ.items() if not k.startswith(("BUSCAR_VALORES_", "GIT_"))}
        self.env_git.update(GIT_CONFIG_GLOBAL=str(vacia), GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="prueba",
                            GIT_AUTHOR_EMAIL="prueba@example.invalid", GIT_COMMITTER_NAME="prueba",
                            GIT_COMMITTER_EMAIL="prueba@example.invalid")
        self.git("init", "-q")
        self.git("symbolic-ref", "HEAD", "refs/heads/prueba")

    def tearDown(self):
        def solo_lectura(funcion, ruta, _):      # en Windows los objetos de .git son de solo lectura
            os.chmod(ruta, stat.S_IWRITE)
            funcion(ruta)
        shutil.rmtree(self.dir, onerror=solo_lectura)

    def git(self, *args):
        r = subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True, env=self.env_git)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def escribir(self, ruta, texto):
        p = self.repo / ruta
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texto, encoding="utf-8", newline="\n")

    def confirmar(self, mensaje="c"):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", mensaje)

    def ejecutar(self, *args, **env_extra):
        env = dict(self.env_git, USERNAME="zqnadie", USER="zqnadie", **env_extra)
        r = subprocess.run(["bash", SCRIPT.as_posix(), *args, self.valores.as_posix()], cwd=self.repo,
                           capture_output=True, text=True, encoding="utf-8", env=env)
        salida = r.stdout + r.stderr
        self.assertNotIn(SERVIDOR, salida, "el script no debe escribir nunca un valor")
        self.assertNotIn(RARO, salida, "el script no debe escribir nunca un segmento")
        return r.returncode, salida

    # --- valores completos y segmentos --------------------------------------------------------------------------
    def test_valor_completo_da_salida_1(self):
        self.escribir("docs/a.md", f"línea 1\nssh {SERVIDOR}\n")
        codigo, salida = self.ejecutar()
        self.assertEqual(codigo, 1, salida)
        self.assertIn("ENCONTRADO SERVIDOR_GPU en:", salida)
        self.assertIn("docs/a.md:2", salida)

    def test_segmento_corriente_no_avisa(self):
        self.escribir("a.txt", "datos\nsrv\nzq\n")
        codigo, salida = self.ejecutar()
        self.assertEqual(codigo, 0, salida)
        self.assertNotIn("AVISOS", salida)
        self.assertNotIn("de la ruta", salida)

    def test_segmento_raro_avisa_sin_cambiar_la_salida(self):
        self.escribir("scripts/b.sh", f"echo {RARO}\n")
        codigo, salida = self.ejecutar()
        self.assertEqual(codigo, 0, salida)
        self.assertIn("AVISOS", salida)
        self.assertIn("CARPETA_MASIVA (parte 4 de la ruta) en:", salida)
        self.assertIn("scripts/b.sh:1", salida)
        self.assertNotIn("ENCONTRADO", salida)

    def test_palabras_y_umbral_configurables(self):
        self.escribir("scripts/b.sh", f"echo {RARO}\n")
        codigo, salida = self.ejecutar(BUSCAR_VALORES_PALABRAS=RARO.upper())
        self.assertEqual((codigo, "AVISOS" in salida), (0, False), salida)
        codigo, salida = self.ejecutar(BUSCAR_VALORES_MIN_SEGMENTO="20")
        self.assertEqual((codigo, "AVISOS" in salida), (0, False), salida)

    # --- exclusiones ------------------------------------------------------------------------------------------------
    def test_datos_de_joan_ignorados(self):
        self.escribir("data/run_1/x.csv", f"id,owner\n1,{SERVIDOR}\n")
        codigo, salida = self.ejecutar()
        self.assertEqual(codigo, 0, salida)
        self.assertIn("IGNORADO", salida)
        self.assertIn("data/run_*/ (datos de Joan): 1 coincidencia(s) en 1 archivo(s)", salida)
        self.assertIn("SERVIDOR_GPU en data/run_1/x.csv:2", salida)

    def test_exclusiones_por_variable_y_por_archivo(self):
        self.escribir("notas/c.md", f"{SERVIDOR}\n")
        self.escribir("otros/d.md", f"{SERVIDOR}\n")
        self.assertEqual(self.ejecutar()[0], 1)
        self.escribir(".buscar_valores_excluir", "# comentario\notros/\n")
        codigo, salida = self.ejecutar(BUSCAR_VALORES_EXCLUIR="notas/*.md")
        self.assertEqual(codigo, 0, salida)
        self.assertIn("notas/*.md (BUSCAR_VALORES_EXCLUIR): 1 coincidencia(s)", salida)
        self.assertIn("otros/ (.buscar_valores_excluir): 1 coincidencia(s)", salida)

    def test_identico_a_upstream_ignorado(self):
        self.escribir("src/joan.py", f"# {SERVIDOR}\n")
        self.confirmar()
        self.git("update-ref", "refs/remotes/upstream/main", "HEAD")
        codigo, salida = self.ejecutar()
        self.assertEqual(codigo, 0, salida)
        self.assertIn("idéntico a upstream/main: 1 coincidencia(s) en 1 archivo(s)", salida)
        self.escribir("src/joan.py", f"# {SERVIDOR}\n# cambio nuestro\n")       # ya no es idéntico: cuenta
        codigo, salida = self.ejecutar()
        self.assertEqual(codigo, 1, salida)
        self.assertIn("src/joan.py:1", salida)
        codigo, salida = self.ejecutar(BUSCAR_VALORES_UPSTREAM="otra/rama")
        self.assertIn("otra/rama no existe en este repositorio", salida)

    # --- --solo-nuevos ---------------------------------------------------------------------------------------------
    def test_solo_nuevos(self):
        self.escribir("viejo.md", f"{SERVIDOR}\n")
        self.confirmar()
        self.git("update-ref", "refs/remotes/origin/prueba", "HEAD")
        self.assertEqual(self.ejecutar()[0], 1)                       # completo: el archivo viejo cuenta
        codigo, salida = self.ejecutar("--solo-nuevos")
        self.assertEqual(codigo, 0, salida)                           # respecto a origin/prueba no ha cambiado
        self.assertIn("Nada que revisar", salida)
        self.escribir("nuevo.md", f"{SERVIDOR}\n")                    # no rastreado
        codigo, salida = self.ejecutar("--solo-nuevos")
        self.assertEqual(codigo, 1, salida)
        self.assertIn("nuevo.md:1", salida)
        self.assertNotIn("viejo.md", salida)
        (self.repo / "nuevo.md").unlink()
        self.escribir("limpio.md", "nada\n")
        self.confirmar()                                              # confirmado después de origin/prueba
        codigo, salida = self.ejecutar("--solo-nuevos")
        self.assertEqual(codigo, 0, salida)
        self.assertIn("Se revisan 1 archivo(s)", salida)
        codigo, salida = self.ejecutar("--solo-nuevos", "HEAD~1")    # referencia explícita
        self.assertEqual(codigo, 0, salida)
        self.assertIn("respecto a HEAD~1", salida)

    def test_solo_nuevos_sin_referencia(self):
        self.escribir("a.md", "x\n")
        self.confirmar()
        codigo, salida = self.ejecutar("--solo-nuevos")              # no hay origin/prueba
        self.assertEqual(codigo, 2, salida)
        self.assertIn("No existe la referencia origin/prueba", salida)

    def test_ayuda(self):
        r = subprocess.run(["bash", SCRIPT.as_posix(), "-h"], cwd=self.repo, capture_output=True, text=True,
                           encoding="utf-8", env=self.env_git)
        self.assertEqual(r.returncode, 0)
        for texto in ("--solo-nuevos", "AVISOS", "IGNORADO", "BUSCAR_VALORES_EXCLUIR", "upstream/main"):
            self.assertIn(texto, r.stdout)


if __name__ == "__main__":
    unittest.main()
