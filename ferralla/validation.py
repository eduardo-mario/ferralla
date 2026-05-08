from __future__ import annotations
import re
from itertools import combinations
from typing import Optional
from .models import (
    Barra, Despiece, InformeErrores, ResultadoCheck, NivelError,
    FormaDoblado, Normativa
)
from .knowledge.normativas import NORMATIVAS


class Check:
    def ejecutar(self, despiece: Despiece, normativa_data: dict) -> list[ResultadoCheck]:
        raise NotImplementedError


class ChequeoDoblezMinimo(Check):
    codigo_base = "DOB"

    def ejecutar(self, despiece: Despiece, normativa_data: dict) -> list[ResultadoCheck]:
        resultados = []
        dobleces_norma = normativa_data.get("dobleces", {})
        for barra in despiece.barras:
            for i, ang in enumerate(barra.forma.angulos):
                ang_int = int(round(ang))
                if ang_int in dobleces_norma:
                    r_min_fn = dobleces_norma[ang_int].get("r_min_fn")
                    if r_min_fn:
                        r_min = r_min_fn(barra.diametro)
                        r_real = barra.diametro * 4
                        if r_real < r_min * 0.9:
                            resultados.append(ResultadoCheck(
                                nivel=NivelError.ERROR,
                                codigo=f"{self.codigo_base}-001",
                                mensaje=f"{barra.marca}: radio de doblez {r_real:.0f}mm "
                                        f"< mínimo {r_min:.0f}mm para ángulo {ang_int}°",
                                barra=barra.marca,
                                sugerencia=f"Aumentar radio a ≥{r_min:.0f}mm "
                                          f"o usar Ø menor"
                            ))
        return resultados


class ChequeoLongitudTransporte(Check):
    codigo_base = "TRANS"

    def ejecutar(self, despiece: Despiece, normativa_data: dict) -> list[ResultadoCheck]:
        resultados = []
        limite = normativa_data.get("transporte_max", 12000)
        for barra in despiece.barras:
            if barra.forma.desarrollo > limite:
                nivel = NivelError.ADVERTENCIA
                if barra.forma.desarrollo > limite * 1.25:
                    nivel = NivelError.ERROR
                resultados.append(ResultadoCheck(
                    nivel=nivel,
                    codigo=f"{self.codigo_base}-001",
                    mensaje=f"{barra.marca}: L={barra.forma.desarrollo/1000:.1f}m "
                            f"supera límite transporte {limite/1000:.1f}m",
                    barra=barra.marca,
                    sugerencia=f"Dividir barra en 2 con solape ≥{40*barra.diametro}mm"
                ))
        return resultados


class ChequeoRecubrimiento(Check):
    codigo_base = "REC"

    def ejecutar(self, despiece: Despiece, normativa_data: dict) -> list[ResultadoCheck]:
        resultados = []
        recs = normativa_data.get("recubrimientos", {})
        if not recs:
            return resultados
        ambiente = getattr(despiece, "ambiente_clase", "I")
        if ambiente not in recs:
            ambiente = list(recs.keys())[0]
        r_min = recs[ambiente]["min"]
        for barra in despiece.barras:
            if barra.recubrimiento < r_min:
                resultados.append(ResultadoCheck(
                    nivel=NivelError.ERROR if barra.recubrimiento < r_min * 0.8 else NivelError.ADVERTENCIA,
                    codigo=f"{self.codigo_base}-001",
                    mensaje=f"{barra.marca}: recubrimiento {barra.recubrimiento}mm "
                            f"< mínimo {r_min}mm para ambiente {ambiente}",
                    barra=barra.marca,
                    sugerencia=f"Aumentar recubrimiento a ≥{r_min}mm"
                ))
        return resultados


class ChequeoPesoMaximo(Check):
    codigo_base = "PRL"

    def ejecutar(self, despiece: Despiece, normativa_data: dict) -> list[ResultadoCheck]:
        resultados = []
        limite = normativa_data.get("peso_manual_max", 50)
        for barra in despiece.barras:
            peso_unitario = barra.peso_total_kg / barra.cantidad if barra.cantidad > 0 else 0
            if peso_unitario > limite:
                resultados.append(ResultadoCheck(
                    nivel=NivelError.ADVERTENCIA,
                    codigo=f"{self.codigo_base}-001",
                    mensaje=f"{barra.marca}: {peso_unitario:.0f}kg/ud > {limite}kg "
                            f"(manipulación manual)",
                    barra=barra.marca,
                    sugerencia="Usar grúa para montaje o reducir longitud"
                ))
        return resultados


class ChequeoSeparacion(Check):
    codigo_base = "SEP"

    def ejecutar(self, despiece: Despiece, normativa_data: dict) -> list[ResultadoCheck]:
        resultados = []
        sep_max = normativa_data.get("separaciones_maximas", {})
        for barra in despiece.barras:
            if barra.separacion is None:
                continue
            elemento = self._detectar_elemento(barra.ubicacion)
            s_max = sep_max.get(elemento, 300)
            if callable(s_max):
                s_max = s_max.get("fn", lambda h: 300)(300)
            elif isinstance(s_max, dict) and "fn" in s_max:
                s_max = s_max["fn"](300)
            if barra.separacion > s_max:
                resultados.append(ResultadoCheck(
                    nivel=NivelError.ADVERTENCIA if barra.separacion < s_max * 1.2 else NivelError.ERROR,
                    codigo=f"{self.codigo_base}-001",
                    mensaje=f"{barra.marca}: separación {barra.separacion}mm "
                            f"> máxima {s_max}mm en {elemento}",
                    barra=barra.marca,
                    sugerencia=f"Reducir separación a ≤{s_max}mm"
                ))
        return resultados

    def _detectar_elemento(self, ubicacion: str) -> str:
        u = ubicacion.lower()
        if "viga" in u:
            return "viga"
        if "pilar" in u:
            return "pilar"
        if "losa" in u:
            return "losa"
        if "zapata" in u or "cimien" in u:
            return "zapata"
        if "muro" in u or "pantalla" in u:
            return "muro"
        return "viga"


class ChequeoCuantias(Check):
    codigo_base = "CUA"

    def ejecutar(self, despiece: Despiece, normativa_data: dict) -> list[ResultadoCheck]:
        resultados = []
        cuantias = normativa_data.get("cuantias", {})
        for barra in despiece.barras:
            elemento = self._detectar_elemento(barra.ubicacion)
            if elemento not in cuantias:
                continue
            cuantia = cuantias[elemento]
            # Estimación simple: área de acero vs sección supuesta
            seccion_asumida = 300 * 500
            area_acero = barra.cantidad * math.pi * (barra.diametro / 2) ** 2
            cuantia_real = area_acero / seccion_asumida
            if cuantia["min"] and cuantia_real < cuantia["min"] * 0.9:
                resultados.append(ResultadoCheck(
                    nivel=NivelError.ADVERTENCIA,
                    codigo=f"{self.codigo_base}-001",
                    mensaje=f"{barra.marca}: cuantía {cuantia_real:.4f} "
                            f"< mínima {cuantia['min']:.4f} en {elemento}",
                    barra=barra.marca,
                    sugerencia="Aumentar diámetro o cantidad de barras"
                ))
            if cuantia["max"] and cuantia_real > cuantia["max"] * 1.1:
                resultados.append(ResultadoCheck(
                    nivel=NivelError.ADVERTENCIA,
                    codigo=f"{self.codigo_base}-002",
                    mensaje=f"{barra.marca}: cuantía {cuantia_real:.4f} "
                            f"> máxima {cuantia['max']:.4f} en {elemento}",
                    barra=barra.marca,
                    sugerencia="Reducir diámetro o cantidad de barras"
                ))
        return resultados

    def _detectar_elemento(self, ubicacion: str) -> str:
        u = ubicacion.lower()
        if "viga" in u:
            return "viga"
        if "pilar" in u:
            return "pilar"
        if "losa" in u:
            return "losa"
        if "zapata" in u or "cimien" in u:
            return "zapata"
        if "muro" in u or "pantalla" in u:
            return "muro"
        return "viga"


class ChequeoConsistenciaGeometrica(Check):
    codigo_base = "GEO"

    def ejecutar(self, despiece: Despiece, normativa_data: dict) -> list[ResultadoCheck]:
        resultados = []
        for barra in despiece.barras:
            from .shapes import longitud_doblez
            suma_segmentos = sum(barra.forma.segmentos)
            suma_dobleces = sum(
                longitud_doblez(a, barra.diametro, barra.acero.value)
                for a in barra.forma.angulos
            )
            desarrollo_esperado = suma_segmentos + suma_dobleces
            dif = abs(desarrollo_esperado - barra.forma.desarrollo)
            if dif > 20 and len(barra.forma.segmentos) > 1:
                resultados.append(ResultadoCheck(
                    nivel=NivelError.ADVERTENCIA,
                    codigo=f"{self.codigo_base}-001",
                    mensaje=f"{barra.marca}: desarrollo esperado {desarrollo_esperado:.0f}mm "
                            f"≠ declarado {barra.forma.desarrollo:.0f}mm (Δ={dif:.0f}mm)",
                    barra=barra.marca,
                    sugerencia="Revisar dimensiones o radios de doblez de la barra"
                ))
        return resultados


class ChequeoDuplicados(Check):
    codigo_base = "DUP"

    def ejecutar(self, despiece: Despiece, normativa_data: dict) -> list[ResultadoCheck]:
        resultados = []
        marcas_vistas = {}
        for barra in despiece.barras:
            if barra.marca in marcas_vistas:
                prev = marcas_vistas[barra.marca]
                if (prev.diametro != barra.diametro or
                    prev.forma.codigo != barra.forma.codigo):
                    resultados.append(ResultadoCheck(
                        nivel=NivelError.ERROR,
                        codigo=f"{self.codigo_base}-001",
                        mensaje=f"Marca {barra.marca} repetida con distintas "
                                f"características (Ø{prev.diametro}/{prev.forma.codigo} "
                                f"vs Ø{barra.diametro}/{barra.forma.codigo})",
                        barra=barra.marca,
                        sugerencia="Renombrar una de las barras"
                    ))
            marcas_vistas[barra.marca] = barra
        return resultados


class ChequeoMarcaSecuencia(Check):
    codigo_base = "SEC"

    def ejecutar(self, despiece: Despiece, normativa_data: dict) -> list[ResultadoCheck]:
        resultados = []
        numeros = []
        for barra in despiece.barras:
            m = re.search(r"(\d+)", barra.marca)
            if m:
                numeros.append(int(m.group(1)))
        if numeros:
            numeros = sorted(set(numeros))
            esperado = set(range(min(numeros), max(numeros) + 1))
            faltan = esperado - set(numeros)
            if faltan:
                resultados.append(ResultadoCheck(
                    nivel=NivelError.OBSERVACION,
                    codigo=f"{self.codigo_base}-001",
                    mensaje=f"Faltan marcas en secuencia: "
                            f"{', '.join(str(i) for i in sorted(faltan))}",
                    sugerencia="Revisar si las marcas omitidas son correctas"
                ))
        return resultados


class ChequeoGanchosSismorresistentes(Check):
    codigo_base = "SIS"

    def ejecutar(self, despiece: Despiece, normativa_data: dict) -> list[ResultadoCheck]:
        resultados = []
        for barra in despiece.barras:
            es_estribo = barra.forma.codigo in ("04", "05", "11")
            es_sismica = any("sism" in n.lower() for n in barra.notas)
            if es_estribo and es_sismica:
                tiene_135 = any(abs(a - 135) <= 5 for a in barra.forma.angulos)
                if not tiene_135:
                    resultados.append(ResultadoCheck(
                        nivel=NivelError.ERROR,
                        codigo=f"{self.codigo_base}-001",
                        mensaje=f"{barra.marca}: estribo en zona sísmica "
                                f"sin ganchos a 135° (ángulos: {barra.forma.angulos})",
                        barra=barra.marca,
                        sugerencia="Añadir ganchos a 135° en estribos sísmicos "
                                  "(EHE Art. 58.4.3 / ACI 318 18.6.4)"
                    ))
                if barra.forma.segmentos and barra.forma.segmentos[-1] < 10 * barra.diametro:
                    extension = barra.forma.segmentos[-1] if barra.forma.segmentos else 0
                    if extension < 10 * barra.diametro:
                        resultados.append(ResultadoCheck(
                            nivel=NivelError.ADVERTENCIA,
                            codigo=f"{self.codigo_base}-002",
                            mensaje=f"{barra.marca}: extensión gancho {extension}mm "
                                    f"< {10*barra.diametro}mm (10Ø) requerido en zona sísmica",
                            barra=barra.marca,
                            sugerencia=f"Aumentar patilla a ≥{10*barra.diametro}mm"
                        ))
        return resultados


class ChequeoDesarrolloAnclaje(Check):
    codigo_base = "ANC"

    def ejecutar(self, despiece: Despiece, normativa_data: dict) -> list[ResultadoCheck]:
        resultados = []
        for barra in despiece.barras:
            lb = max(40 * barra.diametro, 300)
            hay_solape = any("solap" in n.lower() for n in barra.notas)
            if hay_solape:
                long_solape_ok = any(
                    "solape" in n.lower() and any(c.isdigit() for c in n)
                    for n in barra.notas
                )
                if not long_solape_ok:
                    resultados.append(ResultadoCheck(
                        nivel=NivelError.ADVERTENCIA,
                        codigo=f"{self.codigo_base}-001",
                        mensaje=f"{barra.marca}: solape declarado pero sin "
                                f"longitud especificada (mínimo {lb}mm = {40*barra.diametro}Ø)",
                        barra=barra.marca,
                        sugerencia=f"Especificar longitud de solape ≥{lb}mm"
                    ))
        return resultados


class ChequeoCompatibilidadDiametros(Check):
    codigo_base = "DIA"

    NO_COMBINABLES = [(8, 32), (10, 32), (8, 25)]

    def ejecutar(self, despiece: Despiece, normativa_data: dict) -> list[ResultadoCheck]:
        resultados = []
        for barra in despiece.barras:
            for comb in self.NO_COMBINABLES:
                if barra.diametro == comb[0]:
                    otros = [
                        b for b in despiece.barras
                        if b.marca != barra.marca and b.diametro == comb[1]
                    ]
                    if otros:
                        resultados.append(ResultadoCheck(
                            nivel=NivelError.OBSERVACION,
                            codigo=f"{self.codigo_base}-001",
                            mensaje=f"Diámetro {comb[0]}mm ({barra.marca}) y "
                                    f"{comb[1]}mm ({', '.join(b.marca for b in otros)}) "
                                    f"juntos en misma obra: difícil solape",
                            sugerencia="Usar diámetros más próximos para facilitar solapes"
                        ))
        return resultados


class ErrorDetector:
    def __init__(self, normativa: str = "EHE"):
        self.normativa = normativa
        self.checks: list[Check] = [
            ChequeoDoblezMinimo(),
            ChequeoLongitudTransporte(),
            ChequeoRecubrimiento(),
            ChequeoPesoMaximo(),
            ChequeoSeparacion(),
            ChequeoCuantias(),
            ChequeoConsistenciaGeometrica(),
            ChequeoDuplicados(),
            ChequeoMarcaSecuencia(),
            ChequeoGanchosSismorresistentes(),
            ChequeoDesarrolloAnclaje(),
            ChequeoCompatibilidadDiametros(),
        ]

    def analizar(self, despiece: Despiece) -> InformeErrores:
        normativa_data = NORMATIVAS.get(self.normativa, {})
        errores = []
        advertencias = []
        observaciones = []

        for check in self.checks:
            try:
                resultados = check.ejecutar(despiece, normativa_data)
                for r in resultados:
                    if r.nivel == NivelError.ERROR:
                        errores.append(r)
                    elif r.nivel == NivelError.ADVERTENCIA:
                        advertencias.append(r)
                    else:
                        observaciones.append(r)
            except Exception as e:
                observaciones.append(ResultadoCheck(
                    nivel=NivelError.OBSERVACION,
                    codigo="SYS-001",
                    mensaje=f"Error en check {type(check).__name__}: {e}"
                ))

        return InformeErrores(
            errores=errores,
            advertencias=advertencias,
            observaciones=observaciones,
        )


import math
