"""Integración del agente C000/C100 con la herramienta de Joan.

Se importa como paquete de primer nivel (`integracion`), con la carpeta mlevol/ en sys.path, igual que el
paquete `agente`. Los módulos que usa la descarga ligera (bloqueador, rutas, reglas_joan, descarga, manifiesto,
taxonomia) solo importan la biblioteca estándar, huggingface_hub y partes ligeras del agente: se pueden usar en
el servidor de descarga, donde numpy, pandas y pyarrow matan el proceso.
"""
