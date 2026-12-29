"""La ficha de cada programa del panel «Conexiones»: de que tipo es y que sabe hacer, herramienta a herramienta.

Con el programa conectado, la lista es la que da su conector, entera. Sin conectar, la que LIV conoce de haberlo
revisado. Lo que hace cada una va aqui en español; de la que no este, se ensena lo que dice su conector.
"""
from __future__ import annotations

# Por tipo, y en el orden en que se ensenan.
TIPOS = (
    ("Gestión de la empresa", ("monday", "sii")),
    ("Modelado y CAD", ("revit", "autocad", "sketchup", "blender")),
    ("Coordinación y obra", ("openbim", "bimcollab", "dalux")),
    ("Cálculo", ("gela", "cype", "edificius")),
    ("Correo, agenda y mensajes", ("gmail", "calendar", "whatsapp")),
    ("Documentos e internet", ("onedrive", "word", "excel", "opera")),
)
TIPO = {cual: tipo for tipo, suyos in TIPOS for cual in suyos}
# De quien es el programa, para reconocerlo.
CASA = {"monday": "monday.com", "sii": "Servicio de Impuestos Internos", "revit": "Autodesk", "autocad": "Autodesk", "sketchup": "Trimble",
        "blender": "Blender Foundation", "openbim": "Modelos IFC y BCF, con IfcOpenShell", "bimcollab": "KUBUS", "dalux": "Dalux", "gela": "Tu motor de cálculo",
        "cype": "CYPE Ingenieros", "edificius": "ACCA software", "gmail": "Google", "calendar": "Google", "whatsapp": "Meta",
        "onedrive": "Microsoft", "word": "Microsoft", "excel": "Microsoft", "opera": "Opera"}

HACE = {
    "monday": {
        "get_user_context": "Quién eres en Monday y tus tableros más usados", "search": "Buscar tableros, documentos y carpetas",
        "list_workspaces": "Tus espacios de trabajo", "workspace_info": "Qué hay dentro de un espacio de trabajo",
        "get_board_info": "Un tablero: grupos, columnas, vistas y dueños", "get_board_schema": "Las columnas y los grupos de un tablero",
        "get_board_items_page": "Las tareas de un tablero, con sus columnas", "get_full_board_data": "Un tablero entero, con sus tareas y avances",
        "get_board_activity": "Quién cambió qué en un tablero, y cuándo", "board_insights": "Contar, sumar y agrupar las tareas de un tablero",
        "get_updates": "Los avances y comentarios de una tarea", "get_assets": "Los archivos adjuntos",
        "fetch_file_content": "Leer un archivo adjunto", "read_docs": "Leer documentos de Monday",
        "list_users_and_teams": "Las personas y los equipos", "list_automations": "Las automatizaciones de un tablero",
        "get_automation_runs": "Las ejecuciones de las automatizaciones, y las que fallaron",
        "get_automation_statistics": "Cuántas automatizaciones se han ejecutado y con qué resultado",
        "get_form": "Un formulario y sus preguntas", "get_column_type_info": "Cómo se rellena un tipo de columna",
        "get_monday_dev_sprints_boards": "Los tableros de sprints", "get_sprint_summary": "El resumen de un sprint",
        "get_sprints_metadata": "Los sprints y sus fechas", "get_notetaker_meetings": "Las reuniones que apuntó el asistente de Monday",
        "get_monday_knowledge": "La ayuda oficial de Monday", "get_object_schemas": "Los tipos de objeto de la cuenta",
        "check_template_status": "Cómo va una plantilla que se está creando", "fetch_custom_activity": "Los tipos de actividad propios",
        "create_item": "Crear una tarea", "change_item_column_values": "Cambiar los datos de una tarea",
        "create_update": "Escribir un avance en una tarea", "create_board": "Crear un tablero", "create_group": "Crear un grupo",
        "create_column": "Crear una columna", "create_doc": "Crear un documento", "add_content_to_doc": "Añadir texto a un documento",
        "update_doc": "Cambiar un documento", "create_workspace": "Crear un espacio de trabajo", "update_workspace": "Cambiar un espacio de trabajo",
        "create_folder": "Crear una carpeta", "update_folder": "Cambiar una carpeta", "move_object": "Mover un tablero o una carpeta",
        "create_dashboard": "Crear un panel de gráficos", "create_widget": "Añadir un gráfico a un panel", "create_form": "Crear un formulario",
        "update_form": "Cambiar un formulario", "form_questions_editor": "Cambiar las preguntas de un formulario",
        "create_notification": "Avisar a una persona dentro de Monday", "create_automation": "Crear una automatización",
        "manage_automations": "Encender, apagar o borrar automatizaciones", "delete_item": "Borrar una tarea", "delete_column": "Borrar una columna",
        "delete_board": "Borrar un tablero", "delete_group": "Borrar un grupo",
        "all_monday_api": "Órdenes libres a su API", "all_api_write": "Órdenes libres que cambian datos", "all_api_read": "Consultas libres a su API",
        "get_graphql_schema": "El plano interno de su API", "get_type_details": "Detalles internos de su API",
        "manage_tools": "Cambiar qué herramientas da el conector", "submit_bug_or_feature_request": "Escribir a Monday en tu nombre",
        "all_widgets_schema": "El plano interno de los gráficos",
        "aprender_monday": "Recorrer tu Monday para conocerlo", "estado_monday": "Mirar cómo van tus tableros",
        "create_items": "Crear tareas", "update_items": "Cambiar tareas", "move_item_to_group": "Mover una tarea de grupo",
        "create_updates": "Escribir avances en tareas", "update_column": "Cambiar una columna", "create_view": "Crear una vista",
        "update_view": "Cambiar una vista", "undo_action": "Deshacer un cambio", "configure_ai_column": "Configurar una columna con IA",
        "use_template": "Crear un tablero desde una plantilla"},
    "gmail": {
        "search_threads": "Buscar conversaciones", "get_thread": "Leer una conversación entera", "get_message": "Leer un correo",
        "list_drafts": "Tus borradores", "get_draft": "Leer un borrador", "list_labels": "Tus etiquetas", "list_filters": "Tus filtros",
        "create_draft": "Dejar un borrador preparado", "update_draft": "Cambiar un borrador", "delete_draft": "Borrar un borrador",
        "send_message": "Enviar", "reply": "Responder", "forward": "Reenviar", "trash_message": "Tirar un correo a la papelera",
        "trash_thread": "Tirar una conversación a la papelera", "create_filter": "Crear filtros", "create_label": "Crear etiquetas"},
    "calendar": {
        "list_events": "Tus citas de un día o una semana", "search_events": "Buscar citas", "get_event": "Una cita con sus invitados",
        "list_calendars": "Tus calendarios", "suggest_time": "Buscar un hueco libre para varias personas",
        "create_event": "Crear una cita, con su enlace de Meet", "update_event": "Mover o cambiar una cita", "delete_event": "Borrar una cita",
        "respond_to_event": "Aceptar o rechazar una invitación"},
    "revit": {
        "ping": "Comprobar que Revit contesta", "list_revit_instances": "Los Revit abiertos", "select_revit_instance": "Elegir con cuál trabajar",
        "query_elements": "Buscar elementos por categoría, tipo, nivel o parámetro", "query_sql": "Consultar el modelo como una tabla",
        "sync_db": "Poner al día la copia para consultas", "stage_sql": "Preparar cambios para revisarlos antes",
        "inspect_family": "Una familia: tipos y parámetros", "inspect_model_file": "Un archivo RVT sin abrirlo",
        "inspect_element_geometry": "La forma y las medidas de un elemento", "inspect_schema": "Qué se puede consultar del modelo",
        "check_intersections": "Choques entre elementos", "export_view_image": "Una imagen de la vista", "export_schedule": "Sacar una tabla de planificación",
        "get_job_status": "Cómo va un trabajo largo", "describe_tool": "Cómo se usa una herramienta", "knowledge_health": "Estado de sus notas",
        "recall_knowledge": "Lo que ya aprendió del modelo", "revit_api_lookup": "Consultar la API de Revit",
        "manage_documents": "Abrir, guardar y sincronizar modelos", "manage_parameters": "Ver o cambiar parámetros",
        "manage_selection": "Ver o cambiar lo seleccionado", "manage_dimensions": "Ver o crear cotas", "family_parameters": "Parámetros de familia",
        "manage_dialogs": "Los avisos que saca Revit", "apply_changes": "Aplicar los cambios preparados", "execute_csharp": "Scripts de C#",
        "create_elements": "Crear elementos: muros, niveles, familias…", "transform_elements": "Mover, girar, copiar o borrar elementos",
        "visual_override": "Colores y visibilidad en una vista"},
    "autocad": {
        "dwg_health": "Comprobar que AutoCAD contesta", "dwg_get_drawing_info": "El dibujo abierto: unidades, límites y contenido",
        "dwg_get_drawing_profile": "Cómo está organizado el dibujo", "dwg_list_layers": "Las capas", "dwg_list_blocks": "Los bloques y cuántos hay",
        "dwg_get_block_attributes": "Los atributos de los bloques", "dwg_query_entities": "Buscar objetos por tipo, capa o zona",
        "dwg_count_entities": "Contar objetos", "dwg_get_entity_properties": "Las propiedades de un objeto", "dwg_get_selected_texts": "Los textos seleccionados",
        "dwg_get_variables": "Las variables del dibujo", "dwg_list_open_documents": "Los dibujos abiertos", "dwg_list_recent_drawings": "Los dibujos recientes",
        "dwg_activate_document": "Pasar a otro dibujo abierto", "dwg_select_by_layer": "Seleccionar por capa", "dwg_select_by_type": "Seleccionar por tipo",
        "dwg_zoom_extents": "Encuadrar todo", "dwg_zoom_to_entity": "Encuadrar un objeto", "dwg_zoom_window": "Encuadrar una zona",
        "dwg_restore_view": "Ir a una vista guardada", "dwg_survey_change_impact": "Qué tocaría un cambio, antes de hacerlo",
        "dwg_get_change_records": "Los cambios hechos", "dwg_cluster_bands": "Agrupar objetos por filas o columnas",
        "dwg_get_current_target": "Con qué AutoCAD se trabaja", "dwg_list_available_targets": "Los AutoCAD abiertos", "dwg_switch_target": "Cambiar de AutoCAD",
        "dwg_get_report_history": "Los informes anteriores", "dwg_get_workflow": "Los pasos recomendados para una tarea", "dwg_inspect_lisp": "Revisar un AutoLISP sin ejecutarlo",
        "dwg_run_lisp": "Ejecutar AutoLISP", "dwg_send_code": "Ejecutar código",
        "dwg_save_drawing": "Guardar el dibujo", "dwg_open_drawing": "Abrir un dibujo", "dwg_export_dxf": "Exportar a DXF",
        "dwg_batch_execute": "Varios cambios de una vez", "dwg_purge_drawing": "Limpiar lo que no se usa", "dwg_erase_entities": "Borrar objetos",
        "dwg_move_entities": "Mover objetos", "dwg_copy_entities": "Copiar objetos", "dwg_rotate_entities": "Girar objetos",
        "dwg_scale_entities": "Escalar objetos", "dwg_offset_entities": "Hacer una paralela", "dwg_change_color": "Cambiar el color",
        "dwg_change_layer": "Cambiar de capa", "dwg_create_layer": "Crear una capa", "dwg_create_line": "Dibujar una línea",
        "dwg_create_polyline": "Dibujar una polilínea", "dwg_create_rectangle": "Dibujar un rectángulo", "dwg_create_circle": "Dibujar un círculo",
        "dwg_create_arc": "Dibujar un arco", "dwg_create_ellipse": "Dibujar una elipse", "dwg_create_point": "Poner un punto",
        "dwg_create_text": "Escribir un texto", "dwg_create_mtext": "Escribir un párrafo", "dwg_create_table": "Poner una tabla",
        "dwg_create_leader": "Poner una directriz", "dwg_create_linear_dimension": "Acotar", "dwg_create_aligned_dimension": "Acotar en línea",
        "dwg_create_radial_dimension": "Acotar un radio", "dwg_create_diameter_dimension": "Acotar un diámetro",
        "dwg_insert_block": "Insertar un bloque", "dwg_explode_block": "Descomponer un bloque", "dwg_set_block_attributes": "Rellenar los atributos de un bloque",
        "dwg_attach_image": "Poner una imagen", "dwg_update_texts": "Cambiar textos", "dwg_translate_and_rewrite": "Traducir textos",
        "dwg_collapse_and_rewrite": "Juntar y reescribir textos", "dwg_apply_unicode_style": "Cambiar el estilo de los textos",
        "dwg_set_system_variable": "Cambiar una variable del dibujo", "dwg_capture_view_image": "Una imagen de la vista",
        "dwg_inspect_view_region": "Mirar una zona de cerca", "dwg_record_change": "Apuntar un cambio"},
    "blender": {
        "get_scene_info": "Los objetos de la escena", "look": "Mirar la escena", "viewport_capture": "Una imagen de la vista",
        "viewport_latest": "La última imagen", "viewport_pick": "Qué hay en un punto de la vista", "open_viewport": "Abrir la vista",
        "search_mentions": "Buscar un objeto por su nombre", "get_addon_status": "Cómo está el complemento",
        "execute_blender_code": "Modelar con scripts de Python", "generate_3d": "Generar modelos con servicios de pago",
        "generate_image": "Generar imágenes con servicios de pago", "generate_video": "Generar vídeo con servicios de pago",
        "render_cloud": "Renderizar en la nube, de pago"},
    "sketchup": {
        "estado": "El modelo abierto y sus unidades", "mirar_modelo": "Grupos, componentes y medidas", "revisar_modelo": "Sólidos, escalas y ejes mal puestos",
        "ver": "Una imagen del modelo", "boceto": "Dibujar un equipo antes de ponerlo", "crear_equipo": "Poner un equipo en el modelo"},
    "gela": {
        "gela.list_modules": "Los módulos de cálculo", "gela.get_project_context": "Abrir un proyecto de GELA y leerlo",
        "gela.validate_inputs": "Revisar que los datos estén completos", "gela.run_calculation": "Calcular ductos, codos, tes, secciones o un proyecto",
        "gela.preview_report": "Ver la memoria antes de guardarla", "gela.export_report": "Guardar la memoria o las tablas"},
    "dalux": {
        "proyectos": "Las obras a las que tienes acceso", "resumen": "Cómo va una obra", "incidencias": "Las incidencias, con filtros",
        "incidencia": "Una incidencia con su historia", "foto": "Las fotos de una incidencia", "formularios": "Los formularios y listas de comprobación",
        "archivos": "Los planos, modelos y documentos"},
    "bimcollab": {
        "proyectos": "Los proyectos de tu espacio", "resumen": "Cómo va un proyecto", "incidencias": "Las incidencias, con filtros",
        "incidencia": "Una incidencia con sus comentarios y objetos", "foto": "Las capturas de una incidencia", "opciones": "Tipos, prioridades, hitos y personas"},
    "openbim": {
        "estado": "Los modelos abiertos", "ver_modelo": "Qué lleva un IFC", "buscar_elementos": "Buscar elementos por tipo, planta o propiedad",
        "ver_elemento": "Un elemento con todos sus datos", "cubicar": "Sumar longitudes, áreas y volúmenes", "ver": "Una imagen del modelo",
        "comparar_modelos": "Qué ha cambiado entre dos entregas", "buscar_choques": "Choques entre disciplinas, medidos", "ver_choques": "La lista de choques encontrados",
        "seguir_choques": "Qué choques siguen, son nuevos o se han resuelto", "revisar_reglas": "Comprobar un modelo con reglas IDS",
        "revisar_red": "Si una red de ductos está entera", "datos_red": "Los datos de cada tramo", "leer_bcf": "Leer incidencias BCF",
        "imagen_bcf": "La captura de una incidencia", "cruzar_bcf": "Qué incidencias siguen chocando"},
    "cype": {
        "estado": "Cómo está la conexión", "proyectos": "Tus obras de CYPE", "proyecto": "Los documentos de una obra",
        "resultados": "Los datos de cada tramo y recinto", "contrastar": "Comparar los ductos con tu motor GELA"},
    "edificius": {
        "estado": "Cómo está la conexión", "revisar_exportacion": "Si la red exportada está entera", "datos_red": "Los datos de cada tramo",
        "comprobar_vuelta": "Qué se perdió a la ida y a la vuelta"},
}


def _corta(texto, largo: int = 150) -> str:
    llano = " ".join(str(texto or "").split())
    frase = llano.split(". ")[0].rstrip(".")
    return frase if len(frase) <= largo else frase[:largo - 1].rstrip() + "…"


def herramientas(p, lista, clase) -> list[dict]:
    """Lo que sabe hacer, con lo que pasa al usarla. `lista`, lo que dijo su conector al abrirlo: [[nombre, texto]];
    vacia, si nunca se ha abierto. `clase` es la de programas.py."""
    dichas = HACE.get(p.id, {})
    if lista:
        todas = [(str(n), str(d)) for n, d in lista]
    else:
        todas = [(n, "") for n in sorted(p.lee | p.codigo | p.nunca | set(p.segun), key=lambda n: (list(dichas).index(n) if n in dichas else 999, n))]
    out = []
    for nombre, dice in todas:
        como = "segun" if nombre in p.segun else clase(p, nombre, {})
        out.append({"n": nombre, "d": dichas.get(nombre) or _corta(dice) or nombre.replace("dwg_", "").replace("_", " "), "como": como})
    return out
