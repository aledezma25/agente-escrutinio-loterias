"""Nodo G: liquidación de las apuestas de chance (código determinista, sección 7).

- Todas las modalidades se calculan sobre el número del premio mayor (4 cifras). La serie no interviene.
- Cada apuesta solo puede ganar en la modalidad que apostó.
- «Cualquier orden» = el mismo conjunto de cifras con sus repeticiones (0110 gana con 1001, no con 0111).
- Premio = valor apostado × pago por peso de la modalidad. Solo enteros: nada de punto flotante para dinero.
- Una apuesta por debajo del valor mínimo es inválida: se reporta aparte y no se liquida.

El modelo nunca calcula premios. Solo se liquida un resultado `confirmado` por las dos fuentes: esa condición la
garantiza el flujo, y `liquidar` la vuelve a exigir con el argumento `confirmado`. La liquidación va en el informe de
auditoría y queda pendiente hasta que el auditor la aprueba; nada de esto libera pagos.
"""
from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

COLUMNAS_APUESTAS = ["id_apuesta", "loteria", "fecha_sorteo", "modalidad", "numero_apostado", "valor_apostado"]
COLUMNAS_GANADORES = COLUMNAS_APUESTAS + ["pago_por_peso", "premio"]


class LiquidacionNoAutorizada(RuntimeError):
    """Se intentó liquidar un resultado que no está confirmado por las dos fuentes."""


@dataclass(frozen=True)
class Apuesta:
    id_apuesta: str
    loteria: str
    fecha_sorteo: str
    modalidad: str
    numero_apostado: str
    valor_apostado: int


@dataclass
class Liquidacion:
    loteria: str
    fecha_sorteo: str
    numero: str
    version_plan: str
    ganadores: list[dict] = field(default_factory=list)
    invalidas: list[dict] = field(default_factory=list)   # cada una con su motivo
    total_apuestas: int = 0

    @property
    def total_a_pagar(self) -> int:
        return sum(g["premio"] for g in self.ganadores)

    def totales_por_modalidad(self, plan: dict) -> dict:
        tot = {m: {"ganadores": 0, "premio": 0} for m in plan["modalidades"]}
        for g in self.ganadores:
            tot[g["modalidad"]]["ganadores"] += 1
            tot[g["modalidad"]]["premio"] += g["premio"]
        return tot

    def resumen(self, plan: dict) -> dict:
        return {"loteria": self.loteria, "fecha_sorteo": self.fecha_sorteo, "numero": self.numero,
                "version_plan": self.version_plan, "total_apuestas": self.total_apuestas,
                "apuestas_invalidas": len(self.invalidas), "numero_ganadores": len(self.ganadores),
                "total_a_pagar": self.total_a_pagar, "por_modalidad": self.totales_por_modalidad(plan)}


def gana(modalidad: str, numero_apostado: str, numero_ganador: str, plan: dict) -> bool:
    """¿La apuesta gana en su modalidad? Compara con las últimas `cifras` del número ganador."""
    regla = plan["modalidades"][modalidad]
    cifras = int(regla["cifras"])
    objetivo = numero_ganador[-cifras:]
    if regla["orden"] == "exacto":
        return numero_apostado == objetivo
    if regla["orden"] == "cualquier":
        return Counter(numero_apostado) == Counter(objetivo)
    raise ValueError(f"Orden desconocido en el plan: {regla['orden']}")


def motivo_invalida(a: Apuesta, plan: dict) -> str | None:
    """Por qué una apuesta no se puede liquidar, o None si es válida."""
    if a.modalidad not in plan["modalidades"]:
        return "modalidad desconocida"
    cifras = int(plan["modalidades"][a.modalidad]["cifras"])
    if not re.fullmatch(rf"\d{{{cifras}}}", a.numero_apostado or ""):
        return f"el número apostado debe tener exactamente {cifras} cifras"
    if a.valor_apostado < int(plan["valor_minimo_apuesta"]):
        return f"valor por debajo del mínimo (${plan['valor_minimo_apuesta']})"
    return None


def liquidar(apuestas: list[Apuesta], numero: str, plan: dict, *, loteria: str, fecha_sorteo: str,
             confirmado: bool) -> Liquidacion:
    """Liquida las apuestas de un sorteo con el número del premio mayor."""
    if not confirmado:
        raise LiquidacionNoAutorizada("Solo se liquida un resultado confirmado por las dos fuentes.")
    if not re.fullmatch(r"\d{4}", numero or ""):
        raise ValueError("El número ganador debe tener exactamente 4 cifras.")
    liq = Liquidacion(loteria=loteria, fecha_sorteo=fecha_sorteo, numero=numero, version_plan=str(plan["version"]),
                      total_apuestas=len(apuestas))
    for a in apuestas:
        if a.loteria != loteria or a.fecha_sorteo != fecha_sorteo:
            liq.invalidas.append({**asdict(a), "motivo": "la apuesta es de otro sorteo"})
            continue
        motivo = motivo_invalida(a, plan)
        if motivo:
            liq.invalidas.append({**asdict(a), "motivo": motivo})
            continue
        if gana(a.modalidad, a.numero_apostado, numero, plan):
            pago = int(plan["modalidades"][a.modalidad]["pago_por_peso"])
            liq.ganadores.append({**asdict(a), "pago_por_peso": pago, "premio": a.valor_apostado * pago})
    return liq


# ---------------------------------------------------------------- lectura y escritura
def leer_apuestas(ruta: Path) -> list[Apuesta]:
    """Lee el CSV de apuestas. El número apostado se lee como texto, para conservar los ceros a la izquierda."""
    with Path(ruta).open(encoding="utf-8", newline="") as f:
        return [Apuesta(id_apuesta=r["id_apuesta"], loteria=r["loteria"], fecha_sorteo=r["fecha_sorteo"],
                        modalidad=r["modalidad"], numero_apostado=r["numero_apostado"],
                        valor_apostado=int(r["valor_apostado"])) for r in csv.DictReader(f)]


def escribir_ganadores(liq: Liquidacion, ruta: Path) -> Path:
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS_GANADORES)
        w.writeheader()
        for g in liq.ganadores:
            w.writerow({k: g[k] for k in COLUMNAS_GANADORES})
    return ruta


def premios_por_apuesta(liq: Liquidacion, apuestas: list[Apuesta]) -> dict[str, int]:
    """El premio de cada apuesta válida (0 si no ganó). Sirve para comparar con las referencias."""
    invalidas = {i["id_apuesta"] for i in liq.invalidas}
    premios = defaultdict(int)
    for a in apuestas:
        if a.id_apuesta not in invalidas:
            premios[a.id_apuesta] = 0
    for g in liq.ganadores:
        premios[g["id_apuesta"]] = g["premio"]
    return dict(premios)
