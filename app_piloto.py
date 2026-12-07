import streamlit as st
import pandas as pd
import os
import io
from datetime import datetime

# --- CONFIGURACIÓN DE PÁGINA ---
st.set_page_config(
    page_title="Gestión de Contratistas - San Camilo",
    page_icon="🛠️",
    layout="wide"
)

# --- ARCHIVOS Y CARPETAS LOCALES (PARA EL PILOTO) ---
CARPETA_FOTOS = "evidencias_fotos"
ARCHIVO_VISITAS = "visitas_contratistas.csv"
ARCHIVO_INCIDENCIAS = "incidencias_sucursales.csv"

os.makedirs(CARPETA_FOTOS, exist_ok=True)

# --- LISTAS MAESTRAS (ESTANDARIZADAS PARA EVITAR ERRORES EN EXCEL) ---
CONTRATISTAS = [
    "Contratista A (Climatización)",
    "Contratista B (Electricidad)",
    "Contratista C (Gasfitería / Hidro)",
    "Contratista D (Equipos / Maquinaria)",
    "Contratista E (Infraestructura)",
    "Otro"
]

METAS_MENSUALES = {
    "Contratista A (Climatización)": 10,
    "Contratista B (Electricidad)": 10,
    "Contratista C (Gasfitería / Hidro)": 8,
    "Contratista D (Equipos / Maquinaria)": 8,
    "Contratista E (Infraestructura)": 6,
    "Otro": 4
}

SUCURSALES = [
    "Casa Matriz",
    "Sucursal 01 - Providencia",
    "Sucursal 02 - Ñuñoa",
    "Sucursal 03 - Las Condes",
    "Sucursal 04 - Centro"
]

# --- FUNCIONES AUXILIARES ---
def cargar_datos(archivo, columnas):
    if os.path.exists(archivo):
        return pd.read_csv(archivo)
    return pd.DataFrame(columns=columnas)

def guardar_foto(archivo_subido, prefijo):
    if archivo_subido is None:
        return "Sin foto"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    extension = archivo_subido.name.split(".")[-1]
    nombre_archivo = f"{prefijo}_{timestamp}.{extension}"
    ruta = os.path.join(CARPETA_FOTOS, nombre_archivo)
    with open(ruta, "wb") as f:
        f.write(archivo_subido.getbuffer())
    return ruta

def generar_excel(df_visitas, df_incidencias, df_kpi):
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_visitas.to_excel(writer, sheet_name="Visitas_Contratistas", index=False)
        df_incidencias.to_excel(writer, sheet_name="Incidencias_Sucursales", index=False)
        df_kpi.to_excel(writer, sheet_name="Indicadores_KPI", index=False)
    return output.getvalue()

# --- DETECTAR SUCURSAL DESDE CÓDIGO QR (EJ: ?sucursal=Sucursal%20Providencia) ---
sucursal_qr = st.query_params.get("sucursal", None)
indice_sucursal_default = SUCURSALES.index(sucursal_qr) if sucursal_qr in SUCURSALES else 0

# --- COLUMNAS DE LAS TABLAS ---
COLS_VISITAS = [
    "ID_Visita", "Fecha_Hora", "Contratista", "Tecnico", "Sucursal",
    "Tipo_Trabajo", "Detalle_Trabajo", "Sugerencias_Comentarios", "Ruta_Foto"
]
COLS_INCIDENCIAS = [
    "ID_Incidencia", "Fecha_Hora", "Sucursal", "Reportado_Por",
    "Contratista_Involucrado", "Motivo", "Urgencia", "Detalle_Problema",
    "Ruta_Foto", "Estado"
]

# --- ENCABEZADO ---
st.title("🛠️ Portal de Control de Contratistas - San Camilo")
st.caption("Piloto de registro en terreno, reporte de sucursales e indicadores de cumplimiento.")

# --- PESTAÑAS PRINCIPALES ---
tab_contratistas, tab_sucursales, tab_admin = st.tabs([
    "👷 Registro de Contratistas",
    "🏪 Reporte de Sucursales",
    "📊 Panel de Control (Admin)"
])

# ==============================================================================
# PESTAÑA 1: CONTRATISTAS
# ==============================================================================
with tab_contratistas:
    st.subheader("Registro de Visita Técnica")
    st.write("Complete este formulario al finalizar su trabajo en la sucursal.")

    with st.form("form_visita", clear_on_submit=True):
        col1, col2 = st.columns(2)
        with col1:
            contratista = st.selectbox("Empresa Contratista *", CONTRATISTAS)
            tecnico = st.text_input("Nombre del Técnico *")
            sucursal = st.selectbox("Sucursal *", SUCURSALES, index=indice_sucursal_default)
        with col2:
            tipo_trabajo = st.selectbox(
                "Tipo de Mantención *",
                ["Preventivo", "Correctivo", "Emergencia", "Inspección / Levantamiento"]
            )
            foto_visita = st.file_uploader(
                "Foto de evidencia (equipo reparado / orden firmada)",
                type=["jpg", "jpeg", "png"]
            )

        detalle = st.text_area("Detalle del trabajo realizado *", placeholder="Ej: Limpieza de filtros, cambio de repuesto, pruebas de presión...")
        sugerencias = st.text_area("Sugerencias o comentarios adicionales", placeholder="Ej: Se recomienda cambiar empaquetadura en la próxima visita...")

        enviado = st.form_submit_button("✅ Registrar Visita")

        if enviado:
            if not tecnico.strip() or not detalle.strip():
                st.error("Por favor completa el nombre del técnico y el detalle del trabajo.")
            else:
                df_v = cargar_datos(ARCHIVO_VISITAS, COLS_VISITAS)
                ruta_foto = guardar_foto(foto_visita, f"VIS_{contratista.replace(' ', '')}")
                nuevo_id = f"VIS-{len(df_v) + 1:04d}"

                nueva_fila = pd.DataFrame([{
                    "ID_Visita": nuevo_id,
                    "Fecha_Hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "Contratista": contratista,
                    "Tecnico": tecnico.strip(),
                    "Sucursal": sucursal,
                    "Tipo_Trabajo": tipo_trabajo,
                    "Detalle_Trabajo": detalle.strip(),
                    "Sugerencias_Comentarios": sugerencias.strip() if sugerencias.strip() else "Sin comentarios",
                    "Ruta_Foto": ruta_foto
                }])

                df_v = pd.concat([df_v, nueva_fila], ignore_index=True)
                df_v.to_csv(ARCHIVO_VISITAS, index=False)
                st.success(f"¡Visita **{nuevo_id}** registrada correctamente! Gracias.")

# ==============================================================================
# PESTAÑA 2: SUCURSALES (REPORTE DE PROBLEMAS)
# ==============================================================================
with tab_sucursales:
    st.subheader("Reporte de Incidencias con Contratistas")
    st.write("Canal directo para informar atrasos, trabajos incompletos o problemas en sucursal.")

    with st.form("form_incidencia", clear_on_submit=True):
        col1, col2 = st.columns(2)
        with col1:
            sucursal_inc = st.selectbox("Tu Sucursal *", SUCURSALES, index=indice_sucursal_default, key="suc_inc")
            reportado_por = st.text_input("Nombre del Jefe de Local / Encargado *")
            contratista_inc = st.selectbox("Contratista Involucrado *", CONTRATISTAS, key="cont_inc")
        with col2:
            motivo = st.selectbox(
                "Motivo del Reporte *",
                ["Atraso / No se presentó", "Trabajo incompleto", "Falla recurrente", "Problema de conducta / seguridad", "Otro"]
            )
            urgencia = st.select_slider("Nivel de Urgencia *", options=["Baja", "Media", "Alta", "Crítica"], value="Media")
            foto_inc = st.file_uploader("Foto de respaldo (opcional)", type=["jpg", "jpeg", "png"], key="foto_inc")

        detalle_inc = st.text_area("Describe el problema *", placeholder="Explica qué ocurrió y cuándo...")
        enviado_inc = st.form_submit_button("🚨 Enviar Reporte a Administración")

        if enviado_inc:
            if not reportado_por.strip() or not detalle_inc.strip():
                st.error("Por favor indica tu nombre y describe el problema.")
            else:
                df_i = cargar_datos(ARCHIVO_INCIDENCIAS, COLS_INCIDENCIAS)
                ruta_foto_inc = guardar_foto(foto_inc, f"INC_{sucursal_inc.replace(' ', '')}")
                nuevo_id_inc = f"INC-{len(df_i) + 1:04d}"

                nueva_inc = pd.DataFrame([{
                    "ID_Incidencia": nuevo_id_inc,
                    "Fecha_Hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "Sucursal": sucursal_inc,
                    "Reportado_Por": reportado_por.strip(),
                    "Contratista_Involucrado": contratista_inc,
                    "Motivo": motivo,
                    "Urgencia": urgencia,
                    "Detalle_Problema": detalle_inc.strip(),
                    "Ruta_Foto": ruta_foto_inc,
                    "Estado": "Abierto"
                }])

                df_i = pd.concat([df_i, nueva_inc], ignore_index=True)
                df_i.to_csv(ARCHIVO_INCIDENCIAS, index=False)
                st.warning(f"Reporte **{nuevo_id_inc}** enviado al área de Logística y Mantenimiento.")

# ==============================================================================
# PESTAÑA 3: PANEL DE CONTROL (ADMIN)
# ==============================================================================
with tab_admin:
    clave = st.text_input("Contraseña de Administrador (Piloto: admin123)", type="password")

    if clave == "admin123":
        df_visitas = cargar_datos(ARCHIVO_VISITAS, COLS_VISITAS)
        df_incidencias = cargar_datos(ARCHIVO_INCIDENCIAS, COLS_INCIDENCIAS)

        # --- FILTROS ---
        st.markdown("### Filtros de vista")
        f1, f2 = st.columns(2)
        filtro_contratista = f1.multiselect("Filtrar por Contratista", CONTRATISTAS, default=CONTRATISTAS)
        filtro_sucursal = f2.multiselect("Filtrar por Sucursal", SUCURSALES, default=SUCURSALES)

        df_v_filt = df_visitas[
            df_visitas["Contratista"].isin(filtro_contratista) &
            df_visitas["Sucursal"].isin(filtro_sucursal)
        ] if not df_visitas.empty else df_visitas

        df_i_filt = df_incidencias[
            df_incidencias["Contratista_Involucrado"].isin(filtro_contratista) &
            df_incidencias["Sucursal"].isin(filtro_sucursal)
        ] if not df_incidencias.empty else df_incidencias

        # --- KPIs SUPERIORES ---
        st.markdown("### Indicadores Clave (KPIs)")
        total_visitas = len(df_v_filt)
        con_foto = len(df_v_filt[df_v_filt["Ruta_Foto"] != "Sin foto"]) if total_visitas > 0 else 0
        pct_evidencia = (con_foto / total_visitas * 100) if total_visitas > 0 else 0
        total_incidencias = len(df_i_filt)
        inc_criticas = len(df_i_filt[df_i_filt["Urgencia"].isin(["Alta", "Crítica"])]) if total_incidencias > 0 else 0

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Total Visitas Registradas", total_visitas)
        k2.metric("% con Evidencia Fotográfica", f"{pct_evidencia:.1f}%")
        k3.metric("Incidencias Reportadas", total_incidencias)
        k4.metric("Incidencias Alta / Crítica", inc_criticas)

        # --- TABLA DE CUMPLIMIENTO POR CONTRATISTA ---
        resumen_rows = []
        for c in CONTRATISTAS:
            visitas_c = len(df_visitas[df_visitas["Contratista"] == c]) if not df_visitas.empty else 0
            inc_c = len(df_incidencias[df_incidencias["Contratista_Involucrado"] == c]) if not df_incidencias.empty else 0
            meta_c = METAS_MENSUALES.get(c, 5)
            cumplimiento = round((visitas_c / meta_c) * 100, 1)
            resumen_rows.append({
                "Contratista": c,
                "Visitas_Realizadas": visitas_c,
                "Meta_Mensual": meta_c,
                "Cumplimiento_%": cumplimiento,
                "Incidencias_Sucursales": inc_c
            })
        df_kpi = pd.DataFrame(resumen_rows)

        # --- BOTÓN DE DESCARGA EXCEL ---
        excel_bytes = generar_excel(df_visitas, df_incidencias, df_kpi)
        st.download_button(
            label="📥 Descargar Base de Datos Completa en Excel (.xlsx)",
            data=excel_bytes,
            file_name=f"Control_Contratistas_SanCamilo_{datetime.now().strftime('%Y%m%d')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

        st.divider()

        # --- VISUALIZACIÓN Y TABLAS ---
        st.markdown("#### Cumplimiento por Contratista")
        st.dataframe(df_kpi, use_container_width=True, hide_index=True)

        if not df_v_filt.empty:
            st.bar_chart(df_v_filt["Contratista"].value_counts())

        st.markdown("#### Registro Detallado de Visitas")
        st.dataframe(df_v_filt, use_container_width=True, hide_index=True)

        # Visor rápido de fotos de visitas
        fotos_disponibles = df_v_filt[df_v_filt["Ruta_Foto"] != "Sin foto"] if not df_v_filt.empty else pd.DataFrame()
        if not fotos_disponibles.empty:
            visita_sel = st.selectbox("Ver foto de evidencia de la visita:", fotos_disponibles["ID_Visita"].tolist())
            ruta_sel = fotos_disponibles[fotos_disponibles["ID_Visita"] == visita_sel]["Ruta_Foto"].values[0]
            if os.path.exists(ruta_sel):
                st.image(ruta_sel, caption=f"Evidencia {visita_sel}", width=400)

        st.markdown("#### Incidencias Reportadas por Sucursales")
        st.dataframe(df_i_filt, use_container_width=True, hide_index=True)

    elif clave != "":
        st.error("Contraseña incorrecta.")
