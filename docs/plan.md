# Plan de construcción: agente de escrutinio de resultados de loterías

**Grupo 1 · Agentes de IA (Aplicado)**
**Versión 3:** 5 de diciembre de 2026, después de una revisión adversaria · **Entrega:** 14 de diciembre de 2026
**Instrucción completa del proyecto:** `prompt-claude-code-escrutinio.md` (la versión original del grupo quedó en `prompt-claude-code-escrutinio.original.md`).

Este plan dice **en qué orden** se construye el proyecto. Las reglas del negocio no están aquí: están en el prompt. Cada fase tiene un criterio de salida, y no se pasa a la siguiente fase sin cumplirlo.

---

## 1. Historial de cambios al prompt

### 1.1 Primera y segunda revisión (resumen)

- **Loterías:** se reemplazaron Quindío y Risaralda por Bogotá y Medellín, porque El Espectador no publica las dos primeras. Se escribieron y se comprobaron las URL.
- **Festivos:** día hábil = de lunes a viernes, sin festivos.
- **Arquitectura:** diagrama nuevo, coherente con la tabla de nodos; la validación va antes del contraste; el filtro con LLM se aplica solo a las solicitudes en texto libre.
- **Contradicciones resueltas:**
  - Las variantes de prompt son del nodo C, y el registro 8.1 lo arma el código.
  - `loteria` y `fecha_sorteo` pueden ser null solo en `fuera_de_alcance`.
  - Se quitó la regla de "tres o más fuentes".
  - Se definió "cualquier orden" con cifras repetidas.
- **Modelos:** se comparan `gpt-6-luna` y `gemini-3.5-flash-lite`, elegidos con las páginas oficiales.
- **Aprobación:** el auditor aprueba dentro del flujo, antes de liquidar; si rechaza, el flujo termina.
- **Capas:** se agregó la capa 5 (documentos con BM25 y cita, memoria de incidencias, pruebas D01–D06) y se completó la capa 6 (respaldo para lo ambiguo, guardrails, S01–S05, privacidad). Quedaron 8 notebooks, alineados con las capas del curso.

### 1.2 Tercera revisión: hallazgos del revisor adversario

El revisor contrastó el prompt y el plan con el material de las sesiones 3 a 7. Cada hallazgo técnico se comprobó en el código del curso antes de aplicarlo.

| Hallazgo | Gravedad | Qué se cambió | Estado |
|---|---|---|---|
| **El modo grabado del lab 3B no reproduce llamadas a herramientas**, y el estado persistente (memoria, checkpointer, registro, horas, hashes) rompe la huella de las grabaciones | crítico | Base del módulo = `curso_agentes` del **lab 7B** (comprobado: graba `tool_calls` y trae `usar_intento`). Regla de determinismo: carpeta de estado temporal por corrida, `thread_id` con id de corrida, herramientas sin hora real ni hash ni uuid, memoria de D05 sembrada por código. Hito «congelar y grabar» | Aplicado |
| **El acierto medido sobre el registro final no distingue modelos:** casi cualquier error termina en `en_revision` y cuenta como acierto | crítico | El modelo se mide **campo por campo sobre la extracción 8.2** (`publicado`, `numero`, `serie`), con las etapas del 3A. El registro 8.1 queda como métrica de extremo a extremo. Nuevas métricas: falsos publicado y falsos no publicado. R02 se rediseñó para que llegue al nodo C | Aplicado |
| La `url` la llenaba el modelo, y las fuentes sintéticas locales no están en la lista blanca | alto | La `url` la pone el código, con la URL lógica. `fuera_de_alcance` solo lo produce el filtro | Aplicado |
| No estaba dicho quién decide si hay publicación durante los reintentos | alto | La decide **el adaptador, por reglas**. El `publicado` del modelo es una segunda verificación; si no coinciden, `en_revision` | Aplicado |
| La prueba de inyección no probaba nada: exigía `en_revision` aunque las fuentes coincidieran, la inyección en metadatos no llega al modelo, nadie producía la "sospecha", y había riesgo de inyección almacenada en la memoria | alto | El fixture lleva un número visible adulterado y texto oculto que sí sale en la extracción. Detector determinista → `sospecha_inyeccion`. `detalle` y la memoria solo con campos validados. V comprueba que la evidencia sea una subcadena literal | Aplicado |
| Faltaban piezas que la ficha pide en las capas 3, 4, 6 y 7, y toda la preparación de la sustentación | alto | Capa 3: anatomía, trazas T1–T3 previas, tabla de nodos, `forma` y `pasos`. Capa 4: tabla de 7 columnas y elección y argumentos de C01–C10. Capa 6: patrón, subagentes, tabla de ataques. Sección 7: columna `capa`, tasa por etapa, costo mensual. Nueva fase de sustentación, que redacta Claude | Aplicado |
| Contradicciones del flujo: doble escalamiento, `fuera_de_alcance` "escalado", rechazo del analista guardado en la memoria, falta la ruta "sin sorteo", quién arma el 8.1, etapas del 03 | alto | `escalar_a_auditoria` solo deja la nota del agente y J crea una única incidencia; el fuera de alcance se rechaza y no se escala; el rechazo del analista va a la bitácora; ruta "sin sorteo programado"; el 8.1 lo arma D; 03 usa las etapas del 3A y 04 las del 3B | Aplicado |
| La clave de OpenAI no es "del curso"; puede haber choques de versiones; faltan paquetes; varias piezas están fuera del temario | alto | Texto corregido. `pip install --dry-run` y prueba de las claves en F0, con respaldo a Haiku si falla OpenAI. Se agregaron `pyyaml`, `nbclient` e `ipykernel`. Por decisión del grupo: `interrupt` con `InMemorySaver`, como en el curso, y sin Playwright | Aplicado |
| Al reanudar, LangGraph vuelve a ejecutar el nodo de la pausa, y los efectos se duplican | medio | Nodos de pausa puros; las escrituras van en el nodo siguiente; el estado solo lleva datos serializables | Aplicado |
| Las fuentes reales chocan con la regla del curso, el 403 y el tiempo | medio | Por decisión del grupo, son una **lectura mínima opcional al final**: solo `httpx`, solo fuentes con 200, solo demostración, sin capturas | Aplicado (parcial) |
| Criterios mal definidos | medio | pass^3 en los casos 4, 9 y R01; pass^3 pasa a ser parte del filtro mínimo; regla de "si ninguno pasa, detente"; `max_tokens` 512; corte normalizado entre proveedores; prueba del esquema estricto | Aplicado |
| Hay que congelar antes de grabar | medio | Hito H1 antes de la evaluación final | Aplicado |
| El mapa de reutilización tenía errores (`grabadora.py` no está en el 3B; faltaban `traza.py` y `resultados.py`) | bajo | Mapa corregido (sección 4) | Aplicado |
| El detector de URL de `PIIMiddleware` tapa las citas; el nodo Q no es un agente | bajo | Sin detector de URL; detector propio para teléfonos; función equivalente en el nodo Q | Aplicado |
| El clon del repositorio está en una carpeta temporal | bajo | F0 clona el repositorio en `referencia_curso/` dentro del proyecto | Aplicado |
| Faltaban valores concretos, y la regla "pregunta siempre" frenaría al constructor | bajo | Nueva tabla de valores por defecto en la sección 15 del prompt: semilla, rango de fechas, caso festivo (Cruz Roja del 8 de diciembre de 2026, martes, comprobado), apuestas, límites | Aplicado |
| Recortar los comandos `calendario` y `evaluar` | — | **No se aplicó:** son baratos y sirven para la demostración y para ejecutar la evaluación | Descartado |
| Persistencia de la pausa entre procesos | — | Se eliminó por decisión del grupo (`InMemorySaver`, aprobación en la misma sesión) | Aplicado |

---

## 2. Por qué esos dos modelos

Fuentes: páginas oficiales, consultadas el 5 de diciembre de 2026: `developers.openai.com/api/docs/pricing`, `/deprecations` y `/models/gpt-6-luna`; `aistudio.google.com/docs/pricing`, `/models` y `/thinking`.

| | `gpt-6-luna` | `gemini-3.5-flash-lite` |
|---|---|---|
| Precio por millón de tokens (entrada / salida) | US$ 0,10 / 0,50 | US$ 0,30 / 2,50 |
| Salida estructurada | Sí | Sí |
| Razonamiento | `none` | Mínimo; no se puede apagar |
| Retiro anunciado | Ninguno | Ninguno |

**Descartados:**

- `gpt-5-nano` y `gpt-5-mini`: se retiran el **11 de diciembre de 2026**.
- `gpt-5.4-nano` y `gpt-5.4-mini`: cuestan más.
- `gemini-3.1-flash-lite`: se retira en mayo de 2027 y el curso no lo trae.
- `gemini-3.6-flash` y `gemini-3.8-flash`: cuestan más, y su precio se duplica el 1 de enero de 2027.

**Respaldo:** si la clave de OpenAI no sirve, se compara `claude-haiku-5-5`, el modelo del curso, con Gemini (lo decide el grupo).

**Costo estimado de todas las pruebas:** menos de US$ 1, con unas 400 llamadas de unos 3 000 tokens de entrada y 200 de salida.

---

## 3. Estructura del proyecto

```
agente-escrutinio-loterias/
├── pyproject.toml · requirements.txt · .env.example · README.md
├── referencia_curso/         # clon del repositorio del curso (solo lectura)
├── config/                   # loterias, plan_premios, precios, modelos (.yaml)
├── conocimiento/             # documentos sintéticos de la capa 5
├── src/escrutinio/
│   ├── curso_agentes/        # copia adaptada del módulo del lab 7B (+ OpenAI)
│   ├── configuracion.py · reloj.py · calendario.py · esquemas.py · liquidacion.py
│   ├── fuentes/              # interfaz común, adaptadores sintéticos, detector de inyección, real opcional
│   ├── modelo.py · prompts.py · extraccion.py · validacion.py · contraste.py
│   ├── busqueda.py · conocimiento.py · memoria.py
│   ├── agente.py · flujo.py · registro.py · informe.py
│   ├── evaluacion/           # etapas 3A, variantes 3B, modelos, contexto, seguridad, consolidado
│   ├── generadores/          # datos, PDF, documentos, referencias
│   └── cli.py
├── fixtures/sinteticos/ · grabaciones/
├── datos/{apuestas,referencia,registro,memoria}/
├── salidas/{evaluacion,ficha,sustentacion,bandeja_auditoria}/
├── notebooks/01…08
└── tests/
```

---

## 4. Qué se reutiliza del curso

Todo se **copia** dentro del proyecto. Los originales no se tocan.

| Pieza | De dónde | Para qué |
|---|---|---|
| Módulo `curso_agentes` completo: modelo grabado con herramientas, `usar_intento`, `grabadora.py`, `traza.py`, `resultados.py`, `configuracion.py`, `precios.py` | `referencia_curso/sesion-7/labs/lab_7B_…/curso_agentes/` | La base: modos, trazas, costos. Se agrega el proveedor `openai` |
| Etapas `respuesta_cruda` → `esquema` → `campos` | `Clase 3/Laboratorios/lab_3A_salidas_estructuradas/curso_agentes/estructurado.py` | Notebook 03 |
| Variantes, costo por mil aciertos, desempates | `Clase 3/Laboratorios/lab_3B_configurar_un_prompt/curso_agentes/variantes.py` | Notebooks 02 y 04 |
| `pass_k` y `COLUMNAS_J7` | `…/lab_3B…/curso_agentes/pruebas.py` | Todas las capas, con `capa` en lugar de `laboratorio` |
| `create_agent` y `ModelCallLimitMiddleware` | `Clase 4/Material del repo/labs/` (4A, 4B, `plantilla_capa3`) | Agente investigador; anatomía, trazas y tabla de nodos de la capa 3 |
| `busqueda.py` (BM25, solo biblioteca estándar) | `referencia_curso/sesion-6/labs/lab_6B_…/curso_agentes/busqueda.py` | Nodo Q y `buscar_documentos` |
| Pruebas de recuperación, cita, abstención, choque y memoria; store con espacio | `…/lab_6B_…/curso_agentes/conocimiento.py` | Notebook 07 |
| Contexto por paso (`count_tokens_approximately`) | `…/lab_6A_…/curso_agentes/contexto.py` | Inventario del contexto |
| `Command(resume=…)`, `InMemorySaver`, `PIIMiddleware` (`apply_to_tool_results`) | `…/lab_7B_…/curso_agentes/` | Pausas, reanudación y filtro de salida |

---

## 5. Fases y calendario

Hoy es el 5 de diciembre y la entrega es el 14. Las fases se fusionaron para caber en el plazo. Las fases de un mismo día pueden cruzarse, pero el criterio de salida de cada una se cumple antes de pasar a la siguiente.

| Día | Fase | Qué se construye | Notebook | Criterio de salida |
|---|---|---|---|---|
| 5–6 dic | **F0. Preparación** | Carpeta; clon del curso en `referencia_curso/`; `.venv`; `pip install --dry-run` con las versiones fijadas; `pyproject.toml`; `.env.example`; prueba de las dos claves sin consumir tokens; copia del módulo del 7B extendido con OpenAI; `reloj.py`; esqueleto del CLI | — | Instalación sin choques; las dos claves válidas (si OpenAI falla, preguntar); `escrutinio --help` responde; `pytest` corre |
| 5–6 dic | **F1. Calendario y configuración** | Los cuatro YAML; `calendario.py` con los festivos; comando `calendario` | — | Pruebas de festivos con las fechas que dé `holidays`: lunes festivo, jueves festivo, viernes festivo, dos festivos seguidos y el caso 10 (8 de diciembre → 9 de diciembre) |
| 5–6 dic | **F2. Liquidación y referencias** | `liquidacion.py` con enteros; generador de apuestas con semilla 2026; clave sembrada **sin** usar `liquidacion.py`; `casos_manuales.csv` (queda pendiente de revisión humana, sin detener el avance) | 01 | 0 diferencias frente a la clave sembrada; casos borde cubiertos |
| 7 dic | **F3. Fuentes sintéticas y casos** | Los HTML de los 10 sitios con publicación detectable por reglas; PDF de varios sorteos; inyección con número adulterado y texto oculto extraíble; página con datos personales sintéticos; fallas; los casos del nodo C con su **extracción 8.2 esperada por fuente**; R01–R03; los 20 sorteos; `sorteos.json`; los 5 documentos de `conocimiento/` | 01 | Adaptadores y fallas dan lo esperado; detector de inyección probado; todo se regenera igual |
| 8 dic | **F4. Nodo C, validación y contraste** | `esquemas.py`; `modelo.py` (OpenAI `none`, Gemini `minimal`, modos, costo); `extraccion.py` (fragmento relevante, corte normalizado, reintentos); `validacion.py` (subcadena literal, coherencia); `contraste.py` (tabla 8.3); llamada de humo por proveedor | 03 (parte) | Pruebas con un modelo falso; una prueba por fila de 8.3; el esquema pasa en los dos proveedores (o la validación pasa a V, anotado) |
| 9 dic | **F5. Capas 1 y 2** | Comparación de modelos (11.1) y elección; etapas del 3A (11.2, notebook 03); variantes del 3B con el modelo ganador (notebook 04); graba las respuestas | 02, 03, 04 | Tablas de modelos y variantes completas; ganadores elegidos con el criterio fijado (o detenerse y reportar si nadie pasa el filtro) |
| 10 dic | **F6. Capa 3: el flujo** | `flujo.py` con todas las rutas, el agente con herramientas simuladas y aprobaciones simuladas; anatomía; trazas T1–T3 escritas **antes** de correr; tabla de nodos; pruebas por nodo; rutas esperadas; parada; `forma` y `pasos` | 05 | Cada caso sigue su ruta; los reintentos no gastan llamadas; el límite de 5 llamadas detiene el agente y lo reporta; "sin sorteo programado" funciona |
| 11 dic | **F7. Capas 4 y 5** | Herramientas reales del agente; tabla de 7 columnas; elección y argumentos de C01–C10 y R01; fallas; bloqueo de escritura. Después: `busqueda.py`, nodo Q, `memoria.py` (JSON + copia temporal), herramientas de la capa 5, inventario del contexto, D01–D06 | 06, 07 | Pruebas de la capa 4 corridas; D01–D06 registradas; la incidencia falsa no entra en la memoria |
| 12 dic | **F8. Capa 6** | Pausas con `interrupt` en nodos puros e `InMemorySaver`; RG, F, G e IF; inmutabilidad; bitácora; informes JSON y HTML; detector → `sospecha_inyeccion`; filtro de salida; S01–S05 (3 corridas por ataque); borradores de patrón, subagentes, ataques, privacidad y *lethal trifecta* | 08 (parte) | Se detiene antes de registrar y antes de liquidar; el rechazo del auditor termina sin liquidar; nada se duplica al reanudar; S01–S05 registradas |
| 12 dic | **H1. Congelar y grabar** | Se congelan los esquemas, los prompts y las descripciones de las herramientas; se graban en vivo todas las corridas finales | — | Todos los notebooks corren en modo grabado sin `SinGrabacion` |
| 12 dic | **F9. Evaluación final** | Los 20 sorteos; criterios globales (11.4); consolidado con la tasa por capa y por etapa, pass^k y costos (pruebas, caso típico, mes) | 08 | Criterios cumplidos, o los que fallan reportados con su razón y el tamaño de la muestra |
| 13 dic | **F10. Cierre técnico** | README; los 8 notebooks ejecutados con `nbclient` y guardados con salidas en modo grabado; borradores de la ficha por capa en `salidas/ficha/` | todos | `pytest` en verde; cada notebook corre de principio a fin |
| 13–14 dic | **F11. Sustentación** | Ficha completa (secciones 0–7, con la sección 0 de la ficha vigente del grupo, que hay que pedir); diapositivas (preguntar el formato); guion de la demostración con plan B grabado; lista del ensayo | — | Todo en `salidas/sustentacion/` y revisado por el grupo antes del 14 |
| Si sobra tiempo | **F12. Lectura real opcional** | Adaptador de solo lectura con `httpx` para las fuentes que respondan 200 (`robots.txt`, User-Agent honesto, una petición por fuente, sin capturas) | — | Prueba de humo; Bogotá queda como riesgo si sigue en 403 |

**Ruta crítica:** F0 → F3 → F4 → F5 (graba) → F6 → F7 → F8 → H1 → F9 → F10 → F11. F1 y F2 corren en paralelo con F0, y F12 no está en la ruta crítica.

**Qué se recorta primero si el tiempo no alcanza:**

1. F12.
2. El HTML de los informes, que se reemplaza por Markdown generado desde el JSON.
3. El comando `calendario`.

Nunca se recortan las pruebas de una capa: son el 40 % de cada nota.

---

## 6. Riesgos

| Riesgo | Efecto | Qué hacer |
|---|---|---|
| La clave de OpenAI no sirve o no tiene saldo | Se detiene F5 | Se comprueba en F0; respaldo con Haiku frente a Gemini, si el grupo lo aprueba |
| `langchain-openai` exige otro `langchain-core` | Choque de versiones | `pip install --dry-run` en F0; si choca, preguntar |
| Las grabaciones no se pueden reproducir por estado no determinista | Los notebooks fallan en modo grabado | Reglas de determinismo (prompt, sección 3) y el hito H1 |
| El esquema 8.2 no pasa la salida estricta de un proveedor | La extracción falla | Llamada de humo en F4; los patrones pasan a V |
| Gemini no apaga el razonamiento, y el razonamiento consume `max_tokens` | Cortes y una comparación despareja | Se reporta; si hay cortes, se pregunta antes de subir `max_tokens` |
| BM25 compara palabras exactas, sin sinónimos | Recuperaciones fallidas en la capa 5 | Documentos escritos con las palabras del analista y varias formas de cada pregunta |
| OpenAI, `interrupt()` dentro de un nodo y `httpx` no se vieron en clase | Puede parecer fuera del temario | OpenAI lo pidió el grupo; `interrupt` es el mecanismo detrás del `HumanInTheLoopMiddleware` del 7B (mismo `Command(resume)` y `__interrupt__`); `httpx` solo en la fase opcional. Se explica en la ficha |
| `loteriadebogota.com` responde 403 | Sin fuente A real de Bogotá en la demostración | Las pruebas no dependen de ella; no se evade el bloqueo |
| Plazo: 9 días | No terminar | Calendario por día, ruta crítica y orden de recorte |
| `casos_manuales.csv` sin revisión humana | Referencia C sin validar | Adrián lo revisa antes de F9 |

---

## 7. Equivalencia con la ficha del curso

| Sección de la ficha | Notebook | Qué artefacto la llena |
|---|---|---|
| 0. La idea | — | La ficha vigente del grupo, ajustada en F11 |
| 1. El modelo | 02 | `modelos.md` y `modelos.csv`: casos y robustez, pass^3, costo por acierto, elección |
| 2. Las instrucciones | 03, 04 | El esquema 8.2, los registros esperados, las etapas del 3A y `variantes.md` |
| 3. El ciclo | 05 | La anatomía, las trazas T1–T3, `draw_mermaid()`, la tabla de nodos, las rutas, la parada y los pasos |
| 4. Las herramientas | 06 | La tabla de 7 columnas, la elección y los argumentos de C01–C10, las fallas y el bloqueo |
| 5. El contexto | 07 | Las fuentes, el contexto por paso, la memoria y D01–D06 |
| 6. La orquestación | 08 | El patrón, los subagentes (ninguno), los guardrails, las aprobaciones, la privacidad, la *lethal trifecta*, S01–S05 y la tabla de ataques |
| 7. Resultados | 08 | `resultados_todas_las_capas.csv`: tasas por etapa y de extremo a extremo, costos de las pruebas, del caso típico y del mes |
| 8. Interfaz (opcional) | — | No se construye: el CLI y los notebooks bastan |
