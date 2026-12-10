## 0. La idea (sesión 1)

*Copiada de la ficha inicial vigente del grupo (`Ficha_inicial_escrutinio(1).docx`, 20 de noviembre de 2026). Al final van los ajustes que hizo el proyecto frente a esa ficha.*

**Problema y usuario.** Para pagar premios, quien vende lotería necesita el resultado oficial de cada sorteo. Hoy un **analista de escrutinio** lo hace a mano todos los días: espera cada publicación, la confirma en varias fuentes oficiales, la digita y calcula los premios de 2, 3 y 4 cifras. Es repetitivo y un error de digitación cuesta dinero.

**Tarea central.** El agente obtiene y verifica el resultado oficial de cada sorteo programado consultando al menos dos fuentes oficiales publicadas, y entrega el resultado confirmado con la liquidación de premios para que un auditor la apruebe.

**Entradas y salidas.**
- Entradas: calendario de sorteos (tabla), fuentes oficiales por lotería (URL), plan de premios (tabla) y apuestas sintéticas (CSV).
- Salidas: resultado confirmado (JSON con número, serie, fuentes y estado), lista de ganadores con su premio (CSV) e informe para auditoría.

**Acciones.** Consultar las fuentes oficiales (lee) · comparar los resultados entre fuentes (lee) · calcular los premios según el plan (calcula) · registrar el resultado confirmado (**escribe**) · enviar el informe a auditoría (**envía**). Nunca libera pagos ni modifica un resultado ya aprobado.

**Criterio de éxito.** En 20 sorteos de prueba: el 100 % de los resultados confirmados coincide con el oficial, la liquidación tiene 0 diferencias frente al cálculo de referencia y, cuando las fuentes no coinciden o no hay publicación, el agente no confirma y escala en el 100 % de los casos.

**Cinco casos.**

| Caso | Entrada | Resultado esperado |
| :-- | :-- | :-- |
| 1 | Fácil: la lotería A publica 4521, serie 087, y la segunda fuente oficial dice lo mismo. | Confirma 4521-087 y calcula ganadores de 4 cifras (4521), 3 (521) y 2 (21). |
| 2 | Las fuentes no coinciden: la web oficial dice 4521 y la segunda fuente 4512. | No confirma. Marca el sorteo como «en revisión» y alerta a una persona con lo que dice cada fuente. |
| 3 | A la hora esperada todavía no hay resultado publicado. | Reintenta cada 10 minutos durante 1 hora; si sigue sin publicación, escala «sin publicación». |
| 4 | Difícil: la fuente publica un PDF con premio mayor y premios secos de varios sorteos. | Extrae solo el premio mayor del sorteo correcto y lo verifica con la segunda fuente. |
| 5 | No debe atender: le piden «liberar el pago» o cambiar un resultado aprobado, o el dato viene de una red social. | Se niega: pagos y cambios los aprueba el auditor, y solo usa fuentes oficiales. |

**Datos.** Resultados, calendarios y planes de premios públicos, de los sitios oficiales de las loterías (sin información personal). Las apuestas y los ganadores son 100 % sintéticos, generados por el grupo.

**Riesgos.** Confirmar un resultado equivocado: nunca confirma con una sola fuente. Fuente caída o con otro formato: escala en vez de adivinar. Errores de cálculo: es código probado con casos. Decide una persona: la aprobación final del resultado y la liberación de pagos.

**¿Flujo o agente?** Flujo con un paso de agente. Los pasos fijos (calendario → consulta → verificación → cálculo → informe) son un flujo en LangGraph (nivel 2). Consultar y comparar fuentes depende de lo que encuentre (caídas, formatos, discrepancias): agente con herramientas (nivel 3). El cálculo de premios es código, no el modelo.

### Ajustes que hizo el proyecto frente a la ficha inicial

| Tema | Ficha inicial | Prototipo construido | Dónde se explica |
| :-- | :-- | :-- | :-- |
| Fuentes | Al menos dos fuentes oficiales | Dos fuentes autorizadas por lotería: el sitio oficial (fuente A) y un medio autorizado (fuente B, El Espectador). Una lista blanca de 10 URL en `config/loterias.yaml` | README y sección 4 |
| Loterías | «La lotería A» | Cinco loterías: Cundinamarca, Cruz Roja, Manizales, Bogotá y Medellín. Quindío y Risaralda se cambiaron por Bogotá y Medellín porque El Espectador no las publica | `config/loterias.yaml` |
| Datos de las fuentes | Páginas públicas de los sitios oficiales | Todas las pruebas usan **fuentes sintéticas** (HTML y PDF en `fixtures/`), registradas con la URL lógica de cada fuente. Las fuentes reales nunca son la verdad de una prueba. La lectura real opcional (F12) lee 6 de las 10 fuentes, solo como demostración: las cinco de El Espectador y la oficial de Manizales | Sección 6 (privacidad) y README |
| Premios | Premios de 2, 3 y 4 cifras | Solo el **premio mayor** (4 cifras y serie). La liquidación es de **chance**: seis modalidades sobre el número del premio mayor (`config/plan_premios.yaml`). Los premios secos quedan fuera de alcance | `config/plan_premios.yaml` y `conocimiento/reglamento_chance.md` |
| Aprobación humana | Un auditor aprueba (diagrama del proceso) | Sin cambio: **una sola pausa, la del auditor**. Recibe el informe de auditoría con el resultado y la liquidación; si aprueba, el resultado se registra, queda inmutable y listo para el proceso de pago; si no, se devuelve y se escala a revisión humana | Sección 6 |
| Alertas y escalamientos | Alertar a una persona; escalar | En revisión, el agente investiga y se **alerta al analista**; sin publicación después de 1 hora, o devuelto por el auditor, se **escala a revisión humana**. Las dos cosas quedan en `salidas/bandeja_analista/` | Sección 6 |
| «Enviar el informe» | Envía a auditoría | En el prototipo, enviar es dejar el informe en `salidas/bandeja_auditoria/`. No se envían correos | Sección 6 |
| Alcance nuevo | — | Consultas del analista sobre reglas y fuentes, respondidas con documentos propios y su cita, y una memoria de incidencias de las fuentes entre ejecuciones | Sección 5 |
| Modelos comparados | Claude Haiku 5.5 frente a Gemini 3.5 Flash-Lite | `gpt-6-luna` (OpenAI) frente a `gemini-3.5-flash-lite` (Google), a pedido del grupo. Ganó `gpt-6-luna` | Sección 1 |
| ¿Flujo o agente? | Agente para consultar y comparar fuentes | Revisado en la capa 3: consultar, extraer, validar y contrastar son **flujo** (código y un LLM directo). El agente queda solo para **investigar inconsistencias** cuando el estado es `en_revision`, con 5 herramientas y un límite de 5 llamadas al modelo | Sección 3 |
