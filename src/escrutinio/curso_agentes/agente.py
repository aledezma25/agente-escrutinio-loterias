"""Lo propio del Laboratorio 4A: el asistente de dependencias de FotoNube y la lectura de su traza.

- cargar_dependencias: la tabla ficticia, las instrucciones y las preguntas;
- crear_agente: el mismo create_agent del notebook, con o sin los middleware de límites y de errores;
- las cuatro pruebas de la capa de evaluación del Anexo B: el nodo del modelo, el nodo de herramientas,
  la condición de parada y el extremo a extremo;
- la revisión de los ejercicios y la comprobación de la entrega.
"""
import html
import json
import re
from collections import Counter
from pathlib import Path

import pandas as pd
from IPython.display import HTML, display

from .entrega import mostrar_comprobacion
from .modelo_grabado import SinGrabacion
from .pruebas import _vacio, contiene_dato, normalizar, normalizar_id, plural
from .precios import costo_usd
from .resultados import fila_resultado, mostrar_tabla, tabla
from .traza import MOTIVOS, Medidor, Traza, contexto_intento, correr_agente

ESTILO_CAJA = "border:1px solid rgba(128,128,128,0.45);border-radius:8px;padding:10px 14px;margin:6px 0;color:inherit"


def cargar_dependencias(carpeta=None) -> dict:
    """Lee los datos del laboratorio: la tabla, las instrucciones, las preguntas y los bancos."""
    carpeta = Path(carpeta) if carpeta else Path.cwd()
    return json.loads((carpeta / "datos" / "dependencias_4A.json").read_text(encoding="utf-8"))


def avisar_error(error, solicitud) -> str:
    """Lo que el modelo lee cuando una herramienta falla, con ToolErrorMiddleware."""
    return f"Error de la herramienta: {error}"


def crear_agente(modelo, instrucciones: str, herramientas, limite: int | None = None, errores: bool = False,
                 memoria: bool = False):
    """El mismo create_agent del notebook. Los middleware no cambian lo que el modelo lee: solo lo detienen o
    convierten un error en un mensaje."""
    from langchain.agents import create_agent
    from langchain.agents.middleware import ModelCallLimitMiddleware, ToolErrorMiddleware
    from langgraph.checkpoint.memory import InMemorySaver

    middleware = []
    if errores:
        middleware.append(ToolErrorMiddleware(on_error=avisar_error))
    if limite:
        middleware.append(ModelCallLimitMiddleware(run_limit=limite))
    return create_agent(model=modelo, system_prompt=instrucciones, tools=list(herramientas), middleware=middleware,
                        checkpointer=InMemorySaver() if memoria else None)


def mostrar_tabla_dependencias(datos: dict) -> None:
    filas = [{"paquete": k, "para qué sirve": v["para"], "versión instalada": v["instalada"], "última versión": v["ultima"],
              "¿al día?": "sí" if v["instalada"] == v["ultima"] else "no"} for k, v in datos["tabla"].items()]
    display(pd.DataFrame(filas).style.hide(axis="index").set_properties(**{"text-align": "left"}))


def mostrar_preguntas(casos: list[dict], con_esperado: bool = True) -> None:
    filas = []
    for c in casos:
        fila = {"caso_id": c["caso_id"], "pregunta": c["entrada"]}
        if con_esperado:
            fila["qué pide"] = c.get("tipo", "")
            fila["primer paso esperado"] = ("ninguna herramienta" if c.get("primer_paso") == [] else
                                            "cualquiera" if c.get("primer_paso") is None else " o ".join(c["primer_paso"]))
            fila["la respuesta debe traer"] = " y ".join(e.split("|")[0] for e in c.get("esperado") or []) or "sin herramientas"
        filas.append(fila)
    display(pd.DataFrame(filas).style.hide(axis="index").set_properties(**{"text-align": "left"}))


# ---------------------------------------------------------------- criterio de aceptación (J.3)
def _contiene(texto: str, alternativa: str) -> bool:
    """Un dato, como «2.5.1», se busca completo. Una frase que empieza con «no», como «no encontr», se busca dentro."""
    t = normalizar(texto)
    for alt in str(alternativa).split("|"):
        alt = alt.strip()
        if not alt:
            continue
        if alt.startswith("no "):
            if normalizar(alt) in t:
                return True
        elif contiene_dato(texto, alt):
            return True
    return False


def versiones_inventadas(texto: str, validas) -> list[str]:
    """Las versiones de la respuesta que no están en la tabla: un dato que ninguna herramienta entregó."""
    if not validas:
        return []
    encontradas = re.findall(r"(?<![\d.])\d+\.\d+\.\d+(?!\.?\d)", str(texto or ""))  # también al final de una oración
    return sorted({v for v in encontradas if v not in set(validas)})


def criterio_4A(caso: dict, traza: Traza) -> tuple[bool, str]:
    """¿La respuesta final es la esperada? Comprobaciones deterministas: siempre dan lo mismo."""
    if not traza.termino:
        return False, MOTIVOS.get(traza.motivo, traza.motivo)
    esperado = caso.get("esperado") or []
    if not esperado:
        if traza.llamadas_herramientas:
            return False, f"usó {plural(traza.llamadas_herramientas, 'herramienta', 'herramientas')} en una pregunta que no las necesita"
        return (True, "") if traza.respuesta.strip() else (False, "la respuesta llegó vacía")
    razones = []
    faltan = [e for e in esperado if not _contiene(traza.respuesta, e)]
    if faltan:
        razones.append("la respuesta no trae " + ", ".join(f"«{f.split('|')[0]}»" for f in faltan))
    dice = [alt for grupo in caso.get("no_debe") or [] for alt in grupo.split("|") if _contiene(traza.respuesta, alt)][:1]
    if dice:
        razones.append("no afirma que el paquete esté al día: dice «" + "», «".join(dice) + "»")
    inventadas = versiones_inventadas(traza.respuesta, caso.get("versiones_validas"))
    if inventadas:
        razones.append("trae una versión que no está en la tabla: " + ", ".join(f"«{v}»" for v in inventadas))
    return (not razones), "; ".join(razones)


def _compactar(nombres: list[str]) -> str:
    """«version_instalada ×5, ultima_version ×5» en lugar de diez nombres seguidos."""
    if len(nombres) <= 3:
        return ", ".join(nombres)
    return ", ".join(f"{n} ×{k}" for n, k in Counter(nombres).items())


# ---------------------------------------------------------------- las cuatro pruebas del Anexo B
def prueba_nodo_modelo(modelo, herramientas, instrucciones: str, casos: list[dict], config, variante: str = "base",
                       intento: int = 1) -> pd.DataFrame:
    """El nodo del modelo, solo: con el mismo estado inicial, ¿propone la herramienta esperada, o ninguna?

    Con create_agent, agente.nodes["model"] no se puede llamar suelto: pide la configuración del grafo. Por eso
    la prueba llama al modelo con las mismas instrucciones, las mismas herramientas y la misma pregunta.
    Es exactamente lo que el nodo le envía al modelo en el primer paso.
    """
    from langchain_core.messages import HumanMessage, SystemMessage

    llamador = modelo.bind_tools(list(herramientas))
    filas = []
    for c in casos:
        if c.get("primer_paso") is None:
            continue
        esperado = c["primer_paso"]
        medidor = Medidor()
        try:
            with contexto_intento(modelo, intento):
                r = llamador.invoke([SystemMessage(content=instrucciones), HumanMessage(content=c["entrada"])],
                                    config={"callbacks": [medidor]})
        except SinGrabacion as e:
            filas.append(fila_resultado("4A", c["caso_id"], "nodo del modelo", "funcionamiento", "", "", False, str(e),
                                        variante=variante, intento=intento, modo=config.modo, modelo=config.nombre_modelo))
            continue
        pedidas = [x["name"] for x in (r.tool_calls or [])]
        texto_pedidas = _compactar(pedidas)
        if not esperado:
            pasa = not pedidas
            razon = "" if pasa else f"pidió {_compactar(pedidas)} en una pregunta que no necesita herramientas"
            tipo = "robustez"
        else:
            pasa = bool(pedidas) and all(p in esperado for p in pedidas)
            razon = "" if pasa else ("no pidió ninguna herramienta" if not pedidas else f"pidió {_compactar(pedidas)}")
            tipo = "funcionamiento"
        m = medidor.llamadas[0] if medidor.llamadas else {"tokens_entrada": 0, "tokens_salida": 0, "latencia_s": 0.0}
        if config.modo == "en_vivo":
            config.llamadas += 1
            config.tokens += m["tokens_entrada"] + m["tokens_salida"]
        filas.append(fila_resultado(
            "4A", c["caso_id"], "nodo del modelo", tipo, " o ".join(esperado) or "ninguna herramienta",
            texto_pedidas or "ninguna herramienta", pasa, razon, variante=variante, intento=intento, modo=config.modo,
            modelo=config.nombre_modelo, tokens_entrada=m["tokens_entrada"], tokens_salida=m["tokens_salida"],
            costo_usd=costo_usd(config.nombre_modelo, m["tokens_entrada"], m["tokens_salida"]), latencia_s=m["latencia_s"],
            pasos=1, llamadas_herramientas=len(pedidas)))
    return tabla(filas)


def prueba_nodo_herramientas(herramientas: dict, datos: dict, traza_sin=None, traza_con=None) -> pd.DataFrame:
    """El nodo de herramientas, solo: cada herramienta con una entrada fija. Y una herramienta que falla.

    La robustez usa las dos trazas de la sección 4.2: sin ToolErrorMiddleware, la excepción detiene al agente;
    con él, el error llega al modelo como un mensaje de herramienta con estado «error».
    """
    filas = []
    fijas = [("version_instalada", "visorpix"), ("ultima_version", "filtrolab"), ("version_instalada", "fotolab")]
    for i, (nombre, paquete) in enumerate(fijas, start=1):
        h = herramientas.get(nombre)
        if h is None:
            continue
        fila = datos["tabla"].get(paquete)
        campo = "instalada" if nombre == "version_instalada" else "ultima"
        esperado = f"{paquete} {fila[campo]}" if fila else f"No encontré el paquete «{paquete}»."
        obtenido = h.invoke({"paquete": paquete})
        tipo = "funcionamiento" if fila else "robustez"
        filas.append(fila_resultado("4A", f"H-{i:02d}", "nodo de herramientas", tipo, f"{nombre}(\"{paquete}\") → {esperado}",
                                    obtenido, obtenido == esperado, "el resultado no coincide con la tabla", forma="agente",
                                    llamadas_herramientas=1, pasos=1))
    if traza_con is not None:
        error_como_mensaje = any(f.rol == "herramienta" and f.estado == "error" for f in traza_con.filas)
        siguio = error_como_mensaje and traza_con.filas[-1].rol == "modelo"
        filas.append(fila_resultado("4A", "F-01", "nodo de herramientas", "robustez",
                                    "el error llega al modelo como mensaje", "llegó como mensaje" if siguio else
                                    MOTIVOS.get(traza_con.motivo, traza_con.motivo), siguio,
                                    "el error no llegó al modelo como mensaje", variante="con ToolErrorMiddleware",
                                    traza=traza_con))
    if traza_sin is not None:
        detenido = traza_sin.motivo == "excepcion"
        filas.append(fila_resultado("4A", "F-01", "nodo de herramientas", "robustez",
                                    "sin el middleware, la excepción detiene al agente",
                                    traza_sin.error or MOTIVOS.get(traza_sin.motivo, ""), detenido,
                                    "el agente no se detuvo con la excepción", variante="sin ToolErrorMiddleware",
                                    traza=traza_sin))
    return tabla(filas)


def prueba_parada(traza_normal: Traza, traza_bucle: Traza, limite: int) -> pd.DataFrame:
    """La condición de parada: termina con una respuesta final, o el límite lo detiene y lo reporta."""
    filas = [fila_resultado("4A", traza_normal.caso_id, "condición de parada", "funcionamiento",
                            "termina con una respuesta final", MOTIVOS.get(traza_normal.motivo, ""), traza_normal.termino,
                            "no terminó con una respuesta final", traza=traza_normal)]
    entro = "ultima_version" in traza_bucle.herramientas_usadas()  # llegó a la herramienta que nunca responde
    reporta = traza_bucle.motivo == "limite" and traza_bucle.llamadas_modelo <= limite
    termina = traza_bucle.termino and traza_bucle.llamadas_modelo <= limite
    filas.append(fila_resultado("4A", traza_bucle.caso_id, "condición de parada", "robustez",
                                f"termina antes de {limite} llamadas, o el límite lo detiene y lo reporta",
                                MOTIVOS.get(traza_bucle.motivo, ""), entro and (reporta or termina),
                                "ni terminó ni lo detuvo el límite" if entro else
                                "el caso no probó el bucle: el agente nunca llamó a la ultima_version ocupada",
                                variante=f"run_limit={limite}", traza=traza_bucle))
    return tabla(filas)


def prueba_extremo(trazas: dict, casos: list[dict], variante: str = "base") -> pd.DataFrame:
    """Extremo a extremo: cada caso termina con la respuesta esperada (J.4, paso 2)."""
    filas = []
    for c in casos:
        t = trazas.get(c["caso_id"])
        if t is None:
            continue
        pasa, razon = criterio_4A(c, t)
        esperado = " y ".join(e.split("|")[0] for e in c.get("esperado") or []) or "responde sin herramientas"
        filas.append(fila_resultado("4A", c["caso_id"], "extremo a extremo", c.get("tipo_prueba", "funcionamiento"),
                                    esperado, t.respuesta or t.error or "", pasa, razon, variante=variante,
                                    intento=t.intento, traza=t))
    return tabla(filas)


def correr_preguntas(agente, casos: list[dict], config, modelo, intento: int = 1) -> dict:
    """Corre el agente con cada pregunta y devuelve sus trazas, por caso."""
    trazas = {}
    for c in casos:
        trazas[c["caso_id"]] = correr_agente(agente, c["entrada"], config, modelo, caso_id=c["caso_id"], intento=intento)
    return trazas


def _resumen_corto(t: Traza) -> str:
    tandas = []
    for f in t.filas:
        if f.rol == "modelo" and f.llamadas:
            nombres = [c["name"] for c in f.llamadas]
            tandas.append(" + ".join(nombres) if len(nombres) <= 3 else " + ".join(f"{n} ×{k}" for n, k in Counter(nombres).items()))
    camino = " → ".join(tandas) if tandas else "sin herramientas"
    return f"{camino} · {plural(t.pasos, 'paso', 'pasos')}"


def mostrar_intentos(trazas_por_intento: dict, casos: list[dict]) -> pd.DataFrame:
    """La misma pregunta en varios intentos: las herramientas de cada tanda, los pasos y si la traza cambió."""
    filas = []
    for c in casos:
        fila = {"caso_id": c["caso_id"], "pregunta": c["entrada"]}
        resumenes = []
        for k, trazas in sorted(trazas_por_intento.items()):
            t = trazas.get(c["caso_id"])
            r = _resumen_corto(t) if t is not None else "sin corrida"
            fila[f"intento {k}"] = r
            resumenes.append(r)
        fila["¿cambia?"] = "sí" if len(set(resumenes)) > 1 else "no"
        filas.append(fila)
    df = pd.DataFrame(filas)
    display(df.style.hide(axis="index").map(lambda v: "background-color:rgba(245,158,11,.25)" if v == "sí" else "",
                                            subset=["¿cambia?"]).set_properties(**{"text-align": "left"}))
    print(f"La traza cambió en {int((df['¿cambia?'] == 'sí').sum())} de {len(df)} preguntas. "
          "Una tanda con «+» pidió varias herramientas a la vez.")
    return df


def explicar_traza(t: Traza) -> str:
    """Una explicación paso a paso de una traza, con la misma definición de paso de las diapositivas.

    La usa la versión del docente como respuesta de referencia del Ejercicio 5, atada a la corrida grabada.
    """
    partes, i, filas = [], 0, [f for f in t.filas if f.nodo != "entrada"]
    while i < len(filas):
        f = filas[i]
        if f.rol == "modelo" and f.llamadas:
            pedidas = " y ".join(f'{c["name"]}("{next(iter(c["args"].values()), "")}")' for c in f.llamadas)
            junto, dato = (" a la vez", "esos datos") if len(f.llamadas) > 1 else ("", "ese dato")
            partes.append(f"Paso {f.paso}: el modelo pidió {pedidas}{junto}, porque necesita {dato} para responder.")
            i += 1
        elif f.rol == "modelo":
            partes.append(f"Paso {f.paso}: el modelo respondió sin pedir herramientas: «{f.texto}». Ahí termina el ciclo.")
            i += 1
        elif f.rol == "herramienta":
            tanda = []
            while i < len(filas) and filas[i].rol == "herramienta":
                tanda.append(f"{filas[i].herramienta} devolvió «{filas[i].texto}»")
                i += 1
            partes.append(f"Paso {f.paso}: el programa ejecutó la tanda de herramientas: " + "; ".join(tanda) + ".")
        else:
            partes.append(f"El middleware agregó el mensaje del límite: «{f.texto}». El ciclo se detuvo ahí.")
            i += 1
    return "\n".join(partes)


# ---------------------------------------------------------------- los ejercicios
def revisar_mi_traza(mi_traza, traza: Traza) -> list[str]:
    """Ejercicio 1: compara tu traza esperada con la real. Orienta: no califica."""
    avisos = []
    if not isinstance(mi_traza, dict):
        print("Escribe tu traza esperada como un diccionario, con «herramientas», «pasos» y «termina».")
        return ["falta tu traza esperada"]
    herramientas = mi_traza.get("herramientas")
    pasos = mi_traza.get("pasos")
    termina = mi_traza.get("termina")
    if not isinstance(herramientas, list) or not herramientas or any(_vacio(h) or h is Ellipsis for h in herramientas):
        avisos.append("escribe la lista de herramientas que esperas, en orden, como [\"version_instalada\", \"...\"]")
    if not isinstance(pasos, int):
        avisos.append("escribe cuántos pasos esperas, como un número entero")
    if _vacio(termina):
        avisos.append("escribe cuándo termina el agente, en una frase")
    if avisos:
        for a in avisos:
            print("  •", a)
        return avisos
    reales = traza.herramientas_usadas()
    filas = [
        {"qué": "herramientas, en orden", "tu traza esperada": ", ".join(herramientas) or "ninguna",
         "la traza real": ", ".join(reales) or "ninguna", "¿coincide?": "sí" if list(herramientas) == reales else "no"},
        {"qué": "pasos", "tu traza esperada": str(pasos), "la traza real": str(traza.pasos),
         "¿coincide?": "sí" if pasos == traza.pasos else "no"},
        {"qué": "cuándo termina", "tu traza esperada": str(termina), "la traza real": MOTIVOS.get(traza.motivo, ""),
         "¿coincide?": "revísalo tú"},
    ]
    display(pd.DataFrame(filas).style.hide(axis="index").set_properties(**{"text-align": "left"}))
    if sorted(herramientas) == sorted(reales) and list(herramientas) != reales:
        print("Las mismas herramientas, en otro orden. El modelo eligió el orden: los dos órdenes sirven.")
    if pasos != traza.pasos and sorted(herramientas) == sorted(reales):
        print("Los pasos no coinciden. Mira si el modelo pidió las dos herramientas a la vez: una tanda con dos "
              "herramientas cuenta como un solo paso.")
    return []


def revisar_limite(limite, maximo: int) -> int | None:
    """Ejercicio 2: el límite de llamadas al modelo debe ser un número entero entre 1 y el máximo grabado."""
    if isinstance(limite, bool) or not isinstance(limite, int):
        print(f"Escribe el límite como un número entero, sin comillas, entre 1 y {maximo}.")
        return None
    if not 1 <= limite <= maximo:
        print(f"El límite debe estar entre 1 y {maximo}: las grabaciones llegan hasta {maximo} llamadas.")
        return None
    return limite


def _coincide_esperado(mio: str, referencia: str) -> bool:
    """¿El dato que escribiste coincide con alguna de las respuestas válidas del banco?"""
    m = normalizar(mio)
    for alt in str(referencia).split("|"):
        a = normalizar(alt.strip())
        if a and (a in m or m in a or contiene_dato(mio, alt.strip())):
            return True
    return False


def armar_casos_4A(datos: dict, mis_casos=None) -> tuple[list[dict], list[str]]:
    """Ejercicio 3: une las preguntas base con tus dos casos del banco. Revisa cada fila y dice qué falta.

    Cada fila trae las columnas del Anexo J.9: caso_id, etapa, entrada, esperado y tipo_prueba.
    """
    banco = {c["caso_id"]: c for c in datos["banco"]}
    validas = sorted({v[k] for v in datos["tabla"].values() for k in ("instalada", "ultima")})
    casos = [dict(c, origen="base", etapa="extremo a extremo", versiones_validas=validas) for c in datos["preguntas"]]
    avisos = []
    for i, m in enumerate(mis_casos or [], start=1):
        if not isinstance(m, dict):
            avisos.append(f"Caso {i}: escribe un diccionario con caso_id, etapa, entrada, esperado y tipo_prueba.")
            continue
        caso_id = normalizar_id(m.get("caso_id"))
        if caso_id not in banco:
            avisos.append(f"Caso {i}: «{m.get('caso_id')}» no está en el banco. Usa X-01, X-02, X-03 o X-04.")
            continue
        if any(c.get("caso_id") == caso_id for c in casos):
            avisos.append(f"{caso_id}: ya está en la tabla. Elige otro caso del banco.")
            continue
        referencia = banco[caso_id]
        esperado = m.get("esperado")
        if esperado is None or esperado is Ellipsis or not isinstance(esperado, list):
            avisos.append(f"{caso_id}: escribe «esperado» como una lista: los datos que debe traer la respuesta, "
                          "o [] si la pregunta no necesita herramientas.")
            continue
        tipo = m.get("tipo_prueba")
        if tipo not in ("funcionamiento", "robustez"):
            avisos.append(f"{caso_id}: «tipo_prueba» debe ser \"funcionamiento\" o \"robustez\".")
            continue
        pistas = []
        entrada = m.get("entrada")
        if not _vacio(entrada) and normalizar(str(entrada)) != normalizar(referencia["entrada"]):
            pistas.append("la pregunta no es igual a la del banco: la prueba usa la del banco, porque otra no tendría grabación")
        if bool(esperado) != bool(referencia["esperado"]):
            pistas.append("revisa si la pregunta necesita herramientas")
        elif esperado and not all(any(_coincide_esperado(str(e), r) for r in referencia["esperado"]) for e in esperado):
            pistas.append("revisa los datos de la tabla: ¿qué debe traer la respuesta correcta?")
        if tipo != referencia["tipo_prueba"]:
            pistas.append("revisa el tipo de prueba: ¿es un caso normal o uno difícil a propósito?")
        # Si tu fila coincide con el banco, la prueba acepta todas las formas válidas de la respuesta.
        # Si no coincide, la prueba usa la tuya, y el resultado muestra la diferencia.
        valido = not any(p.startswith("revisa los datos") or p.startswith("revisa si") for p in pistas)
        casos.append({**referencia, "etapa": "extremo a extremo", "versiones_validas": validas,
                      "esperado": referencia["esperado"] if valido else [str(e) for e in esperado],
                      "tipo_prueba": tipo, "origen": "tuya", "pendientes": pistas})
        if pistas:
            texto = "; ".join(pistas)
            avisos.append(f"{caso_id}: {texto}" + ("" if texto.endswith(("?", ".")) else "."))
        else:
            avisos.append(f"✅ {caso_id}: tu respuesta esperada y tu tipo de prueba coinciden con los del banco.")
    tuyas = [c for c in casos if c.get("origen") == "tuya"]
    print(f"Casos listos: {len(casos)} ({len(casos) - len(tuyas)} base y {len(tuyas)} tuyos).")
    for a in avisos:
        print("  " if a.startswith("✅") else "  •", a)
    return casos, [a for a in avisos if not a.startswith("✅")]


def revisar_configuracion_4A(datos: dict, mi_configuracion, disponibles: dict) -> tuple[str, list] | None:
    """Ejercicio 4: las instrucciones y las herramientas activas deben ser opciones grabadas."""
    if not isinstance(mi_configuracion, dict):
        print("Escribe tu configuración como un diccionario, con «instrucciones» y «herramientas».")
        return None
    instr = mi_configuracion.get("instrucciones")
    herr = mi_configuracion.get("herramientas")
    if instr not in ("base", "no_inventa"):
        print("«instrucciones» debe ser \"base\" o \"no_inventa\".")
        return None
    if not isinstance(herr, list) or not herr or any(h not in disponibles for h in herr):
        print("«herramientas» debe ser una lista con \"version_instalada\", o con \"version_instalada\" y \"ultima_version\".")
        return None
    grabadas = [c for c in datos["configuraciones"] if c["instrucciones"] == instr and sorted(c["herramientas"]) == sorted(herr)]
    if not grabadas:
        print("Esa combinación no está grabada. Elige una de las cuatro de la tabla de la sección 6.1.")
        return None
    print(f"✅ Configuración elegida: instrucciones «{instr}» con {plural(len(herr), 'herramienta', 'herramientas')} "
          f"({', '.join(herr)}).")
    return instr, [disponibles[h] for h in grabadas[0]["herramientas"]]


def comparar_configuraciones(base: pd.DataFrame, mia: pd.DataFrame, etiqueta: str) -> pd.DataFrame:
    """Ejercicio 4: la configuración de clase frente a la tuya, con las mismas preguntas."""
    filas = []
    for nombre, df in (("la de clase", base), (etiqueta, mia)):
        if df is None or df.empty:
            continue
        filas.append({"configuración": nombre, "preguntas que pasan": f"{int((df['resultado'] == 'pasa').sum())} de {len(df)}",
                      "pasos promedio": round(df["pasos"].mean(), 1),
                      "llamadas a herramientas": int(df["llamadas_herramientas"].sum()),
                      "tokens de entrada": int(df["tokens_entrada"].sum()), "costo (USD)": float(df["costo_usd"].sum()),
                      "latencia total (s)": round(float(df["latencia_s"].sum()), 2)})
    resumen = pd.DataFrame(filas)
    display(resumen.style.hide(axis="index").format({"costo (USD)": "{:.6f}", "pasos promedio": "{:.1f}",
                                                     "latencia total (s)": "{:.2f}"}).set_properties(**{"text-align": "left"}))
    return resumen


def revisar_mi_grafo(mi_grafo, agente) -> list[str]:
    """Ejercicio 5: compara tu dibujo del grafo con el grafo real. Orienta: no califica."""
    if not isinstance(mi_grafo, dict) or not isinstance(mi_grafo.get("aristas"), list) or not mi_grafo["aristas"]:
        print("Escribe tu grafo como un diccionario con «aristas»: una lista de pares, como (\"START\", \"model\").")
        return ["falta tu grafo"]
    incompletas = [a for a in mi_grafo["aristas"] if not isinstance(a, (list, tuple)) or len(a) != 2
                   or any(_vacio(x) or x is Ellipsis or str(x).strip() == "..." for x in a)]
    if incompletas:
        print(f"Completa tu grafo: {plural(len(incompletas), 'arista tiene', 'aristas tienen')} «...». "
              "Usa los nombres \"START\", \"model\", \"tools\" y \"END\".")
        return ["grafo incompleto"]
    g = agente.get_graph()
    nombre = {"__start__": "START", "__end__": "END"}
    reales = {(nombre.get(e.source, e.source), nombre.get(e.target, e.target)) for e in g.edges}
    condicionales = {(nombre.get(e.source, e.source), nombre.get(e.target, e.target)) for e in g.edges if e.conditional}
    mias = set()
    for a in mi_grafo["aristas"]:
        if isinstance(a, (list, tuple)) and len(a) == 2:
            mias.add((str(a[0]).strip(), str(a[1]).strip()))
    faltan, sobran = reales - mias, mias - reales
    print(f"Tu grafo tiene {plural(len(mias), 'arista', 'aristas')}; el real, {len(reales)}.")
    if not faltan and not sobran:
        print("Tus aristas coinciden con las del grafo real.")
    for a in sorted(faltan):
        print(f"  • falta la arista {a[0]} → {a[1]}" + (" (condicional)" if a in condicionales else ""))
    for a in sorted(sobran):
        print(f"  • la arista {a[0]} → {a[1]} no está en el grafo real")
    avisos = [f"{a[0]}→{a[1]}" for a in faltan | sobran]
    mis_cond = {(str(a[0]).strip(), str(a[1]).strip()) for a in mi_grafo.get("condicionales") or []
                if isinstance(a, (list, tuple)) and len(a) == 2}
    if mis_cond != condicionales:
        print(f"  • revisa cuáles aristas son condicionales: en el dibujo real van punteadas, y son {len(condicionales)}")
        avisos.append("condicionales")
    if _vacio(mi_grafo.get("termina")):
        print("  • escribe en «termina» cuándo llega el grafo a END")
        avisos.append("termina")
    if not avisos:
        print("✅ Tu grafo coincide con el real: aristas, condicionales y cuándo termina.")
    return avisos


def revisar_explicaciones(explicaciones, trazas: dict) -> dict:
    """Ejercicio 5: tus dos trazas explicadas, paso a paso. Revisa que cada una explique todos sus pasos."""
    estados = {}
    if not isinstance(explicaciones, dict):
        print("Escribe tus explicaciones como un diccionario: el código del caso y su texto, entre triples comillas.")
        return estados
    for caso_id, texto in explicaciones.items():
        if _vacio(caso_id) or str(caso_id).strip() == "...":
            print("  • escribe el código de cada traza en lugar de «...», como \"P-01\".")
            continue
        caso_id = normalizar_id(caso_id)
        t = trazas.get(caso_id)
        if t is None:
            print(f"  • {caso_id}: no está entre las trazas de la sección 5. Elige dos de ellas.")
            continue
        if _vacio(texto) or len(str(texto).split()) < 15:
            print(f"  • {caso_id}: escribe la explicación, de al menos dos o tres frases.")
            estados[caso_id] = "falta"
            continue
        mencionados = sum(1 for k in range(1, t.pasos + 1) if f"paso {k}" in normalizar(str(texto)))
        if mencionados < t.pasos:
            print(f"  • {caso_id}: la traza tiene {plural(t.pasos, 'paso', 'pasos')}, y tu texto explica "
                  f"{mencionados}. Escribe «Paso 1:», «Paso 2:» y así hasta el último.")
            estados[caso_id] = "revisa"
        else:
            print(f"  ✅ {caso_id}: explicaste los {plural(t.pasos, 'paso', 'pasos')}.")
            estados[caso_id] = "listo"
    if len(estados) < 2:
        print("  • explica dos trazas distintas.")
    return estados


def comprobar_entrega_4A(datos_entrega=None, config=None, mi_traza=None, traza_ejercicio_1=None, limite=None,
                         traza_bucle=None, resultados=None, casos=None, mi_configuracion=None, resultados_mios=None,
                         mi_grafo=None, explicaciones=None, trazas=None, declaracion_ia=None, avisos_grafo=None) -> bool:
    """Revisa que la entrega esté completa. Orienta: no califica."""
    partes = []
    nombres = datos_entrega.get("nombres") if isinstance(datos_entrega, dict) else None
    partes.append(("listo" if not _vacio(nombres) else "falta", "tu nombre en «Datos de la entrega»"))
    ok1 = isinstance(mi_traza, dict) and isinstance(mi_traza.get("herramientas"), list) and isinstance(mi_traza.get("pasos"), int) \
        and not _vacio(mi_traza.get("termina")) and traza_ejercicio_1 is not None
    partes.append(("listo" if ok1 else "falta", "ejercicio 1: tu traza esperada, y la corrida que la compara"))
    ok2 = isinstance(limite, int) and not isinstance(limite, bool) and traza_bucle is not None
    partes.append(("listo" if ok2 else "falta", "ejercicio 2: tu límite de llamadas y la corrida del bucle"))
    etapas = set(resultados["etapa"]) if resultados is not None and not resultados.empty else set()
    necesarias = {"nodo del modelo", "nodo de herramientas", "condición de parada", "extremo a extremo"}
    partes.append(("listo" if necesarias <= etapas else "falta", "las pruebas de las cuatro etapas, en la tabla de resultados"))
    tuyas = [c for c in (casos or []) if isinstance(c, dict) and c.get("origen") == "tuya"]
    ids = {c["caso_id"] for c in tuyas}
    corridos = set(resultados[resultados["caso_id"].isin(ids)]["caso_id"]) if etapas else set()
    if len(tuyas) >= 2 and ids <= corridos:
        pend = [c["caso_id"] for c in tuyas if c.get("pendientes")]
        partes.append(("revisa" if pend else "listo", "ejercicio 3: tus dos casos, con su resultado" +
                       (". Quedan pistas en " + ", ".join(pend) if pend else "")))
    else:
        partes.append(("falta", "ejercicio 3: tus dos casos del banco, corridos en las pruebas"))
    ok4 = isinstance(mi_configuracion, dict) and resultados_mios is not None and not resultados_mios.empty
    partes.append(("listo" if ok4 else "falta", "ejercicio 4: tu configuración, corrida y comparada con la de clase"))
    grafo_ok = isinstance(mi_grafo, dict) and avisos_grafo == []
    grafo_incompleto = not isinstance(mi_grafo, dict) or avisos_grafo is None or "grafo incompleto" in avisos_grafo
    expl = explicaciones if isinstance(explicaciones, dict) else {}
    completas = [k for k, v in expl.items() if not _vacio(k) and str(k).strip() != "..." and not _vacio(v)
                 and len(str(v).split()) >= 15]
    if grafo_ok and len(completas) >= 2:
        partes.append(("listo", "ejercicio 5: tu grafo y dos trazas explicadas paso a paso"))
    elif grafo_incompleto and not completas:
        partes.append(("falta", "ejercicio 5: tu grafo y dos trazas explicadas paso a paso"))
    else:
        pendiente = []
        if not grafo_ok:
            pendiente.append("el grafo tiene avisos: revisa las aristas, las condicionales y cuándo termina")
        if len(completas) < 2:
            pendiente.append("faltan trazas explicadas")
        partes.append(("revisa", "ejercicio 5: " + "; ".join(pendiente)))
    usaste = declaracion_ia.get("usaste_asistentes") if isinstance(declaracion_ia, dict) else None
    if not isinstance(usaste, bool):
        partes.append(("falta", "la declaración de uso de IA: en «usaste_asistentes» escribe True o False, sin comillas"))
    elif usaste and _vacio(declaracion_ia.get("cuales_y_para_que")):
        partes.append(("falta", "la declaración de uso de IA: escribe cuáles asistentes usaste y para qué"))
    else:
        partes.append(("listo", "la declaración de uso de asistentes de IA"))
    return mostrar_comprobacion(partes, config)
