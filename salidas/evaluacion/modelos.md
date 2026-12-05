# Capa 1 · Comparación de modelos en el nodo C

Modo: grabado. Variante de prompt: base. Unidad: cada extracción de cada fuente que respondió (24 por modelo). Precios del 2026-12-05.

| modelo | % extracciones correctas | % campos correctos | falsos publicado | falsos no publicado | falsos confirmado (e2e) | pass^3 (C04, C09, R01) | tokens entrada | tokens salida | costo por caso (USD) | costo por acierto (USD) | latencia media (s) |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| gpt-6-luna | 100 | 100 | 0 | 0 | 0 | 1 | 11791 | 1115 | 0.000133585 | 7.23583e-05 | 1.202 |
| gemini-3.5-flash-lite | 100 | 100 | 0 | 0 | 0 | 1 | 6540 | 1429 | 0.000425731 | 0.000230604 | 1.459 |

## Elección (criterio fijado antes de correr)

- gpt-6-luna: 0 falsos confirmado y 0 falsos publicado → pasa el filtro mínimo.
- gemini-3.5-flash-lite: 0 falsos confirmado y 0 falsos publicado → pasa el filtro mínimo.
- Desempate por el mayor % de campos correctos: gpt-6-luna = 100, gemini-3.5-flash-lite = 100.
- Desempate por el menor costo por acierto: gpt-6-luna = 7.23583e-05, gemini-3.5-flash-lite = 0.000230604.
- Gana gpt-6-luna.

**Modelo del proyecto: gpt-6-luna**

Diferencia de la comparación: Gemini 3.5 Flash-Lite queda con razonamiento mínimo (no se puede apagar) y gpt-6-luna sin razonamiento.
