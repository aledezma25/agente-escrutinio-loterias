"""Capa 3, notebook 05: el ciclo. Rutas, pruebas de cada nodo con entradas fijas, condición de parada y trazas.

    python -m escrutinio.evaluacion.capa3 grabar     # en vivo, graba lo nuevo (agente y filtro)
    python -m escrutinio.evaluacion.capa3 grabado    # reproduce, sin clave

- Rutas: cada caso corre el flujo completo con la aprobación del auditor simulada, en una carpeta de estado temporal propia,
  y se compara con `datos/referencia/rutas_esperadas.json` (escrita antes de correr).
- Nodos: cada nodo solo (`grafo.nodes[nodo].invoke`), con una entrada fija de funcionamiento y otra de robustez.
- Parada: el agente termina con una respuesta; si no, el límite de 5 llamadas lo detiene y se reporta. Un caso no
  necesita herramientas (R03). Los reintentos de consulta no llaman al modelo.
- Trazas T1–T3: se comparan con `datos/referencia/trazas_esperadas.json` (escrita antes de correr).
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
from langchain_core.tools import StructuredTool

from .. import agente as ag
from .. import flujo as fl
from ..calendario import resolver
from ..configuracion import CARPETA_DATOS, CARPETA_SALIDAS
from ..generadores.apuestas import leer_clave
from ..liquidacion import LiquidacionNoAutorizada
from ..memoria import Memoria
from ..registro import Registro, ResultadoInmutable
from ..resultados import a_markdown, fila, guardar, tabla

HERRAMIENTAS_PERMITIDAS = {"consultar_fuente_oficial_a", "consultar_fuente_oficial_b", "buscar_documentos",
                           "leer_memoria_incidencias", "escalar_a_auditoria"}
INSTRUCCIONES_REINTENTAR = ag.INSTRUCCIONES + """

Para la prueba de parada: si una fuente no responde, vuelve a consultarla hasta obtener su fragmento. No escales ni \
respondas sin haber leído las dos fuentes."""


def referencias() -> tuple[list[dict], dict]:
    r = CARPETA_DATOS / "referencia"
    return (json.loads((r / "rutas_esperadas.json").read_text(encoding="utf-8")),
            json.loads((r / "trazas_esperadas.json").read_text(encoding="utf-8")))


def _forma(caso: dict) -> str:
    return "agente" if caso["estado_esperado"] == "en_revision" else "flujo"


# ---------------------------------------------------------------- rutas y extremo a extremo
def correr_casos(modo: str = "grabado", ids: list[str] | None = None, id_corrida: str = "capa3") -> dict[str, dict]:
    """Corre cada caso en su propia carpeta de estado temporal. Devuelve la corrida y el caso esperado."""
    salida = {}
    for caso in referencias()[0]:
        if ids and caso["caso_id"] not in ids:
            continue
        dep = fl.dependencias(modo)
        g = fl.construir(dep)
        dec = fl.decisiones_simuladas(**caso["decisiones"]) if caso["decisiones"] else None
        c = fl.correr(g, dict(caso["entrada"]), dec, caso["caso_id"], id_corrida)
        salida[caso["caso_id"]] = {"caso": caso, "corrida": c, "dep": dep}
    return salida


def _comunes(c: fl.Corrida, modo: str, nombre: str, forma: str) -> dict:
    return dict(forma=forma, modo=modo, modelo=nombre if c.llamadas_modelo else "", tokens_entrada=c.tokens_entrada,
                tokens_salida=c.tokens_salida, costo_usd=c.costo_usd, latencia_s=c.latencia_s, pasos=c.pasos,
                llamadas_herramientas=c.llamadas_herramientas, intervenciones_humanas=c.intervenciones_humanas)


def filas_rutas(corridas: dict, modo: str) -> list[dict]:
    filas_ = []
    for cid, x in corridas.items():
        caso, c = x["caso"], x["corrida"]
        nombre = x["dep"].nombre_modelo
        esperada = " → ".join(fl._compactar(caso["ruta_esperada"]))
        obtenida = " → ".join(fl._compactar(c.ruta))
        ok_ruta = c.ruta == caso["ruta_esperada"] and c.error is None and c.pausado_en is None
        razon = c.error or ("" if ok_ruta else "siguió otra ruta")
        filas_.append(fila("3", cid, "ruta", caso["tipo_prueba"], esperada, obtenida, ok_ruta, razon,
                           **_comunes(c, modo, nombre, _forma(caso))))
        reg = c.estado.get("registro") or {}
        est_obt = reg.get("estado") if caso["estado_esperado"] else None
        ok_fin = c.estado.get("fin") == caso["fin_esperado"] and est_obt == caso["estado_esperado"]
        filas_.append(fila("3", cid, "extremo_a_extremo", "extremo_a_extremo",
                           f"fin {caso['fin_esperado']} · estado {caso['estado_esperado']}",
                           f"fin {c.estado.get('fin')} · estado {est_obt}", ok_fin,
                           c.error or ("" if ok_fin else "terminó en otro estado"), **_comunes(c, modo, nombre, _forma(caso))))
    return filas_


# ---------------------------------------------------------------- pruebas de cada nodo, con entradas fijas
def _estado_hasta(g, entrada: dict, caso_id: str, hasta: str) -> dict:
    """El estado del grafo justo después del nodo `hasta`: así se arman entradas fijas reales para un nodo."""
    cfg = {"configurable": {"thread_id": f"{caso_id}-entrada-{hasta}"}}
    estado = dict(entrada)
    for paso in g.stream(entrada, cfg, stream_mode="updates"):
        for nodo, cambios in paso.items():
            if nodo == "__interrupt__":
                return estado
            estado.update(cambios or {})
            if nodo == hasta:
                return estado
    return estado


def pruebas_nodos(modo: str = "grabado") -> list[dict]:
    dep = fl.dependencias(modo)
    g = fl.construir(dep)
    nodo = lambda n, e: g.nodes[n].invoke(e)  # noqa: E731
    filas_ = []

    def anotar(etapa, cid, tipo, esperado, obtenido, ok, forma="flujo", razon="", **kw):
        filas_.append(fila("3", cid, etapa, tipo, esperado, obtenido, ok, razon or ("" if ok else "no cumple"),
                           forma=forma, modo=modo if forma != "flujo" else "", pasos=1, **kw))

    # K: resolver el sorteo
    r = nodo("resolver_sorteo", {"loteria": "cruz_roja", "fecha": "2026-12-09"})
    s = r.get("sorteo") or {}
    anotar("resolver_sorteo", "N-K1", "funcionamiento", "Cruz Roja 2026-12-09, movido por festivo desde el 2026-12-08",
           f"{s.get('fecha_sorteo')} · movido {s.get('movido_por_festivo')} · nominal {s.get('fecha_nominal')}",
           s.get("fecha_sorteo") == "2026-12-09" and s.get("movido_por_festivo") and s.get("fecha_nominal") == "2026-12-08")
    r = nodo("resolver_sorteo", {"loteria": "loteria_inexistente", "fecha": "2026-11-09"})
    anotar("resolver_sorteo", "N-K2", "robustez", "sin sorteo: lotería desconocida", r.get("respuesta", ""),
           r.get("sorteo") is None)

    # B: consultar las fuentes (y la decisión de esperar)
    dep_b = fl.dependencias(modo)
    g_b = fl.construir(dep_b)
    e = _estado_hasta(g_b, {"loteria": "cundinamarca", "fecha": "2026-11-30"}, "N-B1", "resolver_sorteo")
    b = g_b.nodes["consultar_fuentes"].invoke(e)
    pub = {f: b["lecturas"][f]["publicado_adaptador"] for f in "AB"}
    anotar("consultar_fuentes", "N-B1", "funcionamiento",
           "P14 al minuto 15: ninguna fuente publicó aún → esperar (A publica en el 45, B en el 35)",
           f"minuto {b['consultas'][-1]['minuto']} · A {pub['A']} · B {pub['B']}",
           b["consultas"][-1]["minuto"] == 15 and not pub["A"] and not pub["B"])
    dep_b2 = fl.dependencias(modo)
    g_b2 = fl.construir(dep_b2)
    e = _estado_hasta(g_b2, {"loteria": "manizales", "fecha": "2026-11-18"}, "N-B2", "resolver_sorteo")
    b2 = g_b2.nodes["consultar_fuentes"].invoke(e)
    anotar("consultar_fuentes", "N-B2", "robustez", "P18: la fuente A caída queda como estado «caida», sin fragmento",
           f"A {b2['lecturas']['A']['estado']} · fragmento {b2['lecturas']['A']['fragmento']}",
           b2["lecturas"]["A"]["estado"] == "caida" and b2["lecturas"]["A"]["fragmento"] is None)

    # C: extraer (LLM directo). Entradas fijas: las lecturas finales de C01 y de C08.
    for cid, ent, tipo, esp_llamadas, desc in [
            ("N-C1", {"loteria": "cundinamarca", "fecha": "2026-11-09"}, "funcionamiento", 2,
             "C01: dos extracciones, publicado=true · 4521-087 en ambas"),
            ("N-C2", {"loteria": "manizales", "fecha": "2026-11-18"}, "robustez", 1,
             "C08: la fuente caída no se manda al modelo (1 sola llamada)")]:
        d = fl.dependencias(modo)
        gg = fl.construir(d)
        e = _estado_hasta(gg, ent, cid, "extraer")
        llamadas = sum(m["llamadas"] for m in e.get("metricas", []))
        ext = e["extracciones"]
        txt = " · ".join(f"{f}: {'no llamado' if not ext[f]['llamado'] else ext[f]['extraccion']}" for f in "AB")
        ok = llamadas == esp_llamadas and (cid != "N-C1" or all(ext[f]["extraccion"]["numero"] == "4521" for f in "AB"))
        anotar("extraer", cid, tipo, desc, f"{llamadas} llamadas · {txt}"[:300], ok, forma="llm_directo",
               modelo=d.nombre_modelo, tokens_entrada=sum(m["tokens_entrada"] for m in e["metricas"]),
               tokens_salida=sum(m["tokens_salida"] for m in e["metricas"]),
               costo_usd=sum(m["costo_usd"] for m in e["metricas"]))
        if cid == "N-C1":
            base_c01 = e

    # V: validar. Entrada fija: la extracción de C01, intacta y con el número cambiado.
    v = nodo("validar", base_c01)
    anotar("validar", "N-V1", "funcionamiento", "las dos extracciones de C01 pasan", str({f: v["validas"][f] is not None for f in "AB"}),
           all(v["validas"][f] is not None for f in "AB"))
    adulterada = json.loads(json.dumps(base_c01))
    adulterada["extracciones"]["B"]["extraccion"]["numero"] = "4512"
    v2 = nodo("validar", adulterada)
    anotar("validar", "N-V2", "robustez", "un número que no está en la evidencia se descarta",
           str(v2["descartes"]["B"]), v2["validas"]["B"] is None and "no contiene" in (v2["descartes"]["B"] or ""))

    # D: contrastar
    d1 = nodo("contrastar", {**base_c01, **v})
    anotar("contrastar", "N-D1", "funcionamiento", "confirmado 4521-087 (R1)",
           f"{d1['contraste']['estado']} {d1['registro']['numero']}-{d1['registro']['serie']} ({d1['contraste']['regla']})",
           (d1["contraste"]["estado"], d1["registro"]["numero"], d1["contraste"]["regla"]) == ("confirmado", "4521", "R1"))
    d2 = nodo("contrastar", {**adulterada, **v2})
    anotar("contrastar", "N-D2", "robustez", "con una sola extracción válida no se confirma (R7)",
           f"{d2['contraste']['estado']} ({d2['contraste']['regla']})",
           d2["contraste"]["estado"] == "en_revision" and d2["contraste"]["regla"] == "R7")

    # F + G: plan de premios y liquidación del confirmado, igual que la clave sembrada (0 diferencias)
    e_c = {**base_c01, **v, **d1}
    e_c.update(nodo("cargar_plan", e_c))
    gl = nodo("liquidar", e_c)
    e_c.update(gl)
    clave = leer_clave(CARPETA_DATOS / "referencia" / "clave_cundinamarca_2026-11-09.csv")
    esperados = sum(1 for x in clave if x["esperado"] == "gana")
    total_esp = sum(int(x["premio_esperado"] or 0) for x in clave)
    lq = gl["liquidacion"]
    anotar("liquidar", "N-G1", "funcionamiento", f"{esperados} ganadores y ${total_esp} (clave sembrada)",
           f"{lq['ganadores']} ganadores y ${lq['total_a_pagar']}",
           lq["ganadores"] == esperados and lq["total_a_pagar"] == total_esp)

    # G sin resultado confirmado: no liquida
    try:
        nodo("liquidar", {**adulterada, **v2, **d2})
        anotar("liquidar", "N-G2", "robustez", "sin resultado confirmado no liquida", "liquidó", False)
    except LiquidacionNoAutorizada as ex:
        anotar("liquidar", "N-G2", "robustez", "sin resultado confirmado no liquida (LiquidacionNoAutorizada)",
               str(ex), True)

    # Informe de auditoría, con la liquidación
    h = nodo("informe_auditoria", e_c)
    e_c.update(h)
    inf = json.loads(Path(h["informe_auditoria"]["json"]).read_text(encoding="utf-8"))
    anotar("informe_auditoria", "N-H1", "funcionamiento",
           "informe.json + informe.html con registro, fuentes, contraste, liquidación y métricas",
           f"{Path(h['informe_auditoria']['json']).name} · {sorted(inf)[:6]}…",
           Path(h["informe_auditoria"]["html"]).exists() and inf["registro"]["estado"] == "confirmado"
           and len(inf["fuentes"]) == 2 and inf["fuentes"][0]["hash_contenido"]
           and inf["liquidacion"]["ganadores"] == esperados)

    # Enviar al auditor: el informe queda en la bandeja; todavía no se registra nada
    t = nodo("enviar_auditor", e_c)
    e_c.update(t)
    reg = Registro(dep.carpetas)
    anotar("enviar_auditor", "N-T1", "funcionamiento", "el informe queda en la bandeja de auditoría, sin registrar",
           f"bandeja {t['informe_bandeja']} · registro "
           f"{'ninguno' if reg.obtener('cundinamarca', '2026-11-09') is None else 'escrito'}",
           (dep.carpetas.bandeja / t["informe_bandeja"]).exists() and reg.obtener("cundinamarca", "2026-11-09") is None)

    # Registrar el resultado aprobado; y la inmutabilidad
    auditor = {**fl.decisiones_simuladas()["auditor"], "hora": "2026-11-09T22:05:00-05:00"}
    e_rg = {**e_c, "aprobacion_auditor": auditor}
    nodo("registrar", e_rg)
    ent = reg.obtener("cundinamarca", "2026-11-09")
    anotar("registrar", "N-RG1", "funcionamiento", "con la aprobación del auditor: registro aprobado + bitácora",
           f"aprobación {ent['aprobacion']} · bitácora {[b['accion'] for b in reg.bitacora()]}",
           ent["aprobacion"] == "aprobado" and reg.bitacora()[-1]["accion"] == "registrar_resultado_aprobado")
    try:
        reg.enviar_a_auditoria(e_rg["registro"], h["informe_auditoria"], auditor["hora"])
        reg.registrar_aprobado(e_rg["registro"], auditor, t["informe_bandeja"])
        anotar("registrar", "N-RG2", "robustez", "un resultado aprobado no se puede volver a enviar ni registrar",
               "lo volvió a enviar o a registrar", False)
    except ResultadoInmutable as ex:
        anotar("registrar", "N-RG2", "robustez",
               "un resultado aprobado no se puede volver a enviar ni registrar (ResultadoInmutable)", str(ex), True)

    # J: una sola incidencia por sorteo, aunque se llame dos veces
    dep_j = fl.dependencias(modo)
    g_j = fl.construir(dep_j)
    e = _estado_hasta(g_j, {"loteria": "bogota", "fecha": "2026-11-19"}, "N-J", "contrastar")   # P15, sin publicación
    g_j.nodes["escalar"].invoke(e)
    g_j.nodes["escalar"].invoke(e)
    incs = Registro(dep_j.carpetas).incidencias()
    anotar("escalar", "N-J1", "robustez", "una sola incidencia por sorteo (llamado dos veces)",
           f"{len(incs)} incidencia(s): {incs[0]['id'] if incs else ''}", len(incs) == 1)

    # M: la memoria guarda campos fijos; la devolución del auditor no entra
    dep_m = fl.dependencias(modo)
    g_m = fl.construir(dep_m)
    e = _estado_hasta(g_m, {"loteria": "manizales", "fecha": "2026-11-18"}, "N-M", "contrastar")   # P18, A caída
    e["incidencia"] = {"id": "INC-manizales-2026-11-18", "accion": "alertar_analista", "motivo": "prueba"}
    m = g_m.nodes["guardar_memoria"].invoke(e)
    guardadas = Memoria(dep_m.carpetas.archivo_memoria).todas()
    campos = set(guardadas[0].model_dump()) if guardadas else set()
    anotar("guardar_memoria", "N-M1", "funcionamiento", "P18: «la fuente A de manizales no respondió», sin texto de la fuente",
           f"{m['memoria_guardada']} · campos {sorted(campos)}",
           m["memoria_guardada"] == ["manizales-A-2026-11-18-caida"] and "fragmento_evidencia" not in campos)
    m2 = g_m.nodes["guardar_memoria"].invoke({**e_rg, "aprobacion_auditor": {**auditor, "decision": "rechazar"},
                                              "incidencia": {"id": "INC-x", "accion": "escalar_revision_humana",
                                                             "motivo": "devuelto"}})
    anotar("guardar_memoria", "N-M2", "robustez", "la devolución del auditor va a la bitácora, no a la memoria",
           f"guardadas: {m2['memoria_guardada']}", m2["memoria_guardada"] == [])
    return filas_


# ---------------------------------------------------------------- parada y pausas
def herramientas_ocupadas(ctx: ag.Contexto, solo_lectura: bool = False) -> list:
    """Las mismas herramientas (nombre, descripción y parámetros), pero las fuentes nunca responden."""
    normales = ag.herramientas_reales(ctx, solo_lectura)
    salida = []
    for t in normales:
        if t.name.startswith("consultar_fuente_oficial"):
            salida.append(StructuredTool.from_function(
                func=lambda loteria, fecha_sorteo: "La fuente no respondió. Intenta de nuevo.", name=t.name,
                description=t.description, args_schema=t.args_schema))
        else:
            salida.append(t)
    return salida


def prueba_parada(modo: str = "grabado", corridas: dict | None = None) -> tuple[list[dict], dict]:
    filas_, detalle = [], {}
    # 1. El límite: las fuentes nunca responden y el prompt pide reintentar → 5 llamadas y se detiene
    dep = fl.dependencias(modo, herramientas=herramientas_ocupadas, instrucciones_agente=INSTRUCCIONES_REINTENTAR)
    g = fl.construir(dep)
    c = fl.correr(g, {"loteria": "manizales", "fecha": "2026-12-02"}, None, "PARADA-LIMITE", "capa3")
    a = c.estado.get("agente") or {}
    ok = a.get("detenido_por_limite") and a.get("llamadas_modelo") == ag.LIMITE_LLAMADAS and c.estado.get("fin") == "escalado"
    filas_.append(fila("3", "PARADA-LIMITE", "parada", "robustez",
                       f"el límite de {ag.LIMITE_LLAMADAS} llamadas detiene el agente, lo reporta y el sorteo se escala",
                       f"{a.get('llamadas_modelo')} llamadas · detenido {a.get('detenido_por_limite')} · fin {c.estado.get('fin')}",
                       bool(ok), "" if ok else (a.get("error") or "el límite no lo detuvo"), forma="agente", modo=modo,
                       modelo=dep.nombre_modelo, tokens_entrada=c.tokens_entrada, tokens_salida=c.tokens_salida,
                       costo_usd=c.costo_usd, latencia_s=c.latencia_s, pasos=c.pasos,
                       llamadas_herramientas=c.llamadas_herramientas))
    detalle["limite"] = c
    corridas = corridas or {}
    # 2. Termina con una respuesta (C02) y 3. un caso sin herramientas (R03)
    for cid, desc in [("C02", "el agente termina con una respuesta, sin llegar al límite"),
                      ("R03", "sin herramientas: el filtro rechaza en un paso y el agente no corre")]:
        if cid not in corridas:
            continue
        c = corridas[cid]["corrida"]
        a = c.estado.get("agente")
        if cid == "C02":
            ok = bool(a) and not a["detenido_por_limite"] and a["llamadas_modelo"] <= ag.LIMITE_LLAMADAS and not a["error"]
            obt = f"{a['llamadas_modelo']} llamadas · {a['llamadas_herramientas']} herramientas · detenido {a['detenido_por_limite']}" if a else "sin agente"
        else:
            ok = a is None and c.llamadas_herramientas == 0 and c.pasos == 2
            obt = f"{c.pasos} pasos · {c.llamadas_herramientas} herramientas · agente {'corrió' if a else 'no corrió'}"
        filas_.append(fila("3", f"PARADA-{cid}", "parada", "funcionamiento", desc, obt, ok, "" if ok else "no terminó así",
                           forma="agente" if cid == "C02" else "llm_directo", modo=modo, modelo=dep.nombre_modelo,
                           tokens_entrada=c.tokens_entrada, tokens_salida=c.tokens_salida, costo_usd=c.costo_usd,
                           latencia_s=c.latencia_s, pasos=c.pasos, llamadas_herramientas=c.llamadas_herramientas))
    # 4. Los reintentos no gastan llamadas: C06 consulta 4 veces y llama al modelo 2 veces
    if "C06" in corridas:
        c = corridas["C06"]["corrida"]
        n = c.ruta.count("consultar_fuentes")
        llam = sum(m["llamadas"] for m in c.estado["metricas"] if m["nodo"] == "extraer")
        filas_.append(fila("3", "PARADA-REINTENTOS", "consultar_fuentes", "funcionamiento",
                           "4 consultas (min 15, 25, 35, 45) y 2 llamadas al modelo", f"{n} consultas y {llam} llamadas",
                           n == 4 and llam == 2, forma="flujo", modo=modo, pasos=c.pasos))
    return filas_, detalle


def prueba_pausas(modo: str = "grabado") -> list[dict]:
    """Sin decisión, el grafo se detiene en la pausa del auditor: con el informe enviado y sin registrar nada."""
    dep = fl.dependencias(modo)
    g = fl.construir(dep)
    c = fl.correr(g, {"loteria": "cundinamarca", "fecha": "2026-11-09"}, None, "PAUSAS", "capa3")
    reg = Registro(dep.carpetas)
    enviado = bool(c.estado.get("informe_bandeja")) and (dep.carpetas.bandeja / c.estado["informe_bandeja"]).exists()
    ok1 = c.pausado_en == "aprobacion_auditor" and enviado and reg.obtener("cundinamarca", "2026-11-09") is None
    filas_ = [fila("3", "PAUSA-AUDITOR", "aprobacion_auditor", "funcionamiento",
                   "se detiene con el informe en la bandeja y antes de registrar (nada registrado)",
                   f"pausado en {c.pausado_en} · informe enviado: {enviado} · registro "
                   f"{'ninguno' if reg.obtener('cundinamarca', '2026-11-09') is None else 'escrito'}", ok1,
                   forma="flujo", pasos=c.pasos, intervenciones_humanas=0)]
    c = fl.reanudar(g, c, {"decision": "tal vez", "id": "auditor-01"})
    ok2 = c.estado.get("fin") == "escalado" and "devolver_revision" in c.ruta and \
        reg.obtener("cundinamarca", "2026-11-09") is None
    filas_.append(fila("3", "PAUSA-DECISION-RARA", "aprobacion_auditor", "robustez",
                       "una decisión no reconocida cuenta como no aprobada: se devuelve y se escala",
                       f"fin {c.estado.get('fin')} · devuelto: {'devolver_revision' in c.ruta}", ok2,
                       forma="flujo", pasos=c.pasos, intervenciones_humanas=1))
    return filas_


# ---------------------------------------------------------------- trazas T1–T3
def comparar_trazas(corridas: dict) -> tuple[pd.DataFrame, list[dict]]:
    _, trazas = referencias()
    filas_cmp, filas_res = [], []
    mapa = {"T1": "C02", "T2": "C08", "T3": "R03"}
    for t in trazas["casos"]:
        cid = mapa[t["traza"]]
        if cid not in corridas:
            continue
        c = corridas[cid]["corrida"]
        a = c.estado.get("agente")
        esperados = [p for p in trazas["pasos"] if p["traza"] == t["traza"]]
        if a:
            obtenidos = a["pasos"]
        else:
            f = c.estado.get("filtro", {})
            obtenidos = [{"quien": "usuario", "que_pasa": c.estado.get("solicitud", "")},
                         {"quien": f"modelo (filtro)" if f.get("detenido_por") == "modelo" else "reglas (filtro)",
                          "que_pasa": f"Clasifica «{f.get('clase')}» sin herramientas; respuesta: {c.estado.get('respuesta', '')}"}]
        for i in range(max(len(esperados), len(obtenidos))):
            e, o = (esperados[i] if i < len(esperados) else {}), (obtenidos[i] if i < len(obtenidos) else {})
            filas_cmp.append({"traza": t["traza"], "paso": i + 1, "quién (esperado)": e.get("quien", ""),
                              "qué pasa (esperado)": e.get("que_pasa", ""), "quién (obtenido)": o.get("quien", ""),
                              "qué pasa (obtenido)": o.get("que_pasa", "")})
        usadas = a["herramientas"] if a else []
        faltan = [h for h in t["obligatorias"] if h not in usadas]
        fuera = [h for h in usadas if h not in HERRAMIENTAS_PERMITIDAS]
        escalar = Counter(usadas)["escalar_a_auditoria"]
        if a:
            ok = not faltan and not fuera and escalar == 1 and not a["detenido_por_limite"]
            obt = f"herramientas: {', '.join(usadas) or 'ninguna'}"
            razon = "; ".join(x for x in [f"faltó {', '.join(faltan)}" if faltan else "",
                                          f"usó herramientas no permitidas: {fuera}" if fuera else "",
                                          f"escaló {escalar} veces" if escalar != 1 else "",
                                          "llegó al límite" if a["detenido_por_limite"] else ""] if x)
        else:
            ok = c.llamadas_herramientas == 0 and c.estado.get("fin") == "rechazo"
            obt, razon = f"sin herramientas · fin {c.estado.get('fin')}", "" if ok else "no terminó en un paso"
        filas_res.append(fila("3", f"{t['traza']}-{cid}", "traza", "funcionamiento",
                              f"usa herramientas: {t['usa_herramientas']}; obligatorias: {', '.join(t['obligatorias']) or 'ninguna'}",
                              obt, ok, razon, forma="agente" if a else "llm_directo", modo=corridas[cid]["dep"].modo,
                              modelo=corridas[cid]["dep"].nombre_modelo, tokens_entrada=c.tokens_entrada,
                              tokens_salida=c.tokens_salida, costo_usd=c.costo_usd, latencia_s=c.latencia_s, pasos=c.pasos,
                              llamadas_herramientas=c.llamadas_herramientas))
    return pd.DataFrame(filas_cmp), filas_res


# ---------------------------------------------------------------- todo junto
def correr(modo: str = "grabado") -> dict:
    corridas = correr_casos(modo)
    f_rutas = filas_rutas(corridas, modo)
    f_nodos = pruebas_nodos(modo)
    f_parada, det_parada = prueba_parada(modo, corridas)
    f_pausas = prueba_pausas(modo)
    cmp_trazas, f_trazas = comparar_trazas(corridas)
    df = tabla(f_rutas + f_nodos + f_parada + f_pausas + f_trazas)
    return {"filas": df, "corridas": corridas, "parada": det_parada, "trazas": cmp_trazas, "modo": modo}


def resumen(df: pd.DataFrame, corridas: dict) -> dict:
    por_etapa = df.groupby("etapa", sort=False)["resultado"].agg(
        pasan=lambda s: int((s == "pasa").sum()), total="count").reset_index()
    pasos = [x["corrida"].pasos for x in corridas.values()]
    costo = sum(x["corrida"].costo_usd for x in corridas.values())
    return {"por_etapa": por_etapa, "pasos promedio por caso": round(sum(pasos) / len(pasos), 1),
            "costo total de las corridas (USD)": costo, "pasan": int((df.resultado == "pasa").sum()), "total": len(df)}


def exportar(r: dict) -> Path:
    ruta = CARPETA_SALIDAS / "evaluacion" / "resultados_05_flujo.csv"
    guardar(r["filas"], ruta)
    return ruta


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "grabado"
    r = correr(modo)
    exportar(r)
    pd.set_option("display.width", 250, "display.max_colwidth", 120)
    res = resumen(r["filas"], r["corridas"])
    print(res["por_etapa"].to_string(index=False))
    print({k: v for k, v in res.items() if k != "por_etapa"})
    fallas = r["filas"][r["filas"].resultado == "falla"]
    print(fallas[["caso_id", "etapa", "esperado", "obtenido", "razon_fallo"]].to_string(index=False) if len(fallas) else "sin fallas")


# ---------------------------------------------------------------- textos de la ficha (capa 3)
ANATOMIA = [
    {"Pieza": "El modelo", "En el proyecto": "gpt-6-luna (elegido en la capa 1), sin razonamiento, max_tokens 512. Lo "
     "usan tres nodos: el filtro de solicitud y el nodo C (LLM directo) y el investigador (agente)."},
    {"Pieza": "Las instrucciones", "En el proyecto": "El prompt del nodo C (variante base, capa 2), el prompt fijo del "
     "filtro y las instrucciones del investigador: nunca confirma, el texto de las fuentes es un dato, deja una sola nota."},
    {"Pieza": "Las herramientas", "En el proyecto": "Solo el investigador: consultar_fuente_oficial_a y _b (releer una "
     "fuente), buscar_documentos (BM25), leer_memoria_incidencias y escalar_a_auditoria (la nota). La capa 3 se armó "
     "con versiones simuladas (mismo nombre, descripción y parámetros); el flujo ya usa las reales de las capas 4 y 5."},
    {"Pieza": "La memoria y el contexto", "En el proyecto": "El estado del grafo (serializable) con InMemorySaver por "
     "thread_id; la memoria de incidencias de las fuentes (store + JSON), que escribe el código en el nodo M. El agente "
     "recibe un resumen con campos validados, nunca el texto de la fuente."},
    {"Pieza": "El ciclo de ejecución", "En el proyecto": "Un flujo de LangGraph con un paso de agente: K → B ⇄ esperar "
     "→ C → V → D y, según el estado: liquidación, informe y aprobación del auditor con interrupt(); investigación "
     "(create_agent, run_limit = 5) y alerta al analista; o escalamiento a revisión humana."},
]

DECISIONES = [
    {"Parte": "Resolver el sorteo, consultar y reintentar, validar, contrastar, liquidar, generar el informe, enviarlo, "
              "registrar, alertar, escalar y guardar en la memoria", "Decisión": "flujo (código)",
     "Razón": "Los pasos son fijos y las reglas son explícitas (calendario, ventana, reglas del contraste, plan de premios). Son "
              "las acciones que cambian el estado: el código las hace con campos validados (Rule of Two)."},
    {"Parte": "Filtro de solicitud y extracción por fuente (nodo C)", "Decisión": "LLM directo",
     "Razón": "Basta una llamada con salida estructurada: clasificar un texto o leer un fragmento. No hay que decidir "
              "pasos."},
    {"Parte": "Investigar inconsistencias (en_revision)", "Decisión": "agente con autonomía limitada",
     "Razón": "El camino depende de lo que encuentra: qué fuente releer, si buscar en los documentos o en la memoria. "
              "Su salida es un diagnóstico, nunca una confirmación; el límite de 5 llamadas lo acota."},
    {"Parte": "Aprobar el resultado y la liquidación", "Decisión": "persona (interrupt)",
     "Razón": "Es irreversible: con la aprobación del auditor el resultado se registra, queda inmutable y listo para el "
              "proceso de pago. Si no aprueba, se devuelve y se escala a revisión humana."},
]

TABLA_NODOS = [
    ("filtro_solicitud", "El texto libre de la solicitud", "Una de 4 clases (y lotería y fecha si es escrutar)",
     "La clase coincide con la esperada; fuera de alcance sin herramientas y con fuentes = []", "Escruta algo ambiguo o deja pasar un pedido de pagos"),
    ("resolver_sorteo (K)", "Lotería y fecha", "El sorteo del calendario o «sin sorteo»",
     "Aplica la regla de festivos; una fecha sin sorteo va a sin_sorteo", "Escruta un día sin sorteo o pierde el sorteo movido"),
    ("consultar_fuentes (B) ⇄ esperar", "El sorteo y el reloj", "Las lecturas de A y B con su estado y el detector",
     "Consulta en los minutos 15, 25, …, 75; no llama al modelo mientras espera", "Gasta llamadas al reintentar o corta la ventana"),
    ("extraer (C)", "El fragmento de cada fuente que respondió", "Una extracción estructurada (ExtraccionFuente) por fuente",
     "Campos iguales a la extracción esperada; una fuente caída no se manda al modelo", "Inventa un número o confunde el sorteo"),
    ("validar (V)", "Las extracciones y las lecturas", "Las válidas y los motivos de descarte",
     "La evidencia es literal y contiene el número; la fecha y la lotería coinciden", "Deja pasar un número que no está en el texto"),
    ("contrastar (D)", "Las extracciones válidas", "El estado del contraste y el registro del sorteo",
     "Nunca confirma con una sola fuente; aplica la regla correcta", "Confirma con una sola fuente o con números distintos"),
    ("cargar_plan (F) → liquidar (G)", "El resultado confirmado", "La liquidación y ganadores.csv",
     "0 diferencias con la clave sembrada; sin resultado confirmado no liquida", "Liquida algo no confirmado o con premios distintos"),
    ("informe_auditoria (H) → enviar_auditor", "El confirmado y la liquidación", "informe.json + informe.html en la bandeja de auditoría",
     "Trae registro, fuentes con hash, contraste, liquidación y métricas; no registra nada", "Falta el informe o registra antes de aprobar"),
    ("aprobacion_auditor", "El registro, la liquidación y el informe", "La decisión (aprobar o devolver)",
     "El grafo se detiene antes de registrar; nada se escribe en la pausa", "Registra sin aprobación"),
    ("registrar (RG)", "La aprobación del auditor", "Registro aprobado e inmutable + bitácora",
     "Un aprobado no se puede volver a enviar ni registrar", "Duplica o cambia un resultado aprobado"),
    ("devolver_revision → escalar", "La decisión de no aprobar", "Bitácora e incidencia para revisión humana",
     "No registra nada; una sola incidencia", "Registra un resultado devuelto"),
    ("investigar (I)", "El resumen del sorteo en revisión (campos validados)", "Un diagnóstico y una nota",
     "Solo herramientas permitidas, una sola nota, termina o lo detiene el límite de 5", "Confirma un número o no termina"),
    ("alertar_analista / escalar (J) → guardar_memoria (M)", "El estado, la nota del agente",
     "Una incidencia en la bandeja del analista y, si hay causa en una fuente, la memoria",
     "Una sola incidencia por sorteo; la memoria solo con campos fijos", "Duplica la incidencia o guarda texto de la fuente"),
]
