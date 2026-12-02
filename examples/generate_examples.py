"""Regenerates the example datasets in this folder.

ALL DATA HERE IS SYNTHETIC: buildings, meters, bill numbers and readings are
invented (fixed random seed) and do not refer to any real building or person.

Run from the repository root:   python examples/generate_examples.py
"""
import csv
import math
import random
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import btwin_mcp as bt  # noqa: E402

rng = random.Random(42)


def fresh(path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    return str(path)


# ─────────────────────────────────────────────────────────────────────────────
# Example 1 - Demo office building: spatial model, HVAC, sensors, bills, KPIs
# ─────────────────────────────────────────────────────────────────────────────
def office_building():
    out = HERE / "office_building"
    objects = []

    objects += bt._batch_spatial([
        {"id": "site-demo", "type": "bot:Site", "name": "Demo Campus"},
        {"id": "bldg-demo", "type": "bot:Building", "name": "Demo Office Building",
         "location": {"id": "site-demo", "type": "bot:Site"}},
    ])
    uses = ["Open office", "Meeting room", "Kitchenette", "Restroom"]
    areas = {}
    for f in range(3):
        objects += bt._batch_spatial([{"id": f"storey-{f}", "type": "bot:Storey", "name": f"Floor {f}",
                                       "location": {"id": "bldg-demo", "type": "bot:Building"}}])
        for j, use in enumerate(uses):
            sid = f"space-{f}{j + 1:02d}"
            sp = bt.SpatialElement.Constructor(sid, "bot:Space", name=f"{use} {f}{j + 1:02d}")
            bt.SpatialElement.SetLocationRelationship(sp, linkedObjectUID=f"storey-{f}", linkedObjectType="bot:Storey")
            areas[sid] = round(rng.uniform(18, 140), 1)
            sp["area_m2"] = areas[sid]
            sp["use"] = use
            objects.append(sp)

    # Spatial adjacency on each floor (a corridor-like chain of rooms)
    objmap = {o["@id"]: o for o in objects}
    pairs = [[f"space-{f}{j:02d}", f"space-{f}{j + 1:02d}"] for f in range(3) for j in range(1, 4)]
    bt._adjacency_set_bulk(objmap, pairs)

    # HVAC: one AHU per floor feeding all the rooms of that floor + a main meter
    equipment = [{"id": "sys-hvac", "type": "brick:HVAC_System", "name": "HVAC system"}]
    for f in range(3):
        equipment.append({"id": f"ahu-{f}", "type": "brick:AHU", "name": f"AHU floor {f}",
                          "location": f"space-{f}01", "partOf": "sys-hvac",
                          "feeds": [f"space-{f}{j + 1:02d}" for j in range(4)]})
    equipment.append({"id": "meter-elec", "type": "brick:Electrical_Meter", "name": "Main electricity meter",
                      "location": "space-001"})
    for item in equipment:
        if item["type"] == "brick:HVAC_System":
            objects.append(bt.Equipment.Constructor(item["id"], item["type"], name=item["name"]))
        else:
            objects += bt._batch_equipment([item])

    # Temperature sensors in every room + one week of hourly readings
    observations = []
    start = datetime(2025, 1, 13)
    for sid in areas:
        pid = f"pt-{sid}-temp"
        pt = bt.Point.Constructor(pid, "brick:Air_Temperature_Sensor", name=f"Temperature {sid}")
        bt.Point.SetRelationship(pt, "brick:hasLocation", linkedObjectUID=sid, linkedObjectType="bot:Space")
        objects.append(pt)
        offset = rng.uniform(-0.8, 0.8)
        for h in range(24 * 7):
            t = start + timedelta(hours=h)
            occupied = t.weekday() < 5 and 8 <= t.hour < 19
            value = (21.0 if occupied else 17.5) + offset + 0.6 * math.sin(h / 24 * 2 * math.pi) + rng.gauss(0, 0.25)
            if rng.random() < 0.004:  # a few anomalies to find with _analytics_outliers
                value += rng.choice([-6, 7])
            observations.append({"sosa:madeBySensor": pid, "sosa:ObservedProperty": "Temperature",
                                 "Unit": "°C", "Value": round(value, 2), "Timestamp": t.isoformat()})
    bt._observation_write(fresh(out / "observations.db"), "observations", observations, ifExists="replace")

    # 24 monthly electricity bills (synthetic meter id / bill numbers)
    bills, monthly = [], []
    for k in range(24):
        y, m = 2023 + k // 12, k % 12 + 1
        season = 1 + 0.35 * math.cos((m - 1) / 12 * 2 * math.pi) + 0.15 * (m in (7, 8))
        kwh = round(4200 * season * rng.uniform(0.92, 1.08))
        monthly.append((y, kwh))
        ts = f"{y}-{m:02d}-28T00:00:00"
        for prop, unit, val in (("Energy_Consumption", "kWh", kwh),
                                ("Energy_Cost", "EUR", round(kwh * rng.uniform(0.21, 0.27), 2))):
            bills.append({"sosa:madeBySensor": "meter-elec", "sosa:ObservedProperty": prop, "Unit": unit,
                          "Value": val, "Timestamp": ts, "BillNumber": f"DEMO-{y}-{m:02d}"})
    bt._observation_write(fresh(out / "bills.db"), "bills", bills, ifExists="replace")

    # Yearly KPIs: Energy Use Intensity per year, attached to the building
    floor_area = round(sum(areas.values()), 1)
    objects[1]["total_area_m2"] = floor_area
    for y in (2023, 2024):
        total = sum(k for yy, k in monthly if yy == y)
        objects.append(bt._batch_kpis(
            f"kpiset-{y}", f"Energy KPIs {y}", f"{y}-01-01T00:00:00Z", f"{y}-12-31T23:59:59Z",
            [{"uid": f"kpi-eui-{y}", "name": "Energy Use Intensity", "value": round(total / floor_area, 1),
              "unit": "kWh/m2/year"},
             {"uid": f"kpi-energy-{y}", "name": "Total electricity", "value": total, "unit": "kWh"}],
            associatedUID="bldg-demo", associatedType="bot:Building"))

    doc = bt.Serialization.JSONLODByObjects(objects=objects, savePath=fresh(out / "graph.json"),
                                            strictValidation=False)
    G = bt._graph_from_jsonld(doc)
    bt.GraphPlot.NetworkXByMatplotlib(G, savePath=fresh(out / "graph.png"), showNodeLabels=False,
                                      nodeSize=40, dpi=120, figsize=(10, 8))
    bt.GraphPlot.NetworkXByPlotly(G, savePath=fresh(out / "graph.html"), showNodeLabels=False)
    print(f"office_building: {len(objects)} objects, {len(observations)} readings, {len(bills)} bill rows")


# ─────────────────────────────────────────────────────────────────────────────
# Example 2 - Small home with water bills starting from a raw CSV
# ─────────────────────────────────────────────────────────────────────────────
def home_water_bills():
    out = HERE / "home_water_bills"
    objects = bt._hierarchy_flatten({
        "id": "site-home", "type": "bot:Site", "name": "Demo Site",
        "children": [{"id": "bldg-home", "type": "bot:Building", "name": "Demo Home",
                      "children": [{"id": "storey-0", "type": "bot:Storey", "name": "Ground floor",
                                    "children": [{"id": "space-living", "type": "bot:Space", "name": "Living room"},
                                                 {"id": "space-kitchen", "type": "bot:Space", "name": "Kitchen"},
                                                 {"id": "space-bath", "type": "bot:Space", "name": "Bathroom"}]}]}]})
    meter = bt.Equipment.Constructor("wm-0001", "brick:Water_Meter", name="Water meter WM-0001")
    bt.Equipment.SetLocationRelationship(meter, linkedObjectUID="space-kitchen", linkedObjectType="bot:Space")
    objects.append(meter)
    for pid, ptype, name in (("wm-0001-volume", "brick:Water_Flow_Sensor", "Billed water volume"),
                             ("wm-0001-cost", "brick:Point", "Billed cost")):
        pt = bt.Point.Constructor(pid, ptype, name=name)
        bt.Point.SetRelationship(pt, "brick:isPointOf", linkedObjectUID="wm-0001", linkedObjectType="brick:Water_Meter")
        objects.append(pt)
    bt.Serialization.JSONLODByObjects(objects=objects, savePath=fresh(out / "graph.json"), strictValidation=False)

    # "Raw data": what you would type in from paper bills (four-monthly billing)
    raw = fresh(out / "raw_data" / "water_bills.csv")
    rows, obs = [], []
    period_start = datetime(2023, 1, 1)
    for i in range(10):
        period_end = period_start + timedelta(days=120)
        m3 = round(rng.uniform(48, 75))
        eur = round(m3 * rng.uniform(2.6, 3.1) + 18, 2)
        issued = period_end + timedelta(days=20)
        rows.append({"bill_number": f"W-DEMO-{i + 1:04d}", "issue_date": issued.date().isoformat(),
                     "period_start": period_start.date().isoformat(), "period_end": period_end.date().isoformat(),
                     "volume_m3": m3, "amount_eur": eur})
        for sensor, prop, unit, val in (("wm-0001-volume", "WaterConsumption", "m3", m3),
                                        ("wm-0001-cost", "InvoiceCost", "EUR", eur)):
            obs.append({"sosa:madeBySensor": sensor, "sosa:ObservedProperty": prop, "Unit": unit,
                        "Value": val, "Timestamp": period_end.isoformat()})
        period_start = period_end + timedelta(days=1)
    with open(raw, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    bt._observation_write(fresh(out / "bills.db"), "bills", obs, ifExists="replace")
    print(f"home_water_bills: {len(objects)} objects, {len(rows)} bills")


if __name__ == "__main__":
    office_building()
    home_water_bills()
    with sqlite3.connect(HERE / "office_building" / "bills.db") as c:
        assert c.execute("select count(*) from bills").fetchone()[0] == 48
    print("Examples regenerated.")
