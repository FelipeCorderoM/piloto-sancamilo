import streamlit as st
import pandas as pd
import os
import io
import smtplib
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.image import MIMEImage

# --- CONFIGURACIÓN DE PÁGINA ---
st.set_page_config(
    page_title="Creación de Requerimiento - San Camilo",
    page_icon="🎫",
    layout="wide"
)

# --- ARCHIVOS Y CARPETAS ---
CARPETA_FOTOS = "evidencias_tickets"
ARCHIVO_TICKETS = "tickets_sancamilo.csv"
os.makedirs(CARPETA_FOTOS, exist_ok=True)

# --- CORREOS DE SIMULACIÓN PARA EL PILOTO ---
EMAIL_SUCURSAL_SIM = "practicalog01@sancamilo.com"
EMAIL_CONTRATISTA_SIM = "felipecorderomorales23@gmail.com"
EMAIL_MAESTRO_SIM = "felipe.cordero1@cloud.uautonoma.cl"

# --- CATÁLOGO INTELIGENTE: CONTRATISTAS -> EQUIPOS / ÍTEMS ---
CATALOGO_CONTRATISTAS = {
    "Lean": [
        "Hornos de panadería",
        "Batidora / Amasadora",
        "Laminadora / Sobadora",
        "Otro equipo de producción"
    ],
    "Marsol": [
        "Freezer / Congelador",
        "Vitrina refrigerada",
        "Cámara de frío",
        "Mesón refrigerado",
        "Otro equipo de frío"
    ],
    "Clima": [
        "Aire acondicionado",
        "Cortina de aire",
        "Extractor / Campana",
        "Sistema de ventilación",
        "Otro climatización"
    ],
    "Gruman": [
        "Tablero eléctrico",
        "Iluminación / Focos",
        "Enchufes / Cableado",
        "Grupo electrógeno",
        "Otro eléctrico"
    ],
    "Hidro": [
        "Bomba de agua",
        "Cañerías / Filtración",
        "Desagüe / Alcantarillado",
        "Calefont / Termo eléctrico",
        "Otro sanitario"
    ],
    "Pelp": [
        "Estantería / Mobiliario",
        "Puertas / Cerraduras",
        "Pisos / Cerámicas",
        "Infraestructura / Pintura",
        "Otro infraestructura"
    ],
    "Ayez": [
        "Sistema de alarmas",
        "Cámaras de seguridad (CCTV)",
        "Control de acceso",
        "Otro seguridad / varios"
    ]
}

SUCURSALES = [
    "Casa Matriz",
    "Sucursal Providencia",
    "Sucursal Ñuñoa",
    "Sucursal Las Condes",
    "Sucursal Santiago Centro",
    "Sucursal Maipú"
]

# --- SLA EN HORAS SEGÚN GRAVEDAD ---
SLA_HORAS = {
    "Emergencia": 4,
    "Correctivo": 48,
    "Preventivo": 168  # 7 días
}

COLS_TICKETS = [
    "ID_Ticket", "Fecha_Creacion", "Fecha_Limite_SLA", "Fecha_Resolucion",
    "Estado", "Contratista", "Sucursal", "Solicitado_Por",
    "Equipo_Item", "Zona_Afectada", "Gravedad", "Descripcion_Problema",
    "Foto_Problema", "Tecnico_Asignado", "Comentarios_Resolucion", "Foto_Solucion"
]

# --- FUNCIONES AUXILIARES ---
def cargar_tickets():
    if os.path.exists(ARCHIVO_TICKETS):
        return pd.read_csv(ARCHIVO_TICKETS)
    return pd.DataFrame(columns=COLS_TICKETS)

def guardar_tickets(df):
    df.to_csv(ARCHIVO_TICKETS, index=False)

def guardar_foto(archivo_subido, prefijo):
    if archivo_subido is None:
        return "Sin foto"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    extension = archivo_subido.name.split(".")[-1]
    nombre = f"{prefijo}_{timestamp}.{extension}"
    ruta = os.path.join(CARPETA_FOTOS, nombre)
    with open(ruta, "wb") as f:
        f.write(archivo_subido.getbuffer())
    return ruta

def evaluar_sla(row):
    ahora = datetime.now()
    try:
        limite = datetime.strptime(str(row["Fecha_Limite_SLA"]), "%Y-%m-%d %H:%M:%S")
    except Exception:
        return "Sin SLA"

    if row["Estado"] in ["Resuelto", "Cerrado"]:
        try:
            res = datetime.strptime(str(row["Fecha_Resolucion"]), "%Y-%m-%d %H:%M:%S")
            return "Cumplido a tiempo" if res <= limite else "Resuelto fuera de plazo"
        except Exception:
            return "Cumplido"
    else:
        return "🔴 Atrasado" if ahora > limite else "🟢 En plazo"

def enviar_correo(destinatario, asunto, cuerpo_html, ruta_foto=None):
    # Lee credenciales desde Streamlit Secrets (para no exponer tu clave en GitHub)
    if "EMAIL_REMITENTE" not in st.secrets or "EMAIL_PASSWORD" not in st.secrets:
        return False, "Falta configurar EMAIL_REMITENTE y EMAIL_PASSWORD en Streamlit Secrets."

    remitente = st.secrets["EMAIL_REMITENTE"]
    password = st.secrets["EMAIL_PASSWORD"]

    msg = MIMEMultipart()
    msg["From"] = remitente
    msg["To"] = destinatario
    msg["Subject"] = asunto
    msg.attach(MIMEText(cuerpo_html, "html"))

    if ruta_foto and ruta_foto != "Sin foto" and os.path.exists(ruta_foto):
        with open(ruta_foto, "rb") as f:
            img = MIMEImage(f.read())
            img.add_header("Content-Disposition", "attachment", filename=os.path.basename(ruta_foto))
            msg.attach(img)

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(remitente, password)
            server.send_message(msg)
        return True, "OK"
    except Exception as e:
        return False, str(e)

def disparar_triple_correo(ticket):
    id_t = ticket["ID_Ticket"]
    # 1. Correo a la Sucursal
    asunto_suc = f"[San Camilo] Requerimiento {id_t} recibido ({ticket['Gravedad']})"
    cuerpo_suc = f"""
    <h3>Tu requerimiento ha sido registrado correctamente</h3>
    <p>Hola <b>{ticket['Solicitado_Por']}</b>,</p>
    <p>Confirmamos que tu ticket <b>{id_t}</b> ya fue tomado y derivado al contratista <b>{ticket['Contratista']}</b>.
    En la brevedad te darán una respuesta o solución.</p>
    <ul>
        <li><b>Sucursal:</b> {ticket['Sucursal']}</li>
        <li><b>Equipo / Ítem:</b> {ticket['Equipo_Item']}</li>
        <li><b>Zona:</b> {ticket['Zona_Afectada']}</li>
        <li><b>Gravedad:</b> {ticket['Gravedad']} (Plazo SLA: {ticket['Fecha_Limite_SLA']})</li>
    </ul>
    """

    # 2. Correo al Contratista
    asunto_cont = f"[NUEVO TICKET {id_t}] {ticket['Sucursal']} - {ticket['Gravedad']}"
    cuerpo_cont = f"""
    <h3>Nuevo requerimiento asignado a {ticket['Contratista']}</h3>
    <p>La sucursal <b>{ticket['Sucursal']}</b> ha generado el siguiente requerimiento:</p>
    <ul>
        <li><b>ID Ticket:</b> {id_t}</li>
        <li><b>Gravedad:</b> {ticket['Gravedad']}</li>
        <li><b>Plazo máximo de atención (SLA):</b> {ticket['Fecha_Limite_SLA']}</li>
        <li><b>Equipo / Ítem:</b> {ticket['Equipo_Item']}</li>
        <li><b>Zona afectada:</b> {ticket['Zona_Afectada']}</li>
        <li><b>Solicitado por:</b> {ticket['Solicitado_Por']}</li>
        <li><b>Detalle:</b> {ticket['Descripcion_Problema']}</li>
    </ul>
    <p>Por favor gestionar a la brevedad y actualizar el estado en el portal de contratistas.</p>
    """

    # 3. Correo al Usuario Maestro
    asunto_master = f"[COPIA CONTROL - {id_t}] {ticket['Sucursal']} -> {ticket['Contratista']} ({ticket['Gravedad']})"
    cuerpo_master = f"""
    <h3>Nuevo ticket generado en plataforma San Camilo</h3>
    <ul>
        <li><b>ID Ticket:</b> {id_t}</li>
        <li><b>Sucursal:</b> {ticket['Sucursal']} (Solicita: {ticket['Solicitado_Por']})</li>
        <li><b>Contratista:</b> {ticket['Contratista']}</li>
        <li><b>Equipo / Zona:</b> {ticket['Equipo_Item']} - {ticket['Zona_Afectada']}</li>
        <li><b>Gravedad / SLA:</b> {ticket['Gravedad']} (Límite: {ticket['Fecha_Limite_SLA']})</li>
        <li><b>Detalle:</b> {ticket['Descripcion_Problema']}</li>
    </ul>
    """

    resultados = []
    for rol, dest, asu, body, adj in [
        ("Sucursal", EMAIL_SUCURSAL_SIM, asunto_suc, cuerpo_suc, None),
        ("Contratista", EMAIL_CONTRATISTA_SIM, asunto_cont, cuerpo_cont, ticket["Foto_Problema"]),
        ("Usuario Maestro", EMAIL_MAESTRO_SIM, asunto_master, cuerpo_master, ticket["Foto_Problema"])
    ]:
        ok, err = enviar_correo(dest, asu, body, adj)
        resultados.append((rol, ok, err))
    return resultados

def generar_excel(df_all, df_kpi):
    output = io.BytesIO()
    df_activos = df_all[df_all["Estado"].isin(["Abierto", "En proceso / Agendado"])]
    df_cerrados = df_all[df_all["Estado"].isin(["Resuelto", "Cerrado"])]
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_activos.to_excel(writer, sheet_name="Tickets_Activos", index=False)
        df_cerrados.to_excel(writer, sheet_name="Historico_Cerrados", index=False)
        df_kpi.to_excel(writer, sheet_name="Indicadores_KPI", index=False)
    return output.getvalue()

# --- DETECTAR SUCURSAL DESDE QR ---
sucursal_qr = st.query_params.get("sucursal", None)
idx_suc_default = SUCURSALES.index(sucursal_qr) if sucursal_qr in SUCURSALES else 0

# --- TÍTULO PRINCIPAL ---
st.title("🎫 Creación de Requerimiento - San Camilo")
st.caption("Sistema piloto de gestión de tickets, control de SLA y seguimiento de contratistas.")

tab_crear, tab_contratista, tab_admin = st.tabs([
    "📝 Creación de Requerimiento",
    "👷 Gestión de Contratistas",
    "📊 Panel de Control (Admin)"
])

# ==============================================================================
# PESTAÑA 1: CREACIÓN DE REQUERIMIENTO (SUCURSALES)
# ==============================================================================
with tab_crear:
    st.subheader("Acceso de Sucursales")
    pin_sucursal = st.text_input(
        "Ingresa el PIN de sucursal:",
        type="password",
        key="pin_sucursal"
    )

    # Cambia "1234" por el PIN de 4 dígitos que prefieras entregar a los jefes de local
    if pin_sucursal == "1234":
        st.subheader("1. Selecciona el Contratista")
        contratista_sel = st.selectbox(
            "Empresa Contratista *",
            list(CATALOGO_CONTRATISTAS.keys()),
            help="Al cambiar el contratista, la lista de equipos abajo se actualizará automáticamente."
        )

        equipos_disponibles = CATALOGO_CONTRATISTAS[contratista_sel]

        st.subheader("2. Detalle del Requerimiento")
        with st.form("form_ticket", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                sucursal = st.selectbox("Sucursal *", SUCURSALES, index=idx_suc_default)
                solicitado_por = st.text_input("Nombre del Jefe de Local / Solicitante *")
                equipo = st.selectbox("Equipo / Ítem que requiere atención *", equipos_disponibles)
            with c2:
                zona = st.text_input("Zona afectada *", placeholder="Ej: Sala de ventas, Cocina, Bodega, Acceso...")
                gravedad = st.selectbox(
                    "Nivel de Gravedad *",
                    ["Correctivo", "Preventivo", "Emergencia"],
                    help="Emergencia: SLA 4 hrs | Correctivo: SLA 48 hrs | Preventivo: SLA 7 días"
                )
                foto_prob = st.file_uploader(
                    "Foto del problema (recomendada para que el técnico lleve repuestos)",
                    type=["jpg", "jpeg", "png"]
                )

            descripcion = st.text_area(
                "Describe qué ocurrió o qué mantención se necesita *",
                placeholder="Ej: El equipo dejó de enfriar esta mañana y marca error E4 en pantalla..."
            )

            enviar = st.form_submit_button("🚀 Crear Requerimiento y Notificar")

            if enviar:
                if not solicitado_por.strip() or not zona.strip() or not descripcion.strip():
                    st.error("Por favor completa tu nombre, la zona afectada y la descripción del problema.")
                else:
                    df = cargar_tickets()
                    nuevo_id = f"REQ-{len(df) + 1:04d}"
                    ahora = datetime.now()
                    limite_sla = ahora + timedelta(hours=SLA_HORAS[gravedad])
                    ruta_foto = guardar_foto(foto_prob, f"PROB_{nuevo_id}")

                    nuevo_ticket = {
                        "ID_Ticket": nuevo_id,
                        "Fecha_Creacion": ahora.strftime("%Y-%m-%d %H:%M:%S"),
                        "Fecha_Limite_SLA": limite_sla.strftime("%Y-%m-%d %H:%M:%S"),
                        "Fecha_Resolucion": "",
                        "Estado": "Abierto",
                        "Contratista": contratista_sel,
                        "Sucursal": sucursal,
                        "Solicitado_Por": solicitado_por.strip(),
                        "Equipo_Item": equipo,
                        "Zona_Afectada": zona.strip(),
                        "Gravedad": gravedad,
                        "Descripcion_Problema": descripcion.strip(),
                        "Foto_Problema": ruta_foto,
                        "Tecnico_Asignado": "",
                        "Comentarios_Resolucion": "",
                        "Foto_Solucion": "Sin foto"
                    }

                    df = pd.concat([df, pd.DataFrame([nuevo_ticket])], ignore_index=True)
                    guardar_tickets(df)

                    st.success(f"✅ Requerimiento **{nuevo_id}** creado con éxito. Plazo límite SLA: **{nuevo_ticket['Fecha_Limite_SLA']}**")

                    # Enviar triple correo
                    with st.spinner("Enviando notificaciones por correo..."):
                        res_correos = disparar_triple_correo(nuevo_ticket)

                    errores = [f"{rol}: {err}" for rol, ok, err in res_correos if not ok]
                    if not errores:
                        st.info("📧 Se enviaron los 3 correos de notificación (Sucursal, Contratista y Usuario Maestro).")
                    else:
                        st.warning("⚠️ Ticket guardado en base de datos, pero no se pudieron enviar los correos: " + " | ".join(set([e.split(": ", 1)[1] for e in errores])))

   elif pin_sucursal != "":
        st.error("PIN incorrecto. Solicítalo al área de Logística y Mantenimiento.")

# ==============================================================================
# PESTAÑA 2: GESTIÓN DE CONTRATISTAS (ACTUALIZAR / RESOLVER TICKETS)
# ==============================================================================
with tab_contratista:
    st.subheader("Portal Privado de Contratistas")

    # Claves de prueba para el piloto (en producción conviene moverlas a Streamlit Secrets)
    CLAVES_CONTRATISTAS = {
        "lean2026": "Lean",
        "marsol2026": "Marsol",
        "clima2026": "Clima",
        "gruman2026": "Gruman",
        "hidro2026": "Hidro",
        "pelp2026": "Pelp",
        "ayez2026": "Ayez"
    }

    clave_ingresada = st.text_input(
        "Ingresa tu clave de acceso asignada:",
        type="password",
        key="clave_contratista"
    )

    if clave_ingresada in CLAVES_CONTRATISTAS:
        cont_filtro = CLAVES_CONTRATISTAS[clave_ingresada]
        st.success(f"Sesión iniciada como: **{cont_filtro}**")

        df = cargar_tickets()

        if df.empty:
            st.info("Aún no hay requerimientos registrados.")
        else:
            df_pend = df[(df["Contratista"] == cont_filtro) & (df["Estado"].isin(["Abierto", "En proceso / Agendado"]))]

            if df_pend.empty:
                st.success(f"No tienes tickets pendientes por atender, {cont_filtro}.")
            else:
                st.dataframe(
                    df_pend[["ID_Ticket", "Fecha_Creacion", "Fecha_Limite_SLA", "Estado", "Sucursal", "Equipo_Item", "Zona_Afectada", "Gravedad"]],
                    use_container_width=True, hide_index=True
                )

                ticket_sel = st.selectbox("Selecciona el Ticket a actualizar:", df_pend["ID_Ticket"].tolist())
                fila = df[df["ID_Ticket"] == ticket_sel].iloc[0]

                with st.expander("Ver detalle del problema reportado por la sucursal", expanded=True):
                    st.write(f"**Sucursal:** {fila['Sucursal']} | **Zona:** {fila['Zona_Afectada']} | **Equipo:** {fila['Equipo_Item']}")
                    st.write(f"**Descripción:** {fila['Descripcion_Problema']}")
                    if fila["Foto_Problema"] != "Sin foto" and os.path.exists(str(fila["Foto_Problema"])):
                        st.image(str(fila["Foto_Problema"]), caption="Foto reportada por sucursal", width=350)

                with st.form("form_actualizar_ticket"):
                    nuevo_estado = st.selectbox("Nuevo Estado", ["En proceso / Agendado", "Resuelto"])
                    tecnico = st.text_input("Nombre del Técnico *", value=str(fila["Tecnico_Asignado"]) if pd.notna(fila["Tecnico_Asignado"]) else "")
                    comentarios = st.text_area("Trabajo realizado / Fecha agendada *", value=str(fila["Comentarios_Resolucion"]) if pd.notna(fila["Comentarios_Resolucion"]) else "")
                    foto_sol = st.file_uploader("Foto de evidencia de solución (obligatoria al marcar Resuelto)", type=["jpg", "jpeg", "png"])

                    guardar_act = st.form_submit_button("💾 Guardar Actualización")

                    if guardar_act:
                        if not tecnico.strip() or not comentarios.strip():
                            st.error("Indica el nombre del técnico y los comentarios del trabajo.")
                        else:
                            idx = df.index[df["ID_Ticket"] == ticket_sel][0]
                            df.at[idx, "Estado"] = nuevo_estado
                            df.at[idx, "Tecnico_Asignado"] = tecnico.strip()
                            df.at[idx, "Comentarios_Resolucion"] = comentarios.strip()
                            if foto_sol is not None:
                                df.at[idx, "Foto_Solucion"] = guardar_foto(foto_sol, f"SOL_{ticket_sel}")
                            if nuevo_estado == "Resuelto":
                                df.at[idx, "Fecha_Resolucion"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                            guardar_tickets(df)
                            st.success(f"Ticket **{ticket_sel}** actualizado a **{nuevo_estado}**.")
                            st.rerun()

    elif clave_ingresada != "":
        st.error("Clave incorrecta. Verifica con el área de Logística y Mantenimiento.")

# ==============================================================================
# PESTAÑA 3: PANEL DE CONTROL (ADMIN)
# ==============================================================================
with tab_admin:
    clave = st.text_input("Contraseña de Administrador", type="password")

    if clave == "admin123":
        df = cargar_tickets()

        if df.empty:
            st.info("No hay tickets registrados todavía. Crea uno en la primera pestaña para ver el panel.")
        else:
            df["Estado_SLA"] = df.apply(evaluar_sla, axis=1)

            # --- FILTROS ---
            f1, f2, f3 = st.columns(3)
            f_cont = f1.multiselect("Contratista", list(CATALOGO_CONTRATISTAS.keys()), default=list(CATALOGO_CONTRATISTAS.keys()))
            f_suc = f2.multiselect("Sucursal", SUCURSALES, default=SUCURSALES)
            f_est = f3.multiselect("Estado", ["Abierto", "En proceso / Agendado", "Resuelto", "Cerrado"], default=["Abierto", "En proceso / Agendado", "Resuelto", "Cerrado"])

            df_f = df[df["Contratista"].isin(f_cont) & df["Sucursal"].isin(f_suc) & df["Estado"].isin(f_est)]

            # --- KPIs SUPERIORES ---
            total = len(df_f)
            activos = len(df_f[df_f["Estado"].isin(["Abierto", "En proceso / Agendado"])])
            atrasados = len(df_f[df_f["Estado_SLA"].isin(["🔴 Atrasado", "Resuelto fuera de plazo"])])
            en_plazo_pct = ((total - atrasados) / total * 100) if total > 0 else 100.0

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Total Requerimientos", total)
            k2.metric("Tickets Activos", activos)
            k3.metric("Tickets Atrasados (SLA)", atrasados)
            k4.metric("% Cumplimiento SLA", f"{en_plazo_pct:.1f}%")

            # --- TABLA DE INDICADORES POR CONTRATISTA ---
            kpi_rows = []
            for c in CATALOGO_CONTRATISTAS.keys():
                sub = df[df["Contratista"] == c]
                tot_c = len(sub)
                ab_c = len(sub[sub["Estado"].isin(["Abierto", "En proceso / Agendado"])])
                res_c = len(sub[sub["Estado"].isin(["Resuelto", "Cerrado"])])
                atr_c = len(sub[sub["Estado_SLA"].isin(["🔴 Atrasado", "Resuelto fuera de plazo"])])
                cumpl_c = round(((tot_c - atr_c) / tot_c) * 100, 1) if tot_c > 0 else 100.0
                kpi_rows.append({
                    "Contratista": c,
                    "Total_Tickets": tot_c,
                    "Activos": ab_c,
                    "Resueltos_Cerrados": res_c,
                    "Atrasados_SLA": atr_c,
                    "Cumplimiento_SLA_%": cumpl_c
                })
            df_kpi = pd.DataFrame(kpi_rows)

            # --- BOTÓN EXCEL ---
            excel_data = generar_excel(df, df_kpi)
            st.download_button(
                label="📥 Descargar Base de Datos e Indicadores (.xlsx)",
                data=excel_data,
                file_name=f"Gestion_Tickets_SanCamilo_{datetime.now().strftime('%Y%m%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

            st.divider()

            # --- CIERRE FINAL DE TICKETS RESUELTOS ---
            resueltos_por_cerrar = df[df["Estado"] == "Resuelto"]
            if not resueltos_por_cerrar.empty:
                st.markdown("#### ✅ Tickets Resueltos pendientes de Cierre Final")
                c_sel, c_btn = st.columns([3, 1])
                t_cerrar = c_sel.selectbox("Seleccionar ticket para dar conformidad y cerrar:", resueltos_por_cerrar["ID_Ticket"].tolist())
                if c_btn.button("Cerrar Ticket"):
                    idx = df.index[df["ID_Ticket"] == t_cerrar][0]
                    df.at[idx, "Estado"] = "Cerrado"
                    guardar_tickets(df)
                    st.success(f"Ticket {t_cerrar} cerrado definitivamente.")
                    st.rerun()

            st.markdown("#### Indicadores de Cumplimiento por Contratista")
            st.dataframe(df_kpi, use_container_width=True, hide_index=True)

            st.markdown("#### Base de Datos Completa de Tickets")
            st.dataframe(df_f, use_container_width=True, hide_index=True)

            # --- VISOR COMPARATIVO DE FOTOS ---
            st.markdown("#### Visor de Evidencias Fotográficas")
            t_ver = st.selectbox("Selecciona un ticket para ver sus fotos:", df_f["ID_Ticket"].tolist())
            f_ver = df_f[df_f["ID_Ticket"] == t_ver].iloc[0]
            col_fp, col_fs = st.columns(2)
            with col_fp:
                st.write("**Foto del Problema (Sucursal):**")
                if f_ver["Foto_Problema"] != "Sin foto" and os.path.exists(str(f_ver["Foto_Problema"])):
                    st.image(str(f_ver["Foto_Problema"]), width=350)
                else:
                    st.caption("Sin foto adjunta.")
            with col_fs:
                st.write("**Foto de Solución (Contratista):**")
                if f_ver["Foto_Solucion"] != "Sin foto" and os.path.exists(str(f_ver["Foto_Solucion"])):
                    st.image(str(f_ver["Foto_Solucion"]), width=350)
                else:
                    st.caption("Aún sin foto de solución.")

    elif clave != "":
        st.error("Contraseña incorrecta.")
