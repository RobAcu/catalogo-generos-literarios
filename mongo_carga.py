"""FASE 3 - Carga del CSV limpio a MongoDB (base proyecto_libros).

Dos modos de carga (siempre dentro de la MISMA base, así no se crean más bases de datos):
  "reemplazar" -> colección 'catalogo' (la que pide el proyecto); su contenido anterior se reemplaza.
  "nueva"      -> colección propia del archivo, p. ej. 'catalogo_20261205_110200'. Si ese mismo archivo
                  ya se había cargado, su colección se reemplaza (no se duplican documentos).
"""
from pathlib import Path

import pandas as pd
from pymongo import MongoClient

from rutas import RE_LIMPIO, listar_limpios

BASE = "proyecto_libros"
COLECCION = "catalogo"


def nombre_coleccion(ruta_csv, modo="reemplazar"):
    """'catalogo' en modo reemplazar; 'catalogo_<fecha_hora del archivo>' en modo nueva."""
    if modo == "reemplazar":
        return COLECCION
    if modo != "nueva":
        raise ValueError("modo debe ser 'reemplazar' o 'nueva'")
    m = RE_LIMPIO.fullmatch(Path(ruta_csv).name)
    return f"{COLECCION}_{m.group(1)}" if m else f"{COLECCION}_anterior"


def cargar(ruta_csv=None, host="localhost", port=27017, modo="reemplazar"):
    """Carga un CSV limpio (por defecto, el más reciente) con la sinopsis como texto y devuelve un resumen."""
    if ruta_csv is None:
        limpios = listar_limpios()
        if not limpios:
            raise FileNotFoundError("No hay CSV limpio. Ejecuta primero la limpieza.")
        ruta_csv = limpios[0]
    nombre = nombre_coleccion(ruta_csv, modo)         # valida el modo antes de conectarse

    cliente = MongoClient(host=host, port=port, serverSelectionTimeoutMS=4000)
    cliente.admin.command("ping")                       # falla pronto si Mongo no está encendido

    df = pd.read_csv(ruta_csv, encoding="utf-8-sig")
    df = df.astype(object).where(pd.notna(df), None)    # NaN -> None (Mongo guarda null)
    documentos = df.to_dict("records")

    db = cliente[BASE]
    coleccion = db[nombre]
    coleccion.delete_many({})                           # recargar sin duplicar documentos
    resultado = coleccion.insert_many(documentos)

    por_genero = list(coleccion.aggregate([
        {"$group": {"_id": "$genero", "total": {"$sum": 1}}},
        {"$sort": {"total": -1}},
    ]))
    return {
        "archivo": getattr(ruta_csv, "name", str(ruta_csv)),
        "coleccion": nombre,
        "insertados": len(resultado.inserted_ids),
        "total_coleccion": coleccion.count_documents({}),
        "por_genero": {d["_id"]: d["total"] for d in por_genero},
        "colecciones": {n: db[n].count_documents({}) for n in sorted(db.list_collection_names())},
        "ejemplo": coleccion.find_one({}, {"_id": 0, "sinopsis": 0}),
    }


if __name__ == "__main__":
    r = cargar()
    print(f"Colección: {BASE}.{r['coleccion']} | Insertados: {r['insertados']} | En la colección: {r['total_coleccion']}")
    for g, n in r["por_genero"].items():
        print(f"  {g}: {n}")
    print("Colecciones en la base:", r["colecciones"])
