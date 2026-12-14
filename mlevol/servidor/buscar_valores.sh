#!/usr/bin/env bash
# Comprueba que ningún valor real de valores_servidor.sh (ni el usuario de esta máquina) está en el repositorio:
# archivos versionados y archivos nuevos aún sin añadir (no los ignorados). Escribe solo el NOMBRE de la variable y
# archivo:línea; nunca el valor.
#
# Uso (desde cualquier carpeta del repositorio que se quiere revisar; laptop con Git Bash o servidor con bash):
#     bash mlevol/servidor/buscar_valores.sh [--solo-nuevos [<ref>]] [ruta de valores_servidor.sh]
#     bash mlevol/servidor/buscar_valores.sh -h
#
# Salida: 1 si un valor COMPLETO está en un archivo no excluido; 0 si no (aunque haya avisos); 2 si hay un error de uso.
#   - Valores completos (y las partes de usuario@servidor, y $USERNAME/$USER): cuentan para la salida.
#   - Segmentos sueltos de una ruta ("parte N de la ruta", p. ej. un nombre de carpeta): AVISOS para revisar a mano,
#     en un bloque aparte; no cambian la salida. No se avisa por segmentos cortos ni por palabras corrientes.
#   - Exclusiones (sus coincidencias salen en el bloque IGNORADO, con cuántas son, y no cambian la salida):
#       * data/run_*/ (datos de la herramienta de Joan);
#       * archivos idénticos a los de upstream/main (sin red: con la referencia ya descargada; si no existe, se omite);
#       * los patrones de BUSCAR_VALORES_EXCLUIR y los del archivo .buscar_valores_excluir de la raíz (si existe).
#   - --solo-nuevos [<ref>]: solo los archivos cambiados respecto a <ref> (por defecto origin/<rama actual>), incluido
#     lo no confirmado, más los no rastreados. Para usarlo antes de cada commit.
#
# Variables opcionales (ver -h): BUSCAR_VALORES_EXCLUIR, BUSCAR_VALORES_EXCLUIR_ARCHIVO, BUSCAR_VALORES_UPSTREAM,
# BUSCAR_VALORES_MIN_SEGMENTO, BUSCAR_VALORES_PALABRAS.
set -u

ayuda() {
    cat <<'FIN'
Uso: bash mlevol/servidor/buscar_valores.sh [-h] [--solo-nuevos [<ref>]] [ruta de valores_servidor.sh]

Busca en el repositorio de la carpeta actual los valores reales de valores_servidor.sh (por defecto
mlevol/servidor/valores_servidor.sh de ese repositorio) y el usuario de esta máquina. Nunca escribe un valor: solo
el nombre de la variable y archivo:línea.

Salida:
  1  un valor completo está en un archivo no excluido (hay que cambiarlo por una variable antes del commit);
  0  ningún valor completo (puede haber AVISOS de segmentos, que se revisan a mano);
  2  error de uso (falta el archivo de valores, la referencia no existe…).

Bloques de la salida:
  ENCONTRADO  valores completos (y partes de usuario@servidor, $USERNAME/$USER): cuentan para la salida.
  AVISOS      un solo segmento de una ruta ("parte N de la ruta"): revisar a mano; no cambian la salida. Se saltan
              los segmentos de menos de BUSCAR_VALORES_MIN_SEGMENTO caracteres (4) y las palabras corrientes
              (home, data, datos, tmp, temp, results, resultados, venv, users, documents…).
  IGNORADO    coincidencias en archivos excluidos, por motivo y con cuántas son: no cambian la salida.

Opciones:
  --solo-nuevos [<ref>]  solo los archivos cambiados respecto a <ref> (por defecto origin/<rama actual>), incluido lo
                         no confirmado, más los no rastreados. Si <ref> no existe, sale con 2.
  -h, --help             esta ayuda.

Exclusiones:
  - data/run_*/ (datos de la herramienta de Joan), siempre.
  - Archivos idénticos a los de BUSCAR_VALORES_UPSTREAM (por defecto upstream/main), si esa referencia existe en el
    repositorio (sin red: lo que ya trajo git fetch). BUSCAR_VALORES_UPSTREAM= (vacío) lo desactiva.
  - BUSCAR_VALORES_EXCLUIR: patrones (glob de bash sobre la ruta relativa a la raíz, separados por espacios o saltos
    de línea; "carpeta/" = todo lo que hay dentro).
  - Archivo .buscar_valores_excluir en la raíz del repositorio (u otro con BUSCAR_VALORES_EXCLUIR_ARCHIVO), si
    existe: un patrón por línea; las líneas que empiezan por # se ignoran.

Segmentos:
  BUSCAR_VALORES_MIN_SEGMENTO=N  tamaño mínimo de un segmento para avisar (4 por defecto).
  BUSCAR_VALORES_PALABRAS="a b"  palabras corrientes que se añaden a la lista (no se avisa por ellas).

Ejemplos:
  bash mlevol/servidor/buscar_valores.sh mlevol/servidor/valores_servidor.sh
  bash mlevol/servidor/buscar_valores.sh --solo-nuevos
  bash mlevol/servidor/buscar_valores.sh --solo-nuevos upstream/main mlevol/servidor/valores_servidor.sh
FIN
}

# --- argumentos -----------------------------------------------------------------------------------------------------
SOLO_NUEVOS=0
REF=""
VALORES=""
while [ $# -gt 0 ]; do
    case "$1" in
        -h|--help) ayuda; exit 0 ;;
        --solo-nuevos=*) SOLO_NUEVOS=1; REF=${1#*=} ;;
        --solo-nuevos)
            SOLO_NUEVOS=1
            # el argumento siguiente es la referencia si no es un archivo y git lo reconoce como commit
            if [ $# -gt 1 ] && [ ! -f "$2" ] && [ "${2#-}" = "$2" ] \
                    && git rev-parse --verify -q "$2^{commit}" >/dev/null 2>&1; then
                REF=$2
                shift
            fi ;;
        -*) echo "Opción desconocida: $1 (ver -h)." >&2; exit 2 ;;
        *)
            if [ -n "$VALORES" ]; then
                echo "Sobra el argumento $1 (ver -h)." >&2
                exit 2
            fi
            VALORES=$1 ;;
    esac
    shift
done

RAIZ=$(git rev-parse --show-toplevel) || exit 2
VALORES=${VALORES:-$RAIZ/mlevol/servidor/valores_servidor.sh}
if [ ! -f "$VALORES" ]; then
    echo "No existe $VALORES: créalo a partir de mlevol/servidor/valores_servidor.ejemplo.sh." >&2
    exit 2
fi
# ruta del archivo de valores dentro de este repositorio (si está en él): nunca se revisa
VALORES_REL=""
dir_valores=$(dirname "$VALORES")
if [ "$(git -C "$dir_valores" rev-parse --show-toplevel 2>/dev/null)" = "$RAIZ" ]; then
    VALORES_REL="$(git -C "$dir_valores" rev-parse --show-prefix)$(basename "$VALORES")"
fi
# shellcheck disable=SC1090
source "$VALORES"
cd "$RAIZ" || exit 2

VARIABLES="SERVIDOR_GPU USUARIO DATOS_VIEJOS HOME_SERVIDOR TEMPORALES DATASETS_DESTINO MODELOS_OLLAMA
SERVIDOR_DESCARGA CARPETA_DESCARGA CARPETA_MASIVA RESULTADOS_LOCAL COPIA_INTERFAZ VENV_INTERFAZ"
MIN_SEGMENTO=${BUSCAR_VALORES_MIN_SEGMENTO:-4}
case "$MIN_SEGMENTO" in ''|*[!0-9]*) echo "BUSCAR_VALORES_MIN_SEGMENTO debe ser un número." >&2; exit 2 ;; esac
PALABRAS=" home data datos scratch users user tmp temp mnt srv opt usr share local documents documentos mlevol
 resultados results mediciones datasets models modelos ollama venv cache desktop escritorio downloads descargas
 projects proyectos workspace work src bin lib var etc root media "
PALABRAS="$PALABRAS $(printf '%s' "${BUSCAR_VALORES_PALABRAS-}" | tr ',[:upper:]' ' [:lower:]') "
PALABRAS=$(printf '%s' "$PALABRAS" | tr '\n' ' ')

# --- exclusiones -------------------------------------------------------------------------------------------------------
PATRONES_DEFECTO=("data/run_*/")
PATRONES_EXTRA=()
if [ -n "${BUSCAR_VALORES_EXCLUIR-}" ]; then
    read -r -d '' -a extra <<< "$BUSCAR_VALORES_EXCLUIR"
    PATRONES_EXTRA+=("${extra[@]}")
fi
ARCHIVO_EXCLUIR=${BUSCAR_VALORES_EXCLUIR_ARCHIVO:-$RAIZ/.buscar_valores_excluir}
PATRONES_ARCHIVO=()
if [ -f "$ARCHIVO_EXCLUIR" ]; then
    while IFS= read -r linea || [ -n "$linea" ]; do
        linea=${linea%$'\r'}
        linea="${linea#"${linea%%[![:space:]]*}"}"
        linea="${linea%"${linea##*[![:space:]]}"}"
        case "$linea" in ''|'#'*) continue ;; esac
        PATRONES_ARCHIVO+=("$linea")
    done < "$ARCHIVO_EXCLUIR"
fi

UPSTREAM=${BUSCAR_VALORES_UPSTREAM-upstream/main}
declare -A EN_UPSTREAM=() DIFIERE=() RASTREADO=()
NOTA_UPSTREAM=""
if [ -n "$UPSTREAM" ]; then
    if git rev-parse --verify -q "$UPSTREAM^{commit}" >/dev/null 2>&1; then
        while IFS= read -r -d '' f; do EN_UPSTREAM[$f]=1; done < <(git ls-tree -r -z --name-only "$UPSTREAM")
        while IFS= read -r -d '' f; do DIFIERE[$f]=1; done < <(git diff -z --no-renames --name-only "$UPSTREAM" -- 2>/dev/null)
        while IFS= read -r -d '' f; do RASTREADO[$f]=1; done < <(git ls-files -z --cached)
    else
        NOTA_UPSTREAM="$UPSTREAM no existe en este repositorio: no se comprueba qué archivos son idénticos."
    fi
fi

coincide() {   # $1 ruta, $2 patrón ("carpeta/" = todo lo de dentro)
    local pat=$2
    case "$pat" in */) pat="$pat*" ;; esac
    # shellcheck disable=SC2053
    [[ $1 == $pat ]]
}

motivo_exclusion() {   # escribe el motivo por el que se ignora la ruta $1 (nada si no se ignora)
    local f=$1 p
    for p in "${PATRONES_DEFECTO[@]}"; do coincide "$f" "$p" && { echo "$p (datos de Joan)"; return; }; done
    for p in ${PATRONES_EXTRA[@]+"${PATRONES_EXTRA[@]}"}; do
        coincide "$f" "$p" && { echo "$p (BUSCAR_VALORES_EXCLUIR)"; return; }
    done
    for p in ${PATRONES_ARCHIVO[@]+"${PATRONES_ARCHIVO[@]}"}; do
        coincide "$f" "$p" && { echo "$p ($(basename "$ARCHIVO_EXCLUIR"))"; return; }
    done
    if [ -n "${EN_UPSTREAM[$f]-}" ] && [ -n "${RASTREADO[$f]-}" ] && [ -z "${DIFIERE[$f]-}" ]; then
        echo "idéntico a $UPSTREAM"
    fi
}

# --- archivos que se revisan -------------------------------------------------------------------------------------------
ARCHIVOS=()
if [ "$SOLO_NUEVOS" = 1 ]; then
    if [ -z "$REF" ]; then
        rama=$(git symbolic-ref --short -q HEAD) || { echo "No hay rama actual: pasa la referencia (--solo-nuevos <ref>)." >&2; exit 2; }
        REF="origin/$rama"
    fi
    if ! git rev-parse --verify -q "$REF^{commit}" >/dev/null 2>&1; then
        echo "No existe la referencia $REF: pasa otra (--solo-nuevos <ref>), p. ej. upstream/main o HEAD." >&2
        exit 2
    fi
    while IFS= read -r -d '' f; do
        [ -f "$f" ] && [ "$f" != "$VALORES_REL" ] && ARCHIVOS+=("$f")
    done < <({ git diff -z --no-renames --name-only --diff-filter=d "$REF" -- 2>/dev/null; git ls-files -z --others --exclude-standard; } | sort -zu)
    echo "Se revisan ${#ARCHIVOS[@]} archivo(s): los cambiados respecto a $REF y los no rastreados."
    if [ ${#ARCHIVOS[@]} -eq 0 ]; then
        echo "Nada que revisar."
        exit 0
    fi
else
    echo "Se revisan todos los archivos versionados y los nuevos no ignorados."
fi

grep_texto() {   # coincidencias "archivo:línea" del texto $1 en los archivos que se revisan
    if [ "$SOLO_NUEVOS" = 1 ]; then
        printf '%s\0' "${ARCHIVOS[@]}" | xargs -0 -s 30000 git grep -nIF --untracked -e "$1" -- 2>/dev/null
    else
        git grep -nIF --untracked -e "$1" -- . ${VALORES_REL:+":!$VALORES_REL"} ':!mlevol/servidor/valores_servidor.sh' \
            2>/dev/null
    fi | cut -d: -f1,2
}

# --- búsqueda ----------------------------------------------------------------------------------------------------------
encontrados=0
avisos=0
TXT_ENCONTRADO=""
TXT_AVISOS=""
declare -A IGN_TXT=() IGN_N=() IGN_ARCH=()
IGN_ORDEN=()

buscar() {   # $1 etiqueta (sin el valor), $2 texto a buscar, $3 "valor" o "segmento"
    local etiqueta=$1 texto=$2 tipo=$3 lineas linea archivo motivo n propias=""
    lineas=$(grep_texto "$texto")
    [ -z "$lineas" ] && return
    while IFS= read -r linea; do
        archivo=${linea%%:*}
        motivo=$(motivo_exclusion "$archivo")
        if [ -n "$motivo" ]; then
            if [ -z "${IGN_N[$motivo]-}" ]; then
                IGN_ORDEN+=("$motivo")
                IGN_N[$motivo]=0
            fi
            n=${IGN_N[$motivo]}
            IGN_N[$motivo]=$((n + 1))
            IGN_ARCH["$motivo|$archivo"]=1
            IGN_TXT[$motivo]+="        $etiqueta en $linea"$'\n'
        else
            propias+="    $linea"$'\n'
        fi
    done <<< "$lineas"
    [ -z "$propias" ] && return
    if [ "$tipo" = valor ]; then
        encontrados=$((encontrados + 1))
        TXT_ENCONTRADO+="ENCONTRADO $etiqueta en:"$'\n'"$propias"
    else
        avisos=$((avisos + 1))
        TXT_AVISOS+="  $etiqueta en:"$'\n'"${propias//    /      }"
    fi
}

for v in $VARIABLES; do
    valor=${!v-}
    [ -z "$valor" ] && continue
    buscar "$v" "$valor" valor
    case "$valor" in
        */*)
            IFS='/' read -r -a partes <<< "$valor"
            n=0
            for parte in "${partes[@]}"; do
                n=$((n + 1))
                [ ${#parte} -lt "$MIN_SEGMENTO" ] && continue
                [ "$parte" = "$valor" ] && continue
                minus=$(printf '%s' "$parte" | tr '[:upper:]' '[:lower:]')
                case "$PALABRAS" in *" $minus "*) continue ;; esac
                buscar "$v (parte $n de la ruta)" "$parte" segmento
            done ;;
        *@*)
            buscar "$v (parte antes de @)" "${valor%%@*}" valor
            buscar "$v (parte después de @)" "${valor#*@}" valor ;;
    esac
done
for v in USERNAME USER; do
    valor=${!v-}
    [ -n "$valor" ] && [ ${#valor} -ge 3 ] && buscar "usuario de esta máquina (\$$v)" "$valor" valor
done

# --- informe -----------------------------------------------------------------------------------------------------------
[ -n "$TXT_ENCONTRADO" ] && printf '%s' "$TXT_ENCONTRADO"
if [ "$avisos" -gt 0 ]; then
    echo ""
    echo "AVISOS (revisar a mano; no cambian la salida): un solo segmento de una ruta en $avisos búsqueda(s)."
    echo "  Si es un nombre corriente, añádelo a BUSCAR_VALORES_PALABRAS; si es un archivo que no importa, exclúyelo."
    printf '%s' "$TXT_AVISOS"
fi
if [ ${#IGN_ORDEN[@]} -gt 0 ] || [ -n "$NOTA_UPSTREAM" ]; then
    echo ""
    echo "IGNORADO (archivos excluidos; no cambian la salida):"
    for motivo in ${IGN_ORDEN[@]+"${IGN_ORDEN[@]}"}; do
        n_arch=0
        for k in "${!IGN_ARCH[@]}"; do [ "${k%%|*}" = "$motivo" ] && n_arch=$((n_arch + 1)); done
        echo "  $motivo: ${IGN_N[$motivo]} coincidencia(s) en $n_arch archivo(s)"
        printf '%s' "${IGN_TXT[$motivo]}"
    done
    [ -n "$NOTA_UPSTREAM" ] && echo "  ($NOTA_UPSTREAM)"
fi
echo ""
if [ "$encontrados" -gt 0 ]; then
    echo "$encontrados valor(es) real(es) en el repositorio: cámbialos por variables antes del commit."
    exit 1
fi
echo "Ningún valor de $(basename "$VALORES") ni el usuario de esta máquina está en el repositorio" \
     "($avisos aviso(s) de segmentos para revisar)."
exit 0
