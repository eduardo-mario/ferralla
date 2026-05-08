"""
Tests unitarios del motor de formas de doblado.
"""
import math
import pytest
from ferralla.shapes import (
    ShapeLibrary, ShapeClassifier, crear_forma_desde_parametros,
    calcular_desarrollo, calcular_peso, peso_lineal,
    longitud_doblez,
)
from ferralla.models import FormaDoblado


class TestPesoLineal:
    def test_pesos_conocidos(self):
        assert peso_lineal(8) == pytest.approx(0.395, rel=0.01)
        assert peso_lineal(12) == pytest.approx(0.888, rel=0.01)
        assert peso_lineal(16) == pytest.approx(1.578, rel=0.01)
        assert peso_lineal(20) == pytest.approx(2.466, rel=0.01)
        assert peso_lineal(25) == pytest.approx(3.853, rel=0.01)
        assert peso_lineal(32) == pytest.approx(6.313, rel=0.01)

    def test_peso_calculado(self):
        p = peso_lineal(30)
        esperado = math.pi * (15**2) * 7.85e-6 * 1000
        assert p == pytest.approx(esperado, rel=0.01)


class TestLongitudDoblez:
    def test_doblez_90_grados(self):
        l = longitud_doblez(90, 16, "B500SD")
        r = 16 * 4
        esperado = 2 * math.pi * (r + 8) * (90 / 360)
        assert l == pytest.approx(esperado, rel=0.01)

    def test_doblez_180_grados(self):
        l = longitud_doblez(180, 12, "B500SD")
        r = 12 * 2.5
        esperado = 2 * math.pi * (r + 6) * (180 / 360)
        assert l == pytest.approx(esperado, rel=0.01)

    def test_sin_doblez(self):
        assert longitud_doblez(0, 16, "B500SD") == 0.0

    def test_doblez_b500t(self):
        l = longitud_doblez(90, 16, "B500T")
        r = 16 * 2
        esperado = 2 * math.pi * (r + 8) * (90 / 360)
        assert l == pytest.approx(esperado, rel=0.01)


class TestCalcularDesarrollo:
    def test_recta(self):
        d = calcular_desarrollo([6000], [], 16)
        assert d == 6000.0

    def test_l_shape(self):
        d = calcular_desarrollo([1200, 300], [90], 12)
        esperado = 1500 + longitud_doblez(90, 12)
        assert d == pytest.approx(esperado, rel=0.01)

    def test_estribo(self):
        d = calcular_desarrollo([250, 400, 250, 400], [90, 90, 90], 8)
        esperado = 1300 + 3 * longitud_doblez(90, 8)
        assert d == pytest.approx(esperado, rel=0.01)

    def test_z_shape(self):
        d = calcular_desarrollo([2000, 400, 2000], [135, 135], 20)
        esperado = 4400 + 2 * longitud_doblez(135, 20)
        assert d == pytest.approx(esperado, rel=0.01)


class TestCalcularPeso:
    def test_barra_simple(self):
        p = calcular_peso(6000, 16, 4)
        esperado = peso_lineal(16) * 6000 / 1000 * 4
        assert p == pytest.approx(esperado, rel=0.01)

    def test_sin_barras(self):
        assert calcular_peso(1000, 12, 0) == 0.0

    def test_barra_gruesa(self):
        p = calcular_peso(12000, 32, 1)
        esperado = peso_lineal(32) * 12000 / 1000
        assert p == pytest.approx(esperado, rel=0.01)


class TestCrearFormaDesdeParametros:
    def test_recta(self):
        f = crear_forma_desde_parametros("00", [6000], 16, "B500SD")
        assert f.codigo == "00"
        assert f.nombre == "Recta"
        assert f.segmentos == [6000.0]
        assert f.angulos == []
        assert f.desarrollo == 6000.0
        assert not f.es_cerrado

    def test_l_shape(self):
        f = crear_forma_desde_parametros("01", [1200, 300], 12, "B500SD")
        assert f.codigo == "01"
        assert f.nombre == "L / Esquadra"
        assert f.segmentos == [1200.0, 300.0]
        assert f.angulos == [90]
        assert not f.es_cerrado

    def test_estribo(self):
        f = crear_forma_desde_parametros("04", [250, 400, 250, 400], 8, "B500SD")
        assert f.codigo == "04"
        assert f.nombre == "Estribo cerrado 4 lados"
        assert len(f.segmentos) == 4
        assert len(f.angulos) == 4
        assert f.es_cerrado

    def test_circular(self):
        f = crear_forma_desde_parametros("07", [1000], 10, "B500SD")
        assert f.codigo == "07"
        perimetro = 2 * math.pi * 500
        assert f.desarrollo == pytest.approx(perimetro, rel=0.01)

    def test_error_dimensiones(self):
        with pytest.raises(ValueError):
            crear_forma_desde_parametros("00", [100, 200], 16)  # 2 dims pero "00" espera 1

    def test_error_codigo(self):
        with pytest.raises(ValueError):
            crear_forma_desde_parametros("99", [1000], 16)


class TestShapeLibrary:
    def test_listar_formas(self):
        lib = ShapeLibrary()
        formas = lib.listar_formas()
        assert len(formas) == 12

    def test_codigos_disponibles(self):
        lib = ShapeLibrary()
        codigos = [f["codigo"] for f in lib.listar_formas()]
        assert "00" in codigos
        assert "01" in codigos
        assert "04" in codigos
        assert "07" in codigos

    def test_buscar_por_codigo(self):
        tpl = ShapeLibrary.buscar_por_codigo("04")
        assert tpl is not None
        assert tpl["nombre"] == "Estribo cerrado 4 lados"
        assert tpl["es_cerrado"]

    def test_buscar_inexistente(self):
        assert ShapeLibrary.buscar_por_codigo("99") is None


class TestShapeClassifier:
    def setup_method(self):
        self.clf = ShapeClassifier()

    def test_recta_2_vertices(self):
        f = self.clf.clasificar_desde_vertices([(0, 0), (1000, 0)])
        assert f is not None
        assert f.codigo == "00"
        assert f.segmentos == [1000.0]

    def test_l_shape_3_vertices(self):
        f = self.clf.clasificar_desde_vertices([(0, 0), (1000, 0), (1000, 300)])
        assert f is not None
        assert f.codigo == "01"

    def test_estribo_cerrado(self):
        f = self.clf.clasificar_desde_vertices(
            [(0, 0), (300, 0), (300, 500), (0, 500)],
            es_cerrado=True,
        )
        assert f is not None
        assert f.codigo == "04"

    def test_menos_de_2_vertices(self):
        assert self.clf.clasificar_desde_vertices([(0, 0)]) is None

    def test_es_cerrado_detecta_cierre(self):
        assert self.clf._es_cerrado([(0, 0), (100, 0), (100, 100), (0, 0)])

    def test_no_cerrado(self):
        assert not self.clf._es_cerrado([(0, 0), (100, 0), (100, 100)])

    def test_angulo_90_grados(self):
        ang = self.clf._angulo_entre((0, 0), (0, 1), (1, 1))
        assert ang == pytest.approx(90, abs=1)

    def test_angulo_colineales(self):
        ang = self.clf._angulo_entre((0, 0), (1, 0), (2, 0))
        assert ang == pytest.approx(0, abs=1)
