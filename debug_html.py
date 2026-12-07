"""Descarga UNA página de libro y muestra pistas para ajustar los selectores del scraper."""
import re
import sys

import pandas as pd
import requests

import scraping

if len(sys.argv) > 1:
    url = sys.argv[1]
else:
    url = pd.read_csv(scraping.CSV_CRUDO, encoding="utf-8-sig")["url"].iloc[0]

print("URL:", url)
r = requests.get(url, headers=scraping.HEADERS, timeout=20)
r.encoding = "utf-8"
html = r.text
open("debug_pagina.html", "w", encoding="utf-8").write(html)
print("Status:", r.status_code, "| Tamaño HTML:", len(html), "| Bloqueo:", scraping.es_bloqueo(html))
print("Veces que aparece 'ld+json':", html.count("ld+json"))

for palabra in ["class=\"subjects", "subjects", "description", "read-more", "og:description"]:
    pos = [m.start() for m in re.finditer(re.escape(palabra), html)]
    print(f"\n=== '{palabra}': {len(pos)} apariciones ===")
    for p in pos[:3]:
        print("...", re.sub(r"\s+", " ", html[max(0, p - 120): p + 260]), "...")
print("\nListo. Pega esta salida en el chat y sube debug_pagina.html")
