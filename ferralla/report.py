"""
Generador de informes PDF profesionales con HTML+CSS → PDF.

Usa weasyprint (recomendado) o pdfkit como fallback.
Incluye: portada, listado de barras, planos, validación.
"""
from __future__ import annotations
import base64
from pathlib import Path
from datetime import datetime
from jinja2 import Template
from .models import Despiece, InformeErrores, NivelError

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<style>
  @page {
    size: A3 landscape;
    margin: 15mm 12mm 20mm 12mm;
    @bottom-center { content: "Página " counter(page) " de " counter(pages); font-size: 8px; color: #666; }
  }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body { font-family: 'Helvetica', 'Arial', sans-serif; font-size: 9px; color: #1a1a1a; }

  .portada {
    page-break-after: always;
    display: flex; flex-direction: column; justify-content: center;
    height: 90vh; text-align: center;
  }
  .portada h1 { font-size: 28px; color: #1e3a5f; margin-bottom: 10px; }
  .portada .subtitle { font-size: 16px; color: #475569; margin-bottom: 30px; }
  .portada .meta { font-size: 12px; color: #64748b; margin: 4px 0; }
  .portada .logo { font-size: 48px; margin-bottom: 20px; }

  h2 { font-size: 14px; color: #1e3a5f; border-bottom: 2px solid #1e3a5f;
       padding-bottom: 4px; margin: 20px 0 10px 0; }
  h3 { font-size: 11px; color: #334155; margin: 12px 0 6px 0; }

  table { width: 100%; border-collapse: collapse; margin: 6px 0; font-size: 8px; }
  th { background: #1e3a5f; color: white; padding: 5px 4px; text-align: center;
       font-weight: bold; font-size: 8px; }
  td { padding: 3px 4px; border: 1px solid #cbd5e1; text-align: center; }
  tr:nth-child(even) { background: #f8fafc; }
  tr:hover { background: #e2e8f0; }

  .resumen-box { display: flex; gap: 15px; margin: 10px 0; flex-wrap: wrap; }
  .resumen-card {
    background: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 6px;
    padding: 10px 15px; min-width: 120px; text-align: center;
  }
  .resumen-card .numero { font-size: 18px; font-weight: bold; color: #1e3a5f; }
  .resumen-card .etiqueta { font-size: 8px; color: #64748b; }

  .error { background: #fef2f2 !important; border-left: 3px solid #dc2626; }
  .warn { background: #fffbeb !important; border-left: 3px solid #d97706; }
  .ok { background: #f0fdf4 !important; border-left: 3px solid #16a34a; }
  .error-tag { display: inline-block; padding: 1px 6px; border-radius: 3px;
               font-size: 7px; font-weight: bold; color: white; }
  .error-tag.e { background: #dc2626; }
  .error-tag.w { background: #d97706; }
  .error-tag.o { background: #3b82f6; }

  .ficha-barra {
    border: 1px solid #e2e8f0; border-radius: 4px; padding: 6px 8px;
    margin: 4px 0; page-break-inside: avoid;
  }
  .ficha-barra .header { font-weight: bold; color: #1e3a5f; font-size: 10px; }
  .ficha-barra .detail { color: #475569; font-size: 8px; }

  .footer { text-align: center; font-size: 7px; color: #94a3b8;
            margin-top: 20px; border-top: 1px solid #e2e8f0; padding-top: 6px; }
</style>
</head>
<body>

<div class="portada">
  <div class="logo">&#9874;</div>
  <h1>DESPIECE DE FERRALLA</h1>
  <div class="subtitle">{{ obra }}</div>
  <div class="meta">Normativa: <strong>{{ normativa }}</strong></div>
  <div class="meta">Fecha: <strong>{{ fecha }}</strong></div>
  <div class="meta">Total acero: <strong>{{ total_kg }} kg</strong></div>
  <div class="meta">Total barras: <strong>{{ total_barras }} ud</strong></div>
  <div class="meta">Tipos de barra: <strong>{{ n_tipos }}</strong></div>
</div>

<h2>1. Resumen</h2>
<div class="resumen-box">
  <div class="resumen-card">
    <div class="numero">{{ total_kg }}</div>
    <div class="etiqueta">Peso total (kg)</div>
  </div>
  <div class="resumen-card">
    <div class="numero">{{ total_barras }}</div>
    <div class="etiqueta">Barras (ud)</div>
  </div>
  <div class="resumen-card">
    <div class="numero">{{ n_tipos }}</div>
    <div class="etiqueta">Tipos distintos</div>
  </div>
  <div class="resumen-card">
    <div class="numero">{{ puntuacion }}</div>
    <div class="etiqueta">Puntuación /100</div>
  </div>
  <div class="resumen-card">
    <div class="numero">{{ n_errores }}</div>
    <div class="etiqueta">Errores</div>
  </div>
</div>

{% if resumen %}
<h3>Por diámetro</h3>
<table>
  <tr><th>Acero</th><th>Ø (mm)</th><th>Cantidad</th><th>Peso (kg)</th><th>%</th></tr>
  {% for r in resumen %}
  <tr>
    <td>{{ r.acero }}</td><td>{{ r.diametro }}</td>
    <td>{{ r.cantidad }}</td><td>{{ r.total_kg }}</td>
    <td>{{ r.porcentaje }}</td>
  </tr>
  {% endfor %}
  <tr style="font-weight:bold"><td>TOTAL</td><td></td>
    <td>{{ total_barras }}</td><td>{{ total_kg }}</td><td>100%</td></tr>
</table>
{% endif %}

<h2>2. Listado de barras</h2>
<table>
  <tr>
    <th>Marca</th><th>Ø</th><th>Acero</th><th>Cód.</th><th>Forma</th>
    <th>L1</th><th>L2</th><th>L3</th><th>L4</th><th>L.des (mm)</th>
    <th>Cant</th><th>Kg/ud</th><th>Kg</th><th>Ubicación</th>
  </tr>
  {% for b in barras %}
  <tr>
    <td><strong>{{ b.marca }}</strong></td>
    <td>{{ b.diametro }}</td><td>{{ b.acero }}</td>
    <td>{{ b.forma_codigo }}</td><td>{{ b.forma_nombre }}</td>
    {% for d in b.dimensiones[:4] %}<td>{{ d }}</td>{% endfor %}
    {% for _ in range(4 - b.dimensiones|length) %}<td>-</td>{% endfor %}
    <td>{{ b.desarrollo }}</td><td>{{ b.cantidad }}</td>
    <td>{{ b.peso_unitario }}</td><td>{{ b.peso_total }}</td>
    <td style="font-size:7px">{{ b.ubicacion }}</td>
  </tr>
  {% endfor %}
</table>

<h2>3. Fichas de barras</h2>
{% for b in barras %}
<div class="ficha-barra">
  <div class="header">{{ b.marca }} - {{ b.cantidad }}Ø{{ b.diametro }} {{ b.acero }} - {{ b.forma_nombre }}</div>
  <div class="detail">
    Dimensiones: {{ " + ".join(b.dimensiones[:4]|map("string")) }} mm |
    Desarrollo: {{ b.desarrollo }} mm |
    Peso: {{ b.peso_total }} kg ({{ b.peso_unitario }} kg/ud) |
    Ubicación: {{ b.ubicacion or "-" }}
  </div>
</div>
{% endfor %}

{% if errores or advertencias %}
<h2>4. Validación</h2>
{% if errores %}
<h3>Errores ({{ errores|length }})</h3>
{% for e in errores %}
<div class="ficha-barra error">
  <span class="error-tag e">{{ e.codigo }}</span>
  <strong>{{ e.mensaje }}</strong>
  {% if e.sugerencia %}<br><span style="color:#64748b">Sugerencia: {{ e.sugerencia }}</span>{% endif %}
</div>
{% endfor %}
{% endif %}

{% if advertencias %}
<h3>Advertencias ({{ advertencias|length }})</h3>
{% for a in advertencias %}
<div class="ficha-barra warn">
  <span class="error-tag w">{{ a.codigo }}</span>
  <strong>{{ a.mensaje }}</strong>
  {% if a.sugerencia %}<br><span style="color:#64748b">Sugerencia: {{ a.sugerencia }}</span>{% endif %}
</div>
{% endfor %}
{% endif %}
{% endif %}

<div class="footer">
  Generado por Ferralla AI  ·  {{ fecha }}  ·  {{ obra }}
</div>

</body>
</html>"""


def generar_informe(despiece: Despiece, informe: InformeErrores,
                    output_path: str, planos_svg: list[str] = None):
    total_kg = round(despiece.total_kg(), 1)
    total_barras = sum(b.cantidad for b in despiece.barras)

    resumen = []
    for v in sorted(despiece.resumen.values(), key=lambda x: x["diametro"]):
        pct = round(v["total_kg"] / total_kg * 100, 1) if total_kg else 0
        resumen.append({
            "acero": v["acero"],
            "diametro": v["diametro"],
            "cantidad": v["cantidad"],
            "total_kg": round(v["total_kg"], 1),
            "porcentaje": f"{pct}%",
        })

    barras_html = []
    for b in despiece.barras:
        pu = round(b.peso_total_kg / b.cantidad, 2) if b.cantidad else 0
        barras_html.append({
            "marca": b.marca,
            "diametro": b.diametro,
            "acero": b.acero.value,
            "forma_codigo": b.forma.codigo,
            "forma_nombre": b.forma.nombre,
            "dimensiones": [str(int(s)) for s in b.forma.segmentos[:4]],
            "desarrollo": int(b.forma.desarrollo),
            "cantidad": b.cantidad,
            "peso_unitario": pu,
            "peso_total": round(b.peso_total_kg, 1),
            "ubicacion": b.ubicacion,
        })

    errores = [
        {"codigo": e.codigo, "mensaje": e.mensaje, "sugerencia": e.sugerencia or ""}
        for e in informe.errores
    ]
    advertencias = [
        {"codigo": a.codigo, "mensaje": a.mensaje, "sugerencia": a.sugerencia or ""}
        for a in informe.advertencias
    ]

    template = Template(HTML_TEMPLATE)
    html = template.render(
        obra=despiece.obra,
        normativa=despiece.normativa.value,
        fecha=despiece.created_at.strftime("%d/%m/%Y %H:%M"),
        total_kg=total_kg,
        total_barras=total_barras,
        n_tipos=len(despiece.barras),
        n_errores=len(informe.errores),
        puntuacion=informe.puntuacion,
        resumen=resumen,
        barras=barras_html,
        errores=errores,
        advertencias=advertencias,
    )

    try:
        from weasyprint import HTML as WeasyHTML
        WeasyHTML(string=html).write_pdf(output_path)
        return True
    except ImportError:
        try:
            import pdfkit
            pdfkit.from_string(html, output_path)
            return True
        except ImportError:
            with open(output_path.replace(".pdf", ".html"), "w") as f:
                f.write(html)
            return False
