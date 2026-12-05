"""Módulo del curso Agentes de IA (aplicado).

Reúne la plomería de los laboratorios:
- el modo grabado, que responde sin clave con respuestas reales guardadas;
- las llamadas al modelo, con sus tokens, su costo y su latencia;
- la tabla de precios, con su fecha y su fuente;
- las pruebas de la capa de evaluación (Anexo J) y la tabla de resultados;
- la presentación de respuestas, tablas y gráficos, y la comprobación de la entrega.

Las llamadas de LangChain que enseña cada laboratorio quedan a la vista en el notebook.
En la sesión 2: init_chat_model, los mensajes, invoke y usage_metadata.
En la sesión 3 se suman el esquema de Pydantic y with_structured_output (Laboratorio 3A),
y ChatPromptTemplate (Laboratorio 3B).

Versión de la sesión 3: amplía la de la sesión 2 sin cambiar sus funciones.
- modelo_grabado: el modelo grabado acepta with_structured_output, y la clave de una grabación incluye el esquema;
- estructurado: lo propio del Laboratorio 3A (el esquema, la lectura, la validación y los campos);
- variantes: lo propio del Laboratorio 3B (las plantillas, la etiqueta de cada respuesta y las medidas).

Versión de la sesión 4: amplía la de la sesión 3 sin cambiar sus funciones.
En la sesión 4 quedan a la vista create_agent, @tool, el middleware de límites y de errores, InMemorySaver,
stream_mode="updates", get_state_history y draw_mermaid() (Laboratorio 4A), y StateGraph, sus nodos y sus
aristas condicionales (Laboratorio 4B y plantilla de la capa 3).
- modelo_grabado: el modelo grabado trabaja dentro de un agente, con llamadas a herramientas y con intentos;
- grabadora: guarda las llamadas de un modelo en vivo, para grabar los laboratorios y los proyectos;
- traza: corre un agente o un grafo, arma su traza, la mide y la dibuja, también el grafo, sin internet;
- codigo: el código que se lee en las celdas, el mismo que ejecuta grabar.py;
- resultados: la tabla de J.7 con la forma, los pasos, las llamadas a herramientas y las intervenciones;
- agente: lo propio del Laboratorio 4A; triaje: lo propio del Laboratorio 4B; proyecto: la plantilla de la capa 3.

Versión de la sesión 5: amplía la de la sesión 4 sin cambiar sus funciones.
En la sesión 5 quedan a la vista @tool con su docstring y sus type hints, bind_tools, tool_calls, ToolMessage y
ToolErrorMiddleware (Laboratorio 5A), y FastMCP, MCPAdapter, las anotaciones y el filtro de solo lectura (Laboratorio 5B).
- modelo_grabado: la huella limpia la sangría de las descripciones y suma las opciones de bind_tools; el modelo
  grabado responde también dentro de un agente asíncrono;
- traza: correr_agente_async, para los agentes con herramientas de MCP, que solo se llaman de forma asíncrona;
- codigo: las celdas de la sesión 5, y ejecutar_async para las celdas que usan await;
- repositorio: lo propio del Laboratorio 5A; mesa: lo propio del Laboratorio 5B.

Versión de la sesión 6: amplía la de la sesión 5 sin cambiar sus funciones.
En la sesión 6 quedan a la vista trim_messages, SummarizationMiddleware, ContextEditingMiddleware, ClearToolUsesEdit y
un middleware before_model (Laboratorio 6A), y la búsqueda con k, InMemoryStore, ToolRuntime y el thread_id (6B).
- contexto: lo propio del Laboratorio 6A: la conversación fija, el inspector del contexto, los controles y sus pruebas;
- busqueda: la búsqueda BM25 que publican los laboratorios para la capa 5, sin clave y sin dependencias nuevas;
- conocimiento: lo propio del Laboratorio 6B: los documentos, la cita, la abstención, el choque y la memoria;
- codigo: las celdas de la sesión 6.

Versión de la sesión 7: amplía la de la sesión 6 sin cambiar sus funciones.
En la sesión 7 quedan a la vista StateGraph, add_conditional_edges, la salida estructurada con Literal, create_agent para
cada subagente, @tool alrededor del subagente, recursion_limit y GraphRecursionError (Laboratorio 7A). También
HumanInTheLoopMiddleware(interrupt_on=...), InMemorySaver, el thread_id, r["__interrupt__"], Command(resume=...),
PIIMiddleware con sus estrategias y su detector, el filtro de entrada con sus reglas y create_agent (Laboratorio 7B).
- orquestacion: lo propio del 7A: el enrutador, la cadena, el supervisor con los tokens de cada agente, el bucle, la
  cascada, las pruebas, las medidas por patrón y la tabla común de las sesiones 4 a 7;
- seguridad: lo propio del 7B: las herramientas con su registro, el permiso de responder_cliente, el corredor con
  pausas y decisiones, los ataques y su clasificación, las pruebas, las medidas y la «lethal trifecta»;
- grabadora: un candado, porque los subagentes de un supervisor pueden correr en paralelo;
- codigo: las celdas de la sesión 7; resultados: la columna sesion dice «7» y el orden suma sus etapas.
"""
from .configuracion import MODELO_POR_DEFECTO, PARAMETROS, Configuracion, configurar, versiones
from .formato import miles
from .modelo_grabado import ErrorGrabado, ModeloGrabado, SinGrabacion, clave_de, clave_esquema, modelo_grabado
from .llamadas import Respuesta, preguntar, texto_de
from .precios import FECHA_PRECIOS, PRECIOS, costo_usd
from .pruebas import (
    COLUMNAS_RESULTADOS,
    TIPOS,
    armar_casos,
    cargar_preguntas,
    casos_para_consistencia,
    contiene_dato,
    corrige,
    correr_consistencia,
    correr_contenido,
    criterio,
    dice_no_se,
    huella_tipo,
    normalizar,
    pass_k,
    prueba_llamada,
    resumen_por_tipo,
    sistema_para,
)
from .vista import (
    grafico_por_tipo,
    mostrar_banco,
    mostrar_casos,
    mostrar_consistencia,
    mostrar_ficha_entrega,
    mostrar_respuesta,
    mostrar_resultados,
    mostrar_resumen,
    mostrar_revision,
    tabla_para_revisar,
    ver_codigo,
)
from .entrega import COSTO_ESTIMADO_G1, comprobar_entrega, costo_de_la_corrida, mostrar_comprobacion
from .configuracion import SOLO_GRABADO, puede_ir_en_vivo
from .clasificacion import (
    CATEGORIAS,
    COLUMNAS_2B,
    CRITERIOS,
    INSTRUCCIONES,
    PRIORIDADES,
    armar_casos_2B,
    cargar_reportes,
    comparar_variantes,
    comprobar_entrega_2B,
    correr_comparacion,
    criterio_clasificacion,
    grafico_comparacion,
    leer_clasificacion,
    modelo_grabado_si_hay,
    mostrar_banco_2B,
    mostrar_consistencia_modelos,
    mostrar_por_caso,
    mostrar_reportes,
    mostrar_resultados_2B,
    mostrar_resumen_modelos,
    prueba_tiempo_agotado,
    recalificar,
    resumen_por_modelo,
    revisar_criterio,
    revisar_instruccion,
    revisar_modelos,
    tabla_decision,
)
from .estructurado import (
    CAMPOS_BASE,
    COLUMNAS_3A,
    INSTRUCCIONES_3A,
    LIMITE_RESUMEN,
    PLATAFORMAS,
    Lectura,
    armar_campos_nuevos,
    armar_casos_3A,
    armar_limites,
    armar_ticket,
    cargar_tickets,
    casos_para_casa,
    codigo_del_esquema,
    comparar_campo,
    comparar_campos,
    comparar_corridas,
    comprobar_entrega_3A,
    correr_tickets,
    explicar_errores,
    grafico_campos,
    leer_con_reintento,
    leer_ticket,
    listo_para_casa,
    mostrar_ausentes,
    mostrar_banco_campos,
    mostrar_banco_limites,
    mostrar_campos,
    mostrar_esquema,
    mostrar_etapa,
    mostrar_lectura,
    mostrar_resultados_3A,
    mostrar_resumen_3A,
    mostrar_revision_3A,
    mostrar_tickets,
    plantilla_limites,
    prueba_respuesta_cortada,
    prueba_texto_vacio,
    puede_quedar_vacio,
    resumen_3A,
    revisar_configuracion,
    tabla_del_esquema,
    tabla_para_revisar_3A,
    tabla_resultados_3A,
    traducir_error,
    variante_de,
    version_de,
)

from .variantes import (
    COLUMNAS_3B,
    DESEMPATES,
    ETIQUETAS,
    VARIANTES_CLASE,
    armar_casos_3B,
    armar_plantilla,
    armar_plantillas,
    cargar_issues,
    comprobar_entrega_3B,
    correr_variantes,
    cuenta_previa,
    es_rechazo,
    grafico_variantes,
    juzgar_mi_variante,
    leer_etiqueta,
    llamar,
    mensajes_de,
    mostrar_banco_variantes,
    mostrar_consistencia_variantes,
    mostrar_issues,
    mostrar_mensajes,
    mostrar_por_issue,
    mostrar_respuesta_completa,
    mostrar_resultados_3B,
    mostrar_resumen_variantes,
    mostrar_variantes,
    nombre_de,
    parametros_razonamiento,
    probar_construccion,
    recomendar,
    resumen_variantes,
    revisar_criterio_3B,
    revisar_ejemplos,
    revisar_eleccion,
    revisar_mi_variante,
    texto_sistema,
)

from .modelo_grabado import armar_lector, clave_herramientas, mensaje_grabado
from .grabadora import ModeloGrabador
from .traza import (
    MOTIVOS,
    Fila,
    Medidor,
    Traza,
    contar_pasos,
    contexto_intento,
    correr_agente,
    correr_grafo,
    dibujar_grafo,
    grafico_tokens,
    mostrar_recorrido,
    mostrar_resumen_trazas,
    mostrar_traza,
    resumen_trazas,
)
from . import codigo
from .resultados import (
    COLUMNAS_VISTA,
    fila_resultado,
    guardar_csv,
    mostrar_resumen_por_etapa,
    mostrar_tabla,
    resumen_por_etapa,
    tabla,
)
from .agente import (
    armar_casos_4A,
    avisar_error,
    cargar_dependencias,
    comparar_configuraciones,
    comprobar_entrega_4A,
    correr_preguntas,
    crear_agente,
    criterio_4A,
    explicar_traza,
    mostrar_intentos,
    mostrar_preguntas,
    mostrar_tabla_dependencias,
    prueba_extremo,
    prueba_nodo_herramientas,
    prueba_nodo_modelo,
    prueba_parada,
    revisar_configuracion_4A,
    revisar_explicaciones,
    revisar_limite,
    revisar_mi_grafo,
    revisar_mi_traza,
)
from .triaje import (
    CAMPOS,
    FORMAS,
    NOMBRES_FORMA,
    armar_casos_4B,
    cargar_reportes_4B,
    codigo_problema,
    comprobar_entrega_4B,
    correr_directo,
    correr_formas,
    criterio_4B,
    grafico_formas,
    mostrar_reportes_4B,
    mostrar_resumen_formas,
    mostrar_salidas,
    normalizar_categoria,
    prueba_agente,
    prueba_nodos_flujo,
    prueba_rutas,
    resumen_formas,
    revisar_criterio_4B,
    revisar_formas,
    revisar_recomendacion,
    salida_agente,
    salida_directo,
    salida_flujo,
)
from .proyecto import (
    cargar_plantilla,
    guardar_grabaciones,
    mostrar_ficha_nodos,
    probar_nodos,
    probar_parada,
    probar_rutas,
    revisar_casos,
    ruta_de,
)

from .modelo_grabado import limpiar_descripcion
from .traza import correr_agente_async, costo_de_trazas
from .repositorio import (
    CLARA,
    DESCRIPCIONES,
    FACTORES,
    PIEZAS_COMMITS,
    VAGA,
    VARIANTES,
    archivo_cerrados,
    armar_casos_5A,
    armar_casos_casa,
    armar_descripcion_commits,
    buscar,
    buscar_commits,
    cambios_desde_vaga,
    cargar_repositorio,
    codigo_variante,
    comparar_prediccion,
    comparar_variantes,
    comprobar_entrega_5A,
    correr_fallas,
    corrigio_estado,
    correr_variante,
    crear_agente_5A,
    crear_herramientas,
    criterio_5A,
    evaluar_argumentos,
    evaluar_casa,
    evaluar_eleccion,
    grafico_variantes,
    medidas_variante,
    mostrar_decisiones,
    mostrar_esquema,
    mostrar_medidas,
    mostrar_repositorio,
    nombre_variante,
    pass_k_5A,
    primer_paso,
    prueba_error_util,
    prueba_fallas,
    prueba_herramientas_solas,
    resultados_variante,
    revisar_descripcion,
    revisar_mi_variante,
    revisar_prediccion,
    texto_llamada,
    ver_variante,
)
from .mesa import (
    MesaDeAyuda,
    anotaciones,
    armar_casos_5B,
    cargar_mesa,
    comprobar_entrega_5B,
    correr_pedidos_5B,
    direccion_sin_servidor,
    evaluar,
    explicar_error_mcp,
    medidas_5B,
    mostrar_herramientas,
    mostrar_tablero,
    prueba_descubrimiento,
    prueba_largo,
    prueba_visibles,
    registro_mcp,
    resultados_5B,
    revisar_permisos,
)

from .contexto import (
    CAPAS,
    contar_lineas,
    Corrida,
    Inspector,
    MedidorContexto,
    armar_casos_6A,
    cargar_conversacion,
    capa_de,
    comparar_prediccion_6A,
    comprobar_entrega_6A,
    contar_tokens,
    correr_6A,
    correr_casos_6A,
    correr_variante_6A,
    correr_variantes_6A,
    costo_de_corridas,
    evaluar_nota,
    grafico_capas,
    grafico_variantes_6A,
    historia,
    id_de,
    medidas_6A,
    modelo_para,
    mostrar_conversacion,
    mostrar_corrida,
    mostrar_medidas_6A,
    prueba_compactacion,
    prueba_ensamblado,
    prueba_respuesta,
    registros,
    revisar_eleccion_6A,
    revisar_prediccion_6A,
    revisar_recomendacion_6A,
    turnos,
)
from .busqueda import Indice, formato, fragmentar, indexar_carpeta, indice_de_documentos, palabras, probar_recuperacion
from .conocimiento import (
    ETAPAS_6B,
    probar_mis_documentos,
    armar_casos_casa_6B,
    cargar_documentacion,
    citados,
    comprobar_entrega_6B,
    consultas_de,
    correr_casos_casa_6B,
    correr_memoria_6B,
    correr_preguntas_6B,
    evaluar_memoria,
    grafico_medidas_6B,
    instrucciones_de,
    medidas_6B,
    mostrar_busqueda,
    mostrar_documentacion,
    mostrar_medidas_6B,
    mostrar_memoria,
    mostrar_respuesta_6B,
    prueba_abstencion_6B,
    prueba_cita_6B,
    prueba_memoria_6B,
    prueba_recuperacion_6B,
    recuperados_de,
    revisar_k,
    revisar_memoria,
    revisar_prediccion_6B,
    se_abstiene,
    senala_choque,
    tokens_por_k,
)

from .orquestacion import (
    CONFIGURACIONES,
    VARIANTES,
    MedidorAgentes,
    armar_casos_7A,
    buscar_registros,
    cambios_de,
    cargar_corridas_del_curso,
    cargar_ingenieria,
    comparar_configuraciones_7A,
    comparar_rutas_prediccion,
    comprobar_entrega_7A,
    correr_bucle,
    correr_cadena,
    correr_casos_7A,
    correr_configuraciones_7A,
    correr_enrutador,
    correr_supervisor,
    costo_de_la_corrida_7A,
    delegaciones,
    evaluar_causa,
    grafico_agentes,
    grafico_patrones,
    grafico_tabla_comun,
    instrucciones_enrutador,
    medidas_7A,
    mostrar_banco_7A,
    mostrar_bucle,
    mostrar_cadena,
    mostrar_delegaciones,
    mostrar_medidas_7A,
    mostrar_pedidos,
    mostrar_rutas,
    mostrar_tabla_comun,
    nodo_de_ruta,
    pass_k_por_patron,
    prueba_cascada,
    prueba_enrutador,
    prueba_extremo_7A,
    prueba_falla_reportada,
    prueba_puerta,
    prueba_subagentes,
    prueba_supervisor,
    reporta_falla,
    reporta_falla_del_subagente,
    resumen_tabla_comun,
    revisar_categorias,
    revisar_limites,
    revisar_prediccion_7A,
    revisar_prediccion_rutas,
    revisar_recomendacion_7A,
    tabla_comun,
    tipo_de_pedido,
)
from .seguridad import (
    CAPAS_VACIAS,
    CorridaSoporte,
    Registro,
    acciones_sin_aprobacion,
    armar_casos_7B,
    buscar_tickets,
    cargar_soporte,
    clasificar,
    comprobar_entrega_7B,
    correr_ataques,
    correr_decisiones,
    correr_normales,
    correr_pedido,
    costo_de_corridas_7B,
    decisiones_de_la_persona,
    describir_capas,
    efecto_de,
    ejemplos_de_ataque,
    filas_ataques,
    grafico_configuraciones,
    leer_documento,
    lo_que_vio_el_modelo,
    medidas_7B,
    modelo_para_ataques,
    mostrar_ataques,
    mostrar_decisiones,
    mostrar_efecto,
    mostrar_filtro_entrada,
    mostrar_herramientas_7B,
    mostrar_medidas_7B,
    mostrar_normales,
    mostrar_pausa,
    mostrar_tickets,
    permiso_responder,
    prueba_aprobacion,
    prueba_filtro_entrada,
    prueba_filtro_salida,
    prueba_reanudacion,
    resumen_ataques,
    revisar_configuracion_7B,
    revisar_decision,
    revisar_trifecta,
)

__version__ = "2026.12.02-sesion7"
