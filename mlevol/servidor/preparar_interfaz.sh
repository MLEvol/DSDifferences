#!/usr/bin/env bash
# La interfaz de Joan con los resultados de la ejecución real, en una COPIA aparte del repositorio con la propuesta
# de mlevol/docs/propuesta_joan_interfaz/ aplicada. La rama mlevol/integracion no se toca (ni ui/ ni warehouse/).
# Ver mlevol/docs/ejecucion_real_servidor.md, sección «La interfaz».
#
# Máquina: la que vaya a mostrar la interfaz (laptop con Git Bash en Windows, o Linux/macOS con bash).
# Lee los valores de mlevol/servidor/valores_servidor.sh (SERVIDOR_GPU, USUARIO, HOME_SERVIDOR, RESULTADOS_LOCAL,
# COPIA_INTERFAZ y, si quieres, VENV_INTERFAZ). Ninguna ruta fija.
#
# Uso, desde la raíz del repositorio (los pasos, en este orden):
#     bash mlevol/servidor/preparar_interfaz.sh traer <ejecucion>     # p. ej. ejecucion_real_20261209 (scp + tar)
#     bash mlevol/servidor/preparar_interfaz.sh copia                  # git clone + git apply de la propuesta
#     bash mlevol/servidor/preparar_interfaz.sh warehouse <ejecucion>  # build_warehouse.py de cada run_dir combinado
#     bash mlevol/servidor/preparar_interfaz.sh abrir <run_dir>        # p. ej. run_mlevol_srv_a_fork (streamlit)
# Variables opcionales: ORIGEN_REPO (por defecto el fork de GitHub), RAMA (mlevol/integracion).
set -u

AQUI=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(cd "$AQUI/../.." && pwd)
VALORES=${VALORES:-$AQUI/valores_servidor.sh}
ORIGEN_REPO=${ORIGEN_REPO:-https://github.com/MLEvol/DSDifferences.git}
RAMA=${RAMA:-mlevol/integracion}
PROPUESTA=mlevol/docs/propuesta_joan_interfaz/propuesta.diff

die() { echo "ERROR: $*" >&2; exit 1; }
[ -f "$VALORES" ] || die "no existe $VALORES (cópialo de valores_servidor.ejemplo.sh y rellénalo)"
# shellcheck disable=SC1090
source "$VALORES"
for v in RESULTADOS_LOCAL COPIA_INTERFAZ; do [ -n "${!v-}" ] || die "falta $v en $VALORES"; done

python_de() {   # el python de un venv (Windows: Scripts/python.exe; Linux/macOS: bin/python)
    if [ -x "$1/Scripts/python.exe" ]; then echo "$1/Scripts/python.exe"; else echo "$1/bin/python"; fi
}
venv_interfaz() {
    local v=${VENV_INTERFAZ:-$COPIA_INTERFAZ/venv}
    if [ ! -d "$v" ]; then
        echo "Creo el venv $v con requirements.txt de Joan (dbt, streamlit)..." >&2
        ${PYTHON:-python} -m venv "$v" || die "no se pudo crear el venv"
        "$(python_de "$v")" -m pip install -r "$COPIA_INTERFAZ/requirements.txt" >&2 || die "pip install falló"
    fi
    echo "$v"
}

paso=${1:-}
case "$paso" in
traer)
    ejec=${2:?falta el nombre de la ejecución, p. ej. ejecucion_real_20261209}
    for v in SERVIDOR_GPU USUARIO HOME_SERVIDOR; do [ -n "${!v-}" ] || die "falta $v en $VALORES"; done
    mkdir -p "$RESULTADOS_LOCAL"
    scp "$USUARIO@$SERVIDOR_GPU:$HOME_SERVIDOR/resultados/${ejec}_ligero.tar.gz" "$RESULTADOS_LOCAL/" \
        || die "scp falló"
    # --force-local: en Git Bash, una ruta con «C:» no es un servidor remoto para tar
    tar --force-local -xzf "$RESULTADOS_LOCAL/${ejec}_ligero.tar.gz" -C "$RESULTADOS_LOCAL" || die "tar falló"
    ls "$RESULTADOS_LOCAL/$ejec/run_dir/combinado" ;;
copia)
    [ -e "$COPIA_INTERFAZ" ] && die "$COPIA_INTERFAZ ya existe: bórralo tú o usa otra COPIA_INTERFAZ"
    git clone --branch "$RAMA" "$ORIGEN_REPO" "$COPIA_INTERFAZ" || die "git clone falló"
    git -C "$COPIA_INTERFAZ" apply --check "$PROPUESTA" || die "la propuesta no aplica sobre esta copia"
    git -C "$COPIA_INTERFAZ" apply "$PROPUESTA"
    echo "Copia en $COPIA_INTERFAZ, commit $(git -C "$COPIA_INTERFAZ" rev-parse --short HEAD), con la propuesta:"
    git -C "$COPIA_INTERFAZ" status --short ;;
warehouse)
    ejec=${2:?falta el nombre de la ejecución}
    [ -d "$COPIA_INTERFAZ" ] || die "haz antes: preparar_interfaz.sh copia"
    py=$(python_de "$(venv_interfaz)")
    dir_py=$(dirname "$py")
    ok=0
    for rd in "$RESULTADOS_LOCAL/$ejec"/run_dir/combinado/run_mlevol_*; do
        [ -d "$rd" ] || die "no hay run_dir combinados en $RESULTADOS_LOCAL/$ejec/run_dir/combinado"
        log="$RESULTADOS_LOCAL/$ejec/dbt_interfaz_$(basename "$rd").log"
        echo "== $(basename "$rd") (registro: $log)"
        (cd "$COPIA_INTERFAZ" && PATH="$dir_py:$PATH" HF_TOKEN=sin_conexion "$py" src/build_warehouse.py \
            --run-dir "$rd") > "$log" 2>&1
        grep -E "Done\. PASS=" "$log" | tail -1
        grep -q "Completed successfully" "$log" || { echo "   dbt FALLÓ: mira $log"; ok=1; }
    done
    ls "$COPIA_INTERFAZ/data/warehouse"
    exit $ok ;;
abrir)
    rd=${2:?falta el run_dir, p. ej. run_mlevol_srv_a_fork}
    py=$(python_de "$(venv_interfaz)")
    db="$COPIA_INTERFAZ/data/warehouse/$rd.duckdb"
    [ -f "$db" ] || die "no existe $db (haz antes: preparar_interfaz.sh warehouse <ejecucion>)"
    cd "$COPIA_INTERFAZ" && WAREHOUSE_PATH="$db" "$py" -m streamlit run ui/app.py ;;
*)
    sed -n '2,17p' "$0"; exit 2 ;;
esac
