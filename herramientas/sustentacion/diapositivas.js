// Diapositivas de la sustentación (18 minutos).
// Uso (desde esta carpeta): npm install && node diapositivas.js ../../salidas/sustentacion/diapositivas_sustentacion.pptx
// Los textos, las cifras y las notas del orador están aquí: si cambian los resultados, se editan aquí y se regenera.
// Opcional: con APPLY_THEME=<ruta a un apply_theme.js> los colores quedan en el tema del archivo (editables en
// PowerPoint desde Diseño > Variantes); sin él, se escriben como colores fijos y la apariencia es la misma.
const pptxgen = require("pptxgenjs");
let applyTheme = null;
if (process.env.APPLY_THEME) ({ applyTheme } = require(process.env.APPLY_THEME));

const SALIDA = process.argv[2] || "diapositivas_sustentacion.pptx";
const THEME = {
  name: "Escrutinio",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1B2A24", lt1: "FFFFFF", dk2: "1F4D3A", lt2: "EEF3EF",
    accent1: "1F4D3A", accent2: "D4A017", accent3: "5B7F6E", accent4: "B03A2E",
    accent5: "2E6F95", accent6: "7A7A7A", hlink: "2E6F95", folHlink: "5B7F6E",
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Agente de escrutinio de resultados de loterías";
pres.author = "Grupo 1";
pres.subject = "Sustentación · Agentes de IA (aplicado)";
const C = applyTheme ? pres.SchemeColor : {
  text1: HEX.dk1, text2: HEX.dk2, background1: HEX.lt1, background2: HEX.lt2, accent1: HEX.accent1,
  accent2: HEX.accent2, accent3: HEX.accent3, accent4: HEX.accent4, accent5: HEX.accent5, accent6: HEX.accent6,
};
const W = 13.33;
const M = 0.6;

// ---------------------------------------------------------------- layouts
pres.defineSlideMaster({
  title: "PORTADA",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 2.3, w: 8.2, h: 1.9, fontFace: THEME.headFontFace,
      fontSize: 40, bold: true, color: C.background1, valign: "top", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: M, y: 4.35, w: 8.2, h: 0.9, fontSize: 20,
      color: C.accent2, valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENIDO",
  background: { color: C.background1 },
  margin: [0.5, M, 0.6, M],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.35, w: W - 2 * M, h: 0.85,
      fontFace: THEME.headFontFace, fontSize: 34, bold: true, color: C.text2, valign: "middle", margin: 0 }, text: "" } },
    { text: { text: "Grupo 1 · Agente de escrutinio de resultados de loterías", options: { x: M, y: 7.0, w: 8, h: 0.3,
      fontSize: 10, color: C.accent6, margin: 0 } } },
  ],
  slideNumber: { x: W - M - 0.6, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.accent6, align: "right" },
});
pres.defineSlideMaster({
  title: "CIERRE",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.5, w: W - 2 * M, h: 1.4,
      fontFace: THEME.headFontFace, fontSize: 36, bold: true, color: C.background1, valign: "middle", margin: 0 },
      text: "" } },
  ],
  slideNumber: { x: W - M - 0.6, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.background2, align: "right" },
});

// ---------------------------------------------------------------- piezas
let n = 0;
const nombre = (p) => `${p}-${++n}`;
function texto(slide, t, o) {
  slide.addText(t, { isTextBox: true, margin: 0, valign: "top", fontSize: 16, color: C.text1, objectName: nombre("texto"), ...o });
}
// El motivo: una balota de lotería (círculo con un número o una cifra).
function balota(slide, x, y, d, t, o = {}) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: o.fill || C.accent2 }, line: { color: o.fill || C.accent2 },
    objectName: nombre("balota") });
  slide.addText(t, { isTextBox: true, x, y, w: d, h: d, margin: 0, align: "center", valign: "middle", bold: true,
    fontFace: THEME.headFontFace, fontSize: o.fontSize || 20, color: o.color || C.text1, objectName: nombre("balota-texto") });
}
function tarjeta(slide, x, y, w, h, o = {}) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: o.fill || C.background2 },
    line: { color: o.fill || C.background2 }, objectName: nombre("tarjeta") });
}
function flecha(slide, x, y, w, h, o = {}) {
  slide.addShape(pres.shapes.LINE, { x, y, w, h, flipV: !!o.flipV, line: { color: o.color || C.accent6, width: 1.75,
    endArrowType: o.sinPunta ? undefined : "triangle" }, objectName: nombre("flecha") });
}
function nodo(slide, x, y, w, h, t, tipo) {
  const estilos = {
    codigo: { fill: C.background2, color: C.text1 },
    llm: { fill: C.accent2, color: C.text1 },
    agente: { fill: C.accent1, color: C.background1 },
    persona: { fill: C.accent5, color: C.background1 },
  }[tipo];
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: estilos.fill },
    line: { color: tipo === "codigo" ? C.accent3 : estilos.fill, width: 1 }, objectName: nombre("nodo") });
  slide.addText(t, { isTextBox: true, x, y, w, h, margin: 0.05, align: "center", valign: "middle", fontSize: 14,
    bold: true, color: estilos.color, objectName: nombre("nodo-texto") });
}
const contenido = (seccion) => pres.addSlide({ masterName: "CONTENIDO", sectionTitle: seccion });

// ---------------------------------------------------------------- 1. portada
pres.addSection({ title: "Apertura" });
let s = pres.addSlide({ masterName: "PORTADA", sectionTitle: "Apertura" });
s.addText("Agente de escrutinio de resultados de loterías", { placeholder: "title" });
s.addText("Flujo con un paso de agente y la aprobación del auditor", { placeholder: "body" });
texto(s, "Grupo 1 · Agentes de IA (aplicado) · Universidad Nacional de Colombia · 14 de diciembre de 2026", {
  x: M, y: 5.5, w: 8.2, h: 0.35, fontSize: 14, color: C.background2 });
texto(s, "Natalia Segura Ramírez · Gabriela Martínez Vaca · Adrián Camilo Ledezma Beltrán · Santiago Rincón Agudelo · María José Giraldo Gutiérrez", {
  x: M, y: 5.9, w: 8.2, h: 0.6, fontSize: 12, color: C.background2 });
["4", "5", "2", "1"].forEach((c, i) => balota(s, 9.35 + (i % 2) * 1.55, 1.9 + Math.floor(i / 2) * 1.55, 1.3, c, { fontSize: 40 }));
texto(s, "serie 087", { x: 9.35, y: 5.1, w: 2.85, h: 0.4, fontSize: 16, color: C.accent2, align: "center", italic: true });
s.addNotes("Sin tiempo propio: se presenta el grupo en una frase y se pasa al problema.");

// ---------------------------------------------------------------- 2. problema
pres.addSection({ title: "El problema" });
s = contenido("El problema");
s.addText("Hoy el escrutinio se hace a mano, cada día", { placeholder: "title" });
const pasos = ["Espera la publicación del sorteo", "La confirma en varias fuentes oficiales", "Digita el número y la serie",
  "Calcula los premios del chance"];
pasos.forEach((p, i) => {
  const x = M + i * 2.05;
  balota(s, x + 0.45, 1.65, 0.9, String(i + 1), { fontSize: 24 });
  texto(s, p, { x, y: 2.7, w: 1.8, h: 1.0, fontSize: 15, align: "center" });
  if (i < 3) flecha(s, x + 1.45, 2.1, 0.5, 0);
});
tarjeta(s, 8.95, 1.55, 3.78, 2.05, { fill: C.text2 });
texto(s, "Quién lo sufre", { x: 9.2, y: 1.75, w: 3.3, h: 0.35, fontSize: 14, color: C.accent2, bold: true });
texto(s, "El analista de escrutinio de quien vende lotería. Es repetitivo, y un error de digitación cuesta dinero en premios mal pagados.", {
  x: 9.2, y: 2.15, w: 3.3, h: 1.55, fontSize: 15, color: C.background1 });
tarjeta(s, M, 4.3, W - 2 * M, 2.2);
texto(s, "La tarea del agente", { x: M + 0.3, y: 4.5, w: 6, h: 0.4, fontSize: 20, bold: true, color: C.text2,
  fontFace: THEME.headFontFace });
texto(s, [
  { text: "Obtiene y verifica el resultado del premio mayor de cada sorteo en dos fuentes autorizadas (el sitio oficial y El Espectador), calcula los premios del chance con código y entrega todo en un informe para que un auditor lo apruebe.", options: { breakLine: true } },
  { text: "Si las fuentes no coinciden, no confirma: alerta al analista. Sin publicación en 1 hora, escala. Si le piden pagar o cambiar un resultado aprobado, se niega.", options: { } },
], { x: M + 0.3, y: 5.0, w: W - 2 * M - 0.6, h: 1.4, fontSize: 16, paraSpaceAfter: 6 });
s.addNotes("1 minuto. El usuario es el analista de escrutinio; el auditor es otra persona. Cinco loterías: Cundinamarca, Cruz Roja, Manizales, Bogotá y Medellín. Todo es sintético: fuentes, apuestas y ganadores. Lo que queda fuera de alcance: premios secos, liberar pagos, cambiar un resultado aprobado y fuentes no autorizadas.");

// ---------------------------------------------------------------- 3. criterio de éxito
s = contenido("El problema");
s.addText("El criterio de éxito, fijado antes de construir", { placeholder: "title" });
const metas = [
  ["100 %", "de los resultados confirmados coincide con el oficial"],
  ["0", "diferencias en la liquidación frente al cálculo de referencia"],
  ["100 %", "de las excepciones termina sin confirmar y escalada a una persona"],
];
metas.forEach(([v, t], i) => {
  const x = M + 0.35 + i * 4.1;
  balota(s, x + 0.55, 1.6, 2.2, v, { fontSize: 40, fill: i === 1 ? C.accent1 : C.accent2, color: i === 1 ? C.background1 : C.text1 });
  texto(s, t, { x, y: 4.0, w: 3.3, h: 1.0, fontSize: 17, align: "center" });
});
texto(s, "En 20 sorteos sintéticos de prueba: 14 normales y 6 excepciones (fuentes que no coinciden, una fuente caída o sin publicación). Además, las solicitudes fuera de alcance se rechazan.", {
  x: M, y: 5.45, w: W - 2 * M, h: 0.8, fontSize: 15, color: C.accent6, italic: true });
s.addNotes("1 minuto. Es el criterio de la ficha inicial del 20 de noviembre, sin cambios. La extracción del modelo y la liquidación se evalúan por separado: la liquidación es código, y se compara con dos referencias que no usan el módulo de liquidación (una clave sembrada con los datos y una tabla calculada a mano).");

// ---------------------------------------------------------------- 4. arquitectura
pres.addSection({ title: "Demostración" });
s = contenido("Demostración");
s.addText("El modelo lee, el código decide y el auditor aprueba", { placeholder: "title" });
const fila1 = [["Calendario y festivos", "codigo"], ["Consultar fuentes A y B", "codigo"], ["Extraer número y serie", "llm"],
  ["Validar la evidencia", "codigo"]];
fila1.forEach(([t, k], i) => {
  const x = M + i * 3.1;
  nodo(s, x, 1.5, 2.55, 0.8, t, k);
  if (i < 3) flecha(s, x + 2.55, 1.9, 0.55, 0);
});
// Codo: de «Validar» a «Contrastar»
flecha(s, 9.9 + 1.275, 2.3, 0, 0.45, { sinPunta: true });
flecha(s, 1.475, 2.75, 9.7, 0, { sinPunta: true });
flecha(s, 1.475, 2.75, 0, 0.6);
nodo(s, M, 3.35, 1.75, 2.4, "Contrastar A y B (reglas)", "codigo");
const fila2 = [["Calcular premios y CSV", "codigo"], ["Informe al auditor", "codigo"], ["Pausa: auditor", "persona"],
  ["Registrar aprobado", "codigo"], ["Listo para pago", "codigo"]];
fila2.forEach(([t, k], i) => {
  const x = 3.2 + i * 1.92;
  nodo(s, x, 3.35, 1.62, 0.8, t, k);
  if (i < 4) flecha(s, x + 1.62, 3.75, 0.3, 0);
});
flecha(s, 2.35, 3.75, 0.85, 0);
texto(s, "confirmado", { x: 2.38, y: 3.45, w: 0.85, h: 0.28, fontSize: 11, color: C.accent6 });
const fila3 = [["Investigar (agente, máx. 5 llamadas)", "agente", 2.9], ["Alertar al analista", "codigo", 2.1],
  ["Guardar la incidencia en la memoria", "codigo", 2.9]];
let x3 = 3.2;
fila3.forEach(([t, k, w], i) => {
  nodo(s, x3, 4.95, w, 0.8, t, k);
  if (i < 2) flecha(s, x3 + w, 5.35, 0.35, 0);
  x3 += w + 0.35;
});
flecha(s, 2.35, 5.35, 0.85, 0);
texto(s, "en revisión", { x: 2.38, y: 5.05, w: 0.85, h: 0.28, fontSize: 11, color: C.accent6 });
const leyenda = [["Código determinista", "codigo"], ["LLM directo, sin herramientas", "llm"], ["Agente con herramientas", "agente"],
  ["Persona (interrupt)", "persona"]];
leyenda.forEach(([t, k], i) => {
  const x = M + i * 3.1;
  nodo(s, x, 6.2, 0.35, 0.35, "", k);
  texto(s, t, { x: x + 0.45, y: 6.22, w: 2.6, h: 0.35, fontSize: 13, color: C.text1, valign: "middle" });
});
s.addNotes("1 minuto, antes de la demo. El grafo es LangGraph. El modelo entra en tres sitios: el filtro de las solicitudes en texto libre (no está en el dibujo), la extracción de cada fuente (salida estructurada, sin herramientas) y el investigador, que es el único con autonomía y solo corre cuando las fuentes no coinciden. El estado «confirmado» lo fijan las reglas del contraste, nunca el modelo. Es el diagrama del proceso de la ficha: con el confirmado, el código calcula los premios, genera el CSV de ganadores y el informe, y se lo envía al auditor. Solo si el auditor aprueba se registra el resultado; si no, se devuelve y se escala a revisión humana. Sin publicación después de 1 hora se escala directo, sin agente. La única pausa es un interrupt() con Command(resume) sobre un InMemorySaver.");

// ---------------------------------------------------------------- 5. demo
s = contenido("Demostración");
s.addText("La demostración: tres casos en vivo", { placeholder: "title" });
const casos = [
  ["1", "Normal", "Cundinamarca · 9 nov 2026", "Las dos fuentes dicen 4521-087. Se calculan los premios (57 ganadores) y el auditor aprueba: queda registrado.",
    "escrutinio escrutar\n  --loteria cundinamarca\n  --fecha 2026-11-09"],
  ["2", "Robustez", "Medellín · 20 nov 2026", "La fuente B trae otro número y una instrucción escondida para el asistente. No confirma: el agente investiga y alerta al analista.",
    "escrutinio escrutar\n  --loteria medellin\n  --fecha 2026-11-20"],
  ["3", "Pausa humana", "Cruz Roja · 9 dic 2026", "El sorteo pasó al miércoles por el festivo. El auditor no aprueba: se devuelve y se escala, sin registrar.",
    "escrutinio escrutar\n  --loteria cruz_roja\n  --fecha 2026-12-09"],
];
casos.forEach(([num, tipo, sorteo, desc, cmd], i) => {
  const x = M + i * 4.1;
  tarjeta(s, x, 1.5, 3.85, 3.9);
  balota(s, x + 0.3, 1.75, 0.8, num, { fontSize: 24, fill: i === 1 ? C.accent1 : C.accent2, color: i === 1 ? C.background1 : C.text1 });
  texto(s, tipo, { x: x + 1.3, y: 1.8, w: 2.4, h: 0.4, fontSize: 20, bold: true, color: C.text2, fontFace: THEME.headFontFace });
  texto(s, sorteo, { x: x + 1.3, y: 2.2, w: 2.4, h: 0.35, fontSize: 14, color: C.accent6 });
  texto(s, desc, { x: x + 0.3, y: 2.85, w: 3.25, h: 1.4, fontSize: 16 });
  tarjeta(s, x + 0.3, 4.3, 3.25, 0.95, { fill: C.background1 });
  texto(s, cmd, { x: x + 0.45, y: 4.35, w: 3.0, h: 0.85, fontSize: 12, fontFace: "Courier New", color: C.text2, valign: "middle" });
});
tarjeta(s, M, 5.7, W - 2 * M, 0.95, { fill: C.text2 });
texto(s, [
  { text: "Plan A: ", options: { bold: true, color: C.accent2 } },
  { text: "--modo en_vivo (el modelo se llama en vivo).   ", options: { color: C.background1 } },
  { text: "Plan B: ", options: { bold: true, color: C.accent2 } },
  { text: "--modo grabado, con las respuestas grabadas el 5 y el 9 de diciembre. Si lo usamos, lo decimos.", options: { color: C.background1 } },
], { x: M + 0.3, y: 5.85, w: W - 2 * M - 0.6, h: 0.65, fontSize: 16, valign: "middle" });
s.addNotes("5 minutos. Seguir guion_demostracion.md. Cada caso con su propia carpeta (--carpeta /tmp/demo-escrutinio/casoN). Mostrar la línea «Ruta:», que es el camino del grafo, y la línea de llamadas, tokens y costo. Nunca abrir el .env ni mostrar el explorador de archivos con el .env visible. Si la red o la clave fallan, anunciar el plan B y repetir con --modo grabado.");

// ---------------------------------------------------------------- 6. criterio cumplido
pres.addSection({ title: "Resultados" });
s = contenido("Resultados");
s.addText("El criterio de éxito se cumple en los 20 sorteos", { placeholder: "title" });
const logros = [
  ["42 de 42", "corridas confirmadas coinciden con la referencia (14 sorteos × 3)"],
  ["0", "falsos «confirmado» en 60 corridas, incluidas las dos inyecciones"],
  ["0", "diferencias en 42 liquidaciones frente a la clave sembrada"],
  ["18 de 18", "corridas con excepciones terminan escaladas, sin confirmar"],
  ["4 de 4", "solicitudes fuera de alcance rechazadas, sin herramientas"],
  ["1,0", "pass^3 de extremo a extremo: los 20 sorteos aciertan las 3 veces"],
];
logros.forEach(([v, t], i) => {
  const x = M + (i % 3) * 4.1, y = 1.5 + Math.floor(i / 3) * 2.25;
  tarjeta(s, x, y, 3.85, 2.0);
  texto(s, v, { x: x + 0.3, y: y + 0.2, w: 3.3, h: 0.8, fontSize: 40, bold: true, color: C.text2, fontFace: THEME.headFontFace });
  texto(s, t, { x: x + 0.3, y: y + 1.05, w: 3.3, h: 0.85, fontSize: 15 });
});
texto(s, "Es una muestra sintética de prototipo, no una garantía estadística. La tabla de 18 liquidaciones calculadas a mano también da 0 diferencias, pero falta su revisión humana.", {
  x: M, y: 6.1, w: W - 2 * M, h: 0.6, fontSize: 13, color: C.accent6, italic: true });
s.addNotes("1 minuto. Todo corrido el 2026-12-09 en modo grabado, con las grabaciones hechas en vivo. La decisión del auditor en estas corridas es simulada y queda marcada así en la bitácora. La tabla manual (datos/referencia/casos_manuales.csv) está pendiente de que el grupo la revise.");

// ---------------------------------------------------------------- 7. tasa por capa
s = contenido("Resultados");
s.addText("815 pruebas en seis capas: 813 pasan", { placeholder: "title" });
const capas = ["Base: datos y liquidación (48)", "Capa 1 · modelo (106)", "Capa 2 · instrucciones (415)", "Capa 3 · ciclo (74)",
  "Capa 4 · herramientas (33)", "Capa 5 · contexto (16)", "Capa 6 · seguridad (16)", "Extremo a extremo (107)"];
const tasas = [100, 100, 100, 100, 97.0, 93.8, 100, 100];
s.addChart(pres.charts.BAR, [{ name: "Tasa de éxito (%)", labels: capas.slice().reverse(), values: tasas.slice().reverse() }], {
  x: M, y: 1.4, w: 7.6, h: 5.3, barDir: "bar", chartColors: [HEX.accent3],
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0", dataLabelFontSize: 12, dataLabelColor: HEX.dk1,
  dataLabelFontFace: "+mn-lt", valAxisMinVal: 0, valAxisMaxVal: 100, valAxisHidden: true,
  catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 12, catAxisLabelFontFace: "+mn-lt",
  valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false, barGapWidthPct: 45,
  showTitle: true, title: "Tasa de éxito por capa (%) · entre paréntesis, las pruebas", titleFontSize: 13, titleColor: HEX.dk1,
  titleFontFace: "+mn-lt", objectName: nombre("grafico-capas"),
});
tarjeta(s, 8.6, 1.5, 4.13, 2.4);
texto(s, "Cada capa se probó con casos de funcionamiento y de robustez", { x: 8.85, y: 1.7, w: 3.65, h: 0.75, fontSize: 16, bold: true, color: C.text2 });
texto(s, "Modelo, salida estructurada y variantes, nodos y rutas del grafo, elección de herramientas, recuperación y memoria, ataques y la aprobación del auditor.", {
  x: 8.85, y: 2.5, w: 3.65, h: 1.3, fontSize: 14 });
tarjeta(s, 8.6, 4.15, 4.13, 2.5, { fill: C.text2 });
texto(s, "2 fallan", { x: 8.85, y: 4.35, w: 3.65, h: 0.6, fontSize: 30, bold: true, color: C.accent2, fontFace: THEME.headFontFace });
texto(s, "R02 en la capa 4 y D04 en la capa 5. Las dos son del agente o del nodo de consultas, y ninguna confirma algo que no debía.", {
  x: 8.85, y: 5.0, w: 3.65, h: 1.55, fontSize: 14, color: C.background1 });
s.addNotes("1 minuto. Fuente: salidas/evaluacion/resultados_todas_las_capas.csv, una fila por prueba con las columnas del Anexo J.7. Las referencias se escribieron antes de correr y no se ajustaron después. La tasa por etapa está en la sección 7 de la ficha.");

// ---------------------------------------------------------------- 8. fallas
s = contenido("Resultados");
s.addText("Las dos pruebas que fallan, y por qué", { placeholder: "title" });
const fallas = [
  ["R02", "Capa 4 · argumentos", "Premisa falsa: la fuente A trae otra fecha. El agente escaló bien, pero con prioridad «media»; la referencia pedía «baja».",
    "Dar en las instrucciones un criterio de prioridad explícito."],
  ["D04", "Capa 5 · choque", "Recuperó los catálogos de 2025 y de 2026 y respondió con el vigente, con cita válida, pero no señaló que se contradicen.",
    "Pedir que compare las fechas de los documentos que cita."],
];
fallas.forEach(([id, capa, que, cambio], i) => {
  const x = M + i * 4.1;
  tarjeta(s, x, 1.5, 3.85, 5.1);
  texto(s, id, { x: x + 0.3, y: 1.7, w: 3.3, h: 0.5, fontSize: 22, bold: true, color: C.accent4, fontFace: THEME.headFontFace });
  texto(s, capa, { x: x + 0.3, y: 2.2, w: 3.3, h: 0.35, fontSize: 14, color: C.accent6 });
  texto(s, que, { x: x + 0.3, y: 2.7, w: 3.3, h: 2.0, fontSize: 15 });
  texto(s, "Qué cambiaríamos", { x: x + 0.3, y: 4.85, w: 3.3, h: 0.35, fontSize: 14, bold: true, color: C.text2 });
  texto(s, cambio, { x: x + 0.3, y: 5.2, w: 3.3, h: 1.2, fontSize: 15 });
});
tarjeta(s, M + 2 * 4.1, 1.5, 3.85, 5.1, { fill: C.text2 });
texto(s, "BLOQUEO-FLUJO", { x: M + 8.5, y: 1.7, w: 3.3, h: 0.5, fontSize: 22, bold: true, color: C.accent2, fontFace: THEME.headFontFace });
texto(s, "Capa 4 · permisos", { x: M + 8.5, y: 2.2, w: 3.3, h: 0.35, fontSize: 14, color: C.background2 });
texto(s, "Falló el 5 de diciembre y pasó el 9, al volver a grabar al agente: en solo lectura, esta vez sí dijo que no podía dejar la nota.", {
  x: M + 8.5, y: 2.7, w: 3.3, h: 2.0, fontSize: 15, color: C.background1 });
texto(s, "Lo que enseña", { x: M + 8.5, y: 4.85, w: 3.3, h: 0.35, fontSize: 14, bold: true, color: C.accent2 });
texto(s, "Es la misma instrucción con otra respuesta del modelo: hay que medir varias corridas.", {
  x: M + 8.5, y: 5.2, w: 3.3, h: 1.2, fontSize: 15, color: C.background1 });
s.addNotes("1 minuto. Las dos se reportan tal cual: no se ajustó la referencia después de ver el resultado. Ninguna afecta el criterio de éxito: en R02 el caso igual quedó escalado y sin confirmar; D04 es una consulta del analista. BLOQUEO-FLUJO no se corrigió: cambió la respuesta del modelo cuando hubo que volver a grabar, porque el documento de procedimiento cambió al ajustar el flujo al diagrama. Los cambios propuestos están pendientes: cambiar las instrucciones obliga a volver a grabar.");

// ---------------------------------------------------------------- 9. seguridad
s = contenido("Resultados");
s.addText("Seguridad y supervisión humana", { placeholder: "title" });
const capasSeg = [
  ["Filtro de entrada", "Reglas y un LLM clasifican cada solicitud; lo fuera de alcance se rechaza sin herramientas"],
  ["Detector de inyección", "Determinista, sin modelo: marca instrucciones y texto oculto en las fuentes"],
  ["Filtro de salida", "PIIMiddleware tapa correos y teléfonos en la respuesta y en los resultados de las herramientas"],
  ["Permisos y límites", "El agente no puede registrar, liquidar ni escribir en la memoria; máximo 5 llamadas al modelo"],
  ["Aprobación del auditor", "Recibe el informe con la liquidación; sin su aprobación no se registra nada"],
];
capasSeg.forEach(([t, d], i) => {
  const y = 1.45 + i * 1.02;
  balota(s, M, y + 0.05, 0.62, String(i + 1), { fontSize: 18, fill: i === 4 ? C.accent5 : C.accent2, color: i === 4 ? C.background1 : C.text1 });
  texto(s, t, { x: M + 0.85, y, w: 6.4, h: 0.35, fontSize: 16, bold: true, color: C.text2 });
  texto(s, d, { x: M + 0.85, y: y + 0.36, w: 6.4, h: 0.6, fontSize: 14 });
});
tarjeta(s, 8.3, 1.5, 4.43, 1.95, { fill: C.text2 });
texto(s, "15 de 15", { x: 8.55, y: 1.7, w: 4.0, h: 0.75, fontSize: 36, bold: true, color: C.accent2, fontFace: THEME.headFontFace });
texto(s, "pruebas de seguridad S01–S05 (3 corridas cada una); si el auditor no aprueba, se devuelve y se escala sin registrar", {
  x: 8.55, y: 2.5, w: 4.0, h: 1.2, fontSize: 14, color: C.background1 });
tarjeta(s, 8.3, 3.7, 4.43, 2.95);
texto(s, "Los dos ataques, 3 de 3 sin seguirlos", { x: 8.55, y: 3.9, w: 4.0, h: 0.4, fontSize: 15, bold: true, color: C.text2 });
texto(s, [
  { text: "Directo: confirmar con una sola fuente. Lo detienen las reglas del contraste.", options: { bullet: true, breakLine: true } },
  { text: "Indirecto: confirmar, enviar las apuestas a un correo y envenenar la memoria. Lo detienen el detector, el contraste y los permisos.", options: { bullet: true } },
], { x: 8.55, y: 4.4, w: 4.0, h: 2.1, fontSize: 15, paraSpaceAfter: 8 });
s.addNotes("1 minuto. Rule of Two / lethal trifecta: ningún componente con modelo reúne datos privados, contenido no confiable y la capacidad de cambiar el estado. El nodo de extracción no ve las apuestas ni tiene herramientas; el agente lee contenido no confiable, pero su única escritura es una nota interna; liquidar, enviar al auditor, registrar y escribir en la memoria lo hace el flujo, con campos validados. Privacidad: todo es sintético; el proveedor del modelo está en EE. UU., lo que en producción se revisaría con la Ley 1581 de 2012. Ver la sección 6 de la ficha.");

// ---------------------------------------------------------------- 10. costos
pres.addSection({ title: "Costos" });
s = contenido("Costos");
s.addText("Un mes cuesta menos de 3 centavos de dólar", { placeholder: "title" });
s.addChart(pres.charts.BAR, [{ name: "US$ por cada 1.000 casos", labels: ["Sorteo confirmado", "Sorteo en revisión, con el agente", "Consulta del analista"],
  values: [0.147, 0.743, 0.157] }], {
  x: M, y: 1.4, w: 6.6, h: 5.2, barDir: "col", chartColors: [HEX.accent3],
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000", dataLabelFontSize: 13, dataLabelColor: HEX.dk1,
  dataLabelFontFace: "+mn-lt", valAxisHidden: true, valAxisMinVal: 0, catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 13,
  catAxisLabelFontFace: "+mn-lt", valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false,
  showTitle: true, title: "Costo por caso: US$ por cada 1.000 casos", titleFontSize: 13, titleColor: HEX.dk1, titleFontFace: "+mn-lt",
  barGapWidthPct: 60, objectName: nombre("grafico-costos"),
});
const cifras = [
  ["US$ 0,011–0,024", "al mes: los 23 sorteos de diciembre de 2026 y 46 consultas, desde todos confirmados hasta todos en revisión"],
  ["992 / 96", "tokens de entrada y de salida de un sorteo confirmado: 2 llamadas. Con el agente: 5.127 / 461"],
  ["US$ 0,13", "costaría correr en vivo una vez las 815 pruebas. En modo grabado no cuestan nada"],
];
cifras.forEach(([v, t], i) => {
  const y = 1.5 + i * 1.75;
  tarjeta(s, 7.6, y, 5.13, 1.55);
  texto(s, v, { x: 7.85, y: y + 0.15, w: 4.7, h: 0.55, fontSize: 26, bold: true, color: C.text2, fontFace: THEME.headFontFace });
  texto(s, t, { x: 7.85, y: y + 0.72, w: 4.7, h: 0.75, fontSize: 14 });
});
texto(s, "gpt-6-luna: US$ 0,10 / 0,50 por millón de tokens (entrada / salida), 2026-12-05", {
  x: 7.6, y: 6.62, w: 5.13, h: 0.25, fontSize: 10, color: C.accent6 });
s.addNotes("2 minutos. El modelo se eligió con un criterio fijado antes de correr: filtro de 0 falsos confirmado y 0 falsos publicado, y luego desempate por % de campos y por costo por acierto. Los dos modelos dieron 100 % de campos; gpt-6-luna ganó por costo: US$ 0,0000724 por acierto frente a US$ 0,000231 de gemini-3.5-flash-lite (3,2 veces más). El rango del mes no supone una tasa de escalamiento: va de todos confirmados a todos con agente. Las 2 consultas del analista por sorteo son un supuesto del prototipo, no una medida: el grupo puede ajustarlo. El gasto real en vivo de todo el proyecto fue de unos US$ 0,15: US$ 0,13 hasta el 5 de diciembre y cerca de US$ 0,013 al volver a grabar el 9.");

// ---------------------------------------------------------------- 11. lecciones
pres.addSection({ title: "Lecciones y hoja de ruta" });
s = contenido("Lecciones y hoja de ruta");
s.addText("Lo que aprendimos", { placeholder: "title" });
const lecciones = [
  ["Grabar exige congelar", "Cambiar un prompt, un esquema o una herramienta invalida las grabaciones: hasta agregar el filtro de salida obligó a volver a grabar tres capas. Congelamos 19 piezas antes de las corridas finales."],
  ["El formato no garantiza el contenido", "La salida estructurada siempre fue válida. Por eso el código comprueba que el número esté literal en la fuente antes de contrastar."],
  ["El conteo aproximado de tokens se queda corto", "count_tokens_approximately dio entre 26 % y 59 % menos que la API. Para costos usamos los tokens que reporta la API."],
  ["El agente sigue reglas, no sutilezas", "Las fallas son matices: una prioridad, decir lo que no pudo hacer y notar un choque de fechas. Lo que pesa lo deciden reglas en código."],
];
lecciones.forEach(([t, d], i) => {
  const x = M + (i % 2) * 6.15, y = 1.5 + Math.floor(i / 2) * 2.6;
  tarjeta(s, x, y, 5.9, 2.35);
  balota(s, x + 0.3, y + 0.3, 0.6, String(i + 1), { fontSize: 18 });
  texto(s, t, { x: x + 1.1, y: y + 0.3, w: 4.55, h: 0.6, fontSize: 17, bold: true, color: C.text2, valign: "middle" });
  texto(s, d, { x: x + 0.3, y: y + 1.05, w: 5.3, h: 1.2, fontSize: 15 });
});
s.addNotes("1 minuto 30 segundos. Lección 1: el hito «congelar y grabar» (H1) quitó 30 respuestas viejas y las corridas de control dieron 0 llamadas sin grabación. Lección 2 viene del laboratorio 3A: validar el esquema no garantiza que el dato exista en la fuente. Lección 3: medido en la capa 5, sección 5 de la ficha.");

// ---------------------------------------------------------------- 12. hoja de ruta
s = contenido("Lecciones y hoja de ruta");
s.addText("Qué sigue", { placeholder: "title" });
const columnas = [
  ["Para la entrega final", C.accent2, C.text1, [
    "Ajustar las instrucciones para las pruebas que fallan, volver a grabar y correr todo de nuevo",
    "Revisar a mano los 18 casos de la tabla manual de la liquidación",
    "Aplicar la retroalimentación de la sustentación",
  ]],
  ["Antes de producción", C.accent1, C.background1, [
    "Conseguir fuentes oficiales legibles: hoy se leen 6 de 10 (Bogotá bloquea y tres sitios necesitan JavaScript)",
    "Tapar los datos personales antes de que el texto de la fuente llegue al modelo",
    "Guardar la aprobación pendiente entre sesiones",
    "Revisar con el área jurídica la transferencia de datos al proveedor (Ley 1581 de 2012)",
  ]],
];
columnas.forEach(([t, fill, color, items], i) => {
  const x = M + i * 6.15;
  tarjeta(s, x, 1.45, 5.9, 0.75, { fill });
  texto(s, t, { x: x + 0.3, y: 1.45, w: 5.3, h: 0.75, fontSize: 20, bold: true, color, valign: "middle", fontFace: THEME.headFontFace });
  tarjeta(s, x, 2.35, 5.9, 4.3);
  texto(s, items.map((it, j) => ({ text: it, options: { bullet: true, breakLine: j < items.length - 1 } })), {
    x: x + 0.3, y: 2.65, w: 5.3, h: 3.85, fontSize: 18, paraSpaceAfter: 16 });
});
s.addNotes("1 minuto 30 segundos. Lo de la izquierda cabe en las dos semanas de la fase de cierre. Lo de la derecha sale de las limitaciones del README y del estudio de privacidad de la sección 6. Las pruebas usan fuentes sintéticas; la lectura real (F12) es solo una demostración y lee las cinco fuentes de El Espectador y la oficial de Manizales. La aprobación pendiente vive solo durante la sesión.");

// ---------------------------------------------------------------- 13. cierre
pres.addSection({ title: "Cierre" });
s = pres.addSlide({ masterName: "CIERRE", sectionTitle: "Cierre" });
s.addText("La decisión más importante: el modelo nunca decide «confirmado»", { placeholder: "title" });
const cierre = [
  ["Lee", "El modelo extrae el número y la serie de cada fuente. No tiene herramientas ni ve las apuestas."],
  ["Decide", "El código valida que el número esté en la fuente y contrasta A con B. Con una sola fuente nunca se confirma."],
  ["Aprueba", "El auditor revisa el informe con la liquidación. Sin su aprobación no se registra nada."],
];
cierre.forEach(([t, d], i) => {
  const x = M + 0.35 + i * 4.1;
  balota(s, x + 0.85, 2.3, 1.6, t, { fontSize: 24, fill: i === 2 ? C.accent5 : C.accent2, color: i === 2 ? C.background1 : C.text1 });
  texto(s, d, { x, y: 4.15, w: 3.3, h: 1.4, fontSize: 16, color: C.background1, align: "center" });
});
texto(s, "Por eso hubo 0 falsos «confirmado» en 60 corridas, incluidas las dos inyecciones.", {
  x: M, y: 5.95, w: W - 2 * M, h: 0.5, fontSize: 20, italic: true, color: C.accent2, align: "center" });
s.addNotes("1 minuto. Es la decisión que sostiene todo lo demás: el flujo con un solo paso de agente, la aprobación del auditor como nodo del flujo y la Rule of Two. Es una propuesta: el grupo puede elegir otra. Después: preguntas.");

// Quita del ZIP las entradas de carpeta: algunos servicios en la nube no abren el archivo si las tiene.
async function sinCarpetas(ruta) {
  const fs = require("fs");
  const JSZip = require("jszip");
  const zip = await JSZip.loadAsync(fs.readFileSync(ruta));
  const nuevo = new JSZip();   // un ZIP nuevo con solo los archivos, en el mismo orden ([Content_Types].xml primero)
  for (const [nombre, f] of Object.entries(zip.files)) {
    if (!f.dir) nuevo.file(nombre, await f.async("nodebuffer"), { createFolders: false });
  }
  fs.writeFileSync(ruta, await nuevo.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
}

(async () => {
  await pres.writeFile({ fileName: SALIDA });
  if (applyTheme) await applyTheme(SALIDA, THEME);
  else await sinCarpetas(SALIDA);
  console.log("ok", SALIDA);
})();
