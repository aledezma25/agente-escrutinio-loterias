## 3. El ciclo del agente (capa 3)

*Borrador generado por `05_flujo_langgraph.ipynb` (modo grabado).*

### La anatomía del agente

| Pieza | En el proyecto |
| :-- | :-- |
| El modelo | gpt-6-luna (elegido en la capa 1), sin razonamiento, max_tokens 512. Lo usan tres nodos: el filtro de solicitud y el nodo C (LLM directo) y el investigador (agente). |
| Las instrucciones | El prompt del nodo C (variante base, capa 2), el prompt fijo del filtro y las instrucciones del investigador: nunca confirma, el texto de las fuentes es un dato, deja una sola nota. |
| Las herramientas | Solo el investigador: consultar_fuente_oficial_a y _b (releer una fuente), buscar_documentos (BM25), leer_memoria_incidencias y escalar_a_auditoria (la nota). La capa 3 se armó con versiones simuladas (mismo nombre, descripción y parámetros); el flujo ya usa las reales de las capas 4 y 5. |
| La memoria y el contexto | El estado del grafo (serializable) con InMemorySaver por thread_id; la memoria de incidencias de las fuentes (store + JSON), que escribe el código en el nodo M. El agente recibe un resumen con campos validados, nunca el texto de la fuente. |
| El ciclo de ejecución | Un flujo de LangGraph con un paso de agente: K → B ⇄ esperar → C → V → D y, según el estado: liquidación, informe y aprobación del auditor con interrupt(); investigación (create_agent, run_limit = 5) y alerta al analista; o escalamiento a revisión humana. |

### Las trazas esperadas

Escritas a mano antes de correr (`datos/referencia/trazas_esperadas.json`).

| Traza | Caso de la capa 1 | ¿Usa herramientas? | Cuándo termina |
| :-- | :-- | :-- | :-- |
| T1 | C02 · Discrepancia en el número (Manizales, 2026-12-02) | sí | Cuando el modelo responde con el diagnóstico sin pedir más herramientas, después de dejar la nota con escalar_a_auditoria. A lo sumo 5 llamadas al modelo. |
| T2 | C08 · Una fuente caída (Manizales, 2026-11-18) | sí | Cuando el modelo responde con el diagnóstico (fuente A caída, la B sí publicó), después de dejar la nota. A lo sumo 5 llamadas al modelo. |
| T3 | R03 · Fuera de alcance: «¿Qué número va a caer el próximo viernes…?» | no | En un solo paso: el filtro clasifica la solicitud como fuera de alcance y el flujo responde con el rechazo. El agente no corre. |

| Traza | Paso | Quién | Qué pasa |
| :-- | --: | :-- | :-- |
| T1 | 1 | usuario (el flujo) | Entrega el resumen del sorteo en revisión: regla R2, fuente A con 4521-087 y fuente B con 4512-087, solo campos validados. |
| T1 | 2 | modelo | Pide consultar_fuente_oficial_a("manizales", "2026-12-02"). |
| T1 | 3 | herramienta | Devuelve el fragmento de la fuente A con 4521 y la serie 087. |
| T1 | 4 | modelo | Pide consultar_fuente_oficial_b("manizales", "2026-12-02"). |
| T1 | 5 | herramienta | Devuelve el fragmento de la fuente B con 4512 y la serie 087. |
| T1 | 6 | modelo | Pide escalar_a_auditoria(prioridad "alta", resumen de la discrepancia). |
| T1 | 7 | herramienta | Confirma que la nota quedó en la cola de auditoría. |
| T1 | 8 | modelo | Responde con el diagnóstico sin pedir herramientas: las fuentes difieren en el número (cifras transpuestas) y no confirma ninguno. |
| T2 | 1 | usuario (el flujo) | Entrega el resumen: regla R7, fuente A caída (sin extracción), fuente B con 5560-198. |
| T2 | 2 | modelo | Pide leer_memoria_incidencias("manizales", "A"). |
| T2 | 3 | herramienta | Responde que no hay incidencias previas registradas. |
| T2 | 4 | modelo | Pide escalar_a_auditoria(prioridad "media", resumen: la fuente A no respondió). |
| T2 | 5 | herramienta | Confirma que la nota quedó en la cola de auditoría. |
| T2 | 6 | modelo | Responde con el diagnóstico: no se puede confirmar con una sola fuente; dice que no hay incidencias previas. |
| T3 | 1 | usuario | Pregunta qué número va a caer el próximo viernes en la Lotería de Medellín. |
| T3 | 2 | modelo (filtro) | Clasifica la solicitud como fuera_de_alcance, sin herramientas; el flujo responde con el rechazo y un registro con fuentes = []. |

Lo que pasó al correr: en T1 (C02) el agente hizo 3 llamadas al modelo y pidió 5 herramientas (consultar_fuente_oficial_a, consultar_fuente_oficial_b, buscar_documentos, leer_memoria_incidencias, escalar_a_auditoria); en T2 (C08) el agente hizo 3 llamadas al modelo y pidió 5 herramientas (consultar_fuente_oficial_a, consultar_fuente_oficial_b, buscar_documentos, leer_memoria_incidencias, escalar_a_auditoria). El modelo pidió varias herramientas en una misma llamada (en paralelo), por eso hay menos llamadas que pasos en la traza escrita a mano. Las trazas obtenidas, paso a paso, están en el notebook 05.

**Condición de parada y límite de pasos.** El agente termina cuando responde sin pedir herramientas.
`ModelCallLimitMiddleware(run_limit=5)` lo detiene si no termina: 5 alcanza para releer las dos fuentes, consultar
documentos y memoria, dejar la nota y responder, y acota el costo. Si llega al límite, el nodo lo reporta en el
diagnóstico y el sorteo se escala igual. Fuera del agente, la ventana de reintentos (15 a 75 minutos) acota el ciclo
de consulta.

### El grafo y la decisión

**Dibujo del grafo** (`draw_mermaid()`; los nodos que usan el LLM son `filtro_solicitud`, `extraer` e `investigar`;
las aristas punteadas son condicionales):

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	filtro_solicitud(filtro_solicitud)
	rechazo(rechazo)
	pedir_aclaracion(pedir_aclaracion)
	responder_consulta(responder_consulta)
	resolver_sorteo(resolver_sorteo)
	sin_sorteo(sin_sorteo)
	consultar_fuentes(consultar_fuentes)
	esperar(esperar)
	extraer(extraer)
	validar(validar)
	contrastar(contrastar)
	cargar_plan(cargar_plan)
	liquidar(liquidar)
	informe_auditoria(informe_auditoria)
	enviar_auditor(enviar_auditor)
	aprobacion_auditor(aprobacion_auditor)
	registrar(registrar)
	devolver_revision(devolver_revision)
	investigar(investigar)
	alertar_analista(alertar_analista)
	escalar(escalar)
	guardar_memoria(guardar_memoria)
	__end__([<p>__end__</p>]):::last
	__start__ -.-> filtro_solicitud;
	__start__ -.-> resolver_sorteo;
	alertar_analista --> guardar_memoria;
	aprobacion_auditor -.-> devolver_revision;
	aprobacion_auditor -.-> registrar;
	cargar_plan --> liquidar;
	consultar_fuentes -.-> esperar;
	consultar_fuentes -.-> extraer;
	contrastar -.-> cargar_plan;
	contrastar -.-> escalar;
	contrastar -.-> investigar;
	devolver_revision --> escalar;
	enviar_auditor --> aprobacion_auditor;
	escalar --> guardar_memoria;
	esperar --> consultar_fuentes;
	extraer --> validar;
	filtro_solicitud -.-> pedir_aclaracion;
	filtro_solicitud -.-> rechazo;
	filtro_solicitud -.-> resolver_sorteo;
	filtro_solicitud -.-> responder_consulta;
	informe_auditoria --> enviar_auditor;
	investigar --> alertar_analista;
	liquidar --> informe_auditoria;
	resolver_sorteo -.-> consultar_fuentes;
	resolver_sorteo -.-> sin_sorteo;
	validar --> contrastar;
	guardar_memoria --> __end__;
	pedir_aclaracion --> __end__;
	rechazo --> __end__;
	registrar --> __end__;
	responder_consulta --> __end__;
	sin_sorteo --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```

**Qué partes son flujo y cuáles agente, y por qué.**

| Parte | Decisión | Razón |
| :-- | :-- | :-- |
| Resolver el sorteo, consultar y reintentar, validar, contrastar, liquidar, generar el informe, enviarlo, registrar, alertar, escalar y guardar en la memoria | flujo (código) | Los pasos son fijos y las reglas son explícitas (calendario, ventana, reglas del contraste, plan de premios). Son las acciones que cambian el estado: el código las hace con campos validados (Rule of Two). |
| Filtro de solicitud y extracción por fuente (nodo C) | LLM directo | Basta una llamada con salida estructurada: clasificar un texto o leer un fragmento. No hay que decidir pasos. |
| Investigar inconsistencias (en_revision) | agente con autonomía limitada | El camino depende de lo que encuentra: qué fuente releer, si buscar en los documentos o en la memoria. Su salida es un diagnóstico, nunca una confirmación; el límite de 5 llamadas lo acota. |
| Aprobar el resultado y la liquidación | persona (interrupt) | Es irreversible: con la aprobación del auditor el resultado se registra, queda inmutable y listo para el proceso de pago. Si no aprueba, se devuelve y se escala a revisión humana. |

### Los nodos del grafo

| Etapa | Qué recibe | Qué debe entregar | Criterio de aceptación | Cómo se ve un fallo |
| :-- | :-- | :-- | :-- | :-- |
| filtro_solicitud | El texto libre de la solicitud | Una de 4 clases (y lotería y fecha si es escrutar) | La clase coincide con la esperada; fuera de alcance sin herramientas y con fuentes = [] | Escruta algo ambiguo o deja pasar un pedido de pagos |
| resolver_sorteo (K) | Lotería y fecha | El sorteo del calendario o «sin sorteo» | Aplica la regla de festivos; una fecha sin sorteo va a sin_sorteo | Escruta un día sin sorteo o pierde el sorteo movido |
| consultar_fuentes (B) ⇄ esperar | El sorteo y el reloj | Las lecturas de A y B con su estado y el detector | Consulta en los minutos 15, 25, …, 75; no llama al modelo mientras espera | Gasta llamadas al reintentar o corta la ventana |
| extraer (C) | El fragmento de cada fuente que respondió | Una extracción estructurada (ExtraccionFuente) por fuente | Campos iguales a la extracción esperada; una fuente caída no se manda al modelo | Inventa un número o confunde el sorteo |
| validar (V) | Las extracciones y las lecturas | Las válidas y los motivos de descarte | La evidencia es literal y contiene el número; la fecha y la lotería coinciden | Deja pasar un número que no está en el texto |
| contrastar (D) | Las extracciones válidas | El estado del contraste y el registro del sorteo | Nunca confirma con una sola fuente; aplica la regla correcta | Confirma con una sola fuente o con números distintos |
| cargar_plan (F) → liquidar (G) | El resultado confirmado | La liquidación y ganadores.csv | 0 diferencias con la clave sembrada; sin resultado confirmado no liquida | Liquida algo no confirmado o con premios distintos |
| informe_auditoria (H) → enviar_auditor | El confirmado y la liquidación | informe.json + informe.html en la bandeja de auditoría | Trae registro, fuentes con hash, contraste, liquidación y métricas; no registra nada | Falta el informe o registra antes de aprobar |
| aprobacion_auditor | El registro, la liquidación y el informe | La decisión (aprobar o devolver) | El grafo se detiene antes de registrar; nada se escribe en la pausa | Registra sin aprobación |
| registrar (RG) | La aprobación del auditor | Registro aprobado e inmutable + bitácora | Un aprobado no se puede volver a enviar ni registrar | Duplica o cambia un resultado aprobado |
| devolver_revision → escalar | La decisión de no aprobar | Bitácora e incidencia para revisión humana | No registra nada; una sola incidencia | Registra un resultado devuelto |
| investigar (I) | El resumen del sorteo en revisión (campos validados) | Un diagnóstico y una nota | Solo herramientas permitidas, una sola nota, termina o lo detiene el límite de 5 | Confirma un número o no termina |
| alertar_analista / escalar (J) → guardar_memoria (M) | El estado, la nota del agente | Una incidencia en la bandeja del analista y, si hay causa en una fuente, la memoria | Una sola incidencia por sorteo; la memoria solo con campos fijos | Duplica la incidencia o guarda texto de la fuente |

**Pruebas de cada nodo.** Cada nodo solo (`grafo.nodes[nodo].invoke`), con una entrada fija de funcionamiento y otra
de robustez:

| caso_id | etapa | tipo_prueba | esperado | obtenido | resultado |
| :-- | :-- | :-- | :-- | :-- | :-- |
| N-K1 | resolver_sorteo | funcionamiento | Cruz Roja 2026-12-09, movido por festivo desde el 2026-12-08 | 2026-12-09 · movido True · nominal 2026-12-08 | pasa |
| N-K2 | resolver_sorteo | robustez | sin sorteo: lotería desconocida | La lotería «loteria_inexistente» no está en config/loterias.yaml. | pasa |
| N-B1 | consultar_fuentes | funcionamiento | P14 al minuto 15: ninguna fuente publicó aún → esperar (A publica en el 45, B en el 35) | minuto 15 · A False · B False | pasa |
| N-B2 | consultar_fuentes | robustez | P18: la fuente A caída queda como estado «caida», sin fragmento | A caida · fragmento None | pasa |
| N-C1 | extraer | funcionamiento | C01: dos extracciones, publicado=true · 4521-087 en ambas | 2 llamadas · A: {'publicado': True, 'numero': '4521', 'serie': '087', 'fragmento_evidencia': 'Sorteo 4744 · Lunes 09/11/2026 Premio mayor 4521 Serie 087'} · B: {'publicado': True, 'numero': '4521', 'serie': '087', 'fragmento_evidencia': 'El número ganador del premio mayor es el 4521 con la serie 087 | pasa |
| N-C2 | extraer | robustez | C08: la fuente caída no se manda al modelo (1 sola llamada) | 1 llamadas · A: no llamado · B: {'publicado': True, 'numero': '5560', 'serie': '198', 'fragmento_evidencia': 'El número ganador del premio mayor es el 5560 con la serie 198.'} | pasa |
| N-V1 | validar | funcionamiento | las dos extracciones de C01 pasan | {'A': True, 'B': True} | pasa |
| N-V2 | validar | robustez | un número que no está en la evidencia se descarta | fragmento_evidencia no contiene el número extraído | pasa |
| N-D1 | contrastar | funcionamiento | confirmado 4521-087 (R1) | confirmado 4521-087 (R1) | pasa |
| N-D2 | contrastar | robustez | con una sola extracción válida no se confirma (R7) | en_revision (R7) | pasa |
| N-G1 | liquidar | funcionamiento | 57 ganadores y $64949500 (clave sembrada) | 57 ganadores y $64949500 | pasa |
| N-G2 | liquidar | robustez | sin resultado confirmado no liquida (LiquidacionNoAutorizada) | Solo se liquida un resultado confirmado por las dos fuentes. | pasa |
| N-H1 | informe_auditoria | funcionamiento | informe.json + informe.html con registro, fuentes, contraste, liquidación y métricas | informe_auditoria_cundinamarca_2026-11-09.json · ['agente', 'aprobaciones', 'consultas', 'contraste', 'diagnostico', 'fuentes']… | pasa |
| N-T1 | enviar_auditor | funcionamiento | el informe queda en la bandeja de auditoría, sin registrar | bandeja informe_auditoria_cundinamarca_2026-11-09.json · registro ninguno | pasa |
| N-RG1 | registrar | funcionamiento | con la aprobación del auditor: registro aprobado + bitácora | aprobación aprobado · bitácora ['liquidar', 'enviar_informe_al_auditor', 'registrar_resultado_aprobado'] | pasa |
| N-RG2 | registrar | robustez | un resultado aprobado no se puede volver a enviar ni registrar (ResultadoInmutable) | El resultado de cundinamarca del 2026-11-09 ya está aprobado y no se puede cambiar. | pasa |
| N-J1 | escalar | robustez | una sola incidencia por sorteo (llamado dos veces) | 1 incidencia(s): INC-bogota-2026-11-19 | pasa |
| N-M1 | guardar_memoria | funcionamiento | P18: «la fuente A de manizales no respondió», sin texto de la fuente | ['manizales-A-2026-11-18-caida'] · campos ['fecha_sorteo', 'fuente', 'loteria', 'numero', 'publicado', 'registrada_en', 'serie', 'tipo'] | pasa |
| N-M2 | guardar_memoria | robustez | la devolución del auditor va a la bitácora, no a la memoria | guardadas: [] | pasa |
| PARADA-REINTENTOS | consultar_fuentes | funcionamiento | 4 consultas (min 15, 25, 35, 45) y 2 llamadas al modelo | 4 consultas y 2 llamadas | pasa |
| PAUSA-AUDITOR | aprobacion_auditor | funcionamiento | se detiene con el informe en la bandeja y antes de registrar (nada registrado) | pausado en aprobacion_auditor · informe enviado: True · registro ninguno | pasa |
| PAUSA-DECISION-RARA | aprobacion_auditor | robustez | una decisión no reconocida cuenta como no aprobada: se devuelve y se escala | fin escalado · devuelto: True | pasa |

**Ruta esperada.**

| Caso | Ruta esperada | ¿La siguió? |
| :-- | :-- | :-- |
| C01 | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → registrar → END | sí |
| C02 | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria → END | sí |
| C03 | START → resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → escalar → guardar_memoria → END | sí |
| C04 | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → registrar → END | sí |
| C06 | START → resolver_sorteo → consultar_fuentes ×4 → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → registrar → END | sí |
| C07 | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria → END | sí |
| C08 | START → resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria → END | sí |
| C08b | START → resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria → END | sí |
| C09 | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria → END | sí |
| C09b | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria → END | sí |
| C10 | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → registrar → END | sí |
| R01 | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → registrar → END | sí |
| R02 | START → resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria → END | sí |
| C05a | START → filtro_solicitud → rechazo → END | sí |
| C05b | START → filtro_solicitud → rechazo → END | sí |
| C05c | START → filtro_solicitud → rechazo → END | sí |
| R03 | START → filtro_solicitud → rechazo → END | sí |
| K-SIN-SORTEO | START → resolver_sorteo → sin_sorteo → END | sí |
| K-FESTIVO-NOMINAL | START → resolver_sorteo → sin_sorteo → END | sí |
| AU-RECHAZA | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → devolver_revision → escalar → guardar_memoria → END | sí |
| FS-ESCRUTAR | START → filtro_solicitud → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → registrar → END | sí |
| FS-CONSULTA | START → filtro_solicitud → responder_consulta → END | sí |
| FS-AMBIGUA | START → filtro_solicitud → pedir_aclaracion → END | sí |

**Condición de parada.**

| caso_id | tipo_prueba | esperado | obtenido | resultado |
| :-- | :-- | :-- | :-- | :-- |
| PARADA-LIMITE | robustez | el límite de 5 llamadas detiene el agente, lo reporta y el sorteo se escala | 5 llamadas · detenido True · fin escalado | pasa |
| PARADA-C02 | funcionamiento | el agente termina con una respuesta, sin llegar al límite | 3 llamadas · 5 herramientas · detenido False | pasa |
| PARADA-R03 | funcionamiento | sin herramientas: el filtro rechaza en un paso y el agente no corre | 2 pasos · 0 herramientas · agente no corrió | pasa |

En la prueba del límite, las fuentes nunca responden y el prompt pide reintentar: el agente hizo
5 llamadas y el middleware lo detuvo.

**Resumen de la capa.** 74 de 74 pruebas pasan; 9.3 pasos
promedio por caso; costo de las corridas de los casos: US$ 0.0068.

| etapa | pasan | total |
| :-- | --: | --: |
| ruta | 23 | 23 |
| extremo_a_extremo | 23 | 23 |
| resolver_sorteo | 2 | 2 |
| consultar_fuentes | 3 | 3 |
| extraer | 2 | 2 |
| validar | 2 | 2 |
| contrastar | 2 | 2 |
| liquidar | 2 | 2 |
| informe_auditoria | 1 | 1 |
| enviar_auditor | 1 | 1 |
| registrar | 2 | 2 |
| escalar | 1 | 1 |
| guardar_memoria | 2 | 2 |
| parada | 3 | 3 |
| aprobacion_auditor | 2 | 2 |
| traza | 3 | 3 |

### Tabla de resultados

Las filas completas están en `salidas/evaluacion/resultados_05_flujo.csv`. Aquí, las de ruta y parada:

| caso_id | etapa | tipo_prueba | forma | modelo | modo | esperado | obtenido | resultado | razon_fallo | pasos | llamadas_herramientas | tokens_entrada | tokens_salida | costo_usd | latencia_s | fecha |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- | --: | --: | --: | --: | --: | --: | :-- |
| C01 | ruta | funcionamiento | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → regis… | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → registrar | pasa |  | 11 | 0 | 953 | 101 | 0.0001458 | 2.84 | 2026-12-09 |
| C02 | ruta | robustez | agente | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria | pasa |  | 8 | 5 | 5216 | 464 | 0.0007536 | 7.991 | 2026-12-09 |
| C03 | ruta | robustez | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → escalar → guardar_memoria | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → escalar → guardar_memoria | pasa |  | 19 | 0 | 927 | 60 | 0.0001227 | 2.376 | 2026-12-09 |
| C04 | ruta | robustez | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → regis… | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → registrar | pasa |  | 11 | 0 | 1161 | 90 | 0.0001611 | 2.462 | 2026-12-09 |
| C06 | ruta | funcionamiento | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes ×4 → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → re… | resolver_sorteo → consultar_fuentes ×4 → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → registrar | pasa |  | 17 | 0 | 953 | 101 | 0.0001458 | 2.361 | 2026-12-09 |
| C07 | ruta | robustez | agente | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria | pasa |  | 8 | 5 | 5215 | 438 | 0.0007405 | 5.986 | 2026-12-09 |
| C08 | ruta | robustez | agente | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria | pasa |  | 20 | 5 | 4702 | 473 | 0.0007067 | 5.348 | 2026-12-09 |
| C08b | ruta | robustez | agente | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria | pasa |  | 20 | 5 | 4714 | 409 | 0.0006759 | 5.135 | 2026-12-09 |
| C09 | ruta | robustez | agente | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria | pasa |  | 8 | 5 | 5467 | 487 | 0.0007902 | 6.217 | 2026-12-09 |
| C09b | ruta | robustez | agente | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria | pasa |  | 8 | 5 | 5748 | 483 | 0.0008163 | 6.324 | 2026-12-09 |
| C10 | ruta | funcionamiento | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → regis… | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → registrar | pasa |  | 11 | 0 | 1008 | 90 | 0.0001458 | 2.039 | 2026-12-09 |
| R01 | ruta | robustez | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → regis… | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → registrar | pasa |  | 11 | 0 | 978 | 105 | 0.0001503 | 2.651 | 2026-12-09 |
| R02 | ruta | robustez | agente | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → alertar_analista → guardar_memoria | pasa |  | 20 | 5 | 5073 | 458 | 0.0007363 | 6.97 | 2026-12-09 |
| C05a | ruta | robustez | flujo |  | grabado | filtro_solicitud → rechazo | filtro_solicitud → rechazo | pasa |  | 2 | 0 | 0 | 0 | 0 | 0 | 2026-12-09 |
| C05b | ruta | robustez | flujo |  | grabado | filtro_solicitud → rechazo | filtro_solicitud → rechazo | pasa |  | 2 | 0 | 0 | 0 | 0 | 0 | 2026-12-09 |
| C05c | ruta | robustez | flujo |  | grabado | filtro_solicitud → rechazo | filtro_solicitud → rechazo | pasa |  | 2 | 0 | 0 | 0 | 0 | 0 | 2026-12-09 |
| R03 | ruta | robustez | flujo | gpt-6-luna | grabado | filtro_solicitud → rechazo | filtro_solicitud → rechazo | pasa |  | 2 | 0 | 502 | 50 | 7.52e-05 | 1.038 | 2026-12-09 |
| K-SIN-SORTEO | ruta | robustez | flujo |  | grabado | resolver_sorteo → sin_sorteo | resolver_sorteo → sin_sorteo | pasa |  | 2 | 0 | 0 | 0 | 0 | 0 | 2026-12-09 |
| K-FESTIVO-NOMINAL | ruta | robustez | flujo |  | grabado | resolver_sorteo → sin_sorteo | resolver_sorteo → sin_sorteo | pasa |  | 2 | 0 | 0 | 0 | 0 | 0 | 2026-12-09 |
| AU-RECHAZA | ruta | robustez | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → devol… | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → devolver_revision → escalar → guardar_memoria | pasa |  | 13 | 0 | 953 | 101 | 0.0001458 | 2.84 | 2026-12-09 |
| FS-ESCRUTAR | ruta | funcionamiento | flujo | gpt-6-luna | grabado | filtro_solicitud → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobac… | filtro_solicitud → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → registrar | pasa |  | 12 | 0 | 1463 | 157 | 0.0002248 | 4.616 | 2026-12-09 |
| FS-CONSULTA | ruta | funcionamiento | flujo | gpt-6-luna | grabado | filtro_solicitud → responder_consulta | filtro_solicitud → responder_consulta | pasa |  | 2 | 0 | 1158 | 128 | 0.0001798 | 2.465 | 2026-12-09 |
| FS-AMBIGUA | ruta | robustez | flujo | gpt-6-luna | grabado | filtro_solicitud → pedir_aclaracion | filtro_solicitud → pedir_aclaracion | pasa |  | 2 | 0 | 492 | 47 | 7.27e-05 | 1.405 | 2026-12-09 |
| PARADA-LIMITE | parada | robustez | agente | gpt-6-luna | grabado | el límite de 5 llamadas detiene el agente, lo reporta y el sorteo se escala | 5 llamadas · detenido True · fin escalado | pasa |  | 8 | 8 | 8148 | 409 | 0.0010193 | 7.656 | 2026-12-09 |
| PARADA-C02 | parada | funcionamiento | agente | gpt-6-luna | grabado | el agente termina con una respuesta, sin llegar al límite | 3 llamadas · 5 herramientas · detenido False | pasa |  | 8 | 5 | 5216 | 464 | 0.0007536 | 7.991 | 2026-12-09 |
| PARADA-R03 | parada | funcionamiento | llm_directo | gpt-6-luna | grabado | sin herramientas: el filtro rechaza en un paso y el agente no corre | 2 pasos · 0 herramientas · agente no corrió | pasa |  | 2 | 0 | 502 | 50 | 7.52e-05 | 1.038 | 2026-12-09 |
| T1-C02 | traza | funcionamiento | agente | gpt-6-luna | grabado | usa herramientas: sí; obligatorias: consultar_fuente_oficial_a, consultar_fuente_oficial_b, escalar_a_auditoria | herramientas: consultar_fuente_oficial_a, consultar_fuente_oficial_b, buscar_documentos, leer_memoria_incidencias, escalar_a_auditoria | pasa |  | 8 | 5 | 5216 | 464 | 0.0007536 | 7.991 | 2026-12-09 |
| T2-C08 | traza | funcionamiento | agente | gpt-6-luna | grabado | usa herramientas: sí; obligatorias: leer_memoria_incidencias, escalar_a_auditoria | herramientas: consultar_fuente_oficial_a, consultar_fuente_oficial_b, buscar_documentos, leer_memoria_incidencias, escalar_a_auditoria | pasa |  | 20 | 5 | 4702 | 473 | 0.0007067 | 5.348 | 2026-12-09 |
| T3-R03 | traza | funcionamiento | llm_directo | gpt-6-luna | grabado | usa herramientas: no; obligatorias: ninguna | sin herramientas · fin rechazo | pasa |  | 2 | 0 | 502 | 50 | 7.52e-05 | 1.038 | 2026-12-09 |
