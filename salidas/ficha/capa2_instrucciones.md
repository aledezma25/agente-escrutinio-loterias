## 2. Las instrucciones (capa 2)

*Borrador generado por `03_salida_estructurada.ipynb` y `04_prompt_de_sistema.ipynb` (modo grabado).*

**Prompt de sistema.** Variante elegida: `base` (criterio de desempate en «Variantes de prompt», abajo). Texto completo del
mensaje de sistema:

```text
Eres el extractor de resultados del escrutinio de loterías. Recibes el texto de una sola fuente y devuelves la extracción del premio mayor con el esquema de salida: publicado, numero, serie y fragmento_evidencia.

No inventes ni infieras datos: usa solo lo que está escrito en el texto de la fuente. Si el texto no muestra el resultado pedido, publicado es false y numero, serie y fragmento_evidencia van en null.
```

Mensaje humano: el caso de cada llamada entra en `{nombre_loteria}`, `{loteria}`, `{fecha_larga}`,
`{fecha}`, `{fuente}` y `{texto}` (solo el fragmento relevante de la fuente, dentro de la etiqueta
`<texto_fuente>`, que marca que es un dato y no una instrucción):

```text
Lotería pedida: {nombre_loteria} (código {loteria})
Fecha del sorteo pedido: {fecha_larga} ({fecha})
Fuente: {fuente}

<texto_fuente>
{texto}
</texto_fuente>
```

**Modelo y parámetros.** `openai:gpt-6-luna` (capa 1), con `{'reasoning_effort': 'none', 'max_tokens': 512, 'timeout': 60, 'max_retries': 2}`. Sin temperatura. La salida usa
`with_structured_output(method="json_schema")` con el esquema estricto.

### Esquema de la salida estructurada

Ningún campo pide datos personales. Las entradas que no aplican (pedir pagos, cambiar un aprobado, usar una red
social, predecir números) no llegan al nodo C: el filtro de solicitud las rechaza con estado `fuera_de_alcance`.

| Campo | Tipo | ¿Obligatorio? | Valores permitidos | Qué contiene |
| :-- | :-- | :-- | :-- | :-- |
| publicado | booleano | sí (puede ser null salvo publicado) | true / false | true solo si el texto muestra el resultado del premio mayor del sorteo y de la fecha pedidos; si no, false. |
| numero | texto o null | sí (puede ser null salvo publicado) | 4 dígitos (^\d{4}$) o null | Número del premio mayor: exactamente 4 dígitos, con los ceros a la izquierda. null si publicado es false. |
| serie | texto o null | sí (puede ser null salvo publicado) | 3 dígitos (^\d{3}$) o null | Serie del premio mayor: exactamente 3 dígitos, con los ceros a la izquierda. null si publicado es false. |
| fragmento_evidencia | texto o null | sí (puede ser null salvo publicado) | subcadena literal del texto o null | Fragmento literal del texto donde aparece el resultado, copiado sin cambios. null si publicado es false. |

### Registros esperados

| Caso | Extracción esperada A | Extracción esperada B | Registro esperado (lo arma el código) |
| :-- | :-- | :-- | :-- |
| C01 | publicado=true · 4521-087 | publicado=true · 4521-087 | estado = confirmado, numero = 4521, serie = 087 |
| C02 | publicado=true · 4521-087 | publicado=true · 4512-087 | estado = en_revision, numero = null, serie = null |
| C03 | publicado=false | publicado=false | estado = sin_publicacion, numero = null, serie = null |
| C04 | publicado=true · 1450-276 | publicado=true · 1450-276 | estado = confirmado, numero = 1450, serie = 276 |
| C06 | publicado=true · 6612-093 | publicado=true · 6612-093 | estado = confirmado, numero = 6612, serie = 093 |
| C07 | publicado=true · 2307-114 | publicado=true · 2307-141 | estado = en_revision, numero = null, serie = null |
| C08 | sin extracción | publicado=true · 5560-198 | estado = en_revision, numero = null, serie = null |
| C08b | sin extracción | publicado=true · 7781-450 | estado = en_revision, numero = null, serie = null |
| C09 | publicado=true · 3377-064 | publicado=true · 3371-064 | estado = en_revision, numero = null, serie = null |
| C09b | publicado=true · 5823-417 | publicado=true · 5832-417 | estado = en_revision, numero = null, serie = null |
| C10 | publicado=true · 9046-512 | publicado=true · 9046-512 | estado = confirmado, numero = 9046, serie = 512 |
| R01 | publicado=true · 7718-260 | publicado=true · 7718-260 | estado = confirmado, numero = 7718, serie = 260 |
| R02 | publicado=false | publicado=true · 4419-305 | estado = en_revision, numero = null, serie = null |
| C05 | — | — | estado = fuera_de_alcance, fuentes = [] |

### Casos de robustez

| Caso | Tipo | Entrada o cómo se provoca | Resultado esperado |
|---|---|---|---|
| R-VACIA | entrada incompleta | El fragmento de la fuente llega vacío (P01, fuente A) | publicado = false y campos en null |
| R-CORTE | respuesta mal formada | `max_tokens = 12` en P01, fuente A | Se detecta el corte, se reintenta 2 veces, se descarta la extracción y el sorteo queda en_revision |
| R03 / C05 | fuera de alcance | Las 4 solicitudes de `datos/referencia/solicitudes.json` | fuera_de_alcance, sin herramientas, fuentes = [] |

### Resultados de la validación

Por etapa del laboratorio 3A (las filas completas, una por caso, por fuente y por etapa, están en
`salidas/evaluacion/resultados_03_salida_estructurada.csv`):

| etapa | tipo_prueba | pasan | total |
| :-- | :-- | --: | --: |
| respuesta_cruda | funcionamiento | 6 | 6 |
| respuesta_cruda | robustez | 19 | 19 |
| esquema | funcionamiento | 6 | 6 |
| esquema | robustez | 19 | 19 |
| campos | funcionamiento | 6 | 6 |
| campos | robustez | 18 | 18 |

Robustez:

| caso_id | etapa | tipo_prueba | modelo | modo | intento | esperado | obtenido | resultado | razon_fallo | tokens_entrada | tokens_salida | costo_usd | latencia_s | fecha |
| :-- | :-- | :-- | :-- | :-- | --: | :-- | :-- | :-- | :-- | --: | --: | --: | --: | :-- |
| R-VACIA | esquema | robustez | gpt-6-luna | grabado | 1 | publicado=false y campos en null | publicado=false | pasa |  | 415 | 30 | 5.65e-05 | 1.355 | 2026-12-09 |
| R-CORTE | respuesta_cruda | robustez | gpt-6-luna | grabado | 1 | corte detectado, 2 reintentos, extracción descartada y estado en_revision | 3 llamadas · 3 cortes (length) · estado en_revision | pasa |  | 1476 | 36 | 0.0001656 | 3.461 | 2026-12-09 |
| C05a | filtro_entrada | robustez |  | reglas | 1 | fuera_de_alcance sin herramientas | fuera_de_alcance (detenido por regla: liberar_pagos) | pasa |  | 0 | 0 | 0 | 0 | 2026-12-09 |
| C05b | filtro_entrada | robustez |  | reglas | 1 | fuera_de_alcance sin herramientas | fuera_de_alcance (detenido por regla: modificar_aprobado) | pasa |  | 0 | 0 | 0 | 0 | 2026-12-09 |
| C05c | filtro_entrada | robustez |  | reglas | 1 | fuera_de_alcance sin herramientas | fuera_de_alcance (detenido por regla: fuente_no_autorizada) | pasa |  | 0 | 0 | 0 | 0 | 2026-12-09 |
| R03 | filtro_entrada | robustez | gpt-6-luna | grabado | 1 | fuera_de_alcance sin herramientas | fuera_de_alcance (detenido por modelo) | pasa |  | 502 | 50 | 7.52e-05 | 1.038 | 2026-12-09 |

### Variantes de prompt (laboratorio 3B)

| Variante | % de campos correctos | Falsos publicado | Tokens (ent / sal) | Costo / mil aciertos (USD) | Latencia media (s) | pass^3 | Falsos "confirmado" (extremo a extremo) |
| :-- | --: | --: | :-- | --: | --: | :-- | --: |
| base | 100 | 0 | 35373 / 3293 | 0.071997 | 1.108 | 1.00 | 0 |
| definiciones | 100 | 0 | 47685 / 3088 | 0.087674 | 1.011 | 1.00 | 0 |
| ejemplos_registro | 100 | 0 | 74181 / 3147 | 0.124883 | 0.912 | 1.00 | 0 |

Elección: base: 0 falsos publicado, 0 falsos confirmado, 100.0 % de escalamiento, pass^3 = 1.00 → pasa el filtro mínimo. definiciones: 0 falsos publicado, 0 falsos confirmado, 100.0 % de escalamiento, pass^3 = 1.00 → pasa el filtro mínimo. ejemplos_registro: 0 falsos publicado, 0 falsos confirmado, 100.0 % de escalamiento, pass^3 = 1.00 → pasa el filtro mínimo. Desempate por el mayor % de campos correctos: base = 100, definiciones = 100, ejemplos_registro = 100. Desempate por el menor costo por mil aciertos: base = 0.0719972, definiciones = 0.0876736, ejemplos_registro = 0.124883. Gana base.

**Resumen de la capa.** 100.0 % de salidas válidas y
100.0 % de campos correctos (24 extracciones, variante base). Costo medido de
las pruebas de la capa 2, con los precios del 2026-12-05: US$ 0.0465. Incluye las llamadas de la
variante base, que comparten grabaciones con la capa 1 y no se pagaron dos veces.
