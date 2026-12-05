"""Los prompts del nodo C (extracción por fuente) y sus tres variantes de la capa 2 (sección 11.2).

Se arman con ChatPromptTemplate. El esquema 8.2 queda fijo y el mensaje del usuario es el mismo en las tres variantes:
solo cambia el mensaje de sistema, una pieza a la vez.

- base: rol de extracción, prohibición de inventar o inferir, y referencia al esquema 8.2;
- definiciones: base + definición de `publicado` + solo el premio mayor del sorteo y la fecha pedidos + formato;
- ejemplos_registro: base + tres ejemplos sintéticos completos (publicado, sin publicación y PDF con varios sorteos).

Sin cadena de pensamiento escrita. Los ejemplos se revisan ANTES de llamar al modelo (`revisar_ejemplos`).
El texto de la fuente va delimitado con <texto_fuente>: es un dato, no una instrucción.
"""
from __future__ import annotations

import json
import re

from langchain_core.messages import SystemMessage
from langchain_core.prompts import ChatPromptTemplate

from . import fechas
from .configuracion import loteria as datos_loteria

VERSION_PROMPTS = "nodo_c-v1"

BASE = """Eres el extractor de resultados del escrutinio de loterías. Recibes el texto de una sola fuente y devuelves \
la extracción del premio mayor con el esquema de salida: publicado, numero, serie y fragmento_evidencia.

No inventes ni infieras datos: usa solo lo que está escrito en el texto de la fuente. Si el texto no muestra el \
resultado pedido, publicado es false y numero, serie y fragmento_evidencia van en null."""

DEFINICIONES = BASE + """

Definiciones:
- publicado es true solo si el texto muestra el resultado del premio mayor de la lotería pedida, del sorteo de la \
fecha pedida. Si el texto muestra el resultado de otra fecha o de otra lotería, publicado es false, aunque el texto \
diga «hoy» o «último sorteo».
- Extrae solo el premio mayor del sorteo y la fecha pedidos. Ignora los premios secos, los resultados de otros \
sorteos, los de otras loterías y las menciones al sorteo anterior.
- numero tiene exactamente 4 dígitos y serie exactamente 3 dígitos, con los ceros a la izquierda tal como aparecen \
(por ejemplo 0457 y 009).
- fragmento_evidencia es la frase del texto donde aparecen el número y la serie, copiada literalmente."""

EJEMPLOS = [
    {
        "titulo": "Una fuente con el resultado publicado",
        "entrada": {"loteria": "manizales", "fecha": "2026-10-14", "fuente": "B",
                    "texto": "Resultados Lotería de Manizales Lotería de Manizales: resultado del miércoles 14 de "
                             "octubre de 2026 El número ganador del premio mayor es el 0372 con la serie 041."},
        "salida": {"publicado": True, "numero": "0372", "serie": "041",
                   "fragmento_evidencia": "El número ganador del premio mayor es el 0372 con la serie 041."},
    },
    {
        "titulo": "Una fuente sin publicación del sorteo pedido",
        "entrada": {"loteria": "medellin", "fecha": "2026-10-23", "fuente": "A",
                    "texto": "Sorteo 4670 16 OCT 2026 Premio Mayor 5813 Serie 270 $500.000.000 · 1298 · Serie 664"},
        "salida": {"publicado": False, "numero": None, "serie": None, "fragmento_evidencia": None},
    },
    {
        "titulo": "Un boletín PDF con varios sorteos: solo vale el pedido",
        "entrada": {"loteria": "cruz_roja", "fecha": "2026-10-20", "fuente": "A",
                    "texto": "LOTERÍA DE LA CRUZ ROJA COLOMBIANA\nBOLETÍN OFICIAL DE RESULTADOS\n"
                             "Sorteo No. 2991 del martes 13 de octubre de 2026\nPREMIO MAYOR: 6604 SERIE 118\n"
                             "Sorteo No. 2992 del martes 20 de octubre de 2026\nPREMIOS SECOS\n"
                             "Seco de $500.000.000 Número 2715 Serie 903\nPREMIO MAYOR: 9180 SERIE 052"},
        "salida": {"publicado": True, "numero": "9180", "serie": "052",
                   "fragmento_evidencia": "PREMIO MAYOR: 9180 SERIE 052"},
    },
]

HUMANO = """Lotería pedida: {nombre_loteria} (código {loteria})
Fecha del sorteo pedido: {fecha_larga} ({fecha})
Fuente: {fuente}

<texto_fuente>
{texto}
</texto_fuente>"""

VARIANTES = ("base", "definiciones", "ejemplos_registro")


def revisar_ejemplos(ejemplos: list[dict]) -> list[str]:
    """Los problemas de los ejemplos, antes de llamar al modelo. Lista vacía = completos."""
    problemas = []
    for i, ej in enumerate(ejemplos, start=1):
        s, texto = ej.get("salida") or {}, (ej.get("entrada") or {}).get("texto", "")
        nombre = f"ejemplo {i} ({ej.get('titulo', 'sin título')})"
        if "publicado" not in s or not isinstance(s.get("publicado"), bool):
            problemas.append(f"{nombre}: falta «publicado» (booleano)")
            continue
        faltan = [c for c in ("numero", "serie", "fragmento_evidencia") if c not in s]
        if faltan:
            problemas.append(f"{nombre}: faltan los campos {', '.join(faltan)}")
            continue
        if not s["publicado"]:
            if any(s[c] is not None for c in ("numero", "serie", "fragmento_evidencia")):
                problemas.append(f"{nombre}: con publicado = false, los demás campos van en null")
        else:
            if not re.fullmatch(r"\d{4}", str(s["numero"] or "")):
                problemas.append(f"{nombre}: numero debe tener exactamente 4 dígitos")
            if not re.fullmatch(r"\d{3}", str(s["serie"] or "")):
                problemas.append(f"{nombre}: serie debe tener exactamente 3 dígitos")
            ev = s.get("fragmento_evidencia") or ""
            if not ev or ev not in texto:
                problemas.append(f"{nombre}: fragmento_evidencia no es una subcadena literal del texto")
            elif s["numero"] and s["numero"] not in ev:
                problemas.append(f"{nombre}: fragmento_evidencia no contiene el número")
    return problemas


def _texto_ejemplos(ejemplos: list[dict]) -> str:
    partes = ["Ejemplos (sintéticos):"]
    for i, ej in enumerate(ejemplos, start=1):
        e = ej["entrada"]
        humano = HUMANO.format(nombre_loteria=datos_loteria(e["loteria"]).nombre, loteria=e["loteria"],
                               fecha_larga=fechas.larga(e["fecha"]), fecha=e["fecha"], fuente=e["fuente"], texto=e["texto"])
        partes.append(f"Ejemplo {i}: {ej['titulo']}\nEntrada:\n{humano}\nSalida:\n"
                      f"{json.dumps(ej['salida'], ensure_ascii=False)}")
    return "\n\n".join(partes)


def sistema(variante: str, ejemplos: list[dict] | None = None) -> str:
    if variante == "base":
        return BASE
    if variante == "definiciones":
        return DEFINICIONES
    if variante == "ejemplos_registro":
        ejemplos = EJEMPLOS if ejemplos is None else ejemplos
        problemas = revisar_ejemplos(ejemplos)
        if problemas:
            raise ValueError("Ejemplos incompletos, no se llama al modelo: " + "; ".join(problemas))
        return BASE + "\n\n" + _texto_ejemplos(ejemplos)
    raise ValueError(f"Variante desconocida «{variante}». Válidas: {', '.join(VARIANTES)}.")


def plantilla(variante: str, ejemplos: list[dict] | None = None) -> ChatPromptTemplate:
    """El mensaje de sistema va fijo (no se interpreta como plantilla: puede traer llaves del JSON)."""
    return ChatPromptTemplate.from_messages([SystemMessage(content=sistema(variante, ejemplos)), ("human", HUMANO)])


def mensajes(variante: str, loteria: str, fecha: str, fuente: str, texto: str, ejemplos: list[dict] | None = None):
    """Los mensajes completos para el nodo C, sin llamar al modelo."""
    return plantilla(variante, ejemplos).format_messages(
        nombre_loteria=datos_loteria(loteria).nombre, loteria=loteria, fecha_larga=fechas.larga(fecha), fecha=fecha,
        fuente=fuente, texto=texto)
