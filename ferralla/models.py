from __future__ import annotations
from enum import Enum
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class Acero(str, Enum):
    B500SD = "B500SD"
    B500T = "B500T"
    B400S = "B400S"
    GRADE_60 = "GRADE_60"
    GRADE_40 = "GRADE_40"


class Normativa(str, Enum):
    EHE = "EHE"
    BS_8666 = "BS_8666"
    ACI_315 = "ACI_315"


class TipoElemento(str, Enum):
    VIGA = "viga"
    PILAR = "pilar"
    LOSA = "losa"
    ZAPATA = "zapata"
    MURO = "muro"
    FORJADO = "forjado"
    ENCEPADO = "encepado"
    VIGA_CENTRADORA = "viga_centradora"
    LOSA_MACIZA = "losa_maciza"
    PLACA_ANCLAJE = "placa_anclaje"


class NivelError(str, Enum):
    ERROR = "ERROR"
    ADVERTENCIA = "ADVERTENCIA"
    OBSERVACION = "OBSERVACION"


class FormaDoblado(BaseModel):
    codigo: str
    nombre: str
    segmentos: list[float] = Field(..., description="Longitudes de cada segmento recto en mm")
    angulos: list[float] = Field(..., description="Ángulos internos entre segmentos en grados")
    desarrollo: float = Field(..., description="Longitud total desarrollada incluyendo dobleces en mm")
    es_cerrado: bool = False
    peso_kg: Optional[float] = None


class Barra(BaseModel):
    marca: str
    diametro: int = Field(..., ge=4, le=40)
    acero: Acero
    forma: FormaDoblado
    cantidad: int = Field(..., ge=1)
    separacion: Optional[float] = None
    recubrimiento: int = Field(default=20, ge=0)
    peso_total_kg: float = 0.0
    ubicacion: str = ""
    notas: list[str] = []


class ResultadoCheck(BaseModel):
    nivel: NivelError
    codigo: str
    mensaje: str
    barra: Optional[str] = None
    sugerencia: Optional[str] = None


class InformeErrores(BaseModel):
    errores: list[ResultadoCheck] = []
    advertencias: list[ResultadoCheck] = []
    observaciones: list[ResultadoCheck] = []
    timestamp: datetime = Field(default_factory=datetime.now)

    @property
    def total(self) -> int:
        return len(self.errores) + len(self.advertencias) + len(self.observaciones)

    @property
    def puntuacion(self) -> int:
        penalty = (len(self.errores) * 15 + len(self.advertencias) * 5 + len(self.observaciones) * 1)
        return max(0, min(100, 100 - penalty))

    def resumen(self) -> str:
        lines = [
            f"Errores: {len(self.errores)} | Advertencias: {len(self.advertencias)} | Observaciones: {len(self.observaciones)}",
            f"Puntuación: {self.puntuacion}/100",
        ]
        for e in self.errores[:5]:
            lines.append(f"  [{e.codigo}] {e.mensaje}")
        return "\n".join(lines)


class Despiece(BaseModel):
    obra: str
    normativa: Normativa
    barras: list[Barra]
    resumen: dict = {}
    validaciones: list[str] = []
    created_at: datetime = Field(default_factory=datetime.now)

    def calcular_resumen(self):
        resumen = {}
        for barra in self.barras:
            key = f"{barra.acero.value}_{barra.diametro}"
            if key not in resumen:
                resumen[key] = {"acero": barra.acero.value, "diametro": barra.diametro, "total_kg": 0.0, "total_barras": 0, "cantidad": 0}
            resumen[key]["total_kg"] += barra.peso_total_kg
            resumen[key]["total_barras"] += barra.cantidad
            resumen[key]["cantidad"] += barra.cantidad
        self.resumen = resumen

    def total_kg(self) -> float:
        return sum(r["total_kg"] for r in self.resumen.values())


class PlanoAcotado(BaseModel):
    obra: str
    hoja: int
    total_hojas: int
    escala: str
    barras: list[Barra]
    svg_content: str = ""
    errores: Optional[InformeErrores] = None
