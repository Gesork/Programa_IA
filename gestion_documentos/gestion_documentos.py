import reflex as rx
import sqlite3
from datetime import datetime
import os
from pathlib import Path
import openpyxl
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from typing import Dict, List

# Configuración de la base de datos
DB_PATH = "documentos.db"
UPLOAD_DIR = "uploaded_files"

# Crear directorio de uploads si no existe
Path(UPLOAD_DIR).mkdir(exist_ok=True)

# Función para obtener la carpeta de Descargas
def obtener_carpeta_descargas():
    """Obtiene la ruta de la carpeta Descargas del usuario"""
    home = Path.home()
    
    # Intentar diferentes ubicaciones comunes de la carpeta Descargas
    posibles_rutas = [
        home / "Downloads",  # macOS, Linux (inglés)
        home / "Descargas",  # Linux (español)
        home / "Download",   # Algunas variantes
    ]
    
    for ruta in posibles_rutas:
        if ruta.exists():
            return str(ruta)
    
    # Si no se encuentra, usar el directorio home
    return str(home)

# Inicializar base de datos
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Tabla de personas
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS personas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo TEXT UNIQUE NOT NULL,
            apellidos TEXT NOT NULL,
            nombres TEXT NOT NULL,
            facultad TEXT NOT NULL,
            fecha_registro TEXT NOT NULL
        )
    """)
    
    # Tabla de documentos
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS documentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            persona_id INTEGER NOT NULL,
            nombre_archivo TEXT NOT NULL,
            ruta_archivo TEXT NOT NULL,
            tipo_archivo TEXT NOT NULL,
            estado TEXT NOT NULL,
            fecha_subida TEXT NOT NULL,
            fecha_cumplimiento TEXT,
            observaciones TEXT,
            FOREIGN KEY (persona_id) REFERENCES personas(id)
        )
    """)
    
    conn.commit()
    conn.close()

init_db()

# Clase TypedDict para documentos
class DocumentoDict(rx.Base):
    id: int
    persona_codigo: str
    persona_nombre: str
    facultad: str
    nombre_archivo: str
    tipo_archivo: str
    estado: str
    fecha_subida: str
    fecha_cumplimiento: str
    observaciones: str

class PersonaDict(rx.Base):
    id: int
    codigo: str
    apellidos: str
    nombres: str
    facultad: str
    fecha_registro: str

class State(rx.State):
    # Formulario de persona
    codigo: str = ""
    apellidos: str = ""
    nombres: str = ""
    facultad: str = ""
    
    # Documento
    persona_seleccionada: str = ""
    estado_documento: str = "pendiente"
    observaciones: str = ""
    
    # Listas
    personas: List[PersonaDict] = []
    documentos: List[DocumentoDict] = []
    personas_opciones: list[str] = []
    
    # Mensajes
    mensaje: str = ""
    tipo_mensaje: str = ""
    
    # Vista actual
    vista_actual: str = "registrar"
    
    # SETTERS EXPLÍCITOS
    def set_codigo(self, valor: str):
        self.codigo = valor
    
    def set_apellidos(self, valor: str):
        self.apellidos = valor
    
    def set_nombres(self, valor: str):
        self.nombres = valor
    
    def set_facultad(self, valor: str):
        self.facultad = valor
    
    def set_persona_seleccionada(self, valor: str):
        self.persona_seleccionada = valor
    
    def set_estado_documento(self, valor: str):
        self.estado_documento = valor
    
    def set_observaciones(self, valor: str):
        self.observaciones = valor
    
    def cargar_personas(self):
        """Cargar todas las personas de la BD"""
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM personas ORDER BY apellidos")
        rows = cursor.fetchall()
        conn.close()
        
        self.personas = [
            PersonaDict(
                id=row[0],
                codigo=row[1],
                apellidos=row[2],
                nombres=row[3],
                facultad=row[4],
                fecha_registro=row[5]
            )
            for row in rows
        ]
        
        # Crear lista de opciones para el select
        self.personas_opciones = [
            f"{p.id}|{p.codigo} - {p.nombres} {p.apellidos}" 
            for p in self.personas
        ]
    
    def registrar_persona(self):
        """Registrar nueva persona"""
        if not all([self.codigo, self.apellidos, self.nombres, self.facultad]):
            self.mensaje = "⚠️ Todos los campos son obligatorios"
            self.tipo_mensaje = "error"
            return
        
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO personas (codigo, apellidos, nombres, facultad, fecha_registro)
                VALUES (?, ?, ?, ?, ?)
            """, (self.codigo, self.apellidos, self.nombres, self.facultad, 
                  datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            conn.commit()
            conn.close()
            
            self.mensaje = f"✅ Persona registrada: {self.nombres} {self.apellidos}"
            self.tipo_mensaje = "success"
            
            # Limpiar formulario
            self.codigo = ""
            self.apellidos = ""
            self.nombres = ""
            self.facultad = ""
            
            self.cargar_personas()
            
        except sqlite3.IntegrityError:
            self.mensaje = "❌ El código ya existe"
            self.tipo_mensaje = "error"
    
    async def manejar_subida(self, files: list[rx.UploadFile]):
        """Manejar subida de archivos"""
        if not self.persona_seleccionada:
            self.mensaje = "⚠️ Selecciona una persona primero"
            self.tipo_mensaje = "error"
            return
        
        # Extraer el ID de la persona seleccionada
        persona_id = self.persona_seleccionada.split("|")[0]
        
        for file in files:
            # Guardar archivo
            upload_data = await file.read()
            filename = file.filename
            filepath = os.path.join(UPLOAD_DIR, f"{datetime.now().timestamp()}_{filename}")
            
            with open(filepath, "wb") as f:
                f.write(upload_data)
            
            # Guardar en BD
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO documentos 
                (persona_id, nombre_archivo, ruta_archivo, tipo_archivo, estado, fecha_subida, observaciones)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                int(persona_id),
                filename,
                filepath,
                file.content_type or "application/octet-stream",
                self.estado_documento,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                self.observaciones
            ))
            conn.commit()
            conn.close()
            
            self.mensaje = f"✅ Documento subido: {filename}"
            self.tipo_mensaje = "success"
        
        self.cargar_documentos()
    
    def cargar_documentos(self):
        """Cargar todos los documentos"""
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT d.*, p.codigo, p.apellidos, p.nombres, p.facultad
            FROM documentos d
            JOIN personas p ON d.persona_id = p.id
            ORDER BY d.fecha_subida DESC
        """)
        rows = cursor.fetchall()
        conn.close()
        
        self.documentos = [
            DocumentoDict(
                id=row[0],
                persona_codigo=row[9],
                persona_nombre=f"{row[10]} {row[11]}",
                facultad=row[12],
                nombre_archivo=row[2],
                tipo_archivo=row[4],
                estado=row[5],
                fecha_subida=row[6],
                fecha_cumplimiento=row[7] or "",
                observaciones=row[8] or ""
            )
            for row in rows
        ]
    
    def actualizar_estado(self, doc_id: int, nuevo_estado: str):
        """Actualizar estado de documento"""
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        fecha_cumplimiento = datetime.now().strftime("%Y-%m-%d %H:%M:%S") if nuevo_estado == "cumplido" else None
        
        cursor.execute("""
            UPDATE documentos 
            SET estado = ?, fecha_cumplimiento = ?
            WHERE id = ?
        """, (nuevo_estado, fecha_cumplimiento, doc_id))
        
        conn.commit()
        conn.close()
        
        self.mensaje = f"✅ Estado actualizado a: {nuevo_estado}"
        self.tipo_mensaje = "success"
        self.cargar_documentos()
    
    def exportar_excel(self):
        """Exportar reportes a Excel - GUARDA EN DESCARGAS"""
        try:
            # Cargar datos actualizados
            self.cargar_personas()
            self.cargar_documentos()
            
            wb = openpyxl.Workbook()
            
            # Hoja de personas
            ws_personas = wb.active
            ws_personas.title = "Personas"
            ws_personas.append(["Código", "Apellidos", "Nombres", "Facultad", "Fecha Registro"])
            
            for p in self.personas:
                ws_personas.append([p.codigo, p.apellidos, p.nombres, 
                                  p.facultad, p.fecha_registro])
            
            # Hoja de documentos
            ws_docs = wb.create_sheet("Documentos")
            ws_docs.append(["Código Persona", "Nombre", "Facultad", "Archivo", 
                           "Estado", "Fecha Subida", "Fecha Cumplimiento", "Observaciones"])
            
            for d in self.documentos:
                ws_docs.append([
                    d.persona_codigo, d.persona_nombre, d.facultad,
                    d.nombre_archivo, d.estado, d.fecha_subida,
                    d.fecha_cumplimiento, d.observaciones
                ])
            
            # Guardar en la carpeta Descargas
            carpeta_descargas = obtener_carpeta_descargas()
            filename = f"reporte_urp_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
            ruta_completa = os.path.join(carpeta_descargas, filename)
            
            wb.save(ruta_completa)
            
            self.mensaje = f"✅ Excel exportado en Descargas: {filename}"
            self.tipo_mensaje = "success"
            
        except Exception as e:
            self.mensaje = f"❌ Error al exportar Excel: {str(e)}"
            self.tipo_mensaje = "error"
    
    def exportar_pdf(self):
        """Exportar reportes a PDF - GUARDA EN DESCARGAS"""
        try:
            # Cargar datos actualizados
            self.cargar_documentos()
            
            # Guardar en la carpeta Descargas
            carpeta_descargas = obtener_carpeta_descargas()
            filename = f"reporte_urp_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
            ruta_completa = os.path.join(carpeta_descargas, filename)
            
            doc = SimpleDocTemplate(ruta_completa, pagesize=A4)
            elements = []
            styles = getSampleStyleSheet()
            
            # Título
            titulo = Paragraph("<b>Universidad Ricardo Palma - Reporte de Documentos</b>", styles['Title'])
            elements.append(titulo)
            elements.append(Spacer(1, 0.3*inch))
            
            # Fecha del reporte
            fecha_reporte = Paragraph(
                f"<b>Fecha del reporte:</b> {datetime.now().strftime('%d/%m/%Y %H:%M')}",
                styles['Normal']
            )
            elements.append(fecha_reporte)
            elements.append(Spacer(1, 0.2*inch))
            
            # Estadísticas
            total = len(self.documentos)
            cumplidos = len([d for d in self.documentos if d.estado == "cumplido"])
            pendientes = len([d for d in self.documentos if d.estado == "pendiente"])
            en_proceso = len([d for d in self.documentos if d.estado == "en_proceso"])
            
            stats_text = f"""
            <b>ESTADÍSTICAS GENERALES</b><br/>
            <b>Total de documentos:</b> {total}<br/>
            <b>✅ Cumplidos:</b> {cumplidos}<br/>
            <b>⏳ En proceso:</b> {en_proceso}<br/>
            <b>⏸️ Pendientes:</b> {pendientes}<br/>
            """
            elements.append(Paragraph(stats_text, styles['Normal']))
            elements.append(Spacer(1, 0.3*inch))
            
            # Subtítulo
            subtitulo = Paragraph("<b>DETALLE DE DOCUMENTOS</b>", styles['Heading2'])
            elements.append(subtitulo)
            elements.append(Spacer(1, 0.2*inch))
            
            # Tabla de documentos
            data = [["Código", "Persona", "Archivo", "Estado", "Fecha"]]
            for d in self.documentos:
                data.append([
                    d["persona_codigo"],
                    d["persona_nombre"][:20],
                    d["nombre_archivo"][:25],
                    d["estado"],
                    d["fecha_subida"][:10]
                ])
            
            table = Table(data, colWidths=[1*inch, 1.8*inch, 2*inch, 1*inch, 1*inch])
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1B5E20')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#E8F5E9')),
                ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#388E3C'))
            ]))
            
            elements.append(table)
            doc.build(elements)
            
            self.mensaje = f"✅ PDF exportado en Descargas: {filename}"
            self.tipo_mensaje = "success"
            
        except Exception as e:
            self.mensaje = f"❌ Error al exportar PDF: {str(e)}"
            self.tipo_mensaje = "error"
    
    def cambiar_vista(self, vista: str):
        """Cambiar entre vistas"""
        self.vista_actual = vista
        if vista == "subir":
            self.cargar_personas()
        elif vista == "documentos":
            self.cargar_documentos()

def index() -> rx.Component:
    return rx.box(
        # Header con logo URP
        rx.box(
            rx.vstack(
                rx.heading(
                    "🎓 UNIVERSIDAD RICARDO PALMA",
                    size="8",
                    color="white",
                    font_weight="700",
                    letter_spacing="-0.02em"
                ),
                rx.heading(
                    "Sistema de Gestión Documental",
                    size="5",
                    color="white",
                    font_weight="400",
                    opacity="0.95"
                ),
                spacing="2",
                align_items="center"
            ),
            width="100%",
            padding="2.5em 2em",
            background="linear-gradient(135deg, #1B5E20 0%, #2E7D32 50%, #388E3C 100%)",
            box_shadow="0 4px 20px rgba(27, 94, 32, 0.3)",
            border_radius="0 0 30px 30px",
            margin_bottom="2em"
        ),
        
        # Navegación con estilo URP
        rx.box(
            rx.hstack(
                rx.button(
                    rx.icon("user-plus", size=20),
                    "Registrar Persona",
                    on_click=lambda: State.cambiar_vista("registrar"),
                    size="3",
                    variant=rx.cond(State.vista_actual == "registrar", "solid", "soft"),
                    color_scheme="grass",
                    cursor="pointer",
                    _hover={"transform": "translateY(-2px)", "box_shadow": "0 4px 12px rgba(46, 125, 50, 0.3)"}
                ),
                rx.button(
                    rx.icon("upload", size=20),
                    "Subir Documento",
                    on_click=lambda: State.cambiar_vista("subir"),
                    size="3",
                    variant=rx.cond(State.vista_actual == "subir", "solid", "soft"),
                    color_scheme="grass",
                    cursor="pointer",
                    _hover={"transform": "translateY(-2px)", "box_shadow": "0 4px 12px rgba(46, 125, 50, 0.3)"}
                ),
                rx.button(
                    rx.icon("folder-open", size=20),
                    "Ver Documentos",
                    on_click=lambda: State.cambiar_vista("documentos"),
                    size="3",
                    variant=rx.cond(State.vista_actual == "documentos", "solid", "soft"),
                    color_scheme="grass",
                    cursor="pointer",
                    _hover={"transform": "translateY(-2px)", "box_shadow": "0 4px 12px rgba(46, 125, 50, 0.3)"}
                ),
                spacing="4",
                justify="center",
                width="100%"
            ),
            padding="1.5em",
            background="white",
            border_radius="20px",
            box_shadow="0 2px 15px rgba(0,0,0,0.08)",
            margin_bottom="2em"
        ),
        
        # Mensajes con diseño mejorado
        rx.cond(
            State.mensaje != "",
            rx.box(
                rx.callout(
                    State.mensaje,
                    icon=rx.cond(State.tipo_mensaje == "error", "alert-circle", "check-circle"),
                    color_scheme=rx.cond(State.tipo_mensaje == "error", "red", "grass"),
                    size="2"
                ),
                margin_bottom="1.5em"
            )
        ),
        
        # Vista: Registrar Persona
        rx.cond(
            State.vista_actual == "registrar",
            rx.box(
                rx.card(
                    rx.vstack(
                        rx.hstack(
                            rx.icon("user-round-plus", size=28, color="#2E7D32"),
                            rx.heading("Registrar Nueva Persona", size="6", color="#1B5E20"),
                            spacing="3",
                            align_items="center"
                        ),
                        rx.divider(margin_y="1em"),
                        rx.vstack(
                            rx.box(
                                rx.text("Código Universitario", font_weight="600", color="#2E7D32", margin_bottom="0.5em"),
                                rx.input(
                                    placeholder="Ej: 2021001234",
                                    value=State.codigo,
                                    on_change=State.set_codigo,
                                    size="3",
                                    width="100%"
                                ),
                                width="100%"
                            ),
                            rx.box(
                                rx.text("Apellidos", font_weight="600", color="#2E7D32", margin_bottom="0.5em"),
                                rx.input(
                                    placeholder="Ingrese apellidos completos",
                                    value=State.apellidos,
                                    on_change=State.set_apellidos,
                                    size="3",
                                    width="100%"
                                ),
                                width="100%"
                            ),
                            rx.box(
                                rx.text("Nombres", font_weight="600", color="#2E7D32", margin_bottom="0.5em"),
                                rx.input(
                                    placeholder="Ingrese nombres completos",
                                    value=State.nombres,
                                    on_change=State.set_nombres,
                                    size="3",
                                    width="100%"
                                ),
                                width="100%"
                            ),
                            rx.box(
                                rx.text("Facultad", font_weight="600", color="#2E7D32", margin_bottom="0.5em"),
                                rx.select(
                                    ["Ingeniería", "Medicina", "Derecho", "Economía", "Educación", "Arquitectura", "Ciencias Biológicas", "Humanidades"],
                                    placeholder="Seleccione una facultad",
                                    value=State.facultad,
                                    on_change=State.set_facultad,
                                    size="3",
                                    width="100%"
                                ),
                                width="100%"
                            ),
                            rx.button(
                                rx.icon("check", size=20),
                                "Registrar Persona",
                                on_click=State.registrar_persona,
                                size="3",
                                width="100%",
                                color_scheme="grass",
                                cursor="pointer",
                                _hover={"transform": "scale(1.02)"}
                            ),
                            spacing="4",
                            width="100%"
                        ),
                        spacing="4",
                        width="100%"
                    ),
                    background="white",
                    box_shadow="0 4px 25px rgba(27, 94, 32, 0.15)",
                    border="1px solid #C8E6C9",
                    padding="2em"
                ),
                max_width="600px",
                margin="0 auto"
            )
        ),
        
        # Vista: Subir Documento
        rx.cond(
            State.vista_actual == "subir",
            rx.box(
                rx.card(
                    rx.vstack(
                        rx.hstack(
                            rx.icon("file-up", size=28, color="#2E7D32"),
                            rx.heading("Cargar Documento", size="6", color="#1B5E20"),
                            spacing="3",
                            align_items="center"
                        ),
                        rx.divider(margin_y="1em"),
                        rx.vstack(
                            rx.box(
                                rx.text("Seleccionar Persona", font_weight="600", color="#2E7D32", margin_bottom="0.5em"),
                                rx.select(
                                    State.personas_opciones,
                                    placeholder="Buscar y seleccionar persona...",
                                    value=State.persona_seleccionada,
                                    on_change=State.set_persona_seleccionada,
                                    size="3",
                                    width="100%"
                                ),
                                width="100%"
                            ),
                            rx.box(
                                rx.text("Estado del Documento", font_weight="600", color="#2E7D32", margin_bottom="0.5em"),
                                rx.select(
                                    ["pendiente", "en_proceso", "cumplido"],
                                    value=State.estado_documento,
                                    on_change=State.set_estado_documento,
                                    size="3",
                                    width="100%"
                                ),
                                width="100%"
                            ),
                            rx.box(
                                rx.text("Observaciones", font_weight="600", color="#2E7D32", margin_bottom="0.5em"),
                                rx.text_area(
                                    placeholder="Agregar notas u observaciones (opcional)",
                                    value=State.observaciones,
                                    on_change=State.set_observaciones,
                                    size="3",
                                    rows="4",
                                    width="100%"
                                ),
                                width="100%"
                            ),
                            rx.box(
                                rx.text("Archivo", font_weight="600", color="#2E7D32", margin_bottom="0.5em"),
                                rx.upload(
                                    rx.vstack(
                                        rx.icon("paperclip", size=32, color="#2E7D32"),
                                        rx.text("Haga clic o arrastre archivos aquí", font_weight="500", color="#388E3C"),
                                        rx.text("PDF, DOC, DOCX", size="2", color="gray"),
                                        spacing="2",
                                        align_items="center",
                                        padding="2em",
                                        border="2px dashed #81C784",
                                        border_radius="12px",
                                        width="100%",
                                        _hover={"background": "#F1F8E9", "border_color": "#4CAF50"}
                                    ),
                                    id="upload1",
                                    accept={
                                        "application/pdf": [".pdf"],
                                        "application/msword": [".doc"],
                                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"]
                                    },
                                    multiple=True,
                                ),
                                width="100%"
                            ),
                            rx.button(
                                rx.icon("upload", size=20),
                                "Subir Documento",
                                on_click=State.manejar_subida(rx.upload_files(upload_id="upload1")),
                                size="3",
                                width="100%",
                                color_scheme="grass",
                                cursor="pointer",
                                _hover={"transform": "scale(1.02)"}
                            ),
                            spacing="4",
                            width="100%"
                        ),
                        spacing="4",
                        width="100%"
                    ),
                    background="white",
                    box_shadow="0 4px 25px rgba(27, 94, 32, 0.15)",
                    border="1px solid #C8E6C9",
                    padding="2em"
                ),
                max_width="700px",
                margin="0 auto"
            )
        ),
        
        # Vista: Ver Documentos
        rx.cond(
            State.vista_actual == "documentos",
            rx.vstack(
                # Header de documentos con botones de exportación
                rx.box(
                    rx.hstack(
                        rx.hstack(
                            rx.icon("folder-open", size=28, color="#2E7D32"),
                            rx.heading("Gestión de Documentos", size="6", color="#1B5E20"),
                            spacing="3",
                            align_items="center"
                        ),
                        rx.spacer(),
                        rx.hstack(
                            rx.button(
                                rx.icon("file-spreadsheet", size=18),
                                "Excel",
                                on_click=State.exportar_excel,
                                color_scheme="grass",
                                size="2",
                                cursor="pointer",
                                _hover={"transform": "scale(1.05)"}
                            ),
                            rx.button(
                                rx.icon("file-text", size=18),
                                "PDF",
                                on_click=State.exportar_pdf,
                                color_scheme="grass",
                                variant="outline",
                                size="2",
                                cursor="pointer",
                                _hover={"transform": "scale(1.05)"}
                            ),
                            spacing="3"
                        ),
                        width="100%",
                        align_items="center"
                    ),
                    padding="1.5em",
                    background="white",
                    border_radius="15px",
                    box_shadow="0 2px 15px rgba(0,0,0,0.08)",
                    margin_bottom="1.5em"
                ),
                
                # Lista de documentos con cards mejoradas
                rx.foreach(
                    State.documentos,
                    lambda doc: rx.card(
                        rx.hstack(
                            # Icono del documento
                            rx.box(
                                rx.icon("file-text", size=32, color="#2E7D32"),
                                padding="1em",
                                background="#E8F5E9",
                                border_radius="12px"
                            ),
                            # Información del documento
                            rx.vstack(
                                rx.text(
                                    doc["nombre_archivo"],
                                    font_weight="700",
                                    font_size="1.1em",
                                    color="#1B5E20"
                                ),
                                rx.hstack(
                                    rx.icon("user", size=14, color="#66BB6A"),
                                    rx.text(
                                        doc["persona_nombre"],
                                        color="#388E3C",
                                        font_size="0.95em"
                                    ),
                                    rx.text("•", color="#A5D6A7"),
                                    rx.text(
                                        doc["persona_codigo"],
                                        color="#66BB6A",
                                        font_size="0.9em",
                                        font_weight="600"
                                    ),
                                    spacing="2",
                                    align_items="center"
                                ),
                                rx.hstack(
                                    rx.icon("building-2", size=14, color="#81C784"),
                                    rx.text(
                                        doc["facultad"],
                                        color="#66BB6A",
                                        font_size="0.9em"
                                    ),
                                    rx.text("•", color="#A5D6A7"),
                                    rx.icon("calendar", size=14, color="#81C784"),
                                    rx.text(
                                        doc["fecha_subida"][:10],
                                        color="#66BB6A",
                                        font_size="0.9em"
                                    ),
                                    spacing="2",
                                    align_items="center"
                                ),
                                rx.badge(
                                    rx.cond(
                                        doc["estado"] == "cumplido",
                                        "✅ Cumplido",
                                        rx.cond(
                                            doc["estado"] == "en_proceso",
                                            "⏳ En Proceso",
                                            "⏸️ Pendiente"
                                        )
                                    ),
                                    color_scheme=rx.cond(
                                        doc["estado"] == "cumplido", 
                                        "grass",
                                        rx.cond(doc["estado"] == "en_proceso", "amber", "tomato")
                                    ),
                                    size="2"
                                ),
                                align_items="start",
                                spacing="2",
                                flex="1"
                            ),
                            rx.spacer(),
                            # Botones de acción
                            rx.vstack(
                                rx.button(
                                    rx.icon("check-circle", size=16),
                                    "Cumplido",
                                    on_click=State.actualizar_estado(doc["id"], "cumplido"),
                                    size="2",
                                    color_scheme="grass",
                                    variant="soft",
                                    cursor="pointer",
                                    width="140px"
                                ),
                                rx.button(
                                    rx.icon("clock", size=16),
                                    "En Proceso",
                                    on_click=State.actualizar_estado(doc["id"], "en_proceso"),
                                    size="2",
                                    color_scheme="amber",
                                    variant="soft",
                                    cursor="pointer",
                                    width="140px"
                                ),
                                rx.button(
                                    rx.icon("pause-circle", size=16),
                                    "Pendiente",
                                    on_click=State.actualizar_estado(doc["id"], "pendiente"),
                                    size="2",
                                    color_scheme="tomato",
                                    variant="soft",
                                    cursor="pointer",
                                    width="140px"
                                ),
                                spacing="2"
                            ),
                            width="100%",
                            align_items="center",
                            spacing="4"
                        ),
                        background="white",
                        box_shadow="0 2px 12px rgba(27, 94, 32, 0.12)",
                        border="1px solid #E8F5E9",
                        margin_bottom="1em",
                        padding="1.5em",
                        _hover={"box_shadow": "0 4px 20px rgba(27, 94, 32, 0.2)", "transform": "translateY(-2px)"}
                    )
                ),
                spacing="3",
                width="100%"
            )
        ),
        
        # Footer
        rx.box(
            rx.text(
                "© 2024 Universidad Ricardo Palma - Sistema de Gestión Documental",
                color="#66BB6A",
                font_size="0.9em",
                text_align="center"
            ),
            margin_top="3em",
            padding="1.5em",
            border_top="1px solid #E8F5E9"
        ),
        
        padding="2em",
        max_width="1400px",
        margin="0 auto",
        background="linear-gradient(to bottom, #F1F8E9 0%, #FFFFFF 100%)",
        min_height="100vh"
    )

app = rx.App(
    theme=rx.theme(
        appearance="light",
        accent_color="grass"
    )
)
app.add_page(index)