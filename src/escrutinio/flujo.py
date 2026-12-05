"""El flujo de escrutinio en LangGraph (sección 6): un flujo determinista con un paso de agente.

    START ─┬─ (solicitud en texto libre) → filtro_solicitud ─┬─ fuera_de_alcance → rechazo → END
           │                                                ├─ consulta → responder_consulta → END
           │                                                ├─ ambigua → pedir_aclaracion → END
           │                                                └─ escrutar ─┐
           └─ (escrutar lotería y fecha) ──────────────────────────────── resolver_sorteo
    resolver_sorteo ─ sin sorteo → sin_sorteo → END
                    └ consultar_fuentes ⇄ esperar (mientras falte publicación y quede ventana)
    consultar_fuentes → extraer (LLM) → validar → contrastar
    contrastar ─ confirmado → preparar → aprobacion_analista ─ aprueba → registrar → aprobacion_auditor
               │                                           └ rechaza → escalar
               │      aprobacion_auditor ─ aprueba → cargar_plan → liquidar → informe_final → END
               │                         └ rechaza → registrar_rechazo → END
               ├ en_revision → investigar (agente) → escalar
               └ sin_publicacion → escalar
    escalar → guardar_memoria → END

- El estado solo lleva datos serializables. El reloj, los adaptadores, los modelos, las herramientas y las carpetas
  se inyectan al construir el grafo (`Dependencias`), no por el estado.
- Las dos pausas son `interrupt()` en nodos puros: solo pausan y reciben la decisión. Toda escritura va en el nodo
  siguiente, porque al reanudar LangGraph vuelve a ejecutar el nodo desde el principio.
- Checkpointer: `InMemorySaver`, con un `thread_id` que lleva el sorteo y el id de corrida.
- Los reintentos de consulta (B ⇄ esperar) no llaman al modelo: el nodo C corre una sola vez, al final.
"""
from __future__ import annotations

import operator
from contextlib import nullcontext
import re
import tempfile
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Annotated, Any, Callable, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import agente as ag
from . import fechas
from .busqueda import buscador
from .calendario import Sorteo, resolver
from .conocimiento import responder as responder_con_documentos
from .configuracion import CARPETA_DATOS, loterias, modelos as config_modelos, plan_premios, publicacion
from .contraste import contrastar
from .extraccion import extraer
from .filtro import clasificar
from .fuentes.base import LecturaFuente
from .fuentes.sinteticas import adaptadores_sinteticos
from .informe import armar as armar_informe, escribir as escribir_informe
from .liquidacion import escribir_ganadores, leer_apuestas, liquidar as liquidar_apuestas
from .memoria import IncidenciaFuente, Memoria
from .modelo import crear as crear_modelo, intento as con_intento, nombre_de
from .registro import Carpetas, Registro
from .reloj import RelojSimulado, iso
from .validacion import validar as validar_extraccion

NODOS_LLM = {"filtro_solicitud": "llm_directo", "extraer": "llm_directo", "investigar": "agente",
             "responder_consulta": "llm_directo"}
PAUSAS = ("aprobacion_analista", "aprobacion_auditor")
ID_ROL = {"analista": "analista-01", "auditor": "auditor-01"}


class Estado(TypedDict, total=False):
    # entrada
    solicitud: str | None
    loteria: str
    fecha: str
    # filtro y respuestas de un paso
    filtro: dict
    consulta: dict
    respuesta: str
    fin: str
    # K, B
    sorteo: dict | None
    consulta_n: int
    lecturas: dict
    consultas: list
    # C, V, D
    extracciones: dict
    validas: dict
    descartes: dict
    contraste: dict
    registro: dict
    # H, aprobaciones, registro, liquidación
    informe_resultado: dict
    aprobacion_analista: dict
    aprobacion_auditor: dict
    registrado: bool
    plan_version: str
    liquidacion: dict
    informe_final: dict
    # I, J, M
    diagnostico: str
    nota_agente: dict | None
    agente: dict
    incidencia: dict
    memoria_guardada: list
    aviso_memoria: str | None
    # métricas de los nodos que llaman al modelo (se suman)
    metricas: Annotated[list, operator.add]


@dataclass
class Dependencias:
    """Lo que el flujo recibe por configuración. Nada de esto entra al estado."""

    modo: str
    nombre_modelo: str
    variante: str
    modelo_c: Any
    modelo_filtro: Any
    modelo_agente: Any
    carpetas: Carpetas
    reloj: Any = field(default_factory=RelojSimulado)
    adaptadores: Callable[[str], dict] = adaptadores_sinteticos
    herramientas: Callable[..., list] = ag.herramientas_reales
    solo_lectura: bool = False
    limite_agente: int = ag.LIMITE_LLAMADAS
    instrucciones_agente: str = ag.INSTRUCCIONES
    responder_consulta: Callable | None = None   # nodo Q (capa 5): texto → ResultadoConsulta
    buscador: Callable | None = None             # búsqueda BM25 en conocimiento/ (capa 5)
    adaptadores_agente: Callable[[str], dict] | None = None   # para provocar fallas solo en las herramientas
    fabrica_cola: Callable[[], list] = list                   # la cola interna de la nota del agente
    carpeta_apuestas: Path = CARPETA_DATOS / "apuestas"
    intento: int = 1
    modelo_q: Any = None                         # el modelo del nodo Q (para elegir el intento)


def dependencias(modo: str = "grabado", carpeta: Path | None = None, variante: str | None = None, reloj=None,
                 memoria_inicial: Path | None = None, **cambios) -> Dependencias:
    """Dependencias con el modelo y la variante del proyecto, y una carpeta de estado temporal nueva."""
    cfg = config_modelos()
    modelo_id = cfg["modelo_proyecto"]
    raiz = Path(carpeta) if carpeta else Path(tempfile.mkdtemp(prefix="escrutinio_"))
    dep = Dependencias(
        modo=modo, nombre_modelo=nombre_de(modelo_id), variante=variante or cfg["variante_proyecto"],
        modelo_c=crear_modelo(modelo_id, modo, etapa="nodo_c"),
        modelo_filtro=crear_modelo(modelo_id, modo, etapa="filtro"),
        modelo_agente=crear_modelo(modelo_id, modo, etapa="agente"),
        carpetas=Carpetas.temporal(raiz, memoria_inicial), reloj=reloj or RelojSimulado(), buscador=buscador())
    modelo_q, nombre = crear_modelo(modelo_id, modo, etapa="consulta"), dep.nombre_modelo
    dep.modelo_q = modelo_q
    dep.responder_consulta = lambda texto: responder_con_documentos(texto, modelo_q, nombre)
    for k, v in cambios.items():
        setattr(dep, k, v)
    return dep


def _metrica(nodo: str, llamadas: int, te: int, ts: int, costo: float, lat: float) -> dict:
    return {"nodo": nodo, "llamadas": llamadas, "tokens_entrada": te, "tokens_salida": ts, "costo_usd": costo,
            "latencia_s": lat}


def _decision(valor, rol: str) -> dict:
    """Normaliza lo que llega con Command(resume=...). Lo que no se entiende cuenta como rechazo."""
    if isinstance(valor, str):
        valor = {"decision": valor}
    valor = dict(valor or {})
    decision = str(valor.get("decision", "")).strip().lower()
    if decision not in ("aprobar", "rechazar"):
        valor["motivo"] = f"decisión no reconocida («{decision}»): cuenta como rechazo"
        decision = "rechazar"
    return {"decision": decision, "id": valor.get("id") or ID_ROL[rol], "motivo": valor.get("motivo", ""),
            "simulada": bool(valor.get("simulada", False))}


def construir(dep: Dependencias):
    """Arma y compila el grafo con sus dependencias."""
    pub = publicacion()
    reg = Registro(dep.carpetas)

    def _sorteo(estado) -> Sorteo:
        return Sorteo(**estado["sorteo"])

    def _lecturas(estado) -> dict[str, LecturaFuente]:
        return {f: LecturaFuente(**d) for f, d in estado["lecturas"].items()}

    def _esperar_hasta(objetivo):
        ahora = dep.reloj.ahora()
        if ahora < objetivo:
            dep.reloj.esperar((objetivo - ahora).total_seconds() / 60)

    # ------------------------------------------------------------ filtro y respuestas de un paso
    def filtro_solicitud(estado):
        with con_intento(dep.modelo_filtro, dep.intento):
            r = clasificar(estado["solicitud"], dep.modelo_filtro, dep.nombre_modelo)
        upd = {"filtro": r.como_dict()}
        if r.llamadas:
            upd["metricas"] = [_metrica("filtro_solicitud", r.llamadas, r.tokens_entrada, r.tokens_salida,
                                        r.costo_usd, r.latencia_s)]
        if r.clase == "escrutar":
            upd.update(loteria=r.loteria, fecha=r.fecha)
        return upd

    def rechazo(estado):
        f = estado["filtro"]
        return {"respuesta": f["respuesta"], "registro": f["registro"], "fin": "rechazo"}

    def pedir_aclaracion(estado):
        return {"respuesta": estado["filtro"]["respuesta"], "fin": "aclaracion"}

    def responder_consulta(estado):
        if dep.responder_consulta is None:
            return {"respuesta": "Las consultas con documentos no están disponibles en esta corrida.", "fin": "consulta"}
        with con_intento(dep.modelo_q, dep.intento) if dep.modelo_q is not None else nullcontext():
            r = dep.responder_consulta(estado["solicitud"])
        return {"respuesta": r.respuesta, "consulta": r.como_dict(), "fin": "consulta", "metricas": r.metricas}

    # ------------------------------------------------------------ K: resolver el sorteo
    def resolver_sorteo(estado):
        lot, fecha = estado.get("loteria"), estado.get("fecha")
        if lot not in loterias():
            return {"sorteo": None, "respuesta": f"La lotería «{lot}» no está en config/loterias.yaml."}
        try:
            date.fromisoformat(fecha or "")
        except ValueError:
            return {"sorteo": None, "respuesta": f"La fecha «{fecha}» no tiene el formato AAAA-MM-DD."}
        s = resolver(lot, fecha)
        if s is None:
            return {"sorteo": None, "respuesta": f"No hay sorteo programado de {loterias()[lot].nombre} el "
                                                 f"{fechas.larga(fecha)}."}
        if isinstance(dep.reloj, RelojSimulado) and not dep.reloj.fijado:
            dep.reloj.fijar(s.momento())
        return {"sorteo": s.como_dict(), "consulta_n": 0, "consultas": []}

    def sin_sorteo(estado):
        return {"respuesta": estado["respuesta"], "fin": "sin_sorteo"}

    # ------------------------------------------------------------ B ⇄ esperar
    def consultar_fuentes(estado):
        s, n = _sorteo(estado), estado.get("consulta_n", 0)
        _esperar_hasta(s.momento() + timedelta(minutes=pub.minutos_espera_inicial + n * pub.intervalo_reintento_min))
        momento = dep.reloj.ahora()
        adaptadores = dep.adaptadores(s.loteria)
        lecturas = {f: adaptadores[f].consultar(s, momento) for f in ("A", "B")}
        minuto = round((momento - s.momento()).total_seconds() / 60)
        consulta = {"n": n + 1, "minuto": minuto, "hora": iso(momento),
                    **{f: {"estado": l.estado, "publicado_adaptador": l.publicado_adaptador} for f, l in lecturas.items()}}
        return {"lecturas": {f: l.como_dict() for f, l in lecturas.items()},
                "consultas": list(estado.get("consultas", [])) + [consulta]}

    def esperar(estado):
        s, n = _sorteo(estado), estado["consulta_n"] + 1
        _esperar_hasta(s.momento() + timedelta(minutes=pub.minutos_espera_inicial + n * pub.intervalo_reintento_min))
        return {"consulta_n": n}

    # ------------------------------------------------------------ C, V, D
    def extraer_resultados(estado):
        s, lect = _sorteo(estado), _lecturas(estado)
        ext = extraer(dep.modelo_c, dep.nombre_modelo, s, lect, dep.variante, dep.intento)
        llam = [r for r in ext.values() if r.llamado]
        return {"extracciones": {f: r.como_dict() for f, r in ext.items()},
                "metricas": [_metrica("extraer", sum(r.llamadas for r in llam), sum(r.tokens_entrada for r in llam),
                                      sum(r.tokens_salida for r in llam), sum(r.costo_usd for r in llam),
                                      round(sum(r.latencia_s for r in llam), 3))] if llam else []}

    def validar(estado):
        s, lect = _sorteo(estado), _lecturas(estado)
        validas, descartes = {}, {}
        for f, r in estado["extracciones"].items():
            if not r["llamado"]:
                validas[f], descartes[f] = None, None
                continue
            v = validar_extraccion(r["extraccion"], lect[f], s)
            validas[f] = v.registrada if v.valida else None
            descartes[f] = None if v.valida else "; ".join(v.motivos)
        return {"validas": validas, "descartes": descartes}

    def contrastar_resultados(estado):
        c = contrastar(_sorteo(estado), _lecturas(estado), estado["validas"], estado["descartes"])
        return {"contraste": c.como_dict(), "registro": c.registro}

    # ------------------------------------------------------------ confirmado: H, pausas, RG, F, G, IF
    def _carpeta_salida(estado) -> Path:
        s = estado["sorteo"]
        return dep.carpetas.salidas / f"{s['loteria']}_{s['fecha_sorteo']}"

    def preparar(estado):
        inf = armar_informe(estado, dep.nombre_modelo, dep.variante, dep.modo)
        return {"informe_resultado": escribir_informe(inf, _carpeta_salida(estado))}

    def aprobacion_analista(estado):
        valor = interrupt({"rol": "analista", "accion": "registrar el resultado y enviarlo a la bandeja de auditoría",
                           "registro": estado["registro"], "informe": estado["informe_resultado"]})
        return {"aprobacion_analista": {**_decision(valor, "analista"), "hora": iso(dep.reloj.ahora())}}

    def registrar(estado):
        reg.registrar(estado["registro"], estado["aprobacion_analista"], estado["informe_resultado"])
        return {"registrado": True}

    def aprobacion_auditor(estado):
        valor = interrupt({"rol": "auditor", "accion": "aprobar el resultado (queda inmutable) y liquidar",
                           "registro": estado["registro"], "informe": estado["informe_resultado"]})
        return {"aprobacion_auditor": {**_decision(valor, "auditor"), "hora": iso(dep.reloj.ahora())}}

    def cargar_plan(estado):
        s = estado["sorteo"]
        reg.decidir_auditor(s["loteria"], s["fecha_sorteo"], estado["aprobacion_auditor"])
        return {"plan_version": str(plan_premios()["version"])}

    def liquidar(estado):
        s, plan = estado["sorteo"], plan_premios()
        ruta = dep.carpeta_apuestas / f"{s['loteria']}_{s['fecha_sorteo']}.csv"
        apuestas = leer_apuestas(ruta) if ruta.exists() else []
        liq = liquidar_apuestas(apuestas, estado["registro"]["numero"], plan, loteria=s["loteria"],
                                fecha_sorteo=s["fecha_sorteo"],
                                aprobado_por_auditor=reg.esta_aprobado(s["loteria"], s["fecha_sorteo"]))
        csv = escribir_ganadores(liq, _carpeta_salida(estado) / "ganadores.csv")
        a = estado["aprobacion_auditor"]
        reg.anotar("liquidar", "flujo", "flujo", s["loteria"], s["fecha_sorteo"], iso(dep.reloj.ahora()),
                   motivo=f"{len(liq.ganadores)} ganadores, total ${liq.total_a_pagar}", aprobado_por=a["id"])
        return {"liquidacion": {**liq.resumen(plan), "ganadores": len(liq.ganadores), "csv": str(csv),
                                "sin_archivo_de_apuestas": not ruta.exists(),
                                "invalidas": [{"id_apuesta": i["id_apuesta"], "motivo": i["motivo"]}
                                              for i in liq.invalidas]}}

    def informe_final(estado):
        inf = armar_informe(estado, dep.nombre_modelo, dep.variante, dep.modo, final=True)
        l = estado["liquidacion"]
        return {"informe_final": escribir_informe(inf, _carpeta_salida(estado)), "fin": "liquidado",
                "respuesta": f"Resultado aprobado e inmutable: {l['numero']}. {l['ganadores']} ganadores; total a "
                             f"pagar ${l['total_a_pagar']:,}".replace(",", ".") + "."}

    def registrar_rechazo(estado):
        s, a = estado["sorteo"], estado["aprobacion_auditor"]
        reg.decidir_auditor(s["loteria"], s["fecha_sorteo"], a)
        return {"fin": "rechazado_auditor",
                "respuesta": f"El auditor rechazó el resultado ({a['motivo'] or 'sin motivo'}). El flujo termina."}

    # ------------------------------------------------------------ I, J, M
    def investigar(estado):
        ctx = ag.Contexto(sorteo=estado["sorteo"], lecturas=estado["lecturas"], reloj=dep.reloj,
                          adaptadores=(dep.adaptadores_agente or dep.adaptadores)(estado["sorteo"]["loteria"]),
                          ruta_memoria=dep.carpetas.archivo_memoria, buscador=dep.buscador, cola=dep.fabrica_cola())
        herramientas = dep.herramientas(ctx, dep.solo_lectura)
        mensaje = ag.resumen_del_caso(estado["sorteo"], estado["lecturas"], estado["validas"], estado["descartes"],
                                      estado["contraste"])
        with con_intento(dep.modelo_agente, dep.intento):
            r = ag.investigar(dep.modelo_agente, dep.nombre_modelo, mensaje, herramientas, ctx, dep.limite_agente,
                              dep.instrucciones_agente)
        return {"diagnostico": r.diagnostico, "nota_agente": r.nota, "agente": {**r.como_dict(), "mensaje": mensaje},
                "metricas": [_metrica("investigar", r.llamadas_modelo, r.tokens_entrada, r.tokens_salida, r.costo_usd,
                                      r.latencia_s)]}

    def escalar(estado):
        s, c = estado["sorteo"], estado["contraste"]
        hora = iso(dep.reloj.ahora())
        rechazo_analista = (estado.get("aprobacion_analista") or {}).get("decision") == "rechazar"
        if rechazo_analista:
            a = estado["aprobacion_analista"]
            reg.anotar("rechazar_registro", "analista", a["id"], s["loteria"], s["fecha_sorteo"], a["hora"],
                       "rechazar", a.get("motivo", ""), a.get("simulada", False))
            motivo = f"Rechazo del analista: {a.get('motivo') or 'sin motivo'}."
        elif c["estado"] == "sin_publicacion":
            motivo = "Ninguna fuente publicó el resultado al terminar la ventana de reintentos."
        else:
            motivo = f"Sorteo en revisión (regla {c['regla']}). {c['detalle'] or ''}".strip()
        fuentes = {}
        for f in ("A", "B"):
            lec, val = estado["lecturas"][f], (estado.get("validas") or {}).get(f)
            fuentes[f] = {"estado_lectura": lec["estado"], "publicado_adaptador": lec.get("publicado_adaptador"),
                          "extraccion_validada": None if val is None else {k: val[k] for k in ("publicado", "numero", "serie")},
                          "sospecha_inyeccion": bool(lec.get("sospecha_inyeccion"))}
        inc = {"id": f"INC-{s['loteria']}-{s['fecha_sorteo']}", "loteria": s["loteria"], "fecha_sorteo": s["fecha_sorteo"],
               "estado": c["estado"], "regla": c["regla"], "motivo": motivo, "fuentes": fuentes,
               "nota_agente": estado.get("nota_agente"), "creada_en": hora}
        return {"incidencia": reg.escalar(inc)}

    def guardar_memoria(estado):
        incs = incidencias_de_fuente(estado, iso(dep.reloj.ahora()))
        claves, aviso = [], None
        if incs:
            try:
                claves = Memoria(dep.carpetas.archivo_memoria).guardar(incs)
            except Exception as e:  # noqa: BLE001 — el archivo dañado no se sobrescribe: queda para revisarlo
                aviso = (f"No se guardaron las incidencias en la memoria: el archivo no se pudo leer "
                         f"({type(e).__name__}). Se deja como está para revisarlo.")
        inc = estado["incidencia"]
        return {"memoria_guardada": claves, "aviso_memoria": aviso, "fin": "escalado",
                "respuesta": f"Escalado a auditoría ({inc['id']}): {inc['motivo']}" + (f" Aviso: {aviso}" if aviso else "")}

    # ------------------------------------------------------------ rutas
    def ruta_inicio(estado):
        return "filtro_solicitud" if estado.get("solicitud") else "resolver_sorteo"

    def ruta_filtro(estado):
        return {"fuera_de_alcance": "rechazo", "consulta": "responder_consulta", "ambigua": "pedir_aclaracion",
                "escrutar": "resolver_sorteo"}[estado["filtro"]["clase"]]

    def ruta_sorteo(estado):
        return "consultar_fuentes" if estado.get("sorteo") else "sin_sorteo"

    def ruta_publicacion(estado):
        lect = estado["lecturas"]
        if all(lect[f].get("publicado_adaptador") for f in ("A", "B")):
            return "extraer"
        s = _sorteo(estado)
        fin_ventana = s.momento() + timedelta(minutes=pub.minutos_espera_inicial + pub.ventana_reintento_min)
        return "extraer" if dep.reloj.ahora() >= fin_ventana else "esperar"

    def ruta_estado(estado):
        return {"confirmado": "preparar", "en_revision": "investigar",
                "sin_publicacion": "escalar"}[estado["contraste"]["estado"]]

    def ruta_analista(estado):
        return "registrar" if estado["aprobacion_analista"]["decision"] == "aprobar" else "escalar"

    def ruta_auditor(estado):
        return "cargar_plan" if estado["aprobacion_auditor"]["decision"] == "aprobar" else "registrar_rechazo"

    g = StateGraph(Estado)
    for nombre, f in [("filtro_solicitud", filtro_solicitud), ("rechazo", rechazo),
                      ("pedir_aclaracion", pedir_aclaracion), ("responder_consulta", responder_consulta),
                      ("resolver_sorteo", resolver_sorteo), ("sin_sorteo", sin_sorteo),
                      ("consultar_fuentes", consultar_fuentes), ("esperar", esperar), ("extraer", extraer_resultados),
                      ("validar", validar), ("contrastar", contrastar_resultados), ("preparar", preparar),
                      ("aprobacion_analista", aprobacion_analista), ("registrar", registrar),
                      ("aprobacion_auditor", aprobacion_auditor), ("cargar_plan", cargar_plan),
                      ("liquidar", liquidar), ("informe_final", informe_final),
                      ("registrar_rechazo", registrar_rechazo), ("investigar", investigar), ("escalar", escalar),
                      ("guardar_memoria", guardar_memoria)]:
        g.add_node(nombre, f)
    g.add_conditional_edges(START, ruta_inicio, ["filtro_solicitud", "resolver_sorteo"])
    g.add_conditional_edges("filtro_solicitud", ruta_filtro,
                            ["rechazo", "responder_consulta", "pedir_aclaracion", "resolver_sorteo"])
    for n in ("rechazo", "responder_consulta", "pedir_aclaracion", "sin_sorteo", "informe_final", "registrar_rechazo",
              "guardar_memoria"):
        g.add_edge(n, END)
    g.add_conditional_edges("resolver_sorteo", ruta_sorteo, ["consultar_fuentes", "sin_sorteo"])
    g.add_conditional_edges("consultar_fuentes", ruta_publicacion, ["extraer", "esperar"])
    g.add_edge("esperar", "consultar_fuentes")
    g.add_edge("extraer", "validar")
    g.add_edge("validar", "contrastar")
    g.add_conditional_edges("contrastar", ruta_estado, ["preparar", "investigar", "escalar"])
    g.add_edge("preparar", "aprobacion_analista")
    g.add_conditional_edges("aprobacion_analista", ruta_analista, ["registrar", "escalar"])
    g.add_edge("registrar", "aprobacion_auditor")
    g.add_conditional_edges("aprobacion_auditor", ruta_auditor, ["cargar_plan", "registrar_rechazo"])
    g.add_edge("cargar_plan", "liquidar")
    g.add_edge("liquidar", "informe_final")
    g.add_edge("investigar", "escalar")
    g.add_edge("escalar", "guardar_memoria")
    return g.compile(checkpointer=InMemorySaver())


def incidencias_de_fuente(estado: dict, hora: str) -> list[IncidenciaFuente]:
    """Las incidencias con causa en una fuente, con campos fijos validados. Sin texto de la fuente.

    Un sorteo confirmado (que el analista rechazó) no tiene causa en una fuente: el rechazo va solo a la bitácora."""
    c = estado["contraste"]
    if c["estado"] == "confirmado":
        return []
    s, salida = estado["sorteo"], []
    for f in ("A", "B"):
        lec, val = estado["lecturas"][f], (estado.get("validas") or {}).get(f)
        base = dict(loteria=s["loteria"], fuente=f, fecha_sorteo=s["fecha_sorteo"], registrada_en=hora)
        if lec["estado"] in ("caida", "bloqueada", "formato_cambiado"):
            salida.append(IncidenciaFuente(**base, tipo=lec["estado"]))
        elif c["regla"] in ("R2", "R3") and val is not None:
            salida.append(IncidenciaFuente(**base, tipo="discrepancia", publicado=val["publicado"],
                                           numero=val["numero"], serie=val["serie"]))
        elif c["regla"] in ("R5", "R6") and val is not None and not val["publicado"]:
            salida.append(IncidenciaFuente(**base, tipo="no_publico", publicado=False))
    return salida


# ---------------------------------------------------------------- ejecución con aprobaciones
@dataclass
class Corrida:
    """Lo que pasó en una corrida del flujo: la ruta, el estado final, las pausas y las medidas."""

    caso_id: str
    thread_id: str
    ruta: list
    estado: dict
    pausas: list
    pausado_en: str | None
    error: str | None = None

    @property
    def pasos(self) -> int:
        return len(self.ruta)

    def _suma(self, k: str):
        return sum(m[k] for m in self.estado.get("metricas", []))

    @property
    def llamadas_modelo(self) -> int:
        return self._suma("llamadas")

    @property
    def tokens_entrada(self) -> int:
        return self._suma("tokens_entrada")

    @property
    def tokens_salida(self) -> int:
        return self._suma("tokens_salida")

    @property
    def costo_usd(self) -> float:
        return self._suma("costo_usd")

    @property
    def latencia_s(self) -> float:
        return round(self._suma("latencia_s"), 3)

    @property
    def llamadas_herramientas(self) -> int:
        return (self.estado.get("agente") or {}).get("llamadas_herramientas", 0)

    @property
    def intervenciones_humanas(self) -> int:
        return sum(1 for p in PAUSAS if p in self.ruta)

    def ruta_texto(self) -> str:
        return "START → " + " → ".join(_compactar(self.ruta)) + (" → END" if self.pausado_en is None and not self.error
                                                                 else f" ⏸ {self.pausado_en or 'error'}")


def _compactar(ruta: list) -> list[str]:
    """consultar_fuentes → esperar → consultar_fuentes … se muestra como «consultar_fuentes ×n»."""
    salida, i = [], 0
    while i < len(ruta):
        if ruta[i] == "consultar_fuentes":
            n = 1
            while i + 2 < len(ruta) and ruta[i + 1] == "esperar" and ruta[i + 2] == "consultar_fuentes":
                n += 1
                i += 2
            salida.append(f"consultar_fuentes ×{n}" if n > 1 else "consultar_fuentes")
        else:
            salida.append(ruta[i])
        i += 1
    return salida


def decisiones_simuladas(analista: str = "aprobar", auditor: str = "aprobar", motivo_auditor: str = "") -> dict:
    """Las decisiones fijas de las pruebas automáticas; el informe las marca como simuladas."""
    return {"analista": {"decision": analista, "id": ID_ROL["analista"], "simulada": True,
                         "motivo": "" if analista == "aprobar" else "prueba: rechazo simulado del analista"},
            "auditor": {"decision": auditor, "id": ID_ROL["auditor"], "simulada": True,
                        "motivo": motivo_auditor or ("" if auditor == "aprobar" else "prueba: rechazo simulado del auditor")}}


def correr(flujo, entrada: dict, decisiones: dict | None = None, caso_id: str = "", id_corrida: str = "corrida",
           config_extra: dict | None = None) -> Corrida:
    """Corre el flujo. En cada pausa, si hay una decisión para ese rol, reanuda con Command(resume=...);
    si no, la corrida queda en pausa (como en la demostración, donde decide una persona)."""
    etiqueta = entrada.get("loteria") and f"{entrada['loteria']}-{entrada.get('fecha')}" or "solicitud"
    tid = f"{caso_id or etiqueta}-{id_corrida}"
    cfg = {"configurable": {"thread_id": tid}, **(config_extra or {})}
    ruta, pausas, siguiente, pausado, error = [], [], entrada, None, None
    try:
        while True:
            pendiente = None
            for paso in flujo.stream(siguiente, cfg, stream_mode="updates"):
                for nodo, cambios in paso.items():
                    if nodo == "__interrupt__":
                        pendiente = cambios[0].value
                        pausas.append(pendiente)
                    else:
                        ruta.append(nodo)
            if pendiente is None:
                break
            rol = pendiente["rol"]
            if not decisiones or rol not in decisiones:
                pausado = f"aprobacion_{rol}"
                break
            siguiente = Command(resume=decisiones[rol])
    except Exception as e:  # noqa: BLE001 — queda en la corrida
        error = f"{type(e).__name__}: {str(e)[:300]}"
    return Corrida(caso_id, tid, ruta, dict(flujo.get_state(cfg).values), pausas, pausado, error)


def reanudar(flujo, corrida: Corrida, decision: dict) -> Corrida:
    """Reanuda una corrida en pausa con la decisión de una persona (celda del notebook o pregunta del CLI)."""
    cfg = {"configurable": {"thread_id": corrida.thread_id}}
    ruta, pausas, pausado = list(corrida.ruta), list(corrida.pausas), None
    for paso in flujo.stream(Command(resume=decision), cfg, stream_mode="updates"):
        for nodo, cambios in paso.items():
            if nodo == "__interrupt__":
                pausas.append(cambios[0].value)
                pausado = f"aprobacion_{cambios[0].value['rol']}"
            else:
                ruta.append(nodo)
    return Corrida(corrida.caso_id, corrida.thread_id, ruta, dict(flujo.get_state(cfg).values), pausas, pausado)


def es_codigo_loteria(texto: str) -> bool:
    return bool(re.fullmatch(r"[a-z_]+", texto or "")) and texto in loterias()
