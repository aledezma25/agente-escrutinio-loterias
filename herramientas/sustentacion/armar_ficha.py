"""Arma salidas/sustentacion/ficha_del_agente.md con la sección 0 y los borradores de salidas/ficha/.

Uso, desde la raíz del proyecto y con el entorno activo:
    python herramientas/sustentacion/armar_ficha.py            # solo el .md
    python herramientas/sustentacion/armar_ficha.py --docx     # también el .docx (requiere mistune y LibreOffice)

- La sección 0 está en `seccion0.md`, junto a este archivo: se edita a mano.
- Las secciones 1 a 7 son los borradores que generan los notebooks en `salidas/ficha/`: si cambian los resultados,
  se vuelven a ejecutar los notebooks y luego este script.
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

PROY = Path(__file__).resolve().parents[2]
GEN = Path(__file__).parent
FICHA = PROY / "salidas" / "ficha"
EVAL = PROY / "salidas" / "evaluacion"
SALIDA = PROY / "salidas" / "sustentacion" / "ficha_del_agente.md"

ENCABEZADO = """# Ficha del agente: agente de escrutinio de resultados de loterías

**Agentes de IA (aplicado) · Universidad Nacional de Colombia**

| Proyecto | Agente de escrutinio de resultados de loterías | Grupo | Grupo 1 |
|---|---|---|---|
| **Integrantes** | Natalia Segura Ramírez · Gabriela Martínez Vaca · Adrián Camilo Ledezma Beltrán · Santiago Rincón Agudelo · María José Giraldo Gutiérrez | **Última actualización** | 9 de diciembre de 2026 |

Las secciones 1 a 7 las generan los notebooks del proyecto (`notebooks/01` a `08`) a partir de las pruebas, en modo
grabado. Todas las pruebas se corrieron el 2026-12-09, después de ajustar el flujo al diagrama del proceso (las
grabaciones son del 2026-12-05, más las del agente y del nodo Q que se volvieron a grabar el 2026-12-09 porque cambió
el documento de procedimiento). Las tablas completas, una fila por prueba, están en
`salidas/evaluacion/`. Modelo del proyecto: `openai:gpt-6-luna`; precios del 2026-12-05 (`config/precios.yaml`).
"""

SECCION8 = """## 8. Interfaz (opcional)

No se construye. El agente se usa desde el CLI (`escrutinio escrutar`, `escrutinio solicitud`), que muestra el
resultado y la liquidación y pide la aprobación del auditor en la misma sesión, y desde los notebooks, que reanudan la
pausa con `Command(resume=...)`. La sustentación usa el CLI.
"""


def tabla_costos() -> str:
    todo = pd.read_csv(EVAL / "resultados_todas_las_capas.csv")
    fin = pd.read_csv(EVAL / "resultados_09_final.csv")
    s = fin[fin.etapa == "sorteo"]
    conf = s[s.obtenido.str.startswith("confirmado")]
    agente = s[s.llamadas_herramientas > 0]
    c07 = pd.read_csv(EVAL / "resultados_07_contexto.csv")
    q = c07[c07.caso_id == "D01-E2E"].iloc[0]
    sorteos, consultas = 23, 46

    def fila(nombre, te, ts, c):
        n = lambda x: f"{x:,.0f}".replace(",", ".")  # noqa: E731
        return f"| {nombre} | {n(te)} | {n(ts)} | {c:.6f} |"

    m = lambda d, col: d[col].mean()  # noqa: E731
    filas = [
        fila(f"Las pruebas de todas las capas ({len(todo)} filas)", todo.tokens_entrada.sum(), todo.tokens_salida.sum(),
             todo.costo_usd.sum()),
        fila("Un caso típico: sorteo confirmado (extracción de A y B)", m(conf, "tokens_entrada"),
             m(conf, "tokens_salida"), m(conf, "costo_usd")),
        fila("Un caso típico: sorteo en revisión, con el agente investigador", m(agente, "tokens_entrada"),
             m(agente, "tokens_salida"), m(agente, "costo_usd")),
        fila("Un caso típico: consulta del analista (filtro + nodo Q)", q.tokens_entrada, q.tokens_salida,
             q.costo_usd),
    ]
    for nombre, d in (("mínimo: todos confirmados", conf), ("máximo: todos en revisión con agente", agente)):
        filas.append(fila(f"El uso estimado de un mes ({nombre})",
                          sorteos * m(d, "tokens_entrada") + consultas * q.tokens_entrada,
                          sorteos * m(d, "tokens_salida") + consultas * q.tokens_salida,
                          sorteos * m(d, "costo_usd") + consultas * q.costo_usd))
    return ("\n**El costo total estimado, con tokens** (formato de la plantilla; medias de las 60 corridas de los 20 "
            "sorteos):\n\n| Concepto | Tokens de entrada | Tokens de salida | Costo (USD) |\n| :-- | --: | --: | --: |\n"
            + "\n".join(filas) + "\n\nModelo `gpt-6-luna`: US$ 0,10 por millón de tokens de entrada y US$ 0,50 por "
            "millón de salida, consultado el 2026-12-05. El mes es diciembre de 2026: 23 sorteos del calendario y "
            "46 consultas. Los tokens son los que reporta la API en cada respuesta grabada.\n")


def limpiar(texto: str) -> str:
    texto = re.sub(r"\*Borrador generado por (.+?)\.\*", r"*Generado por \1. Pruebas del 2026-12-09.*", texto)
    return texto.rstrip() + "\n"


partes = [ENCABEZADO, (GEN / "seccion0.md").read_text(encoding="utf-8")]
for archivo in sorted(FICHA.glob("capa*.md")):
    t = limpiar(archivo.read_text(encoding="utf-8"))
    if archivo.name.startswith("capa7"):
        t = t.replace("\n**Supuesto del mes:**", tabla_costos() + "\n**Supuesto del mes:**", 1)
        assert "Tokens de entrada" in t
    partes.append(t)
partes.append(SECCION8)
SALIDA.parent.mkdir(parents=True, exist_ok=True)
SALIDA.write_text("\n".join(partes), encoding="utf-8")
print(SALIDA, len(SALIDA.read_text(encoding="utf-8").splitlines()), "líneas")


def a_docx(md: Path) -> Path:
    """Markdown → HTML (mistune) → Word (LibreOffice), con las tablas al ancho de la página, en horizontal."""
    import mistune

    html = mistune.create_markdown(plugins=["table"])(md.read_text(encoding="utf-8"))
    html = html.replace("<table>", '<table width="100%" border="1" cellpadding="2">')
    css = ("@page{size:27.94cm 21.59cm;margin:1.5cm} body{font-family:Calibri,Arial;font-size:10pt} "
           "table{border-collapse:collapse;font-size:8pt} td,th{border:1px solid #999;padding:2px 4px;"
           "vertical-align:top} th{background:#e8e8e8} pre,code{font-family:'Courier New';font-size:8pt} "
           "h1{font-size:18pt} h2{font-size:15pt} h3{font-size:12pt}")
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice is None:
        sys.exit("No encontré LibreOffice (soffice): el .md quedó listo, el .docx no.")
    with tempfile.TemporaryDirectory() as tmp:
        fuente = Path(tmp) / md.with_suffix(".html").name
        fuente.write_text(f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>Ficha del agente</title>'
                          f'<style>{css}</style></head><body>{html}</body></html>', encoding="utf-8")
        subprocess.run([soffice, "--headless", "--convert-to", "docx:MS Word 2007 XML", "--outdir", tmp, str(fuente)],
                       check=True, capture_output=True)
        destino = md.with_suffix(".docx")
        shutil.copy(Path(tmp) / fuente.with_suffix(".docx").name, destino)
    return destino


if "--docx" in sys.argv:
    print(a_docx(SALIDA))
