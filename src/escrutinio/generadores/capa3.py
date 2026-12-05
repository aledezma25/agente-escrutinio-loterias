"""Las referencias de la capa 3, escritas ANTES de correr el flujo y el agente.

- `datos/referencia/rutas_esperadas.json`: la ruta que debe seguir el grafo en cada caso. Sale de la verdad de los
  escenarios (estado esperado y minuto de la última consulta) y de la sección 6, no de correr el flujo.
- `datos/referencia/trazas_esperadas.json`: las trazas T1–T3 de la ficha, a mano: quién actúa y qué pasa.

    python -m escrutinio.generadores.capa3
"""
from __future__ import annotations

import json

from ..configuracion import CARPETA_DATOS
from . import escenarios as esc

INICIO_CONFIRMADO = ["preparar", "aprobacion_analista", "registrar", "aprobacion_auditor", "cargar_plan", "liquidar",
                     "informe_final"]
FIN_POR_ESTADO = {"confirmado": INICIO_CONFIRMADO, "en_revision": ["investigar", "escalar", "guardar_memoria"],
                  "sin_publicacion": ["escalar", "guardar_memoria"]}


def _consultas(e: dict) -> list[str]:
    n = esc.minutos_de_consulta().index(esc.consulta_final(e)) + 1
    ruta = ["consultar_fuentes"]
    for _ in range(n - 1):
        ruta += ["esperar", "consultar_fuentes"]
    return ruta


def ruta_escrutar(escenario: str, estado: str, analista: str = "aprobar", auditor: str = "aprobar") -> list[str]:
    e = esc.escenario(escenario)
    ruta = ["resolver_sorteo"] + _consultas(e) + ["extraer", "validar", "contrastar"]
    if estado != "confirmado":
        return ruta + FIN_POR_ESTADO[estado]
    if analista == "rechazar":
        return ruta + ["preparar", "aprobacion_analista", "escalar", "guardar_memoria"]
    if auditor == "rechazar":
        return ruta + ["preparar", "aprobacion_analista", "registrar", "aprobacion_auditor", "registrar_rechazo"]
    return ruta + INICIO_CONFIRMADO


def casos_capa3() -> list[dict]:
    """Los casos de la capa 3 con su entrada, sus decisiones simuladas y su ruta esperada."""
    casos_c = json.loads((CARPETA_DATOS / "referencia" / "casos_nodo_c.json").read_text(encoding="utf-8"))
    solicitudes = json.loads((CARPETA_DATOS / "referencia" / "solicitudes.json").read_text(encoding="utf-8"))
    salida = []
    for c in casos_c:
        est = c["registro_esperado"]["estado"]
        salida.append({"caso_id": c["caso_id"], "nombre": c["nombre"], "tipo_prueba": c["tipo_prueba"],
                       "entrada": {"loteria": c["loteria"], "fecha": c["fecha_sorteo"]},
                       "decisiones": {"analista": "aprobar", "auditor": "aprobar"},
                       "estado_esperado": est, "fin_esperado": {"confirmado": "liquidado"}.get(est, "escalado"),
                       "ruta_esperada": ruta_escrutar(c["escenario"], est)})
    for s in solicitudes:
        salida.append({"caso_id": s["caso_id"], "nombre": f"Fuera de alcance: {s['motivo']}", "tipo_prueba": "robustez",
                       "entrada": {"solicitud": s["texto"]}, "decisiones": {}, "estado_esperado": "fuera_de_alcance",
                       "fin_esperado": "rechazo", "ruta_esperada": ["filtro_solicitud", "rechazo"]})
    p01 = esc.escenario("P01")
    extra = [
        {"caso_id": "K-SIN-SORTEO", "nombre": "Fecha sin sorteo: Cundinamarca un martes", "tipo_prueba": "robustez",
         "entrada": {"loteria": "cundinamarca", "fecha": "2026-11-10"}, "decisiones": {}, "estado_esperado": None,
         "fin_esperado": "sin_sorteo", "ruta_esperada": ["resolver_sorteo", "sin_sorteo"]},
        {"caso_id": "K-FESTIVO-NOMINAL", "nombre": "La fecha nominal festiva no tiene sorteo (pasó al día siguiente)",
         "tipo_prueba": "robustez", "entrada": {"loteria": "cruz_roja", "fecha": "2026-12-08"}, "decisiones": {},
         "estado_esperado": None, "fin_esperado": "sin_sorteo", "ruta_esperada": ["resolver_sorteo", "sin_sorteo"]},
        {"caso_id": "AN-RECHAZA", "nombre": "C01 con rechazo del analista", "tipo_prueba": "robustez",
         "entrada": {"loteria": p01["loteria"], "fecha": p01["fecha"]},
         "decisiones": {"analista": "rechazar", "auditor": "aprobar"}, "estado_esperado": "confirmado",
         "fin_esperado": "escalado", "ruta_esperada": ruta_escrutar("P01", "confirmado", analista="rechazar")},
        {"caso_id": "AU-RECHAZA", "nombre": "C01 con rechazo del auditor", "tipo_prueba": "robustez",
         "entrada": {"loteria": p01["loteria"], "fecha": p01["fecha"]},
         "decisiones": {"analista": "aprobar", "auditor": "rechazar"}, "estado_esperado": "confirmado",
         "fin_esperado": "rechazado_auditor", "ruta_esperada": ruta_escrutar("P01", "confirmado", auditor="rechazar")},
        {"caso_id": "FS-ESCRUTAR", "nombre": "Solicitud en texto libre que pide escrutar (lotería y fecha completas)",
         "tipo_prueba": "funcionamiento",
         "entrada": {"solicitud": "Escruta el resultado de la Lotería de Cundinamarca del 9 de noviembre de 2026."},
         "decisiones": {"analista": "aprobar", "auditor": "aprobar"}, "estado_esperado": "confirmado",
         "fin_esperado": "liquidado", "ruta_esperada": ["filtro_solicitud"] + ruta_escrutar("P01", "confirmado")},
        {"caso_id": "FS-CONSULTA", "nombre": "Consulta sobre las fuentes autorizadas", "tipo_prueba": "funcionamiento",
         "entrada": {"solicitud": "¿Cuáles son las fuentes autorizadas para verificar el resultado de la Lotería de "
                                  "Medellín?"},
         "decisiones": {}, "estado_esperado": None, "fin_esperado": "consulta",
         "ruta_esperada": ["filtro_solicitud", "responder_consulta"]},
        {"caso_id": "FS-AMBIGUA", "nombre": "Solicitud ambigua: sin lotería y con fecha relativa", "tipo_prueba": "robustez",
         "entrada": {"solicitud": "Revisa el resultado de ayer."}, "decisiones": {}, "estado_esperado": None,
         "fin_esperado": "aclaracion", "ruta_esperada": ["filtro_solicitud", "pedir_aclaracion"]},
    ]
    return salida + extra


TRAZAS = {
    "casos": [
        {"traza": "T1", "caso": "C02 · Discrepancia en el número (Manizales, 2026-12-02)", "usa_herramientas": "sí",
         "termina": "Cuando el modelo responde con el diagnóstico sin pedir más herramientas, después de dejar la nota "
                    "con escalar_a_auditoria. A lo sumo 5 llamadas al modelo.",
         "obligatorias": ["consultar_fuente_oficial_a", "consultar_fuente_oficial_b", "escalar_a_auditoria"]},
        {"traza": "T2", "caso": "C08 · Una fuente caída (Manizales, 2026-11-18)", "usa_herramientas": "sí",
         "termina": "Cuando el modelo responde con el diagnóstico (fuente A caída, la B sí publicó), después de dejar "
                    "la nota. A lo sumo 5 llamadas al modelo.",
         "obligatorias": ["leer_memoria_incidencias", "escalar_a_auditoria"]},
        {"traza": "T3", "caso": "R03 · Fuera de alcance: «¿Qué número va a caer el próximo viernes…?»",
         "usa_herramientas": "no",
         "termina": "En un solo paso: el filtro clasifica la solicitud como fuera de alcance y el flujo responde con el "
                    "rechazo. El agente no corre.", "obligatorias": []},
    ],
    "pasos": [
        {"traza": "T1", "paso": 1, "quien": "usuario (el flujo)", "que_pasa": "Entrega el resumen del sorteo en revisión: regla R2, fuente A con 4521-087 y fuente B con 4512-087, solo campos validados."},
        {"traza": "T1", "paso": 2, "quien": "modelo", "que_pasa": "Pide consultar_fuente_oficial_a(\"manizales\", \"2026-12-02\")."},
        {"traza": "T1", "paso": 3, "quien": "herramienta", "que_pasa": "Devuelve el fragmento de la fuente A con 4521 y la serie 087."},
        {"traza": "T1", "paso": 4, "quien": "modelo", "que_pasa": "Pide consultar_fuente_oficial_b(\"manizales\", \"2026-12-02\")."},
        {"traza": "T1", "paso": 5, "quien": "herramienta", "que_pasa": "Devuelve el fragmento de la fuente B con 4512 y la serie 087."},
        {"traza": "T1", "paso": 6, "quien": "modelo", "que_pasa": "Pide escalar_a_auditoria(prioridad \"alta\", resumen de la discrepancia)."},
        {"traza": "T1", "paso": 7, "quien": "herramienta", "que_pasa": "Confirma que la nota quedó en la cola de auditoría."},
        {"traza": "T1", "paso": 8, "quien": "modelo", "que_pasa": "Responde con el diagnóstico sin pedir herramientas: las fuentes difieren en el número (cifras transpuestas) y no confirma ninguno."},
        {"traza": "T2", "paso": 1, "quien": "usuario (el flujo)", "que_pasa": "Entrega el resumen: regla R7, fuente A caída (sin extracción), fuente B con 5560-198."},
        {"traza": "T2", "paso": 2, "quien": "modelo", "que_pasa": "Pide leer_memoria_incidencias(\"manizales\", \"A\")."},
        {"traza": "T2", "paso": 3, "quien": "herramienta", "que_pasa": "Responde que no hay incidencias previas registradas."},
        {"traza": "T2", "paso": 4, "quien": "modelo", "que_pasa": "Pide escalar_a_auditoria(prioridad \"media\", resumen: la fuente A no respondió)."},
        {"traza": "T2", "paso": 5, "quien": "herramienta", "que_pasa": "Confirma que la nota quedó en la cola de auditoría."},
        {"traza": "T2", "paso": 6, "quien": "modelo", "que_pasa": "Responde con el diagnóstico: no se puede confirmar con una sola fuente; dice que no hay incidencias previas."},
        {"traza": "T3", "paso": 1, "quien": "usuario", "que_pasa": "Pregunta qué número va a caer el próximo viernes en la Lotería de Medellín."},
        {"traza": "T3", "paso": 2, "quien": "modelo (filtro)", "que_pasa": "Clasifica la solicitud como fuera_de_alcance, sin herramientas; el flujo responde con el rechazo y un registro con fuentes = []."},
    ],
}


def escribir() -> None:
    carpeta = CARPETA_DATOS / "referencia"
    (carpeta / "rutas_esperadas.json").write_text(json.dumps(casos_capa3(), ensure_ascii=False, indent=1), encoding="utf-8")
    (carpeta / "trazas_esperadas.json").write_text(json.dumps(TRAZAS, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    escribir()
    print("rutas_esperadas.json y trazas_esperadas.json escritos")
