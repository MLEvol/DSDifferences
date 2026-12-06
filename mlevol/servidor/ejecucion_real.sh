#!/usr/bin/env bash
# Ejecución real en el servidor de GPU: mudanza, análisis sin conexión de srv_a_fork y srv_b2 (herramienta de Joan +
# agente con Ollama en todos los pares), carpetas run_dir para el warehouse de Joan, comprobaciones y limpieza.
# El plan completo, con el porqué de cada paso y los tiempos: mlevol/docs/ejecucion_real_servidor.md.
#
# Máquina: el servidor de GPU (bash), dentro de tmux. Se lanza desde el clon del repositorio:
#     bash mlevol/servidor/ejecucion_real.sh <paso> [medición]
# Pasos, en orden:
#     entorno      escribe $HOME_SERVIDOR/entorno_mlevol.sh (rutas, temporales y cachés en $TEMPORALES, sin conexión)
#     venv         crea venv/ con requirements.txt de Joan y mlevol/requirements.txt
#     mudanza      mueve $DATOS_VIEJOS/mediciones a $DATASETS_DESTINO/mediciones (mv si es el mismo sistema de
#                  archivos; si no, rsync sin borrar el origen)
#     ollama       comprueba el Ollama compartido y qwen2.5:7b (nunca arranca ni descarga nada)
#     preparar     carpetas de resultados en el home con enlaces a las descargas
#     analizar     python -m mlevol --sin-conexion en srv_a_fork y srv_b2 (o solo la medición indicada)
#     run_dir      carpetas data/run_<id>/ de Joan (variantes joan/ y combinado/)
#     dbt          src/build_warehouse.py con las variantes joan/ (comprobación)
#     comprobar    pares, intentos de conexión, comparación con el 1-dic y dbt
#     empaquetar   .tar.gz de lo ligero para traer a la laptop
#     ligeros      copia los resultados ligeros anteriores a $HOME_SERVIDOR/resultados/previos/
#     vaciar       borra $DATOS_VIEJOS elemento a elemento, con confirmación para cada uno
# Cada paso deja su registro en $EJECUCION/registros/<paso>.log y anota su duración en $EJECUCION/tiempos_pasos.tsv.
# Lee los valores de mlevol/servidor/valores_servidor.sh (fuera de Git). No contiene ninguna ruta real.
set -u
set -o pipefail

AQUI=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(cd "$AQUI/../.." && pwd)
VALORES=${VALORES:-$AQUI/valores_servidor.sh}
MODELO=${MODELO:-qwen2.5:7b}
HORAS=24           # umbral entre sesiones de commits (criterio B y versiones por sesión): decisión del asesor
MAX_MB=500         # tope de Joan: suma de las dos versiones de un par, MB de 1024²
MEDICIONES_TODAS="srv_a_fork srv_b2"
ESPERADOS_srv_a_fork=${ESPERADOS_srv_a_fork:-31}
ESPERADOS_srv_b2=${ESPERADOS_srv_b2:-157}
CONOCIDOS=${CONOCIDOS:-J0017}  # J0017 (identical_content) falla sin conexión: falta la información de la revisión
NO_ALEATORIA_srv_b2="elegibles conocidos de corridas anteriores de Joan (no es una muestra aleatoria)"

die() { echo "ERROR: $*" >&2; exit 1; }
confirmar() {   # pide escribir «si»; lee de la terminal aunque la salida vaya al registro
    local r
    read -r -p "$1 [escribe si para seguir] " r < /dev/tty
    [ "$r" = "si" ]
}
aviso_tmux() { [ -n "${TMUX-}" ] || echo "AVISO: no estás dentro de tmux; si se corta la conexión, el paso se para (tmux new -s real)."; }

cargar_valores() {
    [ -f "$VALORES" ] || die "no existe $VALORES (cópialo de valores_servidor.ejemplo.sh y rellénalo a mano)"
    # shellcheck disable=SC1090
    source "$VALORES"
    local v
    for v in DATOS_VIEJOS HOME_SERVIDOR TEMPORALES DATASETS_DESTINO MODELOS_OLLAMA; do
        [ -n "${!v-}" ] || die "falta $v en $VALORES"
    done
    ENTORNO=$HOME_SERVIDOR/entorno_mlevol.sh
}
cargar_entorno() {
    cargar_valores
    [ -f "$ENTORNO" ] || die "no existe $ENTORNO: haz antes el paso «entorno»"
    # shellcheck disable=SC1090
    source "$ENTORNO"
    INFORME=$EJECUCION/informe_ejecucion_real.md
    mkdir -p "$EJECUCION/registros"
}
registro() {    # todo lo que sigue va también a $EJECUCION/registros/<paso>.log
    PASO=$1
    exec > >(tee -a "$EJECUCION/registros/$PASO.log") 2>&1
    T0=$(date +%s)
    echo "=== $PASO: inicio $(date '+%Y-%m-%d %H:%M:%S')"
    trap 'fin_paso $?' EXIT
}
fin_paso() {
    local t1
    t1=$(date +%s)
    printf '%s\t%s\t%s\t%s\n' "$PASO" "$(date -d "@$T0" '+%Y-%m-%d %H:%M:%S')" "$((t1 - T0))" "$1" \
        >> "$EJECUCION/tiempos_pasos.tsv"
    echo "=== $PASO: fin $(date '+%Y-%m-%d %H:%M:%S') ($((t1 - T0)) s, código $1)"
}
mediciones_de() { if [ -n "${1-}" ]; then echo "$1"; else echo "$MEDICIONES_TODAS"; fi; }

paso_entorno() {
    cargar_valores
    local nombre=${EJECUCION_NOMBRE:-ejecucion_real_$(date +%Y%m%d)}
    if [ -f "$ENTORNO" ]; then
        echo "Ya existe $ENTORNO:"; grep -E '^export (EJECUCION|REPO)=' "$ENTORNO"
        confirmar "¿Reescribirlo (EJECUCION=$HOME_SERVIDOR/resultados/$nombre)?" || { echo "No se cambia."; return 0; }
    fi
    {
        echo "# Generado por mlevol/servidor/ejecucion_real.sh entorno el $(date '+%Y-%m-%d %H:%M'). Cargar con:"
        echo "#     source $ENTORNO"
        echo "source \"$VALORES\""
        echo "export REPO=\"$REPO\""
        echo "export EJECUCION=\"$HOME_SERVIDOR/resultados/$nombre\""
        cat <<'FIN'
export MEDICIONES="$DATASETS_DESTINO/mediciones"   # descargas (datasets del grupo)
export PY="$REPO/venv/bin/python"
export TMPDIR="$TEMPORALES/tmp"                     # temporales y cachés: en el scratch, no en el home
export HF_HOME="$TEMPORALES/hf_home"
export XDG_CACHE_HOME="$TEMPORALES/cache"
export PIP_CACHE_DIR="$TEMPORALES/pip"
export HF_TOKEN=sin_conexion                        # de relleno: la ejecución no se conecta a Hugging Face
export HF_HUB_OFFLINE=1
export HF_HUB_DISABLE_TELEMETRY=1
export OLLAMA_URL="${OLLAMA_URL:-http://localhost:11434}"
mkdir -p "$TMPDIR" "$HF_HOME" "$XDG_CACHE_HOME" "$PIP_CACHE_DIR" "$EJECUCION/registros"
FIN
    } > "$ENTORNO"
    cargar_entorno
    registro entorno
    echo "Escrito $ENTORNO. EJECUCION=$EJECUCION"
    [ -f "$INFORME" ] || printf '# Ejecución real (%s)\n\nInforme de resultados: se queda en el servidor y en la laptop, NO va al repositorio.\n\n' \
        "$(date '+%Y-%m-%d')" > "$INFORME"
    echo "- Código: $(git -C "$REPO" rev-parse --short HEAD) ($(git -C "$REPO" rev-parse --abbrev-ref HEAD))" >> "$INFORME"
}

paso_venv() {
    cargar_entorno; registro venv; aviso_tmux
    local python=${PYTHON:-python3}
    "$python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
        || die "$python es anterior a 3.11 (hace falta 3.11 o más; Joan usa 3.12). Usa PYTHON=<otro> bash … venv"
    if [ -d "$REPO/venv" ]; then echo "venv/ ya existe: se reutiliza (pip install es idempotente)."
    else "$python" -m venv "$REPO/venv" || die "no se pudo crear venv/"; fi
    "$REPO/venv/bin/python" -m pip install --upgrade pip || die "pip falló"
    "$REPO/venv/bin/python" -m pip install -r "$REPO/requirements.txt" -r "$REPO/mlevol/requirements.txt" \
        || die "pip install falló"
    [ -x "$REPO/venv/bin/dbt" ] || die "no está venv/bin/dbt (build_warehouse lo necesita)"
    (cd "$REPO" && "$PY" mlevol/comprobar_upstream.py | tail -3) || die "comprobar_upstream.py falló"
    echo "- Python del venv: $("$PY" --version 2>&1)" >> "$INFORME"
}

paso_mudanza() {
    cargar_entorno; registro mudanza; aviso_tmux
    local origen=$DATOS_VIEJOS/mediciones destino=$MEDICIONES
    if [ ! -d "$origen" ]; then
        [ -d "$destino" ] && { echo "Ya está hecha: $destino existe y $origen no."; return 0; }
        die "no existe $origen"
    fi
    [ -e "$destino" ] && die "$destino ya existe: no se mezcla nada; míralo tú antes"
    [ -d "$DATASETS_DESTINO" ] || die "no existe $DATASETS_DESTINO"
    echo "Qué se mueve:"; du -sh "$origen"/* 2>/dev/null
    echo; df -P "$DATOS_VIEJOS" "$DATASETS_DESTINO"
    local dev_o dev_d
    dev_o=$(stat -c %d "$DATOS_VIEJOS") dev_d=$(stat -c %d "$DATASETS_DESTINO")
    if [ "$dev_o" = "$dev_d" ]; then
        echo "Mismo sistema de archivos (stat: dispositivo $dev_o): mv es instantáneo y no copia nada."
        confirmar "¿Mover $origen a $destino?" || die "cancelado"
        mv "$origen" "$destino" || die "mv falló"
    else
        echo "Sistemas de archivos distintos (dispositivos $dev_o y $dev_d): se copia con rsync y el origen NO se borra."
        command -v rsync > /dev/null || die "no hay rsync"
        confirmar "¿Copiar $origen a $destino con rsync -aH?" || die "cancelado"
        rsync -aH --info=progress2 "$origen/" "$destino/" || die "rsync falló (relánzalo: sigue donde iba)"
        local pendientes
        pendientes=$(rsync -aHn --itemize-changes "$origen/" "$destino/" | wc -l)
        [ "$pendientes" -eq 0 ] || die "rsync -n aún ve $pendientes diferencias: relanza el paso"
        echo "Copia comprobada (rsync -n: 0 diferencias). El origen se borra solo en el paso «vaciar», con tu confirmación."
    fi
    du -sh "$destino"/*
    echo "- Mudanza: $(date '+%Y-%m-%d %H:%M'), $( [ "$dev_o" = "$dev_d" ] && echo mv || echo rsync)" >> "$INFORME"
}

paso_ollama() {
    cargar_entorno; registro ollama
    local url=$OLLAMA_URL
    # El Ollama del servidor es compartido: aquí solo se pregunta. Nunca «ollama serve», «pull» ni nada en $MODELOS_OLLAMA.
    if ! curl -sf --max-time 10 "$url/api/version" > "$EJECUCION/ollama_version.json"; then
        die "Ollama no responde en $url. No arranco ningún «ollama serve» propio (el servidor es compartido): \
consúltalo con el responsable del servidor y vuelve a lanzar este paso."
    fi
    curl -sf --max-time 30 "$url/api/tags" > "$EJECUCION/ollama_tags.json" || die "no puedo leer $url/api/tags"
    local digest
    digest=$("$PY" - "$EJECUCION/ollama_tags.json" "$MODELO" <<'FIN'
import json, sys
modelos = json.load(open(sys.argv[1], encoding="utf-8")).get("models", [])
m = next((x for x in modelos if x.get("name") == sys.argv[2] or x.get("model") == sys.argv[2]), None)
print(m.get("digest", "") if m else "")
FIN
)
    [ -n "$digest" ] || die "el Ollama compartido no tiene $MODELO. No lo descargo: consúltalo con el responsable del servidor."
    {
        echo; echo "## Ollama"; echo
        echo "- Servicio: $(cat "$EJECUCION/ollama_version.json")"
        echo "- \`ollama --version\`: $(ollama --version 2>&1 | tr '\n' ' ')"
        echo "- Modelo: $MODELO, digest $digest"
        echo; echo '```'; ollama list 2>&1; echo '```'
    } | tee -a "$INFORME"
}

paso_preparar() {
    cargar_entorno; registro preparar
    local m src dst d fase0
    for m in $(mediciones_de "${1-}"); do
        src=$MEDICIONES/$m dst=$EJECUCION/$m
        [ -d "$src/descarga" ] && [ -d "$src/agente/cache" ] || die "$src no tiene descarga/ y agente/cache/ (¿mudanza hecha?)"
        [ -e "$dst" ] && die "$dst ya existe: para repetir, muévelo tú a otro nombre"
        mkdir -p "$dst/agente" "$dst/joan"
        # Las descargas se quedan en $MEDICIONES (datasets del grupo); los resultados y la caché nueva del modelo
        # (agente/resultados/*_llm) se escriben aquí, en el home.
        ln -s "$src/descarga" "$dst/descarga"
        ln -s "$src/agente/cache" "$dst/agente/cache"
        [ -L "$dst/descarga" ] && [ -L "$dst/agente/cache" ] || die "no se crearon los enlaces en $dst"
        if [ -f "$src/pares.csv" ]; then cp -p "$src/pares.csv" "$dst/pares.csv"
        elif [ -f "$src/pares_joan.csv" ]; then cp -p "$src/pares_joan.csv" "$dst/pares.csv"
        else die "$src no tiene pares.csv ni pares_joan.csv"; fi
        fase0=""
        for d in "$src"/joan/run_*; do
            [ -f "$d/funnel_summary.json" ] && [ -f "$d/eligibility_report.csv" ] || continue
            cp -rp "$d" "$dst/joan/"
            [ -n "$fase0" ] || fase0=$d
        done
        [ -n "$fase0" ] || die "$src no tiene la Fase 0 (joan/run_*/funnel_summary.json)"
        if [ -f "$src/versions.csv" ]; then cp -p "$src/versions.csv" "$dst/"; else cp -p "$fase0/versions.csv" "$dst/"; fi
        cp -p "$fase0/eligibility_report.csv" "$dst/"        # T-47: junto a versions.csv, como en Joan
        [ -f "$src/fases_joan.json" ] && cp -p "$src/fases_joan.json" "$dst/"
        echo "$m: $(($(wc -l < "$dst/pares.csv") - 1)) pares; Fase 0 de $(basename "$fase0"); enlaces:"
        ls -l "$dst/descarga" "$dst/agente/cache" | sed 's/^/    /'
    done
}

paso_analizar() {
    cargar_entorno; registro "analizar${1:+_$1}"; aviso_tmux
    local m rc t0 res=0
    for m in $(mediciones_de "${1-}"); do
        [ -L "$EJECUCION/$m/descarga" ] || die "haz antes: preparar ($EJECUCION/$m)"
        echo; echo "##### $m: python -m mlevol --sin-conexion --backend ollama --modelo $MODELO --horas $HORAS --max-dataset-mb $MAX_MB"
        t0=$(date +%s)
        (cd "$REPO" && "$PY" -u -m mlevol --sin-conexion --salida "$EJECUCION/$m" --backend ollama --modelo "$MODELO" \
            --horas "$HORAS" --max-dataset-mb "$MAX_MB")
        rc=$?
        echo "##### $m: código $rc en $(( $(date +%s) - t0 )) s (1 = algún par con error o intento de conexión: lo mira «comprobar»; $CONOCIDOS es conocido)"
        printf '%s\t%s\t%s\n' "analizar $m" "$(( $(date +%s) - t0 ))" "$rc" >> "$EJECUCION/tiempos_mediciones.tsv"
        [ "$rc" -le 1 ] || res=$rc
    done
    return $res
}

paso_run_dir() {
    cargar_entorno; registro run_dir
    local m var extra
    for m in $MEDICIONES_TODAS; do
        for var in joan combinado; do
            extra=()
            [ "$m" = srv_b2 ] && extra=(--no-aleatoria "$NO_ALEATORIA_srv_b2")
            mkdir -p "$EJECUCION/run_dir/$var"
            "$PY" "$REPO/mlevol/servidor/armar_run_dir.py" --salida "$EJECUCION/$m" --destino "$EJECUCION/run_dir/$var" \
                --nombre "run_mlevol_$m" --variante "$var" ${extra[@]+"${extra[@]}"} || die "armar_run_dir.py falló ($m, $var)"
        done
    done
}

paso_dbt() {
    cargar_entorno; registro dbt
    local m log res=0
    mkdir -p "$EJECUCION/warehouse"
    for m in $MEDICIONES_TODAS; do
        log=$EJECUCION/registros/dbt_joan_$m.log
        (cd "$REPO" && PATH="$REPO/venv/bin:$PATH" "$PY" src/build_warehouse.py \
            --run-dir "$EJECUCION/run_dir/joan/run_mlevol_$m") > "$log" 2>&1
        echo "$m (variante joan, warehouse de Joan sin cambios): $(grep -Eo 'PASS=[0-9]+ WARN=[0-9]+ ERROR=[0-9]+' "$log" | tail -1)"
        grep -q "Completed successfully" "$log" || { echo "   FALLÓ: mira $log"; res=1; }
        [ -f "$REPO/data/warehouse/run_mlevol_$m.duckdb" ] && \
            cp -p "$REPO/data/warehouse/run_mlevol_$m.duckdb" "$EJECUCION/warehouse/joan_run_mlevol_$m.duckdb"
    done
    return $res
}

paso_comprobar() {
    cargar_entorno; registro comprobar
    local m esp res=0
    for m in $MEDICIONES_TODAS; do
        esp=ESPERADOS_$m
        "$PY" "$REPO/mlevol/servidor/comprobar_ejecucion_real.py" --salida "$EJECUCION/$m" --esperados "${!esp}" \
            --previo "$MEDICIONES/$m" --conocidos "$CONOCIDOS" --dbt-log "$EJECUCION/registros/dbt_joan_$m.log" \
            --informe "$INFORME" || res=1
    done
    { echo; echo "## Tiempos"; echo; echo '```'; cat "$EJECUCION/tiempos_mediciones.tsv" "$EJECUCION/tiempos_pasos.tsv" 2>/dev/null; echo '```'; } >> "$INFORME"
    echo "Informe: $INFORME"
    return $res
}

paso_empaquetar() {
    cargar_entorno; registro empaquetar
    local nombre base paquete
    nombre=$(basename "$EJECUCION") base=$(dirname "$EJECUCION")
    paquete=$base/${nombre}_ligero.tar.gz
    # sin los enlaces a las descargas (descarga/, agente/cache/): solo resultados, registros, run_dir y caché del modelo
    tar -C "$base" --exclude="$nombre/*/descarga" --exclude="$nombre/*/agente/cache" -czf "$paquete" "$nombre" \
        || die "tar falló"
    ls -lh "$paquete"
    echo "En la laptop (Git Bash), desde el repositorio:  bash mlevol/servidor/preparar_interfaz.sh traer $nombre"
}

paso_ligeros() {
    cargar_entorno; registro ligeros
    local dest=$HOME_SERVIDOR/resultados/previos m
    command -v rsync > /dev/null || die "no hay rsync"
    mkdir -p "$dest/datos_viejos"
    [ -d "$MEDICIONES/srv_a" ] && rsync -a "$MEDICIONES/srv_a" "$dest/"       # solo resultados
    for m in $MEDICIONES_TODAS; do                                              # sin las descargas
        [ -d "$MEDICIONES/$m" ] && rsync -a --exclude 'descarga/joan_hf_cache/' --exclude 'agente/cache/' \
            "$MEDICIONES/$m" "$dest/"
    done
    if [ -d "$DATOS_VIEJOS" ]; then                                              # .md, entorno viejo: archivos sueltos
        find "$DATOS_VIEJOS" -maxdepth 1 -type f -exec cp -p {} "$dest/datos_viejos/" \;
    fi
    du -sh "$dest"/*
}

paso_vaciar() {
    cargar_entorno; registro vaciar
    local d=$DATOS_VIEJOS item real p
    [ -d "$d" ] || { echo "$d ya no existe."; return 0; }
    command -v rsync > /dev/null || die "no hay rsync (hace falta para comprobar la copia antes de borrar)"
    [ -d "$HOME_SERVIDOR/resultados/previos" ] || die "haz antes el paso «ligeros» (copia de los resultados ligeros)"
    real=$(realpath "$d")
    for p in / "$HOME" "$HOME_SERVIDOR" "$DATASETS_DESTINO" "$MEDICIONES" "$TEMPORALES" "$EJECUCION" "$REPO" "$MODELOS_OLLAMA"; do
        [ "$real" = "$(realpath -m "$p")" ] && die "DATOS_VIEJOS coincide con $p: no se vacía"
    done
    case "$(realpath -m "$MODELOS_OLLAMA")/" in "$real"/*) die "MODELOS_OLLAMA está dentro de DATOS_VIEJOS: no se vacía";; esac
    case "$(realpath -m "$MEDICIONES")/" in "$real"/*) die "MEDICIONES está dentro de DATOS_VIEJOS: no se vacía";; esac
    shopt -s nullglob dotglob
    for item in "$d"/*; do
        if [ "$(basename "$item")" = mediciones ] && [ -d "$MEDICIONES" ]; then
            [ "$(rsync -aHn --itemize-changes "$item/" "$MEDICIONES/" | wc -l)" -eq 0 ] \
                || { echo "$item no es igual a $MEDICIONES (rsync -n): no se ofrece borrarlo"; continue; }
        fi
        du -sh "$item"
        if confirmar "¿Borrar $item?"; then rm -rf -- "$item" && echo "   borrado"; else echo "   se deja"; fi
    done
    shopt -u nullglob dotglob
    if [ -z "$(ls -A "$d")" ] && confirmar "¿Borrar la carpeta vacía $d?"; then rmdir "$d"; fi
}

paso=${1:-}
shift || true
case "$paso" in
    entorno|venv|mudanza|ollama|preparar|analizar|run_dir|dbt|comprobar|empaquetar|ligeros|vaciar)
        "paso_$paso" "$@" ;;
    *) sed -n '2,24p' "$0"; exit 2 ;;
esac
