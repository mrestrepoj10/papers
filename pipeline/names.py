"""
Names for the legend's categories.

A map made without hand-drawn groups (every one but computer science, whose
groups are in areas.py) gets its eight categories by cutting the line of
research areas into runs of neighbours (layout.py). A run has no name of its
own, and a name stitched together from its members ("Asphalt Pavement,
Geotechnical Engineering and Soil Stabilization +3") is too long for a legend:
a category is named in two or three words, four at most, so it reads at a
glance and never wraps.

So the names are written by hand here, keyed by the map and by the short name
of the run's leading area (the one layout.py finds heaviest). A run that is not
listed falls back to its leading area's name, cut to three words.

Run this file to rename the categories of a map that is already built (it
also gives the map its short name for the menu, MAP_SHORT):

  python pipeline/names.py --name aero
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_WORDS = 4

# map -> leading area's short name -> the category's name
GROUP_NAMES = {
    "aero": {
        "Antenna Design and Analysis": "Antennas",
        "Radar Systems": "Radar & SAR",
        "GNSS positioning": "Navigation & Satcom",
        "Robotics and Sensor-Based": "Spacecraft & Guidance",
        "Aeroelasticity": "Aircraft & Air Traffic",
        "Turbomachinery Performance": "Propulsion & Aerodynamics",
        "Nuclear reactor physics": "Nuclear & Combustion",
        "Particle accelerators": "Accelerators & Materials",
    },
    "biomed": {
        "Thermochemical Biomass": "Biofuels & Biomass",
        "Phase Equilibria": "Fluids & Thermodynamics",
        "Microfluidic and Capillary Electrophoresis Applications": "Microfluidics & Optics",
        "Plasmonic": "Nanomaterials & Biosensors",
        "Bone Tissue Engineering": "Tissue & Imaging",
        "Analog and Mixed-Signal": "Circuits & Acoustics",
        "Sensor and Energy": "Sensing & Soft Robotics",
        "Muscle activation": "Biomechanics & Rehabilitation",
    },
    "civil": {
        "Topology Optimization": "Structural Optimization",
        "Seismic Performance": "Seismic & Vibration",
        "Structural Health": "Structures & Monitoring",
        "Concrete Corrosion": "Infrastructure & Durability",
        "Concrete and Cement": "Concrete & Cement",
        "Asphalt Pavement": "Pavement & Geotechnics",
        "Geotechnical Engineering and Soil Mechanics": "Soil Mechanics",
        "Water Systems": "Water, Dams & Tunnels",
    },
    "ee": {
        "Electric Power System": "Power Systems",
        "DC-DC Converters": "Power Electronics & Drives",
        "Microwave Engineering": "Microwave & Wireless",
        "Fiber Optic Sensors": "Photonics & Circuits",
        "Semiconductor materials": "Semiconductors & Plasma",
        "Organic Electronics": "Solar & Organic Electronics",
        "Electrochemical sensors": "Sensors & Fuel Cells",
        "Advancements in Battery Materials": "Batteries",
    },
}


# The name of each map in the menu that switches between them: one word, all
# about the same length, so the menu keeps one width whichever map is open.
# (The full label, "Civil & structural engineering", is used in sentences.)
MAP_SHORT = {
    "construction": "Construction",
    "cs": "Computing",
    "aero": "Aerospace",
    "biomed": "Biomedical",
    "civil": "Structural",
    "ee": "Electrical",
}


def words(name):
    """how many words a name has ("&" and the like do not count)"""
    return sum(1 for w in name.replace(",", " ").split() if any(c.isalnum() for c in w))


def group_name(map_name, lead_short):
    """the legend name of the category led by the area with this short name"""
    name = GROUP_NAMES.get(map_name, {}).get(lead_short)
    if name is None:
        kept = []
        for w in lead_short.split():
            if words(" ".join(kept + [w])) > 3:
                break
            kept.append(w)
        while kept and kept[-1].lower() in ("and", "&", "of", "in", "for", "the"):
            kept.pop()
        name = " ".join(kept) or lead_short
    assert words(name) <= MAX_WORDS, name
    return name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    args = ap.parse_args()
    out = ROOT / "data" / "build" / args.name
    table = GROUP_NAMES.get(args.name, {})
    # the automatic name of a category starts with its leading area's short name
    def renamed(old):
        if old in table.values():
            return old
        leads = [k for k in table if old == k or old.startswith(k + ",") or old.startswith(k + " &")]
        if not table:
            return old   # a map with hand-made groups (areas.py) keeps their names
        assert len(leads) == 1, f"{args.name}: no single entry in GROUP_NAMES for {old!r}"
        return table[leads[0]]
    changed = {}
    for f in (out / "bands.json", out / "serve" / "bands.json", out / "serve" / "meta.json"):
        if not f.exists():
            continue
        doc = json.loads(f.read_text())
        if f.name == "meta.json" and args.name in MAP_SHORT and doc.get("short") != MAP_SHORT[args.name]:
            changed[doc.get("short", doc["label"])] = MAP_SHORT[args.name]
            doc["short"] = MAP_SHORT[args.name]
        for g in doc.get("groups", []):
            new = renamed(g["name"])
            if new != g["name"]:
                changed[g["name"]] = new
                g["name"] = new
        tmp = f.with_suffix(f.suffix + ".tmp")
        tmp.write_text(json.dumps(doc, separators=(",", ":")))
        tmp.replace(f)   # meta.json changing is what tells a running server to load the map afresh
    for a, b in changed.items():
        print(f"{args.name}: {a!r} -> {b!r}")
    if not changed:
        print(f"{args.name}: nothing to rename")


if __name__ == "__main__":
    main()
