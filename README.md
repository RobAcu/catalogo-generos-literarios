# Catálogo de Géneros Literarios (Flet + Open Library + MongoDB)

## Instalación
    pip install -r requirements.txt
Necesitas MongoDB corriendo en localhost:27017 (y MongoDB Compass para la captura).

## Uso
    python app.py
Orden del menú: 1) Scraping -> 2) Limpieza -> 3) MongoDB -> 4-7) Gráficas.

## Archivos por ejecución (nunca se sobrescriben)
Todo se guarda en la carpeta datos/ con fecha y hora en el nombre:
- libros_20261205_104530.csv            CSV crudo (cada scraping crea uno nuevo)
- Libros_limpios_20261205_110200.csv    CSV limpio (cada limpieza crea uno nuevo)
- calidad_datos_20261205_110200.csv     faltantes/duplicados por género (misma fecha_hora que el limpio)
- registro_reglas_20261205_110200.txt   registro de reglas aplicadas (misma fecha_hora que el limpio)

En cada pantalla puedes elegir un archivo ya generado (lista desplegable) o crear uno nuevo.
Los archivos de versiones anteriores (libros.csv y Libros_limpios.csv junto al código) aparecen como "versión anterior".
MongoDB: una sola base (proyecto_libros). Por defecto REEMPLAZA la colección 'catalogo'; o, marcando la casilla
del menú MongoDB, crea una colección nueva por archivo (catalogo_<fecha_hora>) para conservar varias versiones.

## Archivos del código
- app.py            GUI Flet (menú de 7 opciones)
- scraping.py       Fase 1: scraping + regex
- limpieza.py       Fase 2: limpieza
- mongo_carga.py    Fase 3: carga a proyecto_libros.catalogo
- graficas.py       Fase 4: 4 gráficas matplotlib
- rutas.py          nombres y carpeta de los archivos (fecha y hora)
- Proyecto_Libros.ipynb  Cuaderno Jupyter: scraping, limpieza paso a paso (registro de reglas), Mongo y gráficas
