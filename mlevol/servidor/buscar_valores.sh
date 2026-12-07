#!/usr/bin/env bash
# Comprueba que ningún valor real de valores_servidor.sh (ni el usuario de esta máquina) está en el repositorio:
# archivos versionados y archivos nuevos aún sin añadir (no los ignorados). Escribe solo el NOMBRE de la variable y
# archivo:línea; nunca el valor. Sale con 1 si encuentra algo.
#
# Uso (desde cualquier carpeta del repositorio; laptop con Git Bash o servidor con bash):
#     bash mlevol/servidor/buscar_valores.sh [ruta de valores_servidor.sh]
#
# También busca cada parte de una ruta (los nombres de carpetas) de 4 o más caracteres, salvo nombres genéricos.
set -u

RAIZ=$(git rev-parse --show-toplevel) || exit 2
VALORES=${1:-$RAIZ/mlevol/servidor/valores_servidor.sh}
if [ ! -f "$VALORES" ]; then
    echo "No existe $VALORES: créalo a partir de mlevol/servidor/valores_servidor.ejemplo.sh." >&2
    exit 2
fi
# shellcheck disable=SC1090
source "$VALORES"

VARIABLES="SERVIDOR_GPU USUARIO DATOS_VIEJOS HOME_SERVIDOR TEMPORALES DATASETS_DESTINO MODELOS_OLLAMA
SERVIDOR_DESCARGA CARPETA_DESCARGA CARPETA_MASIVA RESULTADOS_LOCAL COPIA_INTERFAZ VENV_INTERFAZ"
GENERICOS=" home data datos scratch users user tmp temp mnt srv opt usr share local documents mlevol resultados
 mediciones datasets models modelos ollama venv cache "
encontrados=0

buscar() {   # $1 etiqueta (sin el valor), $2 texto a buscar
    local etiqueta=$1 texto=$2 lineas
    lineas=$(cd "$RAIZ" && git grep -nIF --untracked -e "$texto" -- . ':!mlevol/servidor/valores_servidor.sh' \
             2>/dev/null | cut -d: -f1,2)
    if [ -n "$lineas" ]; then
        encontrados=$((encontrados + 1))
        echo "ENCONTRADO $etiqueta en:"
        echo "$lineas" | sed 's/^/    /'
    fi
}

for v in $VARIABLES; do
    valor=${!v-}
    [ -z "$valor" ] && continue
    buscar "$v" "$valor"
    case "$valor" in
        */*)
            IFS='/' read -r -a partes <<< "$valor"
            n=0
            for parte in "${partes[@]}"; do
                n=$((n + 1))
                [ ${#parte} -lt 4 ] && continue
                minus=$(printf '%s' "$parte" | tr '[:upper:]' '[:lower:]')
                case "$GENERICOS" in *" $minus "*) continue ;; esac
                buscar "$v (parte $n de la ruta)" "$parte"
            done ;;
        *@*)
            buscar "$v (parte antes de @)" "${valor%%@*}"
            buscar "$v (parte después de @)" "${valor#*@}" ;;
    esac
done
for v in USERNAME USER; do
    valor=${!v-}
    [ -n "$valor" ] && [ ${#valor} -ge 3 ] && buscar "usuario de esta máquina (\$$v)" "$valor"
done

if [ "$encontrados" -gt 0 ]; then
    echo "$encontrados valor(es) real(es) en el repositorio: cámbialos por variables antes del commit."
    exit 1
fi
echo "Ningún valor de $(basename "$VALORES") ni el usuario de esta máquina está en el repositorio."
