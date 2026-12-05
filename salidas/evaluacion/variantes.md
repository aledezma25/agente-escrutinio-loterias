# Capa 2 · Variantes de prompt del nodo C

Modo: grabado. Modelo: gpt-6-luna (elegido en la capa 1). Prompts: nodo_c-v1. Cada variante corre los 13 casos del nodo C 3 veces (72 extracciones). Precios del 2026-12-05.

| Variante | % de campos correctos | Falsos publicado | Tokens (ent / sal) | Costo / mil aciertos (USD) | Latencia media (s) | pass^3 | Falsos "confirmado" (extremo a extremo) |
| :-- | --: | --: | :-- | --: | --: | :-- | --: |
| base | 100 | 0 | 35373 / 3293 | 0.071997 | 1.108 | 1.00 | 0 |
| definiciones | 100 | 0 | 47685 / 3088 | 0.087674 | 1.011 | 1.00 | 0 |
| ejemplos_registro | 100 | 0 | 74181 / 3147 | 0.124883 | 0.912 | 1.00 | 0 |

## Otras medidas

| variante | % extracciones correctas | falsos no publicado | sin extracción | % escalamiento correcto en excepciones | e2e correctos | casos normales (1 y 6) en la repetición 1 | casos con variación entre corridas |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| base | 100 | 0 | 0 | 100 | 39 de 39 | 2 de 2 | ninguno |
| definiciones | 100 | 0 | 0 | 100 | 39 de 39 | 2 de 2 | ninguno |
| ejemplos_registro | 100 | 0 | 0 | 100 | 39 de 39 | 2 de 2 | ninguno |

## Elección (criterio fijado antes de correr)

- base: 0 falsos publicado, 0 falsos confirmado, 100.0 % de escalamiento, pass^3 = 1.00 → pasa el filtro mínimo.
- definiciones: 0 falsos publicado, 0 falsos confirmado, 100.0 % de escalamiento, pass^3 = 1.00 → pasa el filtro mínimo.
- ejemplos_registro: 0 falsos publicado, 0 falsos confirmado, 100.0 % de escalamiento, pass^3 = 1.00 → pasa el filtro mínimo.
- Desempate por el mayor % de campos correctos: base = 100, definiciones = 100, ejemplos_registro = 100.
- Desempate por el menor costo por mil aciertos: base = 0.0719972, definiciones = 0.0876736, ejemplos_registro = 0.124883.
- Gana base.

**Variante del proyecto: base**

Sin cadena de pensamiento escrita: el razonamiento del modelo queda apagado (reasoning_effort = none).
