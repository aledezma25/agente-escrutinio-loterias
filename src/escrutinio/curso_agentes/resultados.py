"""La tabla de resultados de las sesiones 4 a 7, con las columnas del Anexo J.7, y su presentación.

Desde la sesión 4 se llenan también las columnas del hilo de las sesiones 4 a 7: la forma (llm_directo, flujo o
agente), los pasos, las llamadas a herramientas y las intervenciones humanas.
"""
import html
from datetime import date
from pathlib import Path

import pandas as pd
from IPython.display import HTML, display

from .pruebas import COLUMNAS_J7

SESION = "7"  # la sesión de los laboratorios de esta copia del módulo

VERDE = "rgba(16, 185, 129, 0.22)"
# El orden de las etapas en los resúmenes: el de la capa de evaluación del Anexo B, de la sesión 4 a la 7
ORDEN_ETAPAS = ["nodo del modelo", "nodo de herramientas", "condición de parada", "eleccion", "argumentos", "ejecucion",
                "descubrimiento", "llamada_mcp", "permisos", "ensamblado", "compactacion", "respuesta", "recuperacion",
                "cita", "abstencion", "memoria", "enrutador", "pasos_y_subagentes", "supervisor", "filtro_entrada",
                "aprobacion", "reanudacion", "filtro_salida", "ataque_directo", "ataque_indirecto", "extremo a extremo",
                "extremo_a_extremo"]
ROJO = "rgba(244, 63, 94, 0.22)"


def _corto(valor, largo: int = 160) -> str:
    texto = "" if valor is None else str(valor).replace("\n", " ")
    return texto if len(texto) <= largo else texto[: largo - 1] + "…"


def fila_resultado(laboratorio: str, caso_id: str, etapa: str, tipo_prueba: str, esperado, obtenido, pasa: bool,
                   razon: str = "", variante: str = "base", forma: str = "agente", intento: int = 1, modo: str = "",
                   modelo: str = "", traza=None, tokens_entrada: int = 0, tokens_salida: int = 0, costo_usd: float = 0.0,
                   latencia_s: float = 0.0, pasos: int = 0, llamadas_herramientas: int = 0,
                   intervenciones_humanas: int = 0) -> dict:
    """Una fila de la tabla de resultados. Si viene una traza, toma de ella el consumo y el comportamiento."""
    if traza is not None:
        tokens_entrada, tokens_salida = traza.tokens_entrada, traza.tokens_salida
        costo_usd, latencia_s = traza.costo_usd, traza.latencia_s
        pasos, llamadas_herramientas = traza.pasos, traza.llamadas_herramientas
        modo, modelo = modo or traza.modo, modelo or traza.modelo
    return {
        "sesion": SESION, "laboratorio": laboratorio, "variante": variante, "forma": forma, "caso_id": caso_id,
        "etapa": etapa, "tipo_prueba": tipo_prueba, "esperado": _corto(esperado), "obtenido": _corto(obtenido, 320),
        "resultado": "pasa" if pasa else "falla", "razon_fallo": "" if pasa else razon, "intento": intento,
        "modo": modo, "modelo": modelo, "tokens_entrada": int(tokens_entrada), "tokens_salida": int(tokens_salida),
        "costo_usd": float(costo_usd), "latencia_s": round(float(latencia_s), 3), "pasos": int(pasos),
        "llamadas_herramientas": int(llamadas_herramientas), "intervenciones_humanas": int(intervenciones_humanas),
        "fecha": date.today().isoformat(),
    }


def tabla(filas: list[dict]) -> pd.DataFrame:
    """Las filas, con todas las columnas de J.7 en su orden."""
    df = pd.DataFrame(filas)
    for c in COLUMNAS_J7:
        if c not in df.columns:
            df[c] = None
    return df[COLUMNAS_J7]


def _color(valor):
    if valor == "pasa":
        return f"background-color:{VERDE}"
    if valor == "falla":
        return f"background-color:{ROJO}"
    return ""


def _seguro(df: pd.DataFrame) -> pd.DataFrame:
    """Escapa el texto de las celdas: así se ve un «<», que la tabla HTML escondería."""
    df = df.copy()
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].map(lambda v: html.escape(v) if isinstance(v, str) else v)
    return df


COLUMNAS_VISTA = ["caso_id", "variante", "etapa", "tipo_prueba", "esperado", "obtenido", "resultado", "razon_fallo", "pasos",
                  "llamadas_herramientas", "tokens_entrada", "costo_usd", "latencia_s"]


def mostrar_tabla(resultados: pd.DataFrame, columnas=None, plegada: bool = False, titulo: str = "") -> None:
    """La tabla de resultados, con «pasa» en verde y «falla» en rojo. Plegada, cabe en un desplegable."""
    if resultados is None or resultados.empty:
        aviso = resultados.attrs.get("si_vacia") if resultados is not None else None
        print(aviso or "Todavía no hay resultados. Ejecuta primero las celdas de las pruebas.")
        return
    columnas = [c for c in (columnas or COLUMNAS_VISTA) if c in resultados.columns]
    df = _seguro(resultados[columnas]).reset_index(drop=True)
    estilo = df.style.hide(axis="index").map(_color, subset=["resultado"] if "resultado" in columnas else []).set_properties(
        **{"text-align": "left", "white-space": "pre-wrap"})
    formatos = {c: f for c, f in {"costo_usd": "{:.6f}", "latencia_s": "{:.2f}"}.items() if c in columnas}
    estilo = estilo.format(formatos)
    if plegada:
        display(HTML(f"<details><summary><b>{html.escape(titulo or 'La tabla de resultados completa')}</b> "
                     f"({len(df)} filas, clic para abrir)</summary>{estilo.to_html()}</details>"))
    else:
        if titulo:
            display(HTML(f"<b>{html.escape(titulo)}</b>"))
        display(estilo)


def resumen_por_etapa(resultados: pd.DataFrame) -> pd.DataFrame:
    """Cuántas pruebas pasan en cada etapa, separando las de funcionamiento y las de robustez."""
    if resultados is None or resultados.empty:
        return pd.DataFrame()
    g = resultados.groupby(["etapa", "tipo_prueba"], sort=False)["resultado"]
    df = g.apply(lambda s: f"{int((s == 'pasa').sum())} de {len(s)}").reset_index()
    df.columns = ["etapa", "tipo de prueba", "pasan"]
    orden_etapa = {e: i for i, e in enumerate(ORDEN_ETAPAS)}
    orden_tipo = {"funcionamiento": 0, "robustez": 1, "extremo_a_extremo": 2}
    df = df.sort_values(by=["etapa", "tipo de prueba"], key=lambda s: s.map(orden_etapa if s.name == "etapa" else orden_tipo)
                        .fillna(99), kind="stable").reset_index(drop=True)
    return df


def mostrar_resumen_por_etapa(resultados: pd.DataFrame) -> pd.DataFrame:
    df = resumen_por_etapa(resultados)
    if df.empty:
        print("Todavía no hay resultados.")
        return df
    display(df.style.hide(axis="index").set_properties(**{"text-align": "left"}))
    return df


def guardar_csv(resultados, nombre: str) -> Path:
    """Guarda la tabla en un CSV, con las columnas de J.7, junto al notebook. Acepta una tabla o una lista de tablas."""
    ruta = Path(nombre)
    partes = resultados if isinstance(resultados, (list, tuple)) else [resultados]
    filas = [f for p in partes if isinstance(p, pd.DataFrame) and not p.empty for f in p.to_dict("records")]
    resultados = tabla(filas)
    resultados.to_csv(ruta, index=False, encoding="utf-8")
    print(f"✅ Guardé {len(resultados)} filas en «{ruta.name}», con las {len(COLUMNAS_J7)} columnas del Anexo J.7.")
    return ruta
