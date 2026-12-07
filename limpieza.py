"""
FASE 2 - Limpieza y preprocesamiento.
Lee libros.csv y genera Libros_limpios.csv + registro_reglas.txt + calidad_datos.csv.
Cada regla aplicada se anota en `registro` (con conteos) para documentarla.
"""
import html
import re
import unicodedata
from datetime import date

import numpy as np
import pandas as pd

from rutas import listar_crudos, nueva_ruta_limpio, ruta_calidad, ruta_registro

SIN_SINOPSIS = "Sin sinopsis disponible"
MIN_CARACTERES, MIN_PALABRAS = 25, 5
MAX_PAGINAS = 3000
ANIO_ACTUAL = date.today().year
NUM_COLS = ["paginas", "anio_publicacion", "ediciones", "quiero_leer", "leidos",
            "cantidad_temas", "calificacion", "votos_calificacion"]
COLS_ENTERAS = [c for c in NUM_COLS if c != "calificacion"]

# ---------- Diccionarios de normalización ----------
GENEROS = {
    "fantasy": "Fantasía", "fantasia": "Fantasía",
    "science fiction": "Ciencia Ficción", "sci fi": "Ciencia Ficción", "scifi": "Ciencia Ficción",
    "sf": "Ciencia Ficción", "cf": "Ciencia Ficción", "ciencia ficcion": "Ciencia Ficción",
    "mystery": "Misterio", "misterio": "Misterio",
    "romance": "Romance",
    "horror": "Terror", "terror": "Terror",
    "crime": "Crimen", "crimen": "Crimen",
    "drama": "Drama",
    "biography": "Biografía", "biografia": "Biografía",
}
IDIOMAS = {
    "en": "Inglés", "eng": "Inglés", "english": "Inglés", "ingles": "Inglés",
    "es": "Español", "spa": "Español", "spanish": "Español", "espanol": "Español",
    "fr": "Francés", "fre": "Francés", "fra": "Francés", "french": "Francés", "frances": "Francés",
    "de": "Alemán", "ger": "Alemán", "deu": "Alemán", "german": "Alemán", "aleman": "Alemán",
    "it": "Italiano", "ita": "Italiano", "italian": "Italiano", "italiano": "Italiano",
    "pt": "Portugués", "por": "Portugués", "portuguese": "Portugués", "portugues": "Portugués",
    "ru": "Ruso", "rus": "Ruso", "russian": "Ruso", "ruso": "Ruso",
    "ja": "Japonés", "jpn": "Japonés", "japanese": "Japonés", "japones": "Japonés",
    "zh": "Chino", "chi": "Chino", "zho": "Chino", "chinese": "Chino", "chino": "Chino",
    "la": "Latín", "lat": "Latín", "latin": "Latín",
}

# ---------- Expresiones regulares ----------
RE_TAGS = re.compile(r"<[^>]+>")                         # etiquetas HTML
RE_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")        # [texto](url) -> texto
RE_MD_REF = re.compile(r"\[([^\]]+)\]\[\d+\]")           # [texto][1]   -> texto
RE_MD_DEF = re.compile(r"\[\d+\]:\s*\S+")                # [1]: http://... (definición de enlace)
RE_SOURCE = re.compile(r"\(\s*source\s*\)", re.I)        # "(source)" residual
RE_SEPARADOR = re.compile(r"-{3,}|={3,}|\*+")            # ------ ====== ** (markdown)
RE_ESPACIOS = re.compile(r"\s+")                         # espacios / saltos múltiples
RE_MOJIBAKE = re.compile(r"Ã.|â€|Â")                    # señales de mala codificación
RE_ENTERO = re.compile(r"\d[\d,]*")                      # 1,358 -> 1358
RE_ANIO = re.compile(r"(?<!\d)(1\d{3}|20\d{2})(?!\d)")   # 1998 | c1984 | Oct 12, 2005
RE_CALIF = re.compile(r"(\d+(?:\.\d+)?)\s*(?:\(\s*([\d,]+))?")  # 4.15 (28)


def normalizar_clave(texto):
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[\s_\-]+", " ", t).strip()


def normalizar_genero(valor):
    if pd.isna(valor) or not str(valor).strip():
        return np.nan
    clave = normalizar_clave(valor)
    return GENEROS.get(clave, clave.title())


def normalizar_idioma(valor):
    if pd.isna(valor) or not str(valor).strip():
        return "Desconocido"
    primero = re.split(r"[,;/|]", str(valor))[0]
    return IDIOMAS.get(normalizar_clave(primero), "Otro")


def arreglar_codificacion(t):
    if RE_MOJIBAKE.search(t):
        for codec in ("cp1252", "latin-1"):
            try:
                t = t.encode(codec).decode("utf-8")
                break
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
    return unicodedata.normalize("NFC", t.replace("\ufffd", " "))


def limpiar_sinopsis(valor):
    if pd.isna(valor):
        return ""
    t = html.unescape(str(valor))
    t = RE_TAGS.sub(" ", t)
    t = arreglar_codificacion(t)
    t = RE_MD_LINK.sub(r"\1", t)
    t = RE_MD_REF.sub(r"\1", t)
    t = RE_MD_DEF.sub(" ", t)
    t = RE_SOURCE.sub(" ", t)
    t = RE_SEPARADOR.sub(" ", t)
    return RE_ESPACIOS.sub(" ", t).strip()


def a_entero(valor):
    if pd.isna(valor):
        return np.nan
    m = RE_ENTERO.search(str(valor))
    return float(m.group(0).replace(",", "")) if m else np.nan


def a_anio(valor):
    if pd.isna(valor):
        return np.nan
    m = RE_ANIO.search(str(valor))
    return float(m.group(1)) if m else np.nan


def a_calificacion(valor):
    """'4.15 (28)' -> (4.15, 28)"""
    if pd.isna(valor):
        return (np.nan, np.nan)
    m = RE_CALIF.match(str(valor))
    if not m:
        return (np.nan, np.nan)
    votos = float(m.group(2).replace(",", "")) if m.group(2) else np.nan
    return (float(m.group(1)), votos)


# ---------- Proceso principal ----------
def limpiar(ruta_entrada=None, ruta_salida=None):
    """
    Limpia un CSV crudo (por defecto, el más reciente) y guarda un CSV limpio NUEVO con fecha y hora,
    junto con su calidad_datos y su registro_reglas (misma marca de tiempo). Nunca sobrescribe archivos anteriores.
    Devuelve (df_limpio, registro, calidad, ruta_del_csv_limpio).
    """
    if ruta_entrada is None:
        crudos = listar_crudos()
        if not crudos:
            raise FileNotFoundError("No hay CSV crudo. Ejecuta primero el scraping.")
        ruta_entrada = crudos[0]
    ruta_salida = ruta_salida or nueva_ruta_limpio()
    registro = []

    def anotar(regla, detalle):
        registro.append(f"{regla}: {detalle}")

    df = pd.read_csv(ruta_entrada, dtype=str, encoding="utf-8-sig")
    anotar("0. Carga", f"{len(df)} registros crudos, {df.shape[1]} columnas (archivo: {ruta_entrada.name})")
    df = df.replace(r"^\s*$", np.nan, regex=True)                 # cadenas vacías -> NaN
    df["genero"] = df["genero_busqueda"].map(normalizar_genero)   # etiqueta normalizada (también para estadísticas)

    # 1. Faltantes críticos y duplicados --------------------------------------
    sin_titulo = df["titulo"].isna()
    sin_genero = df["genero"].isna()
    faltantes_titulo = df[sin_titulo & ~sin_genero].groupby("genero").size()
    n = int((sin_titulo | sin_genero).sum())
    df = df[~(sin_titulo | sin_genero)].copy()
    anotar("1a. Filas sin título o sin género", f"{n} eliminadas")

    df["_titulo_n"] = df["titulo"].map(normalizar_clave)
    df["_autor_n"] = df["autor"].fillna("").map(normalizar_clave)
    dup_url = df.duplicated(subset="url", keep="first")
    df_sin_url = df[~dup_url]
    dup_ta = df_sin_url.duplicated(subset=["_titulo_n", "_autor_n"], keep="first")
    mascara_dup = dup_url.copy()
    mascara_dup[df_sin_url.index[dup_ta]] = True
    duplicados_por_genero = df[mascara_dup].groupby("genero").size()
    anotar("1b. Duplicados por URL", f"{int(dup_url.sum())} eliminados")
    anotar("1c. Duplicados por título+autor (normalizados)", f"{int(dup_ta.sum())} eliminados")
    df = df[~mascara_dup].drop(columns=["_titulo_n", "_autor_n"]).copy()
    anotar("1d. Registros tras eliminar duplicados", str(len(df)))

    # 2. Normalización de géneros e idiomas -----------------------------------
    anotar("2a. Géneros normalizados", f"{df['genero_busqueda'].nunique()} variantes -> "
           f"{df['genero'].nunique()} categorías: {sorted(df['genero'].unique())}")
    df["idioma"] = df["idioma"].map(normalizar_idioma)
    anotar("2b. Idiomas homologados", f"{df['idioma'].value_counts().to_dict()}")

    # 3. Limpieza básica de sinopsis ------------------------------------------
    df["sinopsis"] = df["sinopsis"].map(limpiar_sinopsis)
    anotar("3. Limpieza de sinopsis", "unescape HTML, quitar etiquetas, corregir codificación, quitar markdown "
           "y colapsar espacios/saltos múltiples (sin tokenizar, lematizar ni vectorizar)")

    # 5. Longitud (se mide sobre la sinopsis limpia, antes de poner el marcador) -
    df["longitud_caracteres"] = df["sinopsis"].str.len()
    df["longitud_palabras"] = df["sinopsis"].str.split().str.len()

    # 4. Sinopsis vacías o muy cortas -----------------------------------------
    df["sin_sinopsis"] = (df["longitud_caracteres"] < MIN_CARACTERES) | (df["longitud_palabras"] < MIN_PALABRAS)
    df.loc[df["sin_sinopsis"], "sinopsis"] = SIN_SINOPSIS
    anotar("4. Sinopsis vacías/cortas", f"{int(df['sin_sinopsis'].sum())} con < {MIN_CARACTERES} caracteres o "
           f"< {MIN_PALABRAS} palabras -> '{SIN_SINOPSIS}'")
    anotar("5. Longitud de sinopsis", "columnas longitud_caracteres y longitud_palabras sobre texto limpio "
           "(las marcadas 'sin_sinopsis' se excluyen de gráficas y cuartiles)")

    # 6. Atípicos por cuartiles (IQR) -----------------------------------------
    validas = df.loc[~df["sin_sinopsis"], "longitud_caracteres"]
    q1, q3 = validas.quantile(0.25), validas.quantile(0.75)
    iqr = q3 - q1
    lim_inf, lim_sup = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    df["atipico_sinopsis"] = "normal"
    df.loc[~df["sin_sinopsis"] & (df["longitud_caracteres"] < lim_inf), "atipico_sinopsis"] = "corta"
    df.loc[~df["sin_sinopsis"] & (df["longitud_caracteres"] > lim_sup), "atipico_sinopsis"] = "larga"
    anotar("6. Atípicos en sinopsis (IQR)", f"Q1={q1:.0f}, Q3={q3:.0f}, IQR={iqr:.0f}, límites=[{lim_inf:.0f}, {lim_sup:.0f}] -> "
           f"{(df['atipico_sinopsis'] == 'corta').sum()} cortas, {(df['atipico_sinopsis'] == 'larga').sum()} largas")

    # 7. Conversión a numéricos -----------------------------------------------
    df["paginas"] = df["paginas"].map(a_entero)
    df["anio_publicacion"] = df["fecha_publicacion"].map(a_anio)
    df["ediciones"] = df["ediciones"].map(a_entero)
    df["quiero_leer"] = df["quiero_leer"].map(a_entero)
    df["leidos"] = df["leidos"].map(a_entero)
    df["cantidad_temas"] = df["cantidad_temas"].map(a_entero)
    calif = df["calificacion"].map(a_calificacion)
    df["calificacion"] = calif.map(lambda t: t[0])
    df["votos_calificacion"] = calif.map(lambda t: t[1])
    anotar("7. Conversión numérica", "páginas, año (de fecha_publicacion), ediciones, quiero_leer, leidos, "
           "cantidad_temas, calificación y votos extraídos con regex")

    # 8. Depuración de valores imposibles -------------------------------------
    malos = {
        "paginas": (df["paginas"] <= 0) | (df["paginas"] > MAX_PAGINAS),
        "anio_publicacion": (df["anio_publicacion"] < 1000) | (df["anio_publicacion"] > ANIO_ACTUAL),
        "calificacion": (df["calificacion"] < 0) | (df["calificacion"] > 5),
    }
    for col in NUM_COLS:
        if col not in malos:
            malos[col] = df[col] < 0
    for col, mascara in malos.items():
        n = int(mascara.sum())
        df.loc[mascara, col] = np.nan
        anotar(f"8. Valores imposibles en {col}", f"{n} -> NaN")

    # --- calidad de datos por género (antes de imputar) -----------------------
    otros_faltantes = (df["autor"].isna().astype(int) + df["editorial"].isna().astype(int)
                       + (df["idioma"] == "Desconocido").astype(int) + df["sin_sinopsis"].astype(int))
    df["_faltantes"] = df[NUM_COLS].isna().sum(axis=1) + otros_faltantes
    calidad = pd.DataFrame({"valores_faltantes": df.groupby("genero")["_faltantes"].sum()})
    calidad["valores_faltantes"] += faltantes_titulo.reindex(calidad.index).fillna(0)
    calidad["registros_duplicados"] = duplicados_por_genero.reindex(calidad.index).fillna(0)
    calidad = calidad.fillna(0).astype(int).reset_index()
    df = df.drop(columns="_faltantes")
    anotar("Calidad", f"{int(calidad['valores_faltantes'].sum())} valores faltantes y "
           f"{int(calidad['registros_duplicados'].sum())} duplicados detectados (calidad_datos.csv)")

    df["autor"] = df["autor"].fillna("Autor desconocido")
    df["editorial"] = df["editorial"].fillna("Editorial desconocida")

    # 9. Imputación con la mediana de cada género -----------------------------
    for col in NUM_COLS:
        n = int(df[col].isna().sum())
        med_genero = df.groupby("genero")[col].transform("median")
        df[col] = df[col].fillna(med_genero).fillna(df[col].median()).fillna(0)
        anotar(f"9. Imputación en {col}", f"{n} faltantes rellenados con la mediana del género")
    for col in COLS_ENTERAS:
        df[col] = df[col].round().astype(int)
    df["calificacion"] = df["calificacion"].round(2)

    # Orden final de columnas ---------------------------------------------------
    orden = ["genero", "titulo", "autor", "editorial", "idioma", "url", "tiene_json_ld",
             "paginas", "anio_publicacion", "ediciones", "quiero_leer", "leidos", "cantidad_temas",
             "calificacion", "votos_calificacion", "sinopsis", "longitud_caracteres",
             "longitud_palabras", "sin_sinopsis", "atipico_sinopsis"]
    df = df[orden].reset_index(drop=True)
    anotar("Resultado", f"{len(df)} registros limpios en {ruta_salida}")

    df.to_csv(ruta_salida, index=False, encoding="utf-8-sig")
    calidad.to_csv(ruta_calidad(ruta_salida), index=False, encoding="utf-8-sig")
    ruta_registro(ruta_salida).write_text("REGISTRO DE REGLAS APLICADAS\n" + "=" * 30 + "\n" + "\n".join(registro), encoding="utf-8")
    return df, registro, calidad, ruta_salida


if __name__ == "__main__":
    _, reglas, _, ruta = limpiar()
    print("\n".join(reglas))
    print("Archivo generado:", ruta)
