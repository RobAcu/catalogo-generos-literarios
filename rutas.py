"""
Rutas y nombres de archivo del proyecto.

Cada ejecución guarda archivos NUEVOS con fecha y hora en la carpeta datos/ (nunca se sobrescribe):
    datos/libros_20261205_104530.csv            CSV crudo (scraping)
    datos/Libros_limpios_20261205_110200.csv    CSV limpio
    datos/calidad_datos_20261205_110200.csv     faltantes/duplicados por género (misma marca de tiempo que el limpio)
    datos/registro_reglas_20261205_110200.txt   registro de reglas aplicadas (misma marca de tiempo que el limpio)
Los archivos de versiones anteriores (libros.csv, Libros_limpios.csv junto al código) se siguen pudiendo elegir.
"""
import re
from datetime import datetime, timedelta
from pathlib import Path

CARPETA = Path(__file__).parent
CARPETA_DATOS = CARPETA / "datos"
CARPETA_DATOS.mkdir(exist_ok=True)

# Archivos "anteriores" (nombre fijo, de cuando se sobrescribían)
CRUDO_ANTERIOR = CARPETA / "libros.csv"
LIMPIO_ANTERIOR = CARPETA / "Libros_limpios.csv"
CALIDAD_ANTERIOR = CARPETA / "calidad_datos.csv"
REGISTRO_ANTERIOR = CARPETA / "registro_reglas.txt"

RE_CRUDO = re.compile(r"libros_(\d{8}_\d{6})\.csv")            # distingue mayúsculas (Windows no lo haría con glob)
RE_LIMPIO = re.compile(r"Libros_limpios_(\d{8}_\d{6})\.csv")


def _ruta_nueva(plantilla, hermanos=()):
    """Ruta con fecha y hora que NO existe todavía (si ya existe, avanza un segundo: nunca se sobrescribe)."""
    momento = datetime.now()
    while True:
        marca = momento.strftime("%Y%m%d_%H%M%S")
        ruta = CARPETA_DATOS / plantilla.format(marca)
        if not ruta.exists() and not any((CARPETA_DATOS / h.format(marca)).exists() for h in hermanos):
            return ruta
        momento += timedelta(seconds=1)


def nueva_ruta_crudo():
    return _ruta_nueva("libros_{}.csv")


def nueva_ruta_limpio():
    return _ruta_nueva("Libros_limpios_{}.csv", hermanos=("calidad_datos_{}.csv", "registro_reglas_{}.txt"))


def _listar(patron, anterior):
    nuevos = [p for p in CARPETA_DATOS.iterdir() if patron.fullmatch(p.name)]
    nuevos.sort(key=lambda p: p.name, reverse=True)            # el más reciente primero
    return nuevos + ([anterior] if anterior.exists() else [])


def listar_crudos():
    return _listar(RE_CRUDO, CRUDO_ANTERIOR)


def listar_limpios():
    return _listar(RE_LIMPIO, LIMPIO_ANTERIOR)


def etiqueta(ruta):
    """Texto amigable para mostrar en los selectores."""
    ruta = Path(ruta)
    m = RE_CRUDO.fullmatch(ruta.name) or RE_LIMPIO.fullmatch(ruta.name)
    if m:
        f = datetime.strptime(m.group(1), "%Y%m%d_%H%M%S")
        return f"{ruta.name}   ({f:%d/%m/%Y %H:%M:%S})"
    return f"{ruta.name}   (versión anterior)"


def _hermano(ruta_limpio, prefijo, ext, anterior):
    m = RE_LIMPIO.fullmatch(Path(ruta_limpio).name)
    return CARPETA_DATOS / f"{prefijo}_{m.group(1)}{ext}" if m else anterior


def ruta_calidad(ruta_limpio):
    """calidad_datos que corresponde a un CSV limpio (misma marca de tiempo)."""
    return _hermano(ruta_limpio, "calidad_datos", ".csv", CALIDAD_ANTERIOR)


def ruta_registro(ruta_limpio):
    """registro_reglas que corresponde a un CSV limpio (misma marca de tiempo)."""
    return _hermano(ruta_limpio, "registro_reglas", ".txt", REGISTRO_ANTERIOR)
