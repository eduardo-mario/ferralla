"""
Lector de planos PDF de ferralla.

Extrae tablas de barras usando camelot (tablas estructuradas)
y pdfplumber (extracción de texto + coordenadas).
Fallback a OCR con pytesseract para PDFs escaneados.
"""
from __future__ import annotations
import json
import re
import math
from pathlib import Path
from typing import Optional
from .models import Acero, Barra, Despiece, FormaDoblado, Normativa
from .shapes import crear_forma_desde_parametros, calcular_peso


HAS_PDF_LIBS = False
HAS_CAMELOT = False
HAS_OCR = False
HAS_PDFPLUMBER = False

try:
    import pdfplumber
    HAS_PDFPLUMBER = True
    HAS_PDF_LIBS = True
except ImportError:
    pass

try:
    import camelot
    HAS_CAMELOT = True
    HAS_PDF_LIBS = True
except ImportError:
    pass

try:
    import pytesseract
    from PIL import Image
    import pdf2image
    HAS_OCR = True
except ImportError:
    pass


# Patrones para detectar columnas en tablas de ferralla
COLUMN_PATTERNS = {
    "marca": re.compile(r"marca|barra|pos[.]?|ref[.]?", re.I),
    "diametro": re.compile(r"[oøØ\d]\s*mm|di[áa]m|diametro|φ|Ø", re.I),
    "forma": re.compile(r"forma|c[óo]d\.?|tipo|fig\.?", re.I),
    "cantidad": re.compile(r"cant|n[uú]m\.?|uds?|piezas|n°", re.I),
    "longitud": re.compile(r"long|L\s*\(?mm\)?|desarrollo|L_des", re.I),
    "dim1": re.compile(r"L1|a\b|dimensi.n 1", re.I),
    "dim2": re.compile(r"L2|b\b|dimensi.n 2", re.I),
    "dim3": re.compile(r"L3|c\b|dimensi.n 3", re.I),
    "dim4": re.compile(r"L4|d\b|dimensi.n 4", re.I),
    "peso": re.compile(r"peso|kg|peso\s*total", re.I),
    "acero": re.compile(r"acero|calidad|tipo\s*ac", re.I),
    "separacion": re.compile(r"sep[.]?|separaci[oó]n|e\b", re.I),
}


class PDFReader:
    def __init__(self):
        self.resultados = []

    def leer_archivo(self, path: str, pagina: Optional[int] = None,
                     idioma: str = "spa") -> list[dict]:
        path = str(path)
        barras_encontradas = []

        # Intentar 1: camelot para tablas estructuradas
        if HAS_CAMELOT:
            try:
                tablas = camelot.read_pdf(path, pages="all" if pagina is None else str(pagina),
                                          flavor="lattice")
                for tabla in tablas:
                    filas = self._parsear_tabla_camelot(tabla)
                    barras_encontradas.extend(filas)
            except Exception:
                pass

            if not barras_encontradas:
                try:
                    tablas = camelot.read_pdf(path, pages="all" if pagina is None else str(pagina),
                                              flavor="stream")
                    for tabla in tablas:
                        filas = self._parsear_tabla_camelot(tabla)
                        barras_encontradas.extend(filas)
                except Exception:
                    pass

        # Intentar 2: pdfplumber para extracción de texto
        if not barras_encontradas and HAS_PDFPLUMBER:
            try:
                with pdfplumber.open(path) as pdf:
                    paginas = [pdf.pages[pagina - 1]] if pagina else pdf.pages
                    for p in paginas:
                        texto = p.extract_text()
                        tablas = p.extract_tables()
                        for t in tablas:
                            filas = self._parsear_tabla_texto(t)
                            barras_encontradas.extend(filas)
            except Exception:
                pass

        # Intentar 3: OCR para PDFs escaneados
        if not barras_encontradas and HAS_OCR:
            try:
                imagenes = pdf2image.convert_from_path(path,
                    first_page=pagina or 1, last_page=pagina or 9999)
                for img in imagenes:
                    texto = pytesseract.image_to_string(img, lang=idioma)
                    filas = self._parsear_texto_ocr(texto)
                    barras_encontradas.extend(filas)
            except Exception:
                pass

        self.resultados = barras_encontradas
        return barras_encontradas

    def _parsear_tabla_camelot(self, tabla) -> list[dict]:
        filas = []
        headers = self._detectar_headers(tabla.df.iloc[0].tolist())

        for i in range(1, len(tabla.df)):
            fila_raw = tabla.df.iloc[i].tolist()
            fila = self._mapear_fila(headers, fila_raw)
            if fila and self._es_fila_valida(fila):
                filas.append(fila)

        return filas

    def _parsear_tabla_texto(self, tabla: list[list]) -> list[dict]:
        filas = []
        if not tabla or len(tabla) < 2:
            return filas

        headers = self._detectar_headers(tabla[0])
        for row in tabla[1:]:
            fila = self._mapear_fila(headers, row)
            if fila and self._es_fila_valida(fila):
                filas.append(fila)

        return filas

    def _parsear_texto_ocr(self, texto: str) -> list[dict]:
        filas = []
        lineas = [l.strip() for l in texto.split("\n") if l.strip()]

        for linea in lineas:
            partes = re.split(r"\s{2,}|\t", linea)
            if len(partes) >= 3:
                    # Detectar patrón típico: MARCA  Ø  CANT  L1  L2  L3  L4  FORMA
                    m = re.match(
                        r"([A-Z]\d+)\s+[OoØ]?\s*(\d+)\s+(\d+)\s+"
                        r"(\d+)(?:\s+(\d+))?(?:\s+(\d+))?(?:\s+(\d+))?(?:\s+(\d+))?"
                        r"\s*(\w*)?",
                        linea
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

    def _detectar_headers(self, fila: list[str]) -> dict[str, int]:
        headers = {}
        for i, celda in enumerate(fila):
            celda_clean = re.sub(r"\s+", " ", str(celda)).strip()
            for campo, patron in COLUMN_PATTERNS.items():
                if patron.search(celda_clean):
                    headers[campo] = i
                    break
        return headers

    def _mapear_fila(self, headers: dict, fila: list) -> Optional[dict]:
        if not headers:
            return None

        resultado = {}

        if "marca" in headers:
            valor = str(fila[headers["marca"]]).strip()
            if re.match(r"^[A-Z]\d", valor):
                resultado["marca"] = valor

        if "diametro" in headers:
            valor = str(fila[headers["diametro"]]).strip()
            nums = re.findall(r"\d+", valor)
            if nums:
                resultado["diametro"] = int(nums[0])

        if "cantidad" in headers:
            valor = str(fila[headers["cantidad"]]).strip()
            nums = re.findall(r"\d+", valor)
            if nums:
                resultado["cantidad"] = int(nums[0])

        if "longitud" in headers:
            valor = str(fila[headers["longitud"]]).strip()
            nums = re.findall(r"\d+", valor)
            if nums:
                resultado["desarrollo"] = float(nums[0])

        dims = []
        for d in ["dim1", "dim2", "dim3", "dim4"]:
            if d in headers:
                valor = str(fila[headers[d]]).strip()
                nums = re.findall(r"\d+\.?\d*", valor.replace(",", "."))
                if nums:
                    dims.append(float(nums[0]))
        if dims:
            resultado["dimensiones"] = dims

        if "acero" in headers:
            resultado["acero"] = str(fila[headers["acero"]]).strip()

        if "separacion" in headers:
            valor = str(fila[headers["separacion"]]).strip()
            nums = re.findall(r"\d+", valor)
            if nums:
                resultado["separacion"] = int(nums[0])

        if "peso" in headers:
            valor = str(fila[headers["peso"]]).strip()
            nums = re.findall(r"\d+\.?\d*", valor.replace(",", "."))
            if nums:
                resultado["peso_kg"] = float(nums[0])

        return resultado if resultado.get("marca") or resultado.get("diametro") else None

    def _es_fila_valida(self, fila: dict) -> bool:
        if "marca" not in fila and "diametro" not in fila:
            return False
        if "marca" in fila:
            if not re.match(r"^[A-Z][A-Z0-9]*\s*\d+", fila["marca"]):
                return False
        if "dimensiones" in fila:
            if any(d > 50000 for d in fila["dimensiones"]):
                return False
            if any(d <= 0 for d in fila["dimensiones"]):
                return False
        return True


def importar_pdf(path: str, pagina: Optional[int] = None,
                 normativa: str = "EHE", diametro_defecto: int = 12,
                 output_json: Optional[str] = None) -> Despiece:
    reader = PDFReader()
    filas = reader.leer_archivo(path, pagina)

    if not filas:
        raise ValueError(
            "No se pudieron extraer barras del PDF. "
            "Instala dependencias: pip install camelot-py pdfplumber pytesseract pdf2image"
        )

    barras = []
    for f in filas:
        codigo_forma = f.get("codigo_forma", "00")
        dims = f.get("dimensiones", [f.get("longitud", f.get("desarrollo", 1000))])
        if not dims:
            dims = [f.get("desarrollo", 1000)]

        forma = crear_forma_desde_parametros(
            codigo_forma, dims,
            f.get("diametro", diametro_defecto),
            f.get("acero", "B500SD"),
        )

        barra = Barra(
            marca=f.get("marca", f"PDF_B{len(barras)+1:02d}"),
            diametro=f.get("diametro", diametro_defecto),
            acero=Acero(f.get("acero", "B500SD")),
            forma=forma,
            cantidad=f.get("cantidad", 1),
            separacion=f.get("separacion"),
            recubrimiento=f.get("recubrimiento", 20),
            ubicacion=f"PDF_{Path(path).stem}",
        )
        barra.peso_total_kg = calcular_peso(forma.desarrollo, barra.diametro, barra.cantidad)
        barras.append(barra)

    despiece = Despiece(
        obra=f"PDF: {Path(path).name}",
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
                        "dimensiones": b.forma.segmentos,
                        "cantidad": b.cantidad, "ubicacion": b.ubicacion,
                    }
                    for b in barras
                ],
            }, f, indent=2, ensure_ascii=False)

    return despiece
