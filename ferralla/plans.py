from __future__ import annotations
import math
import xml.etree.ElementTree as ET
from typing import Optional
from .models import (
    Barra, FormaDoblado, Despiece, PlanoAcotado, InformeErrores,
    Acero, Normativa, NivelError,
)
from .shapes import RADIO_DOBLEZ, peso_lineal


SCALE = 1.0
MARGIN = 50
ROW_HEIGHT = 80
COL_WIDTH = 280
LABEL_WIDTH = 180
TABLE_LEFT = 60
BAR_SPACING = 40


class PlanGenerator:
    def __init__(self, escala: str = "1:10", formato: str = "A3"):
        self.escala = escala
        self.formato = formato
        self.anchos = {"A3": (420, 297), "A2": (594, 420), "A1": (841, 594), "A0": (1189, 841)}
        ancho, alto = self.anchos.get(formato, (420, 297))
        self.svg_width = ancho * 3
        self.svg_height = alto * 3

    def generar_plano(self, despiece: Despiece, hoja: int = 1,
                      errores: Optional[InformeErrores] = None,
                      output_path: Optional[str] = None) -> PlanoAcotado:
        svg = ET.Element("svg", {
            "xmlns": "http://www.w3.org/2000/svg",
            "width": str(self.svg_width),
            "height": str(self.svg_height),
            "viewBox": f"0 0 {self.svg_width} {self.svg_height}",
        })
        defs = ET.SubElement(svg, "defs")
        ET.SubElement(defs, "style").text = """
            text { font-family: monospace; font-size: 12px; }
            .title { font-size: 16px; font-weight: bold; }
            .subtitle { font-size: 11px; fill: #555; }
            .dim { font-size: 10px; fill: #2563eb; }
            .label { font-size: 11px; font-weight: bold; }
            .error { fill: #dc2626; }
            .warn { fill: #d97706; }
            .ok { fill: #16a34a; }
            .cajetin { font-size: 9px; fill: #333; }
            .cajetin-title { font-size: 10px; font-weight: bold; }
            table { border-collapse: collapse; }
            td, th { border: 1px solid #999; padding: 4px 8px; font-size: 10px; }
            th { background: #e5e7eb; font-weight: bold; }
        """

        self._dibujar_cajetin(svg, despiece, hoja)
        self._dibujar_tabla_barras(svg, despiece, hoja)
        y_start = 80
        for i, barra in enumerate(despiece.barras):
            y = y_start + i * (ROW_HEIGHT + BAR_SPACING)
            if y + ROW_HEIGHT > self.svg_height - 120:
                break
            self._dibujar_barra(svg, barra, y)

        if errores and errores.total > 0:
            self._dibujar_leyenda_errores(svg, errores)

        svg_str = ET.tostring(svg, encoding="unicode")

        plano = PlanoAcotado(
            obra=despiece.obra,
            hoja=hoja,
            total_hojas=max(1, len(despiece.barras) // 10 + 1),
            escala=self.escala,
            barras=despiece.barras,
            svg_content=svg_str,
            errores=errores,
        )

        if output_path:
            with open(output_path, "w") as f:
                f.write(svg_str)

        return plano

    def _dibujar_cajetin(self, svg: ET.Element, despiece: Despiece, hoja: int):
        cw = self.svg_width - 2 * MARGIN
        ch = 60
        cx = MARGIN
        cy = self.svg_height - MARGIN - ch

        rect = ET.SubElement(svg, "rect", {
            "x": str(cx), "y": str(cy),
            "width": str(cw), "height": str(ch),
            "fill": "none", "stroke": "black", "stroke-width": "1.5",
        })

        ET.SubElement(svg, "text", {
            "x": str(cx + 10), "y": str(cy + 18),
            "class": "cajetin-title",
        }).text = f"OBRA: {despiece.obra}"

        ET.SubElement(svg, "text", {
            "x": str(cx + 10), "y": str(cy + 34),
            "class": "cajetin",
        }).text = f"Normativa: {despiece.normativa.value}  |  Escala: {self.escala}  |  Formato: {self.formato}"

        ET.SubElement(svg, "text", {
            "x": str(cx + 10), "y": str(cy + 50),
            "class": "cajetin",
        }).text = (f"Total acero: {despiece.total_kg():.1f} kg  |  "
                   f"Barras: {sum(b.cantidad for b in despiece.barras)} ud  |  "
                   f"Hoja: {hoja}/{max(1, len(despiece.barras) // 10 + 1)}")

        ET.SubElement(svg, "text", {
            "x": str(cx + cw - 10), "y": str(cy + 18),
            "class": "cajetin", "text-anchor": "end",
        }).text = despiece.created_at.strftime("%d/%m/%Y %H:%M")

    def _dibujar_tabla_barras(self, svg: ET.Element, despiece: Despiece, hoja: int):
        headers = ["Marca", "Ø", "Cód.", "Forma", "L1", "L2", "L3", "L4",
                   "L_des", "Cant", "Kg/ud", "Kg"]
        col_widths = [50, 35, 35, 80, 45, 45, 45, 45, 55, 40, 50, 50]

        tx = TABLE_LEFT
        ty = 20
        x = tx
        y = ty

        rect = ET.SubElement(svg, "rect", {
            "x": str(tx - 2), "y": str(ty - 14),
            "width": str(sum(col_widths) + 4),
            "height": str(18 + len(despiece.barras) * 18 + 12),
            "fill": "white", "stroke": "#ccc", "stroke-width": "0.5",
        })

        for h, w in zip(headers, col_widths):
            ET.SubElement(svg, "text", {
                "x": str(x + w / 2), "y": str(y),
                "text-anchor": "middle", "class": "cajetin-title",
            }).text = h
            x += w
            ET.SubElement(svg, "line", {
                "x1": str(x), "y1": str(y - 12),
                "x2": str(x), "y2": str(y + 8 + len(despiece.barras) * 18),
                "stroke": "#ccc", "stroke-width": "0.3",
            })

        ET.SubElement(svg, "line", {
            "x1": str(tx - 2), "y1": str(y + 8),
            "x2": str(tx + sum(col_widths) + 2), "y2": str(y + 8),
            "stroke": "#999", "stroke-width": "0.5",
        })

        y += 10
        for barra in despiece.barras:
            x = tx
            row_data = [
                barra.marca,
                str(barra.diametro),
                barra.forma.codigo,
                barra.forma.nombre[:12],
            ]
            for s in barra.forma.segmentos[:4]:
                row_data.append(str(int(s)))
            while len(row_data) < 8:
                row_data.append("-")
            row_data.append(str(int(barra.forma.desarrollo)))
            row_data.append(str(barra.cantidad))
            row_data.append(f"{barra.peso_total_kg / barra.cantidad:.1f}" if barra.cantidad else "-")
            row_data.append(f"{barra.peso_total_kg:.1f}")

            for val, w in zip(row_data, col_widths):
                ET.SubElement(svg, "text", {
                    "x": str(x + w / 2), "y": str(y + 14),
                    "text-anchor": "middle", "class": "cajetin",
                }).text = val
                x += w
            y += 18

    def _dibujar_barra(self, svg: ET.Element, barra: Barra, y_pos: float):
        x0 = TABLE_LEFT
        cx = x0 + LABEL_WIDTH

        ET.SubElement(svg, "text", {
            "x": str(x0 + 5), "y": str(y_pos + 5),
            "class": "label",
        }).text = f"{barra.marca} - {barra.cantidad}Ø{barra.diametro} {barra.acero.value}"

        ET.SubElement(svg, "text", {
            "x": str(x0 + 5), "y": str(y_pos + 20),
            "class": "subtitle",
        }).text = (f"{barra.forma.nombre} (Cód.{barra.forma.codigo})  |  "
                   f"Ubicación: {barra.ubicacion or '-'}  |  "
                   f"Rec.: {barra.recubrimiento}mm  |  "
                   f"Sep.: {f'{barra.separacion}mm' if barra.separacion else '-'}")

        ET.SubElement(svg, "text", {
            "x": str(x0 + 5), "y": str(y_pos + 35),
            "class": "subtitle",
        }).text = (f"L_des={barra.forma.desarrollo:.0f}mm  |  "
                   f"Peso: {barra.peso_total_kg:.1f}kg ({barra.peso_total_kg/barra.cantidad:.1f}kg/ud)  |  "
                   f"{' + '.join(f'{s:.0f}mm' for s in barra.forma.segmentos)}")

        self._dibujar_forma(svg, cx, y_pos + 10, barra)

    def _dibujar_forma(self, svg: ET.Element, x0: float, y0: float, barra: Barra):
        forma = barra.forma
        if not forma.segmentos and forma.codigo == "07":
            r = min(forma.segmentos[0] / 2 if forma.segmentos else 50, ROW_HEIGHT / 3)
            cx = x0 + r + 60
            cy = y0 + ROW_HEIGHT / 3
            ET.SubElement(svg, "circle", {
                "cx": str(cx), "cy": str(cy),
                "r": str(r),
                "fill": "none", "stroke": "#1e40af", "stroke-width": "2",
            })
            ET.SubElement(svg, "text", {
                "x": str(cx), "y": str(cy + r + 15),
                "text-anchor": "middle", "class": "dim",
            }).text = f"Ø{r*2:.0f}mm"
            return

        escala = 0.5
        verts = self._calcular_vertices(forma, escala)
        if not verts:
            return

        min_x = min(v[0] for v in verts)
        min_y = min(v[1] for v in verts)
        verts_off = [(v[0] - min_x + x0, v[1] - min_y + y0) for v in verts]

        d = " ".join(f"{'M' if i == 0 else 'L'} {v[0]:.0f},{v[1]:.0f}" for i, v in enumerate(verts_off))
        if forma.es_cerrado:
            d += " Z"

        ET.SubElement(svg, "path", {
            "d": d,
            "fill": "none", "stroke": "#1e40af", "stroke-width": "2",
        })

        for i, (s, v) in enumerate(zip(forma.segmentos, verts_off)):
            if i < len(verts_off) - 1 or not forma.es_cerrado:
                next_v = verts_off[(i + 1) % len(verts_off)]
                mx = (v[0] + next_v[0]) / 2
                my = (v[1] + next_v[1]) / 2
                off_x = 8
                off_y = -12 if i % 2 == 0 else 14
                ET.SubElement(svg, "text", {
                    "x": str(mx + off_x), "y": str(my + off_y),
                    "class": "dim",
                }).text = f"{int(s)}"

    def _calcular_vertices(self, forma: FormaDoblado, escala: float) -> list[tuple[float, float]]:
        if not forma.segmentos:
            return []
        puntos = [(0.0, 0.0)]
        ang_actual = 0.0
        for i, seg in enumerate(forma.segmentos):
            if i == len(forma.segmentos) - 1 and forma.es_cerrado:
                break
            seg_escala = seg * escala
            dx = seg_escala * math.cos(math.radians(ang_actual))
            dy = seg_escala * math.sin(math.radians(ang_actual))
            nx = puntos[-1][0] + dx
            ny = puntos[-1][1] + dy
            puntos.append((nx, ny))
            if i < len(forma.angulos):
                ang_actual += 180 - forma.angulos[i]
        return puntos

    def _dibujar_leyenda_errores(self, svg: ET.Element, errores: InformeErrores):
        lx = self.svg_width - MARGIN - 200
        ly = MARGIN + 20

        rect = ET.SubElement(svg, "rect", {
            "x": str(lx), "y": str(ly - 10),
            "width": "200", "height": str(30 + len(errores.errores[:8]) * 18),
            "fill": "#fef2f2", "stroke": "#dc2626", "stroke-width": "1",
            "rx": "4",
        })

        ET.SubElement(svg, "text", {
            "x": str(lx + 5), "y": str(ly + 5),
            "class": "label error",
        }).text = f"Errores ({len(errores.errores)})"

        y = ly + 22
        for e in errores.errores[:8]:
            color = "error"
            ET.SubElement(svg, "text", {
                "x": str(lx + 5), "y": str(y),
                "class": color, "font-size": "9",
            }).text = f"[{e.codigo}] {e.mensaje[:35]}"
            y += 18

        if len(errores.errores) > 8:
            ET.SubElement(svg, "text", {
                "x": str(lx + 5), "y": str(y),
                "class": "error", "font-size": "9",
            }).text = f"... y {len(errores.errores) - 8} más"
