import re

import pandas as pd
import plotly.express as px
import streamlit as st

from config import OBS_GENERICOS
from ui.components import (
    PERSISTIR,
    botones_descarga,
    en_periodo,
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
from utils import norm

CLAVES_FILTROS = ["ps_per", "ps_rango", "ps_tipo", "ps_prov", "ps_tc", "ps_exc_gen", "ps_inc_cargos"]


def _cat_cambio(tc: str) -> str:
    t = str(tc).upper()
    if "ANUL" in t:
        return "Anulado"
    if "AGREG" in t:
        return "Agregado"
    if "MODIF" in t or "CAMB" in t:
        return "Modificado"
    return "Otro"


def _construir_mapa_cargos(df_cargos: pd.DataFrame):
    """Mapea nombres de la hoja Cargos (BBDD 2024) para mostrar cargo, grupo y RUT."""
    mapa = {}
    sup_cargos = []
    if df_cargos is None or df_cargos.empty:
        return mapa, sup_cargos

    for r in df_cargos.itertuples(index=False):
        nom = str(getattr(r, "nombre_completo", "") or "").strip()
        if not nom:
            continue
        cargo = str(getattr(r, "cargo", "") or "").strip()
        info_base = {"grupo": str(getattr(r, "grupo", "") or "").strip(), "rut": str(getattr(r, "rut", "") or "").strip()}

        toks = [t for t in norm(nom).split() if len(t) >= 2]
        if len(toks) >= 3:
            corto = f"{toks[0]} {toks[-2]}"
        elif len(toks) == 2:
            corto = f"{toks[0]} {toks[1]}"
        else:
            corto = norm(nom)

        info = {
            "nombre_completo": nom.title(),
            "nombre_corto_upper": corto.upper() if len(toks) >= 2 else nom.upper(),
            "cargo": cargo,
            **info_base,
            "es_supervisor": bool(re.search(r"superv|jefe|coord|encarg|lider|planific", norm(cargo))),
        }
        mapa.setdefault(norm(nom), info)
        if corto:
            mapa.setdefault(corto, info)
        if len(toks) >= 2:
            mapa.setdefault(f"{toks[0]} {toks[1]}", info)
        if info["es_supervisor"]:
            sup_cargos.append(info)
    return mapa, sup_cargos


@st.cache_data(show_spinner=False, max_entries=3)
def _mapa_cargos_cacheado(firma: str, _df_cargos: pd.DataFrame):
    _ = firma
    return _construir_mapa_cargos(_df_cargos)


def _buscar_info_cargo(nombre_sup: str, mapa_cargos: dict):
    n = norm(nombre_sup)
    if n in mapa_cargos:
        return mapa_cargos[n]
    toks = [t for t in n.split() if len(t) >= 2]
    if len(toks) >= 2:
        for k in (f"{toks[0]} {toks[1]}", f"{toks[0]} {toks[-2] if len(toks) >= 3 else toks[1]}"):
            if k in mapa_cargos:
                return mapa_cargos[k]
    return None


def _hora_pico_txt(serie_horas: pd.Series) -> str:
    validas = serie_horas.dropna()
    if validas.empty:
        return "—"
    vc = validas.astype(int).value_counts()
    top_c = int(vc.max())
    horas = sorted(int(h) for h in vc[vc == top_c].index)
    txt = ", ".join(f"{h:02d}:00" for h in horas[:2])
    return f"{txt}{'...' if len(horas) > 2 else ''} ({top_c})"


def render_supervisor_view(df_bbdd_all: pd.DataFrame, df_cargos_all: pd.DataFrame):
    st.title("Perfil de supervisores")
    if df_bbdd_all.empty:
        st.info("Todavía no hay datos. Usa el botón **Cargar Excel** de arriba para elegir **BBDD 2024.xlsx**.",
                icon=":material/upload_file:")
        st.stop()

    df = df_bbdd_all
    df_ch_all = df[df["es_cambio"]]
    ruts = df_cargos_all["rut"].tolist() if "rut" in df_cargos_all.columns else []
    firma_cargos = f"{len(ruts)}|{ruts[:1]}|{ruts[-1:]}|{len(df)}"
    mapa_cargos, sup_cargos = _mapa_cargos_cacheado(firma_cargos, df_cargos_all)

    with st.container(key="barra_filtros_sup"):
        c_per, c_sup, c_mas = st.columns([1.6, 4, 1.4], vertical_alignment="bottom")
        desde, hasta, etiqueta = filtro_periodo("ps", df["fecha"], c_per, defecto="Este mes")

        n_mas = sum(bool(st.session_state.get(k)) for k in ("ps_tipo", "ps_prov", "ps_tc"))
        with c_mas.popover(f"Más filtros ({n_mas})" if n_mas else "Más filtros", icon=":material/tune:",
                           width="stretch", type="primary" if n_mas else "secondary"):
            excluir_gen = st.checkbox("Ocultar genéricos (sin solicitante, colaborador, proveedor)", value=True,
                                      key="ps_exc_gen", persist_state=PERSISTIR)
            incluir_cero = st.checkbox("Incluir supervisores de Cargos sin cambios", value=True,
                                       key="ps_inc_cargos", persist_state=PERSISTIR)
            sel_tipo = st.multiselect("Recogida / Zarpe", opciones_de(df_ch_all["tipo"]), key="ps_tipo",
                                      placeholder="Ambos", persist_state=PERSISTIR)
            sel_prov = st.multiselect("Proveedor", opciones_de(df_ch_all["proveedor"]), key="ps_prov",
                                      placeholder="Todos", persist_state=PERSISTIR)
            sel_tc = st.multiselect("Tipo de cambio", opciones_de(df_ch_all["tipo_cambio"]), key="ps_tc",
                                    placeholder="Todos", persist_state=PERSISTIR)
            st.button("Limpiar todos los filtros", icon=":material/filter_alt_off:", width="stretch",
                      on_click=limpiar_claves, args=(CLAVES_FILTROS,), key="ps_limpiar")

        if excluir_gen:
            df_ch_all = df_ch_all[~df_ch_all["solicitante_obs"].isin(OBS_GENERICOS)]
        df_ch_per = en_periodo(df_ch_all, "fecha", desde, hasta)
        for col, sel in (("tipo", sel_tipo), ("proveedor", sel_prov), ("tipo_cambio", sel_tc)):
            if sel:
                df_ch_per = df_ch_per[df_ch_per[col].isin(sel)]

        conteo_per = df_ch_per["solicitante_obs"].value_counts().to_dict()
        conteo_hist = df_ch_all["solicitante_obs"].value_counts().to_dict()
        supervisores = {s for s in set(conteo_hist) | set(conteo_per) if str(s).strip()}
        if incluir_cero:
            existentes = {norm(s) for s in supervisores}
            for info_c in sup_cargos:
                n_corto, n_full = norm(info_c["nombre_corto_upper"]), norm(info_c["nombre_completo"])
                if n_corto not in existentes and n_full not in existentes:
                    supervisores.add(info_c["nombre_corto_upper"])
                    existentes.add(n_corto)
        if not supervisores:
            st.warning("No se encontraron supervisores con los filtros actuales.")
            st.stop()

        lista_sup = sorted(supervisores, key=lambda s: (-conteo_per.get(s, 0), -conteo_hist.get(s, 0), s))
        sup_sel = c_sup.selectbox(
            "Supervisor (escribe para buscar)", lista_sup, index=0, key="ps_sup_sel", persist_state=PERSISTIR,
            format_func=lambda s: f"{s}  ·  {conteo_per.get(s, 0):,} cambios".replace(",", "."),
            help="Ordenados de quien pidió más cambios en el período a quien pidió menos.",
        )

    st.caption(f"Período: **{etiqueta}** · {len(df_ch_per):,} cambios en total".replace(",", "."))
    t_perfil, t_todos = st.tabs(["Perfil del supervisor", "Todos los supervisores"], key="ps_tabs", on_change="rerun")
    if t_perfil.open:
        with t_perfil:
            _perfil(sup_sel, df_ch_per, conteo_hist, mapa_cargos, etiqueta)
    if t_todos.open:
        with t_todos:
            _directorio(lista_sup, df_ch_per, conteo_hist, mapa_cargos, etiqueta)


def _perfil(sup_sel, df_ch_per, conteo_hist, mapa_cargos, etiqueta):
    df_s = df_ch_per[df_ch_per["solicitante_obs"] == sup_sel].copy()
    info_c = _buscar_info_cargo(sup_sel, mapa_cargos)

    st.subheader(sup_sel.title())
    detalles = []
    if info_c:
        for k, etq in (("cargo", "Cargo"), ("grupo", "Grupo"), ("rut", "RUT")):
            if info_c[k]:
                detalles.append(f"{etq}: **{info_c[k]}**")
    else:
        detalles.append("Detectado desde las observaciones de la BBDD")
    st.caption(" · ".join(detalles))

    total = len(df_ch_per)
    n_sup = len(df_s)
    if df_s.empty:
        fila_metricas([("Cambios solicitados", "0", None, None), ("Agregados", "0", None, None),
                       ("Modificados", "0", None, None), ("Anulados", "0", None, None),
                       ("Personas afectadas", "0", None, None)])
        st.info(f"**{sup_sel}** no tiene cambios en **{etiqueta}**. "
                f"En toda la hoja cargada tiene **{conteo_hist.get(sup_sel, 0):,}** cambios.".replace(",", "."))
        return

    df_s["cat_cambio"] = df_s["tipo_cambio"].map(_cat_cambio)
    cats = df_s["cat_cambio"].value_counts()
    fila_metricas([
        ("Cambios solicitados", f"{n_sup:,}".replace(",", "."), f"{n_sup / max(total, 1) * 100:.1f}% del período".replace(".", ","), None),
        ("Agregados", f"{int(cats.get('Agregado', 0)):,}".replace(",", "."), None, None),
        ("Modificados", f"{int(cats.get('Modificado', 0)):,}".replace(",", "."), None, None),
        ("Anulados", f"{int(cats.get('Anulado', 0)):,}".replace(",", "."), None, None),
        ("Personas afectadas", f"{int(df_s.loc[df_s['rut'] != '', 'rut'].nunique()):,}".replace(",", "."), None, "Pasajeros distintos (RUT) con cambios."),
        ("Hora pico del viaje", _hora_pico_txt(df_s["hora_h"]), None, "Hora del móvil con más cambios (entre paréntesis, cuántos)."),
    ])
    cm_tc = mapa_colores(df_s["tipo_cambio"])

    a, b = st.columns(2)
    with a:
        tarjeta_grafico("ps_tipos", "Cambios por tipo", df_s,
                        lambda d, n: fig_ranking(d, "tipo_cambio", n, "Cambios", etiqueta="Tipo de cambio"),
                        filtros={"Recogida / Zarpe": "tipo", "Proveedor": "proveedor"})
    with b:
        def _evol(d, _n):
            por_dia = d["fecha_str"].nunique() <= 60
            col, etq = ("fecha_str", "Fecha") if por_dia else ("mes", "Mes")
            g = d.groupby([col, "tipo_cambio"]).size().reset_index(name="Cambios").sort_values(col)
            fig = px.bar(g, x=col, y="Cambios", color="tipo_cambio", color_discrete_map=cm_tc,
                         labels={col: etq, "tipo_cambio": "Tipo de cambio"})
            fig.update_xaxes(type="category")
            fig.update_layout(height=340)
            return fig, g.rename(columns={col: etq, "tipo_cambio": "Tipo de cambio"})

        tarjeta_grafico("ps_evol", "Cambios en el tiempo", df_s, _evol,
                        filtros={"Tipo de cambio": "tipo_cambio", "Recogida / Zarpe": "tipo"})

    a, b = st.columns(2)
    with a:
        tarjeta_grafico("ps_hora", "¿A qué hora del viaje pide más cambios?", df_s,
                        lambda d, n: fig_por_hora(d, "hora_h", "Cambios", color="tipo_cambio", colores=cm_tc,
                                                  etiqueta_x="Hora del viaje", etiqueta_color="Tipo de cambio"),
                        filtros={"Tipo de cambio": "tipo_cambio", "Recogida / Zarpe": "tipo"})
    with b:
        tarjeta_grafico("ps_zr", "Recogida o zarpe", df_s,
                        lambda d, n: fig_columnas(d, "tipo", "Cambios", color="tipo_cambio", colores=cm_tc,
                                                  etiqueta="Servicio", etiqueta_color="Tipo de cambio"),
                        filtros={"Tipo de cambio": "tipo_cambio", "Proveedor": "proveedor"})

    a, b = st.columns(2)
    with a:
        tarjeta_grafico("ps_pers", "¿A qué personas les pide más cambios?",
                        df_s[df_s["nombre"].astype(str).str.strip() != ""],
                        lambda d, n: fig_ranking(d, "nombre", n, "Cambios", etiqueta="Colaborador"),
                        buscar_en=["nombre", "rut"], buscar_placeholder="Buscar persona o RUT…",
                        filtros={"Tipo de cambio": "tipo_cambio", "Área": "area"}, top=15)
    with b:
        tarjeta_grafico("ps_area", "Cambios por área", df_s,
                        lambda d, n: fig_ranking(d, "area", n, "Cambios", etiqueta="Área"),
                        buscar_en=["area"], buscar_placeholder="Buscar área…",
                        filtros={"Tipo de cambio": "tipo_cambio"}, top=15)

    a, b = st.columns(2)
    with a:
        tarjeta_grafico("ps_prov", "Cambios por proveedor", df_s,
                        lambda d, n: fig_columnas(d, "proveedor", "Cambios", color="tipo_cambio", colores=cm_tc,
                                                  etiqueta="Proveedor", etiqueta_color="Tipo de cambio"),
                        filtros={"Tipo de cambio": "tipo_cambio", "Recogida / Zarpe": "tipo"})
    with b:
        tarjeta_grafico("ps_modc", "¿Quién gestionó sus cambios?",
                        df_s[df_s["mod_coordinador"].astype(str).str.strip() != ""],
                        lambda d, n: fig_columnas(d, "mod_coordinador", "Cambios", color="tipo_cambio", colores=cm_tc,
                                                  etiqueta="Gestionado por", etiqueta_color="Tipo de cambio"),
                        filtros={"Tipo de cambio": "tipo_cambio"})

    with st.container(border=True):
        st.markdown(f"**Detalle de cambios** · {n_sup:,} registros".replace(",", "."))
        q = st.text_input("Buscar", key="ps_det_q", placeholder="Persona, RUT, móvil, comuna…", type="search",
                          icon=":material/search:", label_visibility="collapsed", persist_state=PERSISTIR)
        det = df_s.sort_values(["fecha", "hora"], ascending=[False, True])
        if q:
            det = filtrar_texto(det, ["nombre", "rut", "movil", "comuna_std", "area", "proveedor"], q)
        cols = {"fecha": "Fecha", "hora": "Hora", "tipo": "Servicio", "movil": "Móvil", "proveedor": "Proveedor",
                "rut": "RUT", "nombre": "Nombre", "comuna_std": "Comuna", "area": "Área",
                "tipo_cambio": "Tipo de cambio", "mod_coordinador": "Gestionado por",
                "coordinador": "Coordinador", "tipologia": "Tipología"}
        det = para_mostrar(det, cols)
        st.dataframe(det, width="stretch", hide_index=True,
                     column_config={"Fecha": st.column_config.DateColumn(format="DD/MM/YYYY")})
        slug = re.sub(r"[^a-z0-9]+", "_", norm(sup_sel)).strip("_") or "supervisor"
        botones_descarga(det, f"perfil_{slug}", "ps_dl")


def _directorio(lista_sup, df_ch_per, conteo_hist, mapa_cargos, etiqueta):
    st.caption(f"Todos los supervisores de la BBDD · {etiqueta}")
    q = st.text_input("Buscar supervisor", key="ps_busq_dir", placeholder="Nombre, cargo o grupo…",
                      icon=":material/search:", type="search", persist_state=PERSISTIR)

    d = df_ch_per.assign(_cat=df_ch_per["tipo_cambio"].map(_cat_cambio))
    g = d.groupby("solicitante_obs")
    resumen = pd.DataFrame({
        "Cambios (período)": g.size(),
        "Personas afectadas": d[d["rut"] != ""].groupby("solicitante_obs")["rut"].nunique(),
        "Hora pico (viaje)": g["hora_h"].agg(_hora_pico_txt),
    })
    cats = pd.crosstab(d["solicitante_obs"], d["_cat"])
    for c in ("Agregado", "Modificado", "Anulado", "Otro"):
        resumen[f"{c}s"] = cats[c] if c in cats.columns else 0
    resumen = resumen.reindex(lista_sup)
    num = ["Cambios (período)", "Personas afectadas", "Agregados", "Modificados", "Anulados", "Otros"]
    resumen[num] = resumen[num].fillna(0).astype(int)
    resumen["Hora pico (viaje)"] = resumen["Hora pico (viaje)"].fillna("—")
    resumen["% del período"] = (resumen["Cambios (período)"] / max(len(df_ch_per), 1) * 100).round(1)
    resumen["Histórico (hoja)"] = [int(conteo_hist.get(s, 0)) for s in resumen.index]
    infos = [_buscar_info_cargo(s, mapa_cargos) for s in resumen.index]
    resumen.insert(0, "Cargo", [i["cargo"] if i and i["cargo"] else "—" for i in infos])
    resumen.insert(1, "Grupo", [i["grupo"] if i and i["grupo"] else "—" for i in infos])
    resumen = resumen.reset_index(names="Supervisor")
    resumen = resumen[["Supervisor", "Cargo", "Grupo", "Cambios (período)", "Agregados", "Modificados", "Anulados",
                       "Otros", "Personas afectadas", "% del período", "Hora pico (viaje)", "Histórico (hoja)"]]
    if q:
        resumen = filtrar_texto(resumen, ["Supervisor", "Cargo", "Grupo"], q)

    st.caption(f"{len(resumen):,} supervisores".replace(",", "."))
    st.dataframe(
        resumen, width="stretch", hide_index=True,
        column_config={"Cambios (período)": st.column_config.ProgressColumn(
            format="%d", min_value=0, max_value=max(1, int(resumen["Cambios (período)"].max()) if len(resumen) else 1))},
    )
    botones_descarga(resumen, "supervisores_resumen", "ps_dl_dir")
