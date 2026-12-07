"""
Aplicación Flet - Catálogo de Géneros Literarios
Menú: Scraping | Limpieza | MongoDB | Boxplot | Histograma | Libros por género | Faltantes/Duplicados
Ejecutar:  python app.py

Cada ejecución guarda archivos NUEVOS (con fecha y hora) en la carpeta datos/. En cada etapa se puede elegir
un archivo ya generado o crear uno nuevo. MongoDB: una sola base (proyecto_libros); se reemplaza 'catalogo' o se crea una colección nueva por archivo.
"""
import inspect
import threading
from pathlib import Path

import flet as ft
import flet_charts as fch
import pandas as pd

import graficas
import limpieza
import mongo_carga
import scraping
from rutas import etiqueta, listar_crudos, listar_limpios, ruta_calidad, ruta_registro

MAX_FILAS_MUESTRA = 15   # filas de las tablas de vista previa (si hay menos, se muestran las que haya)
SIN_ARCHIVOS = "(no hay archivos todavía)"


def main(page: ft.Page):
    page.title = "Catálogo de Géneros Literarios"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.window.width = 1250
    page.window.height = 800
    page.padding = 10

    contenido = ft.Container(expand=True, padding=15)
    vistas = {}                                   # solo la vista de scraping se conserva (tiene un proceso en curso)
    estado = {"crudo": None, "limpio": None, "indice": 0}   # archivos activos que se comparten entre pantallas

    # ---------------- utilidades ----------------
    def aviso(texto, color="red"):
        return ft.Column([ft.Text(texto, color=color, size=16)])

    def titulo(texto):
        return ft.Text(texto, size=22, weight=ft.FontWeight.BOLD)

    def formato(v):
        if pd.isna(v):
            return ""
        if isinstance(v, float) and v.is_integer():
            return str(int(v))                    # 531.0 -> 531
        return str(v)[:40]

    def tabla_df(df, max_filas=MAX_FILAS_MUESTRA):
        """DataTable con las primeras filas (las que haya, hasta max_filas)."""
        muestra = df.head(max_filas)
        columnas = [ft.DataColumn(ft.Text(str(c), weight=ft.FontWeight.BOLD)) for c in muestra.columns]
        filas = [ft.DataRow(cells=[ft.DataCell(ft.Text(formato(v))) for v in fila])
                 for fila in muestra.itertuples(index=False)]
        return ft.Row([ft.DataTable(columns=columnas, rows=filas)], scroll=ft.ScrollMode.AUTO)

    def selector(rutas, activa, al_elegir, texto):
        """Dropdown con archivos ya generados. Compatible con versiones de Flet que usan on_select u on_change."""
        Opcion = getattr(ft, "DropdownOption", None) or ft.dropdown.Option
        dd = ft.Dropdown(
            label=texto, width=620,
            options=[Opcion(key=str(r), text=etiqueta(r)) for r in rutas] or [Opcion(key="", text=SIN_ARCHIVOS)],
            value=str(activa) if activa else None,
        )
        evento = "on_select" if "on_select" in inspect.signature(ft.Dropdown.__init__).parameters else "on_change"
        setattr(dd, evento, lambda e: al_elegir(Path(e.control.value)) if e.control.value else None)
        return dd

    def crudo_activo():
        rutas = listar_crudos()
        if estado["crudo"] not in rutas:
            estado["crudo"] = rutas[0] if rutas else None      # por defecto, el más reciente
        return rutas

    def limpio_activo():
        rutas = listar_limpios()
        if estado["limpio"] not in rutas:
            estado["limpio"] = rutas[0] if rutas else None
        return rutas

    # ---------------- 1. Scraping ----------------
    def construir_scraping():
        n_por_tema = ft.TextField(label="Libros por género (1-100)", value=str(scraping.LIBROS_POR_TEMA), width=220)
        boton = ft.Button("Generar CSV nuevo (scraping)")
        usar_chrome = ft.Checkbox(label="Usar navegador Chrome (si Open Library bloquea)", value=False)
        barra = ft.ProgressBar(value=0, width=600)
        estado_txt = ft.Text("Cada scraping crea un archivo nuevo en datos/; no se sobrescribe ninguno.")
        registro = ft.ListView(spacing=2, auto_scroll=True)
        marco = ft.Container(registro, height=200, border=ft.Border.all(1, ft.Colors.OUTLINE), padding=8)
        zona_selector = ft.Column()
        previa = ft.Column()

        def mostrar_previa(ruta):
            estado["crudo"] = ruta
            try:
                df = pd.read_csv(ruta, dtype=str, encoding="utf-8-sig")
                previa.controls = [ft.Text(f"Archivo: {ruta.name} - muestra de {min(MAX_FILAS_MUESTRA, len(df))} de {len(df)} filas:"),
                                   tabla_df(df.drop(columns=["sinopsis"], errors="ignore"))]
            except Exception as ex:
                previa.controls = [ft.Text(f"No se pudo leer el archivo: {ex}", color="red")]
            page.update()

        def refrescar_selector():
            rutas = crudo_activo()
            zona_selector.controls = [selector(rutas, estado["crudo"], mostrar_previa,
                                               "O elige un CSV crudo ya generado para ver su muestra")]

        def log(msg, prog=None):
            registro.controls.append(ft.Text(msg, size=12))
            estado_txt.value = msg
            if prog is not None:
                barra.value = prog
            page.update()

        def trabajo(n, navegador):
            try:
                total, ruta = scraping.scrapear(libros_por_tema=n, callback=log, usar_navegador=navegador)
                if ruta:
                    estado_txt.value = f"Scraping terminado: {total} filas guardadas en datos/{ruta.name}"
                    refrescar_selector()
                    mostrar_previa(ruta)
                else:
                    estado_txt.value = "No se pudo generar el CSV (revisa el registro)."
            except Exception as ex:
                estado_txt.value = f"Error: {ex}"
            boton.disabled = False
            page.update()

        def iniciar(e):
            try:
                n = int(n_por_tema.value)
                if not 1 <= n <= 100:
                    raise ValueError
            except ValueError:
                estado_txt.value = "Escribe un número entero entre 1 y 100."
                page.update()
                return
            boton.disabled = True
            registro.controls.clear()
            barra.value = 0
            page.update()
            threading.Thread(target=trabajo, args=(n, usar_chrome.value), daemon=True).start()

        boton.on_click = iniciar
        refrescar_selector()
        return ft.Column([titulo("Scraping / Generar CSV"),
                          ft.Text("Descarga libros de Open Library y crea un CSV nuevo con fecha y hora."),
                          ft.Row([n_por_tema, boton]), usar_chrome, barra, estado_txt, marco,
                          ft.Divider(), zona_selector, previa], scroll=ft.ScrollMode.AUTO, expand=True)

    # ---------------- 2. Limpieza ----------------
    def construir_limpieza():
        rutas_crudos = crudo_activo()
        boton = ft.Button("Ejecutar limpieza (crea un CSV limpio nuevo)")
        estado_txt = ft.Text("")
        reglas = ft.ListView(spacing=3)
        marco = ft.Container(reglas, height=260, border=ft.Border.all(1, ft.Colors.OUTLINE), padding=8)
        previa = ft.Column()
        zona_limpios = ft.Column()

        def elegir_crudo(ruta):
            estado["crudo"] = ruta

        def mostrar_limpio(ruta):
            """Muestra un CSV limpio ya generado (y su registro de reglas, si existe) y lo deja como activo."""
            estado["limpio"] = ruta
            try:
                df = pd.read_csv(ruta, encoding="utf-8-sig")
                previa.controls = [ft.Text(f"Archivo limpio: {ruta.name} - muestra de {min(MAX_FILAS_MUESTRA, len(df))} de {len(df)} filas:"),
                                   tabla_df(df.drop(columns=["sinopsis"], errors="ignore"))]
                rr = ruta_registro(ruta)
                reglas.controls = ([ft.Text(linea, size=12, selectable=True) for linea in rr.read_text(encoding="utf-8").splitlines()]
                                   if rr.exists() else [ft.Text("(sin registro de reglas para este archivo)")])
            except Exception as ex:
                previa.controls = [ft.Text(f"No se pudo leer el archivo: {ex}", color="red")]
            page.update()

        def refrescar_limpios():
            zona_limpios.controls = [selector(limpio_activo(), estado["limpio"], mostrar_limpio,
                                              "O elige un CSV limpio ya generado (para ver su registro y usarlo en Mongo y gráficas)")]

        def ejecutar(e):
            if not estado["crudo"]:
                estado_txt.value, estado_txt.color = "Primero genera o elige un CSV crudo.", "red"
                page.update()
                return
            try:
                df, registro, _, ruta = limpieza.limpiar(estado["crudo"])
            except Exception as ex:
                estado_txt.value, estado_txt.color = f"Error: {ex}", "red"
                page.update()
                return
            estado["limpio"] = ruta
            estado_txt.value, estado_txt.color = f"Listo: {len(df)} registros guardados en datos/{ruta.name}", "green"
            reglas.controls = [ft.Text(r, size=12, selectable=True) for r in registro]
            previa.controls = [ft.Text(f"Muestra de {min(MAX_FILAS_MUESTRA, len(df))} de {len(df)} filas:"),
                               tabla_df(df.drop(columns=["sinopsis"]))]
            refrescar_limpios()
            page.update()

        boton.on_click = ejecutar
        refrescar_limpios()
        return ft.Column([titulo("Limpieza de datos"),
                          selector(rutas_crudos, estado["crudo"], elegir_crudo, "CSV crudo que se va a limpiar"),
                          boton, estado_txt, ft.Text("Registro de reglas aplicadas:"), marco,
                          ft.Divider(), zona_limpios, previa], scroll=ft.ScrollMode.AUTO, expand=True)

    # ---------------- 3. MongoDB ----------------
    def construir_mongo():
        rutas = limpio_activo()
        host = ft.TextField(label="Host", value="localhost", width=200)
        puerto = ft.TextField(label="Puerto", value="27017", width=120)
        boton = ft.Button("Cargar a MongoDB")
        nueva = ft.Checkbox(label="Guardar en una colección NUEVA de este archivo (catalogo_<fecha_hora>) "
                                  "en vez de reemplazar 'catalogo'", value=False)
        estado_txt = ft.Text("")
        resultado = ft.Column()

        def elegir(ruta):
            estado["limpio"] = ruta

        def cargar(e):
            if not estado["limpio"]:
                estado_txt.value, estado_txt.color = "Primero ejecuta la limpieza o elige un CSV limpio.", "red"
                page.update()
                return
            try:
                r = mongo_carga.cargar(estado["limpio"], host=host.value, port=int(puerto.value),
                                       modo="nueva" if nueva.value else "reemplazar")
            except Exception as ex:
                estado_txt.value, estado_txt.color = f"No se pudo cargar (¿está encendido MongoDB?): {ex}", "red"
                page.update()
                return
            estado_txt.value = (f"Archivo: {r['archivo']} | Colección: proyecto_libros.{r['coleccion']} | "
                                f"Documentos: {r['total_coleccion']}")
            estado_txt.color = "green"
            conteo = pd.DataFrame({"genero": list(r["por_genero"]), "documentos": list(r["por_genero"].values())})
            colecciones = pd.DataFrame({"coleccion": list(r["colecciones"]), "documentos": list(r["colecciones"].values())})
            resultado.controls = [ft.Text("Conteo por género (de la colección cargada):"), tabla_df(conteo, 20),
                                  ft.Text("Colecciones que hay ahora en la base proyecto_libros:"), tabla_df(colecciones, 50)]
            page.update()

        boton.on_click = cargar
        return ft.Column([titulo("MongoDB"),
                          ft.Text("Base: proyecto_libros. Por defecto se reemplaza la colección 'catalogo'; "
                                  "o marca la casilla para crear una colección nueva por archivo."),
                          selector(rutas, estado["limpio"], elegir, "CSV limpio que se va a cargar"),
                          ft.Row([host, puerto]), nueva, boton, estado_txt, resultado], scroll=ft.ScrollMode.AUTO, expand=True)

    # ---------------- 4-7. Gráficas ----------------
    figuras = {}   # (titulo, archivo) -> (fecha_del_csv, figura). La figura se reutiliza y NO se cierra con plt.close:
                   # el control MatplotlibChart la necesita viva al desmontarse (si no: 'remove_web_socket').

    def vista_grafica(texto, generar, usa_calidad=False):
        rutas = limpio_activo()
        if not estado["limpio"]:
            return aviso("No hay datos todavía. Ejecuta primero Scraping y Limpieza.")
        ruta_datos = ruta_calidad(estado["limpio"]) if usa_calidad else estado["limpio"]
        if not ruta_datos.exists():
            return aviso(f"No existe {ruta_datos.name}. Elige otro CSV limpio o vuelve a ejecutar la limpieza.")

        def elegir(ruta):
            estado["limpio"] = ruta
            mostrar(estado["indice"])                       # redibuja la gráfica con el archivo elegido

        clave = (texto, str(ruta_datos))
        version = ruta_datos.stat().st_mtime
        if clave not in figuras or figuras[clave][0] != version:
            df = pd.read_csv(ruta_datos, encoding="utf-8-sig")
            figuras[clave] = (version, generar(df))
        return ft.Column([titulo(texto),
                          selector(rutas, estado["limpio"], elegir, "CSV limpio que se usa en la gráfica"),
                          fch.MatplotlibChart(figure=figuras[clave][1], expand=True)], expand=True)

    opciones = [
        ("Scraping / Generar CSV", ft.Icons.CLOUD_DOWNLOAD, lambda: vistas.setdefault("scraping", construir_scraping())),
        ("Limpieza de datos", ft.Icons.CLEANING_SERVICES, construir_limpieza),
        ("MongoDB", ft.Icons.STORAGE, construir_mongo),
        ("Gráfica Longitud de sinopsis por género (Boxplot)", ft.Icons.CANDLESTICK_CHART,
         lambda: vista_grafica("Longitud de sinopsis por género", graficas.boxplot_longitud_por_genero)),
        ("Histograma de longitud de sinopsis", ft.Icons.BAR_CHART,
         lambda: vista_grafica("Histograma de longitud de sinopsis", graficas.histograma_longitud)),
        ("Libros por género", ft.Icons.MENU_BOOK,
         lambda: vista_grafica("Libros por género", graficas.barras_proporcion_por_genero)),
        ("Conteo de faltantes / Conteo de duplicados", ft.Icons.FACT_CHECK,
         lambda: vista_grafica("Calidad de datos", graficas.barras_faltantes_duplicados, usa_calidad=True)),
    ]

    def mostrar(indice):
        estado["indice"] = indice
        try:
            contenido.content = opciones[indice][2]()
        except Exception as ex:                       # mostrar el error en pantalla sin bloquear el menú
            contenido.content = aviso(f"No se pudo mostrar esta opción: {ex}")
        page.update()

    menu = ft.NavigationRail(
        selected_index=0,
        extended=True,
        min_extended_width=300,
        label_type=ft.NavigationRailLabelType.NONE,
        destinations=[ft.NavigationRailDestination(icon=icono, label=nombre) for nombre, icono, _ in opciones],
        on_change=lambda e: mostrar(e.control.selected_index),
    )

    page.add(ft.Row([menu, ft.VerticalDivider(width=1), contenido], expand=True))
    mostrar(0)


if __name__ == "__main__":
    ft.run(main)
