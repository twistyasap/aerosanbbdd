"""Sección «Mapa de comunas»: mapa fijo de Santiago; al hacer clic en una comuna se ven sus direcciones."""
import re

import pandas as pd
import streamlit as st

from data.comunas_geo import comuna_en_mapa
from data.tarifas import valores_por_comuna
from ui.components import (
    PERSISTIR,
    botones_descarga,
    en_periodo,
    fig_por_hora,
    fig_ranking,
    filtrar_texto,
    filtro_periodo,
    limpiar_claves,
    opciones_de,
    tarjeta_grafico,
)
from ui.mapa_svg import COMUNAS_DIBUJADAS, clic_de, mapa_comunas
from ui.theme import CHART_COLORS
from utils import mapear_unicos, norm

CLAVES_FILTROS = ["mp_per", "mp_rango", "mp_tipo", "mp_prov", "mp_area"]
CLAVE_MAPA = "mp_mapa_svg"

METRICAS = {
    "Pasajeros": "Pasajeros trasladados (sin anulados) que viven en cada comuna.",
    "Personas": "Personas distintas (RUT) con viajes en la comuna.",
    "Móviles": "Móviles distintos que pasan por la comuna (sin anulados).",
    "Cambios": "Registros con un tipo de cambio distinto de NORMAL.",
}
# Un solo tono, de claro a oscuro. Los cortes se aprietan abajo para que las comunas con pocos
# servicios no se confundan con las que no tienen datos.
ESCALA = [(0.0, "#d4e6fa"), (0.08, "#a9cff5"), (0.2, "#6fa9ec"), (0.45, "#2f7fd6"), (0.75, "#1a5bb0"), (1.0, "#0e3d7e")]


# ------------------------------------------------------------------ utilidades
def _num(v) -> str:
    return f"{v:,.0f}".replace(",", ".") if pd.notna(v) else "—"


def _hex(c: str) -> tuple[int, int, int]:
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def _color(t: float) -> str:
    t = min(max(t, 0.0), 1.0)
    for (t0, c0), (t1, c1) in zip(ESCALA, ESCALA[1:]):
        if t <= t1:
            f = (t - t0) / (t1 - t0) if t1 > t0 else 0
            a, b = _hex(c0), _hex(c1)
            return "#" + "".join(f"{round(x + (y - x) * f):02x}" for x, y in zip(a, b))
    return ESCALA[-1][1]


def _es_oscuro(color: str) -> bool:
    r, g, b = (x / 255 for x in _hex(color))
    lum = [(v / 12.92) if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in (r, g, b)]
    return 0.2126 * lum[0] + 0.7152 * lum[1] + 0.0722 * lum[2] < 0.25


def _gradiente() -> str:
    return "linear-gradient(90deg, " + ", ".join(f"{c} {t * 100:.0f}%" for t, c in ESCALA) + ")"


def _clave_direccion(s: str) -> str:
    """Misma dirección escrita distinto ('Av. Pajaritos #123' / 'av pajaritos 123') -> misma clave."""
    n = norm(s)
    n = re.sub(r"\b(n[°ºo]|nro|numero|num)\b\.?", " ", n)
    n = re.sub(r"[^a-z0-9 ]", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def _moda(s: pd.Series):
    vc = s[s.astype(str) != ""].value_counts()
    return vc.index[0] if len(vc) else ""


# ------------------------------------------------------------------ cálculos
def resumen_por_comuna(d: pd.DataFrame) -> pd.DataFrame:
    """Una fila por comuna del mapa (d incluye anulados)."""
    d = d.assign(comuna_mapa=comuna_en_mapa(d["comuna_std"]))
    d = d[d["comuna_mapa"] != ""]
    if d.empty:
        return pd.DataFrame()
    act = d[~d["es_anulado"]]
    g = pd.DataFrame(index=pd.Index(sorted(d["comuna_mapa"].unique()), name="Comuna"))
    g["Pasajeros"] = act.groupby("comuna_mapa").size()
    g["Personas"] = act[act["rut"] != ""].groupby("comuna_mapa")["rut"].nunique()
    g["Móviles"] = act.groupby("comuna_mapa")["id_viaje"].nunique()
    g["Cambios"] = d.groupby("comuna_mapa")["es_cambio"].sum()
    con_dir = act[act["direccion"] != ""]
    claves = mapear_unicos(con_dir["direccion"], _clave_direccion)
    g["Direcciones"] = claves.groupby(con_dir["comuna_mapa"]).nunique()
    return g.fillna(0).astype(int)


def tabla_direcciones(d: pd.DataFrame) -> pd.DataFrame:
    """Direcciones de una comuna ordenadas de la más usada a la menos usada (d sin anulados)."""
    d = d[d["direccion"] != ""]
    if d.empty:
        return pd.DataFrame()
    d = d.assign(_k=mapear_unicos(d["direccion"], _clave_direccion))
    g = d.groupby("_k")

    def _quienes(s: pd.Series) -> str:
        vc = s[s != ""].value_counts()
        txt = ", ".join(f"{n} ({c})" for n, c in vc.head(3).items())
        return txt + (f" y {len(vc) - 3} más" if len(vc) > 3 else "")

    t = pd.DataFrame({
        "Dirección": g["direccion"].agg(_moda),
        "Viajes": g.size(),
        "Personas": g["rut"].agg(lambda s: s[s != ""].nunique()),
        "Quiénes": g["nombre"].agg(_quienes),
        "Recogidas": g["tipo"].agg(lambda s: int((s == "Recogida").sum())),
        "Zarpes": g["tipo"].agg(lambda s: int((s == "Zarpe").sum())),
        "Hora más usada": g["hora"].agg(_moda),
        "Proveedor": g["proveedor"].agg(_moda),
        "Último viaje": g["fecha"].max().dt.date,
        "Zona": g["comuna_std"].agg(_moda),
        "_buscar": g["nombre"].agg(lambda s: " ".join(sorted(set(s)))) + " "
                   + g["rut"].agg(lambda s: " ".join(sorted(set(s)))),
    })
    return t.sort_values(["Viajes", "Personas"], ascending=False).reset_index(drop=True)


def _datos_mapa(g: pd.DataFrame, metrica: str, valores: dict) -> tuple[dict, dict]:
    vmax = float(g[metrica].max()) if not g.empty else 0
    comunas = {}
    for com, r in g.iterrows():
        if r["Pasajeros"] == 0 and r["Cambios"] == 0:
            continue
        color = _color(r[metrica] / vmax if vmax else 0)
        lineas = [
            ["Pasajeros", _num(r["Pasajeros"])],
            ["Personas", _num(r["Personas"])],
            ["Direcciones", _num(r["Direcciones"])],
            ["Móviles", _num(r["Móviles"])],
            ["Cambios", _num(r["Cambios"])],
        ]
        for i, linea in enumerate(valores.get(com, [])):
            lineas.append(["Valor del servicio" if i == 0 else "", linea])
        comunas[com] = {"color": color, "oscuro": _es_oscuro(color), "lineas": lineas}
    leyenda = {"titulo": metrica, "min": "0", "max": _num(vmax), "gradiente": _gradiente()}
    return comunas, leyenda


# ------------------------------------------------------------------ página
def _barra_filtros(df: pd.DataFrame):
    with st.container(key="barra_filtros_mapa"):
        c_per, c_tipo, c_prov, c_area, c_limp = st.columns([1.5, 1.5, 1.7, 1.7, 1.1], vertical_alignment="bottom")
        desde, hasta, etiqueta = filtro_periodo("mp", df["fecha"], c_per, defecto="Este año")
        sel_tipo = c_tipo.multiselect("Recogida / Zarpe", opciones_de(df["tipo"]), key="mp_tipo",
                                      placeholder="Ambos", persist_state=PERSISTIR)
        sel_prov = c_prov.multiselect("Proveedor", opciones_de(df["proveedor"]), key="mp_prov",
                                      placeholder="Todos", persist_state=PERSISTIR)
        sel_area = c_area.multiselect("Área", opciones_de(df["area"]), key="mp_area",
                                      placeholder="Todas", persist_state=PERSISTIR)
        c_limp.button("Limpiar", icon=":material/filter_alt_off:", width="stretch",
                      on_click=limpiar_claves, args=(CLAVES_FILTROS,), key="mp_limpiar")
    d = en_periodo(df, "fecha", desde, hasta)
    for col, sel in (("tipo", sel_tipo), ("proveedor", sel_prov), ("area", sel_area)):
        if sel:
            d = d[d[col].isin(sel)]
    return d, etiqueta


def _al_clic_mapa():
    comuna = clic_de(CLAVE_MAPA)
    if comuna:
        st.session_state["mp_comuna"] = comuna


def render_map_view(datos):
    st.title("Mapa de comunas")
    df_all = datos.bbdd
    if df_all.empty:
        st.info("Todavía no hay datos. Usa el botón **Cargar Excel** de arriba para elegir **BBDD 2024.xlsx**.",
                icon=":material/upload_file:")
        st.stop()

    df, etiqueta = _barra_filtros(df_all)
    st.caption(f"Período: **{etiqueta}** · {_num(len(df))} registros con los filtros actuales")
    if df.empty:
        st.warning("No hay registros con estos filtros. Prueba ampliando el período o pulsa **Limpiar**.")
        return

    g = resumen_por_comuna(df)
    orden = g.sort_values("Pasajeros", ascending=False).index.tolist() if not g.empty else []
    if "mp_comuna" in st.session_state and st.session_state["mp_comuna"] not in orden:
        st.session_state["mp_comuna"] = None  # la comuna elegida ya no tiene datos con estos filtros
    seleccion = st.session_state.get("mp_comuna")
    valores = valores_por_comuna(datos.tarifas)

    c_mapa, c_panel = st.columns([1.5, 1], gap="large")
    with c_mapa:
        with st.container(border=True, key="card_mp_mapa"):
            metrica = st.segmented_control("Colorear según", list(METRICAS), default="Pasajeros", key="mp_metrica",
                                           persist_state=PERSISTIR, required=True,
                                           help="Más oscuro = más. Pasa el mouse sobre una comuna para ver sus números.")
            metrica = metrica or "Pasajeros"
            comunas, leyenda = _datos_mapa(g, metrica, valores)
            mapa_comunas(comunas, leyenda, seleccion, key=CLAVE_MAPA, on_clic=_al_clic_mapa)
        com_mapa = comuna_en_mapa(df["comuna_std"])
        fuera = ~com_mapa.isin(COMUNAS_DIBUJADAS)
        if fuera.any():
            otras = com_mapa[fuera].where(com_mapa[fuera] != "", df.loc[fuera, "comuna_std"]).value_counts()
            st.caption(f"{_num(int(fuera.sum()))} registros son de comunas que no salen dibujadas "
                       f"({', '.join(otras.index[:5])}). Puedes verlas eligiéndolas en la lista «Comuna».")

    with c_panel:
        extra = {} if "mp_comuna" in st.session_state else {"index": None}
        st.selectbox("Comuna", orden, key="mp_comuna", persist_state=PERSISTIR, **extra,
                     placeholder="Haz clic en el mapa o elige aquí…",
                     help="Ordenadas de la que tiene más pasajeros a la que tiene menos. Puedes escribir para buscar.")
        if not seleccion:
            _panel_general(g)
        else:
            _panel_comuna(df, g, seleccion, valores)

    if seleccion:
        _graficos_comuna(df, seleccion)


def _panel_general(g: pd.DataFrame):
    st.info("Haz clic en una comuna del mapa para ver la lista de direcciones donde más se busca y se deja a la gente.",
            icon=":material/touch_app:")
    if g.empty:
        return
    t = g.sort_values("Pasajeros", ascending=False).reset_index()[["Comuna", "Pasajeros", "Personas", "Direcciones"]]
    st.markdown('<p class="titulo-tarjeta">Comunas con más pasajeros</p>', unsafe_allow_html=True)
    st.dataframe(t, hide_index=True, width="stretch", height=520,
                 column_config={"Pasajeros": st.column_config.ProgressColumn(
                     "Pasajeros", format="localized", min_value=0, max_value=int(max(t["Pasajeros"].max(), 1)))})


def _panel_comuna(df, g, comuna, valores):
    r = g.loc[comuna]
    with st.container(horizontal=True, gap="small"):
        st.metric("Pasajeros", _num(r["Pasajeros"]), border=True)
        st.metric("Personas", _num(r["Personas"]), border=True)
        st.metric("Direcciones", _num(r["Direcciones"]), border=True)
    if valores.get(comuna):
        st.caption("**Valor del servicio:** " + " — ".join(valores[comuna]))

    d = df[(comuna_en_mapa(df["comuna_std"]) == comuna) & ~df["es_anulado"]]
    with st.container(border=True, key="card_mp_dirs"):
        st.markdown(f'<p class="titulo-tarjeta">Direcciones en {comuna}</p>'
                    '<p class="ayuda-tarjeta">De la más usada a la menos usada. «Viajes» cuenta recogidas y zarpes.</p>',
                    unsafe_allow_html=True)
        c_q, c_menu = st.columns([3, 1.3], vertical_alignment="center")
        texto = c_q.text_input("Buscar dirección", key="mp_dir_q", placeholder="Calle, persona o RUT…",
                               label_visibility="collapsed", icon=":material/search:", type="search",
                               live="300ms", persist_state=PERSISTIR)
        n_act = sum(bool(st.session_state.get(k)) for k in ("mp_dir_tipo", "mp_dir_area", "mp_dir_prov"))
        with c_menu.popover(f"Filtros ({n_act})" if n_act else "Filtros", icon=":material/tune:", width="stretch",
                            type="primary" if n_act else "secondary"):
            tipo = st.segmented_control("Recogida / Zarpe", ["Recogida", "Zarpe"], key="mp_dir_tipo",
                                        persist_state=PERSISTIR)
            areas = st.multiselect("Área", opciones_de(d["area"]), key="mp_dir_area", placeholder="Todas",
                                   persist_state=PERSISTIR)
            provs = st.multiselect("Proveedor", opciones_de(d["proveedor"]), key="mp_dir_prov", placeholder="Todos",
                                   persist_state=PERSISTIR)
            st.button("Quitar filtros", icon=":material/filter_alt_off:", width="stretch", key="mp_dir_reset",
                      on_click=limpiar_claves, args=(["mp_dir_q", "mp_dir_tipo", "mp_dir_area", "mp_dir_prov"],))
        if tipo:
            d = d[d["tipo"] == tipo]
        if areas:
            d = d[d["area"].isin(areas)]
        if provs:
            d = d[d["proveedor"].isin(provs)]

        t = tabla_direcciones(d)
        if not t.empty and texto:
            t = filtrar_texto(t, ["Dirección", "_buscar"], texto)
        if t.empty:
            st.info("No hay direcciones que coincidan con la búsqueda o los filtros.", icon=":material/search_off:")
        else:
            t = t.drop(columns="_buscar")
            if t["Zona"].nunique() <= 1:
                t = t.drop(columns="Zona")
            st.caption(f"{_num(len(t))} direcciones")
            st.dataframe(
                t, hide_index=True, width="stretch", height=430,
                column_config={
                    "Dirección": st.column_config.TextColumn(width="large"),
                    "Viajes": st.column_config.ProgressColumn("Viajes", format="localized", min_value=0,
                                                              max_value=int(max(t["Viajes"].max(), 1))),
                    "Quiénes": st.column_config.TextColumn(
                        width="large", help="Las 3 personas que más viajan desde esa dirección (con su número de viajes)."),
                    "Último viaje": st.column_config.DateColumn(format="DD/MM/YYYY"),
                },
            )
            botones_descarga(t, f"direcciones_{norm(comuna).replace(' ', '_')}", key="mp_dirs_dl")
    st.button("Ver todas las comunas", icon=":material/arrow_back:", key="mp_quitar",
              on_click=lambda: st.session_state.update(mp_comuna=None))


def _graficos_comuna(df, comuna):
    act = df[(comuna_en_mapa(df["comuna_std"]) == comuna) & ~df["es_anulado"]]
    if act.empty:
        return
    st.subheader(f"Más sobre {comuna}")
    a, b, c = st.columns(3)
    with a:
        tarjeta_grafico("mp_c_prov", "Proveedores que la atienden", act,
                        lambda x, n: fig_ranking(x, "proveedor", top=n, valor="Pasajeros", etiqueta="Proveedor"), top=10)
    with b:
        colores = {t: CHART_COLORS[i] for i, t in enumerate(opciones_de(df["tipo"]))}
        tarjeta_grafico("mp_c_hora", "¿A qué hora se viaja?", act,
                        lambda x, _n: fig_por_hora(x, "hora_h", valor="Pasajeros", color="tipo", colores=colores,
                                                   etiqueta_color="Recogida / Zarpe"),
                        filtros={"Proveedor": "proveedor"})
    with c:
        tarjeta_grafico("mp_c_area", "Áreas de los pasajeros", act,
                        lambda x, n: fig_ranking(x, "area", top=n, valor="Pasajeros", etiqueta="Área"), top=10,
                        filtros={"Proveedor": "proveedor"})
