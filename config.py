from datetime import time
import re

# ============ CONFIGURA AQUÍ ============
ARCHIVO_BBDD = r"C:\Users\mmoyav\SAAM S.A\MOVIL_AEROSAN - 2024\BBDD 2024.xlsx"
ARCHIVO_CORREOS = r"C:\Users\mmoyav\SAAM S.A\MOVIL_AEROSAN - 2024\Registro_Correos.xlsx"

MI_CORREO = "mmoyav@aerosan.com"
CORREO_GRUPO = "movileschile@aerosan.com"
CORREOS_PROPIOS = {MI_CORREO, CORREO_GRUPO}
DOMINIOS_INTERNOS = ("aerosan.com", "saam.com", "saam.cl")

# Equipo de movilidad (intermediarios): correo exacto -> nombre a mostrar.
# Cuando tengas el correo exacto de Neylimar, descomenta la línea y ponlo aquí.
EQUIPO_MOVILIDAD = {
    "mmoyav@aerosan.com": "Matías Moya",
    "pnunezd@aerosan.com": "Paloma Núñez Durán",
    # "correo_de_neylimar@aerosan.com": "Neylimar A.",
}

# Respaldo automático por nombre o prefijo de correo (útil mientras falta el correo de Neylimar)
EQUIPO_MOVILIDAD_POR_NOMBRE = {
    "paloma n": "Paloma Núñez Durán",
    "pnunez": "Paloma Núñez Durán",
    "neylimar": "Neylimar A.",
    "neilimar": "Neylimar A.",
    "matias m": "Matías Moya",
    "mmoyav": "Matías Moya",
}

# Proveedores activos reconocidos por trozos del correo electrónico (solo City Trans, Freire y R&R)
PROVEEDORES_CORREO = {
    "Freire": ("freire", "turismofreire"),
    "City Trans": ("city-trans", "citytrans", "city.trans"),
    "R&R": ("ryr", "rrtransporte", "r-r", "r&r"),
}

# Horarios de turno (hora de inicio en formato 24 h). Ajústalos si tus turnos parten a otra hora.
TURNOS = {
    "Día": (7, 19),
    "Noche": (19, 7),
}

# Elementos que NO deben mostrarse en la vista BBDD (no modifica el Excel original)
PROVEEDORES_EXCLUIDOS = ("aeromart", "mdos", "m2", "m dos")
COORDINADORES_EXCLUIDOS = ("alex m", "alex m.")

# Si algún supervisor usa un correo distinto a inicial+apellido (ej. "pali@aerosan.com"),
# agrégalo aquí: "prefijo_o_correo": "Nombre Apellido"
ALIAS_SUPERVISORES = {
    "mmoyav@aerosan.com": "Matías Moya",
    "pnunezd@aerosan.com": "Paloma Núñez Durán",
}

HORA_CORTE_DEFAULT = time(15, 0)

# Acciones (se detectan de forma INDEPENDIENTE a Zarpe/Recogida)
REGLAS_ACCION = {
    "Anulación": ["anular", "anulacion", "cancelar", "cancelacion", "dar de baja", "bajar de", "bajar a", "eliminar", "no va", "no requiere"],
    "Agregado": ["agregar", "agregado", "incluir", "inclusion", "sumar", "añadir", "incorporar", "nuevo ingreso", "ingreso extra"],
    "Cambio de domicilio": ["cambio de domicilio", "cambio domicilio", "nueva direccion", "otra direccion", "modificar direccion", "cambiar direccion"],
    "Cambio de hora": ["cambio de hora", "cambio hora", "cambiar hora", "adelantar", "atrasar", "retrasar", "correr hora", "nuevo horario"],
    "Reemplazo": ["reemplazar", "reemplazo", "cambio de persona", "en lugar de", "por otro colaborador"],
    "Urgencia": ["urgencia", "urgente", "emergencia", "de ultimo minuto", "ultimo minuto", "fuera de hora", "fuera de plazo"],
    "Modificación / Cambio": ["cambio", "cambiar", "modificar", "modificacion", "actualizar", "actualizacion", "correccion", "corregir", "reagendar", "reprogramar"],
}

REGLAS_MOTIVO = {
    "Horas extras": ["hora extra", "horas extras", "hhee", "he ", "extension de turno", "extiende turno", "sobretiempo", "apoyo turno"],
    "Licencia / Médico": ["licencia", "medico", "medica", "enfermo", "enferma", "reposo", "urgencia medica", "consulta medica", "permiso medico"],
    "Ausencia / No se presenta": ["no se presenta", "ausencia", "ausente", "inasistencia", "falto", "no llego", "no asistio", "no vino", "se retiro antes"],
    "Cambio de turno": ["cambio de turno", "rotacion", "cubre turno", "cubrir turno", "turno noche", "turno dia", "turno tarde"],
    "Vuelo / Demora": ["vuelo", "demora", "atraso de vuelo", "retraso vuelo", "itinerario", "eta", "etd", "avianca", "latam", "carga retrasada"],
    "Emergencia / Personal": ["motivo personal", "tema personal", "emergencia familiar", "problema personal", "permiso personal", "calamidad"],
    "Error de planilla": ["error de planilla", "no aparecio", "no aparece", "se omitio", "faltaba en", "error en ruta", "duplicado", "mal cargado"],
}

PATRONES_PROVEEDOR = {
    "Freire": r"\bfreire\b",
    "R&R": r"\br\s*&\s*r\b|\brr\s*transporte|\bryr\b",
    "City Trans": r"\bcity\s*trans\b|\bcitytrans\b",
    # "Transvip": r"\btransvip\b",  # Desactivado: solo se trabaja con City Trans, Freire y R&R
}

PATRONES_AREA_TEXTO = {
    "EXP": r"\b(exp|expo|exportacion|exportaciones|perecible|perecibles|carga general)\b",
    "IMP": r"\b(imp|impo|importacion|importaciones)\b",
    "AVI": r"\b(avi|avianca)\b",
    "SEG": r"\b(seg|segtec|seguridad)\b",
    "MTTO EXP": r"\b(mtto|mantenimiento|infraestructura)\b",
    "ADM": r"\b(adm|administracion|rrhh|personas)\b",
    "COMERCIAL": r"\b(comercial|customer)\b",
    "HSE": r"\b(hse|prevencion|sst)\b",
    "SGI": r"\b(sgi|calidad)\b",
}
# ========================================

HOJA_ACTIVA = "DATA"
HOJA_HISTORICA = "DATA Prueba"
COLS_DATA = [
    "movil", "rut", "nombre", "telefono", "area", "direccion", "comuna",
    "fecha", "hora", "tipo", "proveedor", "observaciones", "tipo_cambio",
    "coordinador", "mod_coordinador", "tipologia", "fuera_rango",
]
DIAS_ES = {
    0: "Lunes", 1: "Martes", 2: "Miércoles", 3: "Jueves",
    4: "Viernes", 5: "Sábado", 6: "Domingo",
}
ORDEN_DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
MAPA_PROV = {
    "freire": "Freire",
    "r&r": "R&R",
    "city trans": "City Trans",
}
MAPA_COORD = {
    "paloma n.": "Paloma N.",
    "neilimar a.": "Neylimar A.",
    "neylimar a.": "Neylimar A.",
    "matias m.": "Matias M.",
    "cynthia zavala": "Cynthia Zavala",
    "proveedor": "Proveedor",
}
MAPA_COLS_CORREO = {
    "recibido": "Recibido", "de": "De", "para": "Para", "cc": "CC",
    "asunto": "Asunto", "cuerpo": "Cuerpo", "id": "Id",
}
PATRON_CORREO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PATRON_RUT_HYP = re.compile(r"\b(\d{1,2}\.?\d{3}\.?\d{3})\s*-\s*([\dkK])\b")
PATRON_RUT_LAB = re.compile(r"\brut\s*[:#]?\s*(\d{7,8})\s*([\dkK])\b", re.IGNORECASE)
ILLEGAL_XL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
OBS_GENERICOS = {"COLABORADOR", "PROVEEDOR", "SINDICATO EXP", "SUPERVISOR SEGTEG", "SIN SOLICITANTE / OBS"}