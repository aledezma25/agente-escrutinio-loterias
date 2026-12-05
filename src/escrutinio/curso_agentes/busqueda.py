"""La búsqueda que publican los laboratorios 6A y 6B para la capa 5: BM25 en Python, sin clave.

Es la misma búsqueda de las diapositivas del bloque 6.2 (Sesion 6/ejemplos/conocimiento_s6.py). BM25 es una búsqueda
por palabras: puntúa cada fragmento por las palabras que comparte con la consulta (Robertson y Zaragoza, 2009). Corre
en tu computador, sin embeddings y sin clave. El chunking, los embeddings y el re-ranking son de otra asignatura del
programa: aquí cada fragmento es un párrafo, y eso basta para la capa 5.

Solo usa la biblioteca estándar de Python. La única excepción es probar_recuperacion, que devuelve una tabla de pandas.

Cómo la usa tu grupo, en su proyecto (este archivo se puede copiar solo: no importa nada del curso):
    from pathlib import Path
    from langchain.tools import tool
    from busqueda import indexar_carpeta, formato, probar_recuperacion

    indice = indexar_carpeta(Path(__file__).parent / "mis_documentos")   # junto a tu script; en un notebook, "mis_documentos"
    print(formato(indice.buscar("¿cuánto dura un token?", k=3), con_puntaje=True))

    @tool
    def buscar_documentos(consulta: str) -> str:
        '''Busca en los documentos de <tu proyecto>. Devuelve los fragmentos más parecidos, con su documento.'''
        return formato(indice.buscar(consulta, k=3))

    print(buscar_documentos.invoke({"consulta": "¿cuánto dura un token?"}))   # la herramienta, sin el modelo

    casos = [{"caso_id": "D01", "entrada": "una pregunta de tu proyecto", "esperado": "un_documento.md"},
             {"caso_id": "D02", "entrada": "una pregunta con un choque", "esperado": "viejo.md y nuevo.md"},
             {"caso_id": "D03", "entrada": "una pregunta sin respuesta", "esperado": "ninguno"}]
    print(probar_recuperacion(indice, casos, k=3).to_string(index=False))

Cómo escribir los documentos:
- .md o .txt, en UTF-8. Cada párrafo es un fragmento: sepáralos con una línea en blanco. Si un documento no tiene
  ninguna línea en blanco, como un .txt exportado de Word, cada línea es un párrafo.
- Las líneas de título, las que empiezan con #, no se indexan. El párrafo que las sigue sí, aunque vaya pegado.
- Si un dato depende de la versión o del año, escríbelo en el mismo párrafo, no solo en el título o en el nombre.
- BM25 compara palabras exactas, sin tildes ni mayúsculas. «sábado» no encuentra «sábados», ni «pedir» encuentra
  «piden». Tampoco encuentra sinónimos. Prueba varias formas de cada pregunta.

Tus documentos deben ser sintéticos o anonimizados: nada de datos personales (Anexo C.7 del curso).
"""
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path

# Palabras que no ayudan a buscar: se quitan de la consulta y de los fragmentos
PALABRAS_VACIAS = set("""a al algo como con cual cuales cuando cuanta cuanto cuantas cuantos de del desde donde el ella en entre
es esa ese eso esta este esto hay la las lo los mas me mi muy no nos o para pero por puede pueden que se sea si sin
sobre son su sus te tiene tu un una unas uno unos y ya""".split())


def palabras(texto: str) -> list[str]:
    """Las palabras de un texto: en minúsculas, sin tildes y sin palabras vacías. «Álbumes» queda «albumes»."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", str(texto).lower()) if unicodedata.category(c) != "Mn")
    return [p for p in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)?", sin_tildes) if p not in PALABRAS_VACIAS]


_LINEA_EN_BLANCO = re.compile(r"\n[ \t]*\n")


def fragmentar(nombre: str, texto: str) -> list[dict]:
    """Cada párrafo de un documento es un fragmento. Los párrafos se separan con una línea en blanco.

    Las líneas de título (las que empiezan con #) no entran, pero el párrafo pegado a un título sí. Si el documento no
    tiene ninguna línea en blanco, como un .txt exportado de Word, cada línea es un párrafo.
    """
    texto = str(texto).replace("\r\n", "\n")
    bloques = _LINEA_EN_BLANCO.split(texto) if _LINEA_EN_BLANCO.search(texto) else texto.split("\n")
    parrafos = []
    for bloque in bloques:
        lineas = [x.strip() for x in bloque.split("\n") if x.strip() and not x.strip().startswith("#")]
        if lineas:
            parrafos.append(" ".join(lineas))
    return [{"id": f"{nombre}#{i}", "documento": nombre, "texto": p} for i, p in enumerate(parrafos, 1)]


class Indice:
    """Okapi BM25 (Robertson y Zaragoza, 2009), con k1 = 1.5 y b = 0.75: los valores de las diapositivas."""

    def __init__(self, fragmentos: list[dict], k1: float = 1.5, b: float = 0.75):
        if not fragmentos:
            raise ValueError("El índice no tiene fragmentos: revisa que la carpeta traiga documentos .md o .txt.")
        self.fragmentos, self.k1, self.b = fragmentos, k1, b
        self.tf = [Counter(palabras(x["texto"])) for x in fragmentos]
        self.largo = [sum(t.values()) for t in self.tf]
        self.promedio = sum(self.largo) / len(self.largo)
        n = len(fragmentos)
        df = Counter(p for t in self.tf for p in t)
        self.idf = {p: math.log((n - f + 0.5) / (f + 0.5) + 1) for p, f in df.items()}

    @property
    def documentos(self) -> list[str]:
        return sorted({x["documento"] for x in self.fragmentos})

    def puntajes(self, consulta: str) -> list[float]:
        q = palabras(consulta)
        salida = []
        for i, tf in enumerate(self.tf):
            s = 0.0
            for p in q:
                if p in tf:
                    f = tf[p]
                    s += self.idf[p] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.largo[i] / self.promedio))
            salida.append(s)
        return salida

    def buscar(self, consulta: str, k: int = 3) -> list[dict]:
        """Los k fragmentos más parecidos a la consulta, del más al menos parecido. Los que no comparten palabras no salen."""
        puntajes = self.puntajes(consulta)
        orden = sorted(range(len(self.fragmentos)), key=lambda i: -puntajes[i])
        return [{**self.fragmentos[i], "puntaje": round(puntajes[i], 3)} for i in orden[:k] if puntajes[i] > 0]

    def contar(self, consulta: str) -> int:
        """Cuántos fragmentos comparten alguna palabra con la consulta."""
        return sum(1 for s in self.puntajes(consulta) if s > 0)


def indice_de_documentos(documentos: dict) -> Indice:
    """Un índice con los documentos de un diccionario {nombre: texto}."""
    return Indice([f for nombre, texto in documentos.items() for f in fragmentar(nombre, texto)])


def indexar_carpeta(carpeta, extensiones=(".md", ".txt"), max_palabras: int = 200) -> Indice:
    """Un índice con cada documento .md o .txt de una carpeta. Cada párrafo es un fragmento.

    Avisa lo que no pudo leer: las subcarpetas, los archivos de otro tipo (PDF, Word), los que no están en UTF-8 y los
    párrafos de más de max_palabras palabras, que conviene partir.
    """
    carpeta = Path(carpeta)
    if not carpeta.is_dir():
        raise FileNotFoundError(
            f"No encuentro la carpeta «{carpeta.resolve()}». Una ruta relativa se lee desde la carpeta donde corre "
            f"Python, que ahora es «{Path.cwd()}». Revisa la ruta, o crea la carpeta con tus documentos .md o .txt.")
    tipos = " o ".join(extensiones)
    documentos, avisos = {}, []
    for archivo in sorted(carpeta.iterdir()):
        if archivo.name.startswith("."):
            continue
        if archivo.is_dir():
            avisos.append(f"no leí la subcarpeta «{archivo.name}»: pon sus documentos en «{carpeta.name}»")
        elif archivo.suffix.lower() not in extensiones:
            avisos.append(f"no leí «{archivo.name}»: solo leo documentos {tipos}. Guárdalo como texto")
        else:
            try:
                documentos[archivo.name] = archivo.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                documentos[archivo.name] = archivo.read_text(encoding="cp1252", errors="replace")
                avisos.append(f"«{archivo.name}» no está en UTF-8: lo leí como Windows-1252. Si ves letras raras, "
                              "guárdalo en UTF-8")
    if not documentos:
        raise ValueError(f"La carpeta «{carpeta.resolve()}» no tiene documentos {tipos}."
                         + (" También: " + "; ".join(avisos) + "." if avisos else ""))
    for nombre, texto in documentos.items():
        partes = fragmentar(nombre, texto)
        largos = [f for f in partes if len(f["texto"].split()) > max_palabras]
        if not partes:
            avisos.append(f"«{nombre}» no tiene párrafos: ¿solo trae títulos?")
        elif largos:
            avisos.append(f"«{nombre}» tiene {len(largos)} párrafo(s) de más de {max_palabras} palabras. "
                          "Sepáralos con líneas en blanco: un fragmento largo pesa menos en BM25")
    for aviso in avisos:
        print(f"Aviso: {aviso}.")
    return indice_de_documentos(documentos)


def formato(resultados: list[dict], total: int | None = None, con_puntaje: bool = False) -> str:
    """Los fragmentos como texto para el modelo: cada uno con su documento entre corchetes, para poder citarlo.

    Con total, avisa cuántos fragmentos había, como la búsqueda limitada del Laboratorio 6A. Con con_puntaje=True,
    muestra el puntaje BM25 de cada fragmento: sirve para revisar la búsqueda, no para el modelo.
    """
    if not resultados:
        return "No encontré fragmentos sobre esa consulta."
    texto = "\n".join(f"[{r['documento']}] " + (f"({r['puntaje']:.2f}) " if con_puntaje else "") + r["texto"]
                       for r in resultados)
    if total is not None and total > len(resultados):
        texto += f"\nMostrando {len(resultados)} de {total} fragmentos con alguna palabra de la consulta."
    return texto


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(texto).lower()) if unicodedata.category(c) != "Mn")


def _esperados(esperado) -> tuple[list[str], bool]:
    """Los documentos esperados y si basta uno. «a.md o b.md»: basta uno. «a.md y b.md», «a.md; b.md» o una lista:
    deben llegar todos, como en un choque entre dos documentos."""
    if isinstance(esperado, (list, tuple, set)):
        return [str(x).strip() for x in esperado if str(x).strip()], False
    texto = str(esperado or "").strip()
    if re.search(r"\s+o\s+", texto):
        return [x.strip() for x in re.split(r"\s+o\s+", texto) if x.strip()], True
    return [x.strip() for x in re.split(r";|,|\s+y\s+", texto) if x.strip()], False


def probar_recuperacion(indice: Indice, casos: list[dict], k: int = 3):
    """La prueba de la recuperación, sin modelo: ¿el documento esperado está entre los k fragmentos recuperados?

    Cada caso trae «caso_id», «entrada» (la pregunta) y «esperado» (el documento). También acepta «pregunta» y
    «documento», las claves del banco del Laboratorio 6B.
    - Con dos documentos, como «viejo.md y nuevo.md», deben llegar los dos. Con «a.md o b.md», basta uno.
    - Con «ninguno», la recuperación no aplica: no hay documento que traer. La abstención la prueba el modelo.
    - Con «dato» (opcional), el fragmento que llega debe traer ese texto, no solo su documento. Varios, con «;».
    Corre sin clave, con cualquier pregunta. Devuelve una tabla con «pasa», «falla» o «no aplica», y su razón.
    """
    import pandas as pd

    filas = []
    for c in casos:
        entrada = str(c.get("entrada") or c.get("pregunta") or "").strip()
        esperado = c.get("esperado", c.get("documento"))
        documentos, basta_uno = _esperados(esperado)
        fila = {"caso_id": c.get("caso_id", ""), "pregunta": entrada,
                "esperado": esperado if isinstance(esperado, str) and esperado.strip() else (
                    " y ".join(documentos) if documentos else "ninguno")}
        if not entrada:
            filas.append({**fila, "recuperados": "", "resultado": "falla",
                          "razon_fallo": "falta la pregunta: escríbela en la clave «entrada»"})
            continue
        resultados = indice.buscar(entrada, k)
        recuperados = [r["documento"] for r in resultados]
        if not documentos or [d.lower() for d in documentos] in (["ninguno"], ["none"]):
            resultado, razon = "no aplica", "sin documento esperado: la abstención la prueba el modelo"
        else:
            faltan = [d for d in documentos if d not in recuperados]
            pasa = len(faltan) < len(documentos) if basta_uno else not faltan
            datos = [x.strip() for x in str(c.get("dato") or "").split(";") if x.strip()]
            texto = _sin_tildes(" ".join(r["texto"] for r in resultados))
            sin_dato = [x for x in datos if _sin_tildes(x) not in texto]
            if not pasa:
                n = len(recuperados)
                de = ", ".join(sorted(set(recuperados)))
                origen = ("la búsqueda no trajo fragmentos" if n == 0 else
                          f"el único fragmento viene de {de}" if n == 1 else f"los {n} fragmentos vienen de {de}")
                razon = (f"faltó {', '.join(faltan)}: " if len(documentos) > 1 and not basta_uno else "") + origen
                resultado = "falla"
            elif sin_dato:
                resultado = "falla"
                razon = f"llegó el documento, pero no el párrafo con «{'», «'.join(sin_dato)}»"
            else:
                resultado, razon = "pasa", ""
        filas.append({**fila, "recuperados": ", ".join(recuperados) or "(nada)", "resultado": resultado,
                      "razon_fallo": razon})
    return pd.DataFrame(filas)
