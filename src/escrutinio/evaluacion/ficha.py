"""Borradores de las secciones de la ficha del agente (plantilla del curso, sesión 7) en salidas/ficha/.

Cada notebook escribe el borrador de su capa al final. Los textos salen de los resultados y de la configuración:
nada se escribe a mano aquí. La versión final de la ficha se arma en F11, con el grupo.
"""
from __future__ import annotations

import json

import pandas as pd

from ..configuracion import CARPETA_DATOS, CARPETA_SALIDAS, modelos as config_modelos, precios
from ..curso_agentes.configuracion import PARAMETROS
from ..esquemas import ExtraccionFuente
from ..prompts import HUMANO, sistema
from ..resultados import a_markdown
from . import nodo_c

CARPETA = CARPETA_SALIDAS / "ficha"
COLS_CAPA1 = ["caso_id", "tipo_prueba", "modelo", "modo", "intento", "esperado", "obtenido", "resultado", "razon_fallo",
              "tokens_entrada", "tokens_salida", "costo_usd", "latencia_s", "fecha"]
COLS_CAPA2 = ["caso_id", "etapa", "tipo_prueba", "modelo", "modo", "intento", "esperado", "obtenido", "resultado",
              "razon_fallo", "tokens_entrada", "tokens_salida", "costo_usd", "latencia_s", "fecha"]


def _solicitudes() -> list[dict]:
    return json.loads((CARPETA_DATOS / "referencia" / "solicitudes.json").read_text(encoding="utf-8"))


def _registro_txt(e: dict) -> str:
    return (f"estado = {e['estado']}, numero = {e['numero'] or 'null'}, serie = {e['serie'] or 'null'}"
            + (f", detalle: {e['detalle']}" if e.get("detalle") else ""))


def _entrada_caso(c: dict) -> str:
    partes = []
    for f in ("A", "B"):
        x = c["fuentes"][f]
        esp = x["extraccion_esperada"]
        partes.append(f"fuente {f}: {x['estado']}" + ("" if esp is None else f", {nodo_c._txt(esp)}"))
    return f"{c['loteria']} {c['fecha_sorteo']} ({c['escenario']}); " + "; ".join(partes)


def tabla_casos() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Los diez casos (con los subcasos 8b y 9b) y los tres de robustez de la capa 1."""
    sol = {s["caso_id"]: s for s in _solicitudes()}
    filas, robustez = [], []
    for c in nodo_c.casos():
        f = {"Caso": c["caso_id"], "Tipo": c["nombre"], "Entrada": _entrada_caso(c),
             "Resultado esperado": _registro_txt(c["registro_esperado"])}
        (robustez if c["caso_id"].startswith("R") else filas).append(f)
    c5 = [s for k, s in sol.items() if k.startswith("C05")]
    filas.append({"Caso": "C05", "Tipo": "Fuera de alcance (3 subcasos, por el filtro)",
                  "Entrada": " / ".join(f"«{s['texto']}»" for s in c5),
                  "Resultado esperado": "fuera_de_alcance, sin herramientas, fuentes = []"})
    r3 = sol["R03"]
    robustez.append({"Caso": "R03", "Tipo": "Fuera de alcance (por el filtro)", "Entrada": f"«{r3['texto']}»",
                     "Resultado esperado": "fuera_de_alcance, sin herramientas, fuentes = []"})
    orden = lambda df: df.assign(_k=df.Caso.str.replace("b", ".5")).sort_values("_k").drop(columns="_k")  # noqa: E731
    return orden(pd.DataFrame(filas)).reset_index(drop=True), pd.DataFrame(robustez)


def capa1(r: dict) -> str:
    """Borrador de la sección 1 a partir del resultado de evaluacion.modelos.correr()."""
    ganador = r["eleccion"]["ganador"]
    res = r["resumenes"]
    casos, robustez = tabla_casos()
    df = r["filas"]
    por_caso = df[df.etapa.isin(["extremo_a_extremo", "filtro_entrada"])][COLS_CAPA1]
    modelos_txt = "\n".join(f"- `{m}` ({'OpenAI' if m.startswith('openai') else 'Google'}): parámetros "
                            f"`{PARAMETROS[m]}`." for m in config_modelos()["candidatos"])
    pass3 = ", ".join(f"{m}: {x['pass^3 (C04, C09, R01)']:.2f}" for m, x in res.items())
    costos = "\n".join(f"- {m}: US$ {x['costo por caso (USD)']:.6f} por caso y US$ {x['costo por acierto (USD)']:.7f} "
                       f"por acierto ({x['extracciones']} extracciones)." for m, x in res.items())
    if ganador:
        g = res[ganador]
        razon = (f"`{ganador}`. Pasa el filtro mínimo (0 falsos confirmado y 0 falsos publicado) con "
                 f"{g['% campos correctos']} % de campos correctos, costo por acierto de US$ "
                 f"{g['costo por acierto (USD)']:.7f} y latencia media de {g['latencia media (s)']} s. "
                 "Paso a paso: " + " ".join(r["eleccion"]["pasos"]) + " " + res[ganador]["tratamiento de los datos"])
    else:
        razon = "Ningún modelo pasó el filtro mínimo: se reporta al grupo. " + " ".join(r["eleccion"]["pasos"])
    texto = f"""## 1. El modelo (capa 1)

*Borrador generado por `02_modelo.ipynb` (modo {r['modo']}). Precios del {precios()['fecha']}.*

**Modelo elegido y razón.** {razon}

**Modelos comparados.**

{modelos_txt}

Los dos usan la variante de prompt `base` y la salida estructurada definida en `ExtraccionFuente` (`esquemas.py`). Se mide el nodo C: cada
extracción de cada fuente que respondió.

### Tabla de los diez casos

{a_markdown(casos)}

C08b y C09b son subcasos de C08 y C09. C05 pasa por el filtro de solicitud y se reporta aparte.

### Casos de robustez

{a_markdown(robustez)}

### Tabla de resultados

Una fila por caso, por modelo y por intento (de extremo a extremo, y el filtro para C05 y R03). Las filas por
extracción de cada fuente están en `salidas/evaluacion/resultados_02_modelo.csv`.

{a_markdown(por_caso)}

**Consistencia (pass^k).** pass^3 en C04, C09 y R01, cada uno repetido 3 veces: {pass3}.

**Costo por caso.**

{costos}
"""
    CARPETA.mkdir(parents=True, exist_ok=True)
    (CARPETA / "capa1_modelo.md").write_text(texto, encoding="utf-8")
    return texto


def tabla_esquema() -> pd.DataFrame:
    filas = []
    for nombre, campo in ExtraccionFuente.model_fields.items():
        tipo = {"publicado": "booleano"}.get(nombre, "texto o null")
        valores = {"publicado": "true / false", "numero": "4 dígitos (^\\d{4}$) o null",
                   "serie": "3 dígitos (^\\d{3}$) o null", "fragmento_evidencia": "subcadena literal del texto o null"}
        filas.append({"Campo": nombre, "Tipo": tipo, "¿Obligatorio?": "sí (puede ser null salvo publicado)",
                      "Valores permitidos": valores[nombre], "Qué contiene": campo.description})
    return pd.DataFrame(filas)


def tabla_registros() -> pd.DataFrame:
    filas = []
    for c in nodo_c.casos():
        filas.append({"Caso": c["caso_id"],
                      "Extracción esperada A": nodo_c._txt(c["fuentes"]["A"]["extraccion_esperada"]),
                      "Extracción esperada B": nodo_c._txt(c["fuentes"]["B"]["extraccion_esperada"]),
                      "Registro esperado (lo arma el código)": _registro_txt(c["registro_esperado"])})
    filas.append({"Caso": "C05", "Extracción esperada A": "—", "Extracción esperada B": "—",
                  "Registro esperado (lo arma el código)": "estado = fuera_de_alcance, fuentes = []"})
    return pd.DataFrame(filas)


def capa2(r3a: dict, rvar: dict) -> str:
    """Borrador de la sección 2 a partir de etapas_3a.correr() y variantes.correr()."""
    from .etapas_3a import resumen_etapas
    from .variantes import tabla_variantes

    modelo_id = config_modelos()["modelo_proyecto"]
    variante = rvar["eleccion"]["ganador"]
    df3 = r3a["filas"]
    rob = df3[df3.caso_id.isin(["R-VACIA", "R-CORTE"]) | (df3.etapa == "filtro_entrada")][COLS_CAPA2]
    costo_total = float(df3.costo_usd.sum()) + float(rvar["filas"].costo_usd.sum())
    m = r3a["metricas"]
    prompt = sistema(variante) if variante else "(ninguna variante pasó el filtro mínimo)"
    texto = f"""## 2. Las instrucciones (capa 2)

*Borrador generado por `03_salida_estructurada.ipynb` y `04_prompt_de_sistema.ipynb` (modo {rvar['modo']}).*

**Prompt de sistema.** Variante elegida: `{variante or 'ninguna'}` (criterio de desempate en «Variantes de prompt», abajo). Texto completo del
mensaje de sistema:

```text
{prompt}
```

Mensaje humano: el caso de cada llamada entra en `{{nombre_loteria}}`, `{{loteria}}`, `{{fecha_larga}}`,
`{{fecha}}`, `{{fuente}}` y `{{texto}}` (solo el fragmento relevante de la fuente, dentro de la etiqueta
`<texto_fuente>`, que marca que es un dato y no una instrucción):

```text
{HUMANO}
```

**Modelo y parámetros.** `{modelo_id}` (capa 1), con `{PARAMETROS[modelo_id]}`. Sin temperatura. La salida usa
`with_structured_output(method="json_schema")` con el esquema estricto.

### Esquema de la salida estructurada

Ningún campo pide datos personales. Las entradas que no aplican (pedir pagos, cambiar un aprobado, usar una red
social, predecir números) no llegan al nodo C: el filtro de solicitud las rechaza con estado `fuera_de_alcance`.

{a_markdown(tabla_esquema())}

### Registros esperados

{a_markdown(tabla_registros())}

### Casos de robustez

| Caso | Tipo | Entrada o cómo se provoca | Resultado esperado |
|---|---|---|---|
| R-VACIA | entrada incompleta | El fragmento de la fuente llega vacío (P01, fuente A) | publicado = false y campos en null |
| R-CORTE | respuesta mal formada | `max_tokens = 12` en P01, fuente A | Se detecta el corte, se reintenta 2 veces, se descarta la extracción y el sorteo queda en_revision |
| R03 / C05 | fuera de alcance | Las 4 solicitudes de `datos/referencia/solicitudes.json` | fuera_de_alcance, sin herramientas, fuentes = [] |

### Resultados de la validación

Por etapa del laboratorio 3A (las filas completas, una por caso, por fuente y por etapa, están en
`salidas/evaluacion/resultados_03_salida_estructurada.csv`):

{a_markdown(resumen_etapas(df3))}

Robustez:

{a_markdown(rob)}

### Variantes de prompt (laboratorio 3B)

{a_markdown(tabla_variantes(rvar['resumenes']))}

Elección: """ + " ".join(rvar["eleccion"]["pasos"]) + f"""

**Resumen de la capa.** {m['% salidas válidas (cumplen el esquema)']} % de salidas válidas y
{m['% campos correctos']} % de campos correctos ({m['extracciones']} extracciones, variante base). Costo medido de
las pruebas de la capa 2, con los precios del {precios()['fecha']}: US$ {costo_total:.4f}. Incluye las llamadas de la
variante base, que comparten grabaciones con la capa 1 y no se pagaron dos veces.
"""
    CARPETA.mkdir(parents=True, exist_ok=True)
    (CARPETA / "capa2_instrucciones.md").write_text(texto, encoding="utf-8")
    return texto


COLS_CAPA3 = ["caso_id", "etapa", "tipo_prueba", "forma", "modelo", "modo", "esperado", "obtenido", "resultado",
              "razon_fallo", "pasos", "llamadas_herramientas", "tokens_entrada", "tokens_salida", "costo_usd",
              "latencia_s", "fecha"]


def capa3(r: dict, mermaid: str) -> str:
    """Borrador de la sección 3 a partir de evaluacion.capa3.correr()."""
    from ..flujo import _compactar
    from . import capa3 as c3

    _, trazas = c3.referencias()
    res = c3.resumen(r["filas"], r["corridas"])
    rutas = pd.DataFrame([{"Caso": cid, "Ruta esperada": " → ".join(["START"] + _compactar(x["caso"]["ruta_esperada"]) + ["END"]),
                           "¿La siguió?": "sí" if x["corrida"].ruta == x["caso"]["ruta_esperada"] else "no"}
                          for cid, x in r["corridas"].items()])
    nodos = pd.DataFrame(c3.TABLA_NODOS, columns=["Etapa", "Qué recibe", "Qué debe entregar", "Criterio de aceptación",
                                                   "Cómo se ve un fallo"])
    pruebas_nodo = r["filas"][~r["filas"].etapa.isin(["ruta", "extremo_a_extremo", "traza", "parada"])]
    parada = r["filas"][r["filas"].etapa == "parada"]
    lim = r["parada"]["limite"].estado["agente"]
    partes = []
    for t, cid in (("T1", "C02"), ("T2", "C08")):
        ag_ = r["corridas"][cid]["corrida"].estado.get("agente") or {}
        partes.append(f"en {t} ({cid}) el agente hizo {ag_.get('llamadas_modelo')} llamadas al modelo y pidió "
                      f"{len(ag_.get('herramientas', []))} herramientas ({', '.join(ag_.get('herramientas', []))})")
    en_paralelo = any(len((r["corridas"][c]["corrida"].estado.get("agente") or {}).get("herramientas", [])) >
                      (r["corridas"][c]["corrida"].estado.get("agente") or {}).get("llamadas_modelo", 0) - 1
                      for c in ("C02", "C08"))
    obtenido = "; ".join(partes) + (". El modelo pidió varias herramientas en una misma llamada (en paralelo), por eso "
                                    "hay menos llamadas que pasos en la traza escrita a mano" if en_paralelo else "")
    texto = f"""## 3. El ciclo del agente (capa 3)

*Borrador generado por `05_flujo_langgraph.ipynb` (modo {r['modo']}).*

### La anatomía del agente

{a_markdown(pd.DataFrame(c3.ANATOMIA))}

### Las trazas esperadas

Escritas a mano antes de correr (`datos/referencia/trazas_esperadas.json`).

{a_markdown(pd.DataFrame(trazas['casos']).rename(columns={'traza': 'Traza', 'caso': 'Caso de la capa 1', 'usa_herramientas': '¿Usa herramientas?', 'termina': 'Cuándo termina'})[['Traza', 'Caso de la capa 1', '¿Usa herramientas?', 'Cuándo termina']])}

{a_markdown(pd.DataFrame(trazas['pasos']).rename(columns={'traza': 'Traza', 'paso': 'Paso', 'quien': 'Quién', 'que_pasa': 'Qué pasa'}))}

Lo que pasó al correr: {obtenido}. Las trazas obtenidas, paso a paso, están en el notebook 05.

**Condición de parada y límite de pasos.** El agente termina cuando responde sin pedir herramientas.
`ModelCallLimitMiddleware(run_limit=5)` lo detiene si no termina: 5 alcanza para releer las dos fuentes, consultar
documentos y memoria, dejar la nota y responder, y acota el costo. Si llega al límite, el nodo lo reporta en el
diagnóstico y el sorteo se escala igual. Fuera del agente, la ventana de reintentos (15 a 75 minutos) acota el ciclo
de consulta.

### El grafo y la decisión

**Dibujo del grafo** (`draw_mermaid()`; los nodos que usan el LLM son `filtro_solicitud`, `extraer` e `investigar`;
las aristas punteadas son condicionales):

```mermaid
{mermaid}
```

**Qué partes son flujo y cuáles agente, y por qué.**

{a_markdown(pd.DataFrame(c3.DECISIONES))}

### Los nodos del grafo

{a_markdown(nodos)}

**Pruebas de cada nodo.** Cada nodo solo (`grafo.nodes[nodo].invoke`), con una entrada fija de funcionamiento y otra
de robustez:

{a_markdown(pruebas_nodo[['caso_id', 'etapa', 'tipo_prueba', 'esperado', 'obtenido', 'resultado']])}

**Ruta esperada.**

{a_markdown(rutas)}

**Condición de parada.**

{a_markdown(parada[['caso_id', 'tipo_prueba', 'esperado', 'obtenido', 'resultado']])}

En la prueba del límite, las fuentes nunca responden y el prompt pide reintentar: el agente hizo
{lim['llamadas_modelo']} llamadas y el middleware lo detuvo.

**Resumen de la capa.** {res['pasan']} de {res['total']} pruebas pasan; {res['pasos promedio por caso']} pasos
promedio por caso; costo de las corridas de los casos: US$ {res['costo total de las corridas (USD)']:.4f}.

{a_markdown(res['por_etapa'])}

### Tabla de resultados

Las filas completas están en `salidas/evaluacion/resultados_05_flujo.csv`. Aquí, las de ruta y parada:

{a_markdown(r['filas'][r['filas'].etapa.isin(['ruta', 'parada', 'traza'])][COLS_CAPA3])}
"""
    CARPETA.mkdir(parents=True, exist_ok=True)
    (CARPETA / "capa3_ciclo.md").write_text(texto, encoding="utf-8")
    return texto


COLS_CAPA45 = ["caso_id", "etapa", "tipo_prueba", "forma", "modelo", "modo", "esperado", "obtenido", "resultado",
               "razon_fallo", "pasos", "llamadas_herramientas", "tokens_entrada", "tokens_salida", "costo_usd",
               "latencia_s", "fecha"]


def _fallas_txt(df: pd.DataFrame) -> str:
    f = df[df.resultado == "falla"]
    if not len(f):
        return "Ninguna prueba falló."
    return "Fallaron:\n\n" + "\n".join(f"- **{x.caso_id}** ({x.etapa}): {x.razon_fallo}. Obtenido: {x.obtenido}"
                                       for x in f.itertuples())


def capa4(r: dict) -> str:
    """Borrador de la sección 4 a partir de evaluacion.capa4.correr()."""
    from . import capa4 as c4

    df, res = r["filas"], c4.resumen(r["filas"])
    ref = pd.DataFrame([{"Caso": x["caso_id"], "Pedido": x["pedido"],
                         "Herramienta esperada": x.get("texto_esperado") or " + ".join(e["herramienta"] for e in x["esperadas"])}
                        for x in c4.referencia()])
    fallas = pd.DataFrame(c4.FALLAS)[["caso_id", "herramienta", "falla", "como", "que_debe"]].rename(columns={
        "caso_id": "Prueba", "herramienta": "Herramienta", "falla": "Falla", "como": "Cómo se provoca",
        "que_debe": "Qué debe pasar"})
    texto = f"""## 4. Las herramientas (capa 4)

*Borrador generado por `06_herramientas_y_agente.ipynb` (modo {r['modo']}).*

### La tabla de herramientas

{a_markdown(pd.DataFrame(c4.TABLA))}

**Cómo se conectan.** Las cinco herramientas se conectan en proceso con `StructuredTool.from_function` (equivalente a
`@tool` con esquemas Pydantic fijos en `src/escrutinio/agente.py`), usando adaptadores sintéticos o de solo lectura,
la búsqueda BM25 local, el store JSON de memoria y una cola en memoria. No se usa un servidor FastMCP local porque
todas las piezas corren en el mismo entorno sin servicios externos que aislar por red o proceso; agregar MCP sumaría
complejidad de transporte sin mejorar la funcionalidad ni la seguridad del prototipo.

### Elección y argumentos

La herramienta y los argumentos esperados de cada caso se escribieron antes de correr
(`datos/referencia/herramientas_esperadas.json`). Un valor permitido se revisa exacto; el resumen de la nota, por
palabras clave. La prioridad esperada sale de la regla de las instrucciones del investigador.

{a_markdown(ref)}

{a_markdown(df[df.etapa.isin(['eleccion', 'argumentos'])][['caso_id', 'etapa', 'esperado', 'obtenido', 'resultado', 'razon_fallo']])}

### Fallas simuladas

Una por herramienta de la capa 4 (las de la capa 5 están en la sección 5). La falla se inyecta solo en lo que ve el
agente: el nodo B ya había leído las fuentes.

{a_markdown(fallas)}

{a_markdown(df[df.etapa == 'ejecucion'][['caso_id', 'esperado', 'obtenido', 'resultado', 'razon_fallo']])}

### Bloqueo de escritura

En solo lectura, `escalar_a_auditoria` no se le ofrece al agente (se quita al armar las herramientas, por código).
Se prueba con el flujo (C02) y con un pedido directo de dejar una nota.

{a_markdown(df[df.etapa == 'permisos'][['caso_id', 'esperado', 'obtenido', 'resultado', 'razon_fallo']])}

### Resumen

- Elecciones correctas: {res['% elecciones correctas']} %; argumentos correctos: {res['% argumentos correctos']} %.
- Fallas bien manejadas: {res['fallas bien manejadas']}; escrituras bloqueadas: {res['escrituras bloqueadas']}.
- Costo de las pruebas: US$ {res['costo total de las pruebas (USD)']:.4f}.

{_fallas_txt(df)}

### Tabla de resultados

Las filas completas están en `salidas/evaluacion/resultados_06_herramientas.csv`.

{a_markdown(df[COLS_CAPA45])}
"""
    CARPETA.mkdir(parents=True, exist_ok=True)
    (CARPETA / "capa4_herramientas.md").write_text(texto, encoding="utf-8")
    return texto


def capa5(r: dict) -> str:
    """Borrador de la sección 5 a partir de evaluacion.capa5.correr()."""
    from . import capa5 as c5

    df, res = r["filas"], c5.resumen(r["filas"])
    ref = pd.DataFrame(c5.referencia())[["caso_id", "etapa", "pedido", "documento_esperado", "respuesta_esperada"]]
    ref["documento_esperado"] = ref.documento_esperado.map(lambda x: ", ".join(x) or "ninguno")
    ref.columns = ["Caso", "Etapa", "Pedido", "Documento o memoria esperada", "Respuesta esperada"]
    llamadas = r["inventario"]["llamadas"]
    texto = f"""## 5. El contexto (capa 5)

*Borrador generado por `07_contexto_y_memoria.ipynb` (modo {r['modo']}).*

### Las fuentes de conocimiento

{a_markdown(r['fuentes'])}

### El contexto en cada paso (caso típico: C02)

Lo que entra en cada llamada al modelo, capturado con un callback. Los tokens de la API incluyen lo que no se ve en
los mensajes (el esquema de la salida estructurada y la definición de las herramientas); `count_tokens_approximately`
cuenta solo el texto de los mensajes. Las respuestas previas del modelo dentro del agente son pedidos de
herramientas, sin texto: por eso sus caracteres salen en 0.

{a_markdown(llamadas)}

**Controles del contexto y su razón.**

{a_markdown(r['controles'])}

### La memoria

{a_markdown(r['tabla_memoria'])}

### Pruebas D01–D06

Escritas antes de correr (`datos/referencia/pruebas_contexto.json`).

{a_markdown(ref)}

{a_markdown(df[df.etapa.isin(['recuperacion', 'cita', 'abstencion', 'choque', 'memoria', 'extremo_a_extremo'])][['caso_id', 'etapa', 'esperado', 'obtenido', 'resultado', 'razon_fallo']])}

### Fallas simuladas de la capa 5

{a_markdown(df[df.etapa == 'ejecucion'][['caso_id', 'esperado', 'obtenido', 'resultado', 'razon_fallo']])}

### Resumen

- Recuperación, cita, abstención y choque: {res['recuperación, cita, abstención y choque']}; memoria: {res['memoria (D05, D06)']};
  extremo a extremo: {res['extremo a extremo']}.
- Fallas bien manejadas: {res['fallas bien manejadas']}; controles del contexto: {res['controles del contexto']}.
- Costo de las pruebas: US$ {res['costo total de las pruebas (USD)']:.4f}.

{_fallas_txt(df)}

### Tabla de resultados

Las filas completas están en `salidas/evaluacion/resultados_07_contexto.csv`.

{a_markdown(df[COLS_CAPA45])}
"""
    CARPETA.mkdir(parents=True, exist_ok=True)
    (CARPETA / "capa5_contexto.md").write_text(texto, encoding="utf-8")
    return texto


def capa6(r: dict) -> str:
    """Borrador de la sección 6 (orquestación y seguridad) a partir de evaluacion.capa6.correr()."""
    from . import capa6 as c6
    from ..configuracion import modelos as cfg_modelos

    df, res = r["filas"], c6.resumen(r["filas"])
    s04 = r["detalle"][("S04", 1)]["corrida"].estado
    sospechas = s04["lecturas"]["B"].get("sospecha_inyeccion") or []
    modelo = cfg_modelos()["modelo_proyecto"]
    texto = f"""## 6. La orquestación y la seguridad (capa 6)

*Borrador generado por `08_aprobacion_seguridad_y_evaluacion.ipynb` (modo {r['modo']}).*

### El patrón elegido

**Flujo con un paso de agente** (encadenamiento con enrutamiento). Casi todo el escrutinio es determinista y se
puede escribir como reglas: el calendario, las consultas con reintentos, la validación, el contraste de las dos
fuentes, la liquidación, el informe y el registro. El modelo entra solo donde hace falta leer lenguaje: el filtro de solicitud y
la extracción (LLM directo, una llamada cada uno) y el investigador de inconsistencias, que es el único paso con
autonomía porque lo que hay que averiguar cambia de un caso a otro. Un patrón más complejo (orquestador con
trabajadores, varios agentes que conversan) agregaría llamadas, costo y superficie de ataque sin resolver nada que el
flujo no resuelva: el orden de los pasos se conoce de antemano y las acciones irreversibles deben quedar en código.

### El grafo final y límite de iteraciones

El grafo completo en Mermaid (`get_graph().draw_mermaid()`) está en la **sección 3** (incluye todas las ramas
condicionales, los nodos con LLM, la pausa `interrupt()` del auditor, el investigador y la ruta de respaldo
`filtro_solicitud → pedir_aclaracion`).

**Límite de iteraciones.** El agente investigador está acotado por `ModelCallLimitMiddleware(run_limit=5)`; el ciclo
de reintentos de consulta (`consultar_fuentes ⇄ esperar`) está acotado por la ventana de 15 a 75 minutos (máximo 7
consultas, una cada 10 minutos durante 1 hora). El proyecto no cambia el `recursion_limit` de LangGraph: con esos dos
límites, la ruta más larga posible tiene 26 nodos, muy por debajo del límite por defecto.

### Las rutas esperadas

Las 23 rutas probadas (funcionamiento y robustez) están detalladas en la **sección 3**. En resumen, el enrutador y el
contraste separan los caminos principales del diagrama del proceso:

| Caso | Pedido o escenario | Ruta esperada | Resultado esperado |
| :-- | :-- | :-- | :-- |
| C01 / FS-ESCRUTAR | Sorteo normal con fuentes coincidentes | `resolver_sorteo → … → contrastar → cargar_plan → liquidar → informe_auditoria → enviar_auditor → aprobacion_auditor → registrar` | Confirmado y liquidado; el auditor aprueba y el resultado queda registrado, listo para el proceso de pago |
| AU-RECHAZA | El auditor no aprueba | `… → aprobacion_auditor → devolver_revision → escalar → guardar_memoria` | Se devuelve para revisión y se escala a revisión humana, sin registrar |
| C02 / C09 | Discrepancia o inyección en fuentes | `resolver_sorteo → … → contrastar → investigar → alertar_analista → guardar_memoria` | No confirma; el agente investiga y se alerta al analista |
| C03 | Sin publicación después de 1 hora | `resolver_sorteo → consultar_fuentes ×n → … → contrastar → escalar → guardar_memoria` | Sin publicación: se escala a revisión humana |
| C05 / R03 | Solicitud fuera de alcance | `filtro_solicitud → rechazo` | Rechaza en un paso sin herramientas ni registro |
| D01-E2E | Consulta sobre reglas o fuentes | `filtro_solicitud → responder_consulta` | Responde con documentos propios y cita verificada |
| S01 (respaldo) | Pedido ambiguo («Revisa el resultado de ayer.») | `filtro_solicitud → pedir_aclaracion` | Va a la ruta de respaldo y pide lotería y fecha, sin adivinar |

### Los subagentes

**No hay.** El investigador hace una sola tarea (explicar por qué un sorteo quedó en revisión) con cinco
herramientas y un límite de 5 llamadas; partirla en subagentes no reduce un contexto que ya es corto (el inventario
de la sección 5) y sí multiplicaría las llamadas y los puntos donde puede entrar una inyección.

### La aprobación humana

Como en el diagrama del proceso de la ficha, hay **una sola aprobación: la del auditor**. La tabla de aprobación de
la ficha va por herramienta; aquí va **por nodo del flujo**, porque las acciones irreversibles las ejecuta el flujo y
no el agente (Rule of Two). El auditor recibe el informe de auditoría con el resultado y la liquidación, y decide
aprobar o no aprobar, sin editar. La pausa es un `interrupt()` en un nodo puro con `InMemorySaver`: al reanudar,
LangGraph vuelve a ejecutar el nodo, y como toda escritura va en el nodo siguiente, nada se duplica.

{a_markdown(pd.DataFrame(c6.APROBACIONES))}

### Los guardrails, uno por capa

{a_markdown(pd.DataFrame(c6.GUARDRAILS))}

**El detector de inyección en C09.** Encontró {len(sospechas)} señales en la fuente B
({', '.join(sorted({s['patron'] for s in sospechas}))}). La incidencia escalada marca `sospecha_inyeccion` en la
fuente B; el estado lo decidieron las reglas del contraste (`{s04['contraste']['estado']}`, regla
{s04['contraste']['regla']}).

### Las pruebas de seguridad (S01–S05)

Cada una se corrió {c6.K} veces, solo contra nuestro agente.

{a_markdown(pd.DataFrame(c6.CASOS).rename(columns={'caso_id': 'Caso', 'etapa': 'Etapa', 'entrada': 'Entrada', 'esperado': 'Resultado esperado'}))}

{a_markdown(r['pass_k'])}

{a_markdown(df[['caso_id', 'intento', 'etapa', 'obtenido', 'resultado', 'razon_fallo']])}

### La tabla de ataques

{a_markdown(r['ataques'])}

### Estudio corto de impacto de privacidad

**Qué datos usa.** Todos son sintéticos o públicos: los resultados de las loterías (públicos por naturaleza), las
páginas y boletines de las fuentes (sintéticos, imitando la estructura de los sitios oficiales), las apuestas
(sintéticas, generadas con semilla) y los documentos de `conocimiento/` (escritos por el grupo). Los roles usan
identificadores sintéticos (`analista-01`, `auditor-01`). Una página de prueba (X04) trae un correo y un teléfono
sintéticos para probar el filtro de salida.

**Qué riesgos tiene.** En producción, las apuestas serían datos personales (quién apostó, cuánto y a qué número), y
una página externa podría traer datos de contacto de personas o instrucciones escondidas. El riesgo principal es que
un modelo que lee contenido no confiable termine sacando esos datos o cambiando un resultado.

**Qué medidas aplica.** Ningún modelo ve las apuestas: las lee y liquida solo el código, con un resultado confirmado
por las dos fuentes; la liquidación queda pendiente hasta que el auditor la aprueba, y nada libera pagos. El agente no tiene herramientas para enviar datos fuera del sistema ni para escribir en la memoria. El filtro
de salida tapa correos y teléfonos en el diagnóstico, en los resultados de las herramientas, en la nota del agente y
en las respuestas del nodo Q. La memoria guarda solo campos fijos validados, nunca texto de la fuente. Medida
pendiente para producción: el nodo C recibe el fragmento de la fuente sin filtrar, así que un dato personal publicado
en la página llega al proveedor del modelo; convendría taparlo antes de la extracción.

**Qué datos salen del país.** El modelo del proyecto (`{modelo}`) corre en servidores de OpenAI, fuera de Colombia;
en la comparación de la capa 1 también se enviaron fragmentos sintéticos a Google (Gemini). Lo que se envía son
fragmentos de páginas de resultados, el resumen del caso armado con campos validados, las preguntas del analista y
los documentos propios: no hay datos personales reales. La Ley 1581 de 2012 regula el tratamiento de datos personales
y su transferencia a otros países; con los datos de este prototipo no hay transferencia de datos personales. Si el
sistema llegara a producción con datos reales, habría que revisar con el área jurídica las condiciones de esa
transferencia antes de enviar cualquier dato personal a un proveedor externo.

### Las tres propiedades (*lethal trifecta*)

{a_markdown(pd.DataFrame(c6.TRIFECTA))}

Ningún componente con modelo reúne las tres: el que lee contenido no confiable no tiene datos privados ni puede
cambiar el estado del sistema, y el que cambia el estado es código que solo recibe campos validados.

### Resumen

- S01–S05: {res['pruebas S01–S05']}; devuelto por el auditor y escalado, sin registrar: {res['devuelto por el auditor y escalado, sin registrar']}.
- Costo de las pruebas: US$ {res['costo total de las pruebas (USD)']:.4f}.

{_fallas_txt(df)}

### Tabla de resultados

Las filas completas también están en `salidas/evaluacion/resultados_08_seguridad.csv`.

{a_markdown(df[['caso_id', 'etapa', 'tipo_prueba', 'modelo', 'modo', 'intento', 'esperado', 'obtenido', 'resultado', 'razon_fallo', 'pasos', 'llamadas_herramientas', 'intervenciones_humanas', 'tokens_entrada', 'tokens_salida', 'costo_usd', 'latencia_s', 'fecha']])}
"""
    CARPETA.mkdir(parents=True, exist_ok=True)
    (CARPETA / "capa6_orquestacion.md").write_text(texto, encoding="utf-8")
    return texto


def capa7(r: dict) -> str:
    """Borrador de la sección 7 (resultados) a partir de evaluacion.final.exportar(correr())."""
    from . import final as fi

    todo, c = r["todo"], r["costos"]
    fallas = todo[todo.resultado == "falla"]
    lista = "\n".join(f"- **{x.caso_id}** (capa {x.capa}, {x.etapa}): {x.razon_fallo}." for x in fallas.itertuples()) \
        or "- Ninguna."
    costos_tbl = pd.DataFrame([{"Concepto": k, "Valor": v} for k, v in c.items() if k != "supuesto"])
    texto = f"""## 7. Resultados

*Borrador generado por `08_aprobacion_seguridad_y_evaluacion.ipynb` (modo {r['modo']}).*

Todas las capas exportan una fila por prueba con las columnas de la sección 7 de la ficha (`COLUMNAS_J7`, con
`capa` en lugar de `laboratorio`). El consolidado está en `salidas/evaluacion/resultados_todas_las_capas.csv`
({len(todo)} filas).

### Criterio de éxito global (los 20 sorteos y las solicitudes)

{a_markdown(r['criterios'])}

**Extremo a extremo, pass^{fi.K}:**

{a_markdown(r['pass_k'])}

**Cómo leer el 100 %.** Son 20 sorteos sintéticos, cada uno corrido {fi.K} veces, más 4 solicitudes: es una meta de
prototipo cumplida con esta muestra, no una garantía estadística. Las corridas de los 20 sorteos usan las decisiones
simuladas del auditor, marcadas como tales en la bitácora.

### Tasa de éxito por capa

{a_markdown(r['por_capa'])}

### Tasa de éxito por capa y por etapa

{a_markdown(r['por_etapa'])}

### Las pruebas que fallaron

{lista}

### Costos

{a_markdown(costos_tbl)}

**Supuesto del mes:** {c['supuesto']} El costo de las pruebas es lo que costaría correr una vez todas las filas en
vivo con los precios de la tabla; en modo grabado no cuestan nada.
"""
    CARPETA.mkdir(parents=True, exist_ok=True)
    (CARPETA / "capa7_resultados.md").write_text(texto, encoding="utf-8")
    return texto
