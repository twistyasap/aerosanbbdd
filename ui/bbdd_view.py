import pandas as pd
import plotly.express as px
import streamlit as st

from config import OBS_GENERICOS
from ui.components import (
    PERSISTIR,
    botones_descarga,
    en_periodo,
    fig_calor,
    fig_columnas,
    fig_por_hora,
    fig_ranking,
    fila_metricas,
    filtrar_texto,
    filtro_periodo,
    limpiar_claves,
    mapa_colores,
    opciones_de,
    para_mostrar,
    tarjeta_grafico,
)
from utils import fmt_clp

CLAVES_FILTROS = ["bb_per", "bb_rango", "bb_tipo", "bb_prov", "bb_area", "bb_q", "bb_coord", "bb_tc", "bb_modc", "bb_tipol"]
BUSCAR_EN = ["rut", "nombre", "movil", "proveedor", "comuna_std", "area", "solicitante_obs", "coordinador", "mod_coordinador", "direccion"]

COLUMNAS_DETALLE = {
    "fecha": "Fecha", "hora": "Hora", "tipo": "Recogida / Zarpe", "movil": "Móvil", "proveedor": "Proveedor",
    "rut": "RUT", "nombre": "Nombre", "comuna_std": "Comuna", "area": "Área", "tipo_cambio": "Tipo de cambio",
    "solicitante_obs": "Solicitante (observaciones)", "coordinador": "Coordinador",
    "mod_coordinador": "Gestionado por", "tipologia": "Tipología",
}

SIN_GENERICOS = ("Ocultar genéricos (sin solicitante, colaborador, proveedor)",
                 lambda d: d[~d["solicitante_obs"].isin(OBS_GENERICOS)], True)


def _barra_filtros(df: pd.DataFrame):
    with st.container(key="barra_filtros_bbdd"):
        c_per, c_tipo, c_prov, c_area, c_busq, c_mas = st.columns(
            [1.5, 1.5, 1.7, 1.7, 2.6, 1.3], vertical_alignment="bottom"
        )
        desde, hasta, etiqueta = filtro_periodo("bb", df["fecha"], c_per, defecto="Este año")
        sel_tipo = c_tipo.multiselect("Recogida / Zarpe", opciones_de(df["tipo"]), key="bb_tipo",
                                      placeholder="Ambos", persist_state=PERSISTIR)
        sel_prov = c_prov.multiselect("Proveedor", opciones_de(df["proveedor"]), key="bb_prov",
                                      placeholder="Todos", persist_state=PERSISTIR)
        sel_area = c_area.multiselect("Área", opciones_de(df["area"]), key="bb_area",
                                      placeholder="Todas", persist_state=PERSISTIR)
        busq = c_busq.text_input("Buscar", key="bb_q", placeholder="Persona, RUT, móvil, comuna, solicitante…",
                                 icon=":material/search:", type="search", persist_state=PERSISTIR,
                                 help="Filtra toda la página. Varias palabras separadas por coma = cualquiera de ellas.")

        n_mas = sum(bool(st.session_state.get(k)) for k in ("bb_coord", "bb_tc", "bb_modc", "bb_tipol"))
        with c_mas.popover(f"Más filtros ({n_mas})" if n_mas else "Más filtros", icon=":material/tune:",
                           width="stretch", type="primary" if n_mas else "secondary"):
            coords = [o for o in opciones_de(df["coordinador"]) if o not in ("Sin coordinador",)]
            sel_coord = st.multiselect("Coordinador", coords, key="bb_coord", placeholder="Todos", persist_state=PERSISTIR)
            sel_tc = st.multiselect("Tipo de cambio", opciones_de(df["tipo_cambio"]), key="bb_tc",
                                    placeholder="Todos", persist_state=PERSISTIR)
            sel_modc = st.multiselect("Gestionado por (Mod_Coordinador)", opciones_de(df["mod_coordinador"]),
                                      key="bb_modc", placeholder="Todos", persist_state=PERSISTIR)
            sel_tipol = st.multiselect("Tipología", opciones_de(df["tipologia"]), key="bb_tipol",
                                       placeholder="Todas", persist_state=PERSISTIR)
            st.button("Limpiar todos los filtros", icon=":material/filter_alt_off:", width="stretch",
                      on_click=limpiar_claves, args=(CLAVES_FILTROS,), key="bb_limpiar")

    d = en_periodo(df, "fecha", desde, hasta)
    for col, sel in [("tipo", sel_tipo), ("proveedor", sel_prov), ("area", sel_area), ("coordinador", sel_coord),
                     ("tipo_cambio", sel_tc), ("mod_coordinador", sel_modc), ("tipologia", sel_tipol)]:
        if sel:
            d = d[d[col].isin(sel)]
    if busq:
        d = filtrar_texto(d, BUSCAR_EN, busq)
    return d, etiqueta


def _resumen_moviles(df_act: pd.DataFrame) -> pd.DataFrame:
    return df_act.groupby("id_viaje", as_index=False).agg(
        fecha=("fecha", "first"), hora=("hora", "first"), hora_h=("hora_h", "first"),
        tipo=("tipo", "first"), proveedor=("proveedor", "first"), movil=("movil", "first"),
        pasajeros=("rut", "size"), valor_ref_max=("valor_ref", "max"), coordinador=("coordinador", "first"),
        area=("area", "first"),
    )


def render_bbdd_view(df_bbdd_all: pd.DataFrame):
    st.title("Móviles y cambios")
    if df_bbdd_all.empty:
        st.info("Todavía no hay datos. Usa el botón **Cargar Excel** de arriba para elegir **BBDD 2024.xlsx**.",
                icon=":material/upload_file:")
        st.stop()

    df, etiqueta = _barra_filtros(df_bbdd_all)
    st.caption(f"Período: **{etiqueta}** · {len(df):,} registros con los filtros actuales".replace(",", "."))
    if df.empty:
        st.warning("No hay registros con estos filtros. Prueba ampliando el período o usa **Más filtros → Limpiar**.")
        st.stop()

    df_act = df[~df["es_anulado"]]
    df_ch = df[df["es_cambio"]]
    n_moviles = int(df_act["id_viaje"].nunique())
    pax_por_movil = df_act.groupby("id_viaje").size()
    fila_metricas([
        ("Pasajeros registrados", f"{len(df):,}".replace(",", "."), None, "Cada fila de la BBDD es un pasajero en un viaje."),
        ("Móviles activos", f"{n_moviles:,}".replace(",", "."), None, "Viajes distintos (fecha + hora + tipo + proveedor + móvil), sin anulados."),
        ("Pasajeros por móvil", f"{(len(df_act) / n_moviles if n_moviles else 0):.2f}".replace(".", ","), None, "Ocupación promedio de los móviles activos."),
        ("Cambios / incidencias", f"{len(df_ch):,}".replace(",", "."), f"{len(df_ch) / max(len(df), 1) * 100:.1f}% del total".replace(".", ","), "Registros cuya columna de tipo de cambio no es NORMAL."),
        ("Móviles con más de 5 pax", f"{int((pax_por_movil > 5).sum()):,}".replace(",", "."), None, "Móviles activos que llevan 6 o más pasajeros."),
    ])

    t_cambios, t_moviles, t_tend, t_det = st.tabs(
        ["Quién pide más cambios", "Móviles y ocupación", "Tendencias", "Buscar registros"],
        key="bb_tabs", on_change="rerun",
    )
    cm_tc = mapa_colores(df_ch["tipo_cambio"])
    cm_tipo = mapa_colores(df["tipo"])

    if t_cambios.open:
        with t_cambios:
            _tab_cambios(df, df_ch, cm_tc)
    if t_moviles.open:
        with t_moviles:
            _tab_moviles(df_act, cm_tipo)
    if t_tend.open:
        with t_tend:
            _tab_tendencias(df, df_act)
    if t_det.open:
        with t_det:
            _tab_detalle(df, df_ch)


def _tab_cambios(df, df_ch, cm_tc):
    if df_ch.empty:
        st.info("No hay cambios ni incidencias con los filtros actuales.")
        return
    a, b = st.columns(2)
    with a:
        tarjeta_grafico(
            "bb_solic", "¿Quién solicita más cambios?", df_ch,
            lambda d, n: fig_ranking(d, "solicitante_obs", n, "Cambios", color="tipo_cambio", colores=cm_tc,
                                     etiqueta="Solicitante", etiqueta_color="Tipo de cambio"),
            ayuda="Según la columna de observaciones de la BBDD.",
            buscar_en=["solicitante_obs"], buscar_placeholder="Buscar solicitante…",
            filtros={"Tipo de cambio": "tipo_cambio", "Proveedor": "proveedor", "Recogida / Zarpe": "tipo"},
            top=15, casillas=[SIN_GENERICOS],
        )
    with b:
        tarjeta_grafico(
            "bb_tipos", "Cambios por tipo", df_ch,
            lambda d, n: fig_ranking(d, "tipo_cambio", n, "Cambios", etiqueta="Tipo de cambio"),
            buscar_en=["solicitante_obs", "nombre", "rut"], buscar_placeholder="Ver solo de un solicitante o persona…",
            filtros={"Proveedor": "proveedor", "Recogida / Zarpe": "tipo", "Área": "area"}, top=15,
        )

    tarjeta_grafico(
        "bb_hora", "¿A qué hora del viaje hubo más cambios?", df_ch,
        lambda d, n: fig_por_hora(d, "hora_h", "Cambios", color="tipo_cambio", colores=cm_tc,
                                  etiqueta_x="Hora del viaje", etiqueta_color="Tipo de cambio"),
        ayuda="Es la hora del móvil, no la hora en que se pidió el cambio (esa está en la sección Correos).",
        buscar_en=["solicitante_obs"], buscar_placeholder="Ver solo de un solicitante…",
        filtros={"Tipo de cambio": "tipo_cambio", "Proveedor": "proveedor", "Recogida / Zarpe": "tipo"},
    )

    a, b = st.columns(2)
    with a:
        tarjeta_grafico(
            "bb_modc", "¿Quién gestionó los cambios?", df_ch[df_ch["mod_coordinador"].astype(str).str.strip() != ""],
            lambda d, n: fig_columnas(d, "mod_coordinador", "Cambios", color="tipo_cambio", colores=cm_tc,
                                      etiqueta="Gestionado por", etiqueta_color="Tipo de cambio"),
            ayuda="Columna Mod_Coordinador de la BBDD.",
            filtros={"Tipo de cambio": "tipo_cambio", "Proveedor": "proveedor"},
        )
    with b:
        def _tasa_area(d, _n):
            s = d.groupby("area").agg(Registros=("rut", "size"), Cambios=("es_cambio", "sum"))
            s["% de cambio"] = (s["Cambios"] / s["Registros"] * 100).round(1)
            s = s.sort_values("% de cambio").reset_index().rename(columns={"area": "Área"})
            if s.empty:
                return None
            fig = px.bar(s, x="% de cambio", y="Área", orientation="h", text="% de cambio",
                         hover_data=["Registros", "Cambios"])
            fig.update_traces(textposition="outside")
            fig.update_layout(yaxis_title=None, height=max(300, 30 * len(s) + 90))
            return fig, s

        tarjeta_grafico(
            "bb_tasa", "Tasa de cambio por área (%)", df, _tasa_area,
            ayuda="De cada 100 pasajeros del área, cuántos tuvieron un cambio.",
            buscar_en=["area"], buscar_placeholder="Buscar área…",
            filtros={"Proveedor": "proveedor", "Recogida / Zarpe": "tipo"},
            casillas=[("Solo áreas con 20 o más registros",
                       lambda d: d[d["area"].map(d["area"].value_counts()) >= 20], True)],
        )

    tarjeta_grafico(
        "bb_calor", "Mapa de calor: solicitante × tipo de cambio", df_ch,
        lambda d, n: fig_calor(d, "solicitante_obs", "tipo_cambio", n, "Solicitante", "Tipo de cambio"),
        buscar_en=["solicitante_obs"], buscar_placeholder="Buscar solicitante…",
        filtros={"Tipo de cambio": "tipo_cambio", "Proveedor": "proveedor"}, top=15, casillas=[SIN_GENERICOS],
    )


def _tab_moviles(df_act, cm_tipo):
    if df_act.empty:
        st.info("No hay móviles activos (sin anular) con los filtros actuales.")
        return
    mov = _resumen_moviles(df_act)
    filtros_mov = {"Proveedor": "proveedor", "Recogida / Zarpe": "tipo", "Área": "area"}

    a, b = st.columns(2)
    with a:
        tarjeta_grafico(
            "bb_dist", "¿Cuántos pasajeros lleva cada móvil?", mov,
            lambda d, n: fig_columnas(d, "pasajeros", "Móviles", etiqueta="Pasajeros en el móvil",
                                      orden=sorted(d["pasajeros"].unique().tolist())),
            filtros=filtros_mov,
        )
    with b:
        def _ocup_prov(d, _n):
            s = d.groupby("proveedor", as_index=False).agg(Móviles=("id_viaje", "count"), Promedio=("pasajeros", "mean"))
            s["Promedio"] = s["Promedio"].round(2)
            s = s.sort_values("Promedio").rename(columns={"proveedor": "Proveedor"})
            fig = px.bar(s, x="Promedio", y="Proveedor", orientation="h", text="Promedio", hover_data=["Móviles"],
                         labels={"Promedio": "Pasajeros promedio por móvil"})
            fig.update_traces(textposition="outside")
            fig.update_layout(yaxis_title=None, height=max(280, 40 * len(s) + 90))
            return fig, s

        tarjeta_grafico("bb_ocup", "Ocupación promedio por proveedor", mov, _ocup_prov,
                        filtros={"Recogida / Zarpe": "tipo", "Área": "area"})

    a, b = st.columns(2)
    with a:
        tarjeta_grafico(
            "bb_movh", "Móviles activos por hora", mov,
            lambda d, n: fig_por_hora(d, "hora_h", "Móviles", color="tipo", colores=cm_tipo,
                                      etiqueta_x="Hora del viaje", etiqueta_color="Servicio"),
            ayuda="Cada auto cuenta una vez aunque lleve varios pasajeros.",
            filtros={"Proveedor": "proveedor", "Área": "area"},
        )
    with b:
        def _ocup_hora(d, _n):
            s = d.dropna(subset=["hora_h"]).groupby(["hora_h", "tipo"], as_index=False)["pasajeros"].mean()
            if s.empty:
                return None
            s["pasajeros"] = s["pasajeros"].round(2)
            fig = px.line(s, x="hora_h", y="pasajeros", color="tipo", markers=True, color_discrete_map=cm_tipo,
                          labels={"hora_h": "Hora del viaje", "pasajeros": "Pasajeros promedio", "tipo": "Servicio"})
            fig.update_xaxes(dtick=1, range=[-0.5, 23.5])
            fig.update_layout(height=340)
            return fig, s.rename(columns={"hora_h": "Hora", "tipo": "Servicio", "pasajeros": "Pasajeros promedio"})

        tarjeta_grafico("bb_ocuph", "Ocupación promedio por hora", mov, _ocup_hora,
                        filtros={"Proveedor": "proveedor", "Área": "area"})

    with st.container(border=True):
        st.markdown("**Explorador de móviles** · busca un móvil, una comuna o un pasajero")
        c1, c2 = st.columns([1, 2])
        filtro_pax = c1.multiselect("Pasajeros en el móvil", sorted(mov["pasajeros"].unique().tolist()),
                                    key="bb_pax", placeholder="Cualquier cantidad", persist_state=PERSISTIR)
        q = c2.text_input("Buscar", key="bb_movq", placeholder="Móvil, comuna, nombre de pasajero…",
                          icon=":material/search:", type="search", persist_state=PERSISTIR)
        mov_ver = mov[mov["pasajeros"].isin(filtro_pax)] if filtro_pax else mov
        mov_ver = mov_ver.sort_values(["fecha", "hora", "proveedor", "movil"], ascending=[False, True, True, True])
        ids = mov_ver["id_viaje"]
        sub = df_act[df_act["id_viaje"].isin(ids if q else ids.head(500))]
        extra = sub.groupby("id_viaje", as_index=False).agg(
            comunas=("comuna_std", lambda s: ", ".join(dict.fromkeys(s.tolist()))),
            nombres=("nombre", lambda s: ", ".join(s.tolist())),
        )
        tabla = mov_ver.merge(extra, on="id_viaje", how="inner")
        if q:
            tabla = filtrar_texto(tabla, ["movil", "comunas", "nombres", "proveedor"], q)
        st.caption(f"{len(tabla):,} móviles".replace(",", ".") + ("" if q else " (se muestran los 500 más recientes; usa el buscador para ver más)"))
        cols = {"fecha": "Fecha", "hora": "Hora", "tipo": "Servicio", "proveedor": "Proveedor", "movil": "Móvil",
                "pasajeros": "Pasajeros", "comunas": "Comunas", "area": "Área", "valor_ref_max": "Tarifa ref.",
                "coordinador": "Coordinador", "nombres": "Pasajeros (nombres)"}
        st.dataframe(para_mostrar(tabla, cols), width="stretch", hide_index=True,
                     column_config={"Fecha": st.column_config.DateColumn(format="DD/MM/YYYY")})
        botones_descarga(para_mostrar(mov_ver, cols), "moviles_resumen", "bb_dl_mov")


def _tab_tendencias(df, df_act):
    a, b = st.columns(2)
    filtros_t = {"Proveedor": "proveedor", "Área": "area", "Recogida / Zarpe": "tipo"}
    with a:
        def _mensual(d, _n):
            g = d.groupby(["mes", "es_cambio"]).size().reset_index(name="Registros")
            g["Estado"] = g["es_cambio"].map({False: "Normal", True: "Cambio / incidencia"})
            fig = px.bar(g, x="mes", y="Registros", color="Estado", labels={"mes": "Mes"},
                         category_orders={"Estado": ["Normal", "Cambio / incidencia"]})
            fig.update_xaxes(type="category")
            fig.update_layout(height=340)
            return fig, g.pivot_table(index="mes", columns="Estado", values="Registros", fill_value=0).reset_index()

        tarjeta_grafico("bb_mes", "Registros por mes (normales y con cambio)", df, _mensual, filtros=filtros_t)
    with b:
        def _pct_mes(d, _n):
            g = d.groupby("mes", as_index=False).agg(Total=("rut", "size"), Cambios=("es_cambio", "sum"))
            g["% de cambios"] = (g["Cambios"] / g["Total"] * 100).round(1)
            fig = px.line(g, x="mes", y="% de cambios", markers=True, text="% de cambios", labels={"mes": "Mes"})
            fig.update_traces(textposition="top center")
            fig.update_xaxes(type="category")
            fig.update_layout(height=340)
            return fig, g.rename(columns={"mes": "Mes"})

        tarjeta_grafico("bb_pctmes", "% de cambios por mes", df, _pct_mes, filtros=filtros_t)

    a, b = st.columns(2)
    with a:
        def _prov(d, _n):
            mp = d.groupby("id_viaje", as_index=False).agg(proveedor=("proveedor", "first"), valor=("valor_ref", "max"))
            r = mp.groupby("proveedor", as_index=False).agg(
                Móviles=("id_viaje", "count"), Con_tarifa=("valor", lambda s: int(s.notna().sum())), Costo=("valor", "sum"),
            ).sort_values("Móviles", ascending=False)
            r["Costo referencial"] = [fmt_clp(c) if n else "Sin tarifa" for c, n in zip(r["Costo"], r["Con_tarifa"])]
            fig = px.bar(r, x="proveedor", y="Móviles", text="Móviles", labels={"proveedor": "Proveedor"},
                         hover_data={"Costo referencial": True})
            fig.update_traces(textposition="outside")
            fig.update_layout(height=340, xaxis_title=None)
            return fig, r[["proveedor", "Móviles", "Con_tarifa", "Costo referencial"]].rename(
                columns={"proveedor": "Proveedor", "Con_tarifa": "Móviles con tarifa"})

        tarjeta_grafico("bb_prov", "Móviles activos y costo referencial por proveedor", df_act, _prov,
                        ayuda="Activa «Ver los datos en tabla» en Filtros para ver el costo.",
                        filtros={"Área": "area", "Recogida / Zarpe": "tipo"})
    with b:
        tarjeta_grafico(
            "bb_com", "Comunas con más pasajeros", df,
            lambda d, n: fig_ranking(d, "comuna_std", n, "Pasajeros", etiqueta="Comuna"),
            buscar_en=["comuna_std"], buscar_placeholder="Buscar comuna…", filtros=filtros_t, top=15,
        )


def _tab_detalle(df, df_ch):
    duplicados = int(df.duplicated(subset=["movil", "rut", "fecha", "hora", "tipo", "proveedor"]).sum())
    pct_obs = (df_ch["observaciones"] != "").mean() * 100 if not df_ch.empty else 0.0
    fila_metricas([
        ("Filas duplicadas", f"{duplicados:,}".replace(",", "."), None, "Mismo móvil, RUT, fecha, hora, tipo y proveedor."),
        ("Cambios con solicitante", f"{pct_obs:.1f}%".replace(".", ","), None, "Cambios que indican quién los pidió en observaciones."),
        ("Filas con tarifa", f"{df['valor_ref'].notna().mean() * 100:.1f}%".replace(".", ","), None, "Filas con tarifa referencial en la hoja Valor."),
        ("Filas con tipología", f"{(df['tipologia'] != 'Sin Tipología').mean() * 100:.1f}%".replace(".", ","), None, None),
    ])

    c1, c2 = st.columns([1, 3], vertical_alignment="bottom")
    solo_ch = c1.toggle("Solo cambios / incidencias", key="bb_det_solo", persist_state=PERSISTIR)
    q = c2.text_input("Buscar en la tabla", key="bb_det_q", placeholder="RUT, nombre, móvil, comuna, solicitante…",
                      icon=":material/search:", type="search", persist_state=PERSISTIR)
    det = df_ch if solo_ch else df
    if q:
        det = filtrar_texto(det, BUSCAR_EN, q)
    det = para_mostrar(det.sort_values(["fecha", "hora"], ascending=[False, True]), COLUMNAS_DETALLE)
    st.caption(f"{len(det):,} registros".replace(",", ".") + (" · se muestran los primeros 2.000" if len(det) > 2000 else ""))
    st.dataframe(det.head(2000), width="stretch", hide_index=True,
                 column_config={"Fecha": st.column_config.DateColumn(format="DD/MM/YYYY")})
    botones_descarga(det, "bbdd_filtrada", "bb_dl_det")
