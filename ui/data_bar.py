"""Barra superior: carga de BBDD 2024.xlsx y Registro_Correos.xlsx (reemplaza al panel izquierdo)."""
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from config import ARCHIVO_BBDD, ARCHIVO_CORREOS, HOJA_ACTIVA, HOJA_HISTORICA
from data.bbdd import cargar_bbdd_bytes, cargar_bbdd_ruta
from data.emails import leer_correos_base, preparar_correos

PERSISTIR = "session"


@dataclass
class Datos:
    bbdd: pd.DataFrame = field(default_factory=pd.DataFrame)
    cargos: pd.DataFrame = field(default_factory=pd.DataFrame)
    comunas: dict = field(default_factory=dict)
    tarifas: pd.DataFrame = field(default_factory=pd.DataFrame)  # hoja Valor: proveedor, comuna, valor
    correos_base: pd.DataFrame = field(default_factory=pd.DataFrame)
    firma_bbdd: str = ""
    firma_correos: str = ""

    def correos(self, tolerancia_dias: int = 3) -> pd.DataFrame:
        """Correos enriquecidos y clasificados (cacheado: solo se calcula cuando cambia un archivo)."""
        if self.correos_base.empty:
            return pd.DataFrame()
        return preparar_correos(
            f"{self.firma_bbdd}||{self.firma_correos}", int(tolerancia_dias),
            self.correos_base, self.bbdd, self.cargos, self.comunas,
        )


def _es_carpeta_objetivo(nombre: str) -> bool:
    n = nombre.lower()
    return ("onedrive" in n) or ("saam" in n)


@st.cache_data(ttl=60, show_spinner=False)
def buscar_correos_recientes(max_profundidad: int = 5):
    home = Path.home()
    try:
        raices = [p for p in home.iterdir() if p.is_dir() and _es_carpeta_objetivo(p.name)]
    except OSError:
        raices = []

    encontrados = []
    vistos = set()
    for raiz in raices:
        prof_base = len(raiz.parts)
        for dirpath, dirnames, filenames in os.walk(raiz, onerror=lambda _e: None):
            if len(Path(dirpath).parts) - prof_base >= max_profundidad:
                dirnames[:] = []
            for fname in filenames:
                fl = fname.lower()
                if not fl.startswith("registro_correos") or not fl.endswith(".xlsx"):
                    continue
                if fl.startswith("~$") or any(tag in fl for tag in ("viejo", "old", "respaldo")):
                    continue
                ruta = Path(dirpath) / fname
                clave = str(ruta).lower()
                if clave in vistos:
                    continue
                vistos.add(clave)
                try:
                    encontrados.append((str(ruta), ruta.stat().st_mtime))
                except OSError:
                    continue

    encontrados.sort(key=lambda x: x[1], reverse=True)
    if not encontrados:
        return None, 0.0, []
    return encontrados[0][0], encontrados[0][1], encontrados


def _ultimo_correo(df: pd.DataFrame):
    if "Fecha_Chile" in df.columns:
        f = df["Fecha_Chile"].dropna()
        if not f.empty:
            return f.max()
    return None


def _actualizar_todo():
    cargar_bbdd_ruta.clear()
    buscar_correos_recientes.clear()
    leer_correos_base.clear()
    preparar_correos.clear()


def _cargar_bbdd(datos: Datos, avisos: list):
    st.markdown("**1 · BBDD 2024.xlsx** (móviles y cambios)")
    hoja_lbl = st.radio(
        "Hoja a leer",
        [f"{HOJA_ACTIVA} · 2026 activo", f"{HOJA_HISTORICA} · 2024 a mar 2026"],
        key="hoja_bbdd_sel", horizontal=True, persist_state=PERSISTIR,
    )
    hoja = HOJA_ACTIVA if hoja_lbl.startswith(f"{HOJA_ACTIVA} ·") else HOJA_HISTORICA
    origen = st.radio("¿De dónde?", ["Carpeta de OneDrive", "Subir un archivo"], key="origen_bbdd",
                      horizontal=True, persist_state=PERSISTIR)

    if origen == "Carpeta de OneDrive":
        ruta_txt = st.text_input("Ruta del archivo", ARCHIVO_BBDD, key="ruta_bbdd", persist_state=PERSISTIR)
        ruta = Path(ruta_txt.strip().strip('"')) if ruta_txt.strip() else None
        if ruta is None or not ruta.is_file():
            avisos.append(("error", "No se encontró BBDD 2024.xlsx en la ruta indicada. Revísala en **Cargar Excel**."))
            return
        try:
            mtime = ruta.stat().st_mtime
            datos.bbdd, datos.cargos, datos.comunas, datos.tarifas = cargar_bbdd_ruta(str(ruta), mtime, hoja)
            datos.firma_bbdd = f"{ruta}|{mtime}|{hoja}"
            st.caption(f"Guardado en disco: {datetime.fromtimestamp(mtime).strftime('%d-%m-%Y %H:%M')}")
        except PermissionError:
            avisos.append(("error", "BBDD 2024.xlsx está abierto en Excel. Ciérralo y pulsa **Actualizar datos**."))
        except Exception as exc:
            avisos.append(("error", f"No se pudo leer BBDD 2024.xlsx: {exc}"))
    else:
        sub = st.file_uploader("Sube BBDD 2024.xlsx", type=["xlsx"], key="up_bbdd")
        if sub is None:
            avisos.append(("info", "Sube **BBDD 2024.xlsx** en **Cargar Excel** para ver los datos de móviles."))
            return
        try:
            version = f"{sub.name}|{sub.size}|{sub.file_id}"
            datos.bbdd, datos.cargos, datos.comunas, datos.tarifas = cargar_bbdd_bytes(sub.getvalue(), version, hoja)
            datos.firma_bbdd = f"{version}|{hoja}"
        except Exception as exc:
            avisos.append(("error", f"No se pudo leer el archivo BBDD subido: {exc}"))
            return

    if not datos.bbdd.empty:
        st.caption(f"Hoja **{hoja}**: {len(datos.bbdd):,} registros · {len(datos.cargos):,} personas en Cargos".replace(",", "."))


def _cargar_correos(datos: Datos, avisos: list, info: dict):
    st.markdown("**2 · Registro_Correos.xlsx** (correos movileschile)")
    origen = st.radio("¿De dónde?", ["Carpeta de OneDrive", "Subir un archivo"], key="origen_corr",
                      horizontal=True, persist_state=PERSISTIR)
    contenido, version, mtime = None, "", None

    if origen == "Carpeta de OneDrive":
        auto = st.checkbox("Buscar automáticamente el más reciente", value=True, key="auto_corr",
                           persist_state=PERSISTIR)
        ruta = None
        otros = []
        if auto:
            ruta_auto, _mt, otros = buscar_correos_recientes()
            if ruta_auto:
                ruta = Path(ruta_auto)
                st.caption(f"Usando: `{ruta_auto}`")
            else:
                st.caption("No se encontró ningún Registro_Correos*.xlsx en OneDrive.")
        if ruta is None:
            ruta_txt = st.text_input("Ruta del archivo", ARCHIVO_CORREOS, key="ruta_corr", persist_state=PERSISTIR)
            ruta = Path(ruta_txt.strip().strip('"')) if ruta_txt.strip() else None
        if ruta is None or not ruta.is_file():
            avisos.append(("info", "No se encontró Registro_Correos.xlsx. Indica la ruta en **Cargar Excel** para ver correos."))
            return
        try:
            mtime = ruta.stat().st_mtime
            contenido = ruta.read_bytes()
            version = f"{ruta}|{mtime}"
        except OSError as exc:
            avisos.append(("warning", f"No se pudo leer Registro_Correos.xlsx: {exc}"))
            return
        if len(otros) > 1:
            with st.expander(f"Hay {len(otros)} copias en OneDrive"):
                for p_txt, p_mt in otros:
                    st.caption(f"{datetime.fromtimestamp(p_mt).strftime('%d-%m %H:%M')} — `{p_txt}`")
    else:
        sub = st.file_uploader("Sube Registro_Correos.xlsx", type=["xlsx"], key="up_correos")
        if sub is None:
            avisos.append(("info", "Sube **Registro_Correos.xlsx** en **Cargar Excel** para ver correos."))
            return
        contenido = sub.getvalue()
        version = f"{sub.name}|{sub.size}|{sub.file_id}"

    try:
        datos.correos_base = leer_correos_base(contenido, version)
        datos.firma_correos = version
    except Exception as exc:
        avisos.append(("error", f"No se pudo leer Registro_Correos.xlsx: {exc}"))
        return

    hojas = datos.correos_base.attrs.get("hojas")
    st.caption(f"{len(datos.correos_base):,} correos".replace(",", ".")
               + (f" · hojas: {', '.join(map(str, hojas))}" if hojas else ""))
    if mtime is not None:
        dt_mod = datetime.fromtimestamp(mtime)
        st.caption(f"Guardado en disco: {dt_mod.strftime('%d-%m-%Y %H:%M')}")
        info["correos_desactualizado"] = datetime.now() - dt_mod > timedelta(hours=2)
        info["correos_guardado"] = dt_mod


def render_barra_datos() -> Datos:
    datos = Datos()
    avisos: list[tuple[str, str]] = []
    info: dict = {}

    with st.container(key="barra_datos"):
        c_marca, c_estado, c_acciones = st.columns([2.3, 5.2, 3.2], vertical_alignment="center")
        c_marca.markdown(
            '<div class="marca">Móviles Aerosan<span>Móviles, cambios y correos de movilidad</span></div>',
            unsafe_allow_html=True,
        )

        with c_acciones:
            with st.container(horizontal=True, horizontal_alignment="right", gap="small"):
                with st.popover("Cargar Excel", icon=":material/upload_file:"):
                    col_b, col_c = st.columns(2, gap="large")
                    with col_b:
                        _cargar_bbdd(datos, avisos)
                    with col_c:
                        _cargar_correos(datos, avisos, info)
                st.button("Actualizar datos", icon=":material/refresh:", on_click=_actualizar_todo,
                          help="Vuelve a leer los Excel desde el disco (úsalo si OneDrive acaba de sincronizar).")

        with c_estado:
            with st.container(horizontal=True, gap="small", vertical_alignment="center"):
                if not datos.bbdd.empty:
                    st.badge(f"BBDD: {len(datos.bbdd):,} registros".replace(",", "."), icon=":material/check_circle:", color="blue")
                else:
                    st.badge("BBDD sin cargar", icon=":material/error:", color="red")
                if not datos.correos_base.empty:
                    ult = _ultimo_correo(datos.correos_base)
                    txt = f"Correos: {len(datos.correos_base):,}".replace(",", ".")
                    if ult is not None:
                        txt += f" · último {ult.strftime('%d-%m %H:%M')}"
                    st.badge(txt, icon=":material/mail:", color="blue")
                    if info.get("correos_desactualizado"):
                        st.badge(
                            f"Archivo de correos sin cambios desde {info['correos_guardado'].strftime('%d-%m %H:%M')}",
                            icon=":material/schedule:", color="orange",
                            help="Si esperabas correos nuevos, revisa que OneDrive esté sincronizando.",
                        )
                else:
                    st.badge("Correos sin cargar", icon=":material/mail:", color="gray")

    for tipo, msg in avisos:
        if tipo == "error":
            st.error(msg, icon=":material/error:")
        elif tipo == "warning":
            st.warning(msg, icon=":material/warning:")
    return datos
