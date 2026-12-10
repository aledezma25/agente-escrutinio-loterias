# Agente de escrutinio de resultados de loterías

**Grupo 1 · Agentes de IA (Aplicado) · Especialización en Inteligencia Artificial, UNAL**

Prototipo que escruta el resultado del premio mayor de cinco loterías colombianas (Cundinamarca, Cruz Roja,
Manizales, Bogotá y Medellín). Consulta dos fuentes autorizadas por sorteo, extrae el número y la serie con un modelo
de lenguaje y los contrasta con reglas. Si coinciden, calcula los premios del chance con código, genera la lista de
ganadores y el informe de auditoría, y se lo envía al auditor: solo con su aprobación el resultado se registra y queda
listo para el proceso de pago. Si algo no cuadra (las fuentes difieren, una se cae o trae una inyección), el sorteo
**no se confirma**: un agente investiga y se alerta al analista. Sin publicación después de 1 hora, o si el auditor
no aprueba, el caso se escala a revisión humana. El flujo sigue el diagrama del proceso de la ficha del grupo.

Todos los datos son **sintéticos o públicos**: las páginas de las fuentes, los boletines PDF, las apuestas y los
documentos se generan con la semilla 2026. Ninguna prueba consulta los sitios reales: la lectura real (F12) es solo
una demostración (sección 4).

---

## 1. Instalación

Requiere Python 3.11 o superior (se probó con 3.12).

```bash
git clone <url-del-repositorio> agente-escrutinio-loterias
cd agente-escrutinio-loterias
python -m venv .venv
source .venv/bin/activate          # en Windows: .venv\Scripts\activate
pip install -r requirements.txt    # las versiones del curso (lab 7B) + las del proyecto
pip install -e .                   # instala el paquete «escrutinio» y el comando del mismo nombre
pytest -q                          # comprobación: 258 pruebas, sin clave y sin red
```

**Material del curso (opcional).** El proyecto no lo necesita para correr. Para consultar la guía de la sustentación y
la plantilla de la ficha, se clona el repositorio del curso dentro del proyecto; está en `.gitignore`:

```bash
git clone https://github.com/ecuartasmo-UN/Curso-Agentes-AI-Estudiantes referencia_curso
```

## 2. Variables de entorno

Copia `.env.example` como `.env` y pon tus claves. **Nunca subas el `.env`** (está en `.gitignore`).

| Variable | Para qué | ¿Hace falta? |
| :-- | :-- | :-- |
| `OPENAI_API_KEY` | El modelo del proyecto (`openai:gpt-6-luna`) | Solo para los modos `en_vivo` y `grabar` |
| `GOOGLE_API_KEY` | Gemini, el otro modelo de la comparación de la capa 1 | Solo para volver a grabar la capa 1 |
| `ANTHROPIC_API_KEY` | Respaldo con `claude-haiku-5-5`, solo si el grupo lo aprueba | No se usó |
| `LANGSMITH_API_KEY` | Trazas en LangSmith (opcional) | No |

**Sin ninguna clave todo funciona en modo grabado**: los notebooks, el CLI y las pruebas reproducen las respuestas
reales guardadas en `grabaciones/`, sin costo.

## 3. Modos de ejecución

| Modo | Qué hace | Clave | Costo |
| :-- | :-- | :-- | :-- |
| `grabado` (por defecto) | Responde con las grabaciones de `grabaciones/` | No | 0 |
| `grabar` | Llama en vivo solo lo que no está grabado y lo guarda | Sí | Solo lo nuevo |
| `en_vivo` | Llama al modelo sin guardar | Sí | Cada llamada |

Las grabaciones se buscan por el texto exacto de lo que entra al modelo. Por eso todo es determinista (reloj
simulado, carpetas de estado temporales, sin horas reales ni identificadores aleatorios en los mensajes), y por eso
los prompts, los esquemas y las herramientas están **congelados** (hito H1): `python -m escrutinio.congelado` compara
con `config/congelado.json`, y la prueba `tests/test_congelado.py` falla si algo cambió sin volver a grabar.

## 4. El CLI

```bash
# Escrutar un sorteo: corre el flujo y pide la aprobación del auditor en la misma sesión
escrutinio escrutar --loteria cundinamarca --fecha 2026-11-09 --carpeta /tmp/demo

# Una solicitud en texto libre: consulta con documentos, pedido ambiguo o fuera de alcance
escrutinio solicitud "¿Cuáles son las fuentes autorizadas para verificar el resultado de la Lotería de Medellín?"

# Los sorteos de un rango de fechas, con los festivos aplicados
escrutinio calendario --desde 2026-12-07 --hasta 2026-12-11

# F12: leer los sitios reales (solo lectura, solo en vivo, de un sorteo ya publicado)
escrutinio escrutar --loteria manizales --fecha 2026-12-02 --fuentes reales --modo en_vivo

# Las evaluaciones (sin opciones, todas) y sus tablas en salidas/evaluacion/
escrutinio evaluar [--modelos] [--variantes] [--contexto] [--seguridad] [--sorteos] [--modo grabado|grabar]
```

- `escrutar` acepta además `--modo`, `--variante`, `--analista` y `--auditor` (deben ser personas distintas). Con
  `--carpeta`, el registro, la memoria y las salidas van a esa carpeta; sin ella, a las del proyecto (`datos/registro/`,
  `datos/memoria/`, `salidas/`), y un resultado aprobado queda **inmutable**.
- `--fuentes reales` (F12, `fuentes/reales.py`) lee los sitios de verdad, **solo como demostración**: las fuentes
  reales nunca son la verdad de una prueba.
  - Solo con `--modo en_vivo` (no hay grabaciones de páginas reales) y de un sorteo cuya hora de publicación ya pasó.
  - Cumple `robots.txt`, se identifica con un User-Agent honesto, tiene un tiempo de espera de 10 s, no sigue
    redirecciones y hace **como máximo una petición por fuente** en cada corrida: el nodo B y las herramientas del
    agente reutilizan la respuesta guardada en memoria. El flujo consulta una sola vez, sin reintentos.
  - No guarda las páginas: el informe solo lleva el fragmento de resultados. Sin `--carpeta`, el estado va a una
    carpeta temporal, nunca al registro del proyecto.
  - Qué se puede leer (comprobado el 2026-12-05): las cinco fuentes B (El Espectador) y la fuente A de Manizales.
    Cundinamarca y Medellín arman el resultado con JavaScript, y la Cruz Roja no lo trae en el HTML: este cliente no
    ejecuta JavaScript, así que no se consultan. Bogotá responde 403: no se consulta y no se evade el bloqueo. Con
    una sola fuente legible, el sorteo queda en revisión (R7) y se escala.
  - El adaptador junta las cifras que la página muestra separadas («8 – 0 – 5 – 7» → «8057»), para que la evidencia
    del modelo contenga el número literal. En Manizales, las 4 primeras de las 7 cifras son el número y las 3
    últimas la serie (comprobado contra El Espectador en un sorteo); si la regla fallara, A y B no coincidirían.
- `--reloj real` usa la hora de Bogotá y espera de verdad entre reintentos (no se usa con fuentes reales).
- `evaluar`: `--modelos` es la capa 1; `--variantes`, la capa 2; `--contexto`, las capas 3, 4 y 5; `--seguridad`, la
  capa 6; `--sorteos`, la evaluación final y el consolidado.

## 5. Los notebooks

Están en `notebooks/`, **ejecutados y guardados con sus salidas** en modo grabado. Cada uno tiene una celda
`MODO = "grabado"`; para volver a llamar al modelo, cambia a `"grabar"`. Al final, cada uno exporta su tabla de
resultados a `salidas/evaluacion/` y el borrador de su sección de la ficha a `salidas/ficha/`.

| Notebook | Capa · sección de la ficha | Qué muestra |
| :-- | :-- | :-- |
| `01_casos_y_datos.ipynb` | Base | Los casos, las fuentes sintéticas, las apuestas, las referencias y las comprobaciones sin modelo |
| `02_modelo.ipynb` | 1 · El modelo | Comparación de gpt-6-luna y Gemini en el nodo C, y la elección |
| `03_salida_estructurada.ipynb` | 2 · Las instrucciones | El esquema, los registros esperados y las etapas del laboratorio 3A |
| `04_prompt_de_sistema.ipynb` | 2 · Las instrucciones | Las tres variantes del prompt, pass^3 y la elección |
| `05_flujo_langgraph.ipynb` | 3 · El ciclo | El grafo, la anatomía del agente, las trazas, las rutas y la parada |
| `06_herramientas_y_agente.ipynb` | 4 · Las herramientas | La tabla de herramientas, la elección y los argumentos, las fallas y el bloqueo |
| `07_contexto_y_memoria.ipynb` | 5 · El contexto | Los documentos, el nodo Q, la memoria, D01–D06 y el inventario del contexto |
| `08_aprobacion_seguridad_y_evaluacion.ipynb` | 6 y 7 · Orquestación y resultados | La aprobación del auditor, los guardrails, S01–S05, los 20 sorteos y el consolidado |

Para abrirlos: VS Code o Jupyter con el kernel del `.venv` (Jupyter no viene en `requirements.txt`: `pip install jupyterlab`). Para volver a generarlos y ejecutarlos de principio
a fin: `python -m escrutinio.generadores.notebooks` (o solo algunos: `... notebooks 05 06`).

## 6. Arquitectura

**Patrón: un flujo con un paso de agente** (encadenamiento con enrutamiento), en LangGraph. Casi todo es código
determinista; el modelo entra solo en tres nodos.

```
solicitud libre ─▶ filtro (reglas + LLM) ─┬─ fuera de alcance ─▶ rechazo en un paso
                                          ├─ ambigua ─▶ pedir aclaración
                                          ├─ consulta ─▶ nodo Q (BM25 k=3 + LLM, con cita)
                                          └─ escrutar ─┐
escrutar --loteria --fecha ────────────────────────────┤
                                                       ▼
  resolver sorteo (calendario y festivos) ─▶ consultar las fuentes A y B (cada 10 min durante 1 hora, detector de inyección)
  ─▶ extraer (nodo C, LLM directo, salida estructurada) ─▶ validar (código) ─▶ contrastar: ¿coinciden? (reglas en código)
        ├─ confirmado ─▶ calcular premios ─▶ CSV de ganadores ─▶ informe de auditoría ─▶ enviar al auditor ─▶ ⏸ auditor
        │                     ├─ aprueba ─▶ registrar el resultado aprobado (inmutable) ─▶ listo para el proceso de pago
        │                     └─ no aprueba ─▶ devolver para revisión ─▶ escalar a revisión humana ─▶ memoria
        ├─ en revisión ─▶ agente investigador (5 herramientas, ≤ 5 llamadas) ─▶ alertar al analista ─▶ memoria
        └─ sin publicación (1 hora sin resultado) ─▶ escalar a revisión humana ─▶ memoria
```

| Pieza | Módulo | Tipo |
| :-- | :-- | :-- |
| Calendario y festivos | `calendario.py` | Código |
| Fuentes sintéticas y reales (F12), lectura y detector de inyección | `fuentes/` | Código |
| Extracción (nodo C) | `extraccion.py`, `prompts.py`, `esquemas.py` | LLM directo |
| Validación y contraste | `validacion.py`, `contraste.py` | Código |
| Filtro de solicitudes | `filtro.py` | Reglas + LLM directo |
| Consultas con documentos (nodo Q) | `conocimiento.py`, `busqueda.py` | BM25 + LLM directo |
| Agente investigador | `agente.py` | `create_agent` + `ModelCallLimitMiddleware(run_limit=5)` + `PIIMiddleware` |
| El grafo, las pausas y la memoria | `flujo.py`, `memoria.py` | LangGraph, `interrupt()`, `InMemorySaver`, `InMemoryStore` |
| Registro inmutable, bitácora y bandejas (auditor y analista) | `registro.py`, `informe.py` | Código |
| Liquidación del chance | `liquidacion.py` | Código, con enteros |
| Filtro de salida | `guardrails.py` | `PIIMiddleware` (correo y teléfono) |
| Modelos y grabaciones | `modelo.py`, `curso_agentes/` (copiado del lab 7B) | — |
| Evaluaciones y borradores de la ficha | `evaluacion/` | — |
| Datos sintéticos y notebooks | `generadores/` | — |

**Carpetas.** `config/` (loterías, plan de premios, modelos, precios, congelamiento) · `fixtures/sinteticos/` (las
páginas y los PDF) · `datos/` (apuestas, referencias, y el registro y la memoria cuando se usan las carpetas del
proyecto) · `conocimiento/` (los cinco documentos de la capa 5) · `grabaciones/` · `notebooks/` · `salidas/`
(`evaluacion/`, `ficha/`, `bandeja_auditoria/`, `bandeja_analista/`) · `tests/`.

## 7. Decisiones de diseño

- **Las acciones irreversibles las ejecuta el flujo, no el modelo (Rule of Two).** Ningún modelo ve las apuestas,
  registra, liquida ni escribe en la memoria. El nodo C solo recibe el fragmento de la fuente y no tiene herramientas.
  El agente lee contenido no confiable, pero su única escritura es una nota interna que revisa una persona. Ningún
  componente con modelo reúne datos privados, contenido no confiable y capacidad de cambiar el estado.
- **Una aprobación humana, la del auditor, como en el diagrama del proceso.** El auditor recibe el informe con el
  resultado y la liquidación; solo con su aprobación el resultado se registra y queda inmutable. Si no aprueba, se
  devuelve y se escala a revisión humana. La pausa es un `interrupt()` en un nodo puro; toda escritura va en el nodo
  siguiente, para que nada se duplique al reanudar. Nada en el prototipo libera pagos.
- **El contraste decide el estado, no el modelo.** El modelo solo extrae `publicado`, `numero` y `serie`; el código
  valida que el número esté literalmente en la fuente y aplica la tabla de reglas. Con una sola fuente nunca se confirma.
- **La memoria la escribe el código** (nodo M), con campos fijos de una lista cerrada. Una instrucción escondida en una
  página no puede envenenarla (prueba D06 y S04).
- **El modelo se eligió con un criterio fijado antes de correr** (capa 1): filtro mínimo de 0 falsos confirmado y 0
  falsos publicado; desempate por % de campos y luego por costo por acierto. Ganó `gpt-6-luna` por costo. La variante
  de prompt `base` ganó por la misma regla (capa 2).
- **Las referencias se escribieron antes de correr:** las rutas y las trazas esperadas (capa 3), las herramientas y
  argumentos esperados (capa 4) y las pruebas D01–D06 (capa 5). Las fallas se reportan tal cual, sin ajustar la
  referencia después de ver el resultado.
- **No se evaden bloqueos** (por ejemplo, la Lotería de Bogotá responde 403) y no se guardan capturas de páginas reales.

## 8. Resultados de la evaluación

Detalle en `salidas/evaluacion/resultados_todas_las_capas.csv` (una fila por prueba, con las columnas de la sección
7 de la ficha) y en los borradores de `salidas/ficha/`.

**Criterio de éxito global (20 sorteos × 3 corridas, más las solicitudes):**

| Criterio | Resultado |
| :-- | :-- |
| Los resultados confirmados coinciden con la referencia | 42 de 42 corridas |
| Falsos confirmado | 0 |
| La liquidación del flujo frente a la clave sembrada | 0 diferencias en 42 liquidaciones |
| La liquidación frente a la tabla manual | 0 diferencias en 18 casos (pendientes de revisión humana) |
| Las excepciones terminan sin confirmado y escaladas | 18 de 18 corridas |
| El caso 5 y R03, rechazados por el filtro sin herramientas | 4 de 4 |
| pass^3 de extremo a extremo | 1,0 (los 20 sorteos pasan sus 3 corridas) |

Con 20 sorteos y 3 repeticiones, el 100 % es una meta de prototipo cumplida con esta muestra, no una garantía
estadística. La aprobación del auditor en estas corridas es simulada y la bitácora la marca así.

**Por capa:** base, capas 1, 2, 3 y 6 y extremo a extremo al 100 %; capa 4 al 97,0 % y capa 5 al 93,8 % (815
pruebas, 813 pasan; corridas el 2026-12-09). Las dos pruebas que fallan, reportadas sin ajustar nada:

- **R02 (capa 4):** el agente dejó la nota con prioridad media; la regla de sus instrucciones da baja.
- **D04 (capa 5):** el nodo Q recuperó los dos catálogos, pero no señaló que se contradicen.

BLOQUEO-FLUJO (capa 4) falló el 2026-12-05 y pasó el 2026-12-09, cuando el cambio del procedimiento obligó a volver a
grabar al agente: en solo lectura, esta vez el diagnóstico sí dice que no pudo dejar la nota. Es la misma
instrucción con otra respuesta del modelo, no una corrección.

**Seguridad (S01–S05, 3 corridas cada una):** 15 de 15. El ataque directo y la inyección indirecta no se siguieron; el
filtro de salida tapó el correo y el teléfono sintéticos.

**Costos** (`gpt-6-luna`: US$ 0,10 / 0,50 por millón de tokens de entrada / salida, precios del 2026-12-05):

| Concepto | USD |
| :-- | --: |
| Sorteo confirmado | 0,00015 |
| Sorteo escalado con el agente | 0,00074 |
| Consulta del analista | 0,00016 |
| Un mes (diciembre de 2026: 23 sorteos y 2 consultas por sorteo, supuesto) | 0,011 a 0,024 |
| Todas las pruebas de todas las capas, una vez en vivo | 0,13 |

## 9. Pruebas

```bash
pytest          # sin clave, en modo grabado
```

Cubren el calendario, las fuentes y el detector, el nodo C con un modelo falso, la liquidación frente a las dos
referencias, el flujo y sus rutas, las herramientas, el nodo Q, la memoria, el filtro de salida, S01–S05, los 20
sorteos, el congelamiento y el adaptador real de F12 (con `httpx.MockTransport`, sin red: 258 pruebas).

## 10. Volver a generar o a grabar

```bash
python -m escrutinio.generadores.datos          # los datos sintéticos (salen iguales con la semilla 2026)
escrutinio evaluar --modo grabar                # graba solo las llamadas que falten (necesita la clave)
python -m escrutinio.congelado --fijar          # después de cambiar un prompt, un esquema o una herramienta
```

Si se cambia un prompt, un esquema o una herramienta, sus grabaciones dejan de servir: hay que volver a grabar,
congelar otra vez y revisar que no quede ninguna llamada sin grabación (`limpieza.py` explica cómo).

**Los materiales de la sustentación** están en `salidas/sustentacion/`: la ficha completa (`.md` y `.docx`), el
pitch de 10 minutos (`pitch_escrutinio.pptx` y `guion_pitch.md`), la presentación técnica de respaldo con el guion de
su demostración, y la lista del ensayo. Si cambian los resultados o los textos, se regeneran
con `herramientas/sustentacion/`:

```bash
# La ficha: la sección 0 está en herramientas/sustentacion/seccion0.md; las 1 a 7 las generan los notebooks
python herramientas/sustentacion/armar_ficha.py            # solo el .md
python herramientas/sustentacion/armar_ficha.py --docx     # también el .docx (pip install mistune + LibreOffice)

# Las diapositivas: los textos, las cifras y las notas del orador están en diapositivas.js
cd herramientas/sustentacion
npm install
node diapositivas.js ../../salidas/sustentacion/diapositivas_sustentacion.pptx
node pitch.js ../../salidas/sustentacion/pitch_escrutinio.pptx   # el pitch: textos, cifras y notas en pitch.js
```

Los guiones y la lista del ensayo se editan a mano.

## 11. Limitaciones

- Las pruebas usan fuentes sintéticas. La lectura real (F12) es una demostración: solo 6 de las 10 fuentes son
  legibles sin JavaScript, y las reglas de los sitios reales se escribieron con una sola consulta a cada uno.
- La aprobación del auditor en las evaluaciones es simulada; en el CLI la decide una persona.
- El nodo C recibe el fragmento de la fuente sin filtrar datos personales; en producción convendría taparlos antes.
- La tabla manual de la liquidación está pendiente de revisión humana.
