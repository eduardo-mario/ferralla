"""
API REST para Ferralla - Despiece y planos de ferralla.

Endpoints:
  POST /api/procesar      Procesar JSON de barras → despiece completo
  POST /api/validar       Validar despiece contra normativa
  POST /api/plano         Generar plano de taller SVG
  POST /api/excel         Exportar a Excel
  POST /api/informe       Generar informe PDF
  POST /api/calcular      Calcular desarrollo y peso de una barra
  GET  /api/formas        Listar formas de doblado
  GET  /api/health        Health check

Uso:
  uvicorn ferralla.api:app --reload --port 8000
"""
from __future__ import annotations
import json
import io
import base64
import tempfile
import os
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .models import Acero, Barra, Despiece, FormaDoblado, Normativa, NivelError
from .shapes import (
    ShapeLibrary, ShapeClassifier, crear_forma_desde_parametros,
    calcular_peso, peso_lineal, calcular_desarrollo,
)
from .validation import ErrorDetector
from .plans import PlanGenerator

app = FastAPI(title="Ferralla API", version="0.1.0",
              description="API para despiece y planos de ferralla")

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

STATIC_DIR = Path(__file__).parent / "static"


# ─── Models ───

class BarraInput(BaseModel):
    marca: str = "B01"
    codigo_forma: str = "00"
    dimensiones: list[float] = [1000]
    diametro: int = 12
    acero: str = "B500SD"
    cantidad: int = 1
    recubrimiento: int = 20
    separacion: Optional[float] = None
    ubicacion: str = ""

class ProcesarInput(BaseModel):
    obra: str = "Obra"
    normativa: str = "EHE"
    barras: list[BarraInput]

class CalcularInput(BaseModel):
    codigo: str = "00"
    dimensiones: str = "1000"
    diametro: int = 12
    acero: str = "B500SD"
    cantidad: int = 1
    marca: str = "B01"


# ─── Helpers ───

def _barras_a_despiece(barras_input: list[BarraInput], obra: str, normativa: str) -> Despiece:
    barras = []
    for b in barras_input:
        forma = crear_forma_desde_parametros(b.codigo_forma, b.dimensiones, b.diametro, b.acero)
        barra = Barra(
            marca=b.marca, diametro=b.diametro,
            acero=Acero(b.acero), forma=forma, cantidad=b.cantidad,
            separacion=b.separacion, recubrimiento=b.recubrimiento,
            ubicacion=b.ubicacion,
        )
        barra.peso_total_kg = calcular_peso(forma.desarrollo, barra.diametro, barra.cantidad)
        barras.append(barra)

    dp = Despiece(obra=obra, normativa=Normativa(normativa), barras=barras)
    dp.calcular_resumen()
    return dp


# ─── Endpoints ───

@app.get("/api/health")
def health():
    return {"status": "ok", "version": "0.1.0"}


@app.get("/api/formas")
def listar_formas():
    lib = ShapeLibrary()
    return {"formas": lib.listar_formas()}


@app.post("/api/calcular")
def calcular_barra(data: CalcularInput):
    dims = [float(x) for x in data.dimensiones.split(",")]
    forma = crear_forma_desde_parametros(data.codigo, dims, data.diametro, data.acero)
    pu = round(peso_lineal(data.diametro) * forma.desarrollo / 1000, 3)
    pt = round(calcular_peso(forma.desarrollo, data.diametro, data.cantidad), 2)
    return {
        "marca": data.marca, "codigo": data.codigo, "nombre": forma.nombre,
        "dimensiones": forma.segmentos, "angulos": forma.angulos,
        "desarrollo_mm": forma.desarrollo, "desarrollo_m": round(forma.desarrollo / 1000, 3),
        "peso_unitario_kg": pu, "peso_total_kg": pt,
    }


@app.post("/api/procesar")
def procesar(data: ProcesarInput):
    despiece = _barras_a_despiece(data.barras, data.obra, data.normativa)
    detector = ErrorDetector(normativa=data.normativa)
    informe = detector.analizar(despiece)

    return {
        "obra": despiece.obra, "normativa": despiece.normativa.value,
        "total_kg": round(despiece.total_kg(), 2),
        "total_barras": sum(b.cantidad for b in despiece.barras),
        "n_tipos": len(despiece.barras),
        "resumen": despiece.resumen,
        "barras": [
            {
                "marca": b.marca, "diametro": b.diametro, "acero": b.acero.value,
                "forma": {"codigo": b.forma.codigo, "nombre": b.forma.nombre},
                "dimensiones": b.forma.segmentos, "angulos": b.forma.angulos,
                "desarrollo_mm": b.forma.desarrollo, "cantidad": b.cantidad,
                "peso_kg": round(b.peso_total_kg, 2), "ubicacion": b.ubicacion,
                "recubrimiento": b.recubrimiento, "separacion": b.separacion,
            }
            for b in despiece.barras
        ],
        "validacion": {
            "puntuacion": informe.puntuacion,
            "errores": [e.model_dump() for e in informe.errores],
            "advertencias": [a.model_dump() for a in informe.advertencias],
            "observaciones": [o.model_dump() for o in informe.observaciones],
        },
    }


@app.post("/api/plano")
def generar_plano(data: ProcesarInput):
    despiece = _barras_a_despiece(data.barras, data.obra, data.normativa)
    detector = ErrorDetector(normativa=data.normativa)
    informe = detector.analizar(despiece)
    gen = PlanGenerator()
    plano = gen.generar_plano(despiece, errores=informe)
    return {"svg": plano.svg_content, "errores": informe.puntuacion}


@app.post("/api/excel")
def exportar_excel(data: ProcesarInput):
    from .exporter import exportar_excel as _exportar_excel
    despiece = _barras_a_despiece(data.barras, data.obra, data.normativa)
    detector = ErrorDetector(normativa=data.normativa)
    informe = detector.analizar(despiece)

    buf = io.BytesIO()
    _exportar_excel(despiece, informe, buf)
    buf.seek(0)
    return StreamingResponse(
        buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={data.obra}_despiece.xlsx"},
    )


@app.post("/api/upload")
async def upload(file: UploadFile = File(...), normativa: str = Form("EHE")):
    """
    Endpoint de subida de archivos (JSON, DXF, PDF, IFC).
    Detecta el tipo por extensión y procesa automáticamente.
    """
    content = await file.read()
    ext = Path(file.filename).suffix.lower()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
    tmp.write(content)
    tmp_path = tmp.name
    tmp.close()

    try:
        if ext == ".json":
            data = json.loads(content)
            barras_data = [BarraInput(**b) for b in data.get("barras", [])]
            result = procesar(ProcesarInput(
                obra=data.get("obra", file.filename),
                normativa=normativa, barras=barras_data
            ))
            return {"tipo": "json", "resultado": result}

        elif ext == ".dxf":
            from .dxf_reader import importar_dxf as _dxf
            despiece = _dxf(tmp_path, 1.0, "", 12, "B500SD", normativa)
            return {"tipo": "dxf", "mensaje": f"Importadas {len(despiece.barras)} barras",
                    "barras": [b.model_dump() for b in despiece.barras],
                    "total_kg": despiece.total_kg()}

        elif ext == ".pdf":
            from .plano_reader import leer_plano as _plano
            despiece = _plano(tmp_path, normativa, None, 12, None)
            return {"tipo": "pdf", "mensaje": f"Extraídas {len(despiece.barras)} barras",
                    "barras": [b.model_dump() for b in despiece.barras],
                    "total_kg": despiece.total_kg()}

        elif ext == ".ifc":
            from .ifc_reader import importar_ifc as _ifc
            despiece = _ifc(tmp_path, normativa, None)
            return {"tipo": "ifc", "mensaje": f"Importadas {len(despiece.barras)} barras",
                    "barras": [b.model_dump() for b in despiece.barras],
                    "total_kg": despiece.total_kg()}

        else:
            raise HTTPException(400, f"Formato no soportado: {ext}")

    finally:
        os.unlink(tmp_path)


if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
