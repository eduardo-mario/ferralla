"""
Tests unitarios del motor de validación.
"""
import pytest
from ferralla.models import (
    Acero, Barra, Despiece, FormaDoblado, Normativa, NivelError,
)
from ferralla.shapes import crear_forma_desde_parametros, calcular_peso
from ferralla.validation import (
    ErrorDetector, ChequeoLongitudTransporte, ChequeoRecubrimiento,
    ChequeoPesoMaximo, ChequeoGanchosSismorresistentes,
    ChequeoDuplicados, ChequeoDoblezMinimo,
)
from ferralla.knowledge.normativas import NORMATIVAS


@pytest.fixture
def forma_recta():
    return crear_forma_desde_parametros("00", [6000], 16, "B500SD")


@pytest.fixture
def forma_estribo():
    return crear_forma_desde_parametros("04", [250, 400, 250, 400], 8, "B500SD")


@pytest.fixture
def despiece_sano(forma_recta):
    b = Barra(marca="B01", diametro=16, acero=Acero.B500SD,
              forma=forma_recta, cantidad=4, recubrimiento=30,
              peso_total_kg=37.87)
    d = Despiece(obra="Test OK", normativa=Normativa.EHE, barras=[b])
    d.calcular_resumen()
    return d


def test_detector_sano(despiece_sano):
    detector = ErrorDetector(normativa="EHE")
    informe = detector.analizar(despiece_sano)
    assert informe.puntuacion == 100
    assert len(informe.errores) == 0
    assert len(informe.advertencias) == 0


class TestChequeoLongitudTransporte:
    def test_barra_normal(self, forma_recta):
        b = Barra(marca="B01", diametro=16, acero=Acero.B500SD,
                  forma=forma_recta, cantidad=4)
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b])
        check = ChequeoLongitudTransporte()
        r = check.ejecutar(d, NORMATIVAS["EHE"])
        assert len(r) == 0

    def test_barra_larga(self):
        f = crear_forma_desde_parametros("00", [14000], 20, "B500SD")
        b = Barra(marca="B01", diametro=20, acero=Acero.B500SD,
                  forma=f, cantidad=2)
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b])
        check = ChequeoLongitudTransporte()
        r = check.ejecutar(d, NORMATIVAS["EHE"])
        assert len(r) == 1
        assert r[0].codigo == "TRANS-001"
        assert r[0].nivel == NivelError.ADVERTENCIA

    def test_barra_muy_larga(self):
        f = crear_forma_desde_parametros("00", [16000], 25, "B500SD")
        b = Barra(marca="B01", diametro=25, acero=Acero.B500SD,
                  forma=f, cantidad=1)
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b])
        check = ChequeoLongitudTransporte()
        r = check.ejecutar(d, NORMATIVAS["EHE"])
        assert len(r) == 1
        assert r[0].nivel == NivelError.ERROR


class TestChequeoRecubrimiento:
    def test_recubrimiento_suficiente(self, forma_recta):
        b = Barra(marca="B01", diametro=16, acero=Acero.B500SD,
                  forma=forma_recta, cantidad=4, recubrimiento=30)
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b])
        check = ChequeoRecubrimiento()
        r = check.ejecutar(d, NORMATIVAS["EHE"])
        assert len(r) == 0

    def test_recubrimiento_insuficiente(self, forma_recta):
        b = Barra(marca="B01", diametro=16, acero=Acero.B500SD,
                  forma=forma_recta, cantidad=4, recubrimiento=5)
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b])
        check = ChequeoRecubrimiento()
        r = check.ejecutar(d, NORMATIVAS["EHE"])
        assert len(r) == 1
        assert r[0].codigo == "REC-001"
        assert r[0].nivel == NivelError.ERROR


class TestChequeoPesoMaximo:
    def test_peso_normal(self, forma_recta):
        # Ø16 × 6m ≈ 9.5kg → OK
        b = Barra(marca="B01", diametro=16, acero=Acero.B500SD,
                  forma=forma_recta, cantidad=4, peso_total_kg=37.87)
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b])
        check = ChequeoPesoMaximo()
        r = check.ejecutar(d, NORMATIVAS["EHE"])
        assert len(r) == 0

    def test_peso_excesivo(self):
        f = crear_forma_desde_parametros("00", [12000], 32, "B500SD")
        b = Barra(marca="B01", diametro=32, acero=Acero.B500SD,
                  forma=f, cantidad=1, peso_total_kg=94.7)
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b])
        check = ChequeoPesoMaximo()
        r = check.ejecutar(d, NORMATIVAS["EHE"])
        assert len(r) == 1
        assert r[0].codigo == "PRL-001"


class TestChequeoGanchosSismorresistentes:
    def test_estribo_sismico_sin_135(self, forma_estribo):
        b = Barra(marca="E01", diametro=8, acero=Acero.B500SD,
                  forma=forma_estribo, cantidad=10, recubrimiento=25,
                  ubicacion="pilar_P01", notas=["zona_sismica"])
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b])
        check = ChequeoGanchosSismorresistentes()
        r = check.ejecutar(d, NORMATIVAS["EHE"])
        assert len(r) >= 1
        assert r[0].codigo == "SIS-001"

    def test_estribo_normal(self, forma_estribo):
        b = Barra(marca="E01", diametro=8, acero=Acero.B500SD,
                  forma=forma_estribo, cantidad=10,
                  ubicacion="viga_V01")
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b])
        check = ChequeoGanchosSismorresistentes()
        r = check.ejecutar(d, NORMATIVAS["EHE"])
        assert len(r) == 0

    def test_estribo_con_135(self):
        f = crear_forma_desde_parametros("11", [200, 300, 200, 300, 100], 8, "B500SD")
        b = Barra(marca="E01", diametro=8, acero=Acero.B500SD,
                  forma=f, cantidad=10, notas=["zona_sismica"])
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b])
        check = ChequeoGanchosSismorresistentes()
        r = check.ejecutar(d, NORMATIVAS["EHE"])
        # Forma 11 ya tiene ángulos 135°, no debería dar SIS-001
        sis_001 = [x for x in r if x.codigo == "SIS-001"]
        assert len(sis_001) == 0


class TestChequeoDuplicados:
    def test_sin_duplicados(self, forma_recta):
        b1 = Barra(marca="B01", diametro=16, acero=Acero.B500SD,
                    forma=forma_recta, cantidad=4)
        b2 = Barra(marca="B02", diametro=12, acero=Acero.B500SD,
                    forma=forma_recta, cantidad=8)
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b1, b2])
        check = ChequeoDuplicados()
        r = check.ejecutar(d, NORMATIVAS["EHE"])
        assert len(r) == 0

    def test_con_duplicados(self, forma_recta, forma_estribo):
        b1 = Barra(marca="B01", diametro=16, acero=Acero.B500SD,
                    forma=forma_recta, cantidad=4)
        b2 = Barra(marca="B01", diametro=8, acero=Acero.B500SD,
                    forma=forma_estribo, cantidad=10)
        d = Despiece(obra="Test", normativa=Normativa.EHE, barras=[b1, b2])
        check = ChequeoDuplicados()
        r = check.ejecutar(d, NORMATIVAS["EHE"])
        assert len(r) == 1
        assert r[0].codigo == "DUP-001"


class TestErrorDetector:
    def test_deteccion_completa(self):
        f_larga = crear_forma_desde_parametros("00", [14000], 32, "B500SD")
        f_estribo = crear_forma_desde_parametros("04", [200, 300, 200, 300], 8, "B500SD")

        barras = [
            Barra(marca="B01", diametro=32, acero=Acero.B500SD,
                  forma=f_larga, cantidad=2, recubrimiento=5,
                  peso_total_kg=189.4),
            Barra(marca="E01", diametro=8, acero=Acero.B500SD,
                  forma=f_estribo, cantidad=10, recubrimiento=25,
                  notas=["zona_sismica"]),
            Barra(marca="B01", diametro=12, acero=Acero.B500SD,
                  forma=crear_forma_desde_parametros("00", [3000], 12, "B500SD"),
                  cantidad=1),
        ]

        d = Despiece(obra="Test Errores", normativa=Normativa.EHE, barras=barras)
        detector = ErrorDetector(normativa="EHE")
        informe = detector.analizar(d)

        assert len(informe.errores) >= 2  # recubrimiento + duplicado
        assert informe.puntuacion < 100

        codigos = [e.codigo for e in informe.errores]
        assert "REC-001" in codigos
        assert "DUP-001" in codigos
