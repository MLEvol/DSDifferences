# Plantilla de los valores de los servidores. NO pongas valores reales en este archivo: se sube al repositorio.
#
# Copia en el mismo sitio con el nombre valores_servidor.sh (ignorado por Git, mlevol/.gitignore), rellena los
# valores reales y cárgalo con:
#     cp mlevol/servidor/valores_servidor.ejemplo.sh mlevol/servidor/valores_servidor.sh
#     source mlevol/servidor/valores_servidor.sh
# Hace falta uno en la laptop (o la máquina desde la que se trabaje) y otro en el servidor de GPU.
# Las contraseñas no van en ningún archivo: se escriben a mano cada vez.
# Antes de cada commit: bash mlevol/servidor/buscar_valores.sh (comprueba que ningún valor real está en el repositorio).

# --- Servidor de GPU -----------------------------------------------------------------------------------------------
export SERVIDOR_GPU=""        # nombre o dirección para ssh/scp
export USUARIO=""             # tu usuario en el servidor de GPU
export DATOS_VIEJOS=""        # carpeta donde estaba todo hasta el 6-dic (mlevol_fork, mediciones/, entorno viejo, .md)
export HOME_SERVIDOR=""       # tu home en el servidor de GPU: código (DSDifferences/) y resultados (resultados/)
export TEMPORALES=""          # tu carpeta de temporales en el scratch: TMPDIR, HF_HOME, XDG_CACHE_HOME, PIP_CACHE_DIR
export DATASETS_DESTINO=""    # tu subcarpeta dentro de la carpeta de datasets del grupo (allí va mediciones/)
export MODELOS_OLLAMA=""      # carpeta compartida de modelos de Ollama: SOLO lectura (no se borra ni se mueve nada)

# --- Servidor de descarga (medición de noviembre, ver LEEME_medicion.md) ---------------------------------------------
export SERVIDOR_DESCARGA=""   # nombre o usuario@host para ssh
export CARPETA_DESCARGA=""    # carpeta de trabajo allí (agente_c100/, mediciones/, entorno.sh)
export CARPETA_MASIVA=""      # carpeta de la descarga masiva (mlevol/docs/descarga_masiva.md); `python -m mlevol masiva`
                              # la usa por defecto como --raiz. En el plan B (servidor de GPU), una carpeta allí.

# --- Solo en la máquina donde se ve la interfaz (laptop u otra) ----------------------------------------------------
export RESULTADOS_LOCAL=""    # dónde se descomprimen los resultados traídos del servidor
export COPIA_INTERFAZ=""      # copia aparte del repositorio con la propuesta de interfaz aplicada (no la rama)
export VENV_INTERFAZ=""       # venv con requirements.txt de Joan (dbt, streamlit); vacío = <repositorio>/venv
