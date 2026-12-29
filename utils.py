import io
import re
import unicodedata
from datetime import datetime, time
from functools import lru_cache

import pandas as pd

from config import ILLEGAL_XL


@lru_cache(maxsize=300_000)
def _norm_str(s: str) -> str:
    s = s.replace("\xa0", " ").strip().lower()
    if s.isascii():
        return s
    return "".join(
        c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn"
    )


def norm(s) -> str:
    """Minúsculas sin tildes. Memoriza resultados: los mismos nombres se repiten miles de veces."""
    return _norm_str(s if isinstance(s, str) else str(s))


def vacio(x) -> bool:
    if x is None:
        return True
    if isinstance(x, str):
        return not x.strip()
    try:
        return bool(pd.isna(x))
    except (TypeError, ValueError):
        return False


def a_texto(x) -> str:
    return "" if vacio(x) else re.sub(r"\s+", " ", str(x).replace("\xa0", " ")).strip()


def a_hora(x):
    if vacio(x):
        return None
    if isinstance(x, (datetime, time)):
        return x.strftime("%H:%M")
    if isinstance(x, (int, float)):
        minutos = round((float(x) % 1) * 1440)
        return f"{(minutos // 60) % 24:02d}:{minutos % 60:02d}"
    s = str(x).strip()
    m_dt = re.search(r"(\d{1,2}):(\d{2})", s)
    if m_dt:
        return f"{int(m_dt.group(1)):02d}:{m_dt.group(2)}"
    m_h = re.match(r"^(\d{1,2})[.hH](\d{2})", s)
    if m_h:
        return f"{int(m_h.group(1)):02d}:{m_h.group(2)}"
    return s[:5]


def mapear_unicos(s: pd.Series, func) -> pd.Series:
    """Aplica `func` una sola vez por valor distinto (la BBDD repite mucho los mismos textos)."""
    cache = {}
    out = []
    for x in s.tolist():
        try:
            out.append(cache[x])
        except KeyError:
            v = func(x)
            cache[x] = v
            out.append(v)
        except TypeError:  # valor no hashable
            out.append(func(x))
    return pd.Series(out, index=s.index)


_ESPACIOS = re.compile(r"\s+")
_NULOS_TXT = {"nan", "None", "NaT"}


def limpiar_serie(s: pd.Series, upper: bool = True, vacio_txt: str = "") -> pd.Series:
    def _limpiar(x):
        if x is None or (isinstance(x, float) and x != x):
            t = ""
        else:
            t = _ESPACIOS.sub(" ", str(x).replace("\xa0", " ")).strip()
            if t in _NULOS_TXT:
                t = ""
        if upper:
            t = t.upper()
        return t or vacio_txt

    return mapear_unicos(s, _limpiar)


def limpiar_rut_simple(x: str) -> str:
    return re.sub(r"[.\s]", "", str(x)).upper().strip()


def fmt_clp(valor: float) -> str:
    return f"${valor:,.0f}".replace(",", ".")


def a_excel_bytes(df: pd.DataFrame) -> bytes:
    df_out = df.copy()
    for col in df_out.columns:
        if df_out[col].dtype == object or pd.api.types.is_string_dtype(df_out[col]):
            df_out[col] = df_out[col].map(
                lambda x: ILLEGAL_XL.sub("", x) if isinstance(x, str) else x
            )
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df_out.to_excel(writer, index=False, sheet_name="Datos")
    return buffer.getvalue()
