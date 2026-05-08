"""
Tests de integración: CLI, DXF, exportación.
"""
import json
import math
import tempfile
from pathlib import Path
import pytest
from click.testing import CliRunner
from ferralla.cli import cli
from ferralla.shapes import crear_forma_desde_parametros, calcular_peso
from ferralla.models import Acero, Barra, Despiece, FormaDoblado, Normativa
from ferralla.plans import PlanGenerator
from ferralla.validation import ErrorDetector


# ─── Fixtures ───

@pytest.fixture
def ejemplo_json(tmp_path):
    data = {
        "obra": "Test Integración",
        "normativa": "EHE",
        "barras": [
            {"marca": "B01", "codigo_forma": "00", "dimensiones": [6000],
             "diametro": 16, "acero": "B500SD", "cantidad": 4,
             "recubrimiento": 30, "ubicacion": "viga_V101"},
            {"marca": "E01", "codigo_forma": "04", "dimensiones": [250, 400, 250, 400],
             "diametro": 8, "acero": "B500SD", "cantidad": 24,
             "recubrimiento": 25, "separacion": 200, "ubicacion": "viga_V101_estribos"},
        ],
    }
    path = tmp_path / "ejemplo.json"
    with open(path, "w") as f:
        json.dump(data, f)
    return path


@pytest.fixture
def runner():
    return CliRunner()


# ─── CLI Tests ───

class TestCLIFormas:
    def test_formas_comando(self, runner):
        result = runner.invoke(cli, ["formas"])
        assert result.exit_code == 0
        assert "Recta" in result.output
        assert "Estribo cerrado" in result.output
        assert "12" in result.output or "00" in result.output


class TestCLICalcular:
    def test_calcular_estribo(self, runner):
        result = runner.invoke(cli, [
            "calcular", "-c", "04", "-d", "250,400,250,400",
            "-o", "8", "-n", "24", "-m", "E01",
        ])
        assert result.exit_code == 0
        assert "Estribo cerrado" in result.output
        assert "1526" in result.output or "1527" in result.output
        assert "14." in result.output  # peso total

    def test_calcular_recta(self, runner):
        result = runner.invoke(cli, [
            "calcular", "-c", "00", "-d", "6000", "-o", "16",
        ])
        assert result.exit_code == 0
        assert "Recta" in result.output
        assert "6000" in result.output

    def test_calcular_error_dims(self, runner):
        result = runner.invoke(cli, [
            "calcular", "-c", "00", "-d", "100,200", "-o", "12",
        ])
        assert result.exit_code != 0


class TestCLIEjemplo:
    def test_genera_ejemplo(self, runner, tmp_path):
        path = tmp_path / "test_ejemplo.json"
        result = runner.invoke(cli, [
            "ejemplo", "--obra", "Test", "--output", str(path),
        ])
        assert result.exit_code == 0
        assert path.exists()
        with open(path) as f:
            data = json.load(f)
        assert data["obra"] == "Test"
        assert len(data["barras"]) > 0


class TestCLIProcesar:
    def test_procesar_json(self, runner, ejemplo_json, tmp_path):
        output = tmp_path / "resultado.json"
        result = runner.invoke(cli, [
            "procesar", str(ejemplo_json),
            "-o", str(output), "--formato", "json",
        ])
        assert result.exit_code == 0
        assert output.exists()
        with open(output) as f:
            data = json.load(f)
        assert "barras" in data
        assert "validacion" in data
        assert len(data["barras"]) == 2

    def test_procesar_txt(self, runner, ejemplo_json):
        result = runner.invoke(cli, [
            "procesar", str(ejemplo_json), "--formato", "txt",
        ])
        assert result.exit_code == 0
        assert "B01" in result.output
        assert "E01" in result.output


class TestCLIValidar:
    def test_validar_ok(self, runner, ejemplo_json):
        result = runner.invoke(cli, [
            "validar", str(ejemplo_json),
        ])
        assert result.exit_code == 0
        assert "Puntuación" in result.output

    def test_validar_con_errores(self, runner, tmp_path):
        data = {
            "obra": "Con errores",
            "barras": [
                {"marca": "B01", "codigo_forma": "00", "dimensiones": [14000],
                 "diametro": 32, "acero": "B500SD", "cantidad": 4, "recubrimiento": 5},
            ],
        }
        path = tmp_path / "errores.json"
        with open(path, "w") as f:
            json.dump(data, f)
        result = runner.invoke(cli, ["validar", str(path)])
        assert result.exit_code == 0
        assert "TRANS-001" in result.output or "REC-001" in result.output


class TestCLIPlano:
    def test_generar_plano(self, runner, ejemplo_json, tmp_path):
        output = tmp_path / "plano.svg"
        result = runner.invoke(cli, [
            "plano", str(ejemplo_json), "-o", str(output),
        ])
        assert result.exit_code == 0
        assert output.exists()
        with open(output) as f:
            content = f.read()
        assert "<svg" in content
        assert "B01" in content or "E01" in content


class TestCLIExcel:
    def test_generar_excel(self, runner, ejemplo_json, tmp_path):
        output = tmp_path / "test.xlsx"
        result = runner.invoke(cli, [
            "excel", str(ejemplo_json), "-o", str(output),
        ])
        assert result.exit_code == 0
        assert output.exists()
        assert output.stat().st_size > 1000


# ─── Plan Generator Tests ───

class TestPlanGenerator:
    def test_generar_plano_simple(self):
        f = crear_forma_desde_parametros("00", [6000], 16, "B500SD")
        b = Barra(marca="B01", diametro=16, acero=Acero.B500SD,
                  forma=f, cantidad=4, peso_total_kg=37.87)
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b])
        d.calcular_resumen()

        gen = PlanGenerator()
        plano = gen.generar_plano(d)
        assert "<svg" in plano.svg_content
        assert "B01" in plano.svg_content
        assert "6000" in plano.svg_content or "B01" in plano.svg_content

    def test_plano_con_errores(self):
        f = crear_forma_desde_parametros("00", [6000], 16, "B500SD")
        b = Barra(marca="B01", diametro=16, acero=Acero.B500SD,
                  forma=f, cantidad=4, recubrimiento=5)
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b])
        d.calcular_resumen()
        detector = ErrorDetector(normativa="EHE")
        informe = detector.analizar(d)

        gen = PlanGenerator()
        plano = gen.generar_plano(d, errores=informe)
        assert "REC-001" in plano.svg_content or "error" in plano.svg_content.lower() or \
               "Error" in plano.svg_content


# ─── End-to-End ───

class TestEndToEnd:
    def test_flujo_completo(self):
        """Desde datos hasta validación + plano + resumen"""
        f1 = crear_forma_desde_parametros("00", [6000], 16, "B500SD")
        f2 = crear_forma_desde_parametros("04", [250, 400, 250, 400], 8, "B500SD")

        b1 = Barra(marca="B01", diametro=16, acero=Acero.B500SD,
                    forma=f1, cantidad=4, recubrimiento=30,
                    ubicacion="viga_V101",
                    peso_total_kg=calcular_peso(f1.desarrollo, 16, 4))
        b2 = Barra(marca="E01", diametro=8, acero=Acero.B500SD,
                    forma=f2, cantidad=24, recubrimiento=25,
                    separacion=200, ubicacion="viga_V101_estribos",
                    peso_total_kg=calcular_peso(f2.desarrollo, 8, 24))
        d = Despiece(obra="E2E Test", normativa=Normativa.EHE, barras=[b1, b2])
        d.calcular_resumen()

        assert len(d.barras) == 2
        assert d.total_kg() > 0

        detector = ErrorDetector(normativa="EHE")
        informe = detector.analizar(d)
        assert informe.puntuacion == 100  # sin errores

        gen = PlanGenerator()
        plano = gen.generar_plano(d)
        assert plano.svg_content
        assert "B01" in plano.svg_content
