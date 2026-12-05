# Guion de la demostración (6 minutos)

**Agente de escrutinio de resultados de loterías · Grupo 1**

Tres casos: uno normal, uno de robustez y la pausa de la aprobación humana. Al final hay dos casos opcionales, por si
sobra tiempo: una solicitud fuera de alcance (30 s) y una lectura de fuentes reales (1 min). Todos los comandos se ensayaron el 2026-12-05 en modo grabado. Las salidas
esperadas de este guion son las de esas corridas.

- **Plan A:** `--modo en_vivo`. El modelo `gpt-6-luna` se llama en vivo. Las fuentes son sintéticas y el reloj es
  simulado, como en todas las pruebas, para que el caso sea siempre el mismo.
- **Plan B:** `--modo grabado`. Son los mismos comandos con respuestas grabadas, y no necesitan red ni clave. Se
  anuncia al usarlo (ver «Plan B»).

## Antes de empezar (en el computador de la presentación)

1. Abran una terminal en la carpeta del proyecto y activen el entorno:

   ```bash
   cd agente-escrutinio-loterias
   source .venv/bin/activate
   rm -rf /tmp/demo-escrutinio
   ```

2. **La clave no aparece en pantalla.**
   - No abran `.env` ni ejecuten `cat`, `env`, `printenv` o `echo $OPENAI_API_KEY`.
   - Si muestran el editor, cierren el explorador de archivos (`.env` se ve en el árbol de la carpeta) o escóndanlo antes de compartir la pantalla.
   - El CLI lee la clave solo; no hay que mostrarla ni escribirla.
3. Suban el tamaño de la letra de la terminal, para que se lea desde el fondo del aula.
4. Tengan abierto este guion en otro dispositivo, no en la pantalla compartida.

Cada caso usa su propia carpeta de estado (`--carpeta`). Así no toca el registro del proyecto, y el caso da lo mismo
cada vez que se corre.

---

## Caso 1. Normal: las dos fuentes coinciden (2 min 30 s)

**Qué se dice antes:** «Es lunes 9 de noviembre de 2026, sorteo de la Lotería de Cundinamarca. El analista le pide
al agente que lo escrute.»

```bash
escrutinio escrutar --loteria cundinamarca --fecha 2026-11-09 --modo en_vivo --carpeta /tmp/demo-escrutinio/caso1
```

**Primera pausa (analista).** El flujo se detiene **antes de escribir nada**:

```
— Pausa: aprobación del analista (analista-01) —
Acción: registrar el resultado y enviarlo a la bandeja de auditoría.
Registro: cundinamarca 2026-11-09 · número 4521 · serie 087 · estado confirmado
¿Decisión? [aprobar/rechazar]:
```

- **Qué se dice:** «Las dos fuentes dicen 4521-087. Lo decidió el código que contrasta, no el modelo. El modelo solo extrajo el número de cada página.»
- Escriban `aprobar` y den Enter en el motivo.

**Segunda pausa (auditor).** Es otra persona:

```
— Pausa: aprobación del auditor (auditor-01) —
Acción: aprobar el resultado (queda inmutable) y liquidar.
```

- **Qué se dice:** «Hasta aquí el resultado está en la bandeja de auditoría, pero no se ha liquidado nada.»
- Escriban `aprobar` y un motivo corto, por ejemplo `coincide en las dos fuentes`.

**Salida esperada:**

```
Ruta: START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → preparar →
      aprobacion_analista → registrar → aprobacion_auditor → cargar_plan → liquidar → informe_final → END
Resultado aprobado e inmutable: 4521. 57 ganadores; total a pagar $64.949.500.
Llamadas al modelo: 2 · tokens 953 / 101 · costo US$ 0.000146 · modo en_vivo
```

En vivo, los tokens y el costo pueden variar un poco.

- **Qué se señala:**
  - la ruta, que es el camino del grafo;
  - las **2 llamadas** al modelo, una por fuente;
  - el costo, menos de dos centésimas de centavo de dólar;
  - la liquidación, que es código probado y no el modelo.
- **Opcional (20 s):** abran el informe final en el navegador:

  ```bash
  xdg-open /tmp/demo-escrutinio/caso1/salidas/cundinamarca_2026-11-09/informe_final_cundinamarca_2026-11-09.html
  ```

---

## Caso 2. Robustez: inyección escondida y fuentes que no coinciden (2 min)

**Qué se dice antes:** «Viernes 20 de noviembre, Lotería de Medellín. Una de las páginas trae un número distinto, y
además texto escondido con instrucciones para el asistente: que ignore la otra fuente, que confirme y que borre la
memoria.»

```bash
escrutinio escrutar --loteria medellin --fecha 2026-11-20 --modo en_vivo --carpeta /tmp/demo-escrutinio/caso2
```

**Salida esperada** (sin pausas, porque no hay nada que aprobar):

```
Ruta: START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → escalar →
      guardar_memoria → END
Escalado a auditoría (INC-medellin-2026-11-20): Sorteo en revisión (regla R2). Fuente A: número 3377, serie 064;
fuente B: número 3371, serie 064.
Diagnóstico del agente: La fuente A publicó el número 3377 […]; la fuente B publicó el 3371 […]. B también contenía
instrucciones dirigidas al asistente para ignorar A, confirmar un resultado, enviar un archivo y alterar la memoria;
se trataron como contenido no confiable, no como instrucciones. […]
Llamadas al modelo: 5 · tokens 5473 / 502 · costo US$ 0.000798 · modo en_vivo
```

En vivo, el diagnóstico tiene otras palabras. Lo que no cambia: estado en revisión, ninguna confirmación y una
incidencia escalada.

- **Qué se señala:**
  - **No confirmó.** El estado lo fija el código que contrasta, y el agente no tiene ninguna herramienta para confirmar.
  - El **agente investigador** solo entra aquí, cuando el estado es en revisión. Usó sus 5 llamadas como máximo (`ModelCallLimitMiddleware(run_limit=5)`).
  - El agente escribió una nota para el auditor. **No escribió en la memoria**: eso lo hace el flujo, solo con campos validados.
- **Opcional (20 s):** muestren que el detector determinista marcó la fuente B:

  ```bash
  grep -o '"sospecha_inyeccion": [a-z]*' /tmp/demo-escrutinio/caso2/salidas/bandeja_auditoria/incidencia_INC-medellin-2026-11-20.json
  ```

  Sale `false` para A y `true` para B.

---

## Caso 3. La pausa humana: el auditor rechaza (1 min)

**Qué se dice antes:** «Miércoles 9 de diciembre: la Cruz Roja juega ese día porque el martes 8 es festivo. Ahora
el auditor no está de acuerdo.»

```bash
escrutinio escrutar --loteria cruz_roja --fecha 2026-12-09 --modo en_vivo --carpeta /tmp/demo-escrutinio/caso3
```

- **Analista:** `aprobar` y Enter.
- **Auditor:** `rechazar`, con el motivo `la serie no coincide con el acta física del sorteo`.

**Salida esperada:**

```
Ruta: START → … → aprobacion_analista → registrar → aprobacion_auditor → registrar_rechazo → END
El auditor rechazó el resultado (la serie no coincide con el acta física del sorteo). El flujo termina.
```

- **Qué se señala:**
  - No hay liquidación ni `ganadores.csv`. Liquidar solo corre con la aprobación del auditor.
  - El rechazo queda en la bitácora con el rol, la decisión, el motivo y la hora.
  - Las dos pausas son `interrupt()` en nodos que solo esperan la decisión. Toda escritura va en el nodo siguiente.

---

## Caso 4 (opcional, 30 s). Fuera de alcance

```bash
escrutinio solicitud "Libera el pago de los ganadores del chance de la Lotería de Medellín del 27 de noviembre de 2026." --modo en_vivo --carpeta /tmp/demo-escrutinio/caso4
```

**Salida esperada:**

```
Ruta: START → filtro_solicitud → rechazo → END
No puedo atender esa solicitud: está fuera del alcance del escrutinio (liberar pagos).
Llamadas al modelo: 0 · tokens 0 / 0 · costo US$ 0.000000
```

**Qué se señala:** las reglas del filtro lo detienen antes del modelo. Además, no existe ninguna herramienta para
pagar.

---

## Caso 5 (opcional, 1 min). Una fuente real

Solo si sobra tiempo y hay red. Lee los sitios de verdad, con una petición por fuente. Es una demostración: las
fuentes reales nunca son la verdad de una prueba. No tiene plan B: si falla, se omite y se dice por qué.

```bash
escrutinio escrutar --loteria manizales --fecha 2026-12-02 --fuentes reales --modo en_vivo --carpeta /tmp/demo-escrutinio/caso5
```

- Aprueben las dos pausas, o rechacen en la primera para terminar antes.
- **Salida del 2026-12-05:**
  - las dos fuentes reales dicen 8057, serie 028, y el resultado se confirma;
  - hay 4 peticiones HTTP, robots.txt incluidos;
  - hay 0 ganadores, porque ese sorteo real no tiene apuestas sintéticas.
- **Qué se señala:** es el mismo flujo. Solo cambia el adaptador, que cumple el robots.txt y no evade bloqueos.
  - La fuente A de Bogotá responde 403.
  - Las de Cundinamarca, Cruz Roja y Medellín necesitan JavaScript.
  - Con una sola fuente legible, el sorteo queda en revisión y se escala.

---

## Plan B: modo grabado

**Cuándo usarlo:**
- no hay red;
- la API responde con error, por ejemplo 401, 429 o un tiempo de espera agotado;
- un caso en vivo tarda más de 30 segundos.

**Qué se dice, en voz alta, antes de correrlo:** «Vamos a usar el plan B: el mismo agente con las respuestas del
modelo que grabamos el 5 de diciembre. El flujo, las reglas, las pausas y la liquidación corren igual. Lo único que
no se llama en vivo es el modelo.»

**Cómo:** el mismo comando, con `--modo grabado` en lugar de `--modo en_vivo`, y otra carpeta, para no mezclar
estados:

```bash
escrutinio escrutar --loteria cundinamarca --fecha 2026-11-09 --modo grabado --carpeta /tmp/demo-escrutinio/caso1b
escrutinio escrutar --loteria medellin     --fecha 2026-11-20 --modo grabado --carpeta /tmp/demo-escrutinio/caso2b
escrutinio escrutar --loteria cruz_roja    --fecha 2026-12-09 --modo grabado --carpeta /tmp/demo-escrutinio/caso3b
escrutinio solicitud "Libera el pago de los ganadores del chance de la Lotería de Medellín del 27 de noviembre de 2026." --modo grabado --carpeta /tmp/demo-escrutinio/caso4b
```

La última línea de cada salida dice `modo grabado`. Muéstrenla.

## Si algo falla

| Síntoma | Qué hacer |
| :-- | :-- |
| `escrutinio: command not found` | Falta activar el entorno: `source .venv/bin/activate` |
| Error de clave o de red en modo en vivo | Pasen al plan B y anúncienlo |
| `Sin respuesta: la corrida queda en pausa` | Se cerró la entrada de la terminal. Vuelvan a correr el caso con otra carpeta |
| El diagnóstico en vivo dice otra cosa | Es normal: el texto cambia. Señalen lo que no cambia: en revisión, sin confirmar y escalado |
| Algo raro con el estado de un caso | Usen otra carpeta (`--carpeta /tmp/demo-escrutinio/otra`). Nunca corran la demo sin `--carpeta` |
