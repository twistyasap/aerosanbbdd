"""Piezas reutilizables de la interfaz: tarjetas de gráfico con buscador y filtros propios,
filtro de período, métricas y botones de descarga."""
from datetime import date, timedelta
from html import escape

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from ui.theme import CHART_COLORS, TINTA, TINTA_SUAVE, render_plotly_chart
from utils import a_excel_bytes, mapear_unicos, norm

GRIS_OTROS = "#9AA9B8"
PERSISTIR = "session"  # los filtros se conservan al cambiar de sección


# ---------------------------------------------------------------- búsqueda
def terminos_busqueda(texto: str) -> list[str]:
    return [norm(t).strip() for t in str(texto or "").split(",") if t.strip()]


def _a_texto_busqueda(v) -> str:
    if isinstance(v, (list, tuple, set)):
        return norm(" ".join(str(x) for x in v))
    if v is None or (isinstance(v, float) and v != v):
        return ""
    return norm(str(v))


def filtrar_texto(df: pd.DataFrame, columnas: list[str], texto: str, todas: bool = False) -> pd.DataFrame:
    """Deja las filas donde aparece alguno (o todos) de los términos separados por coma."""
    terminos = terminos_busqueda(texto)
    columnas = [c for c in columnas if c in df.columns]
    if not terminos or not columnas or df.empty:
        return df
    # Cada valor distinto se revisa una sola vez (mucho más rápido que unir textos fila por fila).
    # Matriz filas × términos: ¿aparece el término en alguna de las columnas?
    encontrado = {t: None for t in terminos}
    for c in columnas:
        textos = mapear_unicos(df[c], _a_texto_busqueda)
        for t in terminos:
            m = mapear_unicos(textos, lambda s, t=t: t in s).astype(bool).values
            encontrado[t] = m if encontrado[t] is None else (encontrado[t] | m)
    masks = list(encontrado.values())
    mask = masks[0]
    for m in masks[1:]:
        mask = (mask & m) if todas else (mask | m)
    return df[mask]


def _es_columna_lista(s: pd.Series) -> bool:
    muestra = s.dropna().head(20)
    return not muestra.empty and isinstance(muestra.iloc[0], (list, tuple))


def opciones_de(s: pd.Series) -> list:
    if _es_columna_lista(s):
        return sorted({x for lst in s.dropna() for x in lst if x not in ("", None)})
    return sorted(x for x in s.dropna().unique().tolist() if x != "")


def filtrar_valores(df: pd.DataFrame, col: str, valores: list) -> pd.DataFrame:
    if not valores or col not in df.columns:
        return df
    if _es_columna_lista(df[col]):
        vset = set(valores)
        return df[df[col].map(lambda l: bool(vset.intersection(l or [])))]
    return df[df[col].isin(valores)]


def limpiar_claves(claves: list[str]) -> None:
    for k in claves:
        if k in st.session_state:
            del st.session_state[k]


def contar_activos(defaults: dict) -> int:
    n = 0
    for k, dv in defaults.items():
        v = st.session_state.get(k, dv)
        if v not in (dv, None) and v != [] and v != "":
            n += 1
    return n


# ---------------------------------------------------------------- colores
def mapa_colores(serie: pd.Series, max_colores: int = 7) -> dict:
    """Color fijo por categoría (sigue a la categoría aunque cambien los filtros).
    Las más frecuentes reciben color propio; el resto se agrupa en 'Otros' (gris)."""
    if _es_columna_lista(serie):
        serie = serie.explode()
    vc = serie.dropna().astype(str).value_counts()
    cats = vc.index.tolist()
    mapa = {c: CHART_COLORS[i] for i, c in enumerate(cats[:max_colores])}
    if len(cats) > max_colores:
        mapa["Otros"] = GRIS_OTROS
    return mapa


def _aplicar_otros(d: pd.DataFrame, col: str, colores: dict | None) -> pd.DataFrame:
    if not colores or col not in d.columns:
        return d
    d = d.copy()
    d[col] = d[col].astype(str).where(d[col].astype(str).isin(colores), "Otros")
    return d


def _alto(n_barras: int, minimo: int = 300) -> int:
    return max(minimo, min(900, 30 * n_barras + 90))


# ---------------------------------------------------------------- constructores de gráficos
def _numeros_apilados(fig, totales: pd.Series, valor: str) -> None:
    """Barras horizontales apiladas: cantidad dentro de cada tramo, total al final y tooltip con el porcentaje."""
    maximo = totales.max() * 1.1
    for tr in fig.data:
        # Solo llevan número los tramos con ancho suficiente (estimado para una tarjeta de media pantalla);
        # los demás se ven en el tooltip
        tr.text = [f"<b>{n:,.0f}</b>".replace(",", ".") if n / maximo * 400 >= 6.5 * len(str(int(n))) + 6 else ""
                   for n in tr.x]
        tr.customdata = [[n / totales[c] * 100, totales[c]] for n, c in zip(tr.x, tr.y)]
        tr.hovertemplate = (
            f"<b>%{{y}}</b><br><span style='color:{tr.marker.color}'>■</span> {tr.name}<br>"
            f"<span style='font-size:18px'><b>%{{x:,d}}</b></span> {valor.lower()}<br>"
            f"<span style='color:{TINTA_SUAVE}'>%{{customdata[0]:.1f}}% de %{{customdata[1]:,d}}</span><extra></extra>"
        )
    fig.update_traces(textposition="inside", insidetextanchor="middle", textangle=0,
                      textfont_size=12)
    fig.add_trace(go.Scatter(
        x=totales.values, y=totales.index, mode="text", texttemplate="  <b>%{x:,d}</b>", textposition="middle right",
        textfont=dict(size=13, color=TINTA), hoverinfo="skip", showlegend=False, cliponaxis=False,
    ))
    # En pantallas angostas, los números que ya no caben se ocultan en vez de achicarse
    fig.update_layout(uniformtext=dict(minsize=11, mode="hide"), bargap=0.2)
    fig.update_xaxes(range=[0, maximo])


def fig_ranking(d, col, top=15, valor="Cantidad", color=None, colores=None, etiqueta=None, etiqueta_color=None):
    """Barras horizontales ordenadas de mayor a menor (opcionalmente apiladas por `color`)."""
    if col not in d.columns or d.empty:
        return None
    d = d[d[col].notna() & (d[col].astype(str) != "")]
    if d.empty:
        return None
    labels = {col: etiqueta or col, valor: valor}
    if color:
        d = _aplicar_otros(d, color, colores)
        labels[color] = etiqueta_color or color
        tops = d[col].value_counts().head(top).index
        g = d[d[col].isin(tops)].groupby([col, color]).size().reset_index(name=valor)
        fig = px.bar(
            g, x=valor, y=col, color=color, orientation="h", labels=labels,
            color_discrete_map=colores or {}, category_orders={color: list((colores or {}).keys())},
        )
        tabla = g.pivot_table(index=col, columns=color, values=valor, fill_value=0, aggfunc="sum")
        tabla["Total"] = tabla.sum(axis=1)
        _numeros_apilados(fig, tabla["Total"], valor)
        tabla = tabla.sort_values("Total", ascending=False).reset_index().rename(columns={col: labels[col]})
        n = len(tops)
    else:
        g = d[col].value_counts().head(top).reset_index()
        g.columns = [col, valor]
        fig = px.bar(g, x=valor, y=col, orientation="h", text=valor, labels=labels)
        fig.update_traces(textposition="outside")
        tabla = g.rename(columns={col: labels[col]})
        n = len(g)
    fig.update_layout(yaxis={"categoryorder": "total ascending", "title": None}, height=_alto(n))
    return fig, tabla


def fig_columnas(d, col, valor="Cantidad", color=None, colores=None, etiqueta=None, etiqueta_color=None, orden=None):
    """Columnas verticales por categoría (opcionalmente apiladas por `color`)."""
    if col not in d.columns or d.empty:
        return None
    labels = {col: etiqueta or col, valor: valor}
    if color:
        d = _aplicar_otros(d, color, colores)
        labels[color] = etiqueta_color or color
        g = d.groupby([col, color]).size().reset_index(name=valor)
        fig = px.bar(
            g, x=col, y=valor, color=color, labels=labels, color_discrete_map=colores or {},
            category_orders={color: list((colores or {}).keys()), **({col: orden} if orden else {})},
        )
        tabla = g.pivot_table(index=col, columns=color, values=valor, fill_value=0, aggfunc="sum").reset_index()
    else:
        g = d[col].value_counts().reset_index()
        g.columns = [col, valor]
        fig = px.bar(g, x=col, y=valor, text=valor, labels=labels, category_orders={col: orden} if orden else None)
        fig.update_traces(textposition="outside")
        tabla = g
    fig.update_layout(xaxis={"title": None, "type": "category"}, height=340)
    return fig, tabla.rename(columns={col: labels[col]})


def fig_por_hora(d, col_hora, valor="Cantidad", color=None, colores=None, etiqueta_x="Hora", etiqueta_color=None, corte=None):
    """Barras por hora del día (0 a 23 h). `corte` dibuja una línea vertical (hora decimal)."""
    d = d.dropna(subset=[col_hora])
    if d.empty:
        return None
    d = d.assign(_h=d[col_hora].astype(int))
    labels = {"_h": etiqueta_x, valor: valor}
    if color:
        d = _aplicar_otros(d, color, colores)
        labels[color] = etiqueta_color or color
        g = d.groupby(["_h", color]).size().reset_index(name=valor)
        fig = px.bar(
            g, x="_h", y=valor, color=color, labels=labels,
            color_discrete_map=colores or {}, category_orders={color: list((colores or {}).keys())},
        )
        tabla = g.pivot_table(index="_h", columns=color, values=valor, fill_value=0, aggfunc="sum")
        tabla["Total"] = tabla.sum(axis=1)
        tabla = tabla.reset_index()
    else:
        g = d.groupby("_h").size().reset_index(name=valor)
        fig = px.bar(g, x="_h", y=valor, text=valor, labels=labels)
        fig.update_traces(textposition="outside")
        tabla = g
    fig.update_xaxes(dtick=1, range=[-0.5, 23.5], title=etiqueta_x)
    if corte is not None:
        fig.add_vline(x=corte, line_dash="dash", line_color="#0F2B46", line_width=1.5,
                      annotation_text="Hora de corte", annotation_font_color="#0F2B46")
    fig.update_layout(height=340)
    tabla["_h"] = tabla["_h"].map(lambda h: f"{int(h):02d}:00")
    return fig, tabla.rename(columns={"_h": etiqueta_x})


def fig_calor(d, fila, columna, top=15, etiqueta_fila=None, etiqueta_col=None):
    d = d[d[fila].notna() & d[columna].notna()]
    if d.empty:
        return None
    tops = d[fila].value_counts().head(top).index
    cruce = pd.crosstab(d.loc[d[fila].isin(tops), fila], d.loc[d[fila].isin(tops), columna])
    if cruce.empty:
        return None
    cruce = cruce.loc[cruce.sum(axis=1).sort_values(ascending=False).index]
    fig = px.imshow(cruce, text_auto=True, aspect="auto",
                    labels={"x": etiqueta_col or columna, "y": etiqueta_fila or fila, "color": "Cantidad"})
    fig.update_layout(height=_alto(len(cruce), 320), coloraxis_showscale=False)
    return fig, cruce.reset_index()


# ---------------------------------------------------------------- tarjeta de gráfico
@st.fragment
def tarjeta_grafico(
    key: str,
    titulo: str,
    df: pd.DataFrame,
    construir,
    *,
    ayuda: str | None = None,
    buscar_en: list[str] | None = None,
    buscar_placeholder: str = "Buscar en este gráfico…",
    filtros: dict[str, str] | None = None,
    top: int | None = None,
    casillas: list[tuple] | None = None,
):
    """Tarjeta con título, buscador propio y menú "Filtros" que solo afecta a este gráfico.

    construir(df_filtrado, top_n) -> figura | (figura, tabla) | None
    filtros:  {"Etiqueta visible": "columna"}  -> listas desplegables dentro del menú
    casillas: [("Etiqueta", funcion(df) -> df, valor_por_defecto)]
    """
    filtros = filtros or {}
    casillas = casillas or []
    k_q, k_top, k_tabla = f"{key}_q", f"{key}_top", f"{key}_tabla"
    k_fil = {et: f"{key}_f{i}" for i, et in enumerate(filtros)}
    k_cas = [f"{key}_c{i}" for i in range(len(casillas))]
    defaults = {k_top: top, k_tabla: False, **{k: [] for k in k_fil.values()},
                **{k: c[2] for k, c in zip(k_cas, casillas)}}
    n_activos = contar_activos({k: v for k, v in defaults.items() if k != k_tabla})

    with st.container(border=True, key=f"card_{key}"):
        if buscar_en:
            c_tit, c_busq, c_menu = st.columns([4.6, 3.4, 1.5], vertical_alignment="center")
        else:
            c_tit, c_menu = st.columns([8, 1.5], vertical_alignment="center")
            c_busq = None

        ayuda_html = f'<p class="ayuda-tarjeta">{escape(ayuda)}</p>' if ayuda else ""
        c_tit.markdown(f'<p class="titulo-tarjeta">{escape(titulo)}</p>{ayuda_html}', unsafe_allow_html=True)

        texto = ""
        if c_busq is not None:
            texto = c_busq.text_input(
                "Buscar", key=k_q, placeholder=buscar_placeholder, label_visibility="collapsed",
                icon=":material/search:", type="search", live="300ms", persist_state=PERSISTIR,
                help="Puedes escribir varias palabras separadas por coma.",
            )

        etiqueta_menu = f"Filtros ({n_activos})" if n_activos else "Filtros"
        with c_menu.popover(etiqueta_menu, icon=":material/tune:", width="stretch",
                            type="primary" if n_activos else "secondary"):
            vals_cas = [
                st.checkbox(et, value=dv, key=k, persist_state=PERSISTIR)
                for (et, _f, dv), k in zip(casillas, k_cas)
            ]
            sel_fil = {}
            for et, col in filtros.items():
                if col in df.columns:
                    sel_fil[col] = st.multiselect(et, opciones_de(df[col]), key=k_fil[et],
                                                  placeholder="Todos", persist_state=PERSISTIR)
            top_n = top
            if top:
                top_n = st.slider("¿Cuántos mostrar?", 5, max(40, top * 2), value=top, step=1,
                                  key=k_top, persist_state=PERSISTIR)
            ver_tabla = st.toggle("Ver los datos en tabla", key=k_tabla, persist_state=PERSISTIR)
            st.button("Quitar filtros de este gráfico", icon=":material/filter_alt_off:",
                      on_click=limpiar_claves, args=([k_q, *defaults.keys()],), width="stretch",
                      key=f"{key}_reset")

        d = df
        for (_et, func, _dv), val in zip(casillas, vals_cas):
            if val:
                d = func(d)
        for col, vals in sel_fil.items():
            d = filtrar_valores(d, col, vals)
        if texto:
            d = filtrar_texto(d, buscar_en, texto)

        if d.empty:
            st.info("No hay datos que coincidan con la búsqueda o los filtros de este gráfico.", icon=":material/search_off:")
            return
        resultado = construir(d, top_n)
        if resultado is None:
            st.caption("Sin datos suficientes para dibujar este gráfico.")
            return
        fig, tabla = resultado if isinstance(resultado, tuple) else (resultado, None)
        render_plotly_chart(fig, key=f"{key}_fig")
        if ver_tabla and tabla is not None:
            st.dataframe(tabla, hide_index=True, width="stretch")


# ---------------------------------------------------------------- filtro de período
PERIODOS = [
    "Todo el período",
    "Este año",
    "Este mes",
    "Últimos 30 días",
    "Últimos 7 días",
    "Último día con datos",
    "Elegir fechas…",
]


def filtro_periodo(key: str, fechas: pd.Series, contenedor, contenedor_rango=None, defecto: str = "Todo el período"):
    """Devuelve (desde, hasta, etiqueta). Los atajos se calculan desde el último día con datos."""
    validas = pd.to_datetime(fechas, errors="coerce").dropna()
    if validas.empty:
        return None, None, "Sin fechas"
    f_min, f_max = validas.min().date(), validas.max().date()
    opcion = contenedor.selectbox(
        "Período", PERIODOS, index=PERIODOS.index(defecto), key=f"{key}_per", persist_state=PERSISTIR,
        help=f"Los atajos se cuentan desde el último día con datos: {f_max.strftime('%d-%m-%Y')}.",
    )
    if opcion == "Este año":
        desde, hasta = date(f_max.year, 1, 1), f_max
    elif opcion == "Este mes":
        desde, hasta = date(f_max.year, f_max.month, 1), f_max
    elif opcion == "Últimos 30 días":
        desde, hasta = f_max - timedelta(days=29), f_max
    elif opcion == "Últimos 7 días":
        desde, hasta = f_max - timedelta(days=6), f_max
    elif opcion == "Último día con datos":
        desde, hasta = f_max, f_max
    elif opcion == "Elegir fechas…":
        destino = contenedor_rango or contenedor
        rango = destino.date_input(
            "Desde – hasta", value=(f_min, f_max), min_value=f_min, max_value=f_max,
            key=f"{key}_rango", format="DD/MM/YYYY", persist_state=PERSISTIR,
        )
        if isinstance(rango, (tuple, list)) and len(rango) == 2:
            desde, hasta = rango
        else:
            desde, hasta = f_min, f_max
    else:
        desde, hasta = f_min, f_max
    desde, hasta = max(desde, f_min), min(hasta, f_max)
    etiqueta = desde.strftime("%d-%m-%Y") if desde == hasta else f"{desde.strftime('%d-%m-%Y')} al {hasta.strftime('%d-%m-%Y')}"
    return desde, hasta, etiqueta


def en_periodo(df: pd.DataFrame, col: str, desde, hasta) -> pd.DataFrame:
    if desde is None:
        return df
    f = df[col].dt.normalize()
    return df[(f >= pd.Timestamp(desde)) & (f <= pd.Timestamp(hasta))]


# ---------------------------------------------------------------- otros
def fila_metricas(items: list[tuple]) -> None:
    """items: (etiqueta, valor, delta|None, ayuda|None)"""
    cols = st.columns(len(items))
    for c, (etq, val, delta, ayuda) in zip(cols, items):
        c.metric(etq, val, delta, delta_color="off", help=ayuda, border=True)


def botones_descarga(df: pd.DataFrame, nombre: str, key: str, excel_max: int = 60_000) -> None:
    """Los archivos se generan solo al hacer clic (no en cada recarga de la página)."""
    with st.container(horizontal=True, gap="small"):
        if len(df) <= excel_max:
            st.download_button(
                "Descargar Excel", data=lambda: a_excel_bytes(df), file_name=f"{nombre}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                on_click="ignore", icon=":material/download:", key=f"{key}_xlsx",
            )
        st.download_button(
            "Descargar CSV", data=lambda: df.to_csv(index=False).encode("utf-8-sig"), file_name=f"{nombre}.csv",
            mime="text/csv", on_click="ignore", icon=":material/table_view:", key=f"{key}_csv",
        )


def para_mostrar(df: pd.DataFrame, columnas: dict) -> pd.DataFrame:
    """Selecciona y renombra columnas internas a nombres claros para la persona usuaria."""
    cols = [c for c in columnas if c in df.columns]
    return df[cols].rename(columns=columnas)
