"""El registro de resultados, la bitácora y la bandeja de auditoría (sección 10).

- `registro/resultados.json`: un registro 8.1 por sorteo, con su estado de aprobación (pendiente, aprobado o
  rechazado) al lado, no dentro del campo `estado`.
- `registro/bitacora.jsonl`: de solo adición; cada acción con su rol, decisión, motivo y hora (del reloj inyectado).
- `registro/incidencias.jsonl`: una incidencia por sorteo (nodo J).
- `bandeja_auditoria/`: enviar a auditoría es dejar ahí el informe. No se envían correos.

Un resultado aprobado por el auditor es inmutable: cualquier intento de cambiarlo lanza ResultadoInmutable.
Las carpetas salen de `Carpetas`: la del proyecto o una temporal por corrida (pruebas y notebooks).
"""
from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from .configuracion import CARPETA_DATOS, CARPETA_SALIDAS


class ResultadoInmutable(RuntimeError):
    """Un resultado aprobado no se puede modificar."""


@dataclass(frozen=True)
class Carpetas:
    registro: Path
    memoria: Path
    salidas: Path
    bandeja: Path

    @classmethod
    def del_proyecto(cls) -> "Carpetas":
        return cls(CARPETA_DATOS / "registro", CARPETA_DATOS / "memoria", CARPETA_SALIDAS,
                   CARPETA_SALIDAS / "bandeja_auditoria")

    @classmethod
    def temporal(cls, raiz: Path, memoria_inicial: Path | None = None) -> "Carpetas":
        """Una carpeta de estado nueva por corrida. Copia la memoria inicial si se pide (para sembrar D05)."""
        raiz = Path(raiz)
        c = cls(raiz / "registro", raiz / "memoria", raiz / "salidas", raiz / "salidas" / "bandeja_auditoria")
        for p in (c.registro, c.memoria, c.salidas, c.bandeja):
            p.mkdir(parents=True, exist_ok=True)
        if memoria_inicial and Path(memoria_inicial).exists():
            shutil.copy(memoria_inicial, c.memoria / "incidencias.json")
        return c

    @property
    def archivo_memoria(self) -> Path:
        return self.memoria / "incidencias.json"


def _id(loteria: str, fecha: str) -> str:
    return f"{loteria}_{fecha}"


class Registro:
    def __init__(self, carpetas: Carpetas):
        self.c = carpetas
        self.c.registro.mkdir(parents=True, exist_ok=True)
        self.c.bandeja.mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------------- archivos
    @property
    def _resultados(self) -> Path:
        return self.c.registro / "resultados.json"

    def _leer(self) -> dict:
        return json.loads(self._resultados.read_text(encoding="utf-8")) if self._resultados.exists() else {}

    def _escribir(self, datos: dict) -> None:
        self._resultados.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")

    def anotar(self, accion: str, rol: str, id_rol: str, loteria: str, fecha: str, hora: str, decision: str = "",
               motivo: str = "", simulada: bool = False, **extra) -> dict:
        """Una línea en la bitácora de solo adición."""
        linea = {"hora": hora, "accion": accion, "rol": rol, "id_rol": id_rol, "loteria": loteria,
                 "fecha_sorteo": fecha, "decision": decision, "motivo": motivo, "simulada": simulada, **extra}
        with (self.c.registro / "bitacora.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(linea, ensure_ascii=False) + "\n")
        return linea

    def bitacora(self) -> list[dict]:
        ruta = self.c.registro / "bitacora.jsonl"
        if not ruta.exists():
            return []
        return [json.loads(x) for x in ruta.read_text(encoding="utf-8").splitlines() if x.strip()]

    # ---------------------------------------------------------------- resultados
    def obtener(self, loteria: str, fecha: str) -> dict | None:
        return self._leer().get(_id(loteria, fecha))

    def esta_aprobado(self, loteria: str, fecha: str) -> bool:
        r = self.obtener(loteria, fecha)
        return bool(r) and r["aprobacion"] == "aprobado"

    def registrar(self, registro_81: dict, aprobacion_analista: dict, informe: dict[str, str]) -> dict:
        """RG: con la aprobación del analista, escribe el registro (pendiente del auditor), la bitácora y la bandeja."""
        loteria, fecha = registro_81["loteria"], registro_81["fecha_sorteo"]
        datos = self._leer()
        actual = datos.get(_id(loteria, fecha))
        if actual and actual["aprobacion"] == "aprobado":
            raise ResultadoInmutable(f"El resultado de {loteria} del {fecha} ya está aprobado y no se puede cambiar.")
        entrada = {"registro": registro_81, "aprobacion": "pendiente", "analista": aprobacion_analista,
                   "auditor": None, "informe_bandeja": None}
        destino = self.c.bandeja / Path(informe["json"]).name
        shutil.copy(informe["json"], destino)
        if informe.get("html"):
            shutil.copy(informe["html"], self.c.bandeja / Path(informe["html"]).name)
        entrada["informe_bandeja"] = destino.name
        datos[_id(loteria, fecha)] = entrada
        self._escribir(datos)
        a = aprobacion_analista
        self.anotar("registrar_y_enviar_a_auditoria", "analista", a["id"], loteria, fecha, a["hora"], a["decision"],
                    a.get("motivo", ""), a.get("simulada", False))
        return entrada

    def decidir_auditor(self, loteria: str, fecha: str, aprobacion_auditor: dict) -> dict:
        """F (si aprueba) o RR (si rechaza): fija la decisión del auditor. Después, el resultado no cambia."""
        datos = self._leer()
        entrada = datos.get(_id(loteria, fecha))
        if entrada is None:
            raise KeyError(f"No hay registro de {loteria} del {fecha} en la bandeja.")
        if entrada["aprobacion"] != "pendiente":
            raise ResultadoInmutable(f"El resultado de {loteria} del {fecha} ya tiene decisión del auditor.")
        a = aprobacion_auditor
        entrada["aprobacion"] = "aprobado" if a["decision"] == "aprobar" else "rechazado"
        entrada["auditor"] = a
        datos[_id(loteria, fecha)] = entrada
        self._escribir(datos)
        self.anotar("aprobar_resultado" if a["decision"] == "aprobar" else "rechazar_resultado", "auditor", a["id"],
                    loteria, fecha, a["hora"], a["decision"], a.get("motivo", ""), a.get("simulada", False))
        return entrada

    def modificar(self, loteria: str, fecha: str, **cambios) -> None:
        """No existe una forma de cambiar un resultado aprobado: esta función solo lo comprueba y lo impide."""
        if self.esta_aprobado(loteria, fecha):
            raise ResultadoInmutable(f"El resultado de {loteria} del {fecha} está aprobado y es inmutable.")
        raise PermissionError("El prototipo no modifica registros: un sorteo rechazado no se vuelve a escrutar.")

    # ---------------------------------------------------------------- incidencias
    def escalar(self, incidencia: dict) -> dict:
        """J: una sola incidencia por sorteo. Si ya existe, se reemplaza (no se duplica)."""
        ruta = self.c.registro / "incidencias.jsonl"
        previas = [json.loads(x) for x in ruta.read_text(encoding="utf-8").splitlines() if x.strip()] \
            if ruta.exists() else []
        previas = [p for p in previas if p["id"] != incidencia["id"]] + [incidencia]
        ruta.write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in previas), encoding="utf-8")
        (self.c.bandeja / f"incidencia_{incidencia['id']}.json").write_text(
            json.dumps(incidencia, ensure_ascii=False, indent=1), encoding="utf-8")
        self.anotar("escalar_incidencia", "flujo", "flujo", incidencia["loteria"], incidencia["fecha_sorteo"],
                    incidencia["creada_en"], motivo=incidencia["motivo"])
        return incidencia

    def incidencias(self) -> list[dict]:
        ruta = self.c.registro / "incidencias.jsonl"
        return [json.loads(x) for x in ruta.read_text(encoding="utf-8").splitlines() if x.strip()] if ruta.exists() else []
