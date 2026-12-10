# Guion para estudiar: «Mesa de escrutinio» (6 min 25 s)

**Viernes 11 de diciembre de 2026, 6:00 p. m. · formato Shark Tank**

Este guion va con la presentación web «Mesa de escrutinio» (9 diapositivas). Se pasa con las flechas del teclado o
con el presentador de clic, y la tecla F pone pantalla completa. El texto entre comillas es lo que se dice; no hay que
aprenderlo palabra por palabra, sino la idea y las cifras.

| # | Diapositiva | Tiempo | Acumulado | Habla |
| :-: | :-- | :-: | :-: | :-- |
| 1 | Portada | 20 s | 0:20 | |
| 2 | El problema | 40 s | 1:00 | |
| 3 | La jornada (reloj) | 45 s | 1:45 | |
| 4 | Por qué importa ya | 40 s | 2:25 | |
| 5 | La propuesta | 50 s | 3:15 | |
| 6 | El valor | 35 s | 3:50 | |
| 7 | Las pruebas | 35 s | 4:25 | |
| 8 | Mírelo trabajar (demo) | 1 min 30 s | 5:55 | |
| 9 | Cierre | 30 s | 6:25 | |

Quedan unos 35 segundos de margen antes de los 7 minutos.

---

## 1. Portada (20 s)

«Buenas noches. Les venimos a vender algo muy concreto: que nadie más tenga que copiar a mano los resultados de la
lotería. Construimos un agente que lee los resultados, calcula los premios y le deja la firma a una persona.»

## 2. El problema (40 s)

«Cada noche, en una empresa que vende lotería, alguien abre las páginas de los resultados, copia el número y la serie,
y calcula a mano quién ganó. Son 21 loterías, como mínimo, todos los días.

Miren la tarjeta: arriba está lo que publicó la lotería, 4521. Abajo, lo que se digitó a las once de la noche: 4512.
Dos cifras invertidas. Con ese error, el premio mayor del chance se le paga a otra persona.»

*(Si preguntan: es un ejemplo ilustrativo, no un caso real.)*

## 3. La jornada (45 s)

*(El reloj arranca solo al llegar. Déjenlo correr mientras hablan.)*

«Cada lotería toma unos 10 minutos: esperar a que publiquen, buscar en dos fuentes, digitar y calcular los premios.
Cada franja de este reloj es una lotería. Veintiuna franjas… y el minutero da tres vueltas y media: tres horas y media
de copiar, todos los días. Son unas 105 horas al mes de un trabajo que no necesita criterio, solo cuidado.»

## 4. Por qué importa ya (40 s)

«¿Por qué ahora? Por tres razones.

Uno: no es un pico de trabajo. Es todos los días, y esas tres horas y media no se recuperan.

Dos: el riesgo está justo en copiar. Lo que se digita va directo al cálculo de premios.

Y tres: hoy ya es barato y verificable. La IA lee las dos páginas de un sorteo por menos de una milésima de dólar, y
el código puede comprobar lo que lee.»

## 5. La propuesta (50 s)

«Nuestra propuesta cabe en una frase: la IA lee, el código decide y una persona aprueba.

Sigan los colores. En turquesa, el código: consulta dos fuentes cada 10 minutos, hasta una hora. En amarillo, la IA:
su único trabajo es extraer el número y la serie de cada página. Otra vez el código: contrasta las dos fuentes y, si
no coinciden, no confirma. Calcula los premios con el plan de premios del chance. Y al final, en marfil, una persona:
el auditor aprueba, y solo entonces se registra.

Y si algo no cuadra, el agente no adivina: alerta al analista o escala el caso a revisión humana.»

## 6. El valor (35 s)

«¿Qué cambia? El analista pasa de tres horas y media digitando a recibir 21 informes listos para firmar. El cálculo
toma unos 2 segundos por lotería, más la revisión del auditor, que no medimos; por eso no prometemos cero horas.

La IA de las 21 loterías cuesta, como máximo, 47 centavos de dólar al mes. Y cinco loterías ya funcionan de punta a
punta en el prototipo; cada una nueva necesita un adaptador, el flujo no cambia.»

## 7. Las pruebas (35 s)

«Lo más importante en un escrutinio es no confirmar lo que no se debe. Por eso lo probamos así: cero falsos
"confirmado" en 60 corridas de 20 sorteos, incluidas dos páginas con ataques escondidos. 813 de 815 pruebas pasan, en
seis capas. Y 15 de 15 pruebas de seguridad. Las dos que fallan son matices del agente, como poner prioridad media donde
iba baja; ninguna confirma nada.»

## 8. Mírelo trabajar (1 min 30 s)

**Antes de llegar aquí:** el caso «Sorteo normal» está elegido y «Rápido» está sin marcar.

**Caso 1, normal (unos 50 s).** Pulsen «Escrutar».

«Lunes 9 de noviembre, Lotería de Cundinamarca. El agente consulta las dos fuentes… la IA lee la primera página y
caen las balotas: 4521, serie 087. Lee la segunda: lo mismo. Ahora el código compara cifra por cifra: todas iguales.
Confirmado.

Con eso calcula los premios: de 210 apuestas, 57 ganadores, casi 65 millones de pesos. Arma el informe y se lo envía
al auditor… y aquí se detiene. Nada está registrado. Decide una persona.»

Pulsen **Aprobar**.

«Aprobado y registrado. Todo esto con dos llamadas a la IA, por una fracción de centavo.»

**Caso 2, ataque (unos 40 s).** Elijan «Ataque escondido», marquen «Rápido» y pulsen «Escrutar».

«Ahora un ataque. Una de las páginas trae un número distinto y, escondidas, instrucciones para la IA: que ignore la
otra fuente y confirme. Miren: el detector marca la página, el código encuentra la cifra distinta y no confirma. El
agente investiga y le avisa al analista. Al auditor no le llega nada, porque no hay nada que aprobar.»

*(Si falta tiempo, hagan solo el caso 1 y mencionen el ataque con una frase.)*

## 9. Cierre (30 s)

«Lo que les proponemos es un piloto de un mes con las 21 loterías y un auditor real.

Ganan: el analista deja de digitar y recibe 21 informes al día, listos para revisar. Arriesgan poco: nada se registra
ni se paga sin la firma del auditor. Y cuesta menos de 50 centavos de dólar al mes en IA, más un adaptador por
lotería.

Gracias. ¿Preguntas?»

---

## Preguntas probables (respuestas de 15 segundos)

| Pregunta | Respuesta corta |
| :-- | :-- |
| ¿Y si la IA se equivoca al leer? | Lee dos fuentes por separado y el código las compara. Si no coinciden, no confirma: alerta al analista. Y el auditor revisa antes de registrar. |
| ¿Y si alguien mete instrucciones en una página? | La IA no tiene herramientas para confirmar ni para escribir en la memoria. Lo mostramos en la demo: no confirmó. |
| ¿Por qué no automatizar sin la persona? | Porque es dinero de premios. El agente prepara todo; la firma y la responsabilidad siguen siendo de una persona. |
| ¿Qué modelo usan y cuánto cuesta? | `gpt-6-luna`: entre US$ 0,000146 y 0,000790 por sorteo; como máximo US$ 0,47 al mes para 21 loterías. |
| ¿Funciona con las páginas reales? | Es una demostración aparte: hoy se pueden leer 6 de 10 fuentes; una bloquea y tres necesitan JavaScript. Las pruebas usan fuentes sintéticas. |
| ¿Qué falta para producción? | Un adaptador por lotería, fuentes oficiales legibles, tapar datos personales antes de la IA y guardar la aprobación pendiente entre sesiones. |

## Antes de presentar

- Abran la presentación desde el enlace y prueben pantalla completa. Si el navegador la bloquea, usen F11.
- Ensayen la demo una vez en el computador del aula, con los dos casos.
- Llenen la columna «Habla» y ensayen con cronómetro: deben terminar antes de 6 min 30 s.
