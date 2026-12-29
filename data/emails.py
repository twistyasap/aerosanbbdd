import io
import re

import numpy as np
import pandas as pd
import streamlit as st

from config import (
    ALIAS_SUPERVISORES,
    CORREOS_PROPIOS,
    CORREO_GRUPO,
    DIAS_ES,
    DOMINIOS_INTERNOS,
    EQUIPO_MOVILIDAD,
    EQUIPO_MOVILIDAD_POR_NOMBRE,
    MAPA_COLS_CORREO,
    PATRONES_AREA_TEXTO,
    PATRONES_PROVEEDOR,
    PATRON_CORREO,
    PATRON_RUT_HYP,
    PATRON_RUT_LAB,
    PROVEEDORES_CORREO,
    REGLAS_ACCION,
    REGLAS_MOTIVO,
    TURNOS,
)
from utils import a_texto, norm, vacio
from data.bbdd import construir_directorio_bbdd


def extraer_correos(texto):
    if vacio(texto):
        return []
    vistos = []
    for c in PATRON_CORREO.findall(str(texto).lower()):
        c = c.strip(".")
        if c not in vistos:
            vistos.append(c)
    return vistos


def _es_correo_interno(correo: str) -> bool:
    c = (correo or "").strip().lower()
    if "@" not in c:
        return False
    dom = c.rsplit("@", 1)[1]
    return any(dom == d or dom.endswith("." + d) for d in DOMINIOS_INTERNOS)


def _proveedor_de_correo(correo: str) -> str:
    c = norm(correo or "")
    if not c or _es_correo_interno(correo):
        return ""
    for nombre_prov, claves in PROVEEDORES_CORREO.items():
        if any(norm(k) in c for k in claves):
            return nombre_prov
    return ""


def _detectar_equipo(de_correo: str, rem_nombre: str, eq_map: dict) -> tuple[str, str]:
    correo_l = norm(de_correo or "")
    prefijo = correo_l.split("@", 1)[0] if "@" in correo_l else correo_l
    rem_n = norm(rem_nombre or "")

    if correo_l == norm(CORREO_GRUPO):
        return "MovilesChile (grupo)", "Casilla grupal movileschile"
    if correo_l in eq_map:
        return eq_map[correo_l], "Correo exacto en EQUIPO_MOVILIDAD"
    if prefijo and prefijo in eq_map:
        return eq_map[prefijo], "Prefijo en EQUIPO_MOVILIDAD"

    for clave, nombre_eq in EQUIPO_MOVILIDAD_POR_NOMBRE.items():
        cl = norm(clave)
        if cl in ("neylimar", "neilimar"):
            if cl in rem_n or cl in prefijo:
                return nombre_eq, f"Coincidencia '{clave}'"
        elif rem_n.startswith(cl) or prefijo.startswith(cl):
            return nombre_eq, f"Coincidencia '{clave}'"

    return "", ""


_ALIAS_NORM = {k.lower(): v for k, v in ALIAS_SUPERVISORES.items()}


def resolver_remitente(de_raw: str, sup_index: list):
    raw = a_texto(de_raw)
    correos = extraer_correos(raw)
    correo = correos[0] if correos else raw.lower()
    nombre_disp = re.sub(r"<[^>]*>", "", raw).strip().strip('"').strip("'")
    if "@" in nombre_disp:
        nombre_disp = ""

    local = correo.split("@")[0] if "@" in correo else ""
    dominio = correo.split("@")[1] if "@" in correo else ""
    es_interno = _es_correo_interno(correo)
    local_n = re.sub(r"[^a-z]", "", norm(local))

    alias_norm = _ALIAS_NORM
    if correo in alias_norm or local in alias_norm:
        alias_nom = alias_norm.get(correo) or alias_norm.get(local)
        an = norm(alias_nom)
        for s in sup_index:
            if an == norm(s["nombre"]) or an == norm(s["nombre_corto"]) or an in norm(s["nombre"]):
                return correo, dominio, es_interno, s["nombre_corto"], s["rut"], s["cargo"], s["grupo"], s["es_supervisor"]
        return correo, dominio, es_interno, alias_nom, "", "Alias manual", "", True

    if nombre_disp:
        toks = {t for t in re.split(r"[^a-z]+", norm(nombre_disp)) if len(t) >= 2}
        for s in sup_index:
            if s["p_nom"] in toks and s["p_ape"] in toks:
                return correo, dominio, es_interno, s["nombre_corto"], s["rut"], s["cargo"], s["grupo"], s["es_supervisor"]

    if local_n and len(local_n) >= 5:
        for s in sup_index:
            candidatos = {s["ini_ape"], s["nom_ape"], s["ape_ini"]}
            if s.get("ini_ape_ini2"):
                candidatos.add(s["ini_ape_ini2"])
            if local_n in candidatos:
                return correo, dominio, es_interno, s["nombre_corto"], s["rut"], s["cargo"], s["grupo"], s["es_supervisor"]
        parts = [p for p in re.split(r"[._-]+", norm(local)) if p]
        if len(parts) >= 2:
            for s in sup_index:
                if (parts[0] == s["p_nom"] or parts[0] == s["p_nom"][0]) and s["p_ape"] in parts[1:]:
                    return correo, dominio, es_interno, s["nombre_corto"], s["rut"], s["cargo"], s["grupo"], s["es_supervisor"]

    fallback = nombre_disp.title() if nombre_disp else (correo if correo else "(sin remitente)")
    cargo_fb = "Externo / Proveedor" if (dominio and not es_interno) else ""
    return correo, dominio, es_interno, fallback, "", cargo_fb, "", False


def extraer_ruts(asunto, cuerpo):
    texto = f"{a_texto(asunto)} {a_texto(cuerpo)}"
    vistos = []
    for num, dv in PATRON_RUT_HYP.findall(texto):
        r = re.sub(r"\.", "", num) + "-" + dv.upper()
        if r not in vistos:
            vistos.append(r)
    for num, dv in PATRON_RUT_LAB.findall(texto):
        r = f"{num}-{dv.upper()}"
        if r not in vistos:
            vistos.append(r)
    return vistos


def extraer_horas_servicio(asunto, cuerpo):
    t = f"{a_texto(asunto)} {a_texto(cuerpo)}"
    # 1. Quitar fechas, montos ($23.000), RUTs y teléfonos para evitar falsos positivos
    t = re.sub(r"\b\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b", " ", t)
    t = re.sub(r"\$\s*[\d.,]+", " ", t)
    t = re.sub(r"\b\d{1,2}\.\d{3}\.\d{3}-[\dkK]\b", " ", t)
    t = re.sub(r"\b\d{7,11}(?:-[\dkK])?\b", " ", t)

    slots = []

    def _cap_hhmm(m):
        val = f"{int(m.group(1)):02d}:{m.group(2)}"
        if val not in slots:
            slots.append(val)
        return " "

    # 2. Capturar HH:MM y HH.MM hrs, enmascarándolos para no volver a leer "00 hrs"
    t = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)\b(?:\s*(?:hrs?|hs|h)\b)?", _cap_hhmm, t, flags=re.IGNORECASE)
    t = re.sub(r"\b([01]?\d|2[0-3])\.([0-5]\d)\s*(?:hrs?|hs|h)\b", _cap_hhmm, t, flags=re.IGNORECASE)

    def _cap_hh(m):
        val = f"{int(m.group(1)):02d}:00"
        if val not in slots:
            slots.append(val)
        return " "

    # 3. Capturar "23 hrs" / "22h"
    t = re.sub(r"(?<!\d)(?<!:)([01]?\d|2[0-3])\s*(?:hrs?|hs|h)\b", _cap_hh, t, flags=re.IGNORECASE)
    # 4. Capturar "a las 22" / "zarpe de las 23" / "movil de las 07"
    t = re.sub(
        r"\b(?:a\s+las|de\s+las|para\s+las|zarpe\s+(?:de\s+)?las|recogida\s+(?:de\s+)?las|m[oó]vil\s+(?:de\s+)?las)\s+([01]?\d|2[0-3])\b(?!\s*[:/.\d])",
        _cap_hh,
        t,
        flags=re.IGNORECASE,
    )
    return slots


def franja_de_hora(h_str: str) -> str:
    if not h_str or len(h_str) < 2 or not h_str[:2].isdigit():
        return "No especificada"
    h = int(h_str[:2])
    if 0 <= h <= 5:
        return "Madrugada (00-05)"
    if 6 <= h <= 11:
        return "Mañana (06-11)"
    if 12 <= h <= 17:
        return "Tarde (12-17)"
    return "Noche (18-23)"


def detectar_servicio(asunto, cuerpo) -> str:
    t = norm(f"{a_texto(asunto)} {a_texto(cuerpo)}")
    es_z = bool(re.search(r"\b(zarpe|zarpar|salida|retorno|envio a casa|dejar en domicilio|bajada)\b", t))
    es_r = bool(re.search(r"\b(recogida|recoger|retiro|retirar|busqueda|buscar|ingreso turno|subida)\b", t))
    if es_z and es_r:
        return "Ambos"
    if es_z:
        return "Zarpe"
    if es_r:
        return "Recogida"
    return "No especificado"


def detectar_acciones(asunto, cuerpo):
    t = norm(f"{a_texto(asunto)} {a_texto(cuerpo)}")
    encontradas = []
    for cat, palabras in REGLAS_ACCION.items():
        if any(p in t for p in palabras):
            encontradas.append(cat)
    if not encontradas:
        return ["Consulta / Otro"], "Consulta / Otro"
    especificas = {"Cambio de domicilio", "Cambio de hora", "Reemplazo", "Anulación", "Agregado"}
    if "Modificación / Cambio" in encontradas and any(e in encontradas for e in especificas):
        encontradas.remove("Modificación / Cambio")
    return encontradas, encontradas[0]


def detectar_motivo(asunto, cuerpo) -> str:
    t = norm(f"{a_texto(asunto)} {a_texto(cuerpo)}")
    for mot, palabras in REGLAS_MOTIVO.items():
        if any(p in t for p in palabras):
            return mot
    return "Sin motivo detectado"


def detectar_proveedores(para, cc, asunto, cuerpo):
    t = norm(f"{a_texto(para)} {a_texto(cc)} {a_texto(asunto)} {a_texto(cuerpo)}")
    return [prov for prov, pat in PATRONES_PROVEEDOR.items() if re.search(pat, t)]


def detectar_areas_texto(asunto, cuerpo):
    t = norm(f"{a_texto(asunto)} {a_texto(cuerpo)}")
    return [area for area, pat in PATRONES_AREA_TEXTO.items() if re.search(pat, t)]


def detectar_comunas_texto(asunto, cuerpo, com_regex, comunas_unicas):
    if com_regex is None:
        return []
    t = norm(f"{a_texto(asunto)} {a_texto(cuerpo)}")
    vistos = []
    for m in com_regex.findall(t):
        std = comunas_unicas[m]
        if std not in vistos:
            vistos.append(std)
    return vistos


def detectar_personas_texto(asunto, cuerpo, mapa_nombres: dict, nombre_remitente: str):
    if not mapa_nombres:
        return []
    words = [w for w in re.split(r"[^a-z]+", norm(f"{a_texto(asunto)} {a_texto(cuerpo)}")) if w]
    rem_n = norm(nombre_remitente)
    encontrados = []
    for i in range(len(words) - 1):
        bg = f"{words[i]} {words[i + 1]}"
        if bg in mapa_nombres and bg != rem_n:
            rut = mapa_nombres[bg]
            if rut not in encontrados:
                encontrados.append(rut)
    return encontrados


def clasificar_hilo(asunto: str) -> str:
    a = norm(asunto)
    if re.match(r"^(rv|fw|fwd)\s*:", a):
        return "RV:/FW: (Reenvío)"
    if re.match(r"^(re|resp)\s*:", a):
        return "RE: (Respuesta)"
    return "Nuevo"


def rango_cantidad_ruts(n: int) -> str:
    if n == 0:
        return "0 RUTs"
    if n == 1:
        return "1 RUT"
    if n <= 4:
        return "2-4 RUTs"
    return "5+ RUTs (masivo)"


def _parse_fecha_utc(serie: pd.Series) -> pd.Series:
    def _una(x):
        if vacio(x):
            return pd.NaT
        if isinstance(x, pd.Timestamp):
            return x.tz_localize("UTC") if x.tzinfo is None else x.tz_convert("UTC")
        if hasattr(x, "year") and hasattr(x, "month"):
            ts = pd.Timestamp(x)
            return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
        if isinstance(x, (int, float)) and not isinstance(x, bool):
            return pd.to_datetime(x, unit="D", origin="1899-12-30", utc=True)
        s = a_texto(x)
        if not s:
            return pd.NaT
        es_dmy = bool(re.match(r"^\d{1,2}[/-]\d{1,2}[/-]\d{2,4}", s))
        return pd.to_datetime(s, dayfirst=es_dmy, errors="coerce", utc=True)

    return pd.Series(
        pd.to_datetime([_una(x) for x in serie], errors="coerce", utc=True),
        index=serie.index,
    )


# ---------- Lectura de Registro_Correos.xlsx ----------
@st.cache_data(show_spinner="Leyendo Registro_Correos.xlsx...", max_entries=4)
def leer_correos_base(_contenido: bytes, version: str) -> pd.DataFrame:
    _ = version
    contenido = _contenido
    requeridas = ["Recibido", "De", "Para", "CC", "Asunto", "Cuerpo", "Id"]
    xl = pd.ExcelFile(io.BytesIO(contenido), engine="openpyxl")

    partes = []
    hojas_usadas = []
    filas_totales = 0

    for hoja in xl.sheet_names:
        df_h = xl.parse(hoja, keep_default_na=False)
        if df_h.empty:
            continue
        df_h.columns = [
            MAPA_COLS_CORREO.get(
                re.sub(r"\s*\(.*?\)\s*", "", str(c).strip().lower()).strip(),
                str(c).strip(),
            )
            for c in df_h.columns
        ]
        if not all(c in df_h.columns for c in requeridas):
            continue
        df_h = df_h[requeridas].copy()
        no_vacia = (
            df_h[["Recibido", "De", "Asunto", "Id"]]
            .apply(lambda col: col.map(lambda x: not vacio(x)))
            .any(axis=1)
        )
        df_h = df_h[no_vacia].copy()
        if not df_h.empty:
            filas_totales += len(df_h)
            hojas_usadas.append(hoja)
            partes.append(df_h)

    if not partes:
        raise ValueError(
            "No se encontró ninguna hoja con las columnas requeridas "
            f"({', '.join(requeridas)}). Hojas revisadas: {', '.join(xl.sheet_names)}"
        )

    df = pd.concat(partes, ignore_index=True)

    # Descarta solo duplicados reales (mismo Id + Recibido + De + Asunto)
    df["_k_id"] = df["Id"].map(a_texto)
    df["_k_rec"] = df["Recibido"].map(a_texto)
    df["_k_de"] = df["De"].map(lambda x: a_texto(x).lower())
    df["_k_asu"] = df["Asunto"].map(a_texto)

    con_id = df[df["_k_id"] != ""].drop_duplicates(
        subset=["_k_id", "_k_rec", "_k_de", "_k_asu"], keep="first"
    )
    sin_id = df[df["_k_id"] == ""]
    df = pd.concat([con_id, sin_id], ignore_index=True).drop(
        columns=["_k_id", "_k_rec", "_k_de", "_k_asu"]
    )

    ts_utc = _parse_fecha_utc(df["Recibido"])
    try:
        df["Fecha_Chile"] = ts_utc.dt.tz_convert("America/Santiago").dt.tz_localize(None)
    except Exception:
        df["Fecha_Chile"] = ts_utc.dt.tz_convert("Etc/GMT+3").dt.tz_localize(None)

    for col in ["De", "Para", "CC", "Asunto", "Cuerpo", "Id"]:
        df[col] = df[col].map(a_texto)

    df = df.sort_values("Fecha_Chile", ascending=False, na_position="last").reset_index(drop=True)
    df.attrs["filas_leidas"] = filas_totales
    df.attrs["hojas"] = hojas_usadas
    return df


def enriquecer_correos(
    df_corr_base: pd.DataFrame,
    df_bbdd: pd.DataFrame,
    df_cargos: pd.DataFrame,
    mapa_comunas: dict,
    tolerancia_dias: int = 3,
) -> pd.DataFrame:
    if df_corr_base.empty:
        return df_corr_base.copy()

    dir_rut, sup_index, mapa_nombres, comunas_unicas = construir_directorio_bbdd(
        df_bbdd, df_cargos, mapa_comunas
    )
    com_sorted = sorted(comunas_unicas.items(), key=lambda kv: -len(kv[0]))
    com_regex = re.compile(r"\b(" + "|".join(re.escape(k) for k, _ in com_sorted) + r")\b") if com_sorted else None

    df = df_corr_base.reset_index(drop=True).copy()
    df["row_id"] = range(len(df))

    # Fechas y horas de envío
    df["Dia_semana_envio"] = df["Fecha_Chile"].dt.dayofweek.map(DIAS_ES).fillna("Sin fecha")
    df["Hora_envio"] = df["Fecha_Chile"].dt.hour
    df["Hora_envio_str"] = df["Fecha_Chile"].dt.strftime("%H:%M").fillna("")
    df["Tipo_hilo"] = df["Asunto"].map(clasificar_hilo)

    rem_info = [resolver_remitente(d, sup_index) for d in df["De"]]
    df["De_correo"] = [x[0] for x in rem_info]
    df["Dominio"] = [x[1] for x in rem_info]
    df["Origen_dominio"] = ["Interno (@aerosan / @saam)" if x[2] else "Externo" for x in rem_info]
    df["Remitente_nombre"] = [x[3] for x in rem_info]
    df["RUT_Remitente_BBDD"] = [x[4] for x in rem_info]
    df["Cargo_Remitente"] = [x[5] if x[5] else "Sin cargo registrado" for x in rem_info]
    df["Grupo_Remitente"] = [x[6] if x[6] else "Sin grupo" for x in rem_info]
    df["Es_Supervisor"] = [bool(x[7]) for x in rem_info]

    # Extracciones de asunto/cuerpo
    acciones_res = [detectar_acciones(a, b) for a, b in zip(df["Asunto"], df["Cuerpo"])]
    df["Acciones_lista"] = [x[0] for x in acciones_res]
    df["Accion_principal"] = [x[1] for x in acciones_res]
    df["Servicio_correo"] = [detectar_servicio(a, b) for a, b in zip(df["Asunto"], df["Cuerpo"])]
    df["Motivo"] = [detectar_motivo(a, b) for a, b in zip(df["Asunto"], df["Cuerpo"])]

    df["Horas_servicio_lista"] = [extraer_horas_servicio(a, b) for a, b in zip(df["Asunto"], df["Cuerpo"])]
    df["Hora_servicio_principal"] = df["Horas_servicio_lista"].map(lambda l: l[0] if l else "No especificada")
    df["Franja_servicio"] = df["Hora_servicio_principal"].map(
        lambda h: "No especificada" if h == "No especificada" else franja_de_hora(h)
    )

    df["Proveedores_lista"] = [detectar_proveedores(p, cc, a, b) for p, cc, a, b in zip(df["Para"], df["CC"], df["Asunto"], df["Cuerpo"])]
    df["Comunas_texto_lista"] = [detectar_comunas_texto(a, b, com_regex, comunas_unicas) for a, b in zip(df["Asunto"], df["Cuerpo"])]
    df["Areas_texto_lista"] = [detectar_areas_texto(a, b) for a, b in zip(df["Asunto"], df["Cuerpo"])]

    # RUTs mencionados y personas (por RUT + por nombre en el cuerpo)
    df["RUTs_lista"] = [extraer_ruts(a, b) for a, b in zip(df["Asunto"], df["Cuerpo"])]
    df["Cant_RUTs"] = df["RUTs_lista"].map(len)
    df["Rango_RUTs"] = df["Cant_RUTs"].map(rango_cantidad_ruts)
    df["RUTs_txt"] = df["RUTs_lista"].map(lambda lst: ", ".join(lst))

    pers_por_texto = [
        detectar_personas_texto(a, b, mapa_nombres, rem)
        for a, b, rem in zip(df["Asunto"], df["Cuerpo"], df["Remitente_nombre"])
    ]
    df["RUTs_texto_nombre"] = pers_por_texto

    ruts_unidos_list = []
    personas_list = []
    areas_list = []
    comunas_comb_list = []
    estado_rut_list = []

    for r_exp, r_nom, a_txt, c_txt in zip(df["RUTs_lista"], pers_por_texto, df["Areas_texto_lista"], df["Comunas_texto_lista"]):
        todos_r = list(dict.fromkeys(r_exp + r_nom))
        ruts_unidos_list.append(todos_r)

        if not r_exp:
            estado_rut_list.append("Sin RUT escrito")
        elif all(r in dir_rut for r in r_exp):
            estado_rut_list.append("Todos en BBDD")
        else:
            estado_rut_list.append("Tiene RUT no en BBDD")

        pers = []
        areas_b = list(a_txt)
        coms_b = list(c_txt)
        for r in todos_r:
            info = dir_rut.get(r)
            if info:
                if info["nombre"] and info["nombre"] not in pers:
                    pers.append(info["nombre"])
                if info["area"] and info["area"] not in areas_b:
                    areas_b.append(info["area"])
                if info["comuna"] and info["comuna"] not in coms_b:
                    coms_b.append(re.sub(r"\s+\d+$", "", info["comuna"]).strip())
        personas_list.append(pers)
        areas_list.append(list(dict.fromkeys(areas_b)))
        comunas_comb_list.append(list(dict.fromkeys(coms_b)))

    df["RUTs_cruce_lista"] = ruts_unidos_list
    df["Personas_lista"] = personas_list
    df["Personas_txt"] = df["Personas_lista"].map(lambda l: ", ".join(l))
    df["Areas_lista"] = areas_list
    df["Areas_txt"] = df["Areas_lista"].map(lambda l: ", ".join(l))
    df["Comunas_lista"] = comunas_comb_list
    df["Comunas_txt"] = df["Comunas_lista"].map(lambda l: ", ".join(l))
    df["Estado_RUT_BBDD"] = estado_rut_list

    # Enriquecimiento directo contra DATA (Mod_Coordinador, tipo_cambio, proveedor, hora, servicio)
    df["Match_BBDD"] = "Sin BBDD cargada" if (df_bbdd is None or df_bbdd.empty) else "Sin match cercano"
    df["Tipo_Cambio_BBDD"] = ""
    df["Mod_Coordinador_BBDD"] = ""
    df["Proveedor_BBDD"] = ""
    df["Servicio_BBDD"] = ""
    df["Hora_BBDD"] = ""

    if df_bbdd is not None and not df_bbdd.empty:
        todos_ruts_corr = {r for lst in df["RUTs_cruce_lista"] for r in lst if r}
        if todos_ruts_corr:
            sub_b = df_bbdd[df_bbdd["rut"].isin(todos_ruts_corr)][
                ["rut", "fecha", "hora", "tipo", "proveedor", "tipo_cambio", "es_cambio", "mod_coordinador"]
            ].copy()
            if not sub_b.empty:
                exp_c = df[["row_id", "Fecha_Chile", "RUTs_cruce_lista"]].explode("RUTs_cruce_lista")
                exp_c = exp_c.rename(columns={"RUTs_cruce_lista": "rut"})
                exp_c = exp_c[exp_c["rut"].notna() & (exp_c["rut"] != "") & exp_c["Fecha_Chile"].notna()]
                if not exp_c.empty:
                    m = exp_c.merge(sub_b, on="rut", how="inner")
                    m["abs_dif"] = (m["Fecha_Chile"].dt.normalize() - m["fecha"].dt.normalize()).dt.days.abs()
                    m = m[m["abs_dif"] <= tolerancia_dias]
                    if not m.empty:
                        m = m.sort_values(["row_id", "es_cambio", "abs_dif"], ascending=[True, False, True])
                        agg_m = m.groupby("row_id", as_index=True).agg(
                            tiene_cambio=("es_cambio", "any"),
                            tipos_cambio=("tipo_cambio", lambda s: ", ".join(dict.fromkeys([x for x in s if x != "NORMAL"]))),
                            mod_coords=("mod_coordinador", lambda s: ", ".join(dict.fromkeys([x for x in s if x]))),
                            provs_b=("proveedor", lambda s: ", ".join(dict.fromkeys([x for x in s if x]))),
                            serv_b=("tipo", lambda s: s.iloc[0]),
                            hora_b=("hora", lambda s: s.dropna().iloc[0] if not s.dropna().empty else ""),
                        )
                        idx = agg_m.index
                        df.loc[idx, "Match_BBDD"] = agg_m["tiene_cambio"].map(
                            {True: "Con cambio en BBDD", False: "En BBDD (NORMAL)"}
                        ).values
                        df.loc[idx, "Tipo_Cambio_BBDD"] = [
                            tc or ("" if tiene else "NORMAL")
                            for tc, tiene in zip(agg_m["tipos_cambio"], agg_m["tiene_cambio"])
                        ]
                        df.loc[idx, "Mod_Coordinador_BBDD"] = agg_m["mod_coords"].values
                        df.loc[idx, "Proveedor_BBDD"] = agg_m["provs_b"].values
                        df.loc[idx, "Servicio_BBDD"] = agg_m["serv_b"].values
                        df.loc[idx, "Hora_BBDD"] = agg_m["hora_b"].values

    df["Servicio_efectivo"] = [
        sc if sc != "No especificado" else (sb if sb else "No especificado")
        for sc, sb in zip(df["Servicio_correo"], df["Servicio_BBDD"])
    ]
    prov_comb = []
    for p_c, p_b in zip(df["Proveedores_lista"], df["Proveedor_BBDD"]):
        pb_list = [x.strip() for x in p_b.split(",") if x.strip()] if p_b else []
        prov_comb.append(list(dict.fromkeys(p_c + pb_list)))
    df["Proveedores_comb_lista"] = prov_comb
    df["Proveedores_txt"] = df["Proveedores_comb_lista"].map(lambda l: ", ".join(l) if l else "No especificado")
    df["Horas_servicio_txt"] = df["Horas_servicio_lista"].map(lambda l: ", ".join(l))

    return df


# ---------- Clasificación en 5 flujos y turnos ----------
def _turnos_vectorizados(fechas: pd.Series) -> pd.DataFrame:
    """Asigna turno Día/Noche a cada correo (un correo de madrugada pertenece al turno noche del día anterior)."""
    h_dia = int(TURNOS["Día"][0])
    h_noche = int(TURNOS["Noche"][0])
    horas = fechas.dt.hour
    base = fechas.dt.normalize()
    un_dia = pd.Timedelta(days=1)

    if h_dia < h_noche:
        es_dia = (horas >= h_dia) & (horas < h_noche)
        t_fecha = base.where(es_dia | (horas >= h_noche), base - un_dia)
    else:
        es_dia = ~((horas >= h_noche) & (horas < h_dia))
        t_fecha = base.where(~es_dia | (horas >= h_dia), base - un_dia)

    nombre = np.where(es_dia, "Día", "Noche")
    orden = t_fecha + pd.to_timedelta(np.where(es_dia, 0, 12), unit="h")
    sin_fecha = fechas.isna()
    etiqueta = t_fecha.dt.strftime("%d-%m-%Y") + " " + pd.Series(nombre, index=fechas.index)

    return pd.DataFrame({
        "Turno_nombre": pd.Series(nombre, index=fechas.index).mask(sin_fecha, "Sin fecha"),
        "Turno_fecha": t_fecha,
        "Turno": etiqueta.mask(sin_fecha, "Sin turno"),
        "Turno_orden": orden,
    })


def clasificar_correos(df_corr: pd.DataFrame) -> pd.DataFrame:
    """Separa cada correo en: Solicitud recibida, Respuesta a supervisor, Enviado a proveedor,
    Respuesta de proveedor u Otros / Externos."""
    df = df_corr.copy()
    eq_map = {norm(k): v for k, v in EQUIPO_MOVILIDAD.items()}
    correos_propios_l = {str(c).strip().lower() for c in CORREOS_PROPIOS}
    eq_emails_l = {str(k).strip().lower() for k in EQUIPO_MOVILIDAD if "@" in str(k)}

    res = []
    for de_raw, para_raw, cc_raw, rem_raw, cargo_raw in zip(
        df["De_correo"].fillna(""), df["Para"].fillna(""), df["CC"].fillna(""),
        df["Remitente_nombre"].fillna(""), df["Cargo_Remitente"].fillna(""),
    ):
        de_lista = extraer_correos(de_raw)
        de_principal = (de_lista[0] if de_lista else de_raw).strip().lower()

        dest_filtrados = [
            c for c in extraer_correos(f"{para_raw} {cc_raw}")
            if c not in correos_propios_l and c not in eq_emails_l
        ]
        dest_externos = [c for c in dest_filtrados if not _es_correo_interno(c)]
        provs_dest = sorted({p for p in (_proveedor_de_correo(c) for c in dest_filtrados) if p})

        rem_es_interno = _es_correo_interno(de_principal)
        prov_rem = "" if rem_es_interno else _proveedor_de_correo(de_principal)
        eq_nombre, eq_razon = (
            _detectar_equipo(de_principal, rem_raw, eq_map)
            if (rem_es_interno or not de_principal) else ("", "")
        )

        if not rem_es_interno and de_principal:
            if prov_rem:
                fila = ("Respuesta de proveedor", "", "", prov_rem, [prov_rem],
                        prov_rem if rem_raw else f"{prov_rem} ({de_principal})", "Proveedor")
            else:
                fila = ("Otros / Externos", "", "", "", [], rem_raw or de_principal, "Externo / Otro")
        elif eq_nombre:
            if provs_dest or dest_externos:
                lista = provs_dest or ["Proveedor externo"]
                fila = ("Enviado a proveedor", eq_nombre, eq_razon, ", ".join(lista), lista, eq_nombre, "Equipo Movilidad")
            else:
                fila = ("Respuesta a supervisor", eq_nombre, eq_razon, "", [], eq_nombre, "Equipo Movilidad")
        elif provs_dest:
            # Alguien interno que aún no está en EQUIPO_MOVILIDAD pero escribió a un proveedor conocido
            nom = rem_raw or de_principal
            fila = ("Enviado a proveedor", nom, "Envío interno a proveedor conocido", ", ".join(provs_dest),
                    provs_dest, nom, "Equipo Movilidad (revisar)")
        else:
            fila = ("Solicitud recibida", "", "", "", [], rem_raw or de_principal, cargo_raw or "Sin cargo")
        res.append(fila)

    cols = ["Flujo_detalle", "Equipo_movilidad", "Equipo_detectado_por", "Proveedor_correo",
            "Proveedores_envio_lista", "Remitente_display", "Cargo_display"]
    for i, c in enumerate(cols):
        df[c] = [r[i] for r in res]
    df["Flujo"] = df["Flujo_detalle"]

    df = pd.concat([df, _turnos_vectorizados(df["Fecha_Chile"])], axis=1)
    accion = df["Accion_principal"].fillna("").astype(str).str.strip()
    df["Es_cambio_correo"] = accion.ne("Consulta / Otro") & accion.ne("")
    df["Minuto_envio"] = df["Fecha_Chile"].dt.hour * 60 + df["Fecha_Chile"].dt.minute

    # Texto normalizado para el buscador (se calcula una sola vez, no en cada clic)
    cols_busq = [
        "Asunto", "Cuerpo", "De_correo", "Remitente_display", "Para", "CC",
        "Proveedor_correo", "Equipo_movilidad", "Turno", "RUTs_txt", "Personas_txt",
        "Comunas_txt", "Proveedores_txt", "Areas_txt", "Mod_Coordinador_BBDD", "Motivo",
    ]
    cols_busq = [c for c in cols_busq if c in df.columns]
    df["_texto_busqueda"] = [
        norm(" ".join(vals)) for vals in df[cols_busq].fillna("").astype(str).itertuples(index=False, name=None)
    ]
    return df


@st.cache_data(show_spinner="Analizando correos (solo la primera vez)...", max_entries=6)
def preparar_correos(
    firma: str,
    tolerancia_dias: int,
    _df_corr_base: pd.DataFrame,
    _df_bbdd: pd.DataFrame,
    _df_cargos: pd.DataFrame,
    _mapa_comunas: dict,
) -> pd.DataFrame:
    """Enriquecimiento + clasificación cacheados. `firma` identifica la versión de los archivos
    cargados, así no hay que comparar los DataFrames completos en cada clic."""
    _ = firma
    df = enriquecer_correos(_df_corr_base, _df_bbdd, _df_cargos, _mapa_comunas, tolerancia_dias)
    if df.empty:
        return df
    return clasificar_correos(df)

