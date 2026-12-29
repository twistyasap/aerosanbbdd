import re
from pathlib import Path

import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st


ASSETS_DIR = Path(__file__).parent / "assets"

# Colores de la interfaz (blanco + celeste Aerosan)
CELESTE = "#0284C7"
CELESTE_CLARO = "#E6F4FB"
TINTA = "#0F2B46"
TINTA_SUAVE = "#5B7186"
GRILLA = "#E7EEF4"
EJE = "#C2D3E0"
FONT = "Manrope, Segoe UI, system-ui, sans-serif"

# Paleta categórica validada para daltonismo (orden fijo: no reordenar).
# El primer color es el azul que se usa en gráficos de una sola serie.
CHART_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
# Escala secuencial (un solo tono, claro -> oscuro) para mapas de calor
HEAT_SCALE = [[0, "#F3F9FE"], [0.2, "#cce3fd"], [0.45, "#84b9f3"], [0.7, "#2370cd"], [1, "#0e3d7e"]]


def _register_template() -> None:
    axis = dict(
        gridcolor=GRILLA,
        linecolor=EJE,
        zeroline=False,
        automargin=True,
        tickfont=dict(color=TINTA_SUAVE, size=12),
        title=dict(font=dict(color=TINTA_SUAVE, size=12)),
    )
    pio.templates["aerosan"] = go.layout.Template(
        layout=dict(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family=FONT, color=TINTA, size=13),
            colorway=CHART_COLORS,
            xaxis=axis,
            yaxis=axis,
            separators=",.",
            hoverlabel=dict(bgcolor="#FFFFFF", bordercolor="#FFFFFF", align="left", font=dict(family=FONT, color=TINTA, size=13)),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text="", font=dict(size=12, color=TINTA_SUAVE)),
            margin=dict(l=8, r=24, t=36, b=8),
            bargap=0.28,
        )
    )


@st.cache_resource
def _css(mtime: float) -> str:
    """`mtime` hace que el CSS se vuelva a leer cuando se modifica styles.css."""
    from ui.footer import css_iconos

    return (ASSETS_DIR / "styles.css").read_text(encoding="utf-8") + css_iconos()


def apply_theme() -> None:
    _register_template()
    px.defaults.template = "aerosan"
    px.defaults.color_discrete_sequence = CHART_COLORS
    px.defaults.color_continuous_scale = HEAT_SCALE
    st.html(f"<style>{_css((ASSETS_DIR / 'styles.css').stat().st_mtime)}</style>")
    # Números que cuentan hasta su valor (el script se instala una sola vez por pestaña del navegador)
    js = (ASSETS_DIR / "contador.js").read_text(encoding="utf-8")
    st.html(f'<span class="fx-contador"></span><script>{js}</script>', unsafe_allow_javascript=True)


def _color_texto(fondo) -> str:
    """Texto blanco sobre colores oscuros y tinta sobre los claros, para que el número siempre se lea."""
    if not (isinstance(fondo, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", fondo)):
        return "#FFFFFF"
    r, g, b = (int(fondo[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return TINTA if 0.2126 * r**2.2 + 0.7152 * g**2.2 + 0.0722 * b**2.2 > 0.25 else "#FFFFFF"


def _tooltip_legible(traza) -> None:
    """Cambia el «Nombre=valor» de plotly por «Nombre: valor» con el valor destacado."""
    if traza.hovertemplate:
        traza.hovertemplate = re.sub(
            r"(^|<br>)([^=<>%]+)=(.*?)(?=<br>|<extra>|$)",
            rf"\1<span style='color:{TINTA_SUAVE}'>\2:</span> <b>\3</b>", traza.hovertemplate)


def render_plotly_chart(figure, key: str, height: int | None = None) -> None:
    figure.update_traces(
        selector=dict(type="bar"),
        marker_cornerradius=4,
        marker_line_width=0,
        outsidetextfont=dict(color=TINTA),
        cliponaxis=False,
    )
    figure.for_each_trace(
        lambda t: t.update(insidetextfont_color=_color_texto(t.marker.color)), selector=dict(type="bar"))
    figure.for_each_trace(_tooltip_legible)
    figure.update_traces(
        selector=dict(type="scatter"),
        line=dict(width=2.5),
        marker=dict(size=8, line=dict(width=2, color="#FFFFFF")),
        cliponaxis=False,
    )
    # Con una sola serie, el área bajo la línea se rellena suavemente
    if len(figure.data) == 1 and figure.data[0].type == "scatter":
        figure.update_traces(fill="tozeroy", fillcolor="rgba(37,125,224,0.08)")
    figure.update_traces(selector=dict(type="heatmap"), xgap=2, ygap=2)
    if height:
        figure.update_layout(height=height)

    st.plotly_chart(
        figure,
        theme=None,
        key=key,
        width="stretch",
        config={"displayModeBar": False, "locale": "es"},
    )
