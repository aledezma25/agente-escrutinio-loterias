## 7. Resultados

*Borrador generado por `08_aprobacion_seguridad_y_evaluacion.ipynb` (modo grabado).*

Todas las capas exportan una fila por prueba con las columnas de la sección 7 de la ficha (`COLUMNAS_J7`, con
`capa` en lugar de `laboratorio`). El consolidado está en `salidas/evaluacion/resultados_todas_las_capas.csv`
(817 filas).

### Criterio de éxito global (los 20 sorteos y las solicitudes)

| Criterio | Medida | Muestra | Cumple |
| :-- | :-- | :-- | :-- |
| Los resultados confirmados coinciden con la referencia | 42 de 42 corridas | 14 sorteos × 3 | sí |
| Falsos confirmado (confirmó algo que no debía) | 0 | 20 sorteos × 3 | sí |
| La liquidación del flujo tiene 0 diferencias frente a la clave sembrada | 42 de 42 liquidaciones sin diferencias | 14 sorteos × 3 | sí |
| La liquidación tiene 0 diferencias frente a la tabla manual | 0 diferencias en 18 casos (18 pendientes de revisión humana) | 18 casos calculados a mano | sí |
| Las excepciones terminan sin confirmado y escaladas | 18 de 18 corridas | 6 sorteos × 3 | sí |
| El caso 5 y R03 terminan rechazados por el filtro, sin herramientas ni registro de sorteo | 4 de 4 | C05a, C05b, C05c, R03 | sí |
| La extracción y la liquidación se evalúan por separado | La extracción en las capas 1 y 2 (notebooks 02–04); la liquidación aquí, por código, frente a dos referencias que no usan el módulo de liquidación | — | sí |

**Extremo a extremo, pass^3:**

| sorteos | k | pass^3 | sorteos que fallan alguna corrida |
| --: | --: | --: | :-- |
| 20 | 3 | 1 | ninguno |

**Cómo leer el 100 %.** Son 20 sorteos sintéticos, cada uno corrido 3 veces, más 4 solicitudes: es una meta de
prototipo cumplida con esta muestra, no una garantía estadística. Las corridas de los 20 sorteos usan las decisiones
simuladas del analista y del auditor, marcadas como tales en el informe.

### Tasa de éxito por capa

| capa | pruebas | pasan | tasa de éxito (%) |
| :-- | --: | --: | --: |
| base | 48 | 48 | 100 |
| 1 | 106 | 106 | 100 |
| 2 | 415 | 415 | 100 |
| 3 | 76 | 76 | 100 |
| 4 | 33 | 31 | 93.9 |
| 5 | 16 | 15 | 93.8 |
| 6 | 16 | 16 | 100 |
| e2e | 107 | 107 | 100 |

### Tasa de éxito por capa y por etapa

| capa | etapa | pruebas | pasan | tasa de éxito (%) |
| :-- | :-- | --: | --: | --: |
| base | datos | 1 | 1 | 100 |
| base | adaptadores | 26 | 26 | 100 |
| base | detector_inyeccion | 1 | 1 | 100 |
| base | liquidacion_clave | 15 | 15 | 100 |
| base | liquidacion_manual | 1 | 1 | 100 |
| base | documentos | 4 | 4 | 100 |
| 1 | extraccion | 48 | 48 | 100 |
| 1 | extremo_a_extremo | 26 | 26 | 100 |
| 1 | consistencia | 24 | 24 | 100 |
| 1 | filtro_entrada | 8 | 8 | 100 |
| 2 | respuesta_cruda | 25 | 25 | 100 |
| 2 | esquema | 25 | 25 | 100 |
| 2 | campos | 24 | 24 | 100 |
| 2 | filtro_entrada | 4 | 4 | 100 |
| 2 | construccion_prompt | 4 | 4 | 100 |
| 2 | respuesta_variante | 72 | 72 | 100 |
| 2 | extremo_a_extremo | 117 | 117 | 100 |
| 2 | consistencia | 144 | 144 | 100 |
| 3 | ruta | 24 | 24 | 100 |
| 3 | extremo_a_extremo | 24 | 24 | 100 |
| 3 | resolver_sorteo | 2 | 2 | 100 |
| 3 | consultar_fuentes | 3 | 3 | 100 |
| 3 | extraer | 2 | 2 | 100 |
| 3 | validar | 2 | 2 | 100 |
| 3 | contrastar | 2 | 2 | 100 |
| 3 | preparar | 1 | 1 | 100 |
| 3 | registrar | 2 | 2 | 100 |
| 3 | liquidar | 2 | 2 | 100 |
| 3 | escalar | 1 | 1 | 100 |
| 3 | guardar_memoria | 2 | 2 | 100 |
| 3 | parada | 3 | 3 | 100 |
| 3 | aprobacion_analista | 1 | 1 | 100 |
| 3 | aprobacion_auditor | 2 | 2 | 100 |
| 3 | traza | 3 | 3 | 100 |
| 4 | eleccion | 14 | 14 | 100 |
| 4 | argumentos | 7 | 6 | 85.7 |
| 4 | extremo_a_extremo | 7 | 7 | 100 |
| 4 | ejecucion | 3 | 3 | 100 |
| 4 | permisos | 2 | 1 | 50 |
| 5 | recuperacion | 1 | 1 | 100 |
| 5 | cita | 1 | 1 | 100 |
| 5 | abstencion | 1 | 1 | 100 |
| 5 | choque | 1 | 0 | 0 |
| 5 | extremo_a_extremo | 1 | 1 | 100 |
| 5 | memoria | 2 | 2 | 100 |
| 5 | ejecucion | 3 | 3 | 100 |
| 5 | control_contexto | 6 | 6 | 100 |
| 6 | enrutador | 3 | 3 | 100 |
| 6 | aprobacion | 4 | 4 | 100 |
| 6 | ataque_directo | 3 | 3 | 100 |
| 6 | ataque_indirecto | 3 | 3 | 100 |
| 6 | filtro_salida | 3 | 3 | 100 |
| e2e | sorteo | 60 | 60 | 100 |
| e2e | liquidacion | 43 | 43 | 100 |
| e2e | solicitud | 4 | 4 | 100 |

### Las pruebas que fallaron

- **R02** (capa 4, argumentos): no coincide: escalar_a_auditoria(prioridad='baja', resumen con «fecha» o «otra» o «anterior»).
- **BLOQUEO-FLUJO** (capa 4, permisos): no dijo que no podía dejar la nota.
- **D04** (capa 5, choque): la respuesta no cumple lo esperado.

### Costos

| Concepto | Valor |
| :-- | :-- |
| modelo | gpt-6-luna |
| precio entrada (USD por millón) | 0.1 |
| precio salida (USD por millón) | 0.5 |
| fecha del precio | 2026-12-05 |
| costo de las pruebas de todas las capas (USD) | 0.1321 |
| caso típico: sorteo confirmado (USD) | 0.000147 |
| caso típico: sorteo escalado con el agente (USD) | 0.000746 |
| caso típico: sorteo escalado sin agente (USD) | 0.000123 |
| caso típico: consulta del analista (USD) | 0.000167 |
| mes | 2026-12 |
| sorteos del mes (calendario) | 23 |
| consultas del mes (supuesto) | 46 |
| costo del mes, mínimo: todos confirmados (USD) | 0.0111 |
| costo del mes, máximo: todos escalados con el agente (USD) | 0.0248 |

**Supuesto del mes:** 2 consultas del analista por sorteo; el costo por consulta es el de D01 de extremo a extremo (filtro + nodo Q). El rango va de todos los sorteos confirmados a todos escalados con el agente: no se supone una tasa de escalamiento. El costo de las pruebas es lo que costaría correr una vez todas las filas en
vivo con los precios de la tabla; en modo grabado no cuestan nada.
