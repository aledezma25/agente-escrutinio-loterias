"""La tabla de resultados del proyecto: las columnas de la sección 7 de la ficha (COLUMNAS_J7 del curso, con
`capa` en lugar de `laboratorio`), una fila por prueba, y su exportación a CSV y a Markdown."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from .curso_agentes.pruebas import COLUMNAS_J7
from .curso_agentes.resultados import _corto

COLUMNAS = ["capa" if c == "laboratorio" else c for c in COLUMNAS_J7]
# La sesión del curso de cada capa: capa 1 = sesión 2, …, capa 6 = sesión 7. "base" = datos del proyecto.
SESION_DE_CAPA = {"base": "-", "1": "2", "2": "3", "3": "4", "4": "5", "5": "6", "6": "7", "e2e": "7"}


def fila(capa: str, caso_id: str, etapa: str, tipo_prueba: str, esperado, obtenido, pasa: bool, razon: str = "",
         variante: str = "base", forma: str = "flujo", intento: int = 1, modo: str = "", modelo: str = "",
         tokens_entrada: int = 0, tokens_salida: int = 0, costo_usd: float = 0.0, latencia_s: float = 0.0,
         pasos: int = 0, llamadas_herramientas: int = 0, intervenciones_humanas: int = 0, fecha: str | None = None) -> dict:
    return {
        "sesion": SESION_DE_CAPA.get(str(capa), "-"), "capa": str(capa), "variante": variante, "forma": forma,
        "caso_id": caso_id, "etapa": etapa, "tipo_prueba": tipo_prueba, "esperado": _corto(esperado),
        "obtenido": _corto(obtenido, 320), "resultado": "pasa" if pasa else "falla",
        "razon_fallo": "" if pasa else razon, "intento": int(intento), "modo": modo, "modelo": modelo,
        "tokens_entrada": int(tokens_entrada), "tokens_salida": int(tokens_salida), "costo_usd": float(costo_usd),
        "latencia_s": round(float(latencia_s), 3), "pasos": int(pasos), "llamadas_herramientas": int(llamadas_herramientas),
        "intervenciones_humanas": int(intervenciones_humanas), "fecha": fecha or date.today().isoformat(),
    }


def tabla(filas: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(filas)
    for c in COLUMNAS:
        if c not in df.columns:
            df[c] = None
    return df[COLUMNAS]


def guardar(df: pd.DataFrame, ruta: Path) -> Path:
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tabla(df.to_dict("records")).to_csv(ruta, index=False, encoding="utf-8")
    return ruta


def resumen_por_etapa(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(["capa", "etapa", "tipo_prueba"], sort=False)["resultado"]
    salida = g.agg(pasan=lambda s: int((s == "pasa").sum()), total="count").reset_index()
    salida["tasa"] = (salida["pasan"] / salida["total"]).round(3)
    return salida


def a_markdown(df: pd.DataFrame, decimales: int = 6) -> str:
    """Una tabla Markdown sin dependencias extra (pandas.to_markdown pide tabulate)."""
    def celda(v):
        if isinstance(v, float):
            return f"{v:.{decimales}g}"
        return str(v).replace("|", "\\|").replace("\n", " ")
    cab = "| " + " | ".join(str(c) for c in df.columns) + " |"
    sep = "| " + " | ".join("--:" if pd.api.types.is_numeric_dtype(df[c]) and df[c].dtype != bool else ":--" for c in df.columns) + " |"
    cuerpo = ["| " + " | ".join(celda(v) for v in fila_) + " |" for fila_ in df.itertuples(index=False)]
    return "\n".join([cab, sep] + cuerpo)
