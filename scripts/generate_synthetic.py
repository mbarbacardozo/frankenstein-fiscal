"""Dataset_Generator: writes the synthetic demo portfolio to data/synthetic/.

Run:  python scripts/generate_synthetic.py [--seed 42] [--caches]

Outputs (all synthetic, all amounts in USD, Status_Date 2026-11-30):
  projects.csv       project_id, name, type
  wbs.csv            project_id, wbs_code, wbs_name, scope_description, budget,
                     planned_start, planned_finish, percent_complete
  cbs.csv            BOQ hierarchy: project_id, code, description, unit, quantity,
                     unit_price, total (chapters N., sub-chapters N.N, items N.N.N)
  change_orders.csv  project_id, wbs_code, co_id, description, amount_usd, status, date
  snapshots.csv      project_id, wbs_code, snapshot_date, actual_percent, actual_cost_usd
  ground_truth.csv   project_id, code, description, wbs_code  (intended Work_Package
                     of each Cost_Item, keyed by the CBS item code)
  stages.csv         project_id, wbs_code, stage, stage_order  (Construction_Stage)
  dataset.json       status_date, currency, seed, label, project list

Photo-linked Work_Packages take their percent_complete from
data/photos/metadata.json (`reported_progress`), unchanged. This script only
reads that file and never writes to data/photos/.

CBS and WBS are written with the src.io printers. The CBS is the budget (a unit
price bill of quantities); AC comes from the weekly snapshots. States are checked
at the Status_Date with BAC_current (approved Change_Orders dated on or before it),
the calendarized PV of src/pv.py and the Threshold_Config.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import subprocess
import sys
from datetime import date, timedelta
from typing import Optional
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import config  # noqa: E402
from src.evm import classify_state  # noqa: E402
from src.io import (  # noqa: E402
    parse_cbs_file, parse_wbs_file, print_cbs, print_wbs,
)
from src.models import CbsRow, WorkPackageRecord  # noqa: E402
from src.pv import ChangeOrderInput, fraction_at, project_pv  # noqa: E402

SEED = 42
CURRENCY = "USD"
DEMO_LABEL = "Synthetic demo scenario"
STATUS_DATE = config.DEFAULT_STATUS_DATE
METADATA_PATH = ROOT / config.PHOTOS_DIR / "metadata.json"
OUT_DIR = ROOT / config.SYNTHETIC_DIR

# --- Construction stages -----------------------------------------------------
STAGE_NAMES = {1: "Engineering", 2: "Procurement", 3: "Civil", 4: "Installation",
               5: "Welding_NDT", 6: "Hydro_Test"}

# Work_Package code of each stage, per project type (codes are independent of stage order).
CODE_OF: dict[str, dict[int, str]] = {
    "pipeline": {1: "1.1", 2: "1.2", 3: "2.1", 4: "2.2", 5: "3.1", 6: "3.2"},
    "flowline": {1: "1.1", 2: "1.2", 3: "3.1", 4: "3.2", 5: "2.1", 6: "2.2"},
    "compressor_plant": {1: "1.1", 2: "1.2", 3: "2.1", 4: "2.2", 5: "3.1", 6: "3.2"},
    "separation_battery": {1: "1.1", 2: "1.2", 3: "2.1", 4: "2.2", 5: "3.1", 6: "3.2"},
}

CHAPTER_NAMES: dict[str, dict[int, str]] = {}
for _t, _c4 in {
    "pipeline": "Tendido de línea y soldadura",
    "flowline": "Tendido de línea de flujo",
    "compressor_plant": "Instalaciones mecánicas",
    "separation_battery": "Instalaciones mecánicas",
}.items():
    CHAPTER_NAMES[_t] = {
        1: "Actividades preliminares", 2: "Mantenimiento de camino y planchada",
        3: "Obras civiles", 4: _c4, 5: "Pruebas y puesta en marcha",
        6: "Desmovilización y limpieza",
    }

# --- Catalog: (type, stage) -> name, scope, subs ----------------------------
# A sub is (chapter number, sub-chapter title, [line]); a line is
# (description, unit, unit price USD, weight). Unit "glb" is a lump sum (quantity 1).
# "{d}" is replaced by the project pipe size in inches.
_EXC = ("Excavadora 155 HP para apertura de zanja", "h", 85.0, 4)
_RETRO = ("Retroexcavadora 75 HP 4x4 con operador", "h", 55.0, 3)
_VOLQ = ("Camión volqueta 12 m3 para transporte de material", "h", 48.0, 3)
_VIBRO = ("Vibrocompactador para compactación de relleno", "h", 60.0, 2)
_MOTO = ("Motoniveladora 140 HP mantenimiento de camino", "h", 90.0, 4)
_CUAD_VIAL = ("Cuadrilla vial para mantenimiento de camino", "día", 420.0, 3)
_BASE = ("Capa base para camino y planchada", "m3", 24.0, 4)
_CISTERNA = ("Camión cisterna para riego de camino", "h", 42.0, 1)
_TRANSP_M3 = ("Transporte de material de relleno", "m3-km", 0.9, 2)
_MOV_EQ = ("Mov. de equipos pesados a frente de trabajo", "viaje", 1500.0, 2)
_MOV_CAMP = ("Mov. de cuadrilla y campamento de obra", "día", 300.0, 1)
_HIDROGRUA = ("Camión hidrogrúa 5 Tn para maniobras", "h", 65.0, 3)
_AYUDANTE = ("Ayudante adicional de campo", "día", 38.0, 2)
_DESMOV = ("Desmovilización de equipos y campamento", "viaje", 1500.0, 1)
_LIMPIEZA = ("Cuadrilla de limpieza final del sitio", "día", 420.0, 1)
_TOPO = ("Cuadrilla topografía levantamiento y replanteo", "día", 380.0, 2)

CATALOG: dict[tuple[str, int], tuple[str, str, list]] = {}


def _add(ptype: str, stage: int, name: str, scope: str, subs: list) -> None:
    CATALOG[(ptype, stage)] = (name, scope, subs)


# ---- pipeline
_add("pipeline", 1, "Ingeniería y permisos",
     "Ingeniería de detalle, levantamiento topográfico del trazo, permisos ambientales y derecho de vía del ducto.",
     [(1, "Ingeniería y permisos", [
         ("Ing. de detalle y planos de trazo", "h", 48.0, 5),
         ("Estudio topográfico del trazo del ducto", "día", 380.0, 3),
         ("Gestión de permisos ambientales y derecho de vía", "h", 40.0, 3)])])
_add("pipeline", 2, "Procura de tubería y materiales",
     "Compra, transporte y recepción de tubería de acero, válvulas, bridas y accesorios para el ducto.",
     [(4, "Suministro de tubería y materiales", [
         ("Compra Tub. acero API 5L {d}\" con costura", "m", 85.0, 10),
         ("Suministro de válvulas de bloqueo y bridas", "u", 1800.0, 3),
         ("Transporte de tubería a patio de acopio", "ton-km", 0.35, 2),
         ("Camión hidrogrúa 5 Tn para descarga en patio", "h", 65.0, 1)])])
_add("pipeline", 3, "Movimiento de tierras y zanja",
     "Movilización de equipos, mantenimiento de camino de acceso, excavación, relleno y compactación de la zanja del ducto.",
     [(1, "Movilización de equipos", [_MOV_EQ, _MOV_CAMP]),
      (2, "Mantenimiento de camino y planchada", [_MOTO, _CUAD_VIAL, _BASE, _CISTERNA]),
      (3, "Excavación y relleno de zanja", [_EXC, _RETRO, _VOLQ, _VIBRO, _TRANSP_M3])])
_add("pipeline", 4, "Instalación de tubería",
     "Tendido, bajado y colocación de tubería {d}\" sobre cama de grava dentro de la zanja.",
     [(4, "Tendido e instalación de tubería", [
         ("Inst. de Tub. {d}\" sobre cama de grava", "m", 14.0, 8),
         ("Cama de grava para tubería", "m3", 28.0, 3),
         _HIDROGRUA, _AYUDANTE])])
_add("pipeline", 5, "Soldadura y ensayos no destructivos",
     "Soldadura de campo de juntas de tubería, inspección radiográfica y ensayos no destructivos de soldaduras.",
     [(4, "Soldadura y END", [
         ("Sold. de campo de juntas {d}\" SMAW", "junta", 210.0, 8),
         ("Inspección radiográfica END de soldaduras", "junta", 38.0, 3),
         ("Cuadrilla de soldadores y consumibles", "día", 650.0, 4),
         ("Ensayos END por ultrasonido de soldaduras", "junta", 25.0, 1)])])
_add("pipeline", 6, "Pruebas hidrostáticas y arranque",
     "Prueba hidrostática, limpieza con diablo, comisionamiento del ducto y desmovilización final.",
     [(5, "Prueba hidrostática y puesta en marcha", [
         ("Prueba hidrostática del ducto", "glb", 1.0, 5),
         ("Suministro y disposición de agua de prueba", "m3", 3.5, 2),
         ("Limpieza y calibración de ducto con diablo", "km", 900.0, 2),
         ("Comisionamiento y puesta en operación", "día", 1200.0, 2)]),
      (6, "Desmovilización y limpieza", [_DESMOV, _LIMPIEZA])])

# ---- flowline
_add("flowline", 1, "Ingeniería de línea de flujo",
     "Ingeniería básica y de detalle de la línea de flujo, estudio de ruta y permisos de acceso a macroperas.",
     [(1, "Ingeniería de línea de flujo", [
         ("Ing. básica y de detalle de línea de flujo", "h", 48.0, 5),
         ("Estudio de ruta y topografía de línea", "día", 380.0, 3),
         ("Permisos de acceso a macroperas", "h", 40.0, 2)])])
_add("flowline", 2, "Procura de materiales de línea",
     "Compra de tubería con recubrimiento, codos, tees y accesorios para la línea de flujo y su transporte a la localización.",
     [(4, "Suministro de materiales de línea", [
         ("Compra de Tub. de línea {d}\" con recubrimiento", "m", 70.0, 10),
         ("Suministro de codos, tees y accesorios", "u", 420.0, 3),
         ("Transporte de materiales a la localización", "ton-km", 0.35, 2),
         ("Camión hidrogrúa 5 Tn para descarga", "h", 65.0, 1)])])
_add("flowline", 3, "Excavación de zanja de línea",
     "Movilización de equipos, mantenimiento de camino y planchada y excavación de la zanja de la línea de flujo.",
     [(1, "Movilización de equipos", [_MOV_EQ, _MOV_CAMP]),
      (2, "Mantenimiento de camino y planchada", [_MOTO, _CUAD_VIAL, _BASE, _CISTERNA]),
      (3, "Excavación de zanja de línea", [
          ("Mov. de tierras excavación de zanja con excavadora 155 HP", "h", 85.0, 4),
          _RETRO, _VOLQ, _TRANSP_M3])])
_add("flowline", 4, "Tendido y tapado de línea de flujo",
     "Tendido de la línea de flujo {d}\" en zanja, relleno, tapado y señalización.",
     [(4, "Tendido y tapado de línea", [
         ("Inst. de Tub. {d}\" en zanja y tapado", "m", 12.0, 8),
         ("Material de relleno para tapado de línea", "m3", 12.0, 3),
         _HIDROGRUA,
         ("Señalización y cinta de advertencia de línea", "m", 1.2, 1)])])
_add("flowline", 5, "Soldadura y END de línea",
     "Soldadura de juntas de la línea de flujo, radiografía y ultrasonido de soldaduras.",
     [(4, "Soldadura y END de línea", [
         ("Sold. de juntas de línea de flujo {d}\"", "junta", 190.0, 8),
         ("Radiografía END de soldaduras", "junta", 36.0, 3),
         ("Cuadrilla de soldadores y consumibles", "día", 650.0, 4),
         ("Ensayos END por ultrasonido de juntas", "junta", 24.0, 1)])])
_add("flowline", 6, "Pruebas hidrostáticas de línea",
     "Prueba hidrostática de la línea de flujo, agua de prueba, limpieza y secado, y desmovilización final.",
     [(5, "Prueba hidrostática de línea", [
         ("Prueba hidrostática de línea de flujo", "glb", 1.0, 5),
         ("Suministro y disposición de agua de prueba", "m3", 3.5, 2),
         ("Limpieza y secado de línea", "km", 700.0, 2)]),
      (6, "Desmovilización y limpieza", [_DESMOV, _LIMPIEZA])])

# ---- compressor plant
_add("compressor_plant", 1, "Ingeniería de planta compresora",
     "Ingeniería de detalle de la planta compresora, estudio geotécnico del sitio y revisión HAZOP.",
     [(1, "Ingeniería de planta compresora", [
         ("Ing. de detalle de planta compresora", "h", 52.0, 6),
         ("Estudio geotécnico del sitio", "glb", 1.0, 2),
         ("Revisión HAZOP y de seguridad", "h", 60.0, 2)])])
_add("compressor_plant", 2, "Procura de compresores y equipos",
     "Compra de motocompresores, enfriadores y depuradores de succión, con flete marítimo y terrestre a sitio.",
     [(4, "Suministro de compresores y equipos", [
         ("Compra de motocompresor reciprocante", "glb", 1.0, 10),
         ("Suministro de enfriadores y depuradores de succión", "glb", 1.0, 4),
         ("Flete marítimo y terrestre de equipos", "ton-km", 0.4, 2),
         ("Camión hidrogrúa 5 Tn para descarga de equipos", "h", 65.0, 1)])])
_add("compressor_plant", 3, "Cimentaciones y obra civil",
     "Movilización, mantenimiento de camino y planchada, movimiento de tierras, cimentaciones de concreto y drenajes de la planta.",
     [(1, "Movilización de equipos", [_MOV_EQ, _MOV_CAMP]),
      (2, "Mantenimiento de camino y planchada", [_MOTO, _CUAD_VIAL, _BASE]),
      (3, "Cimentaciones y plataforma de planta", [
          ("Mov. de tierras y plataforma de planta", "h", 85.0, 4),
          ("Concreto para cimentación de compresores", "m3", 210.0, 6),
          ("Acero de refuerzo y cimbra", "ton-km", 0.6, 2),
          _VOLQ, _VIBRO])])
_add("compressor_plant", 4, "Montaje mecánico",
     "Instalación mecánica de compresores sobre base, montaje de tubería de proceso {d}\" y soportes, con grúa para izaje.",
     [(4, "Montaje mecánico de compresores", [
         ("Inst. mecánica de compresores en base", "glb", 1.0, 6),
         ("Montaje de Tub. de proceso {d}\" y soportes", "m", 95.0, 5),
         ("Grúa 50 Tn para maniobras de izaje", "h", 180.0, 3),
         ("Cuadrilla de montaje mecánico", "día", 700.0, 3)])])
_add("compressor_plant", 5, "Instrumentación y electricidad",
     "Instalación de instrumentos y transmisores, cableado de potencia y control, tablero de control y sistema de paro.",
     [(4, "Instrumentación y electricidad", [
         ("Inst. de instrumentos y transmisores", "u", 650.0, 4),
         ("Cableado de potencia y control", "m", 9.0, 4),
         ("Tablero de control y sistema de paro", "glb", 1.0, 4),
         ("Cuadrilla de electricistas e instrumentistas", "día", 560.0, 2)])])
_add("compressor_plant", 6, "Pruebas y arranque de planta",
     "Pruebas de funcionamiento de compresores, comisionamiento de la planta, arranque y desmovilización final.",
     [(5, "Pruebas y puesta en marcha", [
         ("Pruebas de funcionamiento de compresores", "día", 1500.0, 3),
         ("Comisionamiento de planta", "día", 1200.0, 3),
         ("Arranque y entrega a operación", "glb", 1.0, 2)]),
      (6, "Desmovilización y limpieza", [_DESMOV, _LIMPIEZA])])

# ---- separation battery
_add("separation_battery", 1, "Ingeniería de batería de separación",
     "Ingeniería de detalle de la batería de separación, levantamiento topográfico del predio y permisos de construcción.",
     [(1, "Ingeniería de batería de separación", [
         ("Ing. de detalle de batería de separación", "h", 50.0, 6),
         ("Levantamiento topográfico del predio", "día", 380.0, 2),
         ("Permisos y licencias de construcción", "h", 40.0, 2)])])
_add("separation_battery", 2, "Procura de separadores y tanques",
     "Compra de separadores trifásicos y tanques de almacenamiento, y transporte de recipientes a sitio.",
     [(4, "Suministro de separadores y tanques", [
         ("Compra de separador trifásico", "glb", 1.0, 8),
         ("Suministro de tanques de almacenamiento", "glb", 1.0, 6),
         ("Transporte de recipientes a sitio", "ton-km", 0.4, 2),
         ("Camión hidrogrúa 5 Tn para descarga de recipientes", "h", 65.0, 1)])])
_add("separation_battery", 3, "Obra civil y cimentaciones",
     "Movilización, mantenimiento de camino y planchada, nivelación de patio, cimentaciones de recipientes, drenajes y fosa de contención.",
     [(1, "Movilización de equipos", [_MOV_EQ, _MOV_CAMP]),
      (2, "Mantenimiento de camino y planchada", [_MOTO, _CUAD_VIAL, _BASE, _CISTERNA]),
      (3, "Cimentaciones y nivelación de patio", [
          ("Mov. de tierras y nivelación de patio", "h", 85.0, 4),
          ("Concreto para cimentaciones de recipientes", "m3", 205.0, 6),
          ("Drenajes y fosa de contención", "m3", 95.0, 3),
          _VOLQ])])
_add("separation_battery", 4, "Montaje de recipientes y tuberías",
     "Instalación de separadores y tanques sobre cimentación, prefabricado y montaje de tubería {d}\" y soldadura de tubería de proceso.",
     [(4, "Montaje de recipientes y tuberías", [
         ("Inst. de separadores y tanques en cimentación", "glb", 1.0, 5),
         ("Prefabricado y montaje de Tub. {d}\"", "m", 90.0, 5),
         ("Sold. de tubería de proceso en patio", "junta", 200.0, 3),
         ("Grúa 50 Tn para maniobras de izaje", "h", 180.0, 3)])])
_add("separation_battery", 5, "Instrumentación y control",
     "Instalación de medidores de flujo y nivel, cableado e interconexión de instrumentos, sistema de control y alarmas.",
     [(4, "Instrumentación y control", [
         ("Inst. de medidores de flujo y nivel", "u", 700.0, 4),
         ("Cableado e interconexión de instrumentos", "m", 8.0, 3),
         ("Sistema de control y alarmas", "glb", 1.0, 4),
         ("Cuadrilla de instrumentistas", "día", 540.0, 2)])])
_add("separation_battery", 6, "Pruebas y puesta en marcha",
     "Pruebas hidrostáticas de recipientes, comisionamiento de la batería, estabilización de producción y desmovilización final.",
     [(5, "Pruebas y puesta en marcha", [
         ("Pruebas hidrostáticas de recipientes", "glb", 1.0, 4),
         ("Comisionamiento de batería", "día", 1200.0, 3),
         ("Arranque y estabilización de producción", "día", 1100.0, 2)]),
      (6, "Desmovilización y limpieza", [_DESMOV, _LIMPIEZA])])

# project_id, name, type, target CPI, target SPI (project level, at STATUS_DATE, after Change_Orders)
SCENARIOS = [
    ("P01", "Gasoducto Troncal Sintético Alfa", "pipeline", 1.02, 0.98),          # alive
    ("P02", "Planta Compresora Sintética Beta", "compressor_plant", 0.90, 0.97),  # zombie
    ("P03", "Línea de Flujo Sintética Gamma", "flowline", 0.78, 1.00),            # flatline
    ("P04", "Batería de Separación Sintética Delta", "separation_battery", 0.93, 0.95),  # zombie
    ("P05", "Oleoducto Sintético Épsilon", "pipeline", 0.88, 0.90),               # zombie
    ("P06", "Planta Compresora Sintética Zeta", "compressor_plant", 0.80, 0.75),  # flatline
    ("P07", "Línea de Flujo Sintética Eta", "flowline", 0.97, 0.96),              # alive
    ("P08", "Batería de Separación Sintética Theta", "separation_battery", 0.92, 0.88),  # zombie
    ("P09", "Gasoducto Sintético Iota", "pipeline", 0.86, 0.97),                  # flatline (EAC > 1.15 BAC)
    ("P10", "Línea de Flujo Sintética Kappa", "flowline", 0.99, 1.02),            # alive
]
PIPE_SIZES = [4, 6, 8, 10, 12, 16, 20, 24]
INTENDED_STATE = {
    "P01": "alive", "P07": "alive", "P10": "alive",
    "P02": "zombie", "P04": "zombie", "P05": "zombie", "P08": "zombie",
    "P03": "flatline", "P06": "flatline", "P09": "flatline",
}

# project -> [(co_id, stage, fraction of the package budget, status, date, description)]
CHANGE_ORDERS = {
    "P02": [
        ("CO-001", 3, 0.08, "approved", date(2026, 6, 15),
         "Mayor volumen de obra civil por suelo no previsto"),
        ("CO-002", 6, -0.05, "approved", date(2026, 9, 20),
         "Reducción de alcance de pruebas por menor longitud"),
    ],
    "P03": [
        ("CO-001", 5, 0.06, "approved", date(2026, 7, 1),
         "Juntas de soldadura adicionales por cambio de trazo"),
    ],
    "P05": [
        ("CO-001", 3, 0.07, "approved", date(2026, 8, 10),
         "Ampliación de zanja por cruce de camino"),
        ("CO-002", 5, 0.10, "approved", date(2027, 1, 15),
         "Alcance adicional de END aprobado con vigencia en 2027"),
    ],
    "P08": [
        ("CO-001", 4, 0.09, "pending", date(2026, 11, 10),
         "Montaje adicional de recipiente en revisión"),
        ("CO-002", 3, 0.04, "pending", date(2026, 11, 25),
         "Refuerzo de cimentación pendiente de aprobación"),
    ],
    "P09": [
        ("CO-001", 4, 0.05, "approved", date(2026, 9, 1),
         "Tramo adicional de tubería por desvío de ruta"),
    ],
}

# Percent per stage: non-increasing (here strictly decreasing) along the stage order.
STAGE_CURVE = {1: 1.00, 2: 0.92, 3: 0.80, 4: 0.64, 5: 0.46, 6: 0.28}
STAGE_CAP = {s: 101.0 - s for s in STAGE_CURVE}   # 100, 99, ... 95
GAP = 1.0                                          # step between adjacent stages


def fail(msg: str) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def stage_percents(scale: float, fixed: dict[int, float]) -> dict[int, float]:
    """Decreasing percent per stage; photo-linked stages stay exactly as reported."""
    v = {s: round(min(scale * w, STAGE_CAP[s]), 1) for s, w in STAGE_CURVE.items()}
    v.update(fixed)
    for s in range(1, 7):                       # upstream of a fixed stage: raise as needed
        if s in fixed:
            for u in range(s - 1, 0, -1):
                if u not in fixed:
                    v[u] = max(v[u], round(v[u + 1] + GAP, 1))
    for s in range(1, 7):                       # downstream of a fixed stage: lower as needed
        if s in fixed:
            for d in range(s + 1, 7):
                if d not in fixed:
                    v[d] = min(v[d], round(v[d - 1] - GAP, 1))
    for s in range(2, 7):                       # keep the rest ordered
        if s not in fixed and v[s] > v[s - 1]:
            v[s] = round(max(v[s - 1] - GAP, 0.0), 1)
    return v


def check_precedence(pid: str, packages: list[dict], photo_links: dict) -> None:
    """Abort unless percent_complete obeys construction precedence and photo values."""
    by_stage = {p["stage"]: p for p in packages}
    for s in range(1, 6):
        a, b = by_stage[s], by_stage[s + 1]
        if not (0 <= b["percent_complete"] <= a["percent_complete"] <= 100):
            fail(f"{pid}: percent precedence violated: {STAGE_NAMES[s]} ({a['wbs_code']}="
                 f"{a['percent_complete']}) must be >= {STAGE_NAMES[s + 1]} "
                 f"({b['wbs_code']}={b['percent_complete']}). A photo-linked value makes the "
                 "ordering impossible; fix the scenario, not the photo number.")
    if by_stage[6]["percent_complete"] > by_stage[4]["percent_complete"]:
        fail(f"{pid}: package {by_stage[6]['wbs_code']} (Hydro_Test) exceeds "
             f"{by_stage[4]['wbs_code']} (Installation): rule Hydro_Test <= Installation.")
    for p in packages:
        key = (pid, p["wbs_code"])
        if key in photo_links and p["percent_complete"] != photo_links[key]:
            fail(f"{pid}: photo-linked {key[1]} changed from its reported_progress.")


def check_date_precedence(pid: str, packages: list[dict]) -> None:
    by_stage = {p["stage"]: p for p in packages}
    for s in range(1, 6):
        a, b = by_stage[s], by_stage[s + 1]
        if b["planned_start"] < a["planned_start"] or b["planned_finish"] < a["planned_finish"]:
            fail(f"{pid}: date precedence violated between {STAGE_NAMES[s]} ({a['wbs_code']}) "
                 f"and {STAGE_NAMES[s + 1]} ({b['wbs_code']}).")


def load_photo_metadata() -> list[dict]:
    """Read Photo_Metadata_File (read only). Stop with a clear message if unusable."""
    hint = (
        "Add the Demo_Photo to data/photos/ and list it in data/photos/metadata.json "
        "with project_id, wbs_code, visible_progress and reported_progress."
    )
    if not METADATA_PATH.exists():
        fail(f"Photo metadata file is missing: data/photos/metadata.json. {hint}")
    try:
        entries = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        fail(f"data/photos/metadata.json is not valid JSON ({exc}). {hint}")
    if not isinstance(entries, list):
        fail(f"data/photos/metadata.json must be a list of entries. {hint}")
    linked = [
        e for e in entries
        if isinstance(e, dict) and e.get("project_id") and e.get("wbs_code")
    ]
    if not linked:
        fail(f"data/photos/metadata.json has no entry with project_id and wbs_code. {hint}")
    valid_ids = {s[0] for s in SCENARIOS}
    for e in linked:
        rp = e.get("reported_progress")
        if e["project_id"] not in valid_ids:
            fail(f"Photo entry {e.get('file')}: unknown project_id {e['project_id']} (use P01-P10).")
        if not isinstance(rp, (int, float)) or isinstance(rp, bool) or not 0 <= rp <= 100:
            fail(f"Photo entry {e.get('file')}: reported_progress must be a number from 0 to 100.")
    return linked


# --- BOQ ----------------------------------------------------------------------

def _line_amounts(target: float, unit: str, price: float, rng: random.Random):
    """Return (quantity, unit_price, total) for a line close to the target amount."""
    if unit == "glb":
        price = round(target, 2)
        return 1.0, price, price
    price = round(price * rng.uniform(0.95, 1.05), 2)
    qty = float(max(1, round(target / price)))
    return qty, price, round(qty * price, 2)


def build_boq(pid: str, ptype: str, packages: list[dict], size: int,
              rng: random.Random) -> tuple[list[CbsRow], list[dict]]:
    """Build the BOQ hierarchy. Sets each package budget to the sum of its line totals.

    Returns (rows, truth) where truth lists the Cost_Item -> wbs_code ground truth.
    """
    # Collect lines per (chapter, sub title) in stage order.
    sub_lines: dict[int, list[tuple[str, list[dict]]]] = {}
    for p in sorted(packages, key=lambda k: k["stage"]):
        subs = CATALOG[(ptype, p["stage"])][2]
        wsum = sum(ln[3] for _, _, sub_lines_ in subs for ln in sub_lines_)
        for chapter, title, lines in subs:
            built = []
            for desc, unit, price, weight in lines:
                target = p["target_budget"] * weight / wsum
                qty, unit_price, total = _line_amounts(target, unit, price, rng)
                built.append({"description": desc.format(d=size), "unit": unit, "quantity": qty,
                              "unit_price": unit_price, "total": total, "wbs_code": p["wbs_code"]})
            sub_lines.setdefault(chapter, []).append((title, built))

    rows: list[CbsRow] = []
    truth: list[dict] = []
    pkg_cents = {p["wbs_code"]: 0 for p in packages}
    for chapter in sorted(sub_lines):
        sub_rows: list[CbsRow] = []
        chapter_cents = 0
        for m, (title, lines) in enumerate(sub_lines[chapter], start=1):
            sub_code = f"{chapter}.{m}"
            item_rows = []
            sub_cents = 0
            for k, ln in enumerate(lines, start=1):
                cents = round(ln["total"] * 100)
                sub_cents += cents
                pkg_cents[ln["wbs_code"]] += cents
                code = f"{sub_code}.{k}"
                item_rows.append(CbsRow(
                    project_id=pid, code=code, parent_code=sub_code, row_type="item",
                    description=ln["description"], unit=ln["unit"], quantity=ln["quantity"],
                    unit_price=ln["unit_price"], total=cents / 100))
                truth.append({"project_id": pid, "code": code,
                              "description": ln["description"], "wbs_code": ln["wbs_code"]})
            chapter_cents += sub_cents
            sub_rows.append(CbsRow(
                project_id=pid, code=sub_code, parent_code=f"{chapter}.", row_type="chapter",
                description=title, unit=None, quantity=None, unit_price=None,
                total=sub_cents / 100))
            sub_rows.extend(item_rows)
        rows.append(CbsRow(
            project_id=pid, code=f"{chapter}.", parent_code=None, row_type="chapter",
            description=CHAPTER_NAMES[ptype][chapter], unit=None, quantity=None,
            unit_price=None, total=chapter_cents / 100))
        rows.extend(sub_rows)
    for p in packages:
        p["budget"] = pkg_cents[p["wbs_code"]] / 100
    return rows, truth


# --- EVM at the Status_Date -----------------------------------------------------

def status_metrics(packages: list[dict], change_orders: list[dict]) -> dict:
    """BAC_current, PV (calendarized with config.PV_DISTRIBUTION), EV at STATUS_DATE; CPI/SPI need AC."""
    cos = [ChangeOrderInput(c["amount_usd"], c["date"], c["status"], c["wbs_code"])
           for c in change_orders]
    approved = [c for c in change_orders if c["status"] == "approved" and c["date"] <= STATUS_DATE]
    bac_original = sum(p["budget"] for p in packages)
    cur = {p["wbs_code"]: p["budget"] for p in packages}
    for c in approved:
        cur[c["wbs_code"]] += c["amount_usd"]
    pv = project_pv(
        STATUS_DATE,
        {p["wbs_code"]: p["budget"] for p in packages},
        {p["wbs_code"]: (p["planned_start"], p["planned_finish"]) for p in packages},
        0.0,
        (min(p["planned_start"] for p in packages), max(p["planned_finish"] for p in packages)),
        cos,
    ).total
    ev = sum(cur[p["wbs_code"]] * p["percent_complete"] / 100 for p in packages)
    return {"bac_original": bac_original, "bac": sum(cur.values()), "pv": pv, "ev": ev,
            "approved_total": sum(c["amount_usd"] for c in approved),
            "pending_total": sum(c["amount_usd"] for c in change_orders if c["status"] == "pending")}


def _shift(packages: list[dict], days: int) -> None:
    for p in packages:
        p["planned_start"] += timedelta(days=days)
        p["planned_finish"] += timedelta(days=days)


def build_project(index: int, spec: tuple, photo_links: dict[tuple[str, str], float],
                  rng: random.Random) -> dict:
    pid, name, ptype, cpi_t, spi_t = spec
    size = rng.choice(PIPE_SIZES)
    proj_start = date(2026, 2, 1) + timedelta(days=15 * index)

    # Packages by stage, with planned dates following the stage precedence.
    packages: list[dict] = []
    prev_start = prev_finish = None
    for stage in range(1, 7):
        start = proj_start if prev_start is None else prev_start + timedelta(days=rng.randint(15, 30))
        finish = start + timedelta(days=rng.randint(250, 300))
        if prev_finish is not None and finish < prev_finish:
            finish = prev_finish
        prev_start, prev_finish = start, finish
        cname, scope, _ = CATALOG[(ptype, stage)]
        code = CODE_OF[ptype][stage]
        packages.append({
            "project_id": pid, "wbs_code": code, "wbs_name": cname,
            "scope_description": scope.format(d=size), "stage": stage,
            "target_budget": float(rng.randrange(300, 1800, 10) * 1000),
            "planned_start": start, "planned_finish": finish,
            "fixed": (pid, code) in photo_links,
        })
    check_date_precedence(pid, packages)

    cbs_rows, truth = build_boq(pid, ptype, packages, size, rng)

    by_stage = {p["stage"]: p for p in packages}
    change_orders = []
    for co_id, stage, frac, status, when, desc in CHANGE_ORDERS.get(pid, []):
        pkg = by_stage[stage]
        change_orders.append({
            "project_id": pid, "wbs_code": pkg["wbs_code"], "co_id": co_id,
            "description": desc, "amount_usd": float(round(pkg["budget"] * frac, -2)),
            "status": status, "date": when})

    fixed_pct = {p["stage"]: photo_links[(pid, p["wbs_code"])] for p in packages if p["fixed"]}

    def pcts_for(scale: float) -> dict[int, float]:
        return stage_percents(scale, fixed_pct)

    def apply(scale: float) -> dict:
        pc = pcts_for(scale)
        for p in packages:
            p["percent_complete"] = pc[p["stage"]]
        return status_metrics(packages, change_orders)

    # Shift the planned dates (only) until the target SPI is reachable around the
    # photo-pinned stage. Later start lowers PV; earlier start raises it.
    shift_total = 0
    while shift_total < 240 and apply(400.0)["ev"] < spi_t * apply(400.0)["pv"]:
        _shift(packages, 10)
        shift_total += 10
    while shift_total > -240 and apply(0.0)["ev"] > spi_t * apply(0.0)["pv"]:
        _shift(packages, -10)
        shift_total -= 10
    lo, hi = 0.0, 400.0
    for _ in range(60):
        mid = (lo + hi) / 2
        m = apply(mid)
        if m["ev"] < spi_t * m["pv"]:
            lo = mid
        else:
            hi = mid
    metrics = apply(hi)
    check_precedence(pid, packages, photo_links)
    check_date_precedence(pid, packages)

    # AC: by package, proportional to EV with seeded noise; exact in cents.
    cur = {p["wbs_code"]: p["budget"] for p in packages}
    for c in change_orders:
        if c["status"] == "approved" and c["date"] <= STATUS_DATE:
            cur[c["wbs_code"]] += c["amount_usd"]
    ev_by = {p["wbs_code"]: cur[p["wbs_code"]] * p["percent_complete"] / 100 for p in packages}
    ac_total_cents = round(metrics["ev"] / cpi_t * 100)
    weights = [ev_by[p["wbs_code"]] * rng.uniform(0.85, 1.15) for p in packages]
    wsum = sum(weights)
    allocated = 0
    for i, p in enumerate(packages):
        cents = (ac_total_cents - allocated if i == len(packages) - 1
                 else round(ac_total_cents * weights[i] / wsum))
        allocated += cents
        p["ac_cents"] = cents

    ac = ac_total_cents / 100
    cpi = metrics["ev"] / ac if ac else None
    spi = metrics["ev"] / metrics["pv"] if metrics["pv"] else None
    eac = metrics["bac"] / cpi if cpi else None
    state = classify_state(cpi, spi, eac, metrics["bac"])
    if state != INTENDED_STATE[pid]:
        fail(f"{pid}: resulting state {state} (CPI={cpi:.3f}, SPI={spi:.3f}) differs from "
             f"intended {INTENDED_STATE[pid]}.")

    snapshots = build_snapshots(pid, packages, rng, spi)
    return {"id": pid, "name": name, "type": ptype, "packages": packages,
            "cbs_rows": cbs_rows, "truth": truth, "change_orders": change_orders,
            "snapshots": snapshots, "state": state, "cpi": cpi, "spi": spi,
            "bac_original": metrics["bac_original"], "bac": metrics["bac"],
            "ac_cents": ac_total_cents}


def execution_warp(pid: str, spi: Optional[float]) -> list[tuple[float, float]]:
    """Project-level execution profile as control points (u, g): u is the share of the project time elapsed
    (0 = first planned start, 1 = Status_Date) and g the share of the PLANNED timeline that the field has actually
    reached. g = u would be a project that follows its baseline to the day; real ones do not:
    - early lag: mobilization and permits advance at a fraction of the planned pace,
    - plateaus: a weather stop and a procurement wait (flat or almost flat stretches),
    - ending: a catch-up (g ends at 1, the field pulls back to the baseline) when the project is on plan at the
      Status_Date, or a further slip (g ends below 1) when it is behind.
    Every number comes from a generator seeded per project, so the result is the same on every run. g is
    non-decreasing, so no history can go down. `spi` only picks the ending."""
    r = random.Random(f"{SEED}-{pid}-execution-profile")
    slip = 0.0 if spi is None or spi >= 0.97 else min(0.10, (1.0 - spi) * 0.45 + r.uniform(0.0, 0.02))
    mob_du, mob_rate = r.uniform(0.07, 0.13), r.uniform(0.15, 0.40)
    run1 = r.uniform(0.10, 0.18)
    weather_du = r.uniform(0.04, 0.08)
    run2 = r.uniform(0.07, 0.15)
    proc_du, proc_rate = r.uniform(0.05, 0.09), r.uniform(0.0, 0.2)
    run3 = r.uniform(0.04, 0.10)
    segments = [(mob_du, mob_rate), (run1, r.uniform(0.95, 1.1)), (weather_du, 0.0),
                (run2, r.uniform(0.95, 1.1)), (proc_du, proc_rate), (run3, r.uniform(0.9, 1.05))]
    points, u, g = [(0.0, 0.0)], 0.0, 0.0
    for du, rate in segments:
        u, g = u + du, g + du * rate
        points.append((u, g))
    g_end = 1.0 - slip
    if u >= 1.0 or g >= g_end:                          # profile too long or too far ahead: shrink to fit
        factor = min((1.0 - 0.1) / u, (g_end - 0.02) / g)
        points = [(pu * factor, pg * factor) for pu, pg in points]
        u, g = points[-1]
    points.append((1.0, g_end))                         # final stretch: catch-up (rate > 1) or slip (rate < 1)
    return points
def warp_at(points: list[tuple[float, float]], u: float) -> float:
    """Piecewise-linear g(u) through the control points of `execution_warp`."""
    u = min(1.0, max(0.0, u))
    for (u0, g0), (u1, g1) in zip(points, points[1:]):
        if u <= u1:
            return g0 if u1 == u0 else g0 + (g1 - g0) * (u - u0) / (u1 - u0)
    return points[-1][1]
def build_snapshots(pid: str, packages: list[dict], rng: random.Random,
                    spi: Optional[float] = None) -> list[dict]:
    """Weekly snapshots per package, from the week the package starts to the Status_Date.
    The history is the package's planned S-curve (the same `fraction_at` that calendarizes PV) read through the
    project's execution profile (`execution_warp`: early lag, plateaus, then catch-up or further slip), with a
    per-package start delay and a small seeded week-to-week wobble. The last row of each package is its reported
    percent and cost at the Status_Date, exactly. Percent and cost never decrease.
    The old draws of the shared `rng` are still consumed so every other generated file keeps its values.
    """
    out = []
    points = execution_warp(pid, spi)
    project_start = min(p["planned_start"] for p in packages)
    span_days = max(1, (STATUS_DATE - project_start).days)
    for p in packages:
        n_old = rng.randint(12, 20)                    # kept only so the shared stream stays aligned
        rng.uniform(0.8, 1.6)
        rng.uniform(0.8, 1.6)
        local = random.Random(f"{SEED}-{pid}-{p['wbs_code']}-history")
        final, cents_final = float(p["percent_complete"]), int(p["ac_cents"])
        start, finish = p["planned_start"], p["planned_finish"]
        plan_status = fraction_at(STATUS_DATE, start, finish)
        weeks_back = (STATUS_DATE - start).days // 7
        if plan_status > 0.02:
            first = STATUS_DATE - timedelta(days=7 * weeks_back)
            delay_days = local.uniform(0.0, 12.0)         # this package mobilizes a few days later than the project
            def shifted(d: date, start=start, finish=finish, delay_days=delay_days) -> float:
                u = (d - project_start).days / span_days
                days = warp_at(points, u) * span_days - delay_days * (1.0 - u)
                return fraction_at(project_start + timedelta(days=days), start, finish)
            at_status = shifted(STATUS_DATE)
            shape = ((lambda d: min(1.0, shifted(d) / at_status)) if at_status > 0.02
                     else (lambda d: fraction_at(d, start, finish) / plan_status))
        else:                                           # work reported although the plan has barely started
            weeks_back = max(n_old // 3, 2)
            first = STATUS_DATE - timedelta(days=7 * weeks_back)
            shape = lambda d: ((d - first).days + 7) / ((STATUS_DATE - first).days + 7)
        cost_exp = local.uniform(0.92, 1.08)            # cost lags or leads progress a little
        wobble, prev_pct, prev_cents = 0.0, 0.0, 0
        for k in range(weeks_back + 1):
            d = first + timedelta(days=7 * k)
            last = d == STATUS_DATE
            wobble = max(-0.06, min(0.06, wobble * 0.6 + local.uniform(-0.03, 0.03)))
            frac = min(1.0, shape(d) * (1.0 + (0.0 if last else wobble)))
            pct = final if last else round(min(final, max(prev_pct, final * frac)), 1)
            ratio = 1.0 if final <= 0 else pct / final
            cents = cents_final if last else max(prev_cents, round(cents_final * ratio ** cost_exp))
            prev_pct, prev_cents = pct, cents
            out.append({"project_id": pid, "wbs_code": p["wbs_code"], "snapshot_date": d,
                        "actual_percent": pct, "actual_cost_usd": cents / 100})
    return out
# --- Writers --------------------------------------------------------------------

def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def generate(seed: int) -> list[dict]:
    photos = load_photo_metadata()
    photo_links = {(e["project_id"], str(e["wbs_code"])): float(e["reported_progress"]) for e in photos}
    rng = random.Random(seed)
    projects = [build_project(i, s, photo_links, rng) for i, s in enumerate(SCENARIOS)]

    existing = {(p["id"], pk["wbs_code"]) for p in projects for pk in p["packages"]}
    for key in photo_links:
        if key not in existing:
            fail(f"Photo metadata links {key[0]} / {key[1]}, which is not a generated Work_Package. "
                 "Fix wbs_code in data/photos/metadata.json.")

    counts = {"alive": 0, "zombie": 0, "flatline": 0}
    for p in projects:
        counts[p["state"]] += 1
    if counts["flatline"] < 2 or counts["zombie"] < 3 or counts["alive"] < 1:
        fail(f"Portfolio states {counts} do not meet the required minimum (2 flatline, 3 zombie, 1 alive).")
    if next(p for p in projects if p["id"] == "P03")["state"] != "flatline":
        fail("P03 must be Flatline.")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(OUT_DIR / "projects.csv", ["project_id", "name", "type"],
              [[p["id"], p["name"], p["type"]] for p in projects])

    wbs_records = [
        WorkPackageRecord(
            project_id=p["id"], wbs_code=k["wbs_code"], wbs_name=k["wbs_name"],
            budget=float(k["budget"]), planned_start=k["planned_start"],
            planned_finish=k["planned_finish"], percent_complete=float(k["percent_complete"]),
            scope_description=k["scope_description"])
        for p in projects for k in sorted(p["packages"], key=lambda k: k["wbs_code"])]
    (OUT_DIR / "wbs.csv").write_text(print_wbs(wbs_records), encoding="utf-8", newline="")
    (OUT_DIR / "cbs.csv").write_text(
        print_cbs([r for p in projects for r in p["cbs_rows"]]), encoding="utf-8", newline="")

    write_csv(OUT_DIR / "change_orders.csv",
              ["project_id", "wbs_code", "co_id", "description", "amount_usd", "status", "date"],
              [[c["project_id"], c["wbs_code"], c["co_id"], c["description"],
                f"{c['amount_usd']:.2f}", c["status"], c["date"].isoformat()]
               for p in projects for c in p["change_orders"]])
    write_csv(OUT_DIR / "snapshots.csv",
              ["project_id", "wbs_code", "snapshot_date", "actual_percent", "actual_cost_usd"],
              [[s["project_id"], s["wbs_code"], s["snapshot_date"].isoformat(),
                repr(float(s["actual_percent"])), f"{s['actual_cost_usd']:.2f}"]
               for p in projects for s in p["snapshots"]])
    write_csv(OUT_DIR / "ground_truth.csv", ["project_id", "code", "description", "wbs_code"],
              [[t["project_id"], t["code"], t["description"], t["wbs_code"]]
               for p in projects for t in p["truth"]])
    write_csv(OUT_DIR / "stages.csv", ["project_id", "wbs_code", "stage", "stage_order"],
              [[p["id"], k["wbs_code"], STAGE_NAMES[k["stage"]], k["stage"]]
               for p in projects for k in sorted(p["packages"], key=lambda k: k["stage"])])
    (OUT_DIR / "dataset.json").write_text(json.dumps({
        "status_date": STATUS_DATE.isoformat(),
        "currency": CURRENCY,
        "seed": seed,
        "label": DEMO_LABEL,
        "projects": [{"project_id": p["id"], "name": p["name"], "type": p["type"]} for p in projects],
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # The written files must pass the project's own validators.
    ids = {p["id"] for p in projects}
    parse_wbs_file(OUT_DIR / "wbs.csv")
    parse_cbs_file(OUT_DIR / "cbs.csv", ids)
    for p in projects:
        item_sum = round(sum(r.total for r in p["cbs_rows"] if r.row_type == "item"), 2)
        if abs(item_sum - p["bac_original"]) > 0.01:
            fail(f"{p['id']}: sum of Cost_Item totals {item_sum} differs from BAC_original {p['bac_original']}.")
        last = {}
        for s in p["snapshots"]:
            last[s["wbs_code"]] = s["actual_cost_usd"]
        if round(sum(last.values()) * 100) != p["ac_cents"]:
            fail(f"{p['id']}: sum of last snapshot costs differs from the project AC.")
    return projects


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--caches", action="store_true",
                    help="also run scripts/generate_caches.py (Embedding_Cache and matches)")
    args = ap.parse_args()

    projects = generate(args.seed)
    print(f"{DEMO_LABEL}: wrote {len(projects)} projects to {OUT_DIR.relative_to(ROOT)} (USD, "
          f"Status_Date {STATUS_DATE.isoformat()}, seed {args.seed})")
    for p in projects:
        print(f"  {p['id']} {p['type']:<19} {p['state']:<9} CPI={p['cpi']:.3f} SPI={p['spi']:.3f} "
              f"BAC_orig={p['bac_original']:,.2f} BAC_cur={p['bac']:,.2f}")
        for k in sorted(p["packages"], key=lambda k: k["stage"]):
            print(f"      {STAGE_NAMES[k['stage']]:<12} {k['wbs_code']}  {k['percent_complete']:>5}%"
                  f"{'  (photo)' if k['fixed'] else ''}")

    if args.caches:
        script = ROOT / "scripts" / "generate_caches.py"
        if not script.exists():
            fail("scripts/generate_caches.py does not exist.")
        subprocess.run([sys.executable, str(script)], check=True, cwd=ROOT)


if __name__ == "__main__":
    main()
