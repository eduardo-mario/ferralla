from __future__ import annotations
import math
from typing import Optional
from .models import FormaDoblado, Acero, Normativa
from .knowledge.normativas import NORMATIVAS
from .knowledge.shapes_db import SHAPE_TEMPLATES


RADIO_DOBLEZ = {
    "B500SD": {90: 4, 135: 4, 180: 2.5},
    "B500T":  {90: 2, 135: 2, 180: 1.5},
    "B400S":  {90: 4, 135: 4, 180: 2.5},
    "GRADE_60": {90: 3, 135: 3, 180: 2},
    "GRADE_40": {90: 3, 135: 3, 180: 2},
}

PESO_LINEAL = {
    6: 0.222, 8: 0.395, 10: 0.617, 12: 0.888,
    14: 1.208, 16: 1.578, 20: 2.466, 25: 3.853,
    32: 6.313, 40: 9.864,
}


def peso_lineal(diametro_mm: int) -> float:
    if diametro_mm in PESO_LINEAL:
        return PESO_LINEAL[diametro_mm]
    area = math.pi * (diametro_mm / 2) ** 2
    return area * 7.85e-6 * 1000


def longitud_doblez(angulo_grados: float, diametro: int, acero: str = "B500SD") -> float:
    if angulo_grados == 0:
        return 0.0
    r = diametro * RADIO_DOBLEZ.get(acero, RADIO_DOBLEZ["B500SD"]).get(int(angulo_grados), 4)
    return 2 * math.pi * (r + diametro / 2) * (angulo_grados / 360.0)


def calcular_desarrollo(segmentos: list[float], angulos: list[float], diametro: int, acero: str = "B500SD") -> float:
    total = sum(segmentos)
    for ang in angulos:
        total += longitud_doblez(ang, diametro, acero)
    return round(total, 1)


def calcular_peso(desarrollo_mm: float, diametro: int, cantidad: int) -> float:
    return round(peso_lineal(diametro) * desarrollo_mm / 1000 * cantidad, 2)


class ShapeLibrary:
    _templates: dict = SHAPE_TEMPLATES

    @classmethod
    def listar_formas(cls) -> list[dict]:
        return [v for v in cls._templates.values()]

    @classmethod
    def buscar_por_codigo(cls, codigo: str) -> Optional[dict]:
        return cls._templates.get(codigo)

    @classmethod
    def clasificar_por_geometria(cls, n_segmentos: int, angulos: list[float], es_cerrado: bool) -> Optional[str]:
        for codigo, tpl in cls._templates.items():
            if tpl.get("es_circular"):
                if len(angulos) == 1 and angulos[0] >= 355 and es_cerrado:
                    return codigo
                continue
            if tpl["n_segmentos"] == n_segmentos and tpl["es_cerrado"] == es_cerrado:
                if not tpl["angulos"] and not angulos:
                    return codigo
                if len(tpl["angulos"]) == len(angulos):
                    match = all(abs(a - b) <= 5 for a, b in zip(tpl["angulos"], angulos))
                    if match:
                        return codigo
        return None


class ShapeClassifier:
    def __init__(self):
        self.library = ShapeLibrary()

    def clasificar_desde_vertices(self, vertices: list[tuple[float, float]], tolerancia_angulo: float = 5, es_cerrado: Optional[bool] = None) -> Optional[FormaDoblado]:
        if len(vertices) < 2:
            return None

        if es_cerrado is None:
            es_cerrado = self._es_cerrado(vertices)
        segmentos, angulos = self._extraer_geometria(vertices, es_cerrado)

        codigo = self.library.clasificar_por_geometria(len(segmentos), angulos, es_cerrado)
        if codigo is None:
            codigo = self._clasificar_fallback(len(segmentos), angulos, es_cerrado)

        if codigo is None:
            return None

        tpl = self.library.buscar_por_codigo(codigo)
        desarrollo = sum(segmentos)

        return FormaDoblado(
            codigo=codigo,
            nombre=tpl["nombre"] if tpl else "Desconocida",
            segmentos=segmentos,
            angulos=angulos,
            desarrollo=round(desarrollo, 1),
            es_cerrado=es_cerrado,
        )

    def _es_cerrado(self, vertices: list[tuple[float, float]]) -> bool:
        if len(vertices) < 3:
            return False
        dx = vertices[0][0] - vertices[-1][0]
        dy = vertices[0][1] - vertices[-1][1]
        return math.sqrt(dx * dx + dy * dy) < 10

    def _extraer_geometria(self, vertices: list[tuple[float, float]], es_cerrado: Optional[bool] = None) -> tuple[list[float], list[float]]:
        if len(vertices) < 2:
            return [], []

        if es_cerrado is None:
            es_cerrado = self._es_cerrado(vertices)

        segmentos = []
        for i in range(len(vertices)):
            p1 = vertices[i]
            p2 = vertices[(i + 1) % len(vertices)]
            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            segmentos.append(round(math.sqrt(dx * dx + dy * dy), 1))

        if not es_cerrado:
            segmentos = segmentos[:-1]

        angulos = []
        for i in range(1, len(vertices)):
            ang = self._angulo_entre(vertices[i - 1], vertices[i], vertices[(i + 1) % len(vertices)])
            if ang is not None:
                angulos.append(round(ang, 1))

        if not es_cerrado:
            angulos = angulos[:-1]

        return segmentos, angulos

    def _angulo_entre(self, p1: tuple, p2: tuple, p3: tuple) -> Optional[float]:
        v1 = (p1[0] - p2[0], p1[1] - p2[1])
        v2 = (p3[0] - p2[0], p3[1] - p2[1])
        d1 = math.sqrt(v1[0] ** 2 + v1[1] ** 2)
        d2 = math.sqrt(v2[0] ** 2 + v2[1] ** 2)
        if d1 < 0.001 or d2 < 0.001:
            return None
        dot = v1[0] * v2[0] + v1[1] * v2[1]
        cos_a = max(-1, min(1, dot / (d1 * d2)))
        ang_rad = math.acos(cos_a)
        ang_deg = math.degrees(ang_rad)
        return 180 - ang_deg

    def _clasificar_fallback(self, n_seg: int, angulos: list[float], cerrado: bool) -> Optional[str]:
        if n_seg == 1 and not angulos:
            return "00"
        if n_seg == 2 and len(angulos) == 1 and abs(angulos[0] - 90) <= 10:
            return "01"
        if n_seg == 3 and len(angulos) == 2:
            if all(abs(a - 90) <= 10 for a in angulos):
                return "02"
            if all(abs(a - 135) <= 10 for a in angulos):
                return "03"
            if all(abs(a - 45) <= 10 for a in angulos):
                return "06"
        if n_seg == 4 and cerrado:
            return "04"
        return None


def crear_forma_desde_parametros(
    codigo: str,
    dimensiones: list[float],
    diametro: int,
    acero: str = "B500SD",
) -> FormaDoblado:
    tpl = SHAPE_TEMPLATES.get(codigo)
    if not tpl:
        raise ValueError(f"Código de forma desconocido: {codigo}")

    if codigo == "07":
        radio = dimensiones[0] / 2
        perimetro = 2 * math.pi * radio
        return FormaDoblado(
            codigo="07",
            nombre="Redondo / Zuncho",
            segmentos=dimensiones,
            angulos=[360],
            desarrollo=round(perimetro, 1),
            es_cerrado=True,
        )

    angulos = tpl["angulos"][:]
    n_esperado = tpl["n_segmentos"]

    if len(dimensiones) != n_esperado:
        raise ValueError(
            f"Forma {codigo} espera {n_esperado} dimensiones, "
            f"recibió {len(dimensiones)}: {dimensiones}"
        )

    desarrollo = calcular_desarrollo(dimensiones, angulos, diametro, acero)

    return FormaDoblado(
        codigo=codigo,
        nombre=tpl["nombre"],
        segmentos=dimensiones,
        angulos=angulos,
        desarrollo=desarrollo,
        es_cerrado=tpl["es_cerrado"],
    )
