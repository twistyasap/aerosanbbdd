"""Marca de agua del creador: pie fijo, centrado abajo, en todas las secciones."""
from urllib.parse import quote

import streamlit as st

CREADOR = "Matías Moya"
ENLACES = [
    ("Portafolio", "https://matiasmoya.vercel.app/",
     '<path d="M12 12a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9Zm0 2.25c-3.3 0-9 1.65-9 4.95V21h18v-1.8c0-3.3-5.7-4.95-9-4.95Z"/>'),
    ("LinkedIn", "https://www.linkedin.com/in/matiascristobal/",
     '<path d="M20.45 20.45h-3.56v-5.57c0-1.33-.02-3.04-1.85-3.04-1.85 0-2.14 1.45-2.14 2.94v5.67H9.35V9h3.41v1.56h.05c.48-.9 1.64-1.85 3.37-1.85 3.6 0 4.27 2.37 4.27 5.46v6.28ZM5.34 7.43a2.06 2.06 0 1 1 0-4.13 2.06 2.06 0 0 1 0 4.13ZM7.12 20.45H3.56V9h3.56v11.45ZM22.22 0H1.77C.79 0 0 .77 0 1.73v20.54C0 23.23.79 24 1.77 24h20.45c.98 0 1.78-.77 1.78-1.73V1.73C24 .77 23.2 0 22.22 0Z"/>'),
    ("Discord", "https://discord.com/users/449951889845649408",
     '<path d="M20.32 4.37A19.8 19.8 0 0 0 15.4 2.85a.07.07 0 0 0-.08.04c-.21.38-.45.87-.61 1.25a18.3 18.3 0 0 0-5.49 0 12.6 12.6 0 0 0-.62-1.25.08.08 0 0 0-.08-.04 19.7 19.7 0 0 0-4.92 1.52.07.07 0 0 0-.03.03C.53 9.05-.32 13.58.1 18.06a.08.08 0 0 0 .03.06 19.9 19.9 0 0 0 6 3.03.08.08 0 0 0 .08-.03c.46-.63.87-1.3 1.23-1.99a.08.08 0 0 0-.04-.11 13.1 13.1 0 0 1-1.87-.89.08.08 0 0 1-.01-.13l.37-.29a.07.07 0 0 1 .08-.01c3.93 1.79 8.18 1.79 12.06 0a.07.07 0 0 1 .08.01l.37.29a.08.08 0 0 1-.01.13c-.6.35-1.22.65-1.87.89a.08.08 0 0 0-.04.11c.36.7.77 1.36 1.23 1.99a.08.08 0 0 0 .08.03 19.8 19.8 0 0 0 6-3.03.08.08 0 0 0 .03-.06c.5-5.18-.84-9.67-3.55-13.66a.06.06 0 0 0-.03-.03ZM8.02 15.33c-1.18 0-2.16-1.09-2.16-2.42s.96-2.42 2.16-2.42c1.21 0 2.18 1.1 2.16 2.42 0 1.33-.96 2.42-2.16 2.42Zm7.97 0c-1.18 0-2.15-1.09-2.15-2.42s.95-2.42 2.15-2.42c1.21 0 2.18 1.1 2.16 2.42 0 1.33-.95 2.42-2.16 2.42Z"/>'),
]


def _mascara(path: str) -> str:
    svg = f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'>{path.replace(chr(34), chr(39))}</svg>"
    return "url(\"data:image/svg+xml," + quote(svg, safe="/:=' ") + "\")"


def css_iconos() -> str:
    """Íconos como máscaras CSS (st.html no permite <svg>); toman el color del texto. Se cargan con el tema."""
    return "".join(
        f".nav-ico-{i}{{-webkit-mask:{_mascara(path)} center/contain no-repeat;"
        f"mask:{_mascara(path)} center/contain no-repeat;}}"
        for i, (_n, _u, path) in enumerate(ENLACES)
    )


def render_contacto() -> None:
    """Íconos pequeños de contacto, fijos arriba a la derecha dentro del navbar principal."""
    enlaces = "".join(
        f'<a href="{url}" target="_blank" rel="noopener noreferrer" title="{nombre} de {CREADOR}" '
        f'aria-label="{nombre} de {CREADOR}"><span class="nav-ico nav-ico-{i}"></span></a>'
        for i, (nombre, url, _p) in enumerate(ENLACES)
    )
    st.html(f'<div class="nav-contacto">{enlaces}</div>')


def render_footer() -> None:
    """Marca de agua: creador al centro, abajo."""
    st.html(
        '<div class="pie-creador"><span class="pie-logo" aria-hidden="true">MM</span>'
        f'<span class="pie-texto">Desarrollado por <b>{CREADOR}</b></span></div>'
    )
