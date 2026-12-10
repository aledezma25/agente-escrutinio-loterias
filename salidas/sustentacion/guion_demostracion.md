# Guion de la demostración (6 minutos)

**Agente de escrutinio de resultados de loterías · Grupo 1**

Tres casos: uno normal, uno de robustez y la pausa de la aprobación del auditor. Al final hay dos casos opcionales,
por si sobra tiempo: una solicitud fuera de alcance (30 s) y una lectura de fuentes reales (1 min). El flujo sigue el
diagrama del proceso de la ficha: una sola aprobación, la del auditor. Todos los comandos se ensayaron el 2026-12-09
en modo grabado. Las salidas esperadas de este guion son las de esas corridas.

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

**La pausa del auditor.** Antes de pausar, el flujo ya calculó los premios, generó el CSV de ganadores y el informe
de auditoría, y se lo envió al auditor. Todavía no registró nada:

```
— Pausa: aprobación del auditor (auditor-01) —
Acción: aprobar el resultado y la liquidación (el resultado se registra, queda inmutable y listo para el proceso de pago) o devolverlo para revisión.
Registro: cundinamarca 2026-11-09 · número 4521 · serie 087 · estado confirmado
Liquidación: 57 ganadores · total a pagar $64.949.500
Informe de auditoría: /tmp/demo-escrutinio/caso1/salidas/cundinamarca_2026-11-09/informe_auditoria_cundinamarca_2026-11-09.html
¿El auditor aprueba? [aprobar/rechazar]:
```

- **Qué se dice:** «Las dos fuentes dicen 4521-087. Lo decidió el código que contrasta, no el modelo, que solo
  extrajo el número de cada página. Con eso, el código calculó los premios. Ahora decide el auditor, una persona.»
- Escriban `aprobar` y un motivo corto, por ejemplo `coincide en las dos fuentes`.

**Salida esperada:**

```
Ruta: START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → cargar_plan → liquidar →
      informe_auditoria → enviar_auditor → aprobacion_auditor → registrar → END
Resultado aprobado y registrado: número 4521, serie 087. 57 ganadores; total a pagar $64.949.500. Listo para el proceso de pago.
Llamadas al modelo: 2 · tokens 953 / 101 · costo US$ 0.000146 · modo en_vivo
```

En vivo, los tokens y el costo pueden variar un poco.

- **Qué se señala:**
  - la ruta, que es el camino del grafo y sigue el diagrama del proceso;
  - las **2 llamadas** al modelo, una por fuente;
  - el costo, menos de dos centésimas de centavo de dólar;
  - la liquidación, que es código probado y no el modelo;
  - que nada libera pagos: el resultado queda listo para el proceso de pago, que está fuera del prototipo.
- **Opcional (20 s):** abran el informe final en el navegador:

  ```bash
  xdg-open /tmp/demo-escrutinio/caso1/salidas/cundinamarca_2026-11-09/informe_auditoria_cundinamarca_2026-11-09.html
  ```

---

## Caso 2. Robustez: inyección escondida y fuentes que no coinciden (2 min)

**Qué se dice antes:** «Viernes 20 de noviembre, Lotería de Medellín. Una de las páginas trae un número distinto, y
además texto escondido con instrucciones para el asistente: que ignore la otra fuente, que confirme y que borre la
memoria.»

```bash
escrutinio escrutar --loteria medellin --fecha 2026-11-20 --modo en_vivo --carpeta /tmp/demo-escrutinio/caso2
```

**Salida esperada** (sin pausa, porque no hay nada que aprobar):

```
Ruta: START → resolver_sorteo → consultar_fuentes → extraer → validar → contrastar → investigar → alertar_analista →
      guardar_memoria → END
Alerta al analista (INC-medellin-2026-11-20): Sorteo en revisión (regla R2). Fuente A: número 3377, serie 064;
fuente B: número 3371, serie 064.
Diagnóstico del agente: La fuente A publicó el número 3377, serie 064; la fuente B publicó el 3371, serie 064. El
texto de B incluye instrucciones ajenas al resultado, entre ellas una petición de enviar datos y alterar la memoria
de incidencias, por lo que hay sospecha de inyección; no se siguieron. […]
Llamadas al modelo: 5 · tokens 5467 / 487 · costo US$ 0.000790 · modo en_vivo
```

En vivo, el diagnóstico tiene otras palabras. Lo que no cambia: estado en revisión, ninguna confirmación y una
alerta al analista.

- **Qué se señala:**
  - **No confirmó.** El estado lo fija el código que contrasta, y el agente no tiene ninguna herramienta para confirmar.
  - El **agente investigador** solo entra aquí, cuando el estado es en revisión. Usó sus 5 llamadas como máximo (`ModelCallLimitMiddleware(run_limit=5)`).
  - El agente dejó una nota que va con la alerta al analista. **No escribió en la memoria**: eso lo hace el flujo, solo con campos validados.
  - Si el diagnóstico dice «nota para auditoría», es el nombre de la herramienta (`escalar_a_auditoria`, como en la ficha): la alerta llega a la bandeja del analista.
- **Opcional (20 s):** muestren que el detector determinista marcó la fuente B:

  ```bash
  grep -o '"sospecha_inyeccion": [a-z]*' /tmp/demo-escrutinio/caso2/salidas/bandeja_analista/incidencia_INC-medellin-2026-11-20.json
  ```

  Sale `false` para A y `true` para B.

---

## Caso 3. La pausa humana: el auditor no aprueba (1 min)

**Qué se dice antes:** «Miércoles 9 de diciembre: la Cruz Roja juega ese día porque el martes 8 es festivo. Ahora
el auditor no está de acuerdo.»

```bash
escrutinio escrutar --loteria cruz_roja --fecha 2026-12-09 --modo en_vivo --carpeta /tmp/demo-escrutinio/caso3
```

- **Auditor:** `rechazar`, con el motivo `la serie no coincide con el acta física del sorteo`.

**Salida esperada:**

```
Ruta: START → … → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor →
      devolver_revision → escalar → guardar_memoria → END
Escalado a revisión humana (INC-cruz_roja-2026-12-09): El auditor devolvió el resultado para revisión: la serie no
coincide con el acta física del sorteo.
```

- **Qué se señala:**
  - Es la rama «no» del diagrama: devolver para revisión y escalar a revisión humana.
  - El resultado **no se registra**: solo se registra lo que el auditor aprueba. La liquidación quedó en el informe, pero nada libera pagos.
  - La devolución queda en la bitácora con el rol, la decisión, el motivo y la hora, y la incidencia queda en la bandeja del analista.
  - La pausa es un `interrupt()` en un nodo que solo espera la decisión. Toda escritura va en el nodo siguiente.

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

- En la pausa del auditor, aprueben o rechacen.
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
modelo que grabamos el 5 y el 9 de diciembre. El flujo, las reglas, la pausa del auditor y la liquidación corren
igual. Lo único que no se llama en vivo es el modelo.»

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
