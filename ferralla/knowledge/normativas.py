from typing import Optional

NORMATIVAS = {
    "EHE": {
        "nombre": "Instrucción de Hormigón Estructural (España)",
        "pais": "España",
        "dobleces": {
            90: {"r_min": "4Ø", "r_min_fn": lambda d: 4 * d, "gancho_patilla": "5Ø", "gancho_min_fn": lambda d: 5 * d},
            135: {"r_min": "4Ø", "r_min_fn": lambda d: 4 * d},
            180: {"r_min": "2.5Ø", "r_min_fn": lambda d: 2.5 * d, "gancho": "12Ø", "gancho_fn": lambda d: 12 * d},
        },
        "recubrimientos": {
            "I": {"min": 15, "nominal": 20, "condicion": "interior"},
            "IIa": {"min": 25, "nominal": 30, "condicion": "exterior"},
            "IIb": {"min": 30, "nominal": 35, "condicion": "humedad alta"},
            "IIIa": {"min": 35, "nominal": 40, "condicion": "marina"},
            "IIIb": {"min": 40, "nominal": 45, "condicion": "marina agresiva"},
            "IV": {"min": 45, "nominal": 50, "condicion": "química"},
        },
        "tolerancias": {
            "corte": 10,
            "doblado": 5,
            "montaje": 15,
        },
        "separaciones_maximas": {
            "viga": 200,
            "pilar": 300,
            "losa": {"fn": lambda h: min(250, int(2.5 * h))},
            "zapata": 300,
            "muro": 300,
        },
        "cuantias": {
            "viga": {"min": 0.0033, "max": 0.040},
            "pilar": {"min": 0.004, "max": 0.060},
            "losa": {"min": 0.0018, "max": 0.020},
            "zapata": {"min": 0.0020, "max": None},
            "muro": {"min": 0.0020, "max": 0.040},
        },
        "longitud_solape": lambda d: max(40 * d, 300),
        "peso_especifico": 7850,
        "transporte_max": 12000,
        "peso_manual_max": 50,
    },
    "BS_8666": {
        "nombre": "BS 8666 Scheduling of Reinforcement (UK)",
        "pais": "Reino Unido",
        "dobleces": {
            90: {"r_min": "3Ø", "r_min_fn": lambda d: 3 * d},
            135: {"r_min": "3Ø", "r_min_fn": lambda d: 3 * d},
            180: {"r_min": "2Ø", "r_min_fn": lambda d: 2 * d},
        },
        "recubrimientos": {
            "XC1": {"min": 15, "nominal": 20, "condicion": "interior seco"},
            "XC2": {"min": 25, "nominal": 30, "condicion": "húmedo"},
            "XC3": {"min": 30, "nominal": 35, "condicion": "exterior"},
            "XC4": {"min": 35, "nominal": 40, "condicion": "exterior cíclico"},
            "XD1": {"min": 40, "nominal": 45, "condicion": "salpicaduras"},
            "XS1": {"min": 45, "nominal": 50, "condicion": "marina"},
        },
        "tolerancias": {
            "corte": 25,
            "doblado": 5,
            "montaje": 25,
        },
        "separaciones_maximas": {
            "viga": 200,
            "pilar": 300,
            "losa": 300,
            "zapata": 300,
            "muro": 300,
        },
        "cuantias": {
            "viga": {"min": 0.002, "max": 0.040},
            "pilar": {"min": 0.004, "max": 0.060},
            "losa": {"min": 0.0013, "max": 0.020},
            "zapata": {"min": 0.0020, "max": None},
            "muro": {"min": 0.0020, "max": 0.040},
        },
        "longitud_solape": lambda d: max(40 * d, 300),
        "peso_especifico": 7850,
        "transporte_max": 12000,
        "peso_manual_max": 50,
    },
    "ACI_315": {
        "nombre": "ACI 315 Details and Detailing of Concrete Reinforcement (USA)",
        "pais": "EE.UU.",
        "dobleces": {
            90: {"r_min": "3Ø", "r_min_fn": lambda d: 3 * d, "gancho_estribo": "6Ø", "gancho_min_fn": lambda d: max(6 * d, 75)},
            135: {"r_min": "3Ø", "r_min_fn": lambda d: 3 * d, "gancho_sismico": "12Ø", "gancho_sismico_fn": lambda d: max(12 * d, 100)},
            180: {"r_min": "2Ø", "r_min_fn": lambda d: 2 * d, "gancho": "12Ø", "gancho_fn": lambda d: max(12 * d, 150)},
        },
        "recubrimientos": {
            "interior": {"min": 19, "nominal": 25, "condicion": "indoor"},
            "exterior": {"min": 38, "nominal": 50, "condicion": "outdoor"},
            "marino": {"min": 50, "nominal": 65, "condicion": "marina"},
        },
        "tolerancias": {
            "corte": 25,
            "doblado": 6,
            "montaje": 25,
        },
        "separaciones_maximas": {
            "viga": 200,
            "pilar": 300,
            "losa": {"fn": lambda h: min(450, 3 * h)},
            "zapata": 300,
            "muro": 450,
        },
        "cuantias": {
            "viga": {"min": 0.0033, "max": None},
            "pilar": {"min": 0.0100, "max": 0.080},
            "losa": {"min": 0.0018, "max": None},
            "zapata": {"min": 0.0020, "max": None},
            "muro": {"min": 0.0015, "max": 0.060},
        },
        "longitud_solape": lambda d: max(40 * d, 300),
        "peso_especifico": 7850,
        "transporte_max": 12192,
        "peso_manual_max": 60,
    },
}


def get_normativa(nombre: str):
    return NORMATIVAS.get(nombre)
