"""Valor del servicio por comuna (hoja Valor de BBDD 2024.xlsx), solo como dato informativo de cada comuna."""
import pandas as pd

from data.comunas_geo import comuna_en_mapa
from utils import fmt_clp


def valores_por_comuna(tarifas: pd.DataFrame) -> dict:
    """{comuna del mapa: ["Freire $23.000", ...]} con los proveedores activos.
    Si la comuna tiene varias zonas (Puente Alto 1 y 2) se muestra cada zona."""
    if tarifas is None or tarifas.empty:
        return {}
    t = tarifas[tarifas["activo"] & tarifas["valor"].notna()].copy()
    if t.empty:
        return {}
    t["comuna_mapa"] = comuna_en_mapa(t["comuna_std"])
    t = t[t["comuna_mapa"] != ""]
    salida = {}
    for com, grp in t.groupby("comuna_mapa"):
        zonas = sorted(grp["comuna_std"].unique())
        lineas = []
        for zona in zonas:
            g = grp[grp["comuna_std"] == zona].sort_values("valor")
            txt = " · ".join(f"{p} {fmt_clp(v)}" for p, v in zip(g["proveedor"], g["valor"]))
            lineas.append(f"{zona}: {txt}" if len(zonas) > 1 else txt)
        salida[com] = lineas
    return salida
