import pandas as pd
import plotly.express as px
import streamlit as st

from config import HORA_CORTE_DEFAULT, ORDEN_DIAS
from ui.components import (
    PERSISTIR,
    botones_descarga,
    contar_activos,
    en_periodo,
    fig_calor,
    fig_columnas,
    fig_por_hora,
    fig_ranking,
    fila_metricas,
    filtrar_texto,
    filtrar_valores,
    filtro_periodo,
    limpiar_claves,
    mapa_colores,
    opciones_de,
    para_mostrar,
    tarjeta_grafico,
)
from ui.theme import CHART_COLORS
from utils import limpiar_rut_simple

# Flujo: texto visible -> categoría interna
FLUJOS = {
    "Solicitudes de supervisores": "Solicitud recibida",
    "Respuestas de Movilidad a supervisores": "Respuesta a supervisor",
    "Envíos de Movilidad a proveedores": "Enviado a proveedor",
    "Respuestas de proveedores": "Respuesta de proveedor",
    "Todos (sin externos)": None,
    "Solo externos / ruido": "Otros / Externos",
}
FUERA = "Después del corte (fuera de plazo)"
COLORES_CORTE = {"Antes del corte": CHART_COLORS[0], FUERA: CHART_COLORS[1], "Sin fecha": "#9AA9B8"}

# Filtros del menú "Más filtros": clave -> valor por defecto
DEFAULTS_MAS = {
    "fc_dias": [], "fc_henv": (0, 23), "fc_ecorte": [], "fc_dom": [], "fc_hilo": [],
    "fc_solosup": False, "fc_rem": [], "fc_grupo": [], "fc_cargo": [], "fc_rutrem": "",
    "fc_pers": [], "fc_rutafec": "", "fc_estrut": [], "fc_cantrut": [],
    "fc_serv": [], "fc_accion": [], "fc_hs": [], "fc_franja": [], "fc_prov": [], "fc_com": [], "fc_area": [], "fc_motivo": [],
    "fc_match": [], "fc_modc": [], "fc_tcb": [],
}
CLAVES_TODAS = ["fc_flujo", "fc_per", "fc_rango", "fc_busq", "fc_modob", "fc_corte", "fc_tol", "fc_servbbdd", *DEFAULTS_MAS]

COLUMNAS_DETALLE = {
    "Fecha_Chile": "Fecha y hora", "Turno": "Turno", "Estado_corte": "Plazo", "Flujo_detalle": "Tipo de correo",
    "Remitente_display": "Remitente", "Cargo_display": "Cargo", "Grupo_Remitente": "Grupo",
    "Equipo_movilidad": "Equipo movilidad", "Proveedor_correo": "Proveedor (correo)",
    "Servicio_efectivo": "Zarpe / Recogida", "Accion_principal": "Acción", "Horas_servicio_txt": "Horas del servicio",
    "Motivo": "Motivo", "Personas_txt": "Personas afectadas", "RUTs_txt": "RUTs", "Cant_RUTs": "Cant. RUTs",
    "Comunas_txt": "Comunas", "Areas_txt": "Áreas", "Proveedores_txt": "Proveedores",
    "Match_BBDD": "En BBDD", "Tipo_Cambio_BBDD": "Tipo de cambio BBDD", "Mod_Coordinador_BBDD": "Gestionado por (BBDD)",
    "De_correo": "Correo remitente", "Asunto": "Asunto", "Para": "Para", "CC": "CC", "Cuerpo": "Cuerpo",
}


def _ms(contenedor, etiqueta, opciones, key, placeholder="Todos"):
    return contenedor.multiselect(etiqueta, opciones, key=key, placeholder=placeholder, persist_state=PERSISTIR)


def _lista_txt(s: pd.Series) -> pd.Series:
    """'A, B' -> ['A', 'B'] para filtrar columnas de texto con varios valores."""
    return s.fillna("").map(lambda v: [x.strip() for x in v.split(",") if x.strip()])


def render_email_view(datos):
    st.title("Correos de movilidad")
    if datos.correos_base.empty:
        st.info("Todavía no hay correos. Usa **Cargar Excel** (arriba) para elegir **Registro_Correos.xlsx**. "
                "Si además cargas **BBDD 2024.xlsx**, se cruzan supervisores, personas afectadas y comunas.",
                icon=":material/mail:")
        st.stop()

    # ------------------------------------------------------------ barra de filtros
    with st.container(key="barra_filtros_correos"):
        c_flujo, c_per, c_busq, c_mas = st.columns([2.3, 1.6, 3.2, 1.4], vertical_alignment="bottom")
        n_mas = contar_activos(DEFAULTS_MAS)
        menu = c_mas.popover(f"Más filtros ({n_mas})" if n_mas else "Más filtros", icon=":material/tune:",
                             width="stretch", type="primary" if n_mas else "secondary")
        with menu:
            t_fecha, t_pers, t_serv, t_bbdd, t_ajustes = st.tabs(["Fecha y hora", "Personas", "Servicio", "En BBDD", "Ajustes"])

        with t_ajustes:
            a1, a2 = st.columns(2)
            hora_corte = a1.time_input("Hora de corte", value=HORA_CORTE_DEFAULT, key="fc_corte", persist_state=PERSISTIR,
                                       help="Las solicitudes enviadas después de esta hora se marcan como fuera de plazo.")
            tol_dias = a2.number_input("Días de tolerancia para cruzar con BBDD", 0, 60, 3, key="fc_tol",
                                       persist_state=PERSISTIR, help="Diferencia máxima entre la fecha del correo y la del viaje.")
            modo_busq = st.radio("Buscador superior: con varias palabras, mostrar correos que tengan…",
                                 ["Cualquiera de ellas", "Todas ellas"], horizontal=True, key="fc_modob", persist_state=PERSISTIR)
            usar_serv_bbdd = st.checkbox("Completar Zarpe/Recogida con la BBDD si el correo no lo dice", value=True,
                                         key="fc_servbbdd", persist_state=PERSISTIR)
            st.button("Limpiar todos los filtros", icon=":material/filter_alt_off:", width="stretch",
                      on_click=limpiar_claves, args=(CLAVES_TODAS,), key="fc_limpiar")

        df_corr = datos.correos(tol_dias)
        if df_corr.empty:
            st.warning("No hay correos válidos para mostrar.")
            st.stop()
        corte_min = hora_corte.hour * 60 + hora_corte.minute
        df_corr = df_corr.assign(Estado_corte=pd.Series(
            ["Sin fecha" if pd.isna(m) else ("Antes del corte" if m <= corte_min else FUERA) for m in df_corr["Minuto_envio"]],
            index=df_corr.index))
        col_serv = "Servicio_efectivo" if usar_serv_bbdd else "Servicio_correo"

        flujo_lbl = c_flujo.selectbox("¿Qué correos quieres ver?", list(FLUJOS), key="fc_flujo", persist_state=PERSISTIR,
                                      help="Los correos se separan automáticamente según quién los envía y a quién.")
        desde, hasta, etiqueta = filtro_periodo("fc", df_corr["Fecha_Chile"], c_per)
        busq_txt = c_busq.text_input("Buscar en los correos", key="fc_busq", type="search", icon=":material/search:",
                                     placeholder="Ej.: avianca, urgencia, puente alto", persist_state=PERSISTIR,
                                     help="Busca en asunto, cuerpo, remitente, personas, comunas y más. Separa palabras con coma.")

        with t_fecha:
            f1, f2 = st.columns(2)
            dias_sel = _ms(f1, "Día de la semana", [d for d in ORDEN_DIAS if d in set(df_corr["Dia_semana_envio"])], "fc_dias")
            ecorte_sel = _ms(f2, "Plazo respecto a la hora de corte", ["Antes del corte", FUERA], "fc_ecorte")
            rango_h = st.slider("Hora de envío", 0, 23, (0, 23), key="fc_henv", persist_state=PERSISTIR, format="%d h")
            dom_sel = _ms(f1, "Origen del remitente", opciones_de(df_corr["Origen_dominio"]), "fc_dom")
            hilo_sel = _ms(f2, "Tipo de correo (nuevo, respuesta, reenvío)", opciones_de(df_corr["Tipo_hilo"]), "fc_hilo")
        with t_pers:
            p1, p2 = st.columns(2)
            solo_sup = st.checkbox("Solo remitentes con cargo de supervisor", key="fc_solosup", persist_state=PERSISTIR)
            rem_sel = _ms(p1, "Remitente", opciones_de(df_corr["Remitente_display"]), "fc_rem")
            grupo_sel = _ms(p2, "Grupo del remitente", opciones_de(df_corr["Grupo_Remitente"]), "fc_grupo")
            cargo_sel = _ms(p1, "Cargo del remitente", opciones_de(df_corr["Cargo_display"]), "fc_cargo")
            rut_rem_q = p2.text_input("RUT del remitente", key="fc_rutrem", persist_state=PERSISTIR)
            pers_sel = _ms(p1, "Persona afectada", opciones_de(df_corr["Personas_lista"]), "fc_pers")
            rut_afec_q = p2.text_input("RUT afectado / mencionado", key="fc_rutafec", persist_state=PERSISTIR)
            est_rut_sel = _ms(p1, "¿El RUT está en la BBDD?", opciones_de(df_corr["Estado_RUT_BBDD"]), "fc_estrut")
            cant_sel = _ms(p2, "Cantidad de RUTs en el correo", ["0 RUTs", "1 RUT", "2-4 RUTs", "5+ RUTs (masivo)"], "fc_cantrut")
        with t_serv:
            s1, s2 = st.columns(2)
            serv_sel = _ms(s1, "Zarpe o Recogida", opciones_de(df_corr[col_serv]), "fc_serv")
            accion_sel = _ms(s2, "Acción solicitada", opciones_de(df_corr["Acciones_lista"]), "fc_accion")
            hs_sel = _ms(s1, "Hora del servicio mencionada", opciones_de(df_corr["Horas_servicio_lista"]), "fc_hs")
            franja_sel = _ms(s2, "Franja horaria del servicio", opciones_de(df_corr["Franja_servicio"]), "fc_franja")
            prov_sel = _ms(s1, "Proveedor", opciones_de(df_corr["Proveedores_comb_lista"]) + ["No especificado"], "fc_prov")
            com_sel = _ms(s2, "Comuna", opciones_de(df_corr["Comunas_lista"]), "fc_com", "Todas")
            area_sel = _ms(s1, "Área", opciones_de(df_corr["Areas_lista"]), "fc_area", "Todas")
            motivo_sel = _ms(s2, "Motivo detectado", opciones_de(df_corr["Motivo"]), "fc_motivo")
        with t_bbdd:
            b1, b2 = st.columns(2)
            match_sel = _ms(b1, "¿Aparece en la BBDD?", opciones_de(df_corr["Match_BBDD"]), "fc_match")
            mod_sel = _ms(b2, "Gestionado por (Mod_Coordinador)", opciones_de(_lista_txt(df_corr["Mod_Coordinador_BBDD"])), "fc_modc")
            tcb_sel = _ms(b1, "Tipo de cambio en BBDD", opciones_de(_lista_txt(df_corr["Tipo_Cambio_BBDD"])), "fc_tcb")

    # ------------------------------------------------------------ aplicar filtros (todos menos el flujo)
    d = en_periodo(df_corr, "Fecha_Chile", desde, hasta) if desde else df_corr
    for col, sel in [("Dia_semana_envio", dias_sel), ("Estado_corte", ecorte_sel), ("Origen_dominio", dom_sel),
                     ("Tipo_hilo", hilo_sel), ("Remitente_display", rem_sel), ("Grupo_Remitente", grupo_sel),
                     ("Cargo_display", cargo_sel), ("Personas_lista", pers_sel), ("Estado_RUT_BBDD", est_rut_sel),
                     ("Rango_RUTs", cant_sel), (col_serv, serv_sel), ("Acciones_lista", accion_sel),
                     ("Horas_servicio_lista", hs_sel), ("Franja_servicio", franja_sel), ("Comunas_lista", com_sel),
                     ("Areas_lista", area_sel), ("Motivo", motivo_sel), ("Match_BBDD", match_sel)]:
        d = filtrar_valores(d, col, sel)
    if tuple(rango_h) != (0, 23):
        d = d[d["Hora_envio"].between(rango_h[0], rango_h[1])]
    if solo_sup:
        d = d[d["Es_Supervisor"]]
    if rut_rem_q.strip():
        d = d[d["RUT_Remitente_BBDD"].fillna("").str.contains(limpiar_rut_simple(rut_rem_q), case=False, regex=False)]
    if rut_afec_q.strip():
        qa = limpiar_rut_simple(rut_afec_q)
        d = d[d["RUTs_cruce_lista"].map(lambda l: any(qa in r for r in l))]
    if prov_sel:
        pv = set(prov_sel)
        d = d[d["Proveedores_comb_lista"].map(lambda l: ("No especificado" in pv and not l) or bool(pv.intersection(l)))]
    if mod_sel:
        d = d[filtrar_valores(d.assign(_m=_lista_txt(d["Mod_Coordinador_BBDD"])), "_m", mod_sel).index]
    if tcb_sel:
        d = d[filtrar_valores(d.assign(_t=_lista_txt(d["Tipo_Cambio_BBDD"])), "_t", tcb_sel).index]
    if busq_txt:
        d = filtrar_texto(d, ["_texto_busqueda"], busq_txt, todas=modo_busq == "Todas ellas")
    df_no_flujo = d

    flujo = df_no_flujo["Flujo_detalle"]
    df_sup = df_no_flujo[flujo == "Solicitud recibida"]
    df_resp_sup = df_no_flujo[flujo == "Respuesta a supervisor"]
    df_env_prov = df_no_flujo[flujo == "Enviado a proveedor"]
    df_resp_prov = df_no_flujo[flujo == "Respuesta de proveedor"]
    df_ruido = df_no_flujo[flujo == "Otros / Externos"]
    objetivo = FLUJOS[flujo_lbl]
    df_f = df_no_flujo[flujo != "Otros / Externos"] if objetivo is None else df_no_flujo[flujo == objetivo]

    st.caption(f"Período: **{etiqueta}** · mostrando **{flujo_lbl.lower()}**".replace(",", "."))
    n_tot = len(df_f)
    n_fuera = int((df_f["Estado_corte"] == FUERA).sum())
    fila_metricas([
        ("Correos en vista", f"{n_tot:,}".replace(",", "."), f"de {len(df_corr):,} en total".replace(",", "."), None),
        ("Zarpe / Recogida", f"{int((df_f[col_serv] == 'Zarpe').sum())} / {int((df_f[col_serv] == 'Recogida').sum())}", None,
         "Cuántos correos hablan de zarpe y cuántos de recogida."),
        ("Fuera de plazo", f"{n_fuera:,}".replace(",", "."), f"{n_fuera / max(n_tot, 1) * 100:.1f}%".replace(".", ","),
         f"Enviados después de las {hora_corte.strftime('%H:%M')}."),
        ("RUTs mencionados", f"{int(df_f['Cant_RUTs'].sum()):,}".replace(",", "."), None, "RUTs escritos en asunto o cuerpo."),
        ("Gestión de Movilidad", f"{len(df_resp_sup) + len(df_env_prov):,}".replace(",", "."),
         f"{len(df_env_prov)} a prov. · {len(df_resp_sup)} a sup.", "Correos enviados por el equipo de movilidad."),
        ("Respuestas de proveedores", f"{len(df_resp_prov):,}".replace(",", "."), f"{len(df_ruido)} externos ocultos", None),
    ])

    cm_accion = mapa_colores(df_corr["Accion_principal"])
    tabs = st.tabs(["Supervisores", "Turnos", "Movilidad y proveedores", "Servicio, horas y motivos", "Tabla y descarga"],
                   key="fc_tabs", on_change="rerun")
    corte_dec = hora_corte.hour + hora_corte.minute / 60
    if tabs[0].open:
        with tabs[0]:
            _tab_supervisores(df_sup, cm_accion, corte_dec)
    if tabs[1].open:
        with tabs[1]:
            _tab_turnos(df_no_flujo)
    if tabs[2].open:
        with tabs[2]:
            _tab_movilidad(df_resp_sup, df_env_prov, df_resp_prov, df_ruido)
    if tabs[3].open:
        with tabs[3]:
            _tab_operacion(df_f, col_serv, cm_accion, corte_dec, flujo_lbl)
    if tabs[4].open:
        with tabs[4]:
            st.caption(f"{len(df_f):,} correos · {flujo_lbl}".replace(",", "."))
            det = para_mostrar(df_f, COLUMNAS_DETALLE)
            st.dataframe(det, width="stretch", hide_index=True,
                         column_config={"Fecha y hora": st.column_config.DatetimeColumn(format="DD/MM/YYYY HH:mm")})
            botones_descarga(det, "correos_filtrados", "fc_dl")


def _tab_supervisores(df_sup, cm_accion, corte_dec):
    st.caption("Solo **solicitudes de supervisores**. El equipo de movilidad, los proveedores y los externos se separan automáticamente.")
    if df_sup.empty:
        st.info("No hay solicitudes de supervisores con los filtros actuales.")
        return

    a, b = st.columns(2)
    with a:
        tarjeta_grafico(
            "fc_g_rank", "¿Qué supervisor pide más cambios?", df_sup,
            lambda d, n: fig_ranking(d, "Remitente_display", n, "Correos", color="Accion_principal", colores=cm_accion,
                                     etiqueta="Supervisor", etiqueta_color="Acción"),
            buscar_en=["Remitente_display"], buscar_placeholder="Buscar supervisor…",
            filtros={"Acción": "Acciones_lista", "Cargo": "Cargo_display", "Plazo": "Estado_corte"}, top=15,
        )
    with b:
        tarjeta_grafico(
            "fc_g_pers", "¿A quiénes les hicieron más cambios?", df_sup.explode("Personas_lista").dropna(subset=["Personas_lista"]),
            lambda d, n: fig_ranking(d[d["Personas_lista"] != ""], "Personas_lista", n, "Menciones", etiqueta="Persona"),
            ayuda="Personas identificadas por RUT o nombre dentro del correo.",
            buscar_en=["Personas_lista"], buscar_placeholder="Buscar persona…",
            filtros={"Supervisor": "Remitente_display", "Acción": "Acciones_lista"}, top=15,
        )

    a, b = st.columns(2)
    with a:
        tarjeta_grafico(
            "fc_g_hora", "¿A qué hora piden cambios?", df_sup,
            lambda d, n: fig_por_hora(d, "Hora_envio", "Correos", color="Estado_corte", colores=COLORES_CORTE,
                                      etiqueta_x="Hora de envío", etiqueta_color="Plazo", corte=corte_dec),
            buscar_en=["Remitente_display"], buscar_placeholder="Ver solo de un supervisor…",
            filtros={"Acción": "Acciones_lista", "Día": "Dia_semana_envio"},
        )
    with b:
        def _resumen(d, _n):
            r = (d.groupby(["Remitente_display", "Cargo_display"], as_index=False, dropna=False)
                 .agg(Correos=("row_id", "count"), Cambios=("Es_cambio_correo", "sum"), RUTs=("Cant_RUTs", "sum"),
                      Fuera=("Estado_corte", lambda s: int((s == FUERA).sum())))
                 .sort_values(["Correos", "RUTs"], ascending=False))
            r["% fuera de plazo"] = (r["Fuera"] / r["Correos"] * 100).round(1)
            return r.rename(columns={"Remitente_display": "Supervisor", "Cargo_display": "Cargo", "Fuera": "Fuera de plazo"})

        with st.container(border=True, key="card_fc_resumen"):
            st.markdown('<p class="titulo-tarjeta">Resumen por supervisor</p>', unsafe_allow_html=True)
            st.dataframe(_resumen(df_sup, 0), width="stretch", hide_index=True, height=360)

    tarjeta_grafico(
        "fc_g_calor", "Mapa de calor: supervisor × hora de envío", df_sup.dropna(subset=["Hora_envio"]).assign(
            Hora=lambda x: x["Hora_envio"].astype(int)),
        lambda d, n: fig_calor(d, "Remitente_display", "Hora", n, "Supervisor", "Hora de envío"),
        buscar_en=["Remitente_display"], buscar_placeholder="Buscar supervisor…",
        filtros={"Acción": "Acciones_lista", "Plazo": "Estado_corte"}, top=15,
    )

    with st.expander("¿Falta alguien del equipo de movilidad? Revisa los remitentes de esta lista"):
        rev = (df_sup.groupby(["Remitente_display", "De_correo", "Cargo_display"], as_index=False, dropna=False).size()
               .rename(columns={"Remitente_display": "Nombre", "De_correo": "Correo", "Cargo_display": "Cargo", "size": "Correos"})
               .sort_values("Correos", ascending=False))
        st.caption("Si alguien de movilidad aparece aquí, agrega su correo en EQUIPO_MOVILIDAD de config.py.")
        st.dataframe(rev, width="stretch", hide_index=True)


def _tab_turnos(df_no_flujo):
    df_t_ok = df_no_flujo[df_no_flujo["Turno"] != "Sin turno"]
    if df_t_ok.empty:
        st.info("No hay correos con fecha válida para agrupar por turno.")
        return
    orden_t = df_t_ok[["Turno", "Turno_orden"]].drop_duplicates().sort_values("Turno_orden", ascending=False)
    turno_sel = st.selectbox("Turno (el más reciente primero, aunque siga abierto)", orden_t["Turno"].tolist(),
                             key="fc_turno_sel", persist_state=PERSISTIR)

    df_t = df_t_ok[df_t_ok["Turno"] == turno_sel]
    fl = df_t["Flujo_detalle"]
    df_t_sup = df_t[fl == "Solicitud recibida"]
    equipo = sorted({e for e in df_t.loc[fl.isin(["Respuesta a supervisor", "Enviado a proveedor"]), "Equipo_movilidad"]
                     if isinstance(e, str) and e.strip()})
    st.markdown(f"**Equipo de movilidad en este turno:** {', '.join(equipo) if equipo else 'sin respuestas ni envíos registrados aún'}")
    pers = {p for lst in df_t_sup["Personas_lista"] for p in lst if p}
    fila_metricas([
        ("Solicitudes de supervisores", str(len(df_t_sup)), None, None),
        ("Respuestas a supervisores", str(int((fl == "Respuesta a supervisor").sum())), None, None),
        ("Envíos a proveedores", str(int((fl == "Enviado a proveedor").sum())), None, None),
        ("Respuestas de proveedores", str(int((fl == "Respuesta de proveedor").sum())), None, None),
        ("Personas afectadas", str(len(pers)), None, None),
        ("Fuera de plazo", str(int((df_t_sup["Estado_corte"] == FUERA).sum())), None, None),
    ])

    if not df_t_sup.empty:
        a, b = st.columns(2)
        with a:
            tarjeta_grafico("fc_t_sup", "¿Qué supervisor pidió más en este turno?", df_t_sup,
                            lambda d, n: fig_ranking(d, "Remitente_display", n, "Correos", etiqueta="Supervisor"),
                            buscar_en=["Remitente_display"], buscar_placeholder="Buscar supervisor…",
                            filtros={"Acción": "Acciones_lista"}, top=15)
        with b:
            tarjeta_grafico("fc_t_hora", "Horas de solicitud en este turno", df_t_sup,
                            lambda d, n: fig_por_hora(d, "Hora_envio", "Correos", etiqueta_x="Hora de envío"),
                            buscar_en=["Remitente_display"], buscar_placeholder="Ver solo de un supervisor…",
                            filtros={"Acción": "Acciones_lista"})

        exp = df_t_sup.explode("Personas_lista")
        exp = exp[exp["Personas_lista"].notna() & (exp["Personas_lista"] != "")]
        if not exp.empty:
            st.markdown("**Personas afectadas en este turno**")
            res = (exp.groupby("Personas_lista", as_index=False)
                   .agg(Menciones=("row_id", "count"),
                        Supervisores=("Remitente_display", lambda s: ", ".join(dict.fromkeys(s.tolist()))))
                   .sort_values("Menciones", ascending=False).rename(columns={"Personas_lista": "Persona"}))
            st.dataframe(res, width="stretch", hide_index=True)
    else:
        st.caption("Sin solicitudes de supervisores en este turno.")

    st.markdown("**Resumen de todos los turnos**")
    conteo = pd.crosstab([df_t_ok["Turno_orden"], df_t_ok["Turno"]], df_t_ok["Flujo_detalle"])
    for c in ("Solicitud recibida", "Respuesta a supervisor", "Enviado a proveedor", "Respuesta de proveedor", "Otros / Externos"):
        if c not in conteo.columns:
            conteo[c] = 0
    gestion = df_t_ok[df_t_ok["Flujo_detalle"].isin(["Respuesta a supervisor", "Enviado a proveedor"])
                      & df_t_ok["Equipo_movilidad"].fillna("").astype(str).str.strip().ne("")]
    eq = gestion.groupby(["Turno_orden", "Turno"])["Equipo_movilidad"].agg(lambda s: ", ".join(sorted(set(s))))
    top_sup = (df_t_ok[df_t_ok["Flujo_detalle"] == "Solicitud recibida"]
               .groupby(["Turno_orden", "Turno"])["Remitente_display"].agg(lambda s: s.value_counts().index[0]))
    resumen = pd.DataFrame({
        "Equipo movilidad": eq,
        "Solicitudes sup.": conteo["Solicitud recibida"],
        "Supervisor #1": top_sup,
        "Resp. a sup.": conteo["Respuesta a supervisor"],
        "Envíos a prov.": conteo["Enviado a proveedor"],
        "Resp. prov.": conteo["Respuesta de proveedor"],
        "Externos ocultos": conteo["Otros / Externos"],
    }).fillna({"Supervisor #1": "—", "Equipo movilidad": "—"}).sort_index(ascending=False).reset_index().drop(columns="Turno_orden")
    st.dataframe(resumen, width="stretch", hide_index=True)


def _tab_movilidad(df_resp_sup, df_env_prov, df_resp_prov, df_ruido):
    st.markdown("#### 1 · Respuestas de Movilidad a supervisores")
    if df_resp_sup.empty:
        st.info("No hay respuestas del equipo de movilidad con estos filtros.")
    else:
        tarjeta_grafico("fc_m_resp", "Respuestas por persona del equipo", df_resp_sup,
                        lambda d, n: fig_columnas(d, "Equipo_movilidad", "Correos", etiqueta="Equipo movilidad"),
                        buscar_en=["Para", "CC", "Asunto"], buscar_placeholder="Buscar destinatario o asunto…",
                        filtros={"Acción": "Acciones_lista", "Turno": "Turno_nombre"})
        cols = {"Fecha_Chile": "Fecha y hora", "Turno": "Turno", "Equipo_movilidad": "Equipo", "Para": "Para", "CC": "CC",
                "Servicio_efectivo": "Servicio", "Accion_principal": "Acción", "Asunto": "Asunto"}
        st.dataframe(para_mostrar(df_resp_sup.sort_values("Fecha_Chile", ascending=False), cols), width="stretch", hide_index=True)

    st.markdown("#### 2 · Envíos de Movilidad a proveedores")
    if df_env_prov.empty:
        st.info("No hay correos enviados a proveedores con estos filtros.")
    else:
        exp = df_env_prov.explode("Proveedores_envio_lista").rename(columns={"Proveedores_envio_lista": "Proveedor"})
        exp["Proveedor"] = exp["Proveedor"].fillna("Proveedor externo")
        cm_prov = mapa_colores(exp["Proveedor"])
        tarjeta_grafico("fc_m_env", "Envíos por persona del equipo y proveedor", exp,
                        lambda d, n: fig_columnas(d, "Equipo_movilidad", "Correos", color="Proveedor", colores=cm_prov,
                                                  etiqueta="Equipo movilidad", etiqueta_color="Proveedor"),
                        buscar_en=["Asunto", "Para"], buscar_placeholder="Buscar en asunto…",
                        filtros={"Proveedor": "Proveedor", "Equipo": "Equipo_movilidad", "Acción": "Acciones_lista"})
        cols = {"Fecha_Chile": "Fecha y hora", "Turno": "Turno", "Equipo_movilidad": "Equipo", "Proveedor_correo": "Proveedor",
                "Para": "Para", "Servicio_efectivo": "Servicio", "Accion_principal": "Acción",
                "Horas_servicio_txt": "Horas del servicio", "Cant_RUTs": "RUTs", "Asunto": "Asunto"}
        st.dataframe(para_mostrar(df_env_prov.sort_values("Fecha_Chile", ascending=False), cols), width="stretch", hide_index=True)

    st.markdown("#### 3 · Respuestas de proveedores")
    if df_resp_prov.empty:
        st.info("No hay respuestas de proveedores (City Trans, Freire, R&R) con estos filtros.")
    else:
        tarjeta_grafico("fc_m_rprov", "Respuestas por proveedor", df_resp_prov,
                        lambda d, n: fig_columnas(d, "Proveedor_correo", "Correos", etiqueta="Proveedor"),
                        buscar_en=["Asunto", "Cuerpo"], buscar_placeholder="Buscar en asunto o cuerpo…",
                        filtros={"Proveedor": "Proveedor_correo", "Turno": "Turno_nombre"})
        cols = {"Fecha_Chile": "Fecha y hora", "Turno": "Turno", "Proveedor_correo": "Proveedor", "De_correo": "Correo",
                "Servicio_efectivo": "Servicio", "Accion_principal": "Acción", "Asunto": "Asunto", "Cuerpo": "Cuerpo"}
        st.dataframe(para_mostrar(df_resp_prov.sort_values("Fecha_Chile", ascending=False), cols), width="stretch", hide_index=True)

    with st.expander("¿Cómo se detectó quién es del equipo de movilidad?"):
        eq = pd.concat([df_resp_sup, df_env_prov], ignore_index=True)
        if eq.empty:
            st.caption("Sin registros del equipo con los filtros actuales.")
        else:
            diag = (eq.groupby(["Equipo_movilidad", "De_correo", "Equipo_detectado_por"], as_index=False, dropna=False).size()
                    .rename(columns={"Equipo_movilidad": "Equipo", "De_correo": "Correo", "Equipo_detectado_por": "Detectado por",
                                     "size": "Correos"}).sort_values("Correos", ascending=False))
            st.dataframe(diag, width="stretch", hide_index=True)

    with st.expander(f"Correos externos ocultados automáticamente ({len(df_ruido)})"):
        if df_ruido.empty:
            st.caption("No hay correos externos con los filtros actuales.")
        else:
            cols = {"Fecha_Chile": "Fecha y hora", "De_correo": "Correo", "Asunto": "Asunto", "Para": "Para"}
            st.dataframe(para_mostrar(df_ruido.sort_values("Fecha_Chile", ascending=False), cols), width="stretch", hide_index=True)


def _tab_operacion(df_f, col_serv, cm_accion, corte_dec, flujo_lbl):
    st.caption(f"Mostrando: **{flujo_lbl}**. Cambia «¿Qué correos quieres ver?» arriba para analizar otro tipo de correo.")
    if df_f.empty:
        st.info("No hay correos con los filtros actuales.")
        return

    a, b = st.columns(2)
    with a:
        tarjeta_grafico("fc_o_serv", "Zarpe o recogida, por acción", df_f,
                        lambda d, n: fig_columnas(d, col_serv, "Correos", color="Accion_principal", colores=cm_accion,
                                                  etiqueta="Servicio", etiqueta_color="Acción"),
                        buscar_en=["Asunto", "Remitente_display"], buscar_placeholder="Buscar asunto o remitente…",
                        filtros={"Acción": "Acciones_lista", "Servicio": col_serv, "Proveedor": "Proveedores_comb_lista"})
    with b:
        tarjeta_grafico("fc_o_hora", "Hora de envío y hora de corte", df_f,
                        lambda d, n: fig_por_hora(d, "Hora_envio", "Correos", color="Estado_corte", colores=COLORES_CORTE,
                                                  etiqueta_x="Hora de envío", etiqueta_color="Plazo", corte=corte_dec),
                        buscar_en=["Remitente_display"], buscar_placeholder="Ver solo de un remitente…",
                        filtros={"Acción": "Acciones_lista", "Servicio": col_serv, "Día": "Dia_semana_envio"})

    a, b = st.columns(2)
    with a:
        horas = df_f.explode("Horas_servicio_lista")
        horas = horas[horas["Horas_servicio_lista"].notna() & (horas["Horas_servicio_lista"] != "")]

        def _horas(d, n):
            g = d["Horas_servicio_lista"].value_counts().head(n).sort_index().reset_index()
            g.columns = ["Hora del servicio", "Correos"]
            fig = px.bar(g, x="Hora del servicio", y="Correos", text="Correos")
            fig.update_traces(textposition="outside")
            fig.update_layout(height=340, xaxis_type="category")
            return fig, g

        tarjeta_grafico("fc_o_hs", "Horas de servicio más pedidas", horas, _horas,
                        ayuda="Horas que aparecen escritas en el correo (ej.: «móvil de las 22:00»).",
                        buscar_en=["Horas_servicio_lista"], buscar_placeholder="Buscar hora, ej.: 22:00",
                        filtros={"Servicio": col_serv, "Acción": "Acciones_lista"}, top=15)
    with b:
        tarjeta_grafico("fc_o_mot", "Motivos detectados", df_f,
                        lambda d, n: fig_ranking(d, "Motivo", n, "Correos", etiqueta="Motivo"),
                        buscar_en=["Motivo", "Asunto", "Cuerpo"], buscar_placeholder="Buscar motivo o palabra…",
                        filtros={"Servicio": col_serv, "Acción": "Acciones_lista"}, top=15)

    a, b = st.columns(2)
    with a:
        comunas = df_f.explode("Comunas_lista")
        comunas = comunas[comunas["Comunas_lista"].notna() & (comunas["Comunas_lista"] != "")]
        tarjeta_grafico("fc_o_com", "Comunas más mencionadas", comunas,
                        lambda d, n: fig_ranking(d, "Comunas_lista", n, "Correos", etiqueta="Comuna"),
                        ayuda="Comunas escritas en el correo o de las personas afectadas (según BBDD).",
                        buscar_en=["Comunas_lista"], buscar_placeholder="Buscar comuna…",
                        filtros={"Servicio": col_serv, "Acción": "Acciones_lista"}, top=12)
    with b:
        areas = df_f.explode("Areas_lista")
        areas = areas[areas["Areas_lista"].notna() & (areas["Areas_lista"] != "")]
        sin_area = int(df_f["Areas_lista"].map(len).eq(0).sum())
        tarjeta_grafico("fc_o_area", "Correos por área", areas,
                        lambda d, n: fig_columnas(d, "Areas_lista", "Correos", etiqueta="Área"),
                        ayuda=f"{sin_area} correo(s) no mencionan área." if sin_area else None,
                        buscar_en=["Areas_lista"], buscar_placeholder="Buscar área…",
                        filtros={"Servicio": col_serv, "Acción": "Acciones_lista"})
