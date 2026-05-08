"""
Tests for PlanoReader: specialized rebar shop drawing PDF reader.
"""
import json
import math
import tempfile
from pathlib import Path
import pytest
from ferralla.plano_reader import PlanoReader, leer_plano


REQUIRES_PDFPLUMBER = pytest.mark.skipif(
    not PlanoReader.__module__,
    reason="Requires pdfplumber",
)


def generar_pdf_tabla(path: str):
    """Genera un PDF de prueba con tabla de ferralla usando fpdf2"""
    from fpdf import FPDF

    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.add_page()
    pdf.set_font("Courier", size=10)

    headers = ["Marca", "Ø(mm)", "Cant", "L1", "L2", "L3", "L4", "Forma"]
    data = [
        ["B01", "16", "4", "6000", "", "", "", "00"],
        ["B02", "12", "8", "1200", "300", "", "", "01"],
        ["E01", "8", "24", "250", "400", "250", "400", "04"],
        ["P01", "10", "18", "300", "300", "300", "300", "04"],
        ["B03", "20", "6", "2000", "400", "2000", "", "03"],
        ["B04", "25", "3", "3000", "800", "3000", "", "02"],
    ]

    col_w = 30
    x_start = 20
    y_start = 40
    row_h = 8

    for j, h in enumerate(headers):
        pdf.set_xy(x_start + j * col_w, y_start)
        pdf.cell(col_w, row_h, h, border=1)

    for i, row in enumerate(data):
        y = y_start + (i + 1) * row_h
        for j, val in enumerate(row):
            pdf.set_xy(x_start + j * col_w, y)
            pdf.cell(col_w, row_h, str(val), border=1)

    pdf.output(path)


def generar_pdf_marcas_dispersas(path: str):
    """Genera un PDF con marcas de barra dispersas (sin tabla estructurada)"""
    from fpdf import FPDF

    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.add_page()
    pdf.set_font("Courier", size=10)

    # Simular marcas dispersas tipo plano — colocar cada palabra individualmente
    items = [
        ("B01", 30, 80), ("Ø16", 55, 80), ("6000", 75, 80), ("00", 100, 80),
        ("B02", 30, 100), ("Ø12", 55, 100), ("1200", 75, 100), ("300", 95, 100), ("01", 110, 100),
        ("E01", 30, 120), ("Ø8", 55, 120), ("250", 70, 120), ("400", 85, 120),
        ("250", 100, 120), ("400", 115, 120), ("04", 130, 120),
        ("B03", 30, 140), ("Ø20", 55, 140), ("2000", 75, 140), ("400", 95, 140), ("2000", 110, 140), ("03", 130, 140),
    ]
    for txt, x, y in items:
        pdf.set_xy(x, y)
        pdf.cell(15, 7, txt)

    pdf.output(path)


class TestPlanoReaderDirecto:
    """Pruebas directas sobre PlanoReader sin pasar por leer_plano"""

    def test_detectar_columnas_completas(self):
        reader = PlanoReader()
        headers = reader._detectar_columnas(
            ["Marca", "Ø(mm)", "Cant", "L1", "L2", "L3", "L4", "Forma", "Long"]
        )
        assert headers.get("marca") == 0
        assert headers.get("diametro") == 1
        assert headers.get("cantidad") == 2
        assert headers.get("dim1") == 3
        assert headers.get("dim2") == 4
        assert headers.get("dim3") == 5
        assert headers.get("dim4") == 6
        assert headers.get("forma") == 7
        assert headers.get("longitud") == 8

    def test_detectar_columnas_parciales(self):
        reader = PlanoReader()
        headers = reader._detectar_columnas(["Pos.", "Diam", "Uds", "Obs"])
        assert headers.get("marca") == 0
        assert headers.get("diametro") == 1
        assert headers.get("cantidad") == 2

    def test_mapear_por_posicion_valido(self):
        reader = PlanoReader()
        headers = {"marca": 0, "diametro": 1, "cantidad": 2, "dim1": 3, "forma": 4}
        textos = ["B01", "16", "4", "6000", "00"]
        result = reader._mapear_por_posicion(textos, headers)
        assert result is not None
        assert result["marca"] == "B01"
        assert result["diametro"] == 16
        assert result["cantidad"] == 4
        assert result["dimensiones"] == [6000.0]
        assert result["codigo_forma"] == "00"

    def test_mapear_por_posicion_sin_marca(self):
        reader = PlanoReader()
        result = reader._mapear_por_posicion(
            ["123", "12", "2", "1000", "00"],
            {"marca": 0},
        )
        assert result is None

    def test_mapear_por_posicion_multiples_dim(self):
        reader = PlanoReader()
        headers = {"marca": 0, "dim1": 1, "dim2": 2, "dim3": 3, "dim4": 4}
        textos = ["E01", "250", "400", "250", "400"]
        result = reader._mapear_por_posicion(textos, headers)
        assert result is not None
        assert result["marca"] == "E01"
        assert result["dimensiones"] == [250.0, 400.0, 250.0, 400.0]

    def test_extraer_datos_desde_texto_completo(self):
        reader = PlanoReader()
        result = reader._extraer_datos_de_texto("B01 Ø16mm 6000mm 00 B500SD")
        assert result is not None
        assert result["diametro"] == 16
        assert result["codigo_forma"] == "00"
        assert result["acero"] == "B500SD"

    def test_extraer_datos_solo_diametro(self):
        reader = PlanoReader()
        result = reader._extraer_datos_de_texto("Ø12 B500SD")
        assert result is not None
        assert result["diametro"] == 12
        assert result.get("acero") == "B500SD"
        assert "dimensiones" not in result

    def test_extraer_datos_sin_datos(self):
        reader = PlanoReader()
        result = reader._extraer_datos_de_texto("texto sin numeros ni marcas")
        assert result is None

    def test_extraer_datos_dimensiones_multiples(self):
        reader = PlanoReader()
        result = reader._extraer_datos_de_texto("250 400 250 400 04")
        assert result is not None
        assert result["codigo_forma"] == "04"
        assert len(result["dimensiones"]) == 4

    def test_parsear_ocr_valido(self):
        reader = PlanoReader()
        texto = "B01 16 4 6000 00\nB02 12 8 1200 300 01\n"
        filas = reader._parsear_ocr(texto)
        assert len(filas) == 2
        assert filas[0]["marca"] == "B01"
        assert filas[0]["diametro"] == 16
        assert filas[0]["cantidad"] == 4

    def test_parsear_ocr_vacio(self):
        reader = PlanoReader()
        assert reader._parsear_ocr("") == []


class TestPlanoReaderConPDF:
    """Pruebas que requieren archivos PDF reales generados dinámicamente"""

    @pytest.fixture
    def pdf_tabla(self, tmp_path):
        path = str(tmp_path / "test_tabla.pdf")
        generar_pdf_tabla(path)
        return path

    @pytest.fixture
    def pdf_marcas(self, tmp_path):
        path = str(tmp_path / "test_marcas.pdf")
        generar_pdf_marcas_dispersas(path)
        return path

    def test_leer_archivo_tabla(self, pdf_tabla):
        reader = PlanoReader()
        filas = reader.leer_archivo(pdf_tabla)
        assert len(filas) > 0
        marcas = [f["marca"] for f in filas if "marca" in f]
        assert "B01" in marcas
        assert "E01" in marcas

    def test_leer_plano_tabla(self, pdf_tabla):
        despiece = leer_plano(pdf_tabla, normativa="EHE")
        assert despiece is not None
        assert len(despiece.barras) > 0
        marcas = [b.marca for b in despiece.barras]
        assert "B01" in marcas
        assert despiece.total_kg() > 0

    def test_leer_plano_con_output_json(self, pdf_tabla, tmp_path):
        output = str(tmp_path / "resultado.json")
        despiece = leer_plano(pdf_tabla, normativa="EHE", output_json=output)
        assert despiece is not None
        with open(output) as f:
            data = json.load(f)
        assert "barras" in data
        assert len(data["barras"]) > 0

    def test_leer_archivo_marcas(self, pdf_marcas):
        reader = PlanoReader()
        filas = reader.leer_archivo(pdf_marcas)
        assert len(filas) > 0
        marcas = [f["marca"] for f in filas if "marca" in f]
        assert "B01" in marcas
        assert "E01" in marcas

    def test_leer_plano_marcas(self, pdf_marcas):
        despiece = leer_plano(pdf_marcas, normativa="EHE")
        assert despiece is not None
        assert len(despiece.barras) > 0
        marcas = [b.marca for b in despiece.barras]
        assert "B01" in marcas

    def test_obra_nombre(self, pdf_tabla):
        despiece = leer_plano(pdf_tabla)
        assert "test_tabla" in despiece.obra

    def test_error_sin_pdf(self):
        with pytest.raises(ValueError):
            leer_plano("/no/existe/archivo.pdf")


class TestPlanoReaderDetectarTabla:
    """Pruebas de la detección de tabla a partir de listas de palabras"""

    @pytest.fixture
    def reader(self):
        return PlanoReader()

    def _palabra(self, texto, x, y, page=1):
        return {"texto": texto, "x": float(x), "y": float(y), "page": page}

    def _construir_palabras_tabla(self):
        palabras = []
        # Header row
        headers = ["Marca", "Diam", "Cant", "L1", "L2", "Forma"]
        for i, h in enumerate(headers):
            palabras.append(self._palabra(h, 20 + i * 30, 40))
        # Data rows
        datos = [
            ("B01", "16", "4", "6000", "", "00"),
            ("E01", "8", "24", "250", "400", "04"),
        ]
        for r, row in enumerate(datos):
            y = 50 + r * 10
            for i, v in enumerate(row):
                if v:
                    palabras.append(self._palabra(v, 20 + i * 30, y))
        return palabras

    def test_detectar_tabla_completa(self, reader):
        palabras = self._construir_palabras_tabla()
        filas = reader._detectar_tabla(palabras)
        assert len(filas) == 2
        assert filas[0]["marca"] == "B01"
        assert filas[1]["marca"] == "E01"

    def test_detectar_tabla_sin_header_no_resultados(self, reader):
        palabras = [self._palabra("B01", 20, 50)]
        filas = reader._detectar_tabla(palabras)
        assert filas == []

    def test_detectar_tabla_pocas_filas(self, reader):
        palabras = [self._palabra("Marca", 20, 40)]
        filas = reader._detectar_tabla(palabras)
        assert filas == []


class TestPlanoReaderMarcasDispersas:
    """Pruebas de detección de marcas dispersas"""

    @pytest.fixture
    def reader(self):
        return PlanoReader()

    def _palabra(self, texto, x, y, page=1):
        return {"texto": texto, "x": float(x), "y": float(y), "page": page}

    def test_detectar_marca_simple(self, reader):
        palabras = [
            self._palabra("B01", 100, 100),
            self._palabra("Ø16", 105, 102),
            self._palabra("6000", 110, 100),
            self._palabra("00", 120, 101),
        ]
        filas = reader._detectar_marcas_dispersas(palabras)
        assert len(filas) >= 1
        assert filas[0]["marca"] == "B01"

    def test_multiples_marcas(self, reader):
        palabras = [
            self._palabra("B01", 100, 100),
            self._palabra("6000", 110, 100),
            self._palabra("B02", 100, 200),
            self._palabra("1200", 110, 200),
        ]
        filas = reader._detectar_marcas_dispersas(palabras)
        marcas = [f["marca"] for f in filas]
        assert "B01" in marcas
        assert "B02" in marcas

    def test_sin_marcas_no_resultados(self, reader):
        palabras = [self._palabra("Hola", 100, 100)]
        filas = reader._detectar_marcas_dispersas(palabras)
        assert filas == []
