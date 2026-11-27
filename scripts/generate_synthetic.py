"""Dataset_Generator: writes the synthetic demo portfolio to data/synthetic/.

Run:  python scripts/generate_synthetic.py [--seed 42] [--caches]

Outputs (all synthetic, all amounts in USD, Status_Date 2026-11-30):
  projects.csv      project_id, name, type
  wbs.csv           project_id, wbs_code, wbs_name, budget, planned_start,
                    planned_finish, percent_complete
  cbs.csv           project_id, description, amount
  ground_truth.csv  project_id, cbs_row (1-based row within the project's CBS rows),
                    description, wbs_code   (intended Work_Package of each Cost_Item)
  dataset.json      status_date, currency, seed, label, project list

Photo-linked Work_Packages take their percent_complete from
data/photos/metadata.json (`reported_progress`), unchanged. This script only
reads that file and never writes to data/photos/.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import config  # noqa: E402

SEED = 42
CURRENCY = "USD"
DEMO_LABEL = "Synthetic demo scenario"
STATUS_DATE = config.DEFAULT_STATUS_DATE
METADATA_PATH = ROOT / config.PHOTOS_DIR / "metadata.json"
OUT_DIR = ROOT / config.SYNTHETIC_DIR

# --- Work_Package templates per project type -------------------------------
# code -> (name, [Spanish Cost_Item description templates]); "{d}" = pipe size.
TEMPLATES: dict[str, dict[str, tuple[str, list[str]]]] = {
    "pipeline": {
        "1.1": ("Ingeniería y permisos", [
            "Ing. de detalle y planos de trazo",
            "Gestión de permisos ambientales y derecho de vía",
            "Estudio topográfico del trazo",
        ]),
        "1.2": ("Procura de tubería y materiales", [
            "Compra Tub. acero API 5L {d}\" con costura",
            "Suministro de válvulas de bloqueo y bridas",
            "Flete de tubería y materiales a patio de acopio",
        ]),
        "2.1": ("Movimiento de tierras y zanja", [
            "Mov. de tierras apertura de zanja",
            "Mov. de tierra relleno y compactación de zanja",
            "Renta de retroexcavadora para zanja",
        ]),
        "2.2": ("Instalación de tubería", [
            "Inst. de Tub. {d}\" sobre cama de grava",
            "Tendido y bajado de tubería en zanja",
            "Cama de grava y colocación de tubería",
        ]),
        "3.1": ("Soldadura y ensayos no destructivos", [
            "Sold. de campo de juntas {d}\" SMAW",
            "Inspección radiográfica de soldaduras",
            "Soldadores, consumibles y electrodos",
        ]),
        "3.2": ("Pruebas hidrostáticas y arranque", [
            "Prueba hidrostática del ducto",
            "Limpieza y calibración con diablo",
            "Comisionamiento y puesta en operación",
        ]),
    },
    "flowline": {
        "1.1": ("Ingeniería de línea de flujo", [
            "Ing. básica y de detalle de línea de flujo",
            "Estudio de ruta y topografía",
            "Permisos de acceso a macroperas",
        ]),
        "1.2": ("Procura de materiales de línea", [
            "Compra de Tub. de línea {d}\" con recubrimiento",
            "Suministro de codos, tees y accesorios",
            "Transporte de materiales a la localización",
        ]),
        "2.1": ("Soldadura y END de línea", [
            "Sold. de juntas de línea de flujo {d}\"",
            "Radiografía y ultrasonido de soldaduras",
            "Cuadrilla de soldadores y consumibles",
        ]),
        "2.2": ("Pruebas hidrostáticas de línea", [
            "Prueba hidrostática de línea de flujo",
            "Suministro y disposición de agua de prueba",
            "Limpieza y secado de línea",
        ]),
        "3.1": ("Excavación de zanja de línea", [
            "Mov. de tierras excavación de zanja de línea",
            "Renta de retroexcavadora y operador",
            "Entibado y control de agua en zanja",
        ]),
        "3.2": ("Tendido y tapado de línea de flujo", [
            "Inst. de Tub. {d}\" en zanja y tapado",
            "Tendido de línea de flujo y relleno",
            "Señalización y cinta de advertencia de línea",
        ]),
    },
    "compressor_plant": {
        "1.1": ("Ingeniería de planta compresora", [
            "Ing. de detalle de planta compresora",
            "Estudio geotécnico del sitio",
            "Revisión HAZOP y de seguridad",
        ]),
        "1.2": ("Procura de compresores y equipos", [
            "Compra de motocompresor reciprocante",
            "Suministro de enfriadores y depuradores de succión",
            "Flete marítimo y terrestre de equipos",
        ]),
        "2.1": ("Cimentaciones y obra civil", [
            "Mov. de tierras y plataforma de planta",
            "Cimentación de concreto para compresores",
            "Acero de refuerzo y cimbra",
        ]),
        "2.2": ("Montaje mecánico", [
            "Inst. mecánica de compresores en base",
            "Montaje de Tub. de proceso {d}\" y soportes",
            "Grúa y maniobras de izaje",
        ]),
        "3.1": ("Instrumentación y electricidad", [
            "Inst. de instrumentos y transmisores",
            "Cableado de potencia y control",
            "Tablero de control y sistema de paro",
        ]),
        "3.2": ("Pruebas y arranque de planta", [
            "Pruebas de funcionamiento de compresores",
            "Comisionamiento de planta",
            "Arranque y entrega a operación",
        ]),
    },
    "separation_battery": {
        "1.1": ("Ingeniería de batería de separación", [
            "Ing. de detalle de batería de separación",
            "Levantamiento topográfico del predio",
            "Permisos y licencias de construcción",
        ]),
        "1.2": ("Procura de separadores y tanques", [
            "Compra de separador trifásico",
            "Suministro de tanques de almacenamiento",
            "Transporte de recipientes a sitio",
        ]),
        "2.1": ("Obra civil y cimentaciones", [
            "Mov. de tierras y nivelación de patio",
            "Cimentaciones de concreto para recipientes",
            "Drenajes y fosa de contención",
        ]),
        "2.2": ("Montaje de recipientes y tuberías", [
            "Inst. de separadores y tanques en cimentación",
            "Prefabricado y montaje de Tub. {d}\"",
            "Sold. de tubería de proceso en patio",
        ]),
        "3.1": ("Instrumentación y control", [
            "Inst. de medidores de flujo y nivel",
            "Cableado e interconexión de instrumentos",
            "Sistema de control y alarmas",
        ]),
        "3.2": ("Pruebas y puesta en marcha", [
            "Pruebas hidrostáticas de recipientes",
            "Comisionamiento de batería",
            "Arranque y estabilización de producción",
        ]),
    },
}

# project_id, name, type, target CPI, target SPI (project level, at STATUS_DATE)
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


def fail(msg: str) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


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


def pv_fraction(start: date, finish: date, status: date) -> float:
    total = (finish - start).days
    if total <= 0:
        return 1.0 if status >= finish else 0.0
    return min(1.0, max(0.0, (status - start).days / total))


def classify(cpi: float, spi: float, eac: float, bac: float) -> str:
    low = min(cpi, spi)
    if low < config.ZOMBIE_THRESHOLD or eac > config.EAC_OVERRUN_RATIO * bac:
        return "flatline"
    if low < config.ALIVE_THRESHOLD:
        return "zombie"
    return "alive"


def build_project(index: int, spec: tuple, photo_links: dict[tuple[str, str], float],
                  rng: random.Random) -> dict:
    pid, name, ptype, cpi_t, spi_t = spec
    templates = TEMPLATES[ptype]
    proj_start = date(2026, 2, 1) + timedelta(days=15 * index)

    packages = []
    for k, (code, (wname, _)) in enumerate(templates.items()):
        start = proj_start + timedelta(days=20 * k)
        finish = start + timedelta(days=rng.randint(250, 300))
        budget = float(rng.randrange(300, 1800, 10) * 1000)
        packages.append({
            "project_id": pid, "wbs_code": code, "wbs_name": wname, "budget": budget,
            "planned_start": start, "planned_finish": finish,
            "pv_frac": pv_fraction(start, finish, STATUS_DATE),
            "fixed": (pid, code) in photo_links,
        })

    bac = sum(p["budget"] for p in packages)
    pv = sum(p["budget"] * p["pv_frac"] for p in packages)
    ev_photo = sum(p["budget"] * photo_links[(pid, p["wbs_code"])] / 100
                   for p in packages if p["fixed"])
    free_budget = sum(p["budget"] for p in packages if not p["fixed"])
    free_pct = round((spi_t * pv - ev_photo) / free_budget * 100, 1)
    if not 0 < free_pct <= 100:
        fail(f"{pid}: cannot reach target SPI {spi_t} with the photo-linked percent_complete "
             f"(needs {free_pct}% on free packages). Adjust the scenario.")
    for p in packages:
        p["percent_complete"] = (photo_links[(pid, p["wbs_code"])] if p["fixed"] else free_pct)

    ev = sum(p["budget"] * p["percent_complete"] / 100 for p in packages)
    ac_total = ev / cpi_t

    # Allocate AC to packages by EV share with seeded noise, then split into cost items.
    weights = [p["budget"] * p["percent_complete"] / 100 * rng.uniform(0.85, 1.15) for p in packages]
    wsum = sum(weights)
    cost_rows = []
    allocated = 0.0
    for i, p in enumerate(packages):
        pkg_ac = (round(ac_total - allocated, 2) if i == len(packages) - 1
                  else round(ac_total * weights[i] / wsum, 2))
        allocated += pkg_ac
        descs = templates[p["wbs_code"]][1]
        shares = [rng.uniform(0.5, 1.5) for _ in descs]
        ssum = sum(shares)
        rest = pkg_ac
        for j, tpl in enumerate(descs):
            amount = round(rest, 2) if j == len(descs) - 1 else round(pkg_ac * shares[j] / ssum, 2)
            rest -= amount
            cost_rows.append({
                "project_id": pid,
                "description": tpl.format(d=rng.choice(PIPE_SIZES)),
                "amount": max(amount, 0.0),
                "wbs_code": p["wbs_code"],
            })
    rng.shuffle(cost_rows)

    ac = sum(r["amount"] for r in cost_rows)
    cpi, spi = ev / ac, ev / pv
    state = classify(cpi, spi, bac / cpi, bac)
    return {"id": pid, "name": name, "type": ptype, "packages": packages,
            "cost_rows": cost_rows, "state": state, "cpi": cpi, "spi": spi, "bac": bac}


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def generate(seed: int) -> list[dict]:
    photos = load_photo_metadata()
    photo_links = {(e["project_id"], str(e["wbs_code"])): float(e["reported_progress"]) for e in photos}
    rng = random.Random(seed)
    projects = [build_project(i, s, photo_links, rng) for i, s in enumerate(SCENARIOS)]

    # Every photo-linked package must exist in the generated WBS.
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

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(OUT_DIR / "projects.csv", ["project_id", "name", "type"],
              [[p["id"], p["name"], p["type"]] for p in projects])
    write_csv(OUT_DIR / "wbs.csv",
              ["project_id", "wbs_code", "wbs_name", "budget", "planned_start",
               "planned_finish", "percent_complete"],
              [[k["project_id"], k["wbs_code"], k["wbs_name"], f"{k['budget']:.2f}",
                k["planned_start"].isoformat(), k["planned_finish"].isoformat(),
                k["percent_complete"]] for p in projects for k in p["packages"]])
    write_csv(OUT_DIR / "cbs.csv", ["project_id", "description", "amount"],
              [[r["project_id"], r["description"], f"{r['amount']:.2f}"]
               for p in projects for r in p["cost_rows"]])
    truth = []
    for p in projects:
        for n, r in enumerate(p["cost_rows"], start=1):
            truth.append([p["id"], n, r["description"], r["wbs_code"]])
    write_csv(OUT_DIR / "ground_truth.csv",
              ["project_id", "cbs_row", "description", "wbs_code"], truth)

    (OUT_DIR / "dataset.json").write_text(json.dumps({
        "status_date": STATUS_DATE.isoformat(),
        "currency": CURRENCY,
        "seed": seed,
        "label": DEMO_LABEL,
        "projects": [{"project_id": p["id"], "name": p["name"], "type": p["type"]} for p in projects],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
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
        print(f"  {p['id']} {p['type']:<19} {p['state']:<9} CPI={p['cpi']:.3f} SPI={p['spi']:.3f}")

    if args.caches:
        script = ROOT / "scripts" / "generate_caches.py"
        if not script.exists():
            fail("scripts/generate_caches.py does not exist yet (task 2.2).")
        subprocess.run([sys.executable, str(script)], check=True, cwd=ROOT)


if __name__ == "__main__":
    main()
