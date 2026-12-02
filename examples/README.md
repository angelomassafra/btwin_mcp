# Examples

> **All data in this folder is synthetic.** Buildings, meter IDs, bill numbers and
> readings are invented (generated with a fixed random seed by
> [`generate_examples.py`](generate_examples.py)) and do not refer to any real
> building, company or person.

To use them with an MCP client, copy the two folders into your **Documents/BTWIN** folder
(BTWIN's working folder), then try the prompts below.

## 1. `office_building/` — office with HVAC, sensors, bills and KPIs

| File | Content |
|---|---|
| `graph.json` | JSON-LD model: site → building → 3 floors → 12 rooms (with area and use), room adjacency, 3 AHUs (Brick) feeding the rooms, 1 electricity meter, 12 temperature sensors, yearly KPI sets (EUI, total kWh) for 2023 and 2024 |
| `observations.db` | SQLite, table `observations`: one week of hourly temperatures for every room (2,016 readings, with a few anomalies) |
| `bills.db` | SQLite, table `bills`: 24 monthly electricity bills (kWh and EUR) |
| `graph.png`, `graph.html` | Static and interactive drawings of the graph |

Prompts to try:

- *"Load `office_building/graph.json` and give me a summary: how many floors, rooms, equipment and sensors?"*
- *"Which rooms are fed by ahu-1, and which sensors are in those rooms?"*
- *"Find the shortest path between space-201 and space-204 using the adjacency relations."*
- *"In `office_building/observations.db` (table `observations`) find temperature anomalies above 3 sigma for each room and tell me which rooms have the most."*
- *"Resample the temperature of pt-space-101-temp to daily averages and plot it."*
- *"From `office_building/bills.db`, compare monthly electricity use in 2023 and 2024 and recompute the EUI using the room areas in the graph."*
- *"Export the model as RDF Turtle to `office_building/graph.ttl`."*

## 2. `home_water_bills/` — from raw bills to a digital twin

| File | Content |
|---|---|
| `raw_data/water_bills.csv` | 10 four-monthly water bills, as typed from paper bills (bill number, dates, m³, €) |
| `graph.json` | Small home (3 rooms) with a Brick water meter and its two points (volume, cost) |
| `bills.db` | SQLite, table `bills`: the same bills as SOSA observations |

Prompts to try:

- *"Read `home_water_bills/raw_data/water_bills.csv`, convert it into SOSA observations linked to the meter in `home_water_bills/graph.json` and save them to a new database `my_bills.db`."*
- *"What is the average cost per m³, and is there a seasonal pattern in consumption?"*
- *"Add a KPI set for 2024 to the home with total water consumption and total cost."*

## Regenerate

```bash
python examples/generate_examples.py
```
