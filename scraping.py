r"""
FASE 1 - Scraping y CSV crudo (Open Library)

Flujo:
  1) Para cada tema se consulta https://openlibrary.org/search.json (API JSON, como en el script base)
     y se obtiene la lista de libros (key, título, autor, etc.).
  2) Para cada libro se descarga su página HTML (https://openlibrary.org/works/OLxxxW) y se extraen
     las variables pedidas: primero del JSON-LD (<script type="application/ld+json">) y,
     si no existe, del HTML plano con expresiones regulares.
  3) Todo se guarda en libros.csv (formato "crudo": texto sin limpiar).

NOTA: las páginas de Open Library no traen JSON-LD; publican las mismas propiedades schema.org como
microdatos (itemprop). Por eso leer_microdata() hace el papel del JSON-LD y tiene_json_ld sale False.
Los temas están en <ol-chip href="/subjects/..."> dentro de div.subjects y la sinopsis en <ol-read-more>.

REGLAS DE LAS EXPRESIONES REGULARES (se explican también en el documento del proyecto):
  RE_EDICIONES  View all\s+[\d,]+\s+editions?   -> "View all 23 editions"  (\s+ = 1+ espacios; [\d,]+ = dígitos con comas)
  RE_QUIERO     [\d,]+\s+Want to read           -> "1,358 Want to read"
  RE_LEIDOS     [\d,]+\s+Have read              -> "73 Have read"
  RE_PAGINAS    ([\d,]+)\s+pages?\b             -> "320 pages"  (s? admite singular/plural, \b fin de palabra)
  RE_PAGINAS_2  Number of pages[:\s]+([\d,]+)   -> alternativa "Number of pages: 320"
  RE_CALIF      (\d(?:\.\d+)?)\s*[\(·•\-]?\s*([\d,]+)\s*ratings?
                                                -> "4.15 (28 ratings)" o "4.2 · 28 Ratings": grupo1=promedio, grupo2=votos
  RE_ANIO       First published in\s+(\d{4})    -> "First published in 1937"
  RE_TAGS       <[^>]+>                         -> quita etiquetas HTML de la sinopsis
  RE_ESPACIOS   \s+                             -> colapsa espacios y saltos de línea múltiples
Todas llevan re.IGNORECASE para no depender de mayúsculas/minúsculas.
"""
import csv
import json
import re
import time

import requests
from bs4 import BeautifulSoup

from rutas import nueva_ruta_crudo

BASE_URL = "https://openlibrary.org"
# Open Library pide un User-Agent que identifique tu app. CAMBIA el correo por el tuyo.
HEADERS = {
    "User-Agent": "ProyectoLibrosEscolar/1.0 (uso academico; contacto: carlosacutab@gmail.com)",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

TEMAS = ["fantasy", "science_fiction", "mystery", "romance", "horror", "crime", "drama", "biography"]
LIBROS_POR_TEMA = 60   
PAUSA = 1.0            # segundos entre peticiones (respetar el rate limit)

COLUMNAS = [
    "genero_busqueda", "paginas", "fecha_publicacion", "calificacion", "ediciones",
    "quiero_leer", "leidos", "cantidad_temas", "longitud_sinopsis", "sinopsis",
    "idioma", "editorial", "autor", "titulo", "url", "tiene_json_ld",
]

# ---------------- Expresiones regulares ----------------
RE_EDICIONES = re.compile(r"View all\s+[\d,]+\s+editions?", re.I)
RE_QUIERO = re.compile(r"[\d,]+\s+Want to read", re.I)
RE_LEIDOS = re.compile(r"[\d,]+\s+Have read", re.I)
RE_PAGINAS = re.compile(r"([\d,]+)\s+pages?\b", re.I)
RE_PAGINAS_2 = re.compile(r"Number of pages[:\s]+([\d,]+)", re.I)
RE_CALIF = re.compile(r"(\d(?:\.\d+)?)\s*[\(·•\-]?\s*([\d,]+)\s*ratings?", re.I)
RE_ANIO = re.compile(r"First published in\s+(\d{4})", re.I)
RE_TAGS = re.compile(r"<[^>]+>")
RE_ESPACIOS = re.compile(r"\s+")


# ---------------- Utilidades ----------------
def es_bloqueo(html):
    """True si Open Library devolvió su página anti-bots en vez del libro."""
    return "human verification" in html[:5000].lower()


def texto_de(valor):
    """Convierte str / dict {'name':..} / lista de ambos en un texto simple."""
    if valor is None:
        return ""
    if isinstance(valor, str):
        return valor.strip()
    if isinstance(valor, dict):
        return str(valor.get("name", "")).strip()
    if isinstance(valor, list):
        return ", ".join(t for t in (texto_de(v) for v in valor) if t)
    return str(valor)


def leer_json_ld(soup):
    """Devuelve el diccionario JSON-LD de tipo Book (o {} si la página no lo trae)."""
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            datos = json.loads(tag.string or "")
        except json.JSONDecodeError:
            continue
        if isinstance(datos, dict):
            candidatos = datos.get("@graph", [datos])
        elif isinstance(datos, list):
            candidatos = datos
        else:
            continue
        for c in candidatos:
            if isinstance(c, dict) and "Book" in str(c.get("@type", "")):
                return c
    return {}


def leer_microdata(soup):
    """
    Open Library NO usa JSON-LD: publica las mismas propiedades schema.org como microdatos
    (atributos itemprop="..." dentro del HTML). Se devuelven con el mismo formato que el JSON-LD.
    """
    def primero(prop):
        nodo = soup.find(attrs={"itemprop": prop})
        if nodo is None:
            return ""
        return (nodo.get("content") or nodo.get_text(" ", strip=True)).strip()

    autores = []
    for a in soup.find_all(attrs={"itemprop": "author"}):
        t = a.get_text(" ", strip=True)
        if t and t not in autores:
            autores.append(t)
    datos = {
        "name": primero("name"),
        "author": autores,
        "publisher": primero("publisher"),
        "inLanguage": primero("inLanguage"),
        "numberOfPages": primero("numberOfPages"),
        "datePublished": primero("datePublished"),
    }
    valor = primero("ratingValue")
    if valor:
        datos["aggregateRating"] = {"ratingValue": valor, "ratingCount": primero("ratingCount")}
    return datos if any(datos.values()) else {}


ULTIMO_ERROR = ""   # motivo del último fallo de red (para mostrarlo al usuario)


def descargar(url, sesion, params=None, intentos=4, timeout=40):
    """GET con reintentos y esperas crecientes. Devuelve la respuesta o None (motivo en ULTIMO_ERROR)."""
    global ULTIMO_ERROR
    for i in range(intentos):
        try:
            r = sesion.get(url, params=params, timeout=timeout)
            if r.status_code == 200:
                r.encoding = "utf-8"
                if "html" in r.headers.get("Content-Type", "") and es_bloqueo(r.text):
                    ULTIMO_ERROR = "página anti-bots (Human Verification)"
                    return None
                return r
            ULTIMO_ERROR = f"HTTP {r.status_code}"
            if r.status_code in (429, 500, 502, 503, 504):   # saturado / límite: esperar y reintentar
                time.sleep(5 * (i + 1))
            else:
                return None
        except requests.exceptions.RequestException as ex:
            ULTIMO_ERROR = f"{type(ex).__name__}"
            time.sleep(3 * (i + 1))
    return None


# ---------------- Búsqueda (API JSON) ----------------
def buscar_libros_por_tema(tema, limite, sesion, avisar=print):
    """Pide los libros de 20 en 20 (peticiones ligeras) hasta juntar `limite`."""
    resultados, pagina = [], 1
    while len(resultados) < limite:
        parametros = {
            "q": f'subject:"{tema}"',
            "limit": 20,
            "page": pagina,
            "fields": "key,title,author_name,first_publish_year,edition_count,language,publisher,number_of_pages_median",
        }
        r = descargar(f"{BASE_URL}/search.json", sesion, params=parametros)
        if r is None:
            avisar(f"  Búsqueda de '{tema}' (página {pagina}) falló: {ULTIMO_ERROR}")
            break
        try:
            docs = r.json().get("docs", [])
        except ValueError:
            avisar(f"  Búsqueda de '{tema}': respuesta no válida")
            break
        if not docs:
            break
        resultados.extend(docs)
        pagina += 1
        time.sleep(PAUSA)
    return resultados[:limite]


# ---------------- Extracción de una página de libro ----------------
def extraer_libro(html, tema, url, meta):
    """Extrae las variables del libro. `meta` es el dict que devolvió la búsqueda (respaldo)."""
    soup = BeautifulSoup(html, "html.parser")
    ld_real = leer_json_ld(soup)
    ld = ld_real or leer_microdata(soup)      # JSON-LD si existe; si no, microdatos schema.org
    texto = RE_ESPACIOS.sub(" ", soup.get_text(" "))

    # titulo: JSON-LD name -> <h1> -> búsqueda
    titulo = texto_de(ld.get("name"))
    if not titulo:
        h1 = soup.find("h1")
        titulo = h1.get_text(strip=True) if h1 else (meta.get("title") or "")

    autor = texto_de(ld.get("author")) or ", ".join(meta.get("author_name", []) or [])
    editorial = texto_de(ld.get("publisher")) or ", ".join((meta.get("publisher") or [])[:1])
    idioma = texto_de(ld.get("inLanguage")) or ", ".join((meta.get("language") or [])[:1])

    # paginas
    paginas = ld.get("numberOfPages")
    if not paginas:
        m = RE_PAGINAS.search(texto) or RE_PAGINAS_2.search(texto)
        paginas = m.group(1) if m else meta.get("number_of_pages_median", "")

    # fecha_publicacion (texto mixto: "1998", "c1984", "Oct 12, 2005"...)
    fecha = texto_de(ld.get("datePublished"))
    if not fecha:
        m = RE_ANIO.search(texto)
        fecha = m.group(1) if m else (meta.get("first_publish_year") or "")

    # calificacion -> texto compuesto "4.15 (28)"
    calificacion = ""
    ar = ld.get("aggregateRating")
    if isinstance(ar, dict) and ar.get("ratingValue") is not None:
        votos = ar.get("ratingCount") or ar.get("reviewCount")
        calificacion = f"{ar['ratingValue']} ({votos})" if votos else str(ar["ratingValue"])
    else:
        m = RE_CALIF.search(texto)
        if m:
            calificacion = f"{m.group(1)} ({m.group(2)})"

    # HTML plano
    m = RE_EDICIONES.search(texto)
    ediciones = m.group(0) if m else ""
    m = RE_QUIERO.search(texto)
    quiero_leer = m.group(0) if m else ""
    m = RE_LEIDOS.search(texto)
    leidos = m.group(0) if m else ""

    div_temas = soup.select_one("div.subjects")
    cantidad_temas = (len([c for c in div_temas.find_all(["ol-chip", "a"]) if c.get("href")])
                      if div_temas else "")

    # sinopsis: JSON-LD description -> contenedores HTML conocidos -> og:description
    sinopsis = texto_de(ld.get("description"))
    if not sinopsis:
        for selector in ("ol-read-more.book-description", "ol-read-more", "div.read-more__content", "div.book-description"):
            nodo = soup.select_one(selector)
            if nodo:
                sinopsis = nodo.get_text(" ", strip=True)
                break
    sinopsis = RE_ESPACIOS.sub(" ", RE_TAGS.sub(" ", sinopsis)).strip()

    return {
        "genero_busqueda": tema,
        "paginas": paginas,
        "fecha_publicacion": fecha,
        "calificacion": calificacion,
        "ediciones": ediciones,
        "quiero_leer": quiero_leer,
        "leidos": leidos,
        "cantidad_temas": cantidad_temas,
        "longitud_sinopsis": len(sinopsis),
        "sinopsis": sinopsis,
        "idioma": idioma,
        "editorial": editorial,
        "autor": autor,
        "titulo": titulo,
        "url": url,
        "tiene_json_ld": bool(ld_real),   # True solo si la página trae <script type="application/ld+json">
    }


# ---------------- Navegador real----------------
def abrir_navegador():
    from selenium import webdriver
    return webdriver.Chrome()


def descargar_con_navegador(url, driver, avisar):
    """Carga la página en Chrome. Si sale la verificación, espera a que la resuelvas a mano (hasta 2 min)."""
    driver.get(url)
    time.sleep(2)
    espera = 0
    while es_bloqueo(driver.page_source) and espera < 120:
        if espera == 0:
            avisar("  >>> Resuelve la 'Human Verification' en la ventana de Chrome; el script espera...")
        time.sleep(3)
        espera += 3
    html = driver.page_source
    return None if es_bloqueo(html) else html


# ---------------- Proceso completo ----------------
def scrapear(libros_por_tema=LIBROS_POR_TEMA, temas=TEMAS, ruta_csv=None, callback=None, usar_navegador=False):
    """
    Ejecuta todo el scraping y escribe un CSV NUEVO (datos/libros_<fecha_hora>.csv); nunca sobrescribe uno anterior.
    callback(mensaje, progreso_0_a_1) permite mostrar avance en la GUI.
    Devuelve (filas_guardadas, ruta_del_csv); la ruta es None si no se pudo guardar nada.
    """
    def avisar(msg, prog=None):
        print(msg)
        if callback:
            callback(msg, prog)

    ruta_csv = ruta_csv or nueva_ruta_crudo()
    sesion = requests.Session()
    sesion.headers.update(HEADERS)
    filas, cache = [], {}          # cache: no se vuelve a descargar un libro ya visto en otro tema
    avisar("Consultando la lista de libros por tema...", 0.0)

    # 1) lista de libros por tema
    listas = {}
    for tema in temas:
        avisar(f"Buscando libros de '{tema}'...")
        listas[tema] = buscar_libros_por_tema(tema, libros_por_tema, sesion, avisar)
        avisar(f"Tema '{tema}': {len(listas[tema])} libros encontrados")

    if not any(listas.values()):
        avisar("Open Library no respondió a ninguna búsqueda. Espera unos minutos y reintenta.", 1.0)
        return 0

    total = sum(len(v) for v in listas.values()) or 1
    hecho = 0

    driver = abrir_navegador() if usar_navegador else None

    # 2) página de cada libro
    for tema, libros in listas.items():
        for libro in libros:
            hecho += 1
            key = libro.get("key")
            if not key:
                continue
            url = BASE_URL + key
            try:
                if key in cache:
                    fila = dict(cache[key], genero_busqueda=tema)
                else:
                    if driver:
                        html = descargar_con_navegador(url, driver, avisar)
                    else:
                        r = descargar(url, sesion)
                        html = r.text if r is not None else None
                    if html is None:
                        avisar(f"  [{hecho}/{total}] sin respuesta o bloqueado: {url}", hecho / total)
                        continue
                    fila = extraer_libro(html, tema, url, libro)
                    cache[key] = fila
                    time.sleep(PAUSA)
                filas.append(fila)
            except Exception as ex:   # un libro con HTML raro no debe tumbar todo el proceso
                avisar(f"  [{hecho}/{total}] error en {url}: {ex}", hecho / total)
                continue
            avisar(f"[{hecho}/{total}] {tema}: {fila['titulo'][:50]}", hecho / total)

    if driver:
        driver.quit()

    if not filas:
        avisar("No se obtuvo ningún libro (bloqueo anti-bots). Prueba usar_navegador=True.", 1.0)
        return 0, None

    # 3) CSV crudo
    with open(ruta_csv, "w", newline="", encoding="utf-8-sig") as f:
        escritor = csv.DictWriter(f, fieldnames=COLUMNAS)
        escritor.writeheader()
        escritor.writerows(filas)
    avisar(f"Listo: {len(filas)} filas guardadas en {ruta_csv}", 1.0)
    return len(filas), ruta_csv


if __name__ == "__main__":
    import sys
    # python scraping.py            -> peticiones normales
    # python scraping.py navegador  -> abre Chrome (Selenium)
    scrapear(usar_navegador="navegador" in sys.argv)
