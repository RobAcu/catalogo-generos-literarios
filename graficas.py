"""FASE 4 - Gráficas descriptivas (matplotlib). Cada función recibe datos y devuelve la figura."""
import matplotlib.pyplot as plt
import pandas as pd


def _validas(df):
    """Sinopsis reales (se excluyen las marcadas como 'Sin sinopsis disponible')."""
    return df[~df["sin_sinopsis"].astype(bool)]


def boxplot_longitud_por_genero(df):
    v = _validas(df)
    generos = sorted(v["genero"].unique())
    datos = [v.loc[v["genero"] == g, "longitud_caracteres"] for g in generos]
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.boxplot(datos, tick_labels=generos, patch_artist=True,
               boxprops=dict(facecolor="lightblue", color="blue"),
               medianprops=dict(color="red", linewidth=2),
               flierprops=dict(marker="o", markersize=4, markerfacecolor="orange"))
    ax.set_title("Longitud de sinopsis por género (boxplot)", fontsize=14, fontweight="bold")
    ax.set_xlabel("Género")
    ax.set_ylabel("Longitud (caracteres)")
    ax.grid(axis="y", linestyle="--", alpha=0.7)
    plt.setp(ax.get_xticklabels(), rotation=25, ha="right")
    fig.tight_layout()
    return fig


def histograma_longitud(df):
    v = _validas(df)["longitud_caracteres"]
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.hist(v, bins=30, color="steelblue", edgecolor="white")
    ax.axvline(v.mean(), color="red", linestyle="--", label=f"Media: {v.mean():.0f}")
    ax.axvline(v.median(), color="green", linestyle="-", label=f"Mediana: {v.median():.0f}")
    ax.set_title("Distribución de la longitud de sinopsis", fontsize=14, fontweight="bold")
    ax.set_xlabel("Longitud (caracteres)")
    ax.set_ylabel("Número de libros")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.5)
    fig.tight_layout()
    return fig


def barras_proporcion_por_genero(df):
    prop = df["genero"].value_counts(normalize=True).mul(100).sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=(10, 5.5))
    barras = ax.bar(prop.index, prop.values, color=plt.cm.tab10.colors[: len(prop)])
    for b, p in zip(barras, prop.values):
        ax.text(b.get_x() + b.get_width() / 2, p + 0.3, f"{p:.1f}%", ha="center", fontsize=9)
    ax.set_title("Proporción de libros por género", fontsize=14, fontweight="bold")
    ax.set_xlabel("Género")
    ax.set_ylabel("Porcentaje del catálogo (%)")
    ax.grid(axis="y", linestyle="--", alpha=0.5)
    plt.setp(ax.get_xticklabels(), rotation=25, ha="right")
    fig.tight_layout()
    return fig


def barras_faltantes_duplicados(calidad):
    """calidad: DataFrame con genero, valores_faltantes, registros_duplicados. 2 subplots de barras."""
    calidad = calidad.sort_values("genero")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.5))
    ax1.bar(calidad["genero"], calidad["valores_faltantes"], color="tomato")
    ax1.set_title("Valores faltantes por género", fontweight="bold")
    ax1.set_ylabel("Cantidad")
    ax2.bar(calidad["genero"], calidad["registros_duplicados"], color="slateblue")
    ax2.set_title("Duplicados detectados por género", fontweight="bold")
    ax2.set_ylabel("Cantidad")
    for ax in (ax1, ax2):
        ax.grid(axis="y", linestyle="--", alpha=0.5)
        plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    fig.suptitle("Calidad de datos del catálogo", fontsize=14, fontweight="bold")
    fig.tight_layout()
    return fig
