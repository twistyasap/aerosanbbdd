import io
import re
from contextlib import contextmanager
from datetime import date, datetime

import openpyxl
import pandas as pd
import streamlit as st

try:  # Lector en Rust: ~8x más rápido que openpyxl para BBDD 2024.xlsx
    from python_calamine import CalamineWorkbook
except ImportError:  # pragma: no cover - si no está instalado se usa openpyxl
    CalamineWorkbook = None

from config import (
    COLS_DATA,
    COORDINADORES_EXCLUIDOS,
    DIAS_ES,
    MAPA_COORD,
    MAPA_PROV,
    OBS_GENERICOS,
    PROVEEDORES_EXCLUIDOS,
)
from utils import a_hora, a_texto, limpiar_rut_simple, limpiar_serie, mapear_unicos, norm


def clave_col_data(h):
    h = norm(h).replace(" ", "_")
    mapa = {
        "movil": "movil",
        "rut": "rut",
        "nombre": "nombre",
        "telefono": "telefono",
        "area": "area",
        "direccion": "direccion",
        "comuna": "comuna",
        "fecha": "fecha",
        "hora": "hora",
        "tipo": "tipo",
        "proveedor": "proveedor",
        "observaciones": "observaciones",
        "columna1": "tipo_cambio",
        "coordinador": "coordinador",
        "mod_coordinador": "mod_coordinador",
        "tipologia": "tipologia",
        "fuera_de_rango": "fuera_rango",
    }
    return mapa.get(h)


def _celda(v):
    """Deja las celdas de calamine igual que las de openpyxl (vacías = None, 12.0 = 12)."""
    if v == "":
        return None
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, date) and not isinstance(v, datetime):
        return datetime(v.year, v.month, v.day)  # openpyxl entrega fecha-hora, no fecha sola
    return v


class _LibroCalamine:
    def __init__(self, fuente):
        if isinstance(fuente, (bytes, bytearray)):
            fuente = io.BytesIO(fuente)
        self._wb = CalamineWorkbook.from_object(fuente)
        self.sheetnames = list(self._wb.sheet_names)

    def filas(self, hoja: str, min_row: int = 1, max_col: int | None = None):
        datos = self._wb.get_sheet_by_name(hoja).to_python(skip_empty_area=False)
        for fila in datos[min_row - 1:]:
            if max_col is not None:
                fila = fila[:max_col]
            yield tuple(_celda(v) for v in fila)


class _LibroOpenpyxl:
    def __init__(self, fuente):
        self._wb = openpyxl.load_workbook(fuente, read_only=True, data_only=True)
        self.sheetnames = self._wb.sheetnames

    def filas(self, hoja: str, min_row: int = 1, max_col: int | None = None):
        return self._wb[hoja].iter_rows(min_row=min_row, max_col=max_col, values_only=True)

    def close(self):
        self._wb.close()


@contextmanager
def _abrir_libro(fuente):
    libro = None
    if CalamineWorkbook is not None:
        try:
            libro = _LibroCalamine(fuente)
        except Exception:
            libro = None
            if hasattr(fuente, "seek"):
                fuente.seek(0)
    if libro is None:
        libro = _LibroOpenpyxl(fuente)
    try:
        yield libro
    finally:
        if hasattr(libro, "close"):
            libro.close()


def _leer_bbdd_completa(fuente, hoja_objetivo: str):
    with _abrir_libro(fuente) as wb:
        if hoja_objetivo not in wb.sheetnames:
            raise ValueError(
                f"No existe la hoja '{hoja_objetivo}'. Hojas encontradas: {', '.join(wb.sheetnames)}"
            )

        # 1. Consolidado_Comunas
        mapa_comunas = {}
        if "Consolidado_Comunas" in wb.sheetnames:
            for row in wb.filas("Consolidado_Comunas", min_row=2, max_col=2):
                if row and row[0] is not None and row[1] is not None:
                    estandar = a_texto(row[1])
                    if estandar:
                        mapa_comunas[norm(row[0])] = estandar

        # 2. Valor (tarifas referenciales)
        mapa_valores = {}
        filas_tarifas = []  # lista completa de precios (incluye comunas sin precio) para el mapa
        if "Valor" in wb.sheetnames:
            for row in wb.filas("Valor", min_row=2, max_col=3):
                if not row or len(row) < 2 or row[0] is None or row[1] is None:
                    continue
                com_std = a_texto(mapa_comunas.get(norm(row[1]), a_texto(row[1])))
                try:
                    v_num = float(row[2]) if len(row) >= 3 and row[2] not in (None, "") else None
                except (TypeError, ValueError):
                    v_num = None
                filas_tarifas.append([a_texto(row[0]), a_texto(row[1]), com_std, v_num])
                if v_num is not None:
                    mapa_valores[(norm(row[0]), norm(com_std))] = v_num
        df_tarifas = pd.DataFrame(filas_tarifas, columns=["proveedor", "comuna", "comuna_std", "valor"])

        # 3. Cargos (evita choque de columnas duplicadas leyendo por índice)
        df_cargos = pd.DataFrame(columns=["rut", "nombre_completo", "grupo", "cargo"])
        if "Cargos" in wb.sheetnames:
            it_cg = wb.filas("Cargos")
            hdr_cg = next(it_cg, None)
            if hdr_cg:
                idx_cg = {}
                for i, h in enumerate(hdr_cg):
                    if h is None:
                        continue
                    hn = norm(h)
                    if hn in ("identificador", "nombre", "apellidos", "grupo", "cargo") and hn not in idx_cg:
                        idx_cg[hn] = i
                if "identificador" in idx_cg:
                    filas_cg = []
                    for row in it_cg:
                        if not row:
                            continue
                        n = len(row)

                        def _g(k):
                            pos = idx_cg.get(k)
                            return row[pos] if pos is not None and pos < n else None

                        rut_v = limpiar_rut_simple(a_texto(_g("identificador")))
                        if not rut_v:
                            continue
                        nom_c = f"{a_texto(_g('nombre'))} {a_texto(_g('apellidos'))}".strip().title()
                        filas_cg.append([rut_v, nom_c, a_texto(_g("grupo")), a_texto(_g("cargo"))])
                    df_cargos = pd.DataFrame(
                        filas_cg, columns=["rut", "nombre_completo", "grupo", "cargo"]
                    ).drop_duplicates(subset=["rut"], keep="first")

        # 4. Hoja principal (DATA o DATA Prueba)
        it = iter(wb.filas(hoja_objetivo))
        header = next(it, None)
        if not header:
            raise ValueError(f"La hoja '{hoja_objetivo}' está vacía.")

        header_idx = {}
        for idx, val in enumerate(header):
            if val is None:
                continue
            clave = clave_col_data(val)
            if clave and clave not in header_idx:
                header_idx[clave] = idx

        faltan = [c for c in ("fecha", "movil", "rut") if c not in header_idx]
        if faltan:
            raise ValueError(
                f"En la hoja '{hoja_objetivo}' faltan columnas clave: {', '.join(faltan)}."
            )

        claves = list(header_idx.keys())
        indices = [header_idx[k] for k in claves]
        max_idx = max(indices)

        filas = []
        for row in it:
            if not row:
                continue
            n = len(row)
            vals = [row[i] if i < n else None for i in indices] if n <= max_idx else [row[i] for i in indices]
            if any(v is not None and str(v).strip() != "" for v in vals):
                filas.append(vals)

        df = pd.DataFrame(filas, columns=claves)
        for c in COLS_DATA:
            if c not in df.columns:
                df[c] = ""
        df = df[COLS_DATA]
        return df, mapa_comunas, mapa_valores, df_cargos, df_tarifas


def _canon_lookup(s: pd.Series, mapa: dict, fallback_empty: str) -> pd.Series:
    def _conv(x):
        t = a_texto(x)
        if not t:
            return fallback_empty
        return mapa.get(norm(t), t)

    return mapear_unicos(s, _conv)


def preparar_bbdd(df_raw: pd.DataFrame, mapa_comunas: dict, mapa_valores: dict) -> pd.DataFrame:
    df = df_raw.copy()
    try:
        df["fecha"] = pd.to_datetime(df["fecha"], format="mixed", dayfirst=True, errors="coerce")
    except TypeError:
        df["fecha"] = pd.to_datetime(df["fecha"], dayfirst=True, errors="coerce")
    df = df[df["fecha"].notna()].copy()

    df["anio"] = df["fecha"].dt.year
    df["mes"] = df["fecha"].dt.to_period("M").astype(str)
    df["dia_semana"] = df["fecha"].dt.dayofweek.map(DIAS_ES)
    df["fecha_str"] = df["fecha"].dt.strftime("%Y-%m-%d")

    df["hora"] = mapear_unicos(df["hora"], a_hora)
    df["hora_h"] = pd.to_numeric(df["hora"].str[:2], errors="coerce")

    df["movil"] = limpiar_serie(df["movil"], upper=True).str.replace(r"\.0$", "", regex=True)
    df["rut"] = limpiar_serie(df["rut"], upper=True).str.replace(r"[.\s]", "", regex=True)
    df["nombre"] = limpiar_serie(df["nombre"], upper=False).str.title()
    df["telefono"] = limpiar_serie(df["telefono"], upper=False).str.replace(r"\.0$", "", regex=True)
    df["direccion"] = limpiar_serie(df["direccion"], upper=False)

    df["area"] = limpiar_serie(df["area"], upper=True, vacio_txt="SIN AREA")
    df["tipo"] = limpiar_serie(df["tipo"], upper=False, vacio_txt="Sin Tipo").str.title()
    df["proveedor"] = _canon_lookup(df["proveedor"], MAPA_PROV, "Sin proveedor")
    df["coordinador"] = _canon_lookup(df["coordinador"], MAPA_COORD, "Sin coordinador")
    df["mod_coordinador"] = _canon_lookup(df["mod_coordinador"], MAPA_COORD, "")
    df["tipologia"] = limpiar_serie(df["tipologia"], upper=False, vacio_txt="Sin Tipología").str.title()

    # Excluye proveedores inactivos (Aeromart, MDos / M2) desde el origen para BBDD, Correos y Cruce
    if PROVEEDORES_EXCLUIDOS:
        provs_exc = {norm(x) for x in PROVEEDORES_EXCLUIDOS}
        provs_exc_compact = {re.sub(r"[\s.-]+", "", p) for p in provs_exc if p}
        df = df[
            ~mapear_unicos(
                df["proveedor"],
                lambda x: norm(x) in provs_exc or re.sub(r"[\s.-]+", "", norm(x)) in provs_exc_compact,
            ).astype(bool)
        ].copy()

    # Oculta a Alex M. desde el origen sin borrar los viajes de los pasajeros
    if COORDINADORES_EXCLUIDOS:
        coords_exc = {norm(x).rstrip(".") for x in COORDINADORES_EXCLUIDOS}
        def _es_exc(x):
            return norm(x).rstrip(".") in coords_exc

        df["coordinador"] = df["coordinador"].mask(mapear_unicos(df["coordinador"], _es_exc).astype(bool), "")
        df["mod_coordinador"] = df["mod_coordinador"].mask(mapear_unicos(df["mod_coordinador"], _es_exc).astype(bool), "")

    df["tipo_cambio"] = limpiar_serie(df["tipo_cambio"], upper=True, vacio_txt="NORMAL")
    df["es_cambio"] = df["tipo_cambio"] != "NORMAL"
    df["es_anulado"] = df["tipo_cambio"] == "ANULADO"

    df["observaciones"] = (
        limpiar_serie(df["observaciones"], upper=True)
        .replace({"BENAJMIN BORDONES": "BENJAMIN BORDONES"})
    )
    df["solicitante_obs"] = df["observaciones"].replace("", "SIN SOLICITANTE / OBS")

    com_clean = limpiar_serie(df["comuna"], upper=False, vacio_txt="Sin Comuna")
    df["comuna_std"] = mapear_unicos(com_clean, lambda c: mapa_comunas.get(norm(c), c.title()))
    df["valor_ref"] = [
        mapa_valores.get((norm(p), norm(c)))
        for p, c in zip(df["proveedor"], df["comuna_std"])
    ]
    df["id_viaje"] = (
        df["fecha_str"]
        + "|" + df["hora"].fillna("")
        + "|" + df["tipo"]
        + "|" + df["proveedor"]
        + "|" + df["movil"]
    )
    return df.reset_index(drop=True)


@st.cache_data(show_spinner="Cargando BBDD 2024.xlsx (solo tarda unos segundos la primera vez)...", max_entries=4)
def cargar_bbdd_ruta(ruta_str: str, _mtime: float, hoja: str):
    _ = _mtime
    df_raw, map_com, map_val, df_cargos, df_tar = _leer_bbdd_completa(ruta_str, hoja)
    return preparar_bbdd(df_raw, map_com, map_val), df_cargos, map_com, preparar_tarifas(df_tar)


@st.cache_data(show_spinner="Leyendo archivo BBDD subido...", max_entries=3)
def cargar_bbdd_bytes(_contenido: bytes, version: str, hoja: str):
    """`version` identifica el archivo subido; así no se compara el contenido completo en cada clic."""
    _ = version
    df_raw, map_com, map_val, df_cargos, df_tar = _leer_bbdd_completa(io.BytesIO(_contenido), hoja)
    return preparar_bbdd(df_raw, map_com, map_val), df_cargos, map_com, preparar_tarifas(df_tar)


def _es_proveedor_excluido(nombre: str) -> bool:
    exc = {norm(x) for x in PROVEEDORES_EXCLUIDOS}
    n = norm(nombre)
    return n in exc or re.sub(r"[\s.-]+", "", n) in {re.sub(r"[\s.-]+", "", e) for e in exc}


def preparar_tarifas(df_tar: pd.DataFrame) -> pd.DataFrame:
    """Lista de precios de la hoja Valor con el mismo nombre de proveedor que en DATA.
    `activo` = False para proveedores inactivos (config.PROVEEDORES_EXCLUIDOS)."""
    if df_tar.empty:
        return df_tar.assign(activo=pd.Series(dtype=bool))
    d = df_tar.copy()
    d["proveedor"] = _canon_lookup(d["proveedor"], MAPA_PROV, "Sin proveedor")
    d["activo"] = ~d["proveedor"].map(_es_proveedor_excluido).astype(bool)
    d["comuna"] = d["comuna"].str.replace("\xa0", " ").str.strip()
    d["comuna_std"] = d["comuna_std"].str.replace("\xa0", " ").str.strip()
    return d.drop_duplicates(subset=["proveedor", "comuna_std"], keep="first").reset_index(drop=True)


# ---------- Directorio de personas, supervisores y comunas ----------
def _valor_mas_frecuente(df: pd.DataFrame, col: str) -> dict:
    """Valor más repetido de `col` para cada RUT (versión vectorizada, sin lambdas por grupo)."""
    conteo = df.groupby(["rut", col], sort=False).size().reset_index(name="_n")
    conteo = conteo.sort_values(["rut", "_n"], ascending=[True, False], kind="stable")
    return conteo.drop_duplicates("rut").set_index("rut")[col].to_dict()


def construir_directorio_bbdd(df_bbdd: pd.DataFrame, df_cargos: pd.DataFrame, mapa_comunas: dict):
    dir_rut = {}
    if df_cargos is not None and not df_cargos.empty:
        for r in df_cargos.itertuples(index=False):
            if not r.rut:
                continue
            dir_rut[r.rut] = {
                "rut": r.rut,
                "nombre": a_texto(r.nombre_completo).title(),
                "cargo": a_texto(r.cargo),
                "grupo": a_texto(r.grupo),
                "area": "",
                "comuna": "",
                "es_supervisor": bool(re.search(r"superv|jefe|coord|encarg|lider|planific", norm(r.cargo))),
            }

    nom_counts = {}
    obs_freq = set()
    if df_bbdd is not None and not df_bbdd.empty:
        con_rut = df_bbdd[df_bbdd["rut"] != ""]
        if not con_rut.empty:
            nom_counts = con_rut.groupby("rut").size().to_dict()
            freq_area = _valor_mas_frecuente(con_rut, "area")
            freq_com = _valor_mas_frecuente(con_rut, "comuna_std")
            freq_nom = _valor_mas_frecuente(con_rut, "nombre")
            for rut, area in freq_area.items():
                if rut in dir_rut:
                    dir_rut[rut]["area"] = area
                    dir_rut[rut]["comuna"] = freq_com.get(rut, "")
                    if not dir_rut[rut]["nombre"]:
                        dir_rut[rut]["nombre"] = freq_nom.get(rut, "").title()
                else:
                    dir_rut[rut] = {
                        "rut": rut,
                        "nombre": freq_nom.get(rut, "").title(),
                        "cargo": "",
                        "grupo": "",
                        "area": area,
                        "comuna": freq_com.get(rut, ""),
                        "es_supervisor": False,
                    }
        vc_obs = df_bbdd.loc[df_bbdd["es_cambio"] & (df_bbdd["observaciones"] != ""), "observaciones"].value_counts()
        ign_norm = {norm(x) for x in OBS_GENERICOS}
        obs_freq = {norm(k) for k, v in vc_obs.items() if v >= 3 and norm(k) not in ign_norm}

    sup_index = []
    for info in sorted(dir_rut.values(), key=lambda x: (not x["es_supervisor"], x["nombre"])):
        orig_toks = [t for t in info["nombre"].split() if len(t) >= 2]
        toks_n = [norm(t) for t in orig_toks]
        if len(toks_n) < 2:
            continue
        if len(toks_n) >= 3:
            p_nom_n, p_ape_n, s_ape_n = toks_n[0], toks_n[-2], toks_n[-1]
            nom_corto = f"{orig_toks[0].title()} {orig_toks[-2].title()}"
            ini_ape_ini2 = f"{p_nom_n[0]}{p_ape_n}{s_ape_n[0]}"
        else:
            p_nom_n, p_ape_n = toks_n[0], toks_n[1]
            nom_corto = f"{orig_toks[0].title()} {orig_toks[1].title()}"
            ini_ape_ini2 = ""

        if f"{p_nom_n} {p_ape_n}" in obs_freq or norm(info["nombre"]) in obs_freq:
            info["es_supervisor"] = True

        sup_index.append({
            "rut": info["rut"],
            "nombre": info["nombre"],
            "nombre_corto": nom_corto,
            "cargo": info["cargo"],
            "grupo": info["grupo"],
            "area": info["area"],
            "es_supervisor": info["es_supervisor"],
            "p_nom": p_nom_n,
            "p_ape": p_ape_n,
            "ini_ape": f"{p_nom_n[0]}{p_ape_n}",
            "ini_ape_ini2": ini_ape_ini2,
            "nom_ape": f"{p_nom_n}{p_ape_n}",
            "ape_ini": f"{p_ape_n}{p_nom_n[0]}",
        })

    # Mapa de nombres (2 palabras: nombre + apellido) para correos que NO escriben RUT
    mapa_nombres = {}
    for rut, info in sorted(dir_rut.items(), key=lambda kv: -nom_counts.get(kv[0], 0)):
        toks = [t for t in norm(info["nombre"]).split() if len(t) >= 2]
        if len(toks) >= 2:
            short = f"{toks[0]} {toks[-2] if len(toks) >= 3 else toks[1]}"
            mapa_nombres.setdefault(short, rut)
            mapa_nombres.setdefault(" ".join(toks), rut)

    # Comunas limpias para detección en texto (sin 'No Aplica' ni sufijos numéricos)
    comunas_unicas = {}
    for e in (mapa_comunas or {}).values():
        c_clean = re.sub(r"\s+\d+$", "", a_texto(e)).strip()
        cn = norm(c_clean)
        if cn in ("no aplica", "", "aerosan", "sin comuna") or len(cn) < 4:
            continue
        comunas_unicas.setdefault(cn, c_clean.title())

    return dir_rut, sup_index, mapa_nombres, comunas_unicas