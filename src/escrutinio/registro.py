"""El registro de resultados, la bitácora y las dos bandejas (sección 10, ajustada al diagrama del proceso).

- `registro/resultados.json`: solo los resultados que el auditor aprobó, uno por sorteo. Un resultado aprobado es
  inmutable y queda listo para el proceso de pago (que está fuera del prototipo).
- `registro/bitacora.jsonl`: de solo adición; cada acción con su rol, decisión, motivo y hora (del reloj inyectado).
- `registro/incidencias.jsonl`: una incidencia por sorteo (alerta al analista o escalamiento a revisión humana).
- `salidas/bandeja_auditoria/`: enviar el informe al auditor es dejarlo ahí. No se envían correos.
- `salidas/bandeja_analista/`: las alertas y los escalamientos para revisión humana.

Cualquier intento de cambiar un resultado aprobado lanza ResultadoInmutable.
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
    bandeja_analista: Path

    @classmethod
    def del_proyecto(cls) -> "Carpetas":
        return cls(CARPETA_DATOS / "registro", CARPETA_DATOS / "memoria", CARPETA_SALIDAS,
                   CARPETA_SALIDAS / "bandeja_auditoria", CARPETA_SALIDAS / "bandeja_analista")

    @classmethod
    def temporal(cls, raiz: Path, memoria_inicial: Path | None = None) -> "Carpetas":
        """Una carpeta de estado nueva por corrida. Copia la memoria inicial si se pide (para sembrar D05)."""
        raiz = Path(raiz)
        c = cls(raiz / "registro", raiz / "memoria", raiz / "salidas", raiz / "salidas" / "bandeja_auditoria",
                raiz / "salidas" / "bandeja_analista")
        for p in (c.registro, c.memoria, c.salidas, c.bandeja, c.bandeja_analista):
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
        self.c.bandeja_analista.mkdir(parents=True, exist_ok=True)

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

    def _no_aprobado(self, loteria: str, fecha: str) -> None:
        if self.esta_aprobado(loteria, fecha):
            raise ResultadoInmutable(f"El resultado de {loteria} del {fecha} ya está aprobado y no se puede cambiar.")

    def enviar_a_auditoria(self, registro_81: dict, informe: dict[str, str], hora: str) -> str:
        """Enviar el informe al auditor: copiarlo a la bandeja de auditoría y anotarlo. No registra el resultado."""
        loteria, fecha = registro_81["loteria"], registro_81["fecha_sorteo"]
        self._no_aprobado(loteria, fecha)
        destino = self.c.bandeja / Path(informe["json"]).name
        shutil.copy(informe["json"], destino)
        if informe.get("html"):
            shutil.copy(informe["html"], self.c.bandeja / Path(informe["html"]).name)
        self.anotar("enviar_informe_al_auditor", "flujo", "flujo", loteria, fecha, hora, motivo=destino.name)
        return destino.name

    def registrar_aprobado(self, registro_81: dict, aprobacion_auditor: dict, informe_bandeja: str) -> dict:
        """Registrar el resultado aprobado por el auditor. Desde ese momento es inmutable y está listo para pago."""
        loteria, fecha = registro_81["loteria"], registro_81["fecha_sorteo"]
        a = aprobacion_auditor
        if a.get("decision") != "aprobar":
            raise PermissionError("Solo se registra un resultado que el auditor aprobó.")
        self._no_aprobado(loteria, fecha)
        datos = self._leer()
        entrada = {"registro": registro_81, "aprobacion": "aprobado", "auditor": a, "informe_bandeja": informe_bandeja}
        datos[_id(loteria, fecha)] = entrada
        self._escribir(datos)
        self.anotar("registrar_resultado_aprobado", "auditor", a["id"], loteria, fecha, a["hora"], a["decision"],
                    a.get("motivo", ""), a.get("simulada", False))
        return entrada

    def devolver(self, loteria: str, fecha: str, aprobacion_auditor: dict) -> dict:
        """El auditor no aprueba: el resultado vuelve a revisión. Va a la bitácora; no se registra nada."""
        a = aprobacion_auditor
        return self.anotar("devolver_para_revision", "auditor", a["id"], loteria, fecha, a["hora"], a["decision"],
                           a.get("motivo", ""), a.get("simulada", False))

    def modificar(self, loteria: str, fecha: str, **cambios) -> None:
        """No existe una forma de cambiar un resultado aprobado: esta función solo lo comprueba y lo impide."""
        if self.esta_aprobado(loteria, fecha):
            raise ResultadoInmutable(f"El resultado de {loteria} del {fecha} está aprobado y es inmutable.")
        raise PermissionError("El prototipo no modifica registros: lo que el auditor devuelve lo revisa una persona.")

    # ---------------------------------------------------------------- incidencias
    def escalar(self, incidencia: dict) -> dict:
        """Una sola incidencia por sorteo, en la bandeja del analista. Si ya existe, se reemplaza (no se duplica)."""
        ruta = self.c.registro / "incidencias.jsonl"
        previas = [json.loads(x) for x in ruta.read_text(encoding="utf-8").splitlines() if x.strip()] \
            if ruta.exists() else []
        previas = [p for p in previas if p["id"] != incidencia["id"]] + [incidencia]
        ruta.write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in previas), encoding="utf-8")
        (self.c.bandeja_analista / f"incidencia_{incidencia['id']}.json").write_text(
            json.dumps(incidencia, ensure_ascii=False, indent=1), encoding="utf-8")
        self.anotar(incidencia.get("accion", "escalar_revision_humana"), "flujo", "flujo", incidencia["loteria"],
                    incidencia["fecha_sorteo"], incidencia["creada_en"], motivo=incidencia["motivo"])
        return incidencia

    def incidencias(self) -> list[dict]:
        ruta = self.c.registro / "incidencias.jsonl"
        return [json.loads(x) for x in ruta.read_text(encoding="utf-8").splitlines() if x.strip()] if ruta.exists() else []
