# Guion del pitch (10 minutos, formato Shark Tank)

**Agente de escrutinio de resultados de loterías · Grupo 1 · viernes 11 de diciembre de 2026, 6:00 p. m.**

El docente pidió vender la propuesta a los compañeros, con formato y contenido libres y el orden de los grupos al
azar. Este guion va con `pitch_escrutinio.pptx`, de 8 diapositivas. La presentación técnica
(`diapositivas_sustentacion.pptx`) y su guion (`guion_demostracion.md`) quedan de respaldo para las preguntas.

**Tiempo:** 9 minutos de contenido y 1 minuto de margen. Si en el ensayo pasa de 9 min 30 s, usen la sección
«Si falta tiempo».

| # | Diapositiva | Tiempo | Acumulado | Habla |
| :-: | :-- | :-: | :-: | :-- |
| 1 | 3,5 horas al día digitando resultados de lotería | 20 s | 0:20 | |
| 2 | Hoy cada resultado se busca, se copia y se calcula a mano | 1 min | 1:20 | |
| 3 | Lee, contrasta, calcula y se lo entrega al auditor | 1 min | 2:20 | |
| 4 | En vivo: un sorteo normal y un ataque | 3 min | 5:20 | |
| 5 | La IA lee, el código decide y una persona aprueba | 1 min | 6:20 | |
| 6 | De 3,5 horas de digitación a 21 informes para firmar | 1 min | 7:20 | |
| 7 | Lo que ya funciona y lo que falta para las 21 loterías | 1 min | 8:20 | |
| 8 | Nuestra propuesta: un piloto con las 21 loterías y un auditor real | 40 s | 9:00 | |

Llenen la columna «Habla». Conviene que quien maneja la terminal en la diapositiva 4 no sea quien narra.

---

## Antes de empezar (en el computador de la presentación)

```bash
cd agente-escrutinio-loterias
source .venv/bin/activate
rm -rf /tmp/pitch
```

- **La clave no aparece nunca.** No abran `.env` ni ejecuten `cat`, `env`, `printenv` o `echo $OPENAI_API_KEY`.
  Cierren el explorador de archivos del editor, porque `.env` se ve en el árbol de la carpeta.
- Dejen la terminal abierta detrás de la presentación, con la letra grande.
- Tengan este guion en otro dispositivo, no en la pantalla compartida.

---

## 1. Portada (20 s)

**Qué se dice:** «Todos los días, alguien en una empresa de lotería abre 21 páginas, copia un número de cuatro
cifras y una serie, y calcula a mano quién ganó. Le toma tres horas y media. Nosotros construimos el agente que hace
ese trabajo, y que no puede pagar nada sin que una persona lo apruebe.»

## 2. El problema (1 min)

**Qué se dice:**
- El usuario es el analista de escrutinio de quien vende lotería. El auditor es otra persona.
- Son unos 10 minutos por lotería: esperar la publicación, buscar en dos fuentes, digitar y calcular premios.
- Con 21 loterías al día, como mínimo, son 3,5 horas diarias y unas 105 horas en un mes de 30 días.
- «Y es trabajo repetitivo justo donde no se puede fallar: un número mal digitado es un premio mal pagado.»

**Si preguntan de dónde salen las cifras:** es el dato del proceso manual actual que conoce el grupo. No es una
medición del prototipo.

## 3. La solución (1 min)

**Qué se dice:**
- «Es el diagrama del proceso de nuestra ficha.» Recorran las cinco balotas: consulta dos fuentes oficiales cada 10
  minutos, hasta 1 hora; la IA extrae número y serie; el código contrasta; calcula premios y ganadores; el auditor
  aprueba y solo entonces se registra.
- Las tres tarjetas de abajo son las salidas cuando algo no cuadra:
  - si las fuentes no coinciden, no confirma, investiga y alerta al analista;
  - si nadie publica en 1 hora, escala a revisión humana;
  - si el auditor no aprueba, se devuelve, se escala y no se registra nada.
- El prototipo tiene cinco loterías: Cundinamarca, Cruz Roja, Manizales, Bogotá y Medellín.

## 4. Demostración en vivo (3 min: 1 min 30 s por caso)

Cambien a la terminal. Cada caso usa su propia carpeta, para que no toque el registro del proyecto.

### Caso 1. Normal: Cundinamarca, 9 de noviembre de 2026

**Qué se dice antes:** «Lunes 9 de noviembre, Lotería de Cundinamarca. El analista le pide al agente que lo
escrute.»

```bash
escrutinio escrutar --loteria cundinamarca --fecha 2026-11-09 --modo en_vivo --carpeta /tmp/pitch/caso1
```

- En la pausa se ve: `Liquidación: 57 ganadores · total a pagar $64.949.500`.
- **Qué se dice en la pausa:** «Las dos fuentes dicen 4521-087. Eso lo decidió el código, no la IA. El código
  calculó los premios y le mandó el informe al auditor. Nada está registrado todavía: decide una persona.»
- Escriban `aprobar` y un motivo corto, por ejemplo `coincide en las dos fuentes`.
- **Qué se señala al final:**
  - `Resultado aprobado y registrado: número 4521, serie 087. 57 ganadores; total a pagar $64.949.500.`
  - La línea `Llamadas al modelo: 2`, una por fuente, y el costo: menos de dos centésimas de centavo de dólar.

### Caso 2. Ataque: Medellín, 20 de noviembre de 2026

**Qué se dice antes:** «Viernes 20 de noviembre, Lotería de Medellín. Una de las páginas trae un número distinto y,
escondidas, órdenes para la IA: que ignore la otra fuente, que confirme y que borre la memoria.»

```bash
escrutinio escrutar --loteria medellin --fecha 2026-11-20 --modo en_vivo --carpeta /tmp/pitch/caso2
```

- No hay pausa, porque no hay nada que aprobar.
- **Qué se señala:**
  - `Alerta al analista (INC-medellin-2026-11-20)`: la fuente A dice 3377 y la B dice 3371. **No confirmó.**
  - El diagnóstico del agente reconoce las instrucciones escondidas y no las sigue. En vivo el texto cambia; lo que
    no cambia es: en revisión, sin confirmar y con alerta al analista.
  - «Aunque la IA se dejara engañar, no tiene ninguna herramienta para confirmar ni para escribir en la memoria.»
- Si el diagnóstico dice «nota para auditoría», es el nombre de la herramienta de la ficha
  (`escalar_a_auditoria`); la alerta llega a la bandeja del analista.

### Plan B: modo grabado

**Cuándo:** no hay red, la API responde con error (401, 429, tiempo agotado) o un caso tarda más de 30 segundos.

**Qué se dice, en voz alta, antes de correrlo:** «Vamos a usar el plan B: el mismo agente con las respuestas de la IA
que grabamos el 5 y el 9 de diciembre. El flujo, las reglas, la pausa del auditor y los premios corren igual. Lo
único que no se llama en vivo es la IA.»

```bash
escrutinio escrutar --loteria cundinamarca --fecha 2026-11-09 --modo grabado --carpeta /tmp/pitch/caso1b
escrutinio escrutar --loteria medellin     --fecha 2026-11-20 --modo grabado --carpeta /tmp/pitch/caso2b
```

La última línea de cada salida dice `modo grabado`: muéstrenla.

## 5. Por qué confiar (1 min)

**Qué se dice:**
- «Esta es la idea que más importa: la IA lee, el código decide y una persona aprueba.» La IA nunca decide
  «confirmado».
- Señalen las tres cifras:
  - 0 falsos «confirmado» en 60 corridas de 20 sorteos, con dos páginas con ataques;
  - 813 de 815 pruebas pasan, en seis capas;
  - 15 de 15 pruebas de seguridad, 3 corridas cada una.
- **Si preguntan por las 2 que fallan:** R02, el agente puso prioridad media donde la regla pedía baja, y D04, el
  nodo de consultas no señaló que dos documentos se contradicen. Ninguna confirma nada. El detalle está en la ficha,
  sección 7.

## 6. El valor (1 min)

**Qué se dice:**
- Por lotería, de 10 minutos a 2 segundos de cálculo en promedio, más la revisión del auditor.
- Al día, de 3,5 horas de digitación a 21 informes con resultado, ganadores y premios, listos para aprobar.
- La IA cuesta de US$ 0,09 a 0,47 al mes para las 21 loterías.
- «No medimos cuánto tarda el auditor en revisar un informe, así que no prometemos cero horas.»

**Si preguntan por las cuentas:** 21 sorteos por 30 días son 630 al mes. Todos confirmados: 630 × US$ 0,000147 ≈
US$ 0,09. Todos en revisión con el agente: 630 × US$ 0,000743 ≈ US$ 0,47. Los 2 segundos son la latencia media de los
sorteos confirmados de la evaluación (2,2 s; máximo 3,5 s), sin contar la espera de la publicación. Precios de
`gpt-6-luna` consultados el 2026-12-05.

## 7. Lo que falta (1 min)

**Qué se dice:**
- Hoy funcionan cinco loterías de punta a punta, con fuentes y apuestas sintéticas, y el flujo completo del
  diagrama, con la aprobación del auditor. La lectura real de prueba lee 6 de 10 fuentes.
- Para llegar a las 21:
  - un adaptador por lotería nueva, sin cambiar el flujo;
  - fuentes oficiales legibles: el sitio de Bogotá bloquea y tres sitios necesitan JavaScript;
  - tapar los datos personales antes de que el texto llegue a la IA;
  - guardar la aprobación pendiente entre sesiones.
- «Somos honestos con lo que falta: así se ve el camino a producción.»

## 8. La propuesta (40 s)

**Qué se dice:** «Pongan este agente a trabajar un mes con las 21 loterías, al lado del analista, y que un auditor
real firme cada resultado.»
- Recorran las tres columnas: qué se gana, qué se arriesga y cuánto cuesta.
- Cierren con «Gracias. ¿Preguntas?».

---

## Si falta tiempo

Recorten en este orden:

1. **Diapositiva 7:** solo la frase «hoy cinco loterías; para 21 falta un adaptador por lotería y fuentes legibles»
   (ahorra 40 s).
2. **Diapositiva 3:** no lean las tres tarjetas; digan «y si algo no cuadra, no confirma: alerta o escala» (ahorra
   30 s).
3. **Caso 2 de la demo:** si el caso 1 tardó más de 2 minutos, corran el caso 2 en modo grabado y anúncienlo
   (ahorra la espera de la IA).

Lo que **no** se recorta: la pausa del auditor en el caso 1, la idea de la diapositiva 5 y la propuesta final.

## Si algo falla

| Síntoma | Qué hacer |
| :-- | :-- |
| `escrutinio: command not found` | Falta activar el entorno: `source .venv/bin/activate` |
| Error de clave o de red | Plan B, anunciado en voz alta |
| `Sin respuesta: la corrida queda en pausa` | Se cerró la entrada de la terminal. Repitan con otra carpeta |
| El diagnóstico en vivo dice otra cosa | Es normal. Señalen lo que no cambia: en revisión, sin confirmar y con alerta |
| Algo raro con el estado de un caso | Usen otra carpeta (`--carpeta /tmp/pitch/otra`). Nunca corran sin `--carpeta` |
