"""Contornos de las comunas de la Región Metropolitana y cruce con los nombres usados en la BBDD.

Fuente de los límites: github.com/caracena/chile-geojson (archivo 13.geojson), simplificado
y guardado en data/geo/comunas_rm.geojson para que el mapa funcione sin internet.
"""
import json
import re
from pathlib import Path

import pandas as pd
import streamlit as st

from utils import mapear_unicos, norm

ARCHIVO_GEO = Path(__file__).parent / "geo" / "comunas_rm.geojson"

# Ubicación de Aerosan (hoja lat&lon de BBDD 2024.xlsx)
AEROSAN_LAT, AEROSAN_LON = -33.41059, -70.78908

# Zonas de la BBDD / hoja Valor que pertenecen a otra comuna del mapa
_ALIAS = {
    "santiago centro": "santiago",
    "colina radio": "colina",
    "batuco": "lampa",
    "la dehesa": "lo barnechea",
    "til til": "tiltil",
    "maipu satelite": "maipu",
}


@st.cache_resource
def cargar_geojson() -> dict:
    return json.loads(ARCHIVO_GEO.read_text(encoding="utf-8"))


@st.cache_resource
def comunas_mapa() -> pd.DataFrame:
    """Una fila por comuna del mapa: nombre, provincia y punto para la etiqueta."""
    filas = [f["properties"] for f in cargar_geojson()["features"]]
    return pd.DataFrame(filas)[["nombre", "provincia", "lon", "lat"]]


@st.cache_resource
def _por_clave() -> dict:
    return {norm(n): n for n in comunas_mapa()["nombre"]}


def _a_comuna_mapa(nombre) -> str:
    n = re.sub(r"\s+", " ", norm(nombre or "")).strip()
    n = re.sub(r"\s*\d+$", "", n)  # "Puente Alto 2" -> "puente alto"
    n = _ALIAS.get(n, n)
    return _por_clave().get(n, "")


def comuna_en_mapa(s: pd.Series) -> pd.Series:
    """Nombre de la comuna del mapa para cada valor (vacío si no está en la Región Metropolitana)."""
    return mapear_unicos(s, _a_comuna_mapa)
