"""Página «Cómo se usa»: guía rápida para cualquier persona."""
import streamlit as st

SECCIONES = [
    (":material/directions_bus:", "Móviles y cambios",
     "Todo lo que hay en la BBDD: cuántos pasajeros y móviles hubo, quién pide más cambios, "
     "a qué hora y cómo van las tendencias por mes. En «Buscar registros» encuentras a una persona, un RUT o un móvil."),
    (":material/badge:", "Supervisores",
     "Elige un supervisor y ve su perfil: qué cambios pide, a qué hora, a qué personas y áreas. "
     "Abajo está el directorio con todos."),
    (":material/mail:", "Correos",
     "Los correos de movilidad: solicitudes recibidas, enviadas a proveedores y respuestas. "
     "Muestra cuáles llegaron fuera de la hora de corte y quién responde."),
    (":material/compare_arrows:", "Cruce BBDD ↔ Correos",
     "Revisa si lo que se pidió por correo quedó registrado en la BBDD, y qué personas no tienen viaje."),
    (":material/map:", "Mapa de comunas",
     "Mapa de Santiago coloreado según dónde viven los pasajeros. Haz clic en una comuna para ver la lista "
     "de direcciones donde más se busca y se deja a la gente, con buscador y filtros."),
]

PASOS = [
    ("1", "Revisa que los datos estén cargados",
     "Arriba a la derecha verás «BBDD: … registros» y «Correos: …» en azul. Si alguno aparece en rojo o gris, "
     "pulsa **Cargar Excel**."),
    ("2", "Elige la sección",
     "Usa los nombres de la barra superior (Móviles y cambios, Supervisores, Correos, Cruce, Mapa)."),
    ("3", "Ajusta los filtros de la página",
     "Debajo del título está la barra de filtros: **Período**, proveedor, área y un buscador. "
     "Afectan a toda la sección. Lo que no ves está en **Más filtros**."),
    ("4", "Filtra un gráfico en particular",
     "Cada gráfico tiene su propio buscador y su botón **Filtros**. Esos filtros cambian solo ese gráfico. "
     "Si el botón está celeste con un número, ese gráfico tiene filtros activos."),
    ("5", "Lleva los datos a Excel",
     "En **Filtros → Ver los datos en tabla** ves los números del gráfico. En las tablas grandes tienes "
     "**Descargar Excel** y **Descargar CSV**."),
]

TRUCOS = [
    "Pasa el mouse sobre una barra, un punto o una comuna del mapa para ver el número exacto.",
    "En el buscador puedes escribir varias cosas separadas por coma: «maipu, pudahuel» muestra las dos.",
    "No importa si escribes con o sin tilde ni con mayúsculas: «penalolen» encuentra «Peñalolén».",
    "Haz clic en un nombre de la leyenda para ocultarlo; doble clic para ver solo ese.",
    "En el mapa, pasa el mouse sobre una comuna para ver sus números y haz clic para ver sus direcciones.",
    "Los atajos de período («Este mes», «Últimos 7 días») se cuentan desde el último día con datos.",
    "Tus filtros se mantienen cuando cambias de sección. **Limpiar** los vuelve a dejar como al inicio.",
]

PREGUNTAS = [
    ("No veo los datos de hoy",
     "Pulsa **Actualizar datos** (arriba a la derecha). Si sigue igual, revisa que OneDrive haya terminado de "
     "sincronizar: si el archivo de correos no cambia hace más de 2 horas aparece un aviso naranja."),
    ("Sale un error de que el archivo está abierto",
     "Cierra BBDD 2024.xlsx en Excel y pulsa **Actualizar datos**."),
    ("¿Qué cuenta como «cambio»?",
     "Todo registro de la BBDD cuyo tipo de cambio no es NORMAL (por ejemplo, agregado, anulado o cambio de hora)."),
    ("¿De dónde sale el «valor del servicio» de cada comuna?",
     "De la hoja **Valor** de BBDD 2024.xlsx. Si cambias un valor ahí, guarda y pulsa **Actualizar datos**."),
    ("¿Qué significa «fuera de plazo» en Correos?",
     "Que el correo llegó después de la hora de corte (15:00 por defecto). Puedes cambiarla en Correos → "
     "Más filtros → Ajustes."),
]


def render_help_view():
    st.title("¿Cómo se usa?")
    st.caption("Guía rápida del panel. No necesitas saber nada técnico: todo se maneja con clics y filtros.")

    st.subheader("En 5 pasos")
    cols = st.columns(len(PASOS))
    for c, (n, titulo, texto) in zip(cols, PASOS):
        with c.container(border=True, key=f"card_ayuda_paso{n}", height="stretch"):
            st.markdown(f'<p class="titulo-tarjeta"><span class="paso-num">{n}</span> {titulo}</p>', unsafe_allow_html=True)
            st.markdown(texto)

    st.subheader("¿Qué hay en cada sección?")
    a, b = st.columns(2)
    for i, (icono, titulo, texto) in enumerate(SECCIONES):
        with (a if i % 2 == 0 else b).container(border=True, key=f"card_ayuda_sec{i}"):
            st.markdown(f"**{icono} {titulo}**  \n{texto}")

    a, b = st.columns(2, gap="large")
    with a:
        st.subheader("Trucos útiles")
        st.markdown("\n".join(f"- {t}" for t in TRUCOS))
    with b:
        st.subheader("Preguntas frecuentes")
        for pregunta, respuesta in PREGUNTAS:
            with st.expander(pregunta):
                st.markdown(respuesta)
