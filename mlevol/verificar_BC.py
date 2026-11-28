"""
verificar_BC.py
Descarga, de las dos versiones de cada par, los archivos donde están los cambios
de los grupos B y C de C100, guarda la lista de archivos de cada versión y el
commit exacto de cada tag, y lo empaqueta todo en ~/Documents/verificacion_BC.zip.

Solo lee de Hugging Face. No toca el repo de Joan ni el Excel.
Uso (Git Bash):
    cd ~/Documents/agente_c100
    source venv/Scripts/activate
    python verificar_BC.py
"""
import json
import os
import shutil
import sys
from pathlib import Path

from huggingface_hub import HfApi, hf_hub_download

# El token es opcional (los 20 datasets son públicos). Nunca se imprime.
TOKEN = os.environ.get("HF_TOKEN") or None

SALIDA = Path.home() / "Documents" / "verificacion_BC"
MAX_BYTES = 5 * 1024 * 1024  # no baja archivos de más de 5 MB

# par: (repositorio, versión A, versión B, archivos citados en el documento)
PARES = {
    "P01": ("bearda/croissantminer",
            "685c682db0ab9542380fa5224ac7a05ecb7cdf7a",
            "0432607edb72789b7772a42f595ae8b4189abad9",
            ["croissant.json", "README.md"]),
    "P02": ("bearda/croissantminer",
            "0432607edb72789b7772a42f595ae8b4189abad9",
            "0e4474be4a31bb52c16829f06093958d1c410938",
            ["croissant.json", "README.md"]),
    "P03": ("UKPLab/scicoqa", "v1.0", "v1.1", ["README.md"]),
    "P04": ("Congi-libya/bayan-simplification-corpus", "v0", "v1", ["README.md"]),
    "P05": ("Poindexter-Labs/PDL-Bench", "v2.0", "v2.1", ["README.md", "eval.yaml"]),
    "P06": ("CLERC-DATA/epee", "v0.1", "v0.2", ["README.md", "BENCHMARK.md"]),
    "P07": ("AUEB-NLP/greek-bar-bench", "v1.0-emnlp2025", "v2.0", ["README.md"]),
    "P08": ("CLERC-DATA/epee", "v0.2", "v0.3", ["README.md", "BENCHMARK.md"]),
    "P09": ("Poindexter-Labs/PDL-Bench", "v1", "v2.0", ["README.md"]),
    "P10": ("dk-crazydiv/huggingface-modelhub",
            "abd32632df97c0c11f61c5a026ddc4fb9e62aaec",
            "ea3ef1b3abb77866dd2e7a27f1d30cd9fe5bb732",
            ["dataset_infos.json", "README.md"]),
    "P11": ("DFKI-SLT/science_ie",
            "f14b8b8105f4df32081319ebc32886b3e24593d6",
            "263dea70250d7b60f7b56d80d0f7633eaaba4b56",
            ["README.md"]),
    "P13": ("yflantmy/DecisionRobust", "v1.0.0", "v1.1.0",
            ["README.md", "CHANGELOG.md", "MANIFEST.json", "dataset_info.json"]),
    "P16": ("ArtificialAnalysis/AA-Omniscience-Public",
            "84eb6366703814122cd5bb1e597be37d4a9375fc",
            "15d6df3b7e097c8ece6eb941fe66461659209963",
            ["README.md"]),
    "P17": ("agents-last-exam/agents-last-exam",
            "v1.1-pre-final-20261014", "v1.1-before-122-sync-20261022",
            ["README.md", "release-v1.1.json", "task_release_statuses.json", "eval.yaml"]),
    "P20": ("armnet/armnetbench_v01_lerobot_so101",
            "bae2b96893161c63b2a6155a850b16de38b262c5",
            "2e5e89aee0e7f081078d9d6ab3b279fc4b83ea84",
            ["README.md"]),
}


def main():
    api = HfApi(token=TOKEN)
    if SALIDA.exists():
        shutil.rmtree(SALIDA)
    SALIDA.mkdir(parents=True)
    informe = {}

    for par, (repo, rev_a, rev_b, archivos) in PARES.items():
        print(f"[{par}] {repo}", flush=True)
        info = {"repo": repo, "versiones": {}}

        # Commit exacto de cada tag del repositorio
        try:
            refs = api.list_repo_refs(repo, repo_type="dataset")
            info["tags"] = {t.name: t.target_commit for t in refs.tags}
            info["ramas"] = {b.name: b.target_commit for b in refs.branches}
        except Exception as e:
            info["tags_error"] = f"{type(e).__name__}: {e}"

        for etiqueta, rev in (("A", rev_a), ("B", rev_b)):
            v = {"revision": rev, "archivos": {}}
            carpeta = SALIDA / par / etiqueta
            carpeta.mkdir(parents=True, exist_ok=True)

            # Lista completa de archivos de esa versión, con tamaño
            try:
                arbol = api.list_repo_tree(repo, repo_type="dataset", revision=rev,
                                           recursive=True)
                lista = sorted(
                    (f.path, getattr(f, "size", None))
                    for f in arbol if getattr(f, "size", None) is not None
                )
                (carpeta / "_lista_archivos.txt").write_text(
                    "\n".join(f"{size}\t{path}" for path, size in lista), encoding="utf-8")
                tamanos = dict(lista)
                v["n_archivos"] = len(lista)
            except Exception as e:
                tamanos = {}
                v["lista_error"] = f"{type(e).__name__}: {e}"

            # Archivos citados (si un nombre no está en la raíz, busca su ruta)
            for nombre in archivos:
                ruta = nombre
                if tamanos and nombre not in tamanos:
                    candidatos = [p for p in tamanos if p.split("/")[-1] == nombre]
                    if not candidatos:
                        v["archivos"][nombre] = "no existe en esta versión"
                        continue
                    ruta = candidatos[0]
                if tamanos.get(ruta, 0) and tamanos[ruta] > MAX_BYTES:
                    v["archivos"][ruta] = f"omitido: {tamanos[ruta]} bytes"
                    continue
                try:
                    local = hf_hub_download(repo, ruta, repo_type="dataset",
                                            revision=rev, token=TOKEN)
                    destino = carpeta / ruta
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(local, destino)
                    v["archivos"][ruta] = "ok"
                except Exception as e:
                    v["archivos"][ruta] = f"error: {type(e).__name__}"
            info["versiones"][etiqueta] = v
            print(f"   {etiqueta} {rev[:12]}: {v.get('n_archivos', '?')} archivos; "
                  + ", ".join(f"{k}={s}" for k, s in v["archivos"].items()), flush=True)
        informe[par] = info

    (SALIDA / "_informe.json").write_text(
        json.dumps(informe, indent=2, ensure_ascii=False), encoding="utf-8")
    zip_path = shutil.make_archive(str(SALIDA), "zip", root_dir=SALIDA)
    print(f"\nListo: {zip_path}")


if __name__ == "__main__":
    sys.exit(main())