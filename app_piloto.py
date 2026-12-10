import base64
import io
import os
import re
import smtplib
import zipfile
from datetime import datetime, timedelta, timezone
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from urllib.parse import urlencode

import gspread
import pandas as pd
import requests
import streamlit as st
from google.oauth2.service_account import Credentials
from PIL import Image, ImageDraw, ImageFont, ImageOps

try:
    import qrcode
except ImportError:
    qrcode = None

# ==============================================================================
# 1. CONFIGURACIÓN DEL PILOTO (EDITA AQUÍ CORREOS, PINS Y SUCURSALES)
# ==============================================================================

CORREOS_ADMIN = [
    "practicalog01@sancamilo.com",
    # "jefe_2@sancamilo.com",
    # "jefe_3@sancamilo.com",
]

PIN_ADMIN = "admin2026"

CONTRATISTA = {
    "nombre": "CLIMAGUIVAL",
    "pin": "9090",
    "correo": "felipecorderomorales23@gmail.com",
    "equipos": [
        "Aire Acondicionado",
        "Extracción",
        "Bachetera",
        "Otro (Climatización / Extracción)",
    ],
}

SUCURSALES = {
    "Sucursal 11-TTBU": {
        "pin": "1101",
        "encargado": "Felipecorderomorales21@gmail.com",
        "supervisor": "Felipecorderomorales21@gmail.com",
    },
    "Sucursal 32-SFBO": {
        "pin": "3202",
        "encargado": "Felipecorderomorales21@gmail.com",
        "supervisor": "Felipecorderomorales21@gmail.com",
    },
    "Sucursal 34-METE": {
        "pin": "3403",
        "encargado": "Felipecorderomorales21@gmail.com",
        "supervisor": "Felipecorderomorales21@gmail.com",
    },
    "Sucursal 35-MTSP": {
        "pin": "3504",
        "encargado": "Felipecorderomorales21@gmail.com",
        "supervisor": "Felipecorderomorales21@gmail.com",
    },
    "Sucursal 56-MTMO": {
        "pin": "5605",
        "encargado": "Felipecorderomorales21@gmail.com",
        "supervisor": "Felipecorderomorales21@gmail.com",
    },
    "Sucursal 68-MTIR": {
        "pin": "6806",
        "encargado": "Felipecorderomorales21@gmail.com",
        "supervisor": "Felipecorderomorales21@gmail.com",
    },
    "Sucursal 76-MTME": {
        "pin": "7607",
        "encargado": "Felipecorderomorales21@gmail.com",
        "supervisor": "Felipecorderomorales21@gmail.com",
    },
    "Sucursal 78-MTCH": {
        "pin": "7808",
        "encargado": "Felipecorderomorales21@gmail.com",
        "supervisor": "Felipecorderomorales21@gmail.com",
    },
    "Sucursal 81-MTLB": {
        "pin": "8109",
        "encargado": "Felipecorderomorales21@gmail.com",
        "supervisor": "Felipecorderomorales21@gmail.com",
    },
}

ZONAS_AFECTADAS = [
    "Sala de Ventas",
    "Cocina / Producción",
    "Bodega",
    "Oficina / Trastienda",
    "Techo / Exterior",
    "Otra",
]

SLA_HORAS = {
    "Reactivo Urgente (Emergencia / Detiene operación)": 24,
    "Reactivo / Correctivo (Falla operativa)": 48,
    "Correctivo Programado (Falla menor / Mejora)": 72,
    "Preventivo (Limpieza / Revisión programada)": 120,
}

UMBRAL_RIESGO_HORAS = 6  # Amarillo cuando faltan <= 6 horas para vencer el SLA

GUIA_MANTENCION = [
    (
        "Reactivo Urgente (Emergencia / Detiene operación)",
        "24 hrs",
        "Falla crítica que impide operar o genera riesgo inmediato",
    ),
    (
        "Reactivo / Correctivo (Falla operativa)",
        "48 hrs",
        "Equipo averiado o funcionando mal, sin detener el local",
    ),
    (
        "Correctivo Programado (Falla menor / Mejora)",
        "72 hrs",
        "Detalle menor, ajuste o trabajo coordinable",
    ),
    (
        "Preventivo (Limpieza / Revisión programada)",
        "120 hrs",
        "Mantención periódica, limpieza de filtros o chequeo de rutina",
    ),
]

COLUMNAS_SHEET = [
    "ID_Ticket",
    "Fecha_Creacion",
    "Fecha_Limite_SLA",
    "Fecha_Resolucion",
    "Estado",
    "Contratista",
    "Sucursal",
    "Solicitado_Por",
    "Equipo_Item",
    "Zona_Afectada",
    "Gravedad",
    "Descripcion_Problema",
    "Foto_Problema",
    "Tecnico_Asignado",
    "Comentarios_Resolucion",
    "Foto_Solucion",
]

# ==============================================================================
# 2. CONFIGURACIÓN DE PÁGINA Y DISEÑO CORPORATIVO SAN CAMILO
# ==============================================================================


def buscar_archivo(base_nombre):
    for carpeta in ("", "assets/"):
        for ext in (".png", ".jpg", ".jpeg"):
            ruta = f"{carpeta}{base_nombre}{ext}"
            if os.path.exists(ruta):
                return ruta
    return None


LOGO_PATH = buscar_archivo("logo_sancamilo")
BANNER_PATH = buscar_archivo("banner_sancamilo")

st.set_page_config(
    page_title="Gestión de Tickets - San Camilo",
    page_icon=LOGO_PATH if LOGO_PATH else "🛠️",
    layout="wide",
)


@st.cache_data
def img_a_base64(ruta):
    if ruta and os.path.exists(ruta):
        with open(ruta, "rb") as f:
            ext = os.path.splitext(ruta)[1].lower().replace(".", "")
            mime = "jpeg" if ext in ("jpg", "jpeg") else "png"
            return mime, base64.b64encode(f.read()).decode("utf-8")
    return None, None


def aplicar_diseno_sancamilo():
    logo_mime, logo_b64 = img_a_base64(LOGO_PATH)
    banner_mime, banner_b64 = img_a_base64(BANNER_PATH)

    if banner_b64:
        fondo_banner = (
            f"linear-gradient(95deg, #5A5C3A 0%, rgba(85, 89, 54, 0.94) 38%, rgba(62, 66, 38, 0.80) 100%), "
            f"url('data:image/{banner_mime};base64,{banner_b64}')"
        )
    else:
        fondo_banner = "linear-gradient(95deg, #5A5C3A 0%, #525634 48%, #3E4226 100%)"

    logo_html = (
        f'<img src="data:image/{logo_mime};base64,{logo_b64}" class="sc-logo">'
        if logo_b64
        else '<div style="font-size:44px;">🥐</div>'
    )

    st.markdown(
        f"""
        <style>
            /* Limpiar barra superior y márgenes excesivos */
            #MainMenu {{visibility: hidden;}}
            footer {{visibility: hidden;}}
            [data-testid="stToolbar"] {{visibility: hidden; height: 0%;}}
            [data-testid="stDecoration"] {{display: none;}}
            header[data-testid="stHeader"] {{background: transparent; height: 0rem;}}
            .block-container {{
                padding-top: 1.4rem !important;
                padding-bottom: 2.5rem !important;
                max-width: 1200px;
            }}

            /* Encabezado corporativo San Camilo */
            .sc-hero {{
                background-image: {fondo_banner};
                background-size: cover;
                background-position: center;
                padding: 20px 28px;
                border-radius: 16px;
                color: #FAF7F2;
                display: flex;
                align-items: center;
                flex-wrap: wrap;
                gap: 22px;
                margin-bottom: 20px;
                border-bottom: 4px solid #F3D5BD;
                box-shadow: 0 6px 18px rgba(43, 45, 27, 0.14);
            }}
            .sc-logo {{
                height: 88px;
                width: auto;
                border-radius: 14px;
                border: 2px solid rgba(243, 213, 189, 0.75);
                box-shadow: 0 4px 12px rgba(0, 0, 0, 0.18);
            }}
            .sc-hero h1 {{
                margin: 0;
                font-size: 1.85rem;
                color: #F3D5BD !important;
                line-height: 1.2;
                letter-spacing: -0.3px;
            }}
            .sc-hero p {{
                margin: 6px 0 0 0;
                font-size: 0.96rem;
                color: #FAF7F2;
                opacity: 0.95;
            }}

            /* Aviso corporativo (reemplaza el recuadro celeste) */
            .sc-notice {{
                background-color: #F1EBE1;
                border: 1px solid #DFD4C3;
                border-left: 5px solid #555936;
                border-radius: 10px;
                padding: 14px 18px;
                color: #2B2D1B;
                font-size: 0.96rem;
                margin: 10px 0 18px 0;
            }}

            /* Banners de alerta SLA */
            .sc-sla-banner {{
                border-radius: 10px;
                padding: 12px 16px;
                font-size: 0.94rem;
                font-weight: 600;
                margin: 8px 0 14px 0;
            }}
            .sc-sla-rojo {{
                background-color: #FDECEA;
                border: 1px solid #F5C2C0;
                border-left: 5px solid #B91C1C;
                color: #7F1D1D;
            }}
            .sc-sla-amarillo {{
                background-color: #FEF7E0;
                border: 1px solid #F6DC8C;
                border-left: 5px solid #D97706;
                color: #78350F;
            }}
            .sc-sla-verde {{
                background-color: #EEF5EC;
                border: 1px solid #C6DEC1;
                border-left: 5px solid #2E7D32;
                color: #1B4332;
            }}

            /* Tarjetas guía de portada (3 pasos) */
            .sc-steps-grid {{
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
                gap: 16px;
                margin-top: 8px;
                margin-bottom: 14px;
            }}
            .sc-step-card {{
                background-color: #FFFFFF;
                border: 1px solid #E5DCCB;
                border-top: 4px solid #555936;
                border-radius: 12px;
                padding: 18px 20px;
                box-shadow: 0 2px 8px rgba(43, 45, 27, 0.05);
            }}
            .sc-step-badge {{
                display: inline-block;
                background-color: #F1EBE1;
                color: #555936;
                font-weight: 700;
                font-size: 0.8rem;
                padding: 3px 10px;
                border-radius: 20px;
                margin-bottom: 10px;
                letter-spacing: 0.3px;
            }}
            .sc-step-card h4 {{
                margin: 0 0 6px 0;
                font-size: 1.04rem;
                color: #2B2D1B;
            }}
            .sc-step-card p {{
                margin: 0;
                font-size: 0.9rem;
                color: #575844;
                line-height: 1.45;
            }}

            /* Tarjetas de KPIs */
            div[data-testid="stMetric"] {{
                background-color: #FFFFFF;
                border: 1px solid #E2D9CB;
                border-left: 5px solid #555936;
                padding: 14px 18px;
                border-radius: 12px;
                box-shadow: 0 2px 6px rgba(43, 45, 27, 0.05);
            }}

            /* Tarjetas de formulario interactivo */
            div[data-testid="stVerticalBlockBorderWrapper"] {{
                background-color: #FFFFFF;
                border: 1px solid #E2D9CB !important;
                border-radius: 14px !important;
                padding: 10px 14px;
                box-shadow: 0 3px 10px rgba(43, 45, 27, 0.05);
            }}

            /* Botones y pestañas */
            .stButton > button {{
                border-radius: 10px;
                font-weight: 600;
            }}
            button[data-baseweb="tab"] {{
                font-weight: 600;
                font-size: 0.98rem;
            }}

            /* Pie corporativo discreto */
            .sc-footer {{
                margin-top: 32px;
                padding-top: 14px;
                border-top: 1px solid #E5DCCB;
                text-align: center;
                color: #7A7B63;
                font-size: 0.83rem;
            }}
        </style>

        <div class="sc-hero">
            {logo_html}
            <div>
                <h1>Portal de Mantención · San Camilo</h1>
                <p>Gestión de Tickets y Control de SLA · Contratista activo: <b>{CONTRATISTA['nombre']}</b></p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def mostrar_aviso_sancamilo(texto, icono="🔑"):
    st.markdown(
        f'<div class="sc-notice">{icono} &nbsp;{texto}</div>',
        unsafe_allow_html=True,
    )


def mostrar_banner_sla(texto, categoria):
    clase = {
        "vencido": "sc-sla-rojo",
        "riesgo": "sc-sla-amarillo",
        "en_plazo": "sc-sla-verde",
    }.get(categoria, "sc-sla-verde")
    st.markdown(
        f'<div class="sc-sla-banner {clase}">{texto}</div>',
        unsafe_allow_html=True,
    )


def mostrar_guia_portada():
    st.markdown(
        f"""
        <div class="sc-steps-grid">
            <div class="sc-step-card">
                <span class="sc-step-badge">PASO 1</span>
                <h4>Selecciona tu local y PIN</h4>
                <p>Elige tu sucursal en la lista superior e ingresa tu código de acceso para abrir el formulario seguro.</p>
            </div>
            <div class="sc-step-card">
                <span class="sc-step-badge">PASO 2</span>
                <h4>Describe la falla y saca una foto</h4>
                <p>Indica el equipo afectado, la zona y el tipo de mantención. Puedes tomar la foto directo con tu celular.</p>
            </div>
            <div class="sc-step-card">
                <span class="sc-step-badge">PASO 3</span>
                <h4>Seguimiento automático de SLA</h4>
                <p><b>{CONTRATISTA['nombre']}</b>, tu supervisor y logística reciben el ticket al instante y podrás revisar su avance aquí mismo.</p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def selector_evidencia_fotografica(titulo, clave_prefijo, nonce):
    """Permite elegir entre subir imagen desde galería o tomar foto directa con la cámara."""
    modo = st.radio(
        titulo,
        ["📁 Subir desde galería / archivo", "📷 Tomar foto con cámara"],
        horizontal=True,
        key=f"{clave_prefijo}_modo_{nonce}",
    )

    if "cámara" in modo:
        foto = st.camera_input(
            "Apunta al equipo y presiona el botón para capturar",
            key=f"{clave_prefijo}_cam_{nonce}",
        )
        st.caption(
            "💡 En celular puedes alternar a la cámara trasera usando el ícono de giro dentro del visor. "
            "La primera vez el navegador te pedirá permiso para usar la cámara."
        )
        return foto

    foto = st.file_uploader(
        "Selecciona una imagen",
        type=["jpg", "jpeg", "png"],
        label_visibility="collapsed",
        key=f"{clave_prefijo}_file_{nonce}",
    )
    if foto is not None:
        st.image(foto, width=260, caption="Vista previa de la foto seleccionada")
    return foto


# ==============================================================================
# 3. GENERADOR DE AFICHES QR POR SUCURSAL
# ==============================================================================


def _cargar_fuente(tamano, negrita=False):
    candidatas = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "arialbd.ttf",
        ]
        if negrita
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "arial.ttf",
        ]
    )
    for ruta in candidatas:
        if os.path.exists(ruta):
            try:
                return ImageFont.truetype(ruta, tamano)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=tamano)
    except TypeError:
        return ImageFont.load_default()


def _dibujar_centrado(draw, y, texto, fuente, color, ancho=800):
    bbox = draw.textbbox((0, 0), texto, font=fuente)
    ancho_txt = bbox[2] - bbox[0]
    draw.text(((ancho - ancho_txt) / 2, y), texto, font=fuente, fill=color)


def generar_afiche_qr(nombre_sucursal, url_base, pin_sucursal="", incluir_pin=False):
    """Genera un afiche PNG imprimible con estética San Camilo y QR preseleccionado a la sucursal."""
    base_limpia = url_base.strip().rstrip("/")
    url_completa = f"{base_limpia}/?{urlencode({'sucursal': nombre_sucursal})}"

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=12,
        border=2,
    )
    qr.add_data(url_completa)
    qr.make(fit=True)
    img_qr = qr.make_image(fill_color="#2B2D1B", back_color="#FFFFFF").convert("RGB")

    ancho, alto = 800, 1060
    lienzo = Image.new("RGB", (ancho, alto), "#FAF7F2")
    draw = ImageDraw.Draw(lienzo)

    # Borde exterior suave
    draw.rectangle([(0, 0), (ancho - 1, alto - 1)], outline="#DFD4C3", width=3)

    # Encabezado corporativo verde oliva + franja durazno
    draw.rectangle([(0, 0), (ancho, 198)], fill="#555936")
    draw.rectangle([(0, 198), (ancho, 208)], fill="#F3D5BD")

    f_hdr_tit = _cargar_fuente(34, negrita=True)
    f_hdr_sub = _cargar_fuente(21, negrita=False)
    f_suc = _cargar_fuente(44, negrita=True)
    f_inst = _cargar_fuente(24, negrita=False)
    f_pin = _cargar_fuente(24, negrita=True)
    f_foot = _cargar_fuente(19, negrita=False)

    if LOGO_PATH and os.path.exists(LOGO_PATH):
        try:
            logo = Image.open(LOGO_PATH).convert("RGB")
            logo.thumbnail((136, 136))
            lw, lh = logo.size
            lx, ly = 48, (198 - lh) // 2
            draw.rounded_rectangle(
                [(lx - 4, ly - 4), (lx + lw + 4, ly + lh + 4)],
                radius=14,
                outline="#F3D5BD",
                width=3,
            )
            lienzo.paste(logo, (lx, ly))
            draw.text((lx + lw + 28, 56), "PORTAL DE MANTENCIÓN", font=f_hdr_tit, fill="#F3D5BD")
            draw.text((lx + lw + 28, 108), "San Camilo · Gestión de Tickets y SLA", font=f_hdr_sub, fill="#FAF7F2")
        except Exception:
            _dibujar_centrado(draw, 54, "PORTAL DE MANTENCIÓN · SAN CAMILO", f_hdr_tit, "#F3D5BD", ancho)
            _dibujar_centrado(draw, 108, "Gestión de Tickets y Control de SLA", f_hdr_sub, "#FAF7F2", ancho)
    else:
        _dibujar_centrado(draw, 54, "PORTAL DE MANTENCIÓN · SAN CAMILO", f_hdr_tit, "#F3D5BD", ancho)
        _dibujar_centrado(draw, 108, "Gestión de Tickets y Control de SLA", f_hdr_sub, "#FAF7F2", ancho)

    # Nombre de la sucursal e instrucciones
    _dibujar_centrado(draw, 246, nombre_sucursal, f_suc, "#2B2D1B", ancho)
    _dibujar_centrado(draw, 314, "Escanea este código con la cámara de tu celular", f_inst, "#575844", ancho)
    _dibujar_centrado(draw, 348, "para reportar una falla de mantención", f_inst, "#575844", ancho)

    # Tarjeta blanca con el código QR centrado
    draw.rounded_rectangle([(165, 404), (635, 874)], radius=22, fill="#FFFFFF", outline="#DFD4C3", width=3)
    resampling = getattr(Image, "Resampling", Image).NEAREST
    qr_redim = img_qr.resize((420, 420), resample=resampling)
    lienzo.paste(qr_redim, (190, 429))

    # Pastilla inferior (PIN opcional o instrucción de seguridad)
    draw.rounded_rectangle([(165, 898), (635, 952)], radius=14, fill="#F1EBE1", outline="#DFD4C3", width=2)
    if incluir_pin and pin_sucursal:
        _dibujar_centrado(draw, 912, f"PIN de acceso: {pin_sucursal}", f_pin, "#555936", ancho)
    else:
        _dibujar_centrado(draw, 912, "Ingresa con el PIN de tu sucursal", f_pin, "#555936", ancho)

    # Pie corporativo
    draw.rectangle([(0, 986), (ancho, alto)], fill="#F1EBE1")
    draw.line([(0, 986), (ancho, 986)], fill="#DFD4C3", width=2)
    _dibujar_centrado(
        draw,
        1012,
        f"San Camilo · Desde 1884  |  Contratista: {CONTRATISTA['nombre']}",
        f_foot,
        "#555936",
        ancho,
    )

    salida = io.BytesIO()
    lienzo.save(salida, format="PNG", optimize=True)
    return salida.getvalue(), url_completa


def generar_zip_qrs(url_base, incluir_pin=False):
    buffer_zip = io.BytesIO()
    with zipfile.ZipFile(buffer_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for nombre, datos in SUCURSALES.items():
            png_bytes, _ = generar_afiche_qr(
                nombre_sucursal=nombre,
                url_base=url_base,
                pin_sucursal=datos.get("pin", ""),
                incluir_pin=incluir_pin,
            )
            nombre_archivo = re.sub(r"[^A-Za-z0-9_-]+", "_", nombre).strip("_")
            zf.writestr(f"QR_{nombre_archivo}.png", png_bytes)
    return buffer_zip.getvalue()


# ==============================================================================
# 4. LÓGICA DE SEMÁFORO SLA
# ==============================================================================


def hora_chile():
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Santiago"))
    except Exception:
        return datetime.now(timezone(timedelta(hours=-3)))


def formatear_horas(horas_abs):
    if horas_abs < 1:
        minutos = max(1, int(round(horas_abs * 60)))
        return f"{minutos} min"
    if horas_abs >= 48:
        dias = int(horas_abs // 24)
        resto = int(round(horas_abs % 24))
        return f"{dias}d {resto}h" if resto > 0 else f"{dias}d"
    return f"{int(round(horas_abs))}h"


def evaluar_sla_fila(row, ahora_naive):
    estado = str(row.get("Estado", "")).strip()
    limite = pd.to_datetime(row.get("Fecha_Limite_SLA", ""), errors="coerce")

    if pd.isna(limite):
        return "⚪ Sin SLA", 999999.0, "sin_datos"

    if estado == "Resuelto":
        f_res = pd.to_datetime(row.get("Fecha_Resolucion", ""), errors="coerce")
        if pd.isna(f_res):
            return "✅ Resuelto", 999998.0, "cumplido"
        diff_h = (limite - f_res).total_seconds() / 3600.0
        if diff_h >= 0:
            return "✅ Cumplido en plazo", 999990.0, "cumplido"
        return f"⚠️ Resuelto fuera de plazo (+{formatear_horas(abs(diff_h))})", 999995.0, "incumplido"

    diff_h = (limite - ahora_naive).total_seconds() / 3600.0
    if diff_h < 0:
        return f"🔴 Vencido (-{formatear_horas(abs(diff_h))})", diff_h, "vencido"
    if diff_h <= UMBRAL_RIESGO_HORAS:
        return f"🟡 Por vencer ({formatear_horas(diff_h)})", diff_h, "riesgo"
    return f"🟢 En plazo ({formatear_horas(diff_h)})", diff_h, "en_plazo"


def enriquecer_con_sla(df):
    df_out = df.copy()
    if df_out.empty:
        df_out["Estado_SLA"] = pd.Series(dtype="object")
        df_out["_sla_orden"] = pd.Series(dtype="float64")
        df_out["_sla_cat"] = pd.Series(dtype="object")
        return df_out

    ahora_naive = hora_chile().replace(tzinfo=None)
    resultados = df_out.apply(lambda r: evaluar_sla_fila(r, ahora_naive), axis=1)
    df_out["Estado_SLA"] = [x[0] for x in resultados]
    df_out["_sla_orden"] = [x[1] for x in resultados]
    df_out["_sla_cat"] = [x[2] for x in resultados]
    return df_out


# ==============================================================================
# 5. CONEXIÓN A GOOGLE SHEETS, GOOGLE DRIVE Y CORREO
# ==============================================================================


@st.cache_resource
def obtener_hoja_tickets():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds_dict = dict(st.secrets["gcp_service_account"])
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    cliente = gspread.authorize(creds)
    planilla = cliente.open_by_url(st.secrets["SHEET_URL"])
    return planilla.worksheet("Tickets")


@st.cache_data(ttl=20)
def cargar_datos():
    ws = obtener_hoja_tickets()
    registros = ws.get_all_records()
    if not registros:
        return pd.DataFrame(columns=COLUMNAS_SHEET)
    df = pd.DataFrame(registros)
    for col in COLUMNAS_SHEET:
        if col not in df.columns:
            df[col] = ""
    return df[COLUMNAS_SHEET]


def generar_nuevo_id(df):
    if df.empty or "ID_Ticket" not in df.columns:
        return "SC-0001"
    numeros = []
    for val in df["ID_Ticket"].astype(str):
        partes = val.split("-")
        if len(partes) == 2 and partes[1].isdigit():
            numeros.append(int(partes[1]))
    siguiente = max(numeros) + 1 if numeros else len(df) + 1
    return f"SC-{siguiente:04d}"


def guardar_nuevo_ticket(fila_dict):
    ws = obtener_hoja_tickets()
    fila_ordenada = [str(fila_dict.get(col, "")) for col in COLUMNAS_SHEET]
    ws.append_row(fila_ordenada, value_input_option="USER_ENTERED")
    cargar_datos.clear()


def actualizar_ticket_sheet(id_ticket, estado, fecha_res, tecnico, comentarios, foto_sol):
    ws = obtener_hoja_tickets()
    celda = ws.find(id_ticket, in_column=1)
    if not celda:
        raise ValueError(f"No se encontró el ticket {id_ticket} en Google Sheets.")
    fila = celda.row
    ws.batch_update(
        [
            {"range": f"D{fila}:E{fila}", "values": [[fecha_res, estado]]},
            {"range": f"N{fila}:P{fila}", "values": [[tecnico, comentarios, foto_sol]]},
        ],
        value_input_option="USER_ENTERED",
    )
    cargar_datos.clear()


def comprimir_imagen(archivo_subido, max_lado=1280, calidad=80):
    img = Image.open(archivo_subido)
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    img.thumbnail((max_lado, max_lado))
    salida = io.BytesIO()
    img.save(salida, format="JPEG", quality=calidad, optimize=True)
    return salida.getvalue()


def subir_foto_drive(imagen_bytes, nombre_archivo):
    url_script = st.secrets.get("DRIVE_SCRIPT_URL", "")
    token = st.secrets.get("DRIVE_UPLOAD_TOKEN", "SanCamiloFotos2026")
    if not url_script:
        return "", "Falta configurar DRIVE_SCRIPT_URL en Secrets."

    try:
        payload = {
            "token": token,
            "filename": nombre_archivo,
            "mimeType": "image/jpeg",
            "data": base64.b64encode(imagen_bytes).decode("utf-8"),
        }
        resp = requests.post(url_script, json=payload, timeout=30)
        datos = resp.json()
        if datos.get("status") == "ok":
            return datos.get("url", ""), None
        return "", datos.get("message", "Error desconocido al subir a Drive.")
    except Exception as e:
        return "", str(e)


def mostrar_foto_drive(url_foto, etiqueta="Ver foto en Google Drive"):
    url = str(url_foto).strip()
    if not url.startswith("http"):
        return
    match = re.search(r"/d/([a-zA-Z0-9_-]+)", url)
    if match:
        file_id = match.group(1)
        st.image(f"https://drive.google.com/thumbnail?id={file_id}&sz=w1000", width=360)
    st.link_button(f"🔗 {etiqueta}", url)


def construir_html_correo(
    titulo,
    subtitulo,
    filas,
    detalle_titulo,
    detalle_texto,
    link_foto=None,
    color_header="#555936",
):
    filas_html = "".join(
        f"""
        <tr>
          <td style="padding:8px 12px; border-bottom:1px solid #E2D9CB; font-weight:600; color:#555936; width:36%;">{k}</td>
          <td style="padding:8px 12px; border-bottom:1px solid #E2D9CB; color:#2B2D1B;">{v}</td>
        </tr>
        """
        for k, v in filas
    )
    boton_foto = (
        f"""
        <p style="margin-top:18px;">
          <a href="{link_foto}" style="background:#555936; color:#FAF7F2; padding:10px 18px; text-decoration:none; border-radius:8px; font-weight:600;">
            Ver fotografía en Google Drive
          </a>
        </p>
        """
        if link_foto and str(link_foto).startswith("http")
        else ""
    )

    return f"""
    <div style="font-family:Arial,sans-serif; max-width:620px; margin:0 auto; border:1px solid #E2D9CB; border-radius:12px; overflow:hidden; background:#FAF7F2;">
      <div style="background:{color_header}; padding:18px 24px; border-bottom:4px solid #F3D5BD;">
        <h2 style="margin:0; color:#F3D5BD; font-size:20px;">{titulo}</h2>
        <p style="margin:4px 0 0 0; color:#FAF7F2; font-size:13px;">{subtitulo}</p>
      </div>
      <div style="padding:20px 24px; background:#FFFFFF;">
        <table style="width:100%; border-collapse:collapse; font-size:14px;">
          {filas_html}
        </table>
        <div style="margin-top:16px; padding:12px 14px; background:#FAF7F2; border-left:4px solid {color_header}; border-radius:6px;">
          <div style="font-weight:600; color:{color_header}; margin-bottom:4px;">{detalle_titulo}</div>
          <div style="color:#2B2D1B; font-size:14px;">{detalle_texto}</div>
        </div>
        {boton_foto}
      </div>
      <div style="padding:12px 24px; background:#F1EBE1; color:#555936; font-size:12px; text-align:center;">
        San Camilo · Sistema de Gestión de Tickets de Mantención
      </div>
    </div>
    """


def enviar_correo(destinatarios_to, destinatarios_cc, asunto, cuerpo_html, adjunto_bytes=None, adjunto_nombre=None):
    try:
        remitente = st.secrets["EMAIL_REMITENTE"]
        password = st.secrets["EMAIL_PASSWORD"]

        to_limpios = list(dict.fromkeys([c.strip() for c in destinatarios_to if c and c.strip()]))
        cc_limpios = [
            c.strip()
            for c in dict.fromkeys(destinatarios_cc)
            if c and c.strip() and c.strip() not in to_limpios
        ]
        todos = list(dict.fromkeys(to_limpios + cc_limpios))

        if not todos:
            return False, "No hay destinatarios configurados."

        msg = MIMEMultipart()
        msg["From"] = f"Tickets San Camilo <{remitente}>"
        msg["To"] = ", ".join(to_limpios)
        if cc_limpios:
            msg["Cc"] = ", ".join(cc_limpios)
        msg["Subject"] = asunto
        msg.attach(MIMEText(cuerpo_html, "html"))

        if adjunto_bytes and adjunto_nombre:
            parte = MIMEBase("application", "octet-stream")
            parte.set_payload(adjunto_bytes)
            encoders.encode_base64(parte)
            parte.add_header("Content-Disposition", f'attachment; filename="{adjunto_nombre}"')
            msg.attach(parte)

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(remitente, password)
            server.sendmail(remitente, todos, msg.as_string())

        return True, "OK"
    except Exception as e:
        return False, str(e)


def destinatarios_sucursal_y_admin(nombre_sucursal):
    info = SUCURSALES.get(nombre_sucursal, {})
    return [
        info.get("encargado", ""),
        info.get("supervisor", ""),
        *CORREOS_ADMIN,
    ]


# ==============================================================================
# 6. INTERFAZ PRINCIPAL
# ==============================================================================

if "nonce_suc" not in st.session_state:
    st.session_state["nonce_suc"] = 0
if "nonce_cont" not in st.session_state:
    st.session_state["nonce_cont"] = 0

aplicar_diseno_sancamilo()

tab_sucursal, tab_contratista, tab_admin = st.tabs(
    [
        "🏪 Sucursales (Crear Ticket)",
        f"🔧 Portal Contratista ({CONTRATISTA['nombre']})",
        "📊 Panel de Control (Admin)",
    ]
)

# ------------------------------------------------------------------------------
# TAB 1: SUCURSALES
# ------------------------------------------------------------------------------
with tab_sucursal:
    st.subheader("Ingreso de Requerimiento de Mantención")

    lista_sucursales = list(SUCURSALES.keys())
    sucursal_url = st.query_params.get("sucursal", None)
    idx_inicial = lista_sucursales.index(sucursal_url) if sucursal_url in lista_sucursales else 0

    col_s1, col_s2 = st.columns([2, 1])
    with col_s1:
        sucursal_sel = st.selectbox("Selecciona tu Sucursal", lista_sucursales, index=idx_inicial)
    with col_s2:
        pin_ingresado = st.text_input("PIN de la Sucursal", type="password", key="pin_suc")

    if pin_ingresado:
        if pin_ingresado == SUCURSALES[sucursal_sel]["pin"]:
            st.success(f"Acceso validado: **{sucursal_sel}**")

            flash_suc = st.session_state.pop("flash_suc", None)
            if flash_suc:
                st.success(flash_suc["ok"])
                if flash_suc.get("drive_warn"):
                    st.warning(flash_suc["drive_warn"])
                if flash_suc.get("mail_info"):
                    st.info(flash_suc["mail_info"])
                if flash_suc.get("mail_warn"):
                    st.warning(flash_suc["mail_warn"])

            with st.expander("ℹ️ Guía rápida: ¿Qué tipo de mantención elegir?"):
                df_guia = pd.DataFrame(
                    GUIA_MANTENCION,
                    columns=["Tipo de Mantención", "Plazo SLA", "Cuándo usarla"],
                )
                st.dataframe(df_guia, use_container_width=True, hide_index=True)

            nonce_s = st.session_state["nonce_suc"]
            with st.container(border=True):
                c1, c2 = st.columns(2)
                with c1:
                    solicitado_por = st.text_input(
                        "Nombre de quien solicita *",
                        placeholder="Ej: Juan Pérez (Encargado)",
                        key=f"suc_nombre_{nonce_s}",
                    )
                    equipo = st.selectbox(
                        "Equipo / Ítem afectado *",
                        CONTRATISTA["equipos"],
                        key=f"suc_equipo_{nonce_s}",
                    )
                with c2:
                    zona = st.selectbox(
                        "Zona afectada *",
                        ZONAS_AFECTADAS,
                        key=f"suc_zona_{nonce_s}",
                    )
                    tipo_mantencion = st.selectbox(
                        "Tipo de mantención *",
                        list(SLA_HORAS.keys()),
                        help="24 hrs: Reactivo Urgente | 48 hrs: Reactivo/Correctivo | 72 hrs: Correctivo Programado | 120 hrs: Preventivo",
                        key=f"suc_tipo_{nonce_s}",
                    )

                descripcion = st.text_area(
                    "Descripción detallada de la falla *",
                    placeholder="Indica qué ocurre, desde cuándo y cualquier detalle útil para el técnico...",
                    height=110,
                    key=f"suc_desc_{nonce_s}",
                )

                foto_problema = selector_evidencia_fotografica(
                    "Evidencia fotográfica del problema (opcional)",
                    clave_prefijo="suc_foto",
                    nonce=nonce_s,
                )

                enviado = st.button(
                    "📩 Enviar Ticket de Mantención",
                    type="primary",
                    use_container_width=True,
                    key=f"suc_btn_{nonce_s}",
                )

                if enviado:
                    if not solicitado_por.strip() or not descripcion.strip():
                        st.error("Por favor completa tu nombre y la descripción del problema.")
                    else:
                        with st.spinner("Subiendo evidencia, registrando en Sheets y enviando correos..."):
                            try:
                                df_actual = cargar_datos()
                                nuevo_id = generar_nuevo_id(df_actual)
                                ahora = hora_chile()
                                horas_sla = SLA_HORAS[tipo_mantencion]
                                limite_sla = ahora + timedelta(hours=horas_sla)

                                url_foto = ""
                                foto_bytes = None
                                nombre_foto = None
                                aviso_drive = None

                                if foto_problema is not None:
                                    foto_bytes = comprimir_imagen(foto_problema)
                                    nombre_foto = f"{nuevo_id}_problema.jpg"
                                    url_foto, aviso_drive = subir_foto_drive(foto_bytes, nombre_foto)

                                nuevo_registro = {
                                    "ID_Ticket": nuevo_id,
                                    "Fecha_Creacion": ahora.strftime("%Y-%m-%d %H:%M"),
                                    "Fecha_Limite_SLA": limite_sla.strftime("%Y-%m-%d %H:%M"),
                                    "Fecha_Resolucion": "",
                                    "Estado": "Abierto",
                                    "Contratista": CONTRATISTA["nombre"],
                                    "Sucursal": sucursal_sel,
                                    "Solicitado_Por": solicitado_por.strip(),
                                    "Equipo_Item": equipo,
                                    "Zona_Afectada": zona,
                                    "Gravedad": tipo_mantencion,
                                    "Descripcion_Problema": descripcion.strip(),
                                    "Foto_Problema": url_foto,
                                    "Tecnico_Asignado": "",
                                    "Comentarios_Resolucion": "",
                                    "Foto_Solucion": "",
                                }

                                guardar_nuevo_ticket(nuevo_registro)

                                asunto = f"[{nuevo_id}] Nuevo Requerimiento - {sucursal_sel} ({equipo})"
                                html = construir_html_correo(
                                    titulo=f"Nuevo Ticket {nuevo_id}",
                                    subtitulo=f"Asignado a {CONTRATISTA['nombre']} · {sucursal_sel}",
                                    filas=[
                                        ("ID Ticket", nuevo_id),
                                        ("Sucursal", sucursal_sel),
                                        ("Solicitado por", solicitado_por.strip()),
                                        ("Equipo / Ítem", equipo),
                                        ("Zona Afectada", zona),
                                        ("Tipo de Mantención", tipo_mantencion),
                                        ("Fecha Creación", nuevo_registro["Fecha_Creacion"]),
                                        ("Plazo Máximo (SLA)", f"{nuevo_registro['Fecha_Limite_SLA']} ({horas_sla} hrs)"),
                                    ],
                                    detalle_titulo="Descripción del problema",
                                    detalle_texto=descripcion.strip(),
                                    link_foto=url_foto,
                                )

                                ok_mail, msg_mail = enviar_correo(
                                    destinatarios_to=[CONTRATISTA["correo"]],
                                    destinatarios_cc=destinatarios_sucursal_y_admin(sucursal_sel),
                                    asunto=asunto,
                                    cuerpo_html=html,
                                    adjunto_bytes=foto_bytes,
                                    adjunto_nombre=nombre_foto,
                                )

                                st.session_state["flash_suc"] = {
                                    "ok": f"Ticket **{nuevo_id}** registrado correctamente. Plazo SLA: **{nuevo_registro['Fecha_Limite_SLA']}** ({horas_sla} hrs).",
                                    "drive_warn": f"No se pudo subir la foto a Drive ({aviso_drive}), pero se intentó enviar adjunta al correo." if aviso_drive else None,
                                    "mail_info": "Notificación enviada al contratista, encargado de sucursal, supervisor y administración." if ok_mail else None,
                                    "mail_warn": f"El ticket se guardó en Google Sheets, pero falló el envío de correo: {msg_mail}" if not ok_mail else None,
                                }
                                st.session_state["nonce_suc"] += 1
                                st.rerun()
                            except Exception as e:
                                st.error(f"Error al registrar el ticket: {e}")

            st.divider()
            st.markdown(f"#### 📋 Estado de tickets de {sucursal_sel}")
            try:
                df_suc = enriquecer_con_sla(cargar_datos())
                df_suc = df_suc[df_suc["Sucursal"] == sucursal_sel]
                if df_suc.empty:
                    mostrar_aviso_sancamilo("Esta sucursal aún no registra tickets.", icono="📋")
                else:
                    cols_vista = [
                        "ID_Ticket",
                        "Estado",
                        "Estado_SLA",
                        "Fecha_Creacion",
                        "Equipo_Item",
                        "Gravedad",
                        "Fecha_Limite_SLA",
                        "Tecnico_Asignado",
                        "Comentarios_Resolucion",
                        "Foto_Solucion",
                    ]
                    st.dataframe(
                        df_suc.iloc[::-1][cols_vista],
                        use_container_width=True,
                        hide_index=True,
                        column_config={
                            "Estado_SLA": st.column_config.TextColumn("Semáforo SLA"),
                            "Gravedad": st.column_config.TextColumn("Tipo de Mantención"),
                            "Foto_Solucion": st.column_config.LinkColumn("Foto Solución", display_text="Ver foto"),
                        },
                    )
            except Exception as e:
                st.error(f"No se pudo cargar el historial desde Google Sheets: {e}")
        else:
            st.error("PIN incorrecto para la sucursal seleccionada.")
    else:
        mostrar_aviso_sancamilo("Ingresa el PIN de tu sucursal para habilitar el formulario de mantención y consultar tus tickets.")
        mostrar_guia_portada()

# ------------------------------------------------------------------------------
# TAB 2: PORTAL CONTRATISTA (CLIMAGUIVAL)
# ------------------------------------------------------------------------------
with tab_contratista:
    st.subheader(f"Gestión de Órdenes - {CONTRATISTA['nombre']}")
    pin_cont = st.text_input(f"PIN de acceso ({CONTRATISTA['nombre']})", type="password", key="pin_cont")

    if pin_cont:
        if pin_cont == CONTRATISTA["pin"]:
            st.success(f"Sesión iniciada como **{CONTRATISTA['nombre']}**")

            flash_cont = st.session_state.pop("flash_cont", None)
            if flash_cont:
                st.success(flash_cont["ok"])
                if flash_cont.get("drive_warn"):
                    st.warning(flash_cont["drive_warn"])

            try:
                df_all = enriquecer_con_sla(cargar_datos())
                df_cont = df_all[df_all["Contratista"] == CONTRATISTA["nombre"]].copy()

                n_vencidos_c = int((df_cont["_sla_cat"] == "vencido").sum())
                n_riesgo_c = int((df_cont["_sla_cat"] == "riesgo").sum())

                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Tickets Abiertos", int((df_cont["Estado"] == "Abierto").sum()))
                m2.metric("En Proceso", int((df_cont["Estado"] == "En Proceso").sum()))
                m3.metric(
                    "🔴 SLA Vencido",
                    n_vencidos_c,
                    delta=f"{n_riesgo_c} por vencer (<{UMBRAL_RIESGO_HORAS}h)" if n_riesgo_c > 0 else "Sin alertas próximas",
                    delta_color="off",
                )
                m4.metric("Resueltos", int((df_cont["Estado"] == "Resuelto").sum()))

                if n_vencidos_c > 0:
                    mostrar_banner_sla(
                        f"🚨 Prioridad alta: tienes {n_vencidos_c} ticket(s) con SLA vencido. La lista está ordenada por urgencia.",
                        "vencido",
                    )
                elif n_riesgo_c > 0:
                    mostrar_banner_sla(
                        f"⏳ Atención: tienes {n_riesgo_c} ticket(s) que vencen en menos de {UMBRAL_RIESGO_HORAS} horas.",
                        "riesgo",
                    )

                filtro_est = st.multiselect(
                    "Filtrar por estado",
                    ["Abierto", "En Proceso", "Resuelto"],
                    default=["Abierto", "En Proceso"],
                )
                df_filtrado = df_cont[df_cont["Estado"].isin(filtro_est)] if filtro_est else df_cont
                df_filtrado = df_filtrado.sort_values(by="_sla_orden", ascending=True)

                cols_cont = [
                    "ID_Ticket",
                    "Estado_SLA",
                    "Estado",
                    "Sucursal",
                    "Equipo_Item",
                    "Zona_Afectada",
                    "Gravedad",
                    "Fecha_Creacion",
                    "Fecha_Limite_SLA",
                    "Solicitado_Por",
                    "Descripcion_Problema",
                    "Foto_Problema",
                    "Tecnico_Asignado",
                    "Comentarios_Resolucion",
                    "Foto_Solucion",
                ]
                st.dataframe(
                    df_filtrado[cols_cont],
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "Estado_SLA": st.column_config.TextColumn("Semáforo SLA"),
                        "Gravedad": st.column_config.TextColumn("Tipo de Mantención"),
                        "Foto_Problema": st.column_config.LinkColumn("Foto Problema", display_text="Ver foto"),
                        "Foto_Solucion": st.column_config.LinkColumn("Foto Solución", display_text="Ver foto"),
                    },
                )

                st.divider()
                st.markdown("#### ✅ Actualizar o Cerrar un Ticket")
                pendientes = df_cont[df_cont["Estado"] != "Resuelto"].sort_values(by="_sla_orden", ascending=True)

                if pendientes.empty:
                    mostrar_aviso_sancamilo("No hay tickets pendientes por gestionar en este momento.", icono="✅")
                else:
                    opciones = {
                        f"{row['Estado_SLA']}  |  {row['ID_Ticket']} · {row['Sucursal']} · {row['Equipo_Item']} ({row['Estado']})": row["ID_Ticket"]
                        for _, row in pendientes.iterrows()
                    }
                    sel_label = st.selectbox("Selecciona el ticket a actualizar (ordenados por prioridad SLA)", list(opciones.keys()))
                    id_sel = opciones[sel_label]
                    fila_actual = pendientes[pendientes["ID_Ticket"] == id_sel].iloc[0]

                    mostrar_banner_sla(
                        f"{fila_actual['Estado_SLA']} · Plazo límite: {fila_actual['Fecha_Limite_SLA']}",
                        fila_actual["_sla_cat"],
                    )

                    with st.expander("Ver detalle completo del problema y fotografía", expanded=True):
                        st.write(f"**Sucursal:** {fila_actual['Sucursal']} | **Solicitado por:** {fila_actual['Solicitado_Por']}")
                        st.write(
                            f"**Equipo:** {fila_actual['Equipo_Item']} | **Zona:** {fila_actual['Zona_Afectada']} | "
                            f"**Tipo de Mantención:** {fila_actual['Gravedad']}"
                        )
                        st.write(f"**Descripción:** {fila_actual['Descripcion_Problema']}")
                        mostrar_foto_drive(fila_actual["Foto_Problema"], "Abrir foto del problema en Drive")

                    nonce_c = st.session_state["nonce_cont"]
                    with st.container(border=True):
                        col_c1, col_c2 = st.columns(2)
                        with col_c1:
                            nuevo_estado = st.selectbox(
                                "Nuevo Estado",
                                ["En Proceso", "Resuelto"],
                                key=f"cont_est_{id_sel}_{nonce_c}",
                            )
                        with col_c2:
                            tecnico = st.text_input(
                                "Técnico asignado *",
                                value=str(fila_actual["Tecnico_Asignado"]),
                                placeholder="Nombre del técnico",
                                key=f"cont_tec_{id_sel}_{nonce_c}",
                            )

                        comentarios = st.text_area(
                            "Comentarios de gestión / trabajo realizado *",
                            value=str(fila_actual["Comentarios_Resolucion"]),
                            placeholder="Ej: Se realizó limpieza de filtros, recarga de gas y pruebas de temperatura...",
                            key=f"cont_com_{id_sel}_{nonce_c}",
                        )

                        foto_solucion = selector_evidencia_fotografica(
                            "Foto de evidencia / orden de trabajo (opcional)",
                            clave_prefijo=f"cont_foto_{id_sel}",
                            nonce=nonce_c,
                        )

                        btn_upd = st.button(
                            "💾 Guardar Actualización",
                            type="primary",
                            use_container_width=True,
                            key=f"cont_btn_{id_sel}_{nonce_c}",
                        )

                        if btn_upd:
                            if not tecnico.strip() or not comentarios.strip():
                                st.error("Debes ingresar el nombre del técnico y los comentarios.")
                            else:
                                with st.spinner("Guardando evidencia y actualizando Google Sheets..."):
                                    try:
                                        fecha_res = hora_chile().strftime("%Y-%m-%d %H:%M") if nuevo_estado == "Resuelto" else ""
                                        url_foto_sol = str(fila_actual["Foto_Solucion"])
                                        sol_bytes = None
                                        sol_nombre = None
                                        err_drive = None

                                        if foto_solucion is not None:
                                            sol_bytes = comprimir_imagen(foto_solucion)
                                            sol_nombre = f"{id_sel}_solucion.jpg"
                                            url_subida, err_drive = subir_foto_drive(sol_bytes, sol_nombre)
                                            if url_subida:
                                                url_foto_sol = url_subida

                                        actualizar_ticket_sheet(
                                            id_ticket=id_sel,
                                            estado=nuevo_estado,
                                            fecha_res=fecha_res,
                                            tecnico=tecnico.strip(),
                                            comentarios=comentarios.strip(),
                                            foto_sol=url_foto_sol,
                                        )

                                        if nuevo_estado == "Resuelto":
                                            asunto_cierre = f"[{id_sel}] Ticket RESUELTO - {fila_actual['Sucursal']} ({fila_actual['Equipo_Item']})"
                                            html_cierre = construir_html_correo(
                                                titulo=f"Ticket {id_sel} Resuelto",
                                                subtitulo=f"Cierre registrado por {CONTRATISTA['nombre']} · {fila_actual['Sucursal']}",
                                                filas=[
                                                    ("ID Ticket", id_sel),
                                                    ("Sucursal", fila_actual["Sucursal"]),
                                                    ("Equipo / Ítem", fila_actual["Equipo_Item"]),
                                                    ("Tipo de Mantención", fila_actual["Gravedad"]),
                                                    ("Fecha Resolución", fecha_res),
                                                    ("Técnico", tecnico.strip()),
                                                ],
                                                detalle_titulo="Trabajo realizado",
                                                detalle_texto=comentarios.strip(),
                                                link_foto=url_foto_sol,
                                            )
                                            enviar_correo(
                                                destinatarios_to=destinatarios_sucursal_y_admin(fila_actual["Sucursal"]),
                                                destinatarios_cc=[CONTRATISTA["correo"]],
                                                asunto=asunto_cierre,
                                                cuerpo_html=html_cierre,
                                                adjunto_bytes=sol_bytes,
                                                adjunto_nombre=sol_nombre,
                                            )

                                        st.session_state["flash_cont"] = {
                                            "ok": f"Ticket **{id_sel}** actualizado a **{nuevo_estado}**.",
                                            "drive_warn": f"No se pudo subir la foto a Drive: {err_drive}" if err_drive else None,
                                        }
                                        st.session_state["nonce_cont"] += 1
                                        st.rerun()
                                    except Exception as e:
                                        st.error(f"Error al actualizar el ticket: {e}")
            except Exception as e:
                st.error(f"Error conectando con Google Sheets: {e}")
        else:
            st.error("PIN de contratista incorrecto.")
    else:
        mostrar_aviso_sancamilo(f"Ingresa el PIN de <b>{CONTRATISTA['nombre']}</b> para ver los tickets asignados y registrar avances.")

# ------------------------------------------------------------------------------
# TAB 3: PANEL DE CONTROL (ADMINISTRACIÓN)
# ------------------------------------------------------------------------------
with tab_admin:
    st.subheader("Panel de Control Operacional - San Camilo")
    pin_adm = st.text_input("PIN de Administración", type="password", key="pin_adm")

    if pin_adm:
        if pin_adm == PIN_ADMIN:
            col_btn1, col_btn2 = st.columns([1, 4])
            with col_btn1:
                if st.button("🔄 Actualizar datos"):
                    cargar_datos.clear()
                    st.rerun()
            with col_btn2:
                st.link_button("📄 Abrir Google Sheets", st.secrets["SHEET_URL"])

            try:
                df = enriquecer_con_sla(cargar_datos())
                if df.empty:
                    mostrar_aviso_sancamilo("Aún no existen tickets registrados en la base de datos.", icono="📊")
                else:
                    total = len(df)
                    abiertos = int((df["Estado"] == "Abierto").sum())
                    en_proceso = int((df["Estado"] == "En Proceso").sum())
                    pendientes_total = abiertos + en_proceso
                    n_vencidos = int((df["_sla_cat"] == "vencido").sum())
                    n_riesgo = int((df["_sla_cat"] == "riesgo").sum())
                    resueltos_df = df[df["Estado"] == "Resuelto"].copy()
                    n_resueltos = len(resueltos_df)

                    cumplimiento_str = "S/D"
                    if n_resueltos > 0:
                        f_res = pd.to_datetime(resueltos_df["Fecha_Resolucion"], errors="coerce")
                        f_sla = pd.to_datetime(resueltos_df["Fecha_Limite_SLA"], errors="coerce")
                        validos = f_res.notna() & f_sla.notna()
                        if validos.sum() > 0:
                            en_plazo = (f_res[validos] <= f_sla[validos]).sum()
                            pct = (en_plazo / validos.sum()) * 100
                            cumplimiento_str = f"{pct:.1f}%"

                    k1, k2, k3, k4, k5 = st.columns(5)
                    k1.metric("Total Tickets", total)
                    k2.metric(
                        "Activos",
                        pendientes_total,
                        delta=f"{abiertos} abiertos · {en_proceso} en proceso",
                        delta_color="off",
                    )
                    k3.metric(
                        "🔴 SLA Vencido",
                        n_vencidos,
                        delta=f"{n_riesgo} por vencer (<{UMBRAL_RIESGO_HORAS}h)",
                        delta_color="off",
                    )
                    k4.metric("Resueltos", n_resueltos)
                    k5.metric("Cumplimiento SLA", cumplimiento_str)

                    # Bloque de Alertas SLA y Recordatorio 1-clic
                    df_alertas = df[df["_sla_cat"].isin(["vencido", "riesgo"])].sort_values(by="_sla_orden", ascending=True)
                    if not df_alertas.empty:
                        st.divider()
                        st.markdown("#### 🚨 Alertas de SLA (Tickets Vencidos o Por Vencer)")
                        cols_alerta = [
                            "ID_Ticket",
                            "Estado_SLA",
                            "Estado",
                            "Sucursal",
                            "Equipo_Item",
                            "Gravedad",
                            "Fecha_Limite_SLA",
                            "Tecnico_Asignado",
                        ]
                        st.dataframe(
                            df_alertas[cols_alerta],
                            use_container_width=True,
                            hide_index=True,
                            column_config={
                                "Estado_SLA": st.column_config.TextColumn("Semáforo SLA"),
                                "Gravedad": st.column_config.TextColumn("Tipo de Mantención"),
                            },
                        )

                        with st.container(border=True):
                            st.markdown("**📧 Enviar recordatorio de seguimiento a contratista**")
                            opciones_alerta = {
                                f"{r['Estado_SLA']} | {r['ID_Ticket']} · {r['Sucursal']} · {r['Equipo_Item']}": r["ID_Ticket"]
                                for _, r in df_alertas.iterrows()
                            }
                            col_a1, col_a2 = st.columns([3, 1])
                            with col_a1:
                                sel_alerta = st.selectbox(
                                    "Ticket a reclamar / recordar",
                                    list(opciones_alerta.keys()),
                                    label_visibility="collapsed",
                                )
                            with col_a2:
                                btn_recordatorio = st.button(
                                    "📧 Enviar Recordatorio",
                                    type="primary",
                                    use_container_width=True,
                                )

                            if btn_recordatorio:
                                id_rec = opciones_alerta[sel_alerta]
                                fila_rec = df_alertas[df_alertas["ID_Ticket"] == id_rec].iloc[0]
                                es_vencido = fila_rec["_sla_cat"] == "vencido"
                                etiqueta_asunto = "SLA VENCIDO" if es_vencido else "SLA PRÓXIMO A VENCER"

                                asunto_rec = f"[RECORDATORIO {etiqueta_asunto}] {id_rec} - {fila_rec['Sucursal']} ({fila_rec['Equipo_Item']})"
                                html_rec = construir_html_correo(
                                    titulo=f"Seguimiento Urgente · {id_rec}",
                                    subtitulo=f"{fila_rec['Estado_SLA']} · {fila_rec['Sucursal']}",
                                    filas=[
                                        ("ID Ticket", id_rec),
                                        ("Estado SLA", fila_rec["Estado_SLA"]),
                                        ("Estado Actual", fila_rec["Estado"]),
                                        ("Sucursal", fila_rec["Sucursal"]),
                                        ("Equipo / Ítem", fila_rec["Equipo_Item"]),
                                        ("Tipo de Mantención", fila_rec["Gravedad"]),
                                        ("Fecha Creación", fila_rec["Fecha_Creacion"]),
                                        ("Plazo Máximo (SLA)", fila_rec["Fecha_Limite_SLA"]),
                                        ("Técnico Asignado", fila_rec["Tecnico_Asignado"] or "Sin asignar"),
                                    ],
                                    detalle_titulo="Solicitud de actualización",
                                    detalle_texto=(
                                        f"Se solicita priorizar la atención del ticket {id_rec} e informar a la brevedad "
                                        f"el estado de visita y fecha estimada de resolución en el portal de San Camilo. "
                                        f"Falla reportada: {fila_rec['Descripcion_Problema']}"
                                    ),
                                    link_foto=fila_rec["Foto_Problema"],
                                    color_header="#9B2C2C" if es_vencido else "#B45309",
                                )

                                with st.spinner(f"Enviando recordatorio de {id_rec} a {CONTRATISTA['nombre']}..."):
                                    ok_r, msg_r = enviar_correo(
                                        destinatarios_to=[CONTRATISTA["correo"]],
                                        destinatarios_cc=destinatarios_sucursal_y_admin(fila_rec["Sucursal"]),
                                        asunto=asunto_rec,
                                        cuerpo_html=html_rec,
                                    )
                                if ok_r:
                                    st.success(f"Recordatorio de **{id_rec}** enviado a **{CONTRATISTA['nombre']}** con copia a sucursal y administración.")
                                else:
                                    st.error(f"No se pudo enviar el recordatorio: {msg_r}")
                    else:
                        mostrar_banner_sla("🟢 Todos los tickets activos se encuentran dentro del plazo SLA.", "en_plazo")

                    st.divider()
                    g1, g2 = st.columns(2)
                    with g1:
                        st.markdown("**Tickets por Sucursal**")
                        st.bar_chart(df["Sucursal"].value_counts(), color="#555936")
                    with g2:
                        st.markdown("**Tickets por Equipo / Ítem**")
                        st.bar_chart(df["Equipo_Item"].value_counts(), color="#555936")

                    st.divider()
                    st.markdown("**Base Completa de Tickets**")
                    cols_admin = [
                        "ID_Ticket",
                        "Estado",
                        "Estado_SLA",
                        "Fecha_Creacion",
                        "Fecha_Limite_SLA",
                        "Fecha_Resolucion",
                        "Sucursal",
                        "Solicitado_Por",
                        "Equipo_Item",
                        "Zona_Afectada",
                        "Gravedad",
                        "Descripcion_Problema",
                        "Foto_Problema",
                        "Tecnico_Asignado",
                        "Comentarios_Resolucion",
                        "Foto_Solucion",
                    ]
                    st.dataframe(
                        df.iloc[::-1][cols_admin],
                        use_container_width=True,
                        hide_index=True,
                        column_config={
                            "Estado_SLA": st.column_config.TextColumn("Semáforo SLA"),
                            "Gravedad": st.column_config.TextColumn("Tipo de Mantención"),
                            "Foto_Problema": st.column_config.LinkColumn("Foto Problema", display_text="Ver foto"),
                            "Foto_Solucion": st.column_config.LinkColumn("Foto Solución", display_text="Ver foto"),
                        },
                    )

                    df_excel = df[cols_admin].rename(
                        columns={"Gravedad": "Tipo_Mantencion", "Estado_SLA": "Semaforo_SLA"}
                    )
                    buffer = io.BytesIO()
                    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
                        df_excel.to_excel(writer, index=False, sheet_name="Tickets")
                    st.download_button(
                        label="📥 Descargar reporte en Excel (.xlsx)",
                        data=buffer.getvalue(),
                        file_name=f"Reporte_Tickets_SanCamilo_{hora_chile().strftime('%Y%m%d')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
            except Exception as e:
                st.error(f"Error al cargar panel de control: {e}")

            # ------------------------------------------------------------------
            # GENERADOR DE CÓDIGOS QR POR SUCURSAL (SIEMPRE DISPONIBLE EN ADMIN)
            # ------------------------------------------------------------------
            st.divider()
            with st.expander("📱 Generador de Códigos QR por Sucursal (afiches listos para imprimir)"):
                if qrcode is None:
                    st.warning("Para activar el generador de QR agrega `qrcode` en tu archivo `requirements.txt` y reinicia la app.")
                else:
                    url_default = st.secrets.get("APP_URL", "https://piloto-sancamilo.streamlit.app")
                    url_app = st.text_input(
                        "URL pública de tu portal",
                        value=url_default,
                        help="Pega aquí la dirección web exacta de tu aplicación en Streamlit Cloud.",
                        key="qr_url_base",
                    )
                    incluir_pin_qr = st.checkbox(
                        "Incluir el PIN de la sucursal impreso en el afiche",
                        value=False,
                        key="qr_incluir_pin",
                    )

                    col_qr1, col_qr2 = st.columns([1.15, 1])
                    with col_qr1:
                        suc_qr = st.selectbox(
                            "Selecciona una sucursal para previsualizar",
                            list(SUCURSALES.keys()),
                            key="qr_suc_sel",
                        )
                        png_afiche, url_suc = generar_afiche_qr(
                            nombre_sucursal=suc_qr,
                            url_base=url_app,
                            pin_sucursal=SUCURSALES[suc_qr]["pin"],
                            incluir_pin=incluir_pin_qr,
                        )
                        st.caption("Enlace directo que abrirá el QR:")
                        st.code(url_suc, language=None)

                        nombre_limpio = re.sub(r"[^A-Za-z0-9_-]+", "_", suc_qr).strip("_")
                        st.download_button(
                            label=f"⬇️ Descargar afiche QR ({suc_qr})",
                            data=png_afiche,
                            file_name=f"QR_{nombre_limpio}.png",
                            mime="image/png",
                            type="primary",
                            use_container_width=True,
                        )

                        zip_qrs = generar_zip_qrs(url_app, incluir_pin=incluir_pin_qr)
                        st.download_button(
                            label="📦 Descargar las 9 sucursales juntas (.zip)",
                            data=zip_qrs,
                            file_name="Afiches_QR_SanCamilo.zip",
                            mime="application/zip",
                            use_container_width=True,
                        )
                    with col_qr2:
                        st.image(png_afiche, caption=f"Vista previa · {suc_qr}", width=320)
        else:
            st.error("PIN de administración incorrecto.")
    else:
        mostrar_aviso_sancamilo("Ingresa el PIN de administración para visualizar KPIs de SLA, alertas de atraso, códigos QR y reportes Excel.")

st.markdown(
    '<div class="sc-footer">San Camilo · Desde 1884 · Portal de Gestión de Mantención y Logística</div>',
    unsafe_allow_html=True,
)
