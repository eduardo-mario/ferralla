"""
Lector de archivos DXF para extraer geometría de barras de ferralla.

Extrae entidades LINE, POLYLINE, LWPOLYLINE, ARC y CIRCLE,
las agrupa por proximidad para formar barras individuales,
y clasifica la forma de doblado.

Requiere: pip install ezdxf
"""
from __future__ import annotations
import math
import re
from pathlib import Path
from typing import Optional
from .models import Acero, Barra, FormaDoblado, Despiece, Normativa
from .shapes import ShapeClassifier, calcular_peso, crear_forma_desde_parametros
from .shapes import peso_lineal
from .knowledge.shapes_db import SHAPE_TEMPLATES


try:
    import ezdxf
    from ezdxf.math import Vec2
    HAS_EZDXF = True
except ImportError:
    HAS_EZDXF = False


class DXFReader:
    def __init__(self):
        self.classifier = ShapeClassifier()

    def leer_archivo(self, path: str, escala: float = 1.0, capa_barras: str = "") -> list[dict]:
        if not HAS_EZDXF:
            raise ImportError(
                "ezdxf no está instalado. Ejecuta: pip install ezdxf"
            )

        doc = ezdxf.readfile(path)
        msp = doc.modelspace()

        entities = []
        capa_filtro = capa_barras.lower() if capa_barras else None

        for e in msp:
            if capa_filtro and e.dxf.layer.lower() != capa_filtro:
                continue
            etype = e.dxftype()

            if etype == "LINE":
                entities.append({
                    "type": "LINE",
                    "start": (e.dxf.start.x * escala, e.dxf.start.y * escala),
                    "end": (e.dxf.end.x * escala, e.dxf.end.y * escala),
                    "layer": e.dxf.layer,
                })
            elif etype == "POLYLINE":
                coords = []
                for v in e.vertices:
                    loc = v.dxf.location
                    coords.append((loc.x * escala, loc.y * escala))
                entities.append({
                    "type": "POLYLINE",
                    "points": coords,
                    "layer": e.dxf.layer,
                    "closed": bool(e.dxf.flags & 1) if hasattr(e.dxf, 'flags') else False,
                })
                continue
            elif etype == "LWPOLYLINE":
                coords = []
                for p in e.get_points():
                    x, y = p[0], p[1]
                    coords.append((x * escala, y * escala))
                entities.append({
                    "type": "POLYLINE",
                    "points": coords,
                    "layer": e.dxf.layer,
                    "closed": e.closed,
                })
                continue
                entities.append({
                    "type": "POLYLINE",
                    "points": coords,
                    "layer": e.dxf.layer,
                    "closed": e.closed if hasattr(e, 'closed') else False,
                })
            elif etype == "CIRCLE":
                cx, cy = e.dxf.center.x * escala, e.dxf.center.y * escala
                r = e.dxf.radius * escala
                entities.append({
                    "type": "CIRCLE",
                    "center": (cx, cy),
                    "radius": r,
                    "layer": e.dxf.layer,
                })
            elif etype == "ARC":
                cx, cy = e.dxf.center.x * escala, e.dxf.center.y * escala
                r = e.dxf.radius * escala
                entities.append({
                    "type": "ARC",
                    "center": (cx, cy),
                    "radius": r,
                    "start_angle": e.dxf.start_angle,
                    "end_angle": e.dxf.end_angle,
                    "layer": e.dxf.layer,
                })

        return self._agrupar_barras(entities)

    def _agrupar_barras(self, entities: list[dict], tol: float = 50.0) -> list[dict]:
        barras_raw = []
        usados = set()

        for i, e in enumerate(entities):
            if i in usados:
                continue

            if e["type"] == "CIRCLE":
                perimetro = 2 * math.pi * e["radius"]
                barras_raw.append({
                    "entities": [e],
                    "tipo": "circular",
                    "perimetro": perimetro,
                    "diametro_estimado": e["radius"] * 2,
                    "layer": e["layer"],
                })
                usados.add(i)
                continue

            grupo = [i]
            usados.add(i)
            cola = [i]

            while cola:
                idx = cola.pop(0)
                e1 = entities[idx]
                pts1 = self._puntos_entidad(e1)
                for j, e2 in enumerate(entities):
                    if j in usados:
                        continue
                    pts2 = self._puntos_entidad(e2)
                    for p1 in pts1:
                        for p2 in pts2:
                            d = math.sqrt((p1[0] - p2[0]) ** 2 + (p1[1] - p2[1]) ** 2)
                            if d < tol:
                                grupo.append(j)
                                usados.add(j)
                                cola.append(j)
                                break
                        if j in usados:
                            break

            grupo_entities = [entities[idx] for idx in grupo]
            barras_raw.append({
                "entities": grupo_entities,
                "tipo": "lineal",
                "layer": grupo_entities[0]["layer"],
            })

        return barras_raw

    def _puntos_entidad(self, e: dict) -> list[tuple[float, float]]:
        if e["type"] == "LINE":
            return [e["start"], e["end"]]
        elif e["type"] in ("POLYLINE", "LWPOLYLINE"):
            return e["points"]
        elif e["type"] == "ARC":
            return [(
                e["center"][0] + e["radius"] * math.cos(math.radians(e["start_angle"])),
                e["center"][1] + e["radius"] * math.sin(math.radians(e["start_angle"])),
            )]
        return []

    def extraer_barras(self, path: str, escala: float = 1.0,
                       capa_barras: str = "", diametro_defecto: int = 12,
                       acero_defecto: str = "B500SD") -> list[dict]:
        grupos = self.leer_archivo(path, escala, capa_barras)

        resultados = []
        for i, g in enumerate(grupos):
            if g["tipo"] == "circular":
                forma = FormaDoblado(
                    codigo="07",
                    nombre="Redondo / Zuncho",
                    segmentos=[g["diametro_estimado"]],
                    angulos=[360],
                    desarrollo=round(g["perimetro"], 1),
                    es_cerrado=True,
                )
                resultados.append({
                    "marca": f"DXF_B{i+1:02d}",
                    "diametro": diametro_defecto,
                    "acero": acero_defecto,
                    "forma": forma,
                    "cantidad": 1,
                })
            else:
                pts_raw = []
                es_cerrado = False
                for e in g["entities"]:
                    if e["type"] == "LINE":
                        pts_raw.append(e["start"])
                        pts_raw.append(e["end"])
                    elif e["type"] in ("POLYLINE", "LWPOLYLINE"):
                        es_cerrado = e.get("closed", False)
                        pts_raw.extend(e["points"])
                if not pts_raw:
                    continue

                vertices = self._puntos_sin_duplicados(pts_raw)
                if len(vertices) < 2:
                    continue

                if len(pts_raw) > 2:
                    first = pts_raw[0]
                    last = pts_raw[-1]
                    d = math.sqrt((first[0] - last[0]) ** 2 + (first[1] - last[1]) ** 2)
                    if d < 1.0:
                        es_cerrado = True
                        vertices = self._puntos_sin_duplicados(pts_raw[:-1])

                forma_clasificada = self.classifier.clasificar_desde_vertices(vertices, es_cerrado=es_cerrado)
                if forma_clasificada is None:
                    segs = self._segmentos_desde_entities(g["entities"])
                    desarrollo = sum(segs)
                    forma_clasificada = FormaDoblado(
                        codigo="00", nombre="Recta (no clasificada)",
                        segmentos=[desarrollo], angulos=[],
                        desarrollo=round(desarrollo, 1), es_cerrado=False,
                    )

                resultados.append({
                    "marca": f"DXF_B{i+1:02d}",
                    "diametro": self._estimar_diametro(g.get("layer", "")),
                    "acero": acero_defecto,
                    "forma": forma_clasificada,
                    "cantidad": 1,
                })

        return resultados

    def _puntos_sin_duplicados(self, pts_raw: list) -> list:
        if not pts_raw:
            return []
        pts = [pts_raw[0]]
        for p in pts_raw[1:]:
            last = pts[-1]
            if math.sqrt((p[0] - last[0]) ** 2 + (p[1] - last[1]) ** 2) > 0.1:
                pts.append(p)
        return pts

    def _extraer_vertices(self, entities: list[dict]) -> list[tuple[float, float]]:
        pts_raw = []
        es_cerrado = False

        for e in entities:
            if e["type"] == "LINE":
                pts_raw.append(e["start"])
                pts_raw.append(e["end"])
            elif e["type"] in ("POLYLINE", "LWPOLYLINE"):
                if e.get("closed"):
                    es_cerrado = True
                pts_raw.extend(e["points"])
            elif e["type"] == "ARC":
                pts_raw.append((
                    e["center"][0] + e["radius"] * math.cos(math.radians(e["start_angle"])),
                    e["center"][1] + e["radius"] * math.sin(math.radians(e["start_angle"])),
                ))
                pts_raw.append((
                    e["center"][0] + e["radius"] * math.cos(math.radians(e["end_angle"])),
                    e["center"][1] + e["radius"] * math.sin(math.radians(e["end_angle"])),
                ))

        if not pts_raw:
            return []

        pts = self._puntos_sin_duplicados(pts_raw)

        if es_cerrado and len(pts) > 2:
            first = pts[0]
            last = pts[-1]
            if math.sqrt((last[0] - first[0]) ** 2 + (last[1] - first[1]) ** 2) < 0.1:
                pts = pts[:-1]

        return pts

    def _segmentos_desde_entities(self, entities: list[dict]) -> list[float]:
        segs = []
        for e in entities:
            if e["type"] == "LINE":
                dx = e["end"][0] - e["start"][0]
                dy = e["end"][1] - e["start"][1]
                segs.append(round(math.sqrt(dx * dx + dy * dy), 1))
            elif e["type"] in ("POLYLINE", "LWPOLYLINE"):
                pts = e["points"]
                for i in range(len(pts) - 1):
                    dx = pts[i + 1][0] - pts[i][0]
                    dy = pts[i + 1][1] - pts[i][1]
                    segs.append(round(math.sqrt(dx * dx + dy * dy), 1))
        return segs

    def _estimar_diametro(self, layer: str) -> int:
        m = re.search(r"[OØ]\s*(\d+)", layer)
        if m:
            return int(m.group(1))
        m = re.search(r"(\d+)", layer)
        if m:
            d = int(m.group(1))
            if 4 <= d <= 40:
                return d
        return 12


def importar_dxf(path: str, escala: float = 1.0, capa: str = "",
                 diametro: int = 12, acero: str = "B500SD",
                 normativa: str = "EHE") -> Despiece:
    reader = DXFReader()
    barras_raw = reader.extraer_barras(path, escala, capa, diametro, acero)

    barras = []
    for br in barras_raw:
        if not br["forma"].segmentos:
            continue
        barra = Barra(
            marca=br["marca"],
            diametro=br["diametro"],
            acero=Acero(br["acero"]),
            forma=br["forma"],
            cantidad=br.get("cantidad", 1),
            recubrimiento=20,
            ubicacion=f"DXF_{br.get('layer', 'desconocida')}",
        )
        barra.peso_total_kg = calcular_peso(
            barra.forma.desarrollo, barra.diametro, barra.cantidad
        )
        barras.append(barra)

    despiece = Despiece(
        obra=f"Importado DXF: {Path(path).name}",
        normativa=Normativa(normativa),
        barras=barras,
    )
    despiece.calcular_resumen()
    return despiece
