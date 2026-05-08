"""
Lector especializado para planos de ferralla (dibujos técnicos PDF).

Extrae texto con posición (x, y), agrupa palabras por cercanía,
busca marcas de barras (B01, E01, P01...), diámetros (Ø12, 16mm...),
dimensiones y formas, incluso si no están en formato tabla.

También procesa PDFs con tablas estándar como fallback del pdf_reader.
"""
from __future__ import annotations
import json
import re
import math
from pathlib import Path
from collections import defaultdict
from typing import Optional
from .models import Acero, Barra, Despiece, FormaDoblado, Normativa
from .shapes import crear_forma_desde_parametros, calcular_peso, ShapeLibrary


HAS_PDFPLUMBER = False
try:
    import pdfplumber
    HAS_PDFPLUMBER = True
except ImportError:
    pass


# Patrones para detectar marcas de barra en planos
RE_MARCA = re.compile(r"\b([BEPRSV]\d{2,3})\b")
RE_DIAMETRO = re.compile(r"[OoØΦφ]\s*(\d+)|(\d+)\s*mm")
RE_DIMENSION = re.compile(r"\b(\d{2,5})\b")
RE_FORMA = re.compile(r"\b(0[0-9]|1[0-1])\b")
RE_ACERO = re.compile(r"(B500SD|B500T|B400S|GRADE[ _]?60|GRADE[ _]?40|S500|S400)", re.I)


class PlanoReader:
    def __init__(self):
        self.shape_lib = ShapeLibrary()

    def leer_archivo(self, path: str, pagina: Optional[int] = None) -> list[dict]:
        if not HAS_PDFPLUMBER:
            raise ImportError("Instala pdfplumber: pip install pdfplumber")

        with pdfplumber.open(path) as pdf:
            todas_palabras = []
            paginas = [pdf.pages[pagina - 1]] if pagina else pdf.pages
            for page in paginas:
                words = page.extract_words(keep_blank_chars=True, x_tolerance=3)
                for w in words:
                    todas_palabras.append({
                        "texto": w["text"].strip(),
                        "x": w["x0"],
                        "y": w["top"],
                        "page": page.page_number,
                    })

        # Intentar 1: detectar tabla estructurada
        filas = self._detectar_tabla(todas_palabras)
        if filas:
            return filas

        # Intentar 2: buscar marcas de barras dispersas
        filas = self._detectar_marcas_dispersas(todas_palabras)
        if filas:
            return filas

        # Intentar 3: OCR if available
        try:
            from PIL import Image
            import pdf2image
            import pytesseract
            imagenes = pdf2image.convert_from_path(path, dpi=300)
            for img in imagenes:
                texto = pytesseract.image_to_string(img, lang="spa")
                filas = self._parsear_ocr(texto)
                if filas:
                    return filas
        except Exception:
            pass

        return []

    def _detectar_tabla(self, palabras: list[dict]) -> list[dict]:
        """Agrupa palabras por fila (misma Y) y detecta estructura de tabla"""
        if not palabras:
            return []

        TOLERANCIA_Y = 8
        palabras_ord = sorted(palabras, key=lambda w: (w["y"], w["x"]))
        filas_agrupadas = []
        fila_actual = []
        y_actual = None

        for p in palabras_ord:
            if y_actual is None:
                y_actual = p["y"]
            if abs(p["y"] - y_actual) < TOLERANCIA_Y:
                fila_actual.append(p)
            else:
                if fila_actual:
                    filas_agrupadas.append(fila_actual)
                fila_actual = [p]
                y_actual = p["y"]
        if fila_actual:
            filas_agrupadas.append(fila_actual)

        if len(filas_agrupadas) < 2:
            return []

        headers_text = [w["texto"] for w in filas_agrupadas[0]]
        headers = self._detectar_columnas(headers_text)

        if headers.get("marca") is None:
            return []

        # Calcular límites de columnas desde las posiciones X de la cabecera
        cols_words = filas_agrupadas[0]
        col_boundaries = {}
        for campo, idx in headers.items():
            if idx < len(cols_words):
                col_boundaries[campo] = cols_words[idx]["x"]

        resultados = []
        for fila in filas_agrupadas[1:]:
            fila_dict = self._mapear_por_posicion(fila, headers, col_boundaries)
            if fila_dict:
                resultados.append(fila_dict)

        return resultados

    def _detectar_columnas(self, headers: list[str]) -> dict:
        cols = {}
        for i, h in enumerate(headers):
            hl = h.lower()
            if re.search(r"marca|barra|pos|ref", hl):
                cols["marca"] = i
            elif re.search(r"d[ií]am|diametro|[øØφ]", hl):
                cols["diametro"] = i
            elif re.search(r"cant|n[uú]m|uds?|piezas", hl):
                cols["cantidad"] = i
            elif re.search(r"l1|^a\b", hl):
                cols["dim1"] = i
            elif re.search(r"l2|^b\b", hl):
                cols["dim2"] = i
            elif re.search(r"l3|^c\b", hl):
                cols["dim3"] = i
            elif re.search(r"l4|^d\b", hl):
                cols["dim4"] = i
            elif re.search(r"forma|c[oó]d|tipo|fig", hl):
                cols["forma"] = i
            elif re.search(r"long|desarrollo|l_des", hl):
                cols["longitud"] = i
            elif re.search(r"peso|kg", hl):
                cols["peso"] = i
        return cols

    def _mapear_por_posicion(self, fila, headers: dict,
                              col_boundaries: Optional[dict] = None) -> Optional[dict]:
        if headers.get("marca") is None:
            return None

        es_dicts = fila and isinstance(fila[0], dict)

        marca_idx = headers["marca"]
        if marca_idx >= len(fila):
            return None
        marca = fila[marca_idx]["texto"].strip() if es_dicts else fila[marca_idx].strip()
        if not re.match(r"^[A-Z]\d", marca):
            return None

        result = {"marca": marca}

        for campo, idx in headers.items():
            if campo == "marca":
                continue

            if es_dicts and col_boundaries and campo in col_boundaries:
                cx = col_boundaries[campo]
                mejor = None
                mejor_dist = float("inf")
                for p in fila:
                    d = abs(p["x"] - cx)
                    if d < mejor_dist:
                        mejor_dist = d
                        mejor = p
                if mejor is None or mejor_dist > 50:
                    continue
                v = mejor["texto"].strip()
            elif es_dicts:
                if idx >= len(fila):
                    continue
                v = fila[idx]["texto"].strip()
            else:
                if idx >= len(fila):
                    continue
                v = fila[idx].strip()

            if campo == "diametro":
                nums = re.findall(r"\d+", v)
                if nums:
                    result["diametro"] = int(nums[0])
            elif campo == "cantidad":
                nums = re.findall(r"\d+", v)
                if nums:
                    result["cantidad"] = int(nums[0])
            elif campo in ("dim1", "dim2", "dim3", "dim4"):
                nums = re.findall(r"\d+", v.replace(",", "."))
                if nums:
                    result.setdefault("dimensiones", []).append(float(nums[0]))
            elif campo == "forma":
                nums = re.findall(r"\d+", v)
                if nums:
                    result["codigo_forma"] = nums[0].zfill(2)
            elif campo == "longitud":
                nums = re.findall(r"\d+", v)
                if nums:
                    result["desarrollo"] = float(nums[0])

        return result

    def _detectar_marcas_dispersas(self, palabras: list[dict]) -> list[dict]:
        """Busca marcas de barra y datos asociados por proximidad en el plano"""
        grupos_por_marca = defaultdict(list)

        for p in palabras:
            m = RE_MARCA.match(p["texto"])
            if m:
                marca = m.group(1)
                # Buscar palabras cercanas (misma zona)
                cercanas = [
                    w for w in palabras
                    if abs(w["x"] - p["x"]) < 200 and abs(w["y"] - p["y"]) < 30
                    and w["texto"] != p["texto"]
                ]
                grupos_por_marca[marca].extend(cercanas)

        resultados = []
        for marca, cercanas in grupos_por_marca.items():
            texto_completo = " ".join(w["texto"] for w in sorted(cercanas, key=lambda x: x["x"]))
            fila = self._extraer_datos_de_texto(texto_completo)
            if fila:
                fila["marca"] = marca
                resultados.append(fila)

        return resultados

    def _extraer_datos_de_texto(self, texto: str) -> Optional[dict]:
        result = {}

        dm = RE_DIAMETRO.search(texto)
        if dm:
            result["diametro"] = int(dm.group(1) or dm.group(2))

        nums = [int(x) for x in RE_DIMENSION.findall(texto) if 10 <= int(x) <= 30000]
        if nums:
            if len(nums) <= 4:
                result["dimensiones"] = nums[:4]
            else:
                result["dimensiones"] = nums[:4]
                if not result.get("desarrollo"):
                    result["desarrollo"] = float(nums[0])

        fm = RE_FORMA.search(texto)
        if fm:
            result["codigo_forma"] = fm.group(1)

        am = RE_ACERO.search(texto)
        if am:
            result["acero"] = am.group(1).upper()

        if result.get("dimensiones") or result.get("diametro"):
            return result

    def _parsear_ocr(self, texto: str) -> list[dict]:
        filas = []
        lineas = [l.strip() for l in texto.split("\n") if l.strip()]

        for linea in lineas:
            m = re.match(
                r"([A-Z]\d+)\s+[OoØ]?\s*(\d+)\s+(\d+)\s+"
                r"(\d+)(?:\s+(\d+))?(?:\s+(\d+))?(?:\s+(\d+))?(?:\s+(\d+))?"
                r"\s*(\w*)?",
                linea,
            )
            if m:
                dims = [float(x) for x in m.groups()[3:] if x and x.strip()]
                filas.append({
                    "marca": m.group(1),
                    "diametro": int(m.group(2)),
                    "cantidad": int(m.group(3)),
                    "dimensiones": dims[:4] if dims else [],
                })

        return filas


def leer_plano(path: str, normativa: str = "EHE",
               pagina: Optional[int] = None,
               diametro_defecto: int = 12,
               output_json: Optional[str] = None) -> Despiece:
    if not Path(path).exists():
        raise ValueError(f"No se encuentra el archivo: {path}")

    reader = PlanoReader()
    filas = reader.leer_archivo(path, pagina)

    if not filas:
        raise ValueError(
            f"No se pudo extraer información de barras del plano {path}. "
            "Prueba con el archivo DXF original si está disponible."
        )

    barras = []
    for i, f in enumerate(filas):
        dims = f.get("dimensiones", [1000])
        codigo = f.get("codigo_forma", "00")
        diam = f.get("diametro", diametro_defecto)
        cant = f.get("cantidad", 1)
        acero = f.get("acero", "B500SD")

        try:
            forma = crear_forma_desde_parametros(codigo, dims, diam, acero)
        except ValueError:
            forma = crear_forma_desde_parametros("00", [sum(dims) if len(dims) > 1 else dims[0]], diam, acero)

        barra = Barra(
            marca=f.get("marca", f"PLANO_B{i+1:02d}"),
            diametro=diam,
            acero=Acero(acero),
            forma=forma,
            cantidad=cant,
            recubrimiento=f.get("recubrimiento", 20),
            ubicacion=f"plano_{Path(path).stem}",
        )
        barra.peso_total_kg = calcular_peso(forma.desarrollo, barra.diametro, barra.cantidad)
        barras.append(barra)

    despiece = Despiece(
        obra=f"Plano: {Path(path).name}",
        normativa=Normativa(normativa),
        barras=barras,
    )
    despiece.calcular_resumen()

    if output_json:
        with open(output_json, "w") as f:
            json.dump({
                "obra": despiece.obra,
                "normativa": despiece.normativa.value,
                "barras": [
                    {
                        "marca": b.marca, "diametro": b.diametro,
                        "acero": b.acero.value, "codigo_forma": b.forma.codigo,
                        "dimensiones": b.forma.segmentos, "cantidad": b.cantidad,
                        "desarrollo_mm": b.forma.desarrollo,
                        "peso_kg": round(b.peso_total_kg, 2),
                        "ubicacion": b.ubicacion,
                    }
                    for b in barras
                ],
            }, f, indent=2, ensure_ascii=False)

    return despiece
