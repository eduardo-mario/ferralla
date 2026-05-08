"""
Tests unitarios de los modelos Pydantic.
"""
import pytest
from datetime import datetime
from ferralla.models import (
    Acero, Barra, Despiece, FormaDoblado, Normativa,
    InformeErrores, ResultadoCheck, NivelError, PlanoAcotado,
)


class TestFormaDoblado:
    def test_creacion_minima(self):
        f = FormaDoblado(
            codigo="00", nombre="Recta",
            segmentos=[6000], angulos=[],
            desarrollo=6000.0,
        )
        assert f.codigo == "00"
        assert f.nombre == "Recta"
        assert f.segmentos == [6000.0]
        assert f.angulos == []
        assert not f.es_cerrado
        assert f.peso_kg is None

    def test_creacion_completa(self):
        f = FormaDoblado(
            codigo="04", nombre="Estribo",
            segmentos=[250, 400, 250, 400],
            angulos=[90, 90, 90, 90],
            desarrollo=1526.0, es_cerrado=True,
            peso_kg=1.23,
        )
        assert f.es_cerrado
        assert f.peso_kg == 1.23
        assert len(f.segmentos) == 4


class TestBarra:
    def test_creacion_minima(self):
        forma = FormaDoblado(
            codigo="00", nombre="Recta",
            segmentos=[6000], angulos=[], desarrollo=6000.0,
        )
        b = Barra(
            marca="B01", diametro=16,
            acero=Acero.B500SD, forma=forma,
            cantidad=4,
        )
        assert b.marca == "B01"
        assert b.diametro == 16
        assert b.acero == Acero.B500SD
        assert b.cantidad == 4
        assert b.recubrimiento == 20  # default
        assert b.ubicacion == ""

    def test_diametro_fuera_rango(self):
        forma = FormaDoblado(
            codigo="00", nombre="Recta",
            segmentos=[1000], angulos=[], desarrollo=1000.0,
        )
        with pytest.raises(Exception):
            Barra(marca="B01", diametro=50, acero=Acero.B500SD,
                  forma=forma, cantidad=1)

    def test_cantidad_cero(self):
        forma = FormaDoblado(
            codigo="00", nombre="Recta",
            segmentos=[1000], angulos=[], desarrollo=1000.0,
        )
        with pytest.raises(Exception):
            Barra(marca="B01", diametro=12, acero=Acero.B500SD,
                  forma=forma, cantidad=0)


class TestDespiece:
    def test_creacion(self):
        forma = FormaDoblado(
            codigo="00", nombre="Recta",
            segmentos=[6000], angulos=[], desarrollo=6000.0,
        )
        barra = Barra(
            marca="B01", diametro=16, acero=Acero.B500SD,
            forma=forma, cantidad=4, peso_total_kg=37.87,
        )
        d = Despiece(
            obra="Test", normativa=Normativa.EHE,
            barras=[barra],
        )
        assert d.obra == "Test"
        assert d.normativa == Normativa.EHE
        assert len(d.barras) == 1
        assert isinstance(d.created_at, datetime)

    def test_calcular_resumen(self):
        forma = FormaDoblado(
            codigo="00", nombre="Recta",
            segmentos=[6000], angulos=[], desarrollo=6000.0,
        )
        b1 = Barra(marca="B01", diametro=16, acero=Acero.B500SD,
                    forma=forma, cantidad=4, peso_total_kg=37.87)
        b2 = Barra(marca="B02", diametro=12, acero=Acero.B500SD,
                    forma=forma, cantidad=8, peso_total_kg=11.27)

        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b1, b2])
        d.calcular_resumen()

        assert "B500SD_16" in d.resumen
        assert "B500SD_12" in d.resumen
        assert d.resumen["B500SD_16"]["total_kg"] == 37.87
        assert d.resumen["B500SD_16"]["cantidad"] == 4
        assert d.resumen["B500SD_12"]["cantidad"] == 8

    def test_total_kg(self):
        forma = FormaDoblado(
            codigo="00", nombre="Recta",
            segmentos=[6000], angulos=[], desarrollo=6000.0,
        )
        b1 = Barra(marca="B01", diametro=16, acero=Acero.B500SD,
                    forma=forma, cantidad=4, peso_total_kg=37.87)
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b1])
        d.calcular_resumen()
        assert d.total_kg() == pytest.approx(37.87, rel=0.01)


class TestInformeErrores:
    def test_vacio(self):
        inf = InformeErrores()
        assert inf.total == 0
        assert inf.puntuacion == 100

    def test_con_errores(self):
        inf = InformeErrores(errores=[
            ResultadoCheck(nivel=NivelError.ERROR, codigo="TEST-001",
                           mensaje="Error de prueba"),
        ])
        assert inf.total == 1
        assert inf.puntuacion == 85  # 100 - 15

    def test_puntuacion_minima(self):
        muchos = [ResultadoCheck(nivel=NivelError.ERROR, codigo=f"E-{i}",
                                  mensaje=f"Error {i}") for i in range(10)]
        inf = InformeErrores(errores=muchos)
        assert inf.puntuacion == 0  # 100 - 150 = -50 → 0

    def test_resumen_string(self):
        inf = InformeErrores(errores=[
            ResultadoCheck(nivel=NivelError.ERROR, codigo="E-001",
                           mensaje="Algo salió mal"),
        ])
        resumen = inf.resumen()
        assert "E-001" in resumen
        assert "Algo salió mal" in resumen


class TestResultadoCheck:
    def test_creacion_minima(self):
        r = ResultadoCheck(
            nivel=NivelError.ERROR,
            codigo="TEST-001",
            mensaje="Mensaje de prueba",
        )
        assert r.barra is None
        assert r.sugerencia is None

    def test_creacion_completa(self):
        r = ResultadoCheck(
            nivel=NivelError.ADVERTENCIA,
            codigo="TEST-002",
            mensaje="Advertencia",
            barra="B01",
            sugerencia="Haz algo",
        )
        assert r.barra == "B01"
        assert r.sugerencia == "Haz algo"


class TestPlanoAcotado:
    def test_creacion(self):
        forma = FormaDoblado(
            codigo="00", nombre="Recta",
            segmentos=[6000], angulos=[], desarrollo=6000.0,
        )
        barra = Barra(marca="B01", diametro=16, acero=Acero.B500SD,
                       forma=forma, cantidad=4)
        p = PlanoAcotado(
            obra="Test", hoja=1, total_hojas=1,
            escala="1:10", barras=[barra],
        )
        assert p.obra == "Test"
        assert p.hoja == 1
        assert p.escala == "1:10"
        assert p.svg_content == ""
        assert p.errores is None
