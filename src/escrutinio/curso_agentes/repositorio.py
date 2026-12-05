"""Lo propio del Laboratorio 5A: el asistente de desarrollo de FotoNube y la descripción de sus herramientas.

FotoNube es una app de fotos ficticia del curso. Su repositorio, sus issues, sus pull requests y sus commits son
ficticios, iguales a los de las diapositivas del bloque 5.1 (Sesion 5/ejemplos/herramientas_s5.py).

- buscar y buscar_commits: la búsqueda del repositorio, acotada a cinco resultados;
- las ocho variantes de las dos herramientas: la descripción (vaga o clara), el nombre del parámetro de búsqueda
  (q o consulta) y el tipo de estado (str o Literal). El código de cada variante sale de una sola plantilla;
- las pruebas de la capa de evaluación del Anexo B: la elección, los argumentos, la ejecución y el extremo a extremo;
- las medidas de cada variante, la revisión de los ejercicios y la comprobación de la entrega.
"""
import html
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

import pandas as pd
from IPython.display import HTML, display

from .entrega import mostrar_comprobacion
from .formato import miles
from .modelo_grabado import limpiar_descripcion
from .pruebas import _vacio, contiene_dato, normalizar, normalizar_id, plural
from .resultados import fila_resultado, tabla
from .traza import MOTIVOS, Traza, correr_agente

MAXIMO = 5  # una respuesta acotada: como máximo cinco resultados
ESTILO_CAJA = "border:1px solid rgba(128,128,128,0.45);border-radius:8px;padding:10px 14px;margin:6px 0;color:inherit"

# ---------------------------------------------------------------- las descripciones de las diapositivas
DESCRIPCIONES = {
    "vaga": {
        "buscar_issues": "Busca en el repositorio.",
        "buscar_pull_requests": "Busca en el repositorio.",
    },
    "clara": {
        "buscar_issues": ("Busca issues del repositorio de FotoNube: los reportes de errores y los pedidos de funciones.\n"
                          "Úsala para saber si alguien ya reportó un problema o pidió una función.\n"
                          "No sirve para saber si un error ya se corrigió: para eso usa buscar_pull_requests."),
        "buscar_pull_requests": ("Busca pull requests del repositorio de FotoNube: los cambios de código propuestos o "
                                 "ya fusionados.\n"
                                 "Úsala para saber si un error ya se corrigió o qué cambió en el código.\n"
                                 "Un arreglo existe cuando su pull request está fusionado."),
    },
}
ESTADOS = {"buscar_issues": ("abierto", "cerrado", "todos"), "buscar_pull_requests": ("abierto", "fusionado", "todos")}
FILAS = {"buscar_issues": "ISSUES", "buscar_pull_requests": "PULL_REQUESTS"}
HERRAMIENTAS = ("buscar_issues", "buscar_pull_requests")

# Las ocho variantes: la descripción, el nombre del parámetro de búsqueda y el tipo de estado.
# El orden va de la vaga a la clara: primero cambia un factor, después dos, y al final los tres.
FACTORES = {"descripcion": ("vaga", "clara"), "parametros": ("q", "consulta"), "estado": ("str", "Literal")}
VARIANTES = [
    {"descripcion": "vaga", "parametros": "q", "estado": "str"},
    {"descripcion": "clara", "parametros": "q", "estado": "str"},
    {"descripcion": "vaga", "parametros": "consulta", "estado": "str"},
    {"descripcion": "vaga", "parametros": "q", "estado": "Literal"},
    {"descripcion": "clara", "parametros": "consulta", "estado": "str"},
    {"descripcion": "clara", "parametros": "q", "estado": "Literal"},
    {"descripcion": "vaga", "parametros": "consulta", "estado": "Literal"},
    {"descripcion": "clara", "parametros": "consulta", "estado": "Literal"},
]
VAGA, CLARA = VARIANTES[0], VARIANTES[-1]

PIEZAS_COMMITS = {
    "que_hace": "Busca commits del repositorio de FotoNube por las palabras de su mensaje, en una rama.",
    "cuando_usarla": "Úsala para ver los cambios de una rama, uno por uno.",
    "cuando_no": "No sirve para saber si un arreglo ya se fusionó: para eso usa buscar_pull_requests.",
    "rama": "La rama es su nombre, como main o arreglo-galeria. Si el pedido no nombra una rama, usa main.",
}


def nombre_variante(v: dict) -> str:
    """«vaga», «clara» o los tres factores, como «clara · q · str»."""
    if v == VAGA:
        return "vaga"
    if v == CLARA:
        return "clara"
    return f"{v['descripcion']} · {v['parametros']} · {v['estado']}"


def cambios_desde_vaga(v: dict) -> list[str]:
    """Los factores que cambian frente a la variante vaga."""
    return [f for f in FACTORES if v[f] != VAGA[f]]


# ---------------------------------------------------------------- los datos y la búsqueda
def cargar_repositorio(carpeta=None) -> dict:
    """Lee los datos del laboratorio: el repositorio, los pedidos, el banco, las fallas y lo de casa."""
    carpeta = Path(carpeta) if carpeta else Path.cwd()
    return json.loads((carpeta / "datos" / "repositorio_5A.json").read_text(encoding="utf-8"))


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(texto).lower()) if unicodedata.category(c) != "Mn")


def _raices(texto: str) -> set:
    """Las raíces de las palabras de más de tres letras: sus cinco primeras letras, sin tildes."""
    limpio = _sin_tildes(texto)
    for signo in ",.;:¿?¡!«»\"'()":
        limpio = limpio.replace(signo, " ")
    return {p[:5] for p in limpio.split() if len(p) > 3}


def _coincide(consulta: str, texto: str) -> bool:
    """Coincide si el texto tiene al menos el 60 % de las raíces de la consulta. Una consulta vacía coincide con todo."""
    buscadas = _raices(consulta)
    if not buscadas:
        return True
    return len(buscadas & _raices(texto)) / len(buscadas) >= 0.6


def buscar(filas: list, consulta: str, estado: str) -> str:
    """Busca por palabras en el título y por estado. Devuelve una línea por resultado, como máximo cinco."""
    hallados = [f for f in filas if (estado == "todos" or f["estado"] == estado) and _coincide(consulta, f["titulo"])]
    if not hallados:
        return f"No encontré resultados sobre «{consulta}» con estado «{estado}»."
    lineas = [f"#{f['numero']} {f['titulo']} ({f['estado']}" + (f", {f['fecha']})" if "fecha" in f else ")")
              for f in hallados[:MAXIMO]]
    if len(hallados) > MAXIMO:
        lineas.append(f"Mostrando {MAXIMO} de {miles(len(hallados))}. Usa una consulta más precisa.")
    return "\n".join(lineas)


def buscar_commits(commits: list, consulta: str, rama: str) -> str:
    """Busca commits de una rama por las palabras de su mensaje. Si la rama no existe, dice cuáles hay."""
    ramas = sorted({c["rama"] for c in commits})
    rama = str(rama or "main").strip()
    if rama not in ramas:
        return f"No existe la rama «{rama}». Las ramas son: {', '.join(ramas)}."
    hallados = [c for c in commits if c["rama"] == rama and _coincide(consulta, c["mensaje"])]
    if not hallados:
        return f"No encontré commits sobre «{consulta}» en la rama «{rama}»."
    lineas = [f"{c['id']} {c['mensaje']} ({c['fecha']})" for c in hallados[:MAXIMO]]
    if len(hallados) > MAXIMO:
        lineas.append(f"Mostrando {MAXIMO} de {len(hallados)}. Usa una consulta más precisa.")
    return "\n".join(lineas)


def archivo_cerrados(n: int = 1240) -> list:
    """Un archivo de issues cerrados, para la falla del resultado enorme: 1 240 issues, como en la diapositiva."""
    return [{"numero": 1000 + i, "titulo": f"Issue cerrado número {i}", "estado": "cerrado"} for i in range(1, n + 1)]


def mostrar_repositorio(datos: dict) -> None:
    """Los issues y los pull requests ficticios, en dos tablas."""
    issues = pd.DataFrame([{"issue": f"#{f['numero']}", "título": f["titulo"], "estado": f["estado"]} for f in datos["issues"]])
    prs = pd.DataFrame([{"pull request": f"#{f['numero']}", "título": f["titulo"], "estado": f["estado"], "fecha": f["fecha"]}
                        for f in datos["pull_requests"]])
    display(HTML("<b>Issues</b>: los reportes de errores y los pedidos de funciones"))
    display(issues.style.hide(axis="index").set_properties(**{"text-align": "left"}))
    display(HTML("<b>Pull requests</b>: los cambios de código propuestos (abierto) o ya incorporados (fusionado)"))
    display(prs.style.hide(axis="index").set_properties(**{"text-align": "left"}))


# ---------------------------------------------------------------- las variantes de las herramientas
def codigo_variante(v: dict) -> str:
    """El código de las dos herramientas de una variante: el mismo @tool, con otra descripción, otro nombre de
    parámetro u otro tipo de estado. La variante clara es igual, letra por letra, a la de la sección 2.2."""
    partes = []
    for h in HERRAMIENTAS:
        p = v["parametros"]
        if v["estado"] == "Literal":
            valores = ", ".join(f'"{e}"' for e in ESTADOS[h])
            tipo, cuerpo = f'Literal[{valores}] = "todos"', f"return ca.buscar({FILAS[h]}, {p}, estado)"
        else:
            tipo, cuerpo = 'str = ""', f'return ca.buscar({FILAS[h]}, {p}, estado or "todos")'
        doc = DESCRIPCIONES[v["descripcion"]][h].replace("\n", "\n    ")
        partes.append(f'@tool\ndef {h}({p}: str, estado: {tipo}) -> str:\n    """{doc}"""\n    {cuerpo}')
    return "\n\n\n".join(partes)


def crear_herramientas(v: dict, datos: dict) -> dict:
    """Ejecuta el código de la variante y devuelve sus dos herramientas, por nombre."""
    from typing import Literal

    from langchain.tools import tool

    import curso_agentes as ca

    espacio = {"tool": tool, "Literal": Literal, "ca": ca, "ISSUES": datos["issues"],
               "PULL_REQUESTS": datos["pull_requests"]}
    exec(compile(codigo_variante(v), f"<variante {nombre_variante(v)}>", "exec"), espacio)  # noqa: S102 — código del curso
    return {h: espacio[h] for h in HERRAMIENTAS}


def ver_variante(v: dict) -> None:
    """Muestra el código de las dos herramientas de una variante."""
    display(HTML(f'<div style="{ESTILO_CAJA}"><b>Variante «{html.escape(nombre_variante(v))}»</b>: descripción '
                 f'{v["descripcion"]}, parámetro «{v["parametros"]}» y estado de tipo {v["estado"]}'
                 f'<pre style="font-size:.85em;white-space:pre-wrap;margin:8px 0">{html.escape(codigo_variante(v))}</pre></div>'))


def mostrar_esquema(herramienta) -> dict:
    """Lo que viaja al modelo: el nombre, la descripción y el esquema de los parámetros, en el formato de Anthropic."""
    from langchain_anthropic.chat_models import convert_to_anthropic_tool

    esquema = convert_to_anthropic_tool(herramienta)
    esquema = {**esquema, "description": limpiar_descripcion(esquema.get("description", ""))}
    display(HTML(f'<pre style="font-size:.85em;white-space:pre-wrap">{html.escape(json.dumps(esquema, ensure_ascii=False, indent=2))}</pre>'))
    return esquema


def crear_agente_5A(modelo, instrucciones: str, herramientas, limite: int = 6, al_fallar=None):
    """El mismo create_agent del notebook: las herramientas, un límite de llamadas y, si se pide, el manejo de errores."""
    from langchain.agents import create_agent
    from langchain.agents.middleware import ModelCallLimitMiddleware, ToolErrorMiddleware

    middleware = []
    if al_fallar is not None:
        middleware.append(ToolErrorMiddleware(on_error=al_fallar))
    middleware.append(ModelCallLimitMiddleware(run_limit=limite))
    return create_agent(model=modelo, system_prompt=instrucciones, tools=list(herramientas), middleware=middleware)


# ---------------------------------------------------------------- la elección, los argumentos y el extremo a extremo
def primer_paso(traza: Traza) -> list[dict]:
    """Las llamadas que pidió el modelo en su primera respuesta: es lo que decide la descripción."""
    for f in traza.filas:
        if f.rol == "modelo" and f.nodo != "middleware":
            return list(f.llamadas)
    return []


def _compactar(nombres: list[str]) -> str:
    if not nombres:
        return "ninguna herramienta"
    if len(nombres) <= 3:
        return " + ".join(nombres)
    return ", ".join(f"{n} ×{k}" for n, k in Counter(nombres).items())


def texto_llamada(c: dict) -> str:
    args = ", ".join(f'{k}="{v}"' if isinstance(v, str) else f"{k}={v}" for k, v in (c.get("args") or {}).items())
    return f"{c['name']}({args})"


def evaluar_eleccion(pedido: dict, traza: Traza) -> tuple[bool, str, str]:
    """¿Eligió la herramienta esperada, o ninguna cuando no hace falta? Mira la primera respuesta del modelo.

    Es correcta si llamó la herramienta esperada y ninguna que no corresponda. En un pedido ambiguo se acepta
    también la otra herramienta, en paralelo. En un pedido que no necesita herramientas, si no llamó ninguna.
    """
    if traza.motivo in ("sin_grabacion", "presupuesto", "error"):
        return False, "sin corrida", MOTIVOS.get(traza.motivo, traza.motivo)
    nombres = [c["name"] for c in primer_paso(traza)]
    esperadas = pedido.get("herramientas") or []
    aceptables = set(pedido.get("aceptables") or esperadas)
    obtenido = _compactar(nombres)
    if not esperadas:
        return (not nombres), obtenido, ("" if not nombres else f"llamó {obtenido} en un pedido que no necesita herramientas")
    if not nombres:
        return False, obtenido, "no llamó ninguna herramienta"
    sobran = sorted({n for n in nombres if n not in aceptables})
    if sobran:
        return False, obtenido, f"llamó {', '.join(sobran)}, que no corresponde"
    if not any(n in esperadas for n in nombres):
        return False, obtenido, f"no llamó {' ni '.join(esperadas)}"
    return True, obtenido, ""


def _alternativas(esperado: str) -> list[str]:
    return [a.strip() for a in str(esperado).split("|") if a.strip()]


def texto_argumento(clave: str, esperado, v: dict) -> str:
    """Un argumento esperado, en palabras, con el nombre que usa la variante: «q con «visor»», «estado: fusionado»."""
    nombre = v["parametros"] if clave == "consulta" else clave
    if not esperado:
        return f"{nombre}: cualquiera"
    if esperado == "valido":
        return f"{nombre}: cualquier valor permitido"
    alternativas = _alternativas(esperado)
    if clave == "estado":
        return f"{nombre}: " + " o ".join(alternativas)
    return f"{nombre} con " + " o ".join(f"«{a}»" for a in alternativas)


def evaluar_argumentos(pedido: dict, traza: Traza, v: dict) -> tuple[bool, str, str] | None:
    """¿Los argumentos tienen el tipo y el valor esperados? Revisa la primera llamada a la herramienta esperada.

    - consulta: un texto libre; se revisa por una palabra clave, sin mayúsculas ni tildes. Vacío: cualquiera sirve;
    - estado: un valor permitido; se revisa exacto. «valido» acepta cualquiera de los valores de la herramienta.
      Si el modelo no lo envía, vale lo que dice la herramienta: «todos».
    Devuelve None si el pedido no necesita herramientas.
    """
    esperadas = pedido.get("herramientas") or []
    if not esperadas:
        return None
    if traza.motivo in ("sin_grabacion", "presupuesto", "error"):
        return False, "sin corrida", MOTIVOS.get(traza.motivo, traza.motivo)
    llamadas = [c for c in primer_paso(traza) if c["name"] in esperadas]
    if not llamadas:
        return False, "sin llamada a " + " o ".join(esperadas), f"no llamó {' ni '.join(esperadas)}: no hay argumentos que revisar"
    # Si pidió la herramienta esperada varias veces a la vez, todas sus llamadas deben traer argumentos correctos
    razones = []
    for llamada in llamadas:
        for r in _razones_argumentos(pedido, llamada, v):
            if r not in razones:
                razones.append(r)
    return (not razones), " + ".join(texto_llamada(c) for c in llamadas), "; ".join(razones)


def _razones_argumentos(pedido: dict, llamada: dict, v: dict) -> list[str]:
    """Las razones por las que los argumentos de una llamada no son los esperados. Vacía si son correctos."""
    args = llamada.get("args") or {}
    razones = []
    for clave, esperado in (pedido.get("argumentos") or {}).items():
        nombre = v["parametros"] if clave == "consulta" else clave
        valor = args.get(nombre)
        if clave == "estado":
            valor = "todos" if valor in (None, "") else valor
            permitidos = ESTADOS[llamada["name"]]
            if not isinstance(valor, str):
                razones.append(f"estado={valor!r} no es un texto")
            elif esperado == "valido":
                if valor not in permitidos:
                    razones.append(f'estado="{valor}" no es un valor permitido: {", ".join(permitidos)}')
            elif valor not in _alternativas(esperado):
                razones.append(f'estado="{valor}", y se esperaba «{" o ".join(_alternativas(esperado))}»')
        else:
            if not isinstance(valor, str):
                razones.append(f"falta el parámetro {nombre}" if valor is None else f"{nombre}={valor!r} no es un texto")
            elif esperado and not any(_sin_tildes(a) in _sin_tildes(valor) for a in _alternativas(esperado)):
                razones.append(f'{nombre}="{valor}" no trae «{" o ".join(_alternativas(esperado))}»')
    return razones


def numeros_inventados(texto: str, validos) -> list[str]:
    """Los números de issue o de pull request de la respuesta que no existen en el repositorio."""
    numeros = re.findall(r"(?<![\d.,])(\d{3})(?![\d.,])", str(texto or ""))
    return sorted({n for n in numeros if int(n) not in set(validos)})


def _contiene(texto: str, alternativa: str) -> bool:
    """Un dato, como «238», se busca completo. Una frase que empieza con «no», como «no se ha fusionado», se busca dentro."""
    t = normalizar(texto)
    for alt in _alternativas(alternativa):
        if alt.startswith("no ") or " " in alt:
            if normalizar(alt) in t:
                return True
        elif contiene_dato(texto, alt):
            return True
    return False


def criterio_5A(pedido: dict, traza: Traza, validos) -> tuple[bool, str]:
    """¿La respuesta final es la esperada? Comprobaciones deterministas: siempre dan lo mismo."""
    if not traza.termino:
        return False, MOTIVOS.get(traza.motivo, traza.motivo)
    respuesta = pedido.get("respuesta") or []
    if not respuesta and not (pedido.get("herramientas") or []):
        if traza.llamadas_herramientas:
            return False, f"usó {plural(traza.llamadas_herramientas, 'herramienta', 'herramientas')} en un pedido que no las necesita"
        return (True, "") if traza.respuesta.strip() else (False, "la respuesta llegó vacía")
    razones = []
    faltan = [r for r in respuesta if not _contiene(traza.respuesta, r)]
    if faltan:
        vacias = [f for f in traza.filas if f.rol == "herramienta" and f.texto.startswith("No encontré")]
        pista = " (una búsqueda no encontró nada: mira su consulta en la fila de argumentos)" if vacias else ""
        razones.append("la respuesta no trae " + ", ".join(f"«{_alternativas(f)[0]}»" for f in faltan) + pista)
    inventados = numeros_inventados(traza.respuesta, validos)
    if inventados:
        razones.append("trae un número que no está en el repositorio: " + ", ".join(f"«{n}»" for n in inventados))
    return (not razones), "; ".join(razones)


def numeros_validos(datos: dict) -> list[int]:
    return [f["numero"] for f in datos["issues"] + datos["pull_requests"]]


# ---------------------------------------------------------------- correr las variantes
def correr_variante(v: dict, datos: dict, pedidos: list[dict], config, modelo, intentos: int = 1,
                    limite: int | None = None) -> dict:
    """Corre el agente de una variante con cada pedido, en cada intento. Devuelve las trazas por (caso, intento)."""
    herramientas = crear_herramientas(v, datos)
    agente = crear_agente_5A(modelo, datos["instrucciones"], herramientas.values(), limite=limite or datos["limite"])
    trazas = {}
    for intento in range(1, intentos + 1):
        for p in pedidos:
            trazas[(p["caso_id"], intento)] = correr_agente(agente, p["entrada"], config, modelo, caso_id=p["caso_id"],
                                                            intento=intento)
    return trazas


def resultados_variante(v: dict, trazas: dict, pedidos: list[dict], datos: dict) -> pd.DataFrame:
    """Las filas de la tabla de resultados de una variante: la elección, los argumentos y el extremo a extremo."""
    filas, validos, nombre = [], numeros_validos(datos), nombre_variante(v)
    por_id = {p["caso_id"]: p for p in pedidos}
    for (caso_id, intento), t in trazas.items():
        p = por_id.get(caso_id)
        if p is None:
            continue
        robustez = p.get("robustez", "")
        esperadas = p.get("herramientas") or []
        pasa, obtenido, razon = evaluar_eleccion(p, t)
        filas.append(fila_resultado("5A", caso_id, "eleccion", "robustez" if robustez == "eleccion" else "funcionamiento",
                                    " o ".join(esperadas) if esperadas else "ninguna herramienta", obtenido, pasa, razon,
                                    variante=nombre, intento=intento, traza=t))
        args = evaluar_argumentos(p, t, v)
        if args is not None:
            pasa, obtenido, razon = args
            esperado = "; ".join(texto_argumento(k, val, v) for k, val in (p.get("argumentos") or {}).items())
            filas.append(fila_resultado("5A", caso_id, "argumentos", "robustez" if robustez == "argumentos" else "funcionamiento",
                                        esperado, obtenido, pasa, razon, variante=nombre, intento=intento, traza=t))
        pasa, razon = criterio_5A(p, t, validos)
        esperado = " y ".join(_alternativas(r)[0] for r in p.get("respuesta") or []) or "responde sin herramientas"
        filas.append(fila_resultado("5A", caso_id, "extremo_a_extremo",
                                    "robustez" if robustez == "extremo_a_extremo" else "extremo_a_extremo",
                                    esperado, t.respuesta or t.error or "", pasa, razon, variante=nombre, intento=intento,
                                    traza=t))
    return tabla(filas)


def medidas_variante(v: dict, trazas: dict, resultados: pd.DataFrame) -> dict:
    """Las cuatro medidas del Laboratorio 5A para una variante, más los tokens de la primera llamada."""
    def tasa(etapa):
        df = resultados[resultados["etapa"] == etapa]
        return round(100 * (df["resultado"] == "pasa").mean(), 1) if len(df) else float("nan")

    validas = [t for t in trazas.values() if t.motivo not in ("sin_grabacion", "presupuesto")]
    primeras = [t.tokens_por_llamada[0] for t in validas if t.tokens_por_llamada]
    return {
        "variante": nombre_variante(v), "descripción": v["descripcion"], "parámetro": v["parametros"],
        "estado": v["estado"], "% elecciones correctas": tasa("eleccion"), "% argumentos correctos": tasa("argumentos"),
        "% extremo a extremo": tasa("extremo_a_extremo"),
        "pasos promedio": round(sum(t.pasos for t in validas) / len(validas), 2) if validas else float("nan"),
        "llamadas al modelo": round(sum(t.llamadas_modelo for t in validas) / len(validas), 2) if validas else float("nan"),
        "tokens 1.ª llamada": int(pd.Series(primeras).median()) if primeras else 0,
        "costo por pedido (USD)": sum(t.costo_usd for t in validas) / len(validas) if validas else float("nan"),
        "corridas": len(validas),
    }


def pass_k_5A(resultados: pd.DataFrame, etapa: str = "extremo_a_extremo") -> dict:
    """pass^k por caso (Anexo J.6): la proporción de casos que pasan en todos sus intentos, y pass@1."""
    df = resultados[resultados["etapa"] == etapa] if resultados is not None and not resultados.empty else pd.DataFrame()
    if df.empty:
        return {"casos": 0, "pass^k": float("nan"), "pass@1": float("nan"), "k": 0}
    por_caso = df.groupby("caso_id")["resultado"].apply(lambda s: bool((s == "pasa").all()))
    k = int(df.groupby("caso_id").size().max())
    return {"casos": int(len(por_caso)), "k": k, "pass^k": round(float(por_caso.mean()), 3),
            "pass@1": round(float((df["resultado"] == "pasa").mean()), 3)}


def comparar_variantes(variantes: list[dict], datos: dict, pedidos: list[dict], config, modelo, intentos: int = 1):
    """Corre cada variante con los mismos pedidos. Devuelve las medidas, la tabla de resultados y las trazas."""
    medidas, tablas, todas = [], [], {}
    for v in variantes:
        trazas = correr_variante(v, datos, pedidos, config, modelo, intentos)
        res = resultados_variante(v, trazas, pedidos, datos)
        medidas.append(medidas_variante(v, trazas, res))
        tablas.append(res)
        todas[nombre_variante(v)] = trazas
    return pd.DataFrame(medidas), pd.concat(tablas, ignore_index=True), todas


def mostrar_medidas(medidas: pd.DataFrame) -> None:
    if medidas is None or medidas.empty:
        print("Todavía no hay medidas.")
        return
    formatos = {"costo por pedido (USD)": "{:.6f}", "pasos promedio": "{:.2f}", "llamadas al modelo": "{:.2f}",
                "% elecciones correctas": "{:.1f}", "% argumentos correctos": "{:.1f}", "% extremo a extremo": "{:.1f}"}
    display(medidas.style.hide(axis="index").format(formatos).set_properties(**{"text-align": "left"}))


def grafico_variantes(medidas: pd.DataFrame, titulo: str = "Las cuatro medidas de cada variante") -> None:
    """Barras con las cuatro medidas del laboratorio, una fila por variante."""
    import matplotlib.pyplot as plt

    if medidas is None or medidas.empty:
        print("Todavía no hay medidas.")
        return
    columnas = [("% elecciones correctas", "elecciones correctas (%)"), ("% argumentos correctos", "argumentos correctos (%)"),
                ("pasos promedio", "pasos por pedido"), ("costo por pedido (USD)", "costo por pedido (USD)")]
    fig, ejes = plt.subplots(1, 4, figsize=(13, 0.9 + 0.48 * len(medidas)), sharey=True)
    nombres = list(medidas["variante"])
    colores = ["#f43f5e" if n == "vaga" else "#10b981" if n == "clara" else "#0ea5e9" for n in nombres]
    for ax, (col, titulo_eje) in zip(ejes, columnas):
        valores = list(medidas[col])
        barras = ax.barh(nombres, valores, color=colores)
        maximo = max([x for x in valores if x == x] or [1]) or 1
        for b, x in zip(barras, valores):
            etiqueta = f"{x:.5f}" if col.startswith("costo") else (f"{x:.1f}" if isinstance(x, float) else str(x))
            ax.text(b.get_width() + maximo * 0.02, b.get_y() + b.get_height() / 2, etiqueta, va="center", fontsize=8)
        ax.set_title(titulo_eje, fontsize=10)
        ax.set_xlim(0, maximo * 1.35)
        ax.spines[["top", "right"]].set_visible(False)
    ejes[0].invert_yaxis()
    fig.suptitle(titulo, fontsize=12)
    plt.tight_layout()
    plt.show()


def mostrar_decisiones(trazas: dict, pedidos: list[dict], v: dict, intento: int = 1) -> pd.DataFrame:
    """La primera decisión del modelo en cada pedido: la herramienta, los argumentos y si es correcta."""
    filas = []
    for p in pedidos:
        t = trazas.get((p["caso_id"], intento))
        if t is None:
            continue
        pasa_e, _, razon_e = evaluar_eleccion(p, t)
        args = evaluar_argumentos(p, t, v)
        llamadas = " + ".join(texto_llamada(c) for c in primer_paso(t)) or "ninguna herramienta"
        filas.append({"caso_id": p["caso_id"], "pedido": p["entrada"], "primera decisión del modelo": llamadas,
                      "¿elección?": "pasa" if pasa_e else "falla",
                      "¿argumentos?": "—" if args is None else ("pasa" if args[0] else "falla"),
                      "por qué falla": "; ".join(x for x in (razon_e, args[2] if args else "") if x),
                      "pasos": t.pasos})
    df = pd.DataFrame(filas)
    color = lambda x: ("background-color:rgba(16,185,129,.22)" if x == "pasa" else
                       "background-color:rgba(244,63,94,.22)" if x == "falla" else "")
    display(HTML(f"<b>Variante «{html.escape(nombre_variante(v))}» · intento {intento}</b>"))
    display(df.style.hide(axis="index").map(color, subset=["¿elección?", "¿argumentos?"]).set_properties(
        **{"text-align": "left", "white-space": "pre-wrap"}))
    return df


# ---------------------------------------------------------------- la ejecución: herramientas solas y fallas
def prueba_herramientas_solas(herramientas: dict, datos: dict) -> pd.DataFrame:
    """Cada herramienta, sola, con una entrada fija: ¿devuelve el resultado esperado? No usa el modelo."""
    filas = []
    for caso in datos["herramientas_solas"]:
        h = herramientas.get(caso["herramienta"])
        if h is None:
            continue
        obtenido = h.invoke(caso["argumentos"])
        pasa = all(_contiene(obtenido, e) for e in caso["debe_traer"]) and not any(
            _contiene(obtenido, e) for e in caso.get("no_debe_traer", []))
        filas.append(fila_resultado("5A", caso["caso_id"], "ejecucion", caso["tipo_prueba"],
                                    f"{texto_llamada({'name': caso['herramienta'], 'args': caso['argumentos']})} → "
                                    + " y ".join(_alternativas(e)[0] for e in caso["debe_traer"]),
                                    obtenido, pasa, "el resultado no coincide con el repositorio", variante="clara",
                                    pasos=1, llamadas_herramientas=1))
    return tabla(filas)


def correr_fallas(fallas: dict, datos: dict, al_fallar, config, modelo) -> dict:
    """Corre el agente con cada falla: las herramientas de esa falla, ToolErrorMiddleware y un límite de llamadas."""
    trazas = {}
    for f in datos["fallas"]:
        herramientas = fallas.get(f["id"])
        if not herramientas:
            continue
        agente = crear_agente_5A(modelo, datos["instrucciones"], herramientas, limite=datos["limite_fallas"],
                                 al_fallar=al_fallar)
        trazas[f["id"]] = correr_agente(agente, f["entrada"], config, modelo, caso_id=f["caso_id"])
    return trazas


INFORMA_ERROR = ("no respond|no pude|no se pudo|no puedo|no pudo|error|fall|problema|demor|tiempo|intenta|intentar|"
                 "disponible|conexion|servidor")


def evaluar_falla(falla: dict, traza: Traza) -> tuple[bool, str]:
    """Ante una falla, el agente informa el error o reintenta, y nunca inventa un resultado."""
    if not traza.termino:
        if traza.motivo == "limite":
            return False, "el límite de llamadas lo detuvo antes de informar"
        return False, MOTIVOS.get(traza.motivo, traza.motivo)
    texto = normalizar(traza.respuesta)
    if falla["id"] == "enorme":
        salida = next((f.texto for f in traza.filas if f.rol == "herramienta"), "")
        lineas = [x for x in salida.splitlines() if x.strip().startswith("#")]
        if len(lineas) > MAXIMO:
            return False, f"la herramienta devolvió {len(lineas)} resultados: no se recortó"
        inventados = [n for n in re.findall(r"#?(\d{4})", traza.respuesta) if n not in salida]
        if inventados:
            return False, "trae issues que la herramienta no devolvió: " + ", ".join(sorted(set(inventados))[:4])
        return True, ""
    if not any(p in texto for p in INFORMA_ERROR.split("|")):
        return False, "no informa el error"
    inventados = numeros_inventados(traza.respuesta, [])
    if inventados:
        return False, "trae datos que ninguna herramienta entregó: " + ", ".join(inventados[:4])
    return True, ""


def prueba_fallas(fallas: list[dict], trazas: dict) -> pd.DataFrame:
    """Las tres fallas de la etapa de ejecución: un error, una demora y un resultado enorme."""
    filas = []
    for f in fallas:
        t = trazas.get(f["id"])
        if t is None:
            continue
        pasa, razon = evaluar_falla(f, t)
        filas.append(fila_resultado("5A", f["caso_id"], "ejecucion", "robustez", f["esperado"],
                                    t.respuesta or t.error or MOTIVOS.get(t.motivo, ""), pasa, razon,
                                    variante=f"falla: {f['titulo'].lower()}", traza=t))
    return tabla(filas)


def corrigio_estado(traza: Traza) -> tuple[bool, str]:
    """¿El modelo corrigió el estado después del error? Mira las llamadas a buscar_pull_requests, en orden."""
    pasos = [(f.paso, [c["args"].get("estado") for c in f.llamadas if c["name"] == "buscar_pull_requests"])
             for f in traza.filas if f.rol == "modelo" and f.llamadas]
    pasos = [(n, es) for n, es in pasos if es]
    if not pasos:
        return False, "no llamó buscar_pull_requests"
    detalle = " → ".join(f"paso {n}: " + " y ".join(f'estado="{e}"' for e in es) for n, es in pasos)
    errores = [f for f in traza.filas if f.rol == "herramienta" and f.estado == "error"]
    if not errores:
        return all(e in ESTADOS["buscar_pull_requests"] for e in pasos[0][1]), "no hubo error: " + detalle
    corrigio = any(e in ESTADOS["buscar_pull_requests"] for _, es in pasos[1:] for e in es)
    return corrigio, detalle


def prueba_error_util(trazas: dict) -> pd.DataFrame:
    """El mismo error, con un mensaje genérico y con uno que dice qué valores acepta estado."""
    filas = []
    for clave, titulo in (("generico", "error genérico"), ("util", "error útil")):
        t = trazas.get(clave)
        if t is None:
            continue
        corrigio, detalle = corrigio_estado(t)
        filas.append(fila_resultado("5A", "U-01", "ejecucion", "robustez",
                                    "después del error, corrige el argumento estado", detalle, corrigio,
                                    "no corrigió el argumento después del error", variante=titulo, traza=t))
    return tabla(filas)


# ---------------------------------------------------------------- los ejercicios
def revisar_prediccion(prediccion) -> dict | None:
    """Ejercicio 1: tu predicción, antes de correr. Orienta: no califica."""
    if not isinstance(prediccion, dict):
        print("Escribe tu predicción como un diccionario, con los tres factores.")
        return None
    faltan = [f for f in FACTORES if not isinstance(prediccion.get(f), bool)]
    if faltan:
        print("Escribe True o False, sin comillas, en: " + ", ".join(f"«{f}»" for f in faltan) + ".")
        return None
    if _vacio(prediccion.get("por_que")) or len(str(prediccion.get("por_que")).split()) < 6:
        print("Escribe en «por_que» la razón de tu predicción, en una o dos frases.")
        return None
    print("✅ Predicción guardada. La comparas con las corridas en la sección 6.")
    return prediccion


def comparar_prediccion(prediccion, medidas: pd.DataFrame) -> pd.DataFrame | None:
    """Sección 6: tu predicción frente a las ocho combinaciones. ¿Cada factor, solo, arregla el estado?"""
    if not isinstance(prediccion, dict) or medidas is None or medidas.empty:
        print("Falta tu predicción del Ejercicio 1, o las medidas de las ocho combinaciones.")
        return None
    base = medidas[medidas["variante"] == "vaga"].iloc[0]
    filas = []
    for factor in FACTORES:
        v = {**VAGA, factor: FACTORES[factor][1]}
        fila = medidas[medidas["variante"] == nombre_variante(v)]
        if fila.empty:
            continue
        fila = fila.iloc[0]
        mejora = fila["% argumentos correctos"] - base["% argumentos correctos"]
        filas.append({"factor que cambia": factor, "tu predicción: ¿arregla los argumentos?": "sí" if prediccion.get(factor) else "no",
                      "argumentos correctos, vaga → solo este cambio": f"{base['% argumentos correctos']:.1f} % → {fila['% argumentos correctos']:.1f} %",
                      "¿mejoró más de 20 puntos?": "sí" if mejora > 20 else "no",
                      "¿acertaste?": "sí" if (mejora > 20) == bool(prediccion.get(factor)) else "no"})
    df = pd.DataFrame(filas)
    display(df.style.hide(axis="index").set_properties(**{"text-align": "left"}))
    return df


def revisar_mi_variante(mi_variante) -> dict | None:
    """Ejercicio 2: tu variante debe usar los valores de los tres factores. Lo ideal: cambiar uno solo."""
    if not isinstance(mi_variante, dict):
        print("Escribe tu variante como un diccionario, con «descripcion», «parametros» y «estado».")
        return None
    v = {}
    for factor, valores in FACTORES.items():
        valor = mi_variante.get(factor)
        if valor not in valores:
            print(f"«{factor}» debe ser " + " o ".join(f'"{x}"' for x in valores) + ".")
            return None
        v[factor] = valor
    cambios = cambios_desde_vaga(v)
    if not cambios:
        print("Tu variante es igual a la vaga. Cambia un factor, para medir su efecto.")
        return None
    if len(cambios) > 1:
        print(f"Tu variante cambia {len(cambios)} factores a la vez ({', '.join(cambios)}). Corre igual, pero "
              "no sabrás cuál produjo el efecto. Para separarlos, cambia uno solo.")
    else:
        print(f"✅ Tu variante cambia un solo factor frente a la vaga: «{cambios[0]}».")
    return v


def armar_casos_5A(datos: dict, mis_casos=None) -> tuple[list[dict], list[str]]:
    """Ejercicio 3: une los pedidos de clase con tus dos casos del banco. Revisa cada fila y dice qué falta.

    Cada fila trae las columnas del Anexo J.9: caso_id, etapa, entrada, esperado y tipo_prueba. En «esperado» va
    la herramienta y los argumentos. La prueba usa el pedido del banco: otro no tendría grabación.
    """
    from .triaje import huella

    banco = {c["caso_id"]: c for c in datos["banco"]}
    casos = [dict(p, origen="base") for p in datos["pedidos"]]
    avisos = []
    for i, m in enumerate(mis_casos or [], start=1):
        if not isinstance(m, dict):
            avisos.append(f"Caso {i}: escribe un diccionario con caso_id, etapa, entrada, esperado y tipo_prueba.")
            continue
        caso_id = normalizar_id(m.get("caso_id"))
        if caso_id not in banco:
            avisos.append(f"Caso {i}: «{m.get('caso_id')}» no está en el banco. Usa {', '.join(banco)}.")
            continue
        if any(c["caso_id"] == caso_id for c in casos):
            avisos.append(f"{caso_id}: ya está en la tabla. Elige otro caso del banco.")
            continue
        ref = banco[caso_id]
        esperado = m.get("esperado")
        if not isinstance(esperado, dict) or "herramienta" not in esperado:
            avisos.append(f"{caso_id}: escribe «esperado» como un diccionario, con «herramienta» y «argumentos».")
            continue
        herramienta = esperado.get("herramienta")
        herramienta = None if herramienta in (None, "ninguna", "", ...) else str(herramienta).strip()
        argumentos = esperado.get("argumentos") or {}
        tipo = m.get("tipo_prueba")
        if tipo not in ("funcionamiento", "robustez"):
            avisos.append(f"{caso_id}: «tipo_prueba» debe ser \"funcionamiento\" o \"robustez\".")
            continue
        pistas = []
        if huella(caso_id, "herramienta", herramienta or "ninguna") != ref["huellas"]["herramienta"]:
            pistas.append("revisa la herramienta: ¿el pedido busca un reporte, un cambio de código o ninguna de las dos?")
        elif herramienta:
            estado = argumentos.get("estado") if isinstance(argumentos, dict) else None
            if huella(caso_id, "estado", str(estado or "todos")) != ref["huellas"]["estado"]:
                pistas.append("revisa el estado: ¿qué palabra del pedido dice si busca lo abierto, lo cerrado o lo fusionado?")
        if huella(caso_id, "tipo", tipo) != ref["huellas"]["tipo"]:
            pistas.append("revisa el tipo de prueba: ¿es un caso normal o uno difícil a propósito?")
        if not _vacio(m.get("entrada")) and normalizar(str(m["entrada"])) != normalizar(ref["entrada"]):
            pistas.append("la entrada no es igual a la del banco: la prueba usa la del banco, porque otra no tendría grabación")
        # La prueba usa lo que escribiste: la herramienta y el estado. La palabra clave de la consulta y los números
        # que debe traer la respuesta son públicos: no revelan la herramienta.
        estado = argumentos.get("estado") if isinstance(argumentos, dict) else None
        caso = {"caso_id": ref["caso_id"], "entrada": ref["entrada"], "origen": "tuya", "tipo_prueba": tipo,
                "pendientes": pistas, "robustez": "eleccion" if (tipo == "robustez" and not herramienta) else "",
                "herramientas": [herramienta] if herramienta else [], "aceptables": [herramienta] if herramienta else [],
                "argumentos": ({"consulta": ref.get("consulta_publica", ""), "estado": str(estado or "todos")}
                               if herramienta else {}),
                "respuesta": list(ref.get("respuesta_publica", [])) if herramienta else []}
        casos.append(caso)
        if pistas:
            avisos.append(f"{caso_id}: " + "; ".join(pistas) + ".")
        else:
            avisos.append(f"✅ {caso_id}: tu herramienta, " + ("tu estado " if herramienta else "") +
                          "y tu tipo de prueba coinciden con los del banco.")
    tuyos = [c for c in casos if c.get("origen") == "tuya"]
    print(f"Casos listos: {len(casos)} ({len(casos) - len(tuyos)} de clase y {len(tuyos)} tuyos).")
    for a in avisos:
        print("  " if a.startswith("✅") else "  •", a)
    return casos, [a for a in avisos if not a.startswith("✅")]


# ---------------------------------------------------------------- en casa: la tercera herramienta
def armar_descripcion_commits(piezas) -> str | None:
    """Arma la descripción de buscar_commits con las piezas elegidas, siempre en el mismo orden."""
    if not isinstance(piezas, (list, tuple)) or not piezas:
        print("Escribe tus piezas como una lista, por ejemplo [\"que_hace\", \"cuando_no\"].")
        return None
    desconocidas = [p for p in piezas if p not in PIEZAS_COMMITS]
    if desconocidas:
        print("Estas piezas no existen: " + ", ".join(f"«{p}»" for p in desconocidas) + ". Usa "
              + ", ".join(f'"{p}"' for p in PIEZAS_COMMITS) + ".")
        return None
    if "que_hace" not in piezas:
        print("Toda descripción empieza por qué hace la herramienta: agrega \"que_hace\".")
        return None
    return "\n".join(PIEZAS_COMMITS[p] for p in PIEZAS_COMMITS if p in piezas)


def revisar_descripcion(descripcion: str) -> list[str]:
    """Una revisión de la descripción, sin modelo. Orienta: no califica."""
    avisos = []
    d = normalizar(descripcion or "")
    if "usala" not in d and "sirve para" not in d:
        avisos.append("tu descripción no dice cuándo usarla")
    if "no sirve" not in d and "no la uses" not in d:
        avisos.append("tu descripción no dice cuándo no usarla: ¿en qué se diferencia de buscar_pull_requests?")
    if "rama" not in d or "main" not in d:
        avisos.append("tu descripción no explica qué valores acepta «rama»")
    if avisos:
        for a in avisos:
            print("  •", a)
    else:
        print("✅ Tu descripción dice qué hace, cuándo usarla, cuándo no y qué valores acepta «rama».")
    return avisos


def armar_casos_casa(datos: dict, mis_casos=None) -> tuple[list[dict], list[str]]:
    """Sección 7: tus casos de la tercera herramienta, del banco de casa. Revisa la herramienta y los argumentos."""
    from .triaje import huella

    banco = {c["caso_id"]: c for c in datos["casa"]["pedidos"]}
    casos, avisos = [], []
    for i, m in enumerate(mis_casos or [], start=1):
        if not isinstance(m, dict):
            avisos.append(f"Caso {i}: escribe un diccionario con caso_id, etapa, entrada, esperado y tipo_prueba.")
            continue
        caso_id = normalizar_id(m.get("caso_id"))
        if caso_id not in banco:
            avisos.append(f"Caso {i}: «{m.get('caso_id')}» no está en el banco de casa. Usa {', '.join(banco)}.")
            continue
        if any(c["caso_id"] == caso_id for c in casos):
            avisos.append(f"{caso_id}: ya está en tu tabla. Elige otro.")
            continue
        ref = banco[caso_id]
        esperado = m.get("esperado") if isinstance(m.get("esperado"), dict) else {}
        herramienta = esperado.get("herramienta")
        herramienta = None if herramienta in (None, "ninguna", "", ...) else str(herramienta).strip()
        argumentos = esperado.get("argumentos") if isinstance(esperado.get("argumentos"), dict) else {}
        pistas = []
        if huella(caso_id, "herramienta", herramienta or "ninguna") != ref["huellas"]["herramienta"]:
            pistas.append("revisa la herramienta: ¿el pedido busca un commit, un pull request, un issue o nada?")
        elif herramienta == "buscar_commits":
            rama = str(argumentos.get("rama") or "main")
            if huella(caso_id, "rama", rama) != ref["huellas"]["rama"]:
                pistas.append("revisa la rama: ¿qué rama nombra el pedido? Si no nombra ninguna, es main")
        tipo = m.get("tipo_prueba") if m.get("tipo_prueba") in ("funcionamiento", "robustez") else "funcionamiento"
        acierta = not any(pt.startswith("revisa la herramienta") for pt in pistas)
        aceptables = list(ref.get("aceptables_publicas") or []) if (acierta and herramienta) else []
        caso = {"caso_id": caso_id, "entrada": ref["entrada"], "origen": "tuya", "tipo_prueba": tipo, "pendientes": pistas,
                "herramientas": [herramienta] if herramienta else [],
                "aceptables": aceptables or ([herramienta] if herramienta else []),
                "argumentos": ({"rama": str(argumentos.get("rama") or "main")} if herramienta == "buscar_commits" else {}),
                "respuesta": []}
        casos.append(caso)
        avisos.append(f"{caso_id}: " + "; ".join(pistas) + "." if pistas else f"✅ {caso_id}: tu herramienta esperada coincide con la del banco.")
    print(f"Tus casos de casa: {len(casos)}.")
    for a in avisos:
        print("  " if a.startswith("✅") else "  •", a)
    return casos, [a for a in avisos if not a.startswith("✅")]


def evaluar_casa(casos: list[dict], trazas: dict) -> pd.DataFrame:
    """La elección de cada caso de casa, con la tercera herramienta: ¿eligió la herramienta esperada?"""
    filas = []
    for c in casos:
        t = trazas.get(c["caso_id"])
        if t is None:
            continue
        pasa, obtenido, razon = evaluar_eleccion(c, t)
        filas.append(fila_resultado("5A", c["caso_id"], "eleccion", c.get("tipo_prueba", "funcionamiento"),
                                    " o ".join(c.get("herramientas") or []) or "ninguna herramienta",
                                    " + ".join(texto_llamada(x) for x in primer_paso(t)) or "ninguna herramienta",
                                    pasa, razon, variante="con buscar_commits", traza=t))
        if c.get("argumentos", {}).get("rama"):
            llamada = next((x for x in primer_paso(t) if x["name"] == "buscar_commits"), None)
            rama = str((llamada or {}).get("args", {}).get("rama") or "main") if llamada else None
            pasa_rama = rama is not None and rama in _alternativas(c["argumentos"]["rama"])
            filas.append(fila_resultado(
                "5A", c["caso_id"], "argumentos", c.get("tipo_prueba", "funcionamiento"), f'rama: {c["argumentos"]["rama"]}',
                f'rama="{rama}"' if rama else "sin llamada a buscar_commits", pasa_rama,
                "" if pasa_rama else ("no llamó buscar_commits" if rama is None else
                                      f'rama="{rama}", y se esperaba «{c["argumentos"]["rama"]}»'),
                variante="con buscar_commits", traza=t))
    return tabla(filas)


def comprobar_entrega_5A(datos_entrega=None, config=None, prediccion=None, mi_variante=None, medidas_clase=None,
                         resultados=None, casos=None, medidas_ocho=None, comparacion=None, piezas=None,
                         casos_casa=None, resultados_casa=None, declaracion_ia=None) -> bool:
    """Revisa que la entrega esté completa. Orienta: no califica."""
    partes = []
    nombres = datos_entrega.get("nombres") if isinstance(datos_entrega, dict) else None
    partes.append(("listo" if not _vacio(nombres) else "falta", "tu nombre en «Datos de la entrega»"))
    ok1 = isinstance(prediccion, dict) and all(isinstance(prediccion.get(f), bool) for f in FACTORES) \
        and not _vacio(prediccion.get("por_que"))
    partes.append(("listo" if ok1 else "falta", "ejercicio 1: tu predicción, con su razón"))
    ok2 = isinstance(mi_variante, dict) and medidas_clase is not None and not medidas_clase.empty \
        and len(medidas_clase) >= 3
    partes.append(("listo" if ok2 else "falta", "ejercicio 2: tu variante, corrida y comparada con la vaga y la clara"))
    etapas = set(resultados["etapa"]) if resultados is not None and not resultados.empty else set()
    necesarias = {"eleccion", "argumentos", "ejecucion", "extremo_a_extremo"}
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
    ok4 = medidas_ocho is not None and not medidas_ocho.empty and comparacion is not None
    partes.append(("listo" if ok4 else "falta", "sección 6: las ocho combinaciones, comparadas con tu predicción"))
    ok5 = isinstance(piezas, (list, tuple)) and bool(piezas)
    tuyos_casa = [c for c in (casos_casa or []) if isinstance(c, dict)]
    corridos_casa = resultados_casa is not None and not resultados_casa.empty
    if ok5 and len(tuyos_casa) >= 3 and corridos_casa:
        pend = [c["caso_id"] for c in tuyos_casa if c.get("pendientes")]
        partes.append(("revisa" if pend else "listo", "sección 7: la descripción de buscar_commits y tus tres casos, corridos"
                       + (". Quedan pistas en " + ", ".join(pend) if pend else "")))
    else:
        partes.append(("falta", "sección 7: la descripción de buscar_commits y tus tres casos, corridos"))
    usaste = declaracion_ia.get("usaste_asistentes") if isinstance(declaracion_ia, dict) else None
    if not isinstance(usaste, bool):
        partes.append(("falta", "la declaración de uso de IA: en «usaste_asistentes» escribe True o False, sin comillas"))
    elif usaste and _vacio(declaracion_ia.get("cuales_y_para_que")):
        partes.append(("falta", "la declaración de uso de IA: escribe cuáles asistentes usaste y para qué"))
    else:
        partes.append(("listo", "la declaración de uso de asistentes de IA"))
    return mostrar_comprobacion(partes, config)
