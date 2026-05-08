from __future__ import annotations
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from .models import Despiece, Barra, InformeErrores, NivelError

HEADER_FILL = PatternFill(start_color="1e40af", end_color="1e40af", fill_type="solid")
HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="1e40af")
SUBTITLE_FONT = Font(name="Calibri", size=11, bold=True, color="333333")
CELL_FONT = Font(name="Calibri", size=10)
ERROR_FILL = PatternFill(start_color="fee2e2", end_color="fee2e2", fill_type="solid")
WARN_FILL = PatternFill(start_color="fef3c7", end_color="fef3c7", fill_type="solid")
THIN_BORDER = Border(
    left=Side(style="thin"), right=Side(style="thin"),
    top=Side(style="thin"), bottom=Side(style="thin"),
)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)


def _estilo_header(ws, row, cols):
    for c in range(1, cols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = CENTER
        cell.border = THIN_BORDER


def _estilo_celda(ws, row, col, bold=False, fill=None):
    cell = ws.cell(row=row, column=col)
    cell.font = Font(name="Calibri", size=10, bold=bold)
    cell.alignment = CENTER
    cell.border = THIN_BORDER
    if fill:
        cell.fill = fill
    return cell


def exportar_excel(despiece: Despiece, informe: InformeErrores, output_path: str):
    wb = Workbook()

    # ─── Hoja 1: Listado de barras ───
    ws1 = wb.active
    ws1.title = "Listado Barras"
    ws1.sheet_properties.tabColor = "1e40af"

    ws1.merge_cells("A1:L1")
    ws1.cell(row=1, column=1, value=f"DESPIECE: {despiece.obra}").font = TITLE_FONT
    ws1.cell(row=2, column=1, value=f"Normativa: {despiece.normativa.value}  |  Fecha: {despiece.created_at.strftime('%d/%m/%Y %H:%M')}").font = SUBTITLE_FONT

    headers = ["Marca", "Diámetro", "Acero", "Cód.Forma", "Forma",
               "L1 (mm)", "L2 (mm)", "L3 (mm)", "L4 (mm)",
               "L.des (mm)", "L.des (m)", "Cantidad",
               "Peso/ud (kg)", "Peso total (kg)", "Ubicación",
               "Recub. (mm)", "Sep. (mm)", "Notas"]
    row_h = 4
    for c, h in enumerate(headers, 1):
        ws1.cell(row=row_h, column=c, value=h)
    _estilo_header(ws1, row_h, len(headers))

    for i, barra in enumerate(despiece.barras):
        r = row_h + 1 + i
        data = [
            barra.marca, barra.diametro, barra.acero.value,
            barra.forma.codigo, barra.forma.nombre,
            *[int(s) for s in barra.forma.segmentos[:4]],
            int(barra.forma.desarrollo),
            round(barra.forma.desarrollo / 1000, 3),
            barra.cantidad,
            round(barra.peso_total_kg / barra.cantidad, 2) if barra.cantidad else 0,
            round(barra.peso_total_kg, 2),
            barra.ubicacion, barra.recubrimiento,
            barra.separacion if barra.separacion else "",
            "; ".join(barra.notas),
        ]
        for c, v in enumerate(data, 1):
            _estilo_celda(ws1, r, c)
            ws1.cell(row=r, column=c, value=v)

        if i % 2 == 0:
            for c in range(1, len(headers) + 1):
                ws1.cell(row=r, column=c).fill = PatternFill(
                    start_color="f8fafc", end_color="f8fafc", fill_type="solid"
                )

    # Anchos de columna
    widths = [8, 8, 10, 8, 22, 8, 8, 8, 8, 10, 10, 8, 10, 12, 22, 10, 10, 20]
    for c, w in enumerate(widths, 1):
        ws1.column_dimensions[get_column_letter(c)].width = w

    # Totales
    tr = row_h + 1 + len(despiece.barras) + 1
    ws1.cell(row=tr, column=1, value="TOTALES").font = Font(name="Calibri", size=10, bold=True)
    ws1.cell(row=tr, column=12, value=sum(b.cantidad for b in despiece.barras)).font = Font(name="Calibri", size=10, bold=True)
    ws1.cell(row=tr, column=14, value=round(despiece.total_kg(), 2)).font = Font(name="Calibri", size=10, bold=True)

    # ─── Hoja 2: Resumen ───
    ws2 = wb.create_sheet("Resumen")
    ws2.sheet_properties.tabColor = "16a34a"

    ws2.merge_cells("A1:E1")
    ws2.cell(row=1, column=1, value=f"RESUMEN - {despiece.obra}").font = TITLE_FONT

    headers2 = ["Acero", "Diámetro (mm)", "Cantidad (ud)", "Peso (kg)", "% del total"]
    for c, h in enumerate(headers2, 1):
        ws2.cell(row=3, column=c, value=h)
    _estilo_header(ws2, 3, len(headers2))

    total_kg = despiece.total_kg()
    for i, (key, v) in enumerate(sorted(despiece.resumen.items())):
        r = 4 + i
        data2 = [v["acero"], v["diametro"], v["cantidad"],
                 round(v["total_kg"], 2),
                 f"{v['total_kg'] / total_kg * 100:.1f}%" if total_kg else "-"]
        for c, val in enumerate(data2, 1):
            _estilo_celda(ws2, r, c)
            ws2.cell(row=r, column=c, value=val)

    tr2 = 4 + len(despiece.resumen) + 1
    ws2.cell(row=tr2, column=1, value="TOTAL").font = Font(name="Calibri", size=10, bold=True)
    ws2.cell(row=tr2, column=3, value=sum(b.cantidad for b in despiece.barras)).font = Font(name="Calibri", size=10, bold=True)
    ws2.cell(row=tr2, column=4, value=round(total_kg, 2)).font = Font(name="Calibri", size=10, bold=True)
    ws2.cell(row=tr2, column=5, value="100%").font = Font(name="Calibri", size=10, bold=True)

    for c, w in enumerate([12, 14, 14, 14, 12], 1):
        ws2.column_dimensions[get_column_letter(c)].width = w

    # ─── Hoja 3: Validación ───
    ws3 = wb.create_sheet("Validación")
    ws3.sheet_properties.tabColor = "dc2626"

    ws3.merge_cells("A1:D1")
    ws3.cell(row=1, column=1, value=f"VALIDACIÓN - Puntuación: {informe.puntuacion}/100").font = TITLE_FONT

    if informe.errores:
        row_e = 3
        ws3.cell(row=row_e, column=1, value=f"ERRORES ({len(informe.errores)})").font = Font(name="Calibri", size=11, bold=True, color="dc2626")
        headers_e = ["Código", "Tipo", "Mensaje", "Barra", "Sugerencia"]
        row_e += 1
        for c, h in enumerate(headers_e, 1):
            ws3.cell(row=row_e, column=c, value=h)
        _estilo_header(ws3, row_e, len(headers_e))

        for i, e in enumerate(informe.errores):
            r = row_e + 1 + i
            for c, v in enumerate([e.codigo, e.nivel.value, e.mensaje, e.barra or "", e.sugerencia or ""], 1):
                _estilo_celda(ws3, r, c, fill=ERROR_FILL)
                ws3.cell(row=r, column=c, value=v)

    if informe.advertencias:
        row_w = row_e + 1 + len(informe.errores) + 2 if informe.errores else 3
        ws3.cell(row=row_w, column=1, value=f"ADVERTENCIAS ({len(informe.advertencias)})").font = Font(name="Calibri", size=11, bold=True, color="d97706")
        row_w += 1
        for c, h in enumerate(headers_e, 1):
            ws3.cell(row=row_w, column=c, value=h)
        _estilo_header(ws3, row_w, len(headers_e))

        for i, a in enumerate(informe.advertencias):
            r = row_w + 1 + i
            for c, v in enumerate([a.codigo, a.nivel.value, a.mensaje, a.barra or "", a.sugerencia or ""], 1):
                _estilo_celda(ws3, r, c, fill=WARN_FILL)
                ws3.cell(row=r, column=c, value=v)

    for c, w in enumerate([10, 12, 50, 12, 40], 1):
        ws3.column_dimensions[get_column_letter(c)].width = w

    wb.save(output_path)
