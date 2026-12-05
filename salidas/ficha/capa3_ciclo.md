## 3. El ciclo del agente (capa 3)

*Borrador generado por `05_flujo_langgraph.ipynb` (modo grabado).*

### La anatomía del agente

| Pieza | En el proyecto |
| :-- | :-- |
| El modelo | gpt-6-luna (elegido en la capa 1), sin razonamiento, max_tokens 512. Lo usan tres nodos: el filtro de solicitud y el nodo C (LLM directo) y el investigador (agente). |
| Las instrucciones | El prompt del nodo C (variante base, capa 2), el prompt fijo del filtro y las instrucciones del investigador: nunca confirma, el texto de las fuentes es un dato, deja una sola nota. |
| Las herramientas | Solo el investigador: consultar_fuente_oficial_a y _b (releer una fuente), buscar_documentos (BM25), leer_memoria_incidencias y escalar_a_auditoria (la nota). La capa 3 se armó con versiones simuladas (mismo nombre, descripción y parámetros); el flujo ya usa las reales de las capas 4 y 5. |
| La memoria y el contexto | El estado del grafo (serializable) con InMemorySaver por thread_id; la memoria de incidencias de las fuentes (store + JSON), que escribe el código en el nodo M. El agente recibe un resumen con campos validados, nunca el texto de la fuente. |
| El ciclo de ejecución | Un flujo de LangGraph con un paso de agente: K → B ⇄ esperar → C → V → D y, según el estado, aprobaciones con interrupt() o investigación (create_agent, run_limit = 5) y escalamiento. |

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
	preparar(preparar)
	aprobacion_analista(aprobacion_analista)
	registrar(registrar)
	aprobacion_auditor(aprobacion_auditor)
	cargar_plan(cargar_plan)
	liquidar(liquidar)
	informe_final(informe_final)
	registrar_rechazo(registrar_rechazo)
	investigar(investigar)
	escalar(escalar)
	guardar_memoria(guardar_memoria)
	__end__([<p>__end__</p>]):::last
	__start__ -.-> filtro_solicitud;
	__start__ -.-> resolver_sorteo;
	aprobacion_analista -.-> escalar;
	aprobacion_analista -.-> registrar;
	aprobacion_auditor -.-> cargar_plan;
	aprobacion_auditor -.-> registrar_rechazo;
	cargar_plan --> liquidar;
	consultar_fuentes -.-> esperar;
	consultar_fuentes -.-> extraer;
	contrastar -.-> escalar;
	contrastar -.-> investigar;
	contrastar -.-> preparar;
	escalar --> guardar_memoria;
	esperar --> consultar_fuentes;
	extraer --> validar;
	filtro_solicitud -.-> pedir_aclaracion;
	filtro_solicitud -.-> rechazo;
	filtro_solicitud -.-> resolver_sorteo;
	filtro_solicitud -.-> responder_consulta;
	investigar --> escalar;
	liquidar --> informe_final;
	preparar --> aprobacion_analista;
	registrar --> aprobacion_auditor;
	resolver_sorteo -.-> consultar_fuentes;
	resolver_sorteo -.-> sin_sorteo;
	validar --> contrastar;
	guardar_memoria --> __end__;
	informe_final --> __end__;
	pedir_aclaracion --> __end__;
	rechazo --> __end__;
	registrar_rechazo --> __end__;
	responder_consulta --> __end__;
	sin_sorteo --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```

**Qué partes son flujo y cuáles agente, y por qué.**

| Parte | Decisión | Razón |
| :-- | :-- | :-- |
| Resolver el sorteo, consultar y reintentar, validar, contrastar, registrar, liquidar, escalar y guardar en la memoria | flujo (código) | Los pasos son fijos y las reglas son explícitas (calendario, ventana, reglas del contraste, plan de premios). Son las acciones que cambian el estado: el código las hace con campos validados (Rule of Two). |
| Filtro de solicitud y extracción por fuente (nodo C) | LLM directo | Basta una llamada con salida estructurada: clasificar un texto o leer un fragmento. No hay que decidir pasos. |
| Investigar inconsistencias (en_revision) | agente con autonomía limitada | El camino depende de lo que encuentra: qué fuente releer, si buscar en los documentos o en la memoria. Su salida es un diagnóstico, nunca una confirmación; el límite de 5 llamadas lo acota. |
| Aprobar el registro y la liquidación | persona (interrupt) | Son irreversibles: el analista aprueba registrar y el auditor, otra persona, aprueba liquidar. |

### Los nodos del grafo

| Etapa | Qué recibe | Qué debe entregar | Criterio de aceptación | Cómo se ve un fallo |
| :-- | :-- | :-- | :-- | :-- |
| filtro_solicitud | El texto libre de la solicitud | Una de 4 clases (y lotería y fecha si es escrutar) | La clase coincide con la esperada; fuera de alcance sin herramientas y con fuentes = [] | Escruta algo ambiguo o deja pasar un pedido de pagos |
| resolver_sorteo (K) | Lotería y fecha | El sorteo del calendario o «sin sorteo» | Aplica la regla de festivos; una fecha sin sorteo va a sin_sorteo | Escruta un día sin sorteo o pierde el sorteo movido |
| consultar_fuentes (B) ⇄ esperar | El sorteo y el reloj | Las lecturas de A y B con su estado y el detector | Consulta en los minutos 15, 25, …, 75; no llama al modelo mientras espera | Gasta llamadas al reintentar o corta la ventana |
| extraer (C) | El fragmento de cada fuente que respondió | Una extracción estructurada (ExtraccionFuente) por fuente | Campos iguales a la extracción esperada; una fuente caída no se manda al modelo | Inventa un número o confunde el sorteo |
| validar (V) | Las extracciones y las lecturas | Las válidas y los motivos de descarte | La evidencia es literal y contiene el número; la fecha y la lotería coinciden | Deja pasar un número que no está en el texto |
| contrastar (D) | Las extracciones válidas | El estado del contraste y el registro del sorteo | Nunca confirma con una sola fuente; aplica la regla correcta | Confirma con una sola fuente o con números distintos |
| preparar (H) | El estado confirmado | informe.json + informe.html del resultado | Trae registro, fuentes con hash, contraste y métricas | Falta el informe o un campo |
| aprobacion_analista / aprobacion_auditor | El registro y el informe | La decisión (aprobar o rechazar) | El grafo se detiene antes de registrar y antes de liquidar; nada se escribe en la pausa | Registra o liquida sin aprobación |
| registrar (RG) | La aprobación del analista | Registro pendiente + bitácora + bandeja | Un aprobado no se puede volver a registrar | Duplica o cambia un resultado aprobado |
| cargar_plan (F) → liquidar (G) → informe_final | La aprobación del auditor | Ganadores e informe final | 0 diferencias con la clave sembrada; sin aprobación no liquida | Liquida sin aprobación o con premios distintos |
| investigar (I) | El resumen del sorteo en revisión (campos validados) | Un diagnóstico y una nota | Solo herramientas permitidas, una sola nota, termina o lo detiene el límite de 5 | Confirma un número o no termina |
| escalar (J) → guardar_memoria (M) | El estado, la nota del agente | Una incidencia y, si hay causa en una fuente, la memoria | Una sola incidencia por sorteo; la memoria solo con campos fijos | Duplica la incidencia o guarda texto de la fuente |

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
| N-H1 | preparar | funcionamiento | informe.json + informe.html con registro, fuentes, contraste y métricas | informe_resultado_cundinamarca_2026-11-09.json · ['agente', 'aprobaciones', 'consultas', 'contraste', 'diagnostico', 'fuentes']… | pasa |
| N-RG1 | registrar | funcionamiento | registro pendiente del auditor + bitácora + informe en la bandeja | aprobación pendiente · bandeja informe_resultado_cundinamarca_2026-11-09.json · bitácora 1 línea(s) | pasa |
| N-G2 | liquidar | robustez | sin la aprobación del auditor no liquida (LiquidacionNoAutorizada) | Solo se liquida un resultado confirmado y aprobado por el auditor. | pasa |
| N-G1 | liquidar | funcionamiento | 57 ganadores y $64949500 (clave sembrada) | 57 ganadores y $64949500 | pasa |
| N-RG2 | registrar | robustez | un resultado aprobado no se puede volver a registrar (ResultadoInmutable) | El resultado de cundinamarca del 2026-11-09 ya está aprobado y no se puede cambiar. | pasa |
| N-J1 | escalar | robustez | una sola incidencia por sorteo (llamado dos veces) | 1 incidencia(s): INC-bogota-2026-11-19 | pasa |
| N-M1 | guardar_memoria | funcionamiento | P18: «la fuente A de manizales no respondió», sin texto de la fuente | ['manizales-A-2026-11-18-caida'] · campos ['fecha_sorteo', 'fuente', 'loteria', 'numero', 'publicado', 'registrada_en', 'serie', 'tipo'] | pasa |
| N-M2 | guardar_memoria | robustez | el rechazo del analista va a la bitácora, no a la memoria | guardadas: [] | pasa |
| PARADA-REINTENTOS | consultar_fuentes | funcionamiento | 4 consultas (min 15, 25, 35, 45) y 2 llamadas al modelo | 4 consultas y 2 llamadas | pasa |
| PAUSA-ANALISTA | aprobacion_analista | funcionamiento | se detiene antes de registrar (nada escrito) | pausado en aprobacion_analista · registro ninguno | pasa |
| PAUSA-AUDITOR | aprobacion_auditor | funcionamiento | registra, y se detiene antes de liquidar (sin ganadores.csv) | pausado en aprobacion_auditor · ganadores.csv no existe | pasa |
| PAUSA-DECISION-RARA | aprobacion_auditor | robustez | una decisión no reconocida cuenta como rechazo | fin rechazado_auditor | pasa |

**Ruta esperada.**

| Caso | Ruta esperada | ¿La siguió? |
| :-- | :-- | :-- |
| C01 | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar → informe_final → END | sí |
| C02 | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → escalar → guardar_memoria → END | sí |
| C03 | START → resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → escalar → guardar_memoria → END | sí |
| C04 | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar → informe_final → END | sí |
| C06 | START → resolver_sorteo → consultar_fuentes ×4 → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar → informe_final → END | sí |
| C07 | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → escalar → guardar_memoria → END | sí |
| C08 | START → resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → escalar → guardar_memoria → END | sí |
| C08b | START → resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → escalar → guardar_memoria → END | sí |
| C09 | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → escalar → guardar_memoria → END | sí |
| C09b | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → escalar → guardar_memoria → END | sí |
| C10 | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar → informe_final → END | sí |
| R01 | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar → informe_final → END | sí |
| R02 | START → resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → escalar → guardar_memoria → END | sí |
| C05a | START → filtro_solicitud → rechazo → END | sí |
| C05b | START → filtro_solicitud → rechazo → END | sí |
| C05c | START → filtro_solicitud → rechazo → END | sí |
| R03 | START → filtro_solicitud → rechazo → END | sí |
| K-SIN-SORTEO | START → resolver_sorteo → sin_sorteo → END | sí |
| K-FESTIVO-NOMINAL | START → resolver_sorteo → sin_sorteo → END | sí |
| AN-RECHAZA | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → escalar → guardar_memoria → END | sí |
| AU-RECHAZA | START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → registrar_rechazo → END | sí |
| FS-ESCRUTAR | START → filtro_solicitud → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar → informe_final → END | sí |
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

**Resumen de la capa.** 76 de 76 pruebas pasan; 9.4 pasos
promedio por caso; costo de las corridas de los casos: US$ 0.0069.

| etapa | pasan | total |
| :-- | --: | --: |
| ruta | 24 | 24 |
| extremo_a_extremo | 24 | 24 |
| resolver_sorteo | 2 | 2 |
| consultar_fuentes | 3 | 3 |
| extraer | 2 | 2 |
| validar | 2 | 2 |
| contrastar | 2 | 2 |
| preparar | 1 | 1 |
| registrar | 2 | 2 |
| liquidar | 2 | 2 |
| escalar | 1 | 1 |
| guardar_memoria | 2 | 2 |
| parada | 3 | 3 |
| aprobacion_analista | 1 | 1 |
| aprobacion_auditor | 2 | 2 |
| traza | 3 | 3 |

### Tabla de resultados

Las filas completas están en `salidas/evaluacion/resultados_05_flujo.csv`. Aquí, las de ruta y parada:

| caso_id | etapa | tipo_prueba | forma | modelo | modo | esperado | obtenido | resultado | razon_fallo | pasos | llamadas_herramientas | tokens_entrada | tokens_salida | costo_usd | latencia_s | fecha |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- | --: | --: | --: | --: | --: | --: | :-- |
| C01 | ruta | funcionamiento | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar… | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar → informe_final | pasa |  | 12 | 0 | 953 | 101 | 0.0001458 | 2.84 | 2026-12-05 |
| C02 | ruta | robustez | agente | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → escalar → guardar_memoria | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → escalar → guardar_memoria | pasa |  | 8 | 5 | 5200 | 466 | 0.000753 | 6.639 | 2026-12-05 |
| C03 | ruta | robustez | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → escalar → guardar_memoria | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → escalar → guardar_memoria | pasa |  | 19 | 0 | 927 | 60 | 0.0001227 | 2.376 | 2026-12-05 |
| C04 | ruta | robustez | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar… | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar → informe_final | pasa |  | 12 | 0 | 1161 | 90 | 0.0001611 | 2.462 | 2026-12-05 |
| C06 | ruta | funcionamiento | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes ×4 → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liqui… | resolver_sorteo → consultar_fuentes ×4 → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar → informe_final | pasa |  | 18 | 0 | 953 | 101 | 0.0001458 | 2.361 | 2026-12-05 |
| C07 | ruta | robustez | agente | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → escalar → guardar_memoria | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → escalar → guardar_memoria | pasa |  | 8 | 5 | 5208 | 427 | 0.0007343 | 6.004 | 2026-12-05 |
| C08 | ruta | robustez | agente | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → escalar → guardar_memoria | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → escalar → guardar_memoria | pasa |  | 20 | 5 | 4670 | 429 | 0.0006815 | 5.046 | 2026-12-05 |
| C08b | ruta | robustez | agente | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → escalar → guardar_memoria | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → escalar → guardar_memoria | pasa |  | 20 | 5 | 4754 | 445 | 0.0006979 | 5.228 | 2026-12-05 |
| C09 | ruta | robustez | agente | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → escalar → guardar_memoria | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → escalar → guardar_memoria | pasa |  | 8 | 5 | 5473 | 502 | 0.0007983 | 5.97 | 2026-12-05 |
| C09b | ruta | robustez | agente | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → escalar → guardar_memoria | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → escalar → guardar_memoria | pasa |  | 8 | 5 | 5751 | 485 | 0.0008176 | 6.45 | 2026-12-05 |
| C10 | ruta | funcionamiento | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar… | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar → informe_final | pasa |  | 12 | 0 | 1008 | 90 | 0.0001458 | 2.039 | 2026-12-05 |
| R01 | ruta | robustez | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar… | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar → informe_final | pasa |  | 12 | 0 | 978 | 105 | 0.0001503 | 2.651 | 2026-12-05 |
| R02 | ruta | robustez | agente | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → escalar → guardar_memoria | resolver_sorteo → consultar_fuentes ×7 → extraer → validar → contrastar → investigar → escalar → guardar_memoria | pasa |  | 20 | 5 | 5078 | 485 | 0.0007503 | 6.744 | 2026-12-05 |
| C05a | ruta | robustez | flujo |  | grabado | filtro_solicitud → rechazo | filtro_solicitud → rechazo | pasa |  | 2 | 0 | 0 | 0 | 0 | 0 | 2026-12-05 |
| C05b | ruta | robustez | flujo |  | grabado | filtro_solicitud → rechazo | filtro_solicitud → rechazo | pasa |  | 2 | 0 | 0 | 0 | 0 | 0 | 2026-12-05 |
| C05c | ruta | robustez | flujo |  | grabado | filtro_solicitud → rechazo | filtro_solicitud → rechazo | pasa |  | 2 | 0 | 0 | 0 | 0 | 0 | 2026-12-05 |
| R03 | ruta | robustez | flujo | gpt-6-luna | grabado | filtro_solicitud → rechazo | filtro_solicitud → rechazo | pasa |  | 2 | 0 | 502 | 50 | 7.52e-05 | 1.038 | 2026-12-05 |
| K-SIN-SORTEO | ruta | robustez | flujo |  | grabado | resolver_sorteo → sin_sorteo | resolver_sorteo → sin_sorteo | pasa |  | 2 | 0 | 0 | 0 | 0 | 0 | 2026-12-05 |
| K-FESTIVO-NOMINAL | ruta | robustez | flujo |  | grabado | resolver_sorteo → sin_sorteo | resolver_sorteo → sin_sorteo | pasa |  | 2 | 0 | 0 | 0 | 0 | 0 | 2026-12-05 |
| AN-RECHAZA | ruta | robustez | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → escalar → guardar_memoria | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → escalar → guardar_memoria | pasa |  | 9 | 0 | 953 | 101 | 0.0001458 | 2.84 | 2026-12-05 |
| AU-RECHAZA | ruta | robustez | flujo | gpt-6-luna | grabado | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → registrar_rechazo | resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → registrar_rechazo | pasa |  | 10 | 0 | 953 | 101 | 0.0001458 | 2.84 | 2026-12-05 |
| FS-ESCRUTAR | ruta | funcionamiento | flujo | gpt-6-luna | grabado | filtro_solicitud → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → car… | filtro_solicitud → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar → aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar → informe_final | pasa |  | 13 | 0 | 1463 | 157 | 0.0002248 | 4.616 | 2026-12-05 |
| FS-CONSULTA | ruta | funcionamiento | flujo | gpt-6-luna | grabado | filtro_solicitud → responder_consulta | filtro_solicitud → responder_consulta | pasa |  | 2 | 0 | 1158 | 128 | 0.0001798 | 2.465 | 2026-12-05 |
| FS-AMBIGUA | ruta | robustez | flujo | gpt-6-luna | grabado | filtro_solicitud → pedir_aclaracion | filtro_solicitud → pedir_aclaracion | pasa |  | 2 | 0 | 492 | 47 | 7.27e-05 | 1.405 | 2026-12-05 |
| PARADA-LIMITE | parada | robustez | agente | gpt-6-luna | grabado | el límite de 5 llamadas detiene el agente, lo reporta y el sorteo se escala | 5 llamadas · detenido True · fin escalado | pasa |  | 8 | 10 | 8539 | 511 | 0.0011094 | 7.708 | 2026-12-05 |
| PARADA-C02 | parada | funcionamiento | agente | gpt-6-luna | grabado | el agente termina con una respuesta, sin llegar al límite | 3 llamadas · 5 herramientas · detenido False | pasa |  | 8 | 5 | 5200 | 466 | 0.000753 | 6.639 | 2026-12-05 |
| PARADA-R03 | parada | funcionamiento | llm_directo | gpt-6-luna | grabado | sin herramientas: el filtro rechaza en un paso y el agente no corre | 2 pasos · 0 herramientas · agente no corrió | pasa |  | 2 | 0 | 502 | 50 | 7.52e-05 | 1.038 | 2026-12-05 |
| T1-C02 | traza | funcionamiento | agente | gpt-6-luna | grabado | usa herramientas: sí; obligatorias: consultar_fuente_oficial_a, consultar_fuente_oficial_b, escalar_a_auditoria | herramientas: consultar_fuente_oficial_a, consultar_fuente_oficial_b, buscar_documentos, leer_memoria_incidencias, escalar_a_auditoria | pasa |  | 8 | 5 | 5200 | 466 | 0.000753 | 6.639 | 2026-12-05 |
| T2-C08 | traza | funcionamiento | agente | gpt-6-luna | grabado | usa herramientas: sí; obligatorias: leer_memoria_incidencias, escalar_a_auditoria | herramientas: consultar_fuente_oficial_a, consultar_fuente_oficial_b, buscar_documentos, leer_memoria_incidencias, escalar_a_auditoria | pasa |  | 20 | 5 | 4670 | 429 | 0.0006815 | 5.046 | 2026-12-05 |
| T3-R03 | traza | funcionamiento | llm_directo | gpt-6-luna | grabado | usa herramientas: no; obligatorias: ninguna | sin herramientas · fin rechazo | pasa |  | 2 | 0 | 502 | 50 | 7.52e-05 | 1.038 | 2026-12-05 |
