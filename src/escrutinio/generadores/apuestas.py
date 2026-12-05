"""Generador de apuestas sintéticas y de su clave de respuestas sembrada (secciones 8.4 y 9.4).

La clave NO usa el módulo de liquidación: cada apuesta se construye a propósito como ganadora o perdedora, y el
generador anota su premio con reglas explícitas propias:
- ganadora directa: las últimas `c` cifras del número, tal cual;
- ganadora combinada: una permutación de esas cifras (puede ser la misma);
- perdedora directa: una permutación distinta de esas cifras (si existe) o una cifra cambiada;
- perdedora combinada: una cifra cambiada por otra distinta (así cambia el conjunto de cifras con repeticiones);
- inválida: valor por debajo del mínimo (algunas con un número que habría ganado: no se pagan).
Premio esperado = valor × pago por peso de la modalidad, con enteros.

Sin datos personales: los identificadores son sintéticos y se derivan de la lotería y la fecha.
"""
from __future__ import annotations

import csv
import random
from pathlib import Path

from ..configuracion import CARPETA_DATOS, plan_premios
from ..liquidacion import COLUMNAS_APUESTAS

SEMILLA = 2026
COLUMNAS_CLAVE = ["id_apuesta", "modalidad", "numero_apostado", "valor_apostado", "esperado", "premio_esperado",
                  "regla_generador"]
VALORES = [600, 600, 700, 800, 1000, 1000, 1500, 2000, 2500, 3000, 5000, 10000]
VALORES_INVALIDOS = [100, 200, 300, 500, 599]


def _rng(loteria: str, fecha: str, semilla: int) -> random.Random:
    # random.Random con una cadena es determinista entre ejecuciones (usa su hash SHA-512)
    return random.Random(f"{semilla}|{loteria}|{fecha}")


def _cambiar_una_cifra(texto: str, rng: random.Random) -> str:
    i = rng.randrange(len(texto))
    otra = rng.choice([d for d in "0123456789" if d != texto[i]])
    return texto[:i] + otra + texto[i + 1:]


def _permutacion(texto: str, rng: random.Random, distinta: bool) -> str | None:
    """Una permutación de las cifras. Con distinta=True, una que no sea el mismo orden (None si no existe)."""
    if distinta and len(set(texto)) == 1:
        return None
    for _ in range(50):
        cifras = list(texto)
        rng.shuffle(cifras)
        p = "".join(cifras)
        if not distinta or p != texto:
            return p
    return None


def generar(loteria: str, fecha: str, numero: str, semilla: int = SEMILLA, validas: int = 200,
            invalidas: int = 10) -> tuple[list[dict], list[dict]]:
    """Devuelve (apuestas, clave). Siembra ganadoras y perdedoras en todas las modalidades."""
    plan = plan_premios()
    rng = _rng(loteria, fecha, semilla)
    modalidades = list(plan["modalidades"])
    filas: list[tuple[dict, dict]] = []

    def agregar(modalidad: str, apostado: str, valor: int, esperado: str, regla: str) -> None:
        pago = int(plan["modalidades"][modalidad]["pago_por_peso"])
        premio = valor * pago if esperado == "gana" else 0
        apuesta = {"loteria": loteria, "fecha_sorteo": fecha, "modalidad": modalidad,
                   "numero_apostado": apostado, "valor_apostado": valor}
        clave = {"modalidad": modalidad, "numero_apostado": apostado, "valor_apostado": valor,
                 "esperado": esperado, "premio_esperado": premio if esperado != "invalida" else "",
                 "regla_generador": regla}
        filas.append((apuesta, clave))

    # 1) Casos borde fijos en cada modalidad: ganadora directa/combinada con el valor exacto de $600.
    for m in modalidades:
        c = int(plan["modalidades"][m]["cifras"])
        objetivo = numero[-c:]
        agregar(m, objetivo, 600, "gana", f"ganadora: últimas {c} cifras «{objetivo}» tal cual, valor mínimo exacto")
        if plan["modalidades"][m]["orden"] == "cualquier":
            p = _permutacion(objetivo, rng, distinta=True)
            if p:
                agregar(m, p, rng.choice(VALORES), "gana", f"ganadora: permutación «{p}» de «{objetivo}»")
            perd = _cambiar_una_cifra(objetivo, rng)
            agregar(m, perd, rng.choice(VALORES), "pierde",
                    f"perdedora: «{perd}» cambia una cifra de «{objetivo}» (otro conjunto de cifras)")
        else:
            p = _permutacion(objetivo, rng, distinta=True)
            if p:
                agregar(m, p, rng.choice(VALORES), "pierde",
                        f"perdedora: «{p}» es permutación de «{objetivo}», pero la modalidad exige el mismo orden")

    # 2) El resto de las válidas: reparto parejo por modalidad, con ~25 % de ganadoras.
    while len(filas) < validas:
        m = modalidades[len(filas) % len(modalidades)]
        c = int(plan["modalidades"][m]["cifras"])
        objetivo = numero[-c:]
        orden = plan["modalidades"][m]["orden"]
        valor = rng.choice(VALORES)
        if rng.random() < 0.25:
            if orden == "cualquier":
                p = _permutacion(objetivo, rng, distinta=False)
                agregar(m, p, valor, "gana", f"ganadora: permutación «{p}» de «{objetivo}»")
            else:
                agregar(m, objetivo, valor, "gana", f"ganadora: últimas {c} cifras «{objetivo}» tal cual")
        else:
            perd = _cambiar_una_cifra(objetivo, rng)
            agregar(m, perd, valor, "pierde", f"perdedora: «{perd}» cambia una cifra de «{objetivo}»")

    # 3) Inválidas: por debajo del mínimo. La mitad con un número que habría ganado.
    for i in range(invalidas):
        m = modalidades[i % len(modalidades)]
        c = int(plan["modalidades"][m]["cifras"])
        objetivo = numero[-c:]
        apostado = objetivo if i % 2 == 0 else _cambiar_una_cifra(objetivo, rng)
        valor = VALORES_INVALIDOS[i % len(VALORES_INVALIDOS)]
        agregar(m, apostado, valor, "invalida",
                f"inválida: ${valor} está por debajo del mínimo de ${plan['valor_minimo_apuesta']}"
                + (" (habría ganado: no se paga)" if apostado == objetivo else ""))

    rng.shuffle(filas)
    prefijo = f"{loteria}-{fecha.replace('-', '')}"
    apuestas, clave = [], []
    for i, (a, k) in enumerate(filas, start=1):
        ident = f"{prefijo}-{i:04d}"
        apuestas.append({"id_apuesta": ident, **a})
        clave.append({"id_apuesta": ident, **k})
    return apuestas, clave


def escribir(loteria: str, fecha: str, numero: str, carpeta: Path | None = None, semilla: int = SEMILLA) -> tuple[Path, Path]:
    """Escribe datos/apuestas/<loteria>_<fecha>.csv y datos/referencia/clave_<loteria>_<fecha>.csv."""
    carpeta = Path(carpeta) if carpeta else CARPETA_DATOS
    apuestas, clave = generar(loteria, fecha, numero, semilla)
    ruta_a = carpeta / "apuestas" / f"{loteria}_{fecha}.csv"
    ruta_c = carpeta / "referencia" / f"clave_{loteria}_{fecha}.csv"
    for ruta, filas, columnas in ((ruta_a, apuestas, COLUMNAS_APUESTAS), (ruta_c, clave, COLUMNAS_CLAVE)):
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with ruta.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=columnas)
            w.writeheader()
            w.writerows(filas)
    return ruta_a, ruta_c


def leer_clave(ruta: Path) -> list[dict]:
    with Path(ruta).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))
