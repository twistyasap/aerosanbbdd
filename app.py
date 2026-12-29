import streamlit as st

from ui.bbdd_view import render_bbdd_view
from ui.cross_view import render_cross_view
from ui.data_bar import render_barra_datos
from ui.email_view import render_email_view
from ui.footer import render_contacto, render_footer
from ui.help_view import render_help_view
from ui.map_view import render_map_view
from ui.supervisor_view import render_supervisor_view
from ui.theme import apply_theme


st.set_page_config(
    page_title="Móviles Aerosan",
    page_icon=":material/airport_shuttle:",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def main() -> None:
    apply_theme()
    datos = render_barra_datos()

    def resumen_bbdd():
        render_bbdd_view(datos.bbdd)

    def supervisores():
        render_supervisor_view(datos.bbdd, datos.cargos)

    def correos():
        render_email_view(datos)

    def cruce():
        render_cross_view(datos)

    def mapa():
        render_map_view(datos)

    pagina = st.navigation(
        [
            st.Page(resumen_bbdd, title="Móviles y cambios", icon=":material/directions_bus:", url_path="bbdd", default=True),
            st.Page(supervisores, title="Supervisores", icon=":material/badge:", url_path="supervisores"),
            st.Page(correos, title="Correos", icon=":material/mail:", url_path="correos"),
            st.Page(cruce, title="Cruce BBDD ↔ Correos", icon=":material/compare_arrows:", url_path="cruce"),
            st.Page(mapa, title="Mapa de comunas", icon=":material/map:", url_path="mapa"),
            st.Page(render_help_view, title="Cómo se usa", icon=":material/help:", url_path="ayuda"),
        ],
        position="top",
    )
    render_contacto()
    render_footer()  # antes de run(): así aparece aunque una página se detenga con st.stop()
    pagina.run()


if __name__ == "__main__":
    main()
