"""
`python -m mlevol descargar` contra un Hub de Hugging Face SIMULADO (sin red), para las pruebas.

    python mlevol/tests/_hub_simulado.py <repositorio.json> <argumentos de descargar…>

<repositorio.json>: {"repo": "o/d", "revisiones": {"<sha de 40>": {"<ruta>": {"archivo": "<ruta local>",
"size": <tamaño que declara el árbol, opcional>}}}}.

Se sustituyen, en memoria y solo en este proceso, las llamadas al Hub que hacen la descarga y el agente:
HfApi.dataset_info, HfApi.list_repo_tree / list_repo_tree, HfApi.list_repo_commits, hf_hub_download y
HfFileSystem.open. hf_hub_download sin local_dir escribe en la caché de HF con su estructura real
(snapshots/<sha>/<ruta>), así que después el análisis SIN conexión (`python -m mlevol --sin-conexion`, que usa el
huggingface_hub de verdad) la encuentra. Se cuentan las llamadas en <salida>/hub_simulado.json.
"""
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "mlevol"))
from integracion import bloqueador  # noqa: E402

bloqueador.instalar()                    # la descarga ligera no puede cargar pandas, pyarrow ni nada de Joan


class RepoFile(SimpleNamespace):         # el agente mira type(x).__name__ == "RepoFile"
    pass


def main():
    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    argv = sys.argv[2:]
    salida = Path(argv[argv.index("--salida") + 1])
    repo = spec["repo"]
    revs = spec["revisiones"]
    t0 = datetime(2025, 1, 1, tzinfo=timezone.utc)
    llamadas = {"list_repo_tree": 0, "hf_hub_download_cache": 0, "hf_hub_download_local_dir": 0,
                "hffs_open": 0, "dataset_info": 0, "list_repo_commits": 0}

    def archivo(rev, ruta):
        return Path(revs[rev][ruta]["archivo"])

    def arbol(repo_id, *a, revision=None, **k):
        llamadas["list_repo_tree"] += 1
        return [RepoFile(path=r, size=d.get("size", Path(d["archivo"]).stat().st_size), blob_id=f"{rev_id(revision, r)}",
                         lfs=None) for r, d in sorted(revs[revision].items())]

    def rev_id(rev, ruta):         # contenido igual -> mismo id (como el blob_id de git)
        return hashlib.sha1(Path(revs[rev][ruta]["archivo"]).read_bytes()).hexdigest()

    os.environ["HF_HUB_CACHE"] = str((salida / "descarga" / "joan_hf_cache").resolve())   # antes de importarlo
    import huggingface_hub
    from huggingface_hub import constants

    def bajar(repo_id=None, filename=None, *a, revision=None, local_dir=None, **k):
        if filename is None and a:
            filename = a[0]
        origen = archivo(revision, filename)
        if local_dir:
            destino = Path(local_dir) / filename
            llamadas["hf_hub_download_local_dir"] += 1
        else:
            destino = Path(constants.HF_HUB_CACHE) / ("datasets--" + repo_id.replace("/", "--")) / "snapshots" / \
                revision / filename
            llamadas["hf_hub_download_cache"] += 1
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origen, destino)
        return str(destino)

    class HfApiSimulada:
        def __init__(self, *a, **k):
            pass

        def dataset_info(self, repo_id, revision=None, **k):
            llamadas["dataset_info"] += 1
            return SimpleNamespace(sha=revision or sorted(revs)[-1], created_at=t0, downloads=1, likes=0)

        def list_repo_tree(self, repo_id, *a, **k):
            return arbol(repo_id, *a, **k)

        def list_repo_commits(self, repo_id, revision=None, **k):
            llamadas["list_repo_commits"] += 1
            orden = sorted(revs)
            return [SimpleNamespace(commit_id=s, created_at=t0 + timedelta(days=i), authors=["alguien"])
                    for i, s in enumerate(orden[:orden.index(revision) + 1])][::-1]

    class HfFileSystemSimulado:
        def __init__(self, *a, **k):
            pass

        def open(self, ruta, modo="rb", **k):
            llamadas["hffs_open"] += 1
            resto = ruta.split("@", 1)[1]
            rev, r = resto.split("/", 1)
            return open(archivo(rev, r), "rb")

    huggingface_hub.HfApi = HfApiSimulada
    huggingface_hub.list_repo_tree = arbol
    huggingface_hub.hf_hub_download = bajar
    huggingface_hub.HfFileSystem = HfFileSystemSimulado
    os.environ.setdefault("HF_TOKEN", "simulado")

    from integracion import descarga
    codigo = descarga.main(argv)
    (salida / "hub_simulado.json").write_text(json.dumps(llamadas), encoding="utf-8")
    return codigo


if __name__ == "__main__":
    sys.exit(main())
