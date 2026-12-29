import streamlit as st

from ui.components import PERSISTIR, botones_descarga, fila_metricas, filtrar_texto, para_mostrar

COLUMNAS_CRUCE = {
    "Fecha_Chile": "Fecha del correo", "Flujo": "Tipo de correo", "Remitente_display": "Remitente",
    "Cargo_Remitente": "Cargo", "Servicio_correo": "Servicio (correo)", "Accion_principal": "Acción",
    "Horas_servicio_txt": "Horas del servicio", "Motivo": "Motivo", "rut": "RUT", "nombre": "Nombre",
    "fecha": "Fecha del viaje", "hora": "Hora del viaje", "dif_dias": "Días de diferencia", "tipo": "Servicio (BBDD)",
    "tipo_cambio": "Tipo de cambio", "movil": "Móvil", "area": "Área", "comuna_std": "Comuna",
    "proveedor": "Proveedor", "coordinador": "Coordinador", "mod_coordinador": "Gestionado por",
    "solicitante_obs": "Solicitante (BBDD)", "Asunto": "Asunto",
}


def render_cross_view(datos):
    st.title("Cruce BBDD ↔ Correos")
    st.caption("Une cada correo con los viajes de la BBDD de las mismas personas (por RUT o nombre) en fechas cercanas.")
    if datos.bbdd.empty or datos.correos_base.empty:
        st.info("Para cruzar necesitas los dos archivos. Usa **Cargar Excel** (arriba) para elegir "
                "**BBDD 2024.xlsx** y **Registro_Correos.xlsx**.", icon=":material/compare_arrows:")
        st.stop()

    with st.container(key="barra_filtros_cruce"):
        c1, c2, c3 = st.columns([1.6, 2, 3.4], vertical_alignment="bottom")
        max_dias = int(c1.number_input("Días máximos entre correo y viaje", 0, 60, 3, key="cr_tol", persist_state=PERSISTIR))
        solo_cambios = c2.toggle("Cruzar solo con cambios de la BBDD", value=True, key="cr_soloch", persist_state=PERSISTIR,
                                 help="Si está activo, no se consideran los viajes NORMALES.")
        q = c3.text_input("Buscar", key="cr_q", placeholder="RUT, nombre, remitente, asunto…", type="search",
                          icon=":material/search:", persist_state=PERSISTIR)

    df_corr = datos.correos(max_dias)
    bbdd = datos.bbdd[datos.bbdd["es_cambio"]] if solo_cambios else datos.bbdd

    exp = df_corr.explode("RUTs_cruce_lista").rename(columns={"RUTs_cruce_lista": "rut"})
    exp = exp[exp["rut"].notna() & (exp["rut"] != "")]
    if exp.empty:
        st.warning("No se detectaron RUTs ni nombres de la BBDD en los correos cargados.")
        st.stop()

    cols_corr = ["Fecha_Chile", "Flujo", "Remitente_display", "Cargo_Remitente", "Servicio_correo", "Accion_principal",
                 "Horas_servicio_txt", "Motivo", "Asunto", "rut"]
    cols_bbdd = ["rut", "fecha", "hora", "tipo", "tipo_cambio", "movil", "nombre", "area", "comuna_std", "proveedor",
                 "coordinador", "mod_coordinador", "solicitante_obs"]
    cruce = exp[cols_corr].merge(bbdd[bbdd["rut"].isin(set(exp["rut"]))][cols_bbdd], on="rut", how="inner")
    cruce["dif_dias"] = (cruce["Fecha_Chile"].dt.normalize() - cruce["fecha"].dt.normalize()).dt.days
    cruce = cruce[cruce["dif_dias"].abs() <= max_dias].sort_values("Fecha_Chile", ascending=False)

    sin_match = exp[~exp["rut"].isin(set(cruce["rut"]))][
        ["Fecha_Chile", "Flujo", "Remitente_display", "Servicio_correo", "Accion_principal", "rut", "Asunto"]
    ].drop_duplicates()

    if q:
        cruce = filtrar_texto(cruce, ["rut", "nombre", "Remitente_display", "Asunto", "movil", "comuna_std"], q)
        sin_match = filtrar_texto(sin_match, ["rut", "Remitente_display", "Asunto"], q)

    fila_metricas([
        ("Personas mencionadas en correos", f"{exp['rut'].nunique():,}".replace(",", "."), None, "RUTs distintos detectados (escritos o por nombre)."),
        ("Coincidencias correo ↔ viaje", f"{len(cruce):,}".replace(",", "."), None, None),
        ("Menciones sin viaje cercano", f"{len(sin_match):,}".replace(",", "."), None,
         f"Personas mencionadas sin viaje en la BBDD a ±{max_dias} días."),
    ])

    t_ok, t_no = st.tabs(["Coincidencias", "Sin viaje cercano"])
    with t_ok:
        tabla = para_mostrar(cruce, COLUMNAS_CRUCE)
        st.dataframe(tabla, width="stretch", hide_index=True, column_config={
            "Fecha del correo": st.column_config.DatetimeColumn(format="DD/MM/YYYY HH:mm"),
            "Fecha del viaje": st.column_config.DateColumn(format="DD/MM/YYYY"),
        })
        if not cruce.empty:
            botones_descarga(tabla, "cruce_bbdd_correos", "cr_dl")
    with t_no:
        st.dataframe(para_mostrar(sin_match, COLUMNAS_CRUCE), width="stretch", hide_index=True,
                     column_config={"Fecha del correo": st.column_config.DatetimeColumn(format="DD/MM/YYYY HH:mm")})
