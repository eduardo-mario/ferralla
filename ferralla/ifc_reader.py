"""
Integración con modelos BIM IFC para extraer armaduras.

Lee archivos IFC2x3/IFC4 y extrae:
- IfcReinforcingBar (diámetro, longitud, forma, cantidad)
- IfcReinforcingMesh (mallazo)
- Geometría asociada y posición en estructura
"""
from __future__ import annotations
import json
import math
import re
from pathlib import Path
from typing import Optional
from .models import Acero, Barra, Despiece, FormaDoblado, Normativa
from .shapes import crear_forma_desde_parametros, calcular_peso, ShapeClassifier

try:
    import ifcopenshell
    HAS_IFCOPENSHELL = True
except ImportError:
    HAS_IFCOPENSHELL = False


STEEL_GRADE_MAP = {
    "B500SD": Acero.B500SD,
    "B500T": Acero.B500T,
    "B400S": Acero.B400S,
    "S500": Acero.B500SD,
    "S400": Acero.B400S,
    "GRADE60": Acero.GRADE_60,
    "GRADE40": Acero.GRADE_40,
    "500": Acero.B500SD,
    "400": Acero.B400S,
}


def _mapear_acero(nombre: str) -> Acero:
    if not nombre:
        return Acero.B500SD
    for k, v in STEEL_GRADE_MAP.items():
        if k.lower() in nombre.lower():
            return v
    return Acero.B500SD


class IFCReader:
    def __init__(self):
        self.classifier = ShapeClassifier()
        self.file = None

    def leer_archivo(self, path: str) -> list[dict]:
        if not HAS_IFCOPENSHELL:
            raise ImportError(
                "ifcopenshell no está instalado. "
                "Descárgalo desde: https://blenderbim.org/ "
                "o instala: pip install ifcopenshell"
            )

        self.file = ifcopenshell.open(path)
        barras_encontradas = []

        # 1. Extraer IfcReinforcingBar
        for elem in self.file.by_type("IfcReinforcingBar"):
            info = self._extraer_rebar(elem)
            if info:
                barras_encontradas.append(info)

        # 2. Extraer IfcReinforcingMesh (mallazo)
        for elem in self.file.by_type("IfcReinforcingMesh"):
            info = self._extraer_mesh(elem)
            if info:
                barras_encontradas.extend(info)

        # 3. Extraer IfcElementAssembly (conjuntos de armaduras)
        for elem in self.file.by_type("IfcElementAssembly"):
            if elem.is_typed_by("IfcReinforcingBar"):
                for child in self._get_children(elem):
                    info = self._extraer_rebar(child)
                    if info:
                        barras_encontradas.append(info)

        return barras_encontradas

    def _extraer_rebar(self, elem) -> Optional[dict]:
        try:
            props = {}
            for rel in elem.IsDefinedBy:
                if rel.is_a("IfcRelDefinesByProperties"):
                    pset = rel.RelatingPropertyDefinition
                    if pset.is_a("IfcPropertySet"):
                        for prop in pset.HasProperties:
                            if prop.is_a("IfcPropertySingleValue"):
                                props[prop.Name] = prop.NominalValue.wrappedValue
                                if hasattr(prop.NominalValue, "wrappedValue"):
                                    props[prop.Name] = prop.NominalValue.wrappedValue

            diametro = None
            if hasattr(elem, "NominalDiameter") and elem.NominalDiameter:
                diametro = int(round(elem.NominalDiameter))
            elif "BarDiameter" in props:
                diametro = int(round(props["BarDiameter"]))

            if not diametro:
                diametro = 12

            longitud = None
            if hasattr(elem, "BarLength") and elem.BarLength:
                longitud = float(elem.BarLength)
            elif "BarLength" in props:
                longitud = float(props["BarLength"])

            cantidad = 1
            if hasattr(elem, "NumberOfBars") and elem.NumberOfBars is not None:
                cantidad = int(elem.NumberOfBars)
            elif "NumberOfBars" in props:
                cantidad = int(props["NumberOfBars"])

            acero = _mapear_acero(
                getattr(elem, "SteelGrade", None) or props.get("SteelGrade", "")
            )

            nombre = getattr(elem, "Name", None) or f"IFC_B{id(elem)}"
            if not nombre:
                nombre = f"IFC_B{id(elem)}"

            codigo_forma = props.get("ShapeCode", "00")
            dims = self._extraer_dimensiones(elem, props)

            if not dims and longitud:
                dims = [longitud]
                codigo_forma = "00"

            if not dims:
                dims = [1000]

            ubicacion = self._ubicacion_desde_contenedor(elem)

            return {
                "marca": nombre,
                "diametro": diametro,
                "acero": acero.value,
                "codigo_forma": str(codigo_forma).zfill(2),
                "dimensiones": [float(d) for d in dims],
                "cantidad": cantidad,
                "ubicacion": ubicacion,
                "notas": [f"IFC_GUID:{elem.GlobalId}"],
            }

        except Exception as e:
            return None

    def _extraer_mesh(self, elem) -> list[dict]:
        resultados = []
        try:
            props = {}
            for rel in elem.IsDefinedBy:
                if rel.is_a("IfcRelDefinesByProperties"):
                    pset = rel.RelatingPropertyDefinition
                    if pset.is_a("IfcPropertySet"):
                        for prop in pset.HasProperties:
                            if prop.is_a("IfcPropertySingleValue"):
                                props[prop.Name] = prop.NominalValue.wrappedValue

            nombre = getattr(elem, "Name", None) or f"IFC_MESH{id(elem)}"

            diam_l = int(round(props.get("LongitudinalBarDiameter", 8)))
            diam_t = int(round(props.get("TransverseBarDiameter", 8)))
            sep_l = int(round(props.get("LongitudinalBarSpacing", 200)))
            sep_t = int(round(props.get("TransverseBarSpacing", 200)))

            resultados.append({
                "marca": f"{nombre}_L",
                "diametro": diam_l,
                "acero": "B500SD",
                "codigo_forma": "00",
                "dimensiones": [props.get("MeshLength", 6000)],
                "cantidad": props.get("NumberOfLongitudinalBars", 10),
                "separacion": sep_l,
                "ubicacion": f"mesh_{nombre}",
            })
            resultados.append({
                "marca": f"{nombre}_T",
                "diametro": diam_t,
                "acero": "B500SD",
                "codigo_forma": "00",
                "dimensiones": [props.get("MeshWidth", 2000)],
                "cantidad": props.get("NumberOfTransverseBars", 10),
                "separacion": sep_t,
                "ubicacion": f"mesh_{nombre}",
            })
        except Exception:
            pass

        return resultados

    def _extraer_dimensiones(self, elem, props: dict) -> list[float]:
        dims = []
        for axis in ["L1", "L2", "L3", "L4", "A", "B", "C", "D"]:
            if axis in props:
                dims.append(float(props[axis]))
        return dims

    def _ubicacion_desde_contenedor(self, elem) -> str:
        partes = []
        for rel in getattr(elem, "ContainedInStructure", []):
            structure = rel.RelatingStructure
            while structure:
                nombre = getattr(structure, "Name", None)
                if nombre:
                    partes.insert(0, nombre)
                structure = getattr(structure, "Decomposes", None)
                if structure:
                    structure = structure[0].RelatingObject if structure else None
                else:
                    break
        return "/".join(partes) if partes else ""

    def _get_children(self, elem) -> list:
        hijos = []
        for rel in getattr(elem, "IsDecomposedBy", []):
            for child in rel.RelatedObjects:
                hijos.append(child)
        return hijos


def importar_ifc(path: str, normativa: str = "EHE",
                 output_json: Optional[str] = None) -> Despiece:
    reader = IFCReader()
    filas = reader.leer_archivo(path)

    if not filas:
        raise ValueError(
            f"No se encontraron armaduras (IfcReinforcingBar) en {path}"
        )

    barras = []
    for f in filas:
        forma = crear_forma_desde_parametros(
            f.get("codigo_forma", "00"),
            f.get("dimensiones", [1000]),
            f["diametro"],
            f.get("acero", "B500SD"),
        )

        barra = Barra(
            marca=f["marca"],
            diametro=f["diametro"],
            acero=Acero(f.get("acero", "B500SD")),
            forma=forma,
            cantidad=f.get("cantidad", 1),
            separacion=f.get("separacion"),
            recubrimiento=f.get("recubrimiento", 20),
            ubicacion=f.get("ubicacion", ""),
            notas=f.get("notas", []),
        )
        barra.peso_total_kg = calcular_peso(forma.desarrollo, barra.diametro, barra.cantidad)
        barras.append(barra)

    despiece = Despiece(
        obra=f"IFC: {Path(path).name}",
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
