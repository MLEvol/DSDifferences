"""
Punto de entrada único (desde la raíz del repositorio):

    python -m mlevol --versiones versions.csv --backend ninguno     Joan + agente + informe común (con conexión)
    python -m mlevol --sin-conexion --salida C:/mlv/x               lo mismo, sin conexión, sobre una descarga
    python -m mlevol --solo-descargar --versiones versions.csv     fases de Joan (si hacen falta), pares y descarga
    python -m mlevol descargar --pares pares.csv --salida /ruta     solo descarga, venv ligero (servidor de descarga)
    python -m mlevol masiva procesar --raiz /ruta                   descarga masiva por bloques (docs/descarga_masiva.md)
    python -m mlevol metadatos_joan --runs run_931 --salida /ruta --id 1   códigos de metadatos para las parejas de Joan

`python -m mlevol --help` y `python -m mlevol descargar --help` dan todas las opciones.
"""
import sys
from pathlib import Path


def main():
    argv = sys.argv[1:]
    mlevol = str(Path(__file__).resolve().parent)
    if mlevol not in sys.path:                     # paquetes de primer nivel: agente, integracion
        sys.path.insert(0, mlevol)
    if argv and argv[0] == "masiva":
        from integracion import bloqueador, joan_ligero      # solo biblioteca estándar
        bloqueador.instalar(permitidos=joan_ligero.PERMITIDOS)   # antes de cualquier import no estándar
        from integracion import masiva
        return masiva.main(argv[1:])
    if argv and argv[0] == "descargar":
        from integracion import bloqueador         # solo biblioteca estándar
        bloqueador.instalar()                      # antes de cualquier import no estándar
        from integracion import descarga
        return descarga.main(argv[1:])
    if argv and argv[0] == "metadatos_joan":
        from integracion import metadatos_joan
        return metadatos_joan.main(argv[1:])
    if argv and argv[0] == "ejecutar":
        argv = argv[1:]
    from integracion import ejecutar
    return ejecutar.main(argv)


if __name__ == "__main__":
    sys.exit(main())
