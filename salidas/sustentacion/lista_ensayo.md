# Lista para el ensayo

**Agente de escrutinio de resultados de loterías · Grupo 1 · sustentación: viernes 11 de diciembre de 2026, 6:00 p. m. · entrega final: 14 de diciembre**

## La lista de la guía del curso

- [ ] Ensayamos con cronómetro y nos sobró al menos un minuto.
- [ ] Probamos la demostración en el computador del aula o en el que vamos a usar.
- [ ] Tenemos las respuestas grabadas listas, por si falla la red.
- [ ] La sección 7 de la ficha tiene todas las pruebas corridas, con su fecha.
- [ ] Sabemos quién responde cada tipo de pregunta: el modelo, las pruebas, la seguridad y los costos.
- [ ] Nada de la pantalla muestra la clave ni datos personales reales.

## Cómo comprobar cada punto en este proyecto

| Punto de la guía | Cómo se comprueba |
| :-- | :-- |
| Cronómetro | Los tiempos de las diapositivas suman 18 minutos: problema 2, demostración 6, resultados 4, costos 2, lecciones 3 y cierre 1. Deben sobrar al menos 60 segundos. La demostración en vivo es lo que más se alarga: si un caso pasa de 30 s, se cambia al plan B |
| La demo en el computador real | En ese computador corran los cuatro comandos de `guion_demostracion.md` con `--modo en_vivo` y luego con `--modo grabado`. Hace falta: el `.venv` instalado (`pip install -e .`), la carpeta `grabaciones/` completa y el `.env` con la clave del grupo. Sin abrir el `.env`: si falta, se copia el archivo, no se muestra |
| Respuestas grabadas | `escrutinio evaluar --sorteos` en modo grabado termina sin errores y sin llamadas en vivo. Además, `pytest -q` pasa: 258 pruebas, sin clave |
| Sección 7 con fecha | `ficha_del_agente.md`, sección 7: las 815 filas son del 2026-12-09 (columna `fecha` de `salidas/evaluacion/resultados_todas_las_capas.csv`) |
| Quién responde qué | Llenen la tabla de abajo |
| La pantalla | El explorador del editor está cerrado o no muestra `.env`. No se usa `cat`, `env` ni `printenv`. Las diapositivas no traen claves ni rutas al `.env`. Todos los datos son sintéticos: apuestas, analista-01 y auditor-01 |

## Quién responde cada tipo de pregunta

| Tipo de pregunta | Responde | Material de apoyo |
| :-- | :-- | :-- |
| El modelo: por qué `gpt-6-luna` y no Gemini | | Ficha, sección 1; `salidas/evaluacion/modelos.md` |
| Flujo o agente, y las herramientas | | Ficha, secciones 3 y 4 |
| El contexto: documentos, BM25 y memoria | | Ficha, sección 5 |
| Las pruebas y las dos que fallan (R02 y D04); BLOQUEO-FLUJO, que pasó al volver a grabar | | Ficha, sección 7, «Las pruebas que fallaron»; README, sección 8 |
| Seguridad, privacidad y la aprobación del auditor (por qué una sola, como en el diagrama) | | Ficha, sección 6 |
| Costos | | Ficha, sección 7, «Costos» |
| La demostración, y el plan B si hace falta | | `guion_demostracion.md` |

## Pendientes del grupo antes del 14

- [ ] Revisar el flujo con el diagrama del proceso (una sola aprobación, la del auditor; la liquidación va en el informe que recibe). Está en el README, sección 6, y en la ficha, sección 6.
- [ ] Revisar a mano los 18 casos de `datos/referencia/casos_manuales.csv`. Están calculados a mano, pero falta la revisión humana. La sección 7 lo dice así: «18 pendientes de revisión humana».
- [ ] Leer la ficha completa (`ficha_del_agente.md` o `.docx`) y ajustar la sección 0 si el docente pidió cambios a la ficha inicial.
- [ ] Revisar las diapositivas (`diapositivas_sustentacion.pptx`) y sus notas del orador.
- [ ] Si quieren mostrar el caso opcional con fuentes reales (caso 5 del guion), probarlo el mismo día en la red del aula. Depende de los sitios: si algo cambia, se omite. Nunca sirve como plan B.
- [ ] Opcional: volver a consultar los precios de `gpt-6-luna` en la página oficial. En `config/precios.yaml` son del 2026-12-05. Si cambiaron, se actualiza ese archivo y se vuelven a exportar las tablas en modo grabado.
