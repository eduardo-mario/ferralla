from __future__ import annotations
import json
import sys
import math
from pathlib import Path
import click
from .models import (
    Acero, Barra, Despiece, FormaDoblado, Normativa,
    NivelError, PlanoAcotado,
)
from .shapes import (
    ShapeClassifier, ShapeLibrary, crear_forma_desde_parametros,
    calcular_desarrollo, calcular_peso, peso_lineal,
)
from .validation import ErrorDetector
from .plans import PlanGenerator


def _cargar_barras_desde_json(data: dict, normativa: str) -> tuple[list[Barra], Despiece]:
    barras = []
    for bd in data.get("barras", []):
        try:
            forma = crear_forma_desde_parametros(
                bd.get("codigo_forma", "00"),
                bd.get("dimensiones", [bd.get("longitud", 1000)]),
                bd["diametro"],
                bd.get("acero", "B500SD"),
            )
        except (ValueError, KeyError) as e:
            click.echo(f"Error en barra {bd.get('marca', '?')}: {e}", err=True)
            continue

        barra = Barra(
            marca=bd.get("marca", "B01"),
            diametro=bd["diametro"],
            acero=Acero(bd.get("acero", "B500SD")),
            forma=forma,
            cantidad=bd.get("cantidad", 1),
            separacion=bd.get("separacion"),
            recubrimiento=bd.get("recubrimiento", 20),
            ubicacion=bd.get("ubicacion", ""),
            notas=bd.get("notas", []),
        )
        barra.peso_total_kg = calcular_peso(forma.desarrollo, barra.diametro, barra.cantidad)
        barras.append(barra)

    despiece = Despiece(
        obra=data.get("obra", "Sin nombre"),
        normativa=Normativa(normativa),
        barras=barras,
    )
    despiece.calcular_resumen()
    return barras, despiece


@click.group()
def cli():
    """Ferralla - Herramienta para despiece y planos de ferralla"""


@cli.command()
def formas():
    """Lista todas las formas de doblado disponibles"""
    lib = ShapeLibrary()
    click.echo(f"{'Código':<8} {'Nombre':<25} {'Seg.':<5} {'Ángulos':<15} {'Cerrado':<8}")
    click.echo("-" * 70)
    for f in lib.listar_formas():
        ang = ", ".join(str(a) + "°" for a in f["angulos"]) if f["angulos"] else "-"
        click.echo(f"{f['codigo']:<8} {f['nombre']:<25} {f['n_segmentos']:<5} {ang:<15} "
                   f"{'Sí' if f['es_cerrado'] else 'No':<8}")


@cli.command()
@click.option("--codigo", "-c", required=True, help="Código de forma (00-11)")
@click.option("--dimensiones", "-d", required=True, help="Dimensiones separadas por comas (mm)")
@click.option("--diametro", "-o", type=int, required=True, help="Diámetro en mm")
@click.option("--acero", "-a", default="B500SD", help="Tipo de acero")
@click.option("--cantidad", "-n", type=int, default=1, help="Cantidad de barras")
@click.option("--marca", "-m", default="B01", help="Marca de la barra")
def calcular(codigo, dimensiones, diametro, acero, cantidad, marca):
    """Calcula desarrollo y peso de una barra"""
    dims = [float(x) for x in dimensiones.split(",")]
    try:
        forma = crear_forma_desde_parametros(codigo, dims, diametro, acero)
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)

    click.echo(f"\nBarra: {marca}")
    click.echo(f"Forma: {forma.nombre} (Código {codigo})")
    click.echo(f"Dimensiones: {', '.join(f'{d:.0f}mm' for d in forma.segmentos)}")
    click.echo(f"Ángulos: {', '.join(f'{a:.0f}°' for a in forma.angulos) if forma.angulos else '-'}")
    click.echo(f"Desarrollo: {forma.desarrollo:.0f} mm ({forma.desarrollo/1000:.3f} m)")
    click.echo(f"Peso unitario: {peso_lineal(diametro) * forma.desarrollo / 1000:.3f} kg")
    click.echo(f"Peso total ({cantidad} ud): {calcular_peso(forma.desarrollo, diametro, cantidad):.2f} kg")


@cli.command()
@click.argument("input_file", type=click.Path(exists=True))
@click.option("--normativa", "-n", default="EHE", help="Normativa a aplicar")
@click.option("--output", "-o", default="despiece.json", help="Archivo de salida")
@click.option("--formato", "-f", type=click.Choice(["json", "txt"]), default="json")
def procesar(input_file, normativa, output, formato):
    """Procesa un archivo JSON con datos de barras y genera despiece"""
    with open(input_file) as f:
        data = json.load(f)

    if normativa not in [n.value for n in Normativa]:
        click.echo(f"Normativa no soportada. Usar: {[n.value for n in Normativa]}", err=True)
        sys.exit(1)

    barras, despiece = _cargar_barras_desde_json(data, normativa)

    detector = ErrorDetector(normativa=normativa)
    informe = detector.analizar(despiece)

    if formato == "json":
        result = {
            "obra": despiece.obra,
            "normativa": despiece.normativa.value,
            "fecha": despiece.created_at.isoformat(),
            "resumen": despiece.resumen,
            "total_kg": despiece.total_kg(),
            "barras": [
                {
                    "marca": b.marca,
                    "diametro": b.diametro,
                    "acero": b.acero.value,
                    "forma": {"codigo": b.forma.codigo, "nombre": b.forma.nombre},
                    "dimensiones": b.forma.segmentos,
                    "angulos": b.forma.angulos,
                    "desarrollo_mm": b.forma.desarrollo,
                    "desarrollo_m": round(b.forma.desarrollo / 1000, 3),
                    "cantidad": b.cantidad,
                    "peso_kg": b.peso_total_kg,
                    "ubicacion": b.ubicacion,
                    "recubrimiento": b.recubrimiento,
                    "separacion": b.separacion,
                }
                for b in barras
            ],
            "validacion": {
                "puntuacion": informe.puntuacion,
                "errores": [e.model_dump() for e in informe.errores],
                "advertencias": [a.model_dump() for a in informe.advertencias],
                "observaciones": [o.model_dump() for o in informe.observaciones],
            },
        }
        with open(output, "w") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        click.echo(f"Despiece guardado en {output}")
    else:
        click.echo(f"\n=== DESPIECE: {despiece.obra} ===")
        click.echo(f"Normativa: {despiece.normativa.value}")
        click.echo(f"Fecha: {despiece.created_at.strftime('%d/%m/%Y %H:%M')}")
        click.echo(f"\nBarras ({len(barras)} tipos):")
        click.echo(f"{'Marca':<8} {'Ø':<4} {'Forma':<20} {'Dimensiones':<30} {'L_des':<8} {'Cant':<6} {'Peso':<8}")
        click.echo("-" * 90)
        for b in barras:
            dims = " + ".join(f"{s:.0f}" for s in b.forma.segmentos[:4])
            click.echo(f"{b.marca:<8} {str(b.diametro)+'mm':<4} {b.forma.nombre:<20} "
                       f"{dims:<30} {b.forma.desarrollo:<8.0f} {b.cantidad:<6} {b.peso_total_kg:<8.1f}")
        click.echo(f"\nTotal acero: {despiece.total_kg():.1f} kg")
        click.echo(f"\n=== VALIDACIÓN ===")
        click.echo(informe.resumen())


@cli.command()
@click.argument("input_file", type=click.Path(exists=True))
@click.option("--normativa", "-n", default="EHE", help="Normativa")
@click.option("--output", "-o", default="plano_taller.svg", help="Archivo SVG de salida")
@click.option("--formato-plano", "-f", type=click.Choice(["A3", "A2", "A1", "A0"]), default="A3")
@click.option("--escala", "-e", default="1:10")
def plano(input_file, normativa, output, formato_plano, escala):
    """Genera plano de taller a partir de archivo JSON"""
    with open(input_file) as f:
        data = json.load(f)

    if normativa not in [n.value for n in Normativa]:
        click.echo(f"Normativa no soportada. Usar: {[n.value for n in Normativa]}", err=True)
        sys.exit(1)

    barras, despiece = _cargar_barras_desde_json(data, normativa)

    detector = ErrorDetector(normativa=normativa)
    informe = detector.analizar(despiece)

    gen = PlanGenerator(escala=escala, formato=formato_plano)
    plano_obj = gen.generar_plano(despiece, errores=informe, output_path=output)

    click.echo(f"Plano generado: {output}")
    click.echo(f"Errores: {len(informe.errores)}, "
               f"Advertencias: {len(informe.advertencias)}, "
               f"Puntuación: {informe.puntuacion}/100")


@cli.command()
@click.option("--obra", default="Ejemplo", help="Nombre de la obra")
@click.option("--normativa", default="EHE", help="Normativa")
@click.option("--output", "-o", default="ejemplo.json", help="Archivo JSON de salida")
def ejemplo(obra, normativa, output):
    """Genera un archivo JSON de ejemplo con barras típicas"""
    ejemplo_data = {
        "obra": obra,
        "normativa": normativa,
        "barras": [
            {
                "marca": "B01",
                "codigo_forma": "00",
                "dimensiones": [6000],
                "diametro": 16,
                "acero": "B500SD",
                "cantidad": 4,
                "recubrimiento": 30,
                "separacion": None,
                "ubicacion": "viga_V101_inferior",
                "notas": [],
            },
            {
                "marca": "B02",
                "codigo_forma": "01",
                "dimensiones": [1200, 300],
                "diametro": 12,
                "acero": "B500SD",
                "cantidad": 8,
                "recubrimiento": 25,
                "separacion": None,
                "ubicacion": "viga_V101_superior",
                "notas": [],
            },
            {
                "marca": "E01",
                "codigo_forma": "04",
                "dimensiones": [250, 400, 250, 400],
                "diametro": 8,
                "acero": "B500SD",
                "cantidad": 24,
                "recubrimiento": 25,
                "separacion": 200,
                "ubicacion": "viga_V101_estribos",
                "notas": [],
            },
            {
                "marca": "B03",
                "codigo_forma": "03",
                "dimensiones": [2000, 400, 2000],
                "diametro": 20,
                "acero": "B500SD",
                "cantidad": 6,
                "recubrimiento": 35,
                "separacion": None,
                "ubicacion": "losa_L01_inferior",
                "notas": ["armadura_principal"],
            },
            {
                "marca": "P01",
                "codigo_forma": "04",
                "dimensiones": [300, 300, 300, 300],
                "diametro": 10,
                "acero": "B500SD",
                "cantidad": 18,
                "recubrimiento": 30,
                "separacion": 150,
                "ubicacion": "pilar_P03_estribos",
                "notas": ["zona_sismica"],
            },
            {
                "marca": "B04",
                "codigo_forma": "02",
                "dimensiones": [3000, 800, 3000],
                "diametro": 25,
                "acero": "B500SD",
                "cantidad": 3,
                "recubrimiento": 40,
                "separacion": None,
                "ubicacion": "zapata_Z01_inferior",
                "notas": [],
            },
            {
                "marca": "B05",
                "codigo_forma": "02",
                "dimensiones": [1600, 600, 500],
                "diametro": 16,
                "acero": "B500SD",
                "cantidad": 10,
                "recubrimiento": 30,
                "separacion": None,
                "ubicacion": "viga_V102_armadura_montaje",
                "notas": ["barra_U_con_patillas"],
            },
        ],
    }

    with open(output, "w") as f:
        json.dump(ejemplo_data, f, indent=2, ensure_ascii=False)
    click.echo(f"Archivo de ejemplo generado: {output}")
    click.echo("\nPara procesarlo:")
    click.echo(f"  ferralla procesar {output} --normativa {normativa} --output despiece.json")
    click.echo(f"  ferralla plano {output} -o plano_taller.svg")
    click.echo(f"  ferralla validar {output}")


@cli.command()
@click.argument("input_file", type=click.Path(exists=True))
@click.option("--normativa", "-n", default="EHE")
def validar(input_file, normativa):
    """Valida un archivo JSON de despiece"""
    with open(input_file) as f:
        data = json.load(f)

    if normativa not in [n.value for n in Normativa]:
        click.echo(f"Normativa no soportada. Usar: {[n.value for n in Normativa]}", err=True)
        sys.exit(1)

    barras, despiece = _cargar_barras_desde_json(data, normativa)

    detector = ErrorDetector(normativa=normativa)
    informe = detector.analizar(despiece)

    click.echo(f"\n=== VALIDACIÓN: {despiece.obra} ===")
    click.echo(f"Normativa: {normativa}")
    click.echo(informe.resumen())

    if informe.errores:
        click.echo(f"\nErrores ({len(informe.errores)}):")
        for e in informe.errores:
            click.echo(f"  [{e.codigo}] {e.mensaje}")
            if e.sugerencia:
                click.echo(f"    Sugerencia: {e.sugerencia}")

    if informe.advertencias:
        click.echo(f"\nAdvertencias ({len(informe.advertencias)}):")
        for a in informe.advertencias:
            click.echo(f"  [{a.codigo}] {a.mensaje}")


@cli.command()
@click.argument("input_file", type=click.Path(exists=True))
@click.option("--normativa", "-n", default="EHE", help="Normativa")
@click.option("--output", "-o", default="despiece.xlsx", help="Archivo Excel de salida")
def excel(input_file, normativa, output):
    """Exporta despiece a Excel con listado, resumen y validación"""
    with open(input_file) as f:
        data = json.load(f)

    if normativa not in [n.value for n in Normativa]:
        click.echo(f"Normativa no soportada. Usar: {[n.value for n in Normativa]}", err=True)
        sys.exit(1)

    from .exporter import exportar_excel
    barras, despiece = _cargar_barras_desde_json(data, normativa)
    detector = ErrorDetector(normativa=normativa)
    informe = detector.analizar(despiece)
    exportar_excel(despiece, informe, output)
    click.echo(f"Excel generado: {output}")
    click.echo(f"  Hoja 1: Listado Barras ({len(barras)} tipos)")
    click.echo(f"  Hoja 2: Resumen ({len(despiece.resumen)} diámetros)")
    click.echo(f"  Hoja 3: Validación ({informe.total} incidencias)")


@cli.command()
@click.argument("dxf_file", type=click.Path(exists=True))
@click.option("--normativa", "-n", default="EHE", help="Normativa")
@click.option("--escala", "-e", default=1.0, type=float, help="Factor de escala")
@click.option("--capa", "-c", default="", help="Filtrar por capa DXF")
@click.option("--diametro", "-d", default=12, type=int, help="Diámetro por defecto (mm)")
@click.option("--acero", "-a", default="B500SD", help="Tipo de acero por defecto")
@click.option("--output", "-o", default="", help="Archivo salida (default: based on DXF name)")
def importar_dxf(dxf_file, normativa, escala, capa, diametro, acero, output):
    """Importa un archivo DXF y extrae las barras automáticamente"""
    try:
        from .dxf_reader import importar_dxf as _importar_dxf
    except ImportError as e:
        click.echo(f"Error: {e}", err=True)
        click.echo("Instala ezdxf: pip install ezdxf", err=True)
        sys.exit(1)

    despiece = _importar_dxf(dxf_file, escala, capa, diametro, acero, normativa)
    click.echo(f"\nImportadas {len(despiece.barras)} barras desde {dxf_file}")

    # Mostrar resumen
    for b in despiece.barras:
        click.echo(f"  {b.marca:10} Ø{b.diametro:<3} {b.forma.nombre:25} "
                   f"L={b.forma.desarrollo:5.0f}mm  {b.cantidad}ud  {b.peso_total_kg:6.1f}kg")

    click.echo(f"\nTotal: {despiece.total_kg():.1f} kg")

    # Guardar
    if not output:
        output = Path(dxf_file).stem + "_despiece.json"
    result = {
        "obra": despiece.obra,
        "normativa": despiece.normativa.value,
        "barras": [
            {
                "marca": b.marca,
                "codigo_forma": b.forma.codigo,
                "dimensiones": b.forma.segmentos,
                "diametro": b.diametro,
                "acero": b.acero.value,
                "cantidad": b.cantidad,
                "recubrimiento": b.recubrimiento,
                "ubicacion": b.ubicacion,
                "desarrollo_mm": b.forma.desarrollo,
                "peso_kg": b.peso_total_kg,
            }
            for b in despiece.barras
        ],
    }
    with open(output, "w") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    click.echo(f"Despiece guardado en: {output}")

    # Validar
    detector = ErrorDetector(normativa=normativa)
    informe = detector.analizar(despiece)
    if informe.total > 0:
        click.echo(f"\nValidación: {informe.resumen()}")


@cli.command()
@click.argument("pdf_file", type=click.Path(exists=True))
@click.option("--pagina", "-p", type=int, default=None, help="Número de página")
@click.option("--normativa", "-n", default="EHE", help="Normativa")
@click.option("--diametro", "-d", default=12, type=int, help="Diámetro por defecto")
@click.option("--output", "-o", default="", help="Archivo JSON de salida")
def pdf(pdf_file, pagina, normativa, diametro, output):
    """Extrae barras desde un plano PDF"""
    from .plano_reader import leer_plano as _importar_pdf

    if not output:
        output = Path(pdf_file).stem + "_despiece.json"

    try:
        despiece = _importar_pdf(pdf_file, normativa, pagina, diametro, output)
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
        click.echo("Instala pdfplumber: pip install pdfplumber", err=True)
        sys.exit(1)

    click.echo(f"\nExtraídas {len(despiece.barras)} barras desde {pdf_file}")
    for b in despiece.barras:
        click.echo(f"  {b.marca:10} Ø{b.diametro:<3} {b.forma.nombre:25} "
                   f"L={b.forma.desarrollo:5.0f}mm  {b.cantidad:3}ud  {b.peso_total_kg:6.1f}kg")
    click.echo(f"\nTotal: {despiece.total_kg():.1f} kg")
    click.echo(f"Guardado en: {output}")

    detector = ErrorDetector(normativa=normativa)
    informe = detector.analizar(despiece)
    if informe.total > 0:
        click.echo(f"\nValidación: {informe.resumen()}")


@cli.command()
@click.argument("ifc_file", type=click.Path(exists=True))
@click.option("--normativa", "-n", default="EHE", help="Normativa")
@click.option("--output", "-o", default="", help="Archivo JSON de salida")
def ifc(ifc_file, normativa, output):
    """Importa armaduras desde un modelo BIM (IFC)"""
    from .ifc_reader import importar_ifc as _importar_ifc

    if not output:
        output = Path(ifc_file).stem + "_despiece.json"

    try:
        despiece = _importar_ifc(ifc_file, normativa, output)
    except (ImportError, ValueError) as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)

    click.echo(f"\nImportadas {len(despiece.barras)} barras desde {ifc_file}")
    for b in despiece.barras:
        click.echo(f"  {b.marca:10} Ø{b.diametro:<3} {b.forma.nombre:25} "
                   f"L={b.forma.desarrollo:5.0f}mm  {b.cantidad:3}ud  {b.peso_total_kg:6.1f}kg")
    click.echo(f"\nTotal: {despiece.total_kg():.1f} kg")
    click.echo(f"Guardado en: {output}")

    detector = ErrorDetector(normativa=normativa)
    informe = detector.analizar(despiece)
    if informe.total > 0:
        click.echo(f"\nValidación: {informe.resumen()}")


@cli.command()
@click.argument("input_file", type=click.Path(exists=True))
@click.option("--normativa", "-n", default="EHE", help="Normativa")
@click.option("--output", "-o", default="informe.pdf", help="PDF de salida")
@click.option("--abrir", is_flag=True, help="Abrir el PDF al generarlo")
def informe(input_file, normativa, output, abrir):
    """Genera informe PDF profesional del despiece"""
    from .exporter import exportar_excel
    from .report import generar_informe as _generar_informe

    with open(input_file) as f:
        data = json.load(f)

    if normativa not in [n.value for n in Normativa]:
        click.echo(f"Normativa no soportada. Usar: {[n.value for n in Normativa]}", err=True)
        sys.exit(1)

    barras, despiece = _cargar_barras_desde_json(data, normativa)
    detector = ErrorDetector(normativa=normativa)
    er = detector.analizar(despiece)

    ok = _generar_informe(despiece, er, output)
    if ok:
        click.echo(f"Informe PDF generado: {output}")
    else:
        html_out = output.replace(".pdf", ".html")
        click.echo(f"weasyprint no disponible. Informe HTML generado: {html_out}")
        click.echo("Instala: pip install weasyprint o brew install weasyprint")

    if abrir:
        import subprocess
        subprocess.run(["open", output])


if __name__ == "__main__":
    cli()
