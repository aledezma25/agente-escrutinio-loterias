"""Interfaz de línea de comandos: `escrutinio <comando>` (sección 13 del prompt).

Usa argparse (biblioteca estándar) para no agregar dependencias.
"""
from __future__ import annotations

import argparse
import sys


def _cmd_calendario(args) -> int:
    from .calendario import sorteos_entre, texto_calendario

    print(texto_calendario(sorteos_entre(args.desde, args.hasta)))
    return 0


def _preguntar(pausa: dict, id_rol: str) -> dict | None:
    """La pregunta de una pausa, en la misma sesión. Sin terminal (EOF), la corrida queda en pausa."""
    rol = pausa["rol"]
    reg = pausa["registro"]
    print(f"\n— Pausa: aprobación del {rol} ({id_rol}) —")
    print(f"Acción: {pausa['accion']}.")
    print(f"Registro: {reg['loteria']} {reg['fecha_sorteo']} · número {reg['numero']} · serie {reg['serie']} · "
          f"estado {reg['estado']}")
    if pausa.get("liquidacion"):
        l = pausa["liquidacion"]
        total = f"{l['total_a_pagar']:,}".replace(",", ".")
        print(f"Liquidación: {l['ganadores']} ganadores · total a pagar ${total}")
    print(f"Informe de auditoría: {pausa['informe']['html']}")
    try:
        decision = input("¿El auditor aprueba? [aprobar/rechazar]: ").strip().lower()
        motivo = input("Motivo (opcional): ").strip()
    except EOFError:
        print("Sin respuesta: la corrida queda en pausa y no se registra nada.")
        return None
    return {"decision": decision, "id": id_rol, "motivo": motivo, "simulada": False}


def _preparar_reales(args):
    """F12: las fuentes reales solo se leen en vivo, de un sorteo ya publicado, en una carpeta aparte.

    Devuelve (sesión, reloj, carpeta) o None si no se puede. Ver `fuentes/reales.py`."""
    import tempfile
    from datetime import datetime, timedelta

    from .calendario import resolver
    from .configuracion import publicacion
    from .fuentes.reales import SesionReal, reloj_para
    from .reloj import ZONA

    if args.modo != "en_vivo":
        print("Las fuentes reales solo se leen con --modo en_vivo: no hay grabaciones de páginas reales, y grabarlas "
              "mezclaría datos reales con los de las pruebas.")
        return None
    if getattr(args, "reloj", "simulado") == "real":
        print("Con fuentes reales no se usa --reloj real: el flujo consulta una sola vez, sin reintentos.")
        return None
    pub = publicacion()
    try:
        s = resolver(args.loteria, args.fecha)
    except Exception:  # noqa: BLE001 — la lotería o la fecha no son válidas: lo dice el flujo
        s = None
    reloj = None
    if s is not None:
        if datetime.now(ZONA) < s.momento() + timedelta(minutes=pub.minutos_espera_inicial):
            print("Ese sorteo todavía no se ha jugado o no ha llegado la hora de publicación: no hay nada que leer.")
            return None
        reloj = reloj_para(s, pub)
    carpeta = args.carpeta or tempfile.mkdtemp(prefix="escrutinio_reales_")
    print("Fuentes reales (F12): solo demostración; nunca son la verdad de una prueba. Estado en", carpeta)
    return SesionReal(), reloj, carpeta


def _correr_flujo(entrada: dict, args) -> int:
    from . import flujo as fl
    from .registro import Carpetas
    from .reloj import RelojReal, RelojSimulado

    if args.analista == args.auditor:
        print("El analista (recibe las alertas) y el auditor (aprueba) deben ser personas distintas "
              "(--analista y --auditor).")
        return 2
    sesion = None
    reloj = RelojReal() if getattr(args, "reloj", "simulado") == "real" else RelojSimulado()
    carpeta = getattr(args, "carpeta", None)
    if getattr(args, "fuentes", "sinteticas") == "reales":
        listo = _preparar_reales(args)
        if listo is None:
            return 2
        sesion, reloj_real, carpeta = listo
        reloj = reloj_real or reloj
    try:
        dep = fl.dependencias(args.modo, variante=getattr(args, "variante", None), reloj=reloj)
        dep.carpetas = Carpetas.temporal(carpeta) if carpeta else Carpetas.del_proyecto()
        if sesion is not None:
            dep.adaptadores = sesion.adaptadores
        g = fl.construir(dep)
        c = fl.correr(g, entrada, None, id_corrida="cli")
        ids = {"analista": args.analista, "auditor": args.auditor}
        while c.pausado_en and not c.error:
            decision = _preguntar(c.pausas[-1], ids[c.pausas[-1]["rol"]])
            if decision is None:
                return 0
            c = fl.reanudar(g, c, decision)
    finally:
        if sesion is not None:
            sesion.cerrar()
    print("\nRuta:", c.ruta_texto())
    if c.error:
        print("Error:", c.error)
        return 1
    print(c.estado.get("respuesta", ""))
    if c.estado.get("diagnostico"):
        print("Diagnóstico del agente:", c.estado["diagnostico"])
    if sesion is not None:
        for f, lec in (c.estado.get("lecturas") or {}).items():
            extra = f" · {lec['detalle']}" if lec.get("detalle") else ""
            print(f"Fuente {f} ({lec['url']}): {lec['estado']}, publicado según el adaptador: "
                  f"{'sí' if lec.get('publicado_adaptador') else 'no'}{extra}")
        print(f"Peticiones HTTP: {len(sesion.peticiones)} (robots.txt incluidos; como máximo una por fuente)")
    print(f"Llamadas al modelo: {c.llamadas_modelo} · tokens {c.tokens_entrada} / {c.tokens_salida} · "
          f"costo US$ {c.costo_usd:.6f} · modo {args.modo}")
    return 0


def _cmd_escrutar(args) -> int:
    return _correr_flujo({"loteria": args.loteria, "fecha": args.fecha}, args)


def _cmd_solicitud(args) -> int:
    return _correr_flujo({"solicitud": args.texto}, args)


GRUPOS_EVALUACION = {
    "modelos": [("modelos", "capa 1: comparación de modelos")],
    "variantes": [("etapas_3a", "capa 2: salida estructurada"), ("variantes", "capa 2: variantes del prompt")],
    "contexto": [("capa3", "capa 3: el flujo"), ("capa4", "capa 4: las herramientas"), ("capa5", "capa 5: el contexto")],
    "seguridad": [("capa6", "capa 6: aprobaciones y seguridad")],
    "sorteos": [("final", "evaluación final: los 20 sorteos y el consolidado")],
}


def _cmd_evaluar(args) -> int:
    """Corre las evaluaciones elegidas (sin opciones, todas) y exporta sus tablas a salidas/evaluacion/."""
    import importlib

    import pandas as pd

    elegidos = [g for g in GRUPOS_EVALUACION if getattr(args, g)] or list(GRUPOS_EVALUACION)
    if not any(getattr(args, g) for g in GRUPOS_EVALUACION):
        from .evaluacion import base
        from .resultados import guardar
        from .configuracion import CARPETA_SALIDAS
        df = base.comprobaciones()
        guardar(df, CARPETA_SALIDAS / "evaluacion" / "resultados_01_base.csv")
        print(f"base: {int((df.resultado == 'pasa').sum())} de {len(df)} pruebas pasan")
    for g in elegidos:
        for modulo, nombre in GRUPOS_EVALUACION[g]:
            m = importlib.import_module(f"escrutinio.evaluacion.{modulo}")
            r = m.correr(args.modo)
            m.exportar(r)
            df = next((r[k] for k in ("filas", "resultados", "df") if isinstance(r.get(k), pd.DataFrame)), None)
            if df is not None:
                print(f"{nombre}: {int((df.resultado == 'pasa').sum())} de {len(df)} pruebas pasan")
            else:
                print(f"{nombre}: exportado")
    print("Tablas en salidas/evaluacion/.")
    return 0


def _pendiente(nombre: str):
    def _f(args) -> int:
        print(f"El comando «{nombre}» se construye en una fase posterior del plan.")
        return 2
    return _f


def construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="escrutinio", description="Agente de escrutinio de resultados de loterías.")
    sub = p.add_subparsers(dest="comando", required=True)

    e = sub.add_parser("escrutar", help="Escruta un sorteo y pide la aprobación del auditor en la misma sesión.")
    e.add_argument("--loteria", required=True)
    e.add_argument("--fecha", required=True, help="AAAA-MM-DD")
    e.add_argument("--fuentes", choices=["sinteticas", "reales"], default="sinteticas",
                   help="reales: lectura de solo lectura de los sitios (F12), solo con --modo en_vivo")
    e.add_argument("--reloj", choices=["simulado", "real"], default="simulado")
    e.add_argument("--variante", default=None)
    e.add_argument("--modo", choices=["grabado", "en_vivo", "grabar"], default="grabado")
    e.add_argument("--analista", default="analista-01", help="Quien recibe las alertas y los escalamientos.")
    e.add_argument("--auditor", default="auditor-01")
    e.add_argument("--carpeta", default=None, help="Carpeta de estado aparte (registro, memoria y salidas); "
                   "por defecto, las del proyecto.")
    e.set_defaults(func=_cmd_escrutar)

    s = sub.add_parser("solicitud", help="Filtro de solicitudes en texto libre y consultas con documentos.")
    s.add_argument("texto")
    s.add_argument("--modo", choices=["grabado", "en_vivo", "grabar"], default="grabado")
    s.add_argument("--analista", default="analista-01", help="Quien recibe las alertas y los escalamientos.")
    s.add_argument("--auditor", default="auditor-01")
    s.add_argument("--carpeta", default=None, help="Carpeta de estado aparte (registro, memoria y salidas); "
                   "por defecto, las del proyecto.")
    s.set_defaults(func=_cmd_solicitud)

    v = sub.add_parser("evaluar", help="Corre las evaluaciones (sin opciones, todas) y exporta sus tablas.")
    for opcion, grupo in GRUPOS_EVALUACION.items():
        v.add_argument(f"--{opcion}", action="store_true", help="; ".join(n for _, n in grupo))
    v.add_argument("--modo", choices=["grabado", "grabar"], default="grabado",
                   help="grabado: sin clave y sin costo; grabar: llama en vivo solo lo que falte y lo guarda")
    v.set_defaults(func=_cmd_evaluar)

    c = sub.add_parser("calendario", help="Lista los sorteos con los festivos aplicados.")
    c.add_argument("--desde", required=True, help="AAAA-MM-DD")
    c.add_argument("--hasta", required=True, help="AAAA-MM-DD")
    c.set_defaults(func=_cmd_calendario)
    return p


def main(argv=None) -> int:
    args = construir_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
