"""
BTWIN MCP Server
================
Building Twin Interface: a single-file Model Context Protocol (MCP) server for
building digital twins (BOT, Brick, IFC-OWL, SOSA, EKO ontologies).

Exposes two tools (code-execution pattern):
  btwin_exec  - run a Python script with every BTWIN class pre-imported
  btwin_help  - search the BTWIN API reference by keyword

Run:      python btwin_mcp.py            (or: btwin-mcp, once installed)
Install:  see README.md

Copyright (C) 2025-2026 Angelo Massafra
This program is free software: you can redistribute it and/or modify it under
the terms of the GNU General Public License v3.0 or later. See LICENSE.
"""
from __future__ import annotations
import json, os, sys, traceback, sqlite3
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple, Union

__version__ = "5.1.0"

# Never open GUI windows: the server runs headless inside the MCP client.
os.environ.setdefault("MPLBACKEND", "Agg")



# ══════════════════════════════════════════════════════════════════════════
# SCHEMA
# ══════════════════════════════════════════════════════════════════════════
class Schema():
    @staticmethod
    def RelationshipNames() -> dict:
        nsMap = {
            "brick": "https://brickschema.org/schema/Brick#",
            "bot":   "https://w3id.org/bot#",
            "ifc":   "https://standards.buildingsmart.org/IFC/DEV/IFC4/ADD2_TC1/OWL#",
            "eko":   "http://energy.linkeddata.es/em-kpi/ontology#",
            "kpi":   "http://bimerr.iot.linkeddata.es/def/key-performance-indicator#",
            "btwin": "btwin#",
            "top":   "top#",
        }
        def IRI(ns, local): return nsMap[ns] + local
        def term(label):
            prefix, local = label.split(":", 1)
            return {"label": label, "IRI": IRI(prefix, local)}
        spatialElementTypes = list(Schema.Types().keys())
        relmap = {
            "brick:hasLocation": {"IRI": IRI("brick","hasLocation"), "pairs": [
                {"subject": term("bot:Space"), "object": term("bot:Storey")},
                {"subject": term("bot:Storey"), "object": term("bot:Building")},
                {"subject": term("bot:Building"), "object": term("bot:Site")},
            ]},
            "ifc:HasPropertySets": {"IRI": IRI("ifc","HasPropertySets"), "pairs": [
                {"subject": term(lbl), "object": term("ifc:IfcPropertySet")} for lbl in spatialElementTypes
            ]},
            "eko:hasAssociatedObject": {"IRI": IRI("eko","hasAssociatedObject"), "pairs": [
                {"subject": term(lbl), "object": term("eko:KPI")} for lbl in spatialElementTypes
            ]},
            "kpi:relatedScenario": {"IRI": IRI("kpi","relatedScenario"), "pairs": [
                {"subject": term("btwin:KPISet"), "object": term("kpi:Scenario")},
            ]},
            "btwin:hasDocument": {"IRI": IRI("btwin","hasDocument"), "pairs": [
                {"subject": term(lbl), "object": term("btwin:Document")} for lbl in spatialElementTypes
            ]},
            "btwin:isAdjacentTo": {"IRI": IRI("btwin","isAdjacentTo"), "pairs": [
                {"subject": term("bot:Space"), "object": term("bot:Space")},
            ]},
            "btwin:hasPassageTo": {"IRI": IRI("btwin","hasPassageTo"), "pairs": [
                {"subject": term("bot:Space"), "object": term("bot:Space")},
            ]},
        }
        return relmap

    @staticmethod
    def Types() -> dict:
        return {
            "brick:Portfolio": {"IRI": "https://brickschema.org/schema/Brick#Portfolio", "description": "Portfolio of sites."},
            "brick:Region":    {"IRI": "https://brickschema.org/schema/Brick#Region", "description": "Geographic region."},
            "brick:Zone":      {"IRI": "https://brickschema.org/schema/Brick#Zone", "description": "Logical zone."},
            "brick:Energy_Zone": {"IRI": "https://brickschema.org/schema/Brick#Energy_Zone", "description": "Energy zone."},
            "brick:Fire_Zone": {"IRI": "https://brickschema.org/schema/Brick#Fire_Zone", "description": "Fire zone."},
            "bot:Site":        {"IRI": "https://w3id.org/bot#Site", "description": "Site container."},
            "bot:Building":    {"IRI": "https://w3id.org/bot#Building", "description": "Building."},
            "bot:Storey":      {"IRI": "https://w3id.org/bot#Storey", "description": "Building storey."},
            "bot:Space":       {"IRI": "https://w3id.org/bot#Space", "description": "Bounded space."},
            "ifc:IfcPropertySet": {"IRI": "https://standards.buildingsmart.org/IFC/DEV/IFC4/ADD2_TC1/OWL#IfcPropertySet", "description": "IFC property set."},
            "btwin:KPISet":    {"IRI": "btwin#KPISet", "description": "KPI group."},
            "btwin:Document":  {"IRI": "btwin#Document", "description": "Document or model."},
            "kpi:Scenario":    {"IRI": "http://bimerr.iot.linkeddata.es/def/key-performance-indicator#Scenario", "description": "Simulation scenario."},
            "brick:Equipment": {"IRI": "https://brickschema.org/schema/Brick#Equipment", "description": "Equipment."},
            "brick:Point":     {"IRI": "https://brickschema.org/schema/Brick#Point", "description": "Generic point."},
            "brick:System":    {"IRI": "https://brickschema.org/schema/Brick#System", "description": "System."},
            "ifc:Sensor":      {"IRI": "https://standards.buildingsmart.org/IFC/DEV/IFC4/ADD2_TC1/OWL#Sensor", "description": "IFC sensor."},
            "bot:Interface":   {"IRI": "https://w3id.org/bot#Interface", "description": "Interface."},
            "bot:Element":     {"IRI": "https://w3id.org/bot#Element", "description": "Element."},
            "top:Face":        {"IRI": "top#Face", "description": "Topologic face."},
            "top:Aperture":    {"IRI": "top#Aperture", "description": "Topologic aperture."},
            "eko:KPI":         {"IRI": "http://energy.linkeddata.es/em-kpi/ontology#KPI", "description": "KPI."},
        }


# ══════════════════════════════════════════════════════════════════════════
# SERIALIZATION
# ══════════════════════════════════════════════════════════════════════════

class Serialization():
    @staticmethod
    def IRIs():
        prefixes = {
            "brick": "https://brickschema.org/schema/Brick#",
            "bot":   "https://w3id.org/bot#",
            "ifc":   "https://standards.buildingsmart.org/IFC/DEV/IFC4/ADD2_TC1/OWL#",
            "eko":   "http://energy.linkeddata.es/em-kpi/ontology#",
            "kpi":   "http://bimerr.iot.linkeddata.es/def/key-performance-indicator#",
            "btwin": "btwin#",
            "top":   "top#",
            "time":  "https://www.w3.org/TR/2022/CRD-owl-time-20221115#"
        }
        def iri(curie):
            p, l = curie.split(":",1); return prefixes[p]+l
        classes = {c: iri(c) for c in [
            "brick:Portfolio","brick:Region","brick:Zone","brick:Energy_Zone","brick:Fire_Zone",
            "brick:Equipment","brick:System","brick:Temperature_Sensor","brick:CO2_Sensor",
            "bot:Site","bot:Building","bot:Storey","bot:Space","bot:Zone","bot:Element","bot:Interface",
            "ifc:IfcPropertySet","btwin:Document","btwin:KPISet","eko:KPI","kpi:Scenario",
            "top:Face","top:Aperture"
        ]}
        props = {p: iri(p) for p in [
            "brick:hasLocation","brick:isFedBy","ifc:HasPropertySets","ifc:HasProperties",
            "bot:interfaceOf","bot:hasBuilding","bot:hasStorey","bot:hasSpace",
            "btwin:hasDocument","btwin:isDocumentOf","btwin:isAdjacentTo","btwin:hasPassageTo",
            "eko:hasAssociatedObject","kpi:relatedScenario"
        ]}
        return {"prefixes": prefixes, "classes": classes, "properties": props}

    @staticmethod
    def JSONLODByObjects(objects=None, savePath=None, *, strictValidation=True):
        iriTable = Serialization.IRIs()
        prefixes = iriTable["prefixes"]
        allowedClasses = set(iriTable["classes"].keys())
        allowedProps = set(iriTable["properties"].keys())
        def flatten(items):
            out = []
            for it in (items or []):
                if isinstance(it, list): out.extend(flatten(it))
                elif it is not None: out.append(it)
            return out
        graphNodes = flatten(objects or [])
        usedPrefixes, usedClasses, usedProps = set(), set(), set()
        for node in graphNodes:
            if not isinstance(node, dict): raise TypeError("Nodes must be dicts.")
            for k in ("@type","subclass"):
                if k in node and node[k]:
                    for t in ([node[k]] if isinstance(node[k], str) else node[k]):
                        usedClasses.add(t); usedPrefixes.add(t.split(":")[0])
            for pred, targets in (node.get("relationships") or {}).items():
                usedProps.add(pred); usedPrefixes.add(pred.split(":")[0])
                for target in (targets or []):
                    if isinstance(target, dict) and target.get("@type"):
                        usedClasses.add(target["@type"]); usedPrefixes.add(target["@type"].split(":")[0])
        if strictValidation:
            uk = {p for p in usedPrefixes if p not in prefixes}
            if uk: raise ValueError(f"Unknown prefixes: {sorted(uk)}")
            uc = {c for c in usedClasses if c not in allowedClasses}
            if uc: raise ValueError(f"Unknown classes: {sorted(uc)}")
            up = {p for p in usedProps if p not in allowedProps}
            if up: raise ValueError(f"Unknown properties: {sorted(up)}")
        context = {p: iri for p, iri in prefixes.items() if p in usedPrefixes}
        doc = {"@context": context, "@graph": graphNodes}
        if savePath:
            path = Path(savePath)
            if path.suffix.lower() != ".json": path = path.with_suffix(".json")
            with path.open("w", encoding="utf-8") as fh:
                json.dump(doc, fh, indent=4, ensure_ascii=False)
        return doc


# ══════════════════════════════════════════════════════════════════════════
# SPATIAL_ELEMENT
# ══════════════════════════════════════════════════════════════════════════
import sys, types


class SpatialElement:
    @staticmethod
    def Constructor(spatialElementUID=None, spatialElementType=None, name=None):
        if not spatialElementUID: raise ValueError("spatialElementUID must be provided.")
        if not spatialElementType: raise ValueError("spatialElementType must be provided.")
        if spatialElementType not in Schema.Types(): raise ValueError(f"Invalid type '{spatialElementType}'.")
        element = {"@id": spatialElementUID, "@type": spatialElementType, "relationships": {}}
        if name: element["name"] = name
        return element
    @staticmethod
    def Relationships(spatialElementObject=None):
        if spatialElementObject is None: raise ValueError("spatialElementObject must be provided.")
        if not isinstance(spatialElementObject, dict): raise TypeError("must be dict.")
        rels = spatialElementObject.get("relationships")
        if rels is None: raise ValueError("No 'relationships' key.")
        if not isinstance(rels, dict): raise ValueError("'relationships' must be dict.")
        return rels
    @staticmethod
    def SetRelationship(spatialElementObject=None, relationshipName=None, linkedObject=None, linkedObjectUID=None, linkedObjectType=None, *, deduplicate=True, validate=False, inPlace=True):
        if spatialElementObject is None: raise ValueError("must provide spatialElementObject.")
        if not isinstance(spatialElementObject, dict): raise TypeError("must be dict.")
        if not relationshipName: raise ValueError("relationshipName required.")
        if not spatialElementObject.get("@id") or not spatialElementObject.get("@type"): raise TypeError("needs @id and @type.")
        if linkedObject is not None:
            linkedObjectUID = linkedObjectUID or linkedObject["@id"]
            linkedObjectType = linkedObjectType or linkedObject["@type"]
        if not linkedObjectUID or not linkedObjectType: raise ValueError("linkedObjectUID and linkedObjectType required.")
        target = {"@id": linkedObjectUID, "@type": linkedObjectType}
        out = spatialElementObject if inPlace else dict(spatialElementObject)
        rels = out.setdefault("relationships", {})
        bucket = rels.get(relationshipName)
        if bucket is None: rels[relationshipName] = [target]
        else:
            if not isinstance(bucket, list): raise TypeError("bucket must be list.")
            if not (deduplicate and target in bucket): bucket.append(target)
        return out
    @staticmethod
    def SetLocationRelationship(spatialElementObject=None, linkedObject=None, linkedObjectUID=None, linkedObjectType=None, *, relationshipName="brick:hasLocation", deduplicate=True, validate=False, inPlace=True):
        if not isinstance(spatialElementObject, dict): raise TypeError("must be dict.")
        if linkedObject:
            linkedObjectUID = linkedObjectUID or linkedObject["@id"]
            linkedObjectType = linkedObjectType or linkedObject["@type"]
        return SpatialElement.SetRelationship(spatialElementObject=spatialElementObject, relationshipName=relationshipName, linkedObjectUID=linkedObjectUID, linkedObjectType=linkedObjectType, deduplicate=deduplicate, validate=validate, inPlace=inPlace)
    @staticmethod
    def SetPSetRelationship(spatialElementObject=None, pset=None, psetUID=None, *, relationshipName="ifc:HasPropertySets", deduplicate=True, validate=False, inPlace=True):
        if not isinstance(spatialElementObject, dict): raise TypeError("must be dict.")
        if pset:
            psetUID = psetUID or pset["@id"]
        linkedObjectType = "ifc:IfcPropertySet"
        return SpatialElement.SetRelationship(spatialElementObject=spatialElementObject, relationshipName=relationshipName, linkedObjectUID=psetUID, linkedObjectType=linkedObjectType, deduplicate=deduplicate, validate=validate, inPlace=inPlace)
    @staticmethod
    def Type(spatialElementObject=None, *, fallbackKeys=("@type","subclass")):
        if spatialElementObject is None: raise ValueError("must be provided.")
        if not isinstance(spatialElementObject, dict): raise ValueError("must be dict.")
        for key in fallbackKeys:
            if key in spatialElementObject:
                v = spatialElementObject[key]
                if not isinstance(v, str): raise TypeError(f"'{key}' must be str.")
                if v.strip(): return v
        raise ValueError("Cannot resolve type.")
    @staticmethod
    def UID(spatialElementObject=None, *, fallbackKeys=("@id","UID")):
        if spatialElementObject is None: raise ValueError("must be provided.")
        if not isinstance(spatialElementObject, dict): raise ValueError("must be dict.")
        for key in fallbackKeys:
            if key in spatialElementObject:
                v = spatialElementObject[key]
                if not isinstance(v, str): raise TypeError(f"'{key}' must be str.")
                if v.strip(): return v
        raise ValueError("Cannot resolve UID.")


# ══════════════════════════════════════════════════════════════════════════
# POINT
# ══════════════════════════════════════════════════════════════════════════
import pandas as pd

class Point():
    @staticmethod
    def Constructor(pointUID=None, pointType=None, name=None):
        if not isinstance(pointUID, str) or not pointUID.strip(): raise ValueError("pointUID required.")
        if not isinstance(pointType, str) or not pointType.strip(): raise ValueError("pointType required.")
        obj = {"@id": pointUID, "@type": pointType, "relationships": {}}
        if isinstance(name, str) and name.strip(): obj["name"] = name
        return obj
    @staticmethod
    def Name(pointObject):
        if not isinstance(pointObject, dict): raise TypeError("must be dict.")
        return pointObject.get("name")
    @staticmethod
    def Relationships(pointObject):
        if not isinstance(pointObject, dict): raise TypeError("must be dict.")
        rels = pointObject.get("relationships", {})
        if not isinstance(rels, dict): raise KeyError("relationships must be dict.")
        return rels
    @staticmethod
    def SetRelationship(pointObject, relationshipName, linkedObject=None, linkedObjectUID=None, linkedObjectType=None, *, append=True, avoidDuplicates=True):
        if not isinstance(pointObject, dict): raise TypeError("must be dict.")
        if not isinstance(relationshipName, str) or not relationshipName.strip(): raise ValueError("relationshipName required.")
        pointObject.setdefault("relationships", {})
        resolvedUID = resolvedType = None
        if isinstance(linkedObject, dict):
            for k in ("@id","id","UID"):
                v = linkedObject.get(k)
                if isinstance(v, str) and v.strip(): resolvedUID = v; break
            for k in ("@type","type","label"):
                v = linkedObject.get(k)
                if isinstance(v, str) and v.strip(): resolvedType = v; break
        resolvedUID = resolvedUID or linkedObjectUID
        resolvedType = resolvedType or linkedObjectType
        if not resolvedUID or not resolvedType: raise ValueError("UID and type required.")
        payload = {"@id": resolvedUID, "@type": resolvedType}
        current = pointObject["relationships"].get(relationshipName)
        if not append or not isinstance(current, list):
            pointObject["relationships"][relationshipName] = [payload]
        else:
            if avoidDuplicates and any(isinstance(i,dict) and i.get("@id")==payload["@id"] and i.get("@type")==payload["@type"] for i in current):
                pass
            else:
                current.append(payload)
        return pointObject
    @staticmethod
    def Types():
        return ["brick:Point","brick:Sensor","brick:Command","brick:Setpoint","brick:Status","brick:Alarm",
                "brick:Temperature_Sensor","brick:Temperature_Setpoint","brick:CO2_Sensor","brick:CO_Sensor",
                "brick:VOC_Sensor","brick:PM2.5_Sensor","brick:PM10_Sensor","brick:Humidity_Sensor",
                "brick:Power_Sensor","brick:Energy_Sensor","brick:Voltage_Sensor","brick:Current_Sensor",
                "brick:Frequency_Sensor","brick:BTU_Meter","brick:Heat_Meter","brick:Flow_Sensor",
                "brick:Pressure_Sensor","brick:Air_Flow_Sensor","brick:Water_Flow_Sensor",
                "brick:Static_Pressure_Sensor","brick:Differential_Pressure_Sensor",
                "brick:Damper_Position_Sensor","brick:Valve_Position_Sensor","brick:Fan_Status",
                "brick:Pump_Status","brick:Damper_Command","brick:Valve_Command","brick:Fan_Command",
                "brick:Pump_Command","brick:Luminance_Sensor","brick:Illuminance_Sensor",
                "brick:Light_Status","brick:Light_Command","brick:Occupancy_Sensor","brick:Motion_Sensor",
                "brick:Presence_Sensor","brick:Sound_Sensor","brick:Air_Quality_Sensor",
                "brick:Enthalpy_Sensor","brick:Dewpoint_Sensor","brick:Mean_Radiant_Temperature_Sensor",
                "brick:Level_Sensor","brick:Position_Sensor","brick:Speed_Sensor",
                "brick:Vibration_Sensor","brick:Torque_Sensor"]
    @staticmethod
    def UID(pointObject):
        if not isinstance(pointObject, dict): raise TypeError("must be dict.")
        if "@id" not in pointObject: raise KeyError("Missing '@id'.")
        uid = pointObject["@id"]
        if not isinstance(uid, str) or not uid.strip(): raise ValueError("'@id' must be non-empty string.")
        return uid

class Observation():
    @staticmethod
    def SQLiteByDF(df, sqlitePath, tableName, *, ifExists="fail", index=False, indexLabel=None,
                   dtype=None, chunksize=5000, primaryKey=None, naRep=None, coerceDatetimeToISO=True):
        if not isinstance(df, pd.DataFrame): raise TypeError("df must be DataFrame.")
        absPath = os.path.abspath(sqlitePath)
        d = os.path.dirname(absPath)
        if d: os.makedirs(d, exist_ok=True)
        workDf = df.copy()
        if coerceDatetimeToISO:
            for col in workDf.columns:
                if pd.api.types.is_datetime64_any_dtype(workDf[col]):
                    workDf[col] = workDf[col].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        conn = sqlite3.connect(absPath)
        try:
            workDf.to_sql(tableName, conn, if_exists=ifExists, index=index, index_label=indexLabel, chunksize=chunksize)
            conn.commit()
        finally:
            conn.close()
        return absPath

    @staticmethod
    def SQLiteQuery(sqlitePath, tableName, *, sensor=None, observedProperty=None, unit=None,
                    aggregate=None, groupByTime=None, startTime=None, endTime=None, limit=None):
        if not sqlitePath: raise ValueError("sqlitePath required.")
        if not tableName: raise ValueError("tableName required.")
        selectClause = "*"; groupClause = ""
        if aggregate:
            aggFunc = aggregate.upper()
            selectClause = '"sosa:madeBySensor", "sosa:ObservedProperty", "Unit", '
            if groupByTime:
                fmt = {"hour": "%Y-%m-%dT%H:00:00", "day": "%Y-%m-%d", "month": "%Y-%m"}[groupByTime]
                selectClause += f"strftime('{fmt}', Timestamp) AS period, "
                groupClause = f'GROUP BY "sosa:madeBySensor", "sosa:ObservedProperty", Unit, period'
            else:
                groupClause = 'GROUP BY "sosa:madeBySensor", "sosa:ObservedProperty", Unit'
            selectClause += f"{aggFunc}(Value) AS Value"
        whereClauses, params = [], []
        def add_filter(field, value):
            if isinstance(value, str): whereClauses.append(f'"{field}" = ?'); params.append(value)
            else: whereClauses.append(f'"{field}" IN ({",".join(["?"]*len(value))})'); params.extend(value)
        if sensor: add_filter("sosa:madeBySensor", sensor)
        if observedProperty: add_filter("sosa:ObservedProperty", observedProperty)
        if unit: add_filter("Unit", unit)
        if startTime: whereClauses.append("Timestamp >= ?"); params.append(startTime)
        if endTime: whereClauses.append("Timestamp <= ?"); params.append(endTime)
        whereClause = ("WHERE " + " AND ".join(whereClauses)) if whereClauses else ""
        limitClause = f"LIMIT {limit}" if limit else ""
        query = f'SELECT {selectClause} FROM "{tableName}" {whereClause} {groupClause} ORDER BY Timestamp ASC {limitClause};'
        conn = sqlite3.connect(sqlitePath)
        try:
            df = pd.read_sql_query(query, conn, params=params)
        finally:
            conn.close()
        if aggregate and "Value" in df.columns:
            df.rename(columns={"Value": f"Value_{aggregate}"}, inplace=True)
        return df

    @staticmethod
    def Template(savePath=None):
        data = [
            ["temperaturePoint1","Temperature","°C",22.5,"2025-03-01 10:00"],
            ["temperaturePoint1","Temperature","°C",22.7,"2025-03-01 10:10"],
            ["temperaturePoint1","Temperature","°C",22.8,"2025-03-01 10:20"],
            ["temperaturePoint1","Temperature","°C",22.3,"2025-03-01 10:30"],
        ]
        df = pd.DataFrame(data, columns=["sosa:madeBySensor","sosa:ObservedProperty","unit","value","timestamp"])
        if savePath:
            df.to_excel(savePath if savePath.endswith(".xlsx") else savePath+".xlsx", index=False)
        return df


# ══════════════════════════════════════════════════════════════════════════
# PROPERTY_SET
# ══════════════════════════════════════════════════════════════════════════
class PropertySet:
    @staticmethod
    def Constructor(psetUID=None, psetName=None):
        if not psetUID or not isinstance(psetUID, str) or not psetUID.strip(): raise ValueError("psetUID required.")
        if not psetName or not isinstance(psetName, str) or not psetName.strip(): raise ValueError("psetName required.")
        return {"@id": psetUID, "@type": "ifc:IfcPropertySet", "name": psetName, "ifc:HasProperties": []}
    @staticmethod
    def Properties(pset=None):
        if not isinstance(pset, dict): raise TypeError("pset must be a dict.")
        return pset.get("ifc:HasProperties", [])
    @staticmethod
    def Property(pset=None, propertyName=None):
        if not isinstance(pset, dict): raise TypeError("pset must be a dict.")
        if not propertyName: raise ValueError("propertyName required.")
        for p in pset.get("ifc:HasProperties", []):
            if isinstance(p, dict) and p.get("name") == propertyName: return p
        return None
    @staticmethod
    def SetProperties(pset=None, properties=None, overwrite=False):
        if not isinstance(pset, dict): raise TypeError("pset must be a dict.")
        pset.setdefault("ifc:HasProperties", [])
        if properties is None: return pset
        nameToIdx = {p.get("name"): i for i, p in enumerate(pset["ifc:HasProperties"]) if isinstance(p, dict) and p.get("name")}
        for prop in properties:
            if not isinstance(prop, dict): raise TypeError("Each property must be a dict.")
            n = prop.get("name")
            if not n: raise ValueError("Property must have 'name'.")
            if n in nameToIdx:
                if overwrite: pset["ifc:HasProperties"][nameToIdx[n]] = prop
            else:
                pset["ifc:HasProperties"].append(prop)
                nameToIdx[n] = len(pset["ifc:HasProperties"]) - 1
        return pset
    @staticmethod
    def SetProperty(pset=None, property=None, overwrite=False):
        if not isinstance(pset, dict): raise TypeError("pset must be a dict.")
        pset.setdefault("ifc:HasProperties", [])
        if not isinstance(property, dict): raise TypeError("property must be a dict.")
        n = property.get("name")
        if not n: raise ValueError("property must have 'name'.")
        for i, e in enumerate(pset["ifc:HasProperties"]):
            if isinstance(e, dict) and e.get("name") == n:
                if overwrite: pset["ifc:HasProperties"][i] = property
                return pset
        pset["ifc:HasProperties"].append(property)
        return pset
    @staticmethod
    def UID(pset=None):
        return pset["@id"]

class Property:
    @staticmethod
    def Constructor(propertyName=None, propertyValue=None, propertyValues=None, propertyQuantity=None, propertyType="IfcPropertySingleValue", propertyUnit=None):
        if not propertyName: raise ValueError("propertyName required.")
        if propertyType not in ("IfcPropertySingleValue","IfcPropertyEnumeratedValue"): raise ValueError("invalid propertyType.")
        obj = {"@type": propertyType, "name": propertyName}
        if propertyType == "IfcPropertySingleValue":
            if propertyQuantity is None: raise ValueError("propertyQuantity required.")
            obj["nominalValue"] = {"type": propertyQuantity, "value": propertyValue, "unit": propertyUnit}
        else:
            if propertyValues is None: propertyValues = []
            if not isinstance(propertyValues, list): raise TypeError("propertyValues must be list.")
            if propertyQuantity is None: raise ValueError("propertyQuantity required.")
            obj["enumeratedValues"] = [{"type": propertyQuantity, "value": v, "unit": propertyUnit} for v in propertyValues]
        return obj
    @staticmethod
    def Value(property=None):
        if not isinstance(property, dict): raise TypeError("property must be a dict.")
        t = property.get("@type")
        if t == "IfcPropertySingleValue":
            return property.get("nominalValue", {}).get("value")
        elif t == "IfcPropertyEnumeratedValue":
            return [i.get("value") for i in property.get("enumeratedValues", [])]
        return None
    @staticmethod
    def SetValue(property=None, propertyValue=None, propertyType="IfcPropertySingleValue", propertyQuantity=None, propertyUnit=None):
        if not isinstance(property, dict): raise TypeError("property must be a dict.")
        if "name" not in property: raise ValueError("property must have 'name'.")
        if propertyQuantity is None: raise ValueError("propertyQuantity required.")
        property["@type"] = propertyType
        if propertyType == "IfcPropertySingleValue":
            property["nominalValue"] = {"type": propertyQuantity, "value": propertyValue, "unit": propertyUnit}
            property.pop("enumeratedValues", None)
        else:
            if propertyValue is None: propertyValue = []
            property["enumeratedValues"] = [{"type": propertyQuantity, "value": v, "unit": propertyUnit} for v in propertyValue]
            property.pop("nominalValue", None)
        return property
    @staticmethod
    def QuantityType(property=None):
        if not isinstance(property, dict): raise TypeError("property must be a dict.")
        t = property.get("@type")
        if t == "IfcPropertySingleValue":
            return (property.get("nominalValue") or {}).get("type")
        if t == "IfcPropertyEnumeratedValue":
            types = list(dict.fromkeys(i.get("type") for i in property.get("enumeratedValues",[]) if isinstance(i,dict) and i.get("type")))
            return types[0] if len(types)==1 else (types or None)
        return None
    @staticmethod
    def Unit(property=None):
        if not isinstance(property, dict): raise TypeError("property must be a dict.")
        t = property.get("@type")
        if t == "IfcPropertySingleValue":
            return (property.get("nominalValue") or {}).get("unit")
        if t == "IfcPropertyEnumeratedValue":
            units = list(dict.fromkeys(i.get("unit") for i in property.get("enumeratedValues",[]) if isinstance(i,dict) and i.get("unit")))
            return units[0] if len(units)==1 else (units or None)
        return None


# ══════════════════════════════════════════════════════════════════════════
# SCENARIO
# ══════════════════════════════════════════════════════════════════════════

class Scenario():
    @staticmethod
    def Constructor(scenarioUID=None, scenarioType="kpi:Scenario", name=None, description=None):
        if scenarioUID is None or not isinstance(scenarioUID, str): raise TypeError("scenarioUID must be a non-empty string.")
        if scenarioUID.strip() == "": raise ValueError("scenarioUID cannot be empty.")
        if not isinstance(scenarioType, str) or not scenarioType.strip(): raise ValueError("scenarioType cannot be empty.")
        if name is not None and not isinstance(name, str): raise TypeError("name must be a string if provided.")
        if description is not None and not isinstance(description, str): raise TypeError("description must be a string if provided.")
        scenario = {"@id": scenarioUID, "@type": scenarioType, "relationships": {}}
        if isinstance(name, str) and name.strip(): scenario["name"] = name
        if isinstance(description, str) and description.strip(): scenario["description"] = description
        return scenario
    @staticmethod
    def UID(scenarioObject):
        if not isinstance(scenarioObject, dict): raise TypeError("scenarioObject must be a dict.")
        if "@id" not in scenarioObject: raise KeyError("Missing '@id'.")
        return scenarioObject["@id"]
    @staticmethod
    def Name(scenarioObject):
        if not isinstance(scenarioObject, dict): raise TypeError("scenarioObject must be a dict.")
        return scenarioObject.get("name")
    @staticmethod
    def Description(scenarioObject):
        if not isinstance(scenarioObject, dict): raise TypeError("scenarioObject must be a dict.")
        return scenarioObject.get("description")
    @staticmethod
    def Relationships(scenarioObject):
        if not isinstance(scenarioObject, dict): raise TypeError("scenarioObject must be a dict.")
        return scenarioObject.get("relationships", {})
    @staticmethod
    def SetRelationship(scenarioObject=None, relationshipName=None, linkedObject=None, linkedObjectUID=None, linkedObjectType=None, *, append=True, avoidDuplicates=True):
        if not isinstance(scenarioObject, dict): raise TypeError("scenarioObject must be a dict.")
        if "relationships" not in scenarioObject: scenarioObject["relationships"] = {}
        if not isinstance(relationshipName, str) or not relationshipName.strip(): raise ValueError("relationshipName required.")
        resolvedUID = resolvedType = None
        if isinstance(linkedObject, dict):
            for k in ("@id","id","UID"):
                v = linkedObject.get(k)
                if isinstance(v, str) and v.strip(): resolvedUID = v; break
            for k in ("@type","type","label"):
                v = linkedObject.get(k)
                if isinstance(v, str) and v.strip(): resolvedType = v; break
        resolvedUID = resolvedUID or linkedObjectUID
        resolvedType = resolvedType or linkedObjectType
        if not resolvedUID or not resolvedType: raise ValueError("UID and type required.")
        payload = {"@id": resolvedUID, "@type": resolvedType}
        current = scenarioObject["relationships"].get(relationshipName)
        if not append or not isinstance(current, list):
            scenarioObject["relationships"][relationshipName] = [payload]
        else:
            if avoidDuplicates and any(i.get("@id") == payload["@id"] and i.get("@type") == payload["@type"] for i in current if isinstance(i, dict)):
                pass
            else:
                current.append(payload)
        return scenarioObject


# ══════════════════════════════════════════════════════════════════════════
# DOCUMENT
# ══════════════════════════════════════════════════════════════════════════

class Document():

    @staticmethod
    def Constructor(documentObjectUID=None, name=None):
        if not isinstance(documentObjectUID, str):
            raise TypeError("documentObjectUID must be a string.")
        if documentObjectUID.strip() == "":
            raise ValueError("documentObjectUID cannot be empty.")
        if name is not None and not isinstance(name, str):
            raise TypeError("name must be a string if provided.")
        obj = {"@id": documentObjectUID, "@type": "btwin:Document", "relationships": {}}
        if isinstance(name, str) and name.strip():
            obj["name"] = name
        return obj

    @staticmethod
    def Name(documentObject):
        if not isinstance(documentObject, dict):
            raise TypeError("documentObject must be a dict.")
        return documentObject.get("name")

    @staticmethod
    def Relationships(documentObject):
        if not isinstance(documentObject, dict):
            raise TypeError("documentObject must be a dict.")
        rels = documentObject.get("relationships", {})
        if not isinstance(rels, dict):
            raise KeyError("documentObject['relationships'] must be a dict.")
        return rels

    @staticmethod
    def SetRelationship(documentObject, relationshipName, linkedObject=None,
                        linkedObjectUID=None, linkedObjectType=None, *, append=True, avoidDuplicates=True):
        if not isinstance(documentObject, dict):
            raise TypeError("documentObject must be a dict.")
        documentObject.setdefault("relationships", {})
        if not isinstance(documentObject["relationships"], dict):
            raise KeyError("documentObject['relationships'] must be a dict.")
        if not isinstance(relationshipName, str) or not relationshipName.strip():
            raise ValueError("relationshipName must be a non-empty string.")
        resolvedUID = resolvedType = None
        if isinstance(linkedObject, dict):
            for k in ("@id", "id", "UID"):
                v = linkedObject.get(k)
                if isinstance(v, str) and v.strip(): resolvedUID = v; break
            for k in ("@type", "type", "label"):
                v = linkedObject.get(k)
                if isinstance(v, str) and v.strip(): resolvedType = v; break
        resolvedUID = resolvedUID or linkedObjectUID
        resolvedType = resolvedType or linkedObjectType
        if not resolvedUID: raise ValueError("A related element UID is required.")
        if not resolvedType: raise ValueError("A related element type is required.")
        payload = {"@id": resolvedUID, "@type": resolvedType}
        current = documentObject["relationships"].get(relationshipName)
        if not append or not isinstance(current, list):
            documentObject["relationships"][relationshipName] = [payload]
        else:
            if avoidDuplicates and any(isinstance(i,dict) and i.get("@id")==payload["@id"] and i.get("@type")==payload["@type"] for i in current):
                pass
            else:
                current.append(payload)
        return documentObject

    @staticmethod
    def SetScenario(documentObject, *, scenarioObject=None, scenarioUID=None,
                    scenarioType="kpi:Scenario", append=True, avoidDuplicates=True):
        resolvedUID = resolvedType = None
        if isinstance(scenarioObject, dict):
            for k in ("@id", "id", "UID"):
                v = scenarioObject.get(k)
                if isinstance(v, str) and v.strip(): resolvedUID = v; break
            for k in ("@type", "type", "label"):
                v = scenarioObject.get(k)
                if isinstance(v, str) and v.strip(): resolvedType = v; break
        resolvedUID = resolvedUID or scenarioUID
        resolvedType = resolvedType or scenarioType
        if not resolvedUID: raise ValueError("Scenario UID is required.")
        return Document.SetRelationship(documentObject, "kpi:relatedScenario",
            linkedObjectUID=resolvedUID, linkedObjectType=resolvedType,
            append=append, avoidDuplicates=avoidDuplicates)

    @staticmethod
    def UID(documentObject):
        if not isinstance(documentObject, dict):
            raise TypeError("documentObject must be a dict.")
        if "@id" not in documentObject:
            raise KeyError("documentObject is missing '@id'.")
        uid = documentObject["@id"]
        if not isinstance(uid, str) or not uid.strip():
            raise ValueError("documentObject['@id'] must be a non-empty string.")
        return uid


# ══════════════════════════════════════════════════════════════════════════
# EQUIPMENT
# ══════════════════════════════════════════════════════════════════════════
import pandas as pd

class Equipment():

    @staticmethod
    def Constructor(equipmentObjectUID=None, equipmentObjectType=None, name=None):
        if not isinstance(equipmentObjectUID, str) or not equipmentObjectUID.strip():
            raise ValueError("equipmentObjectUID must be a non-empty string.")
        if not isinstance(equipmentObjectType, str) or not equipmentObjectType.strip():
            raise ValueError("equipmentObjectType must be a non-empty string.")
        if name is not None and not isinstance(name, str):
            raise TypeError("name must be a string if provided.")
        obj = {"@id": equipmentObjectUID, "@type": equipmentObjectType, "relationships": {}}
        if isinstance(name, str) and name.strip():
            obj["name"] = name
        return obj

    @staticmethod
    def Name(equipmentObject):
        if not isinstance(equipmentObject, dict):
            raise TypeError("equipmentObject must be a dict.")
        return equipmentObject.get("name")

    @staticmethod
    def Relationships(equipmentObject):
        if not isinstance(equipmentObject, dict):
            raise TypeError("equipmentObject must be a dict.")
        rels = equipmentObject.get("relationships", {})
        if not isinstance(rels, dict):
            raise KeyError("equipmentObject['relationships'] must be a dict.")
        return rels

    @staticmethod
    def SetRelationship(equipmentObject, relationshipName, linkedObject=None,
                        linkedObjectUID=None, linkedObjectType=None, *, append=True, avoidDuplicates=True):
        if not isinstance(equipmentObject, dict):
            raise TypeError("equipmentObject must be a dict.")
        equipmentObject.setdefault("relationships", {})
        if not isinstance(equipmentObject["relationships"], dict):
            raise KeyError("equipmentObject['relationships'] must be a dict.")
        if not isinstance(relationshipName, str) or not relationshipName.strip():
            raise ValueError("relationshipName must be a non-empty string.")
        resolvedUID = resolvedType = None
        if isinstance(linkedObject, dict):
            for k in ("@id", "id", "UID"):
                v = linkedObject.get(k)
                if isinstance(v, str) and v.strip(): resolvedUID = v; break
            for k in ("@type", "type", "label"):
                v = linkedObject.get(k)
                if isinstance(v, str) and v.strip(): resolvedType = v; break
        resolvedUID = resolvedUID or linkedObjectUID
        resolvedType = resolvedType or linkedObjectType
        if not resolvedUID: raise ValueError("A related element UID is required.")
        if not resolvedType: raise ValueError("A related element type is required.")
        payload = {"@id": resolvedUID, "@type": resolvedType}
        current = equipmentObject["relationships"].get(relationshipName)
        if not append or not isinstance(current, list):
            equipmentObject["relationships"][relationshipName] = [payload]
        else:
            if avoidDuplicates and any(isinstance(i,dict) and i.get("@id")==payload["@id"] and i.get("@type")==payload["@type"] for i in current):
                pass
            else:
                current.append(payload)
        return equipmentObject

    @staticmethod
    def SetFeedingRelationship(equipmentObject, *, linkedObject=None, linkedObjectUID=None,
                               linkedObjectType=None, relationshipName="brick:feeds", append=True, avoidDuplicates=True):
        def _as_list(x):
            if x is None: return []
            return x if isinstance(x, list) else [x]
        linkedObjects = _as_list(linkedObject)
        uids = _as_list(linkedObjectUID)
        types = _as_list(linkedObjectType)
        if not linkedObjects and not uids:
            raise ValueError("Provide at least one linkedObject or linkedObjectUID.")
        if linkedObjects:
            for t in linkedObjects:
                equipmentObject = Equipment.SetRelationship(equipmentObject, relationshipName, linkedObject=t, append=append, avoidDuplicates=avoidDuplicates)
                append = True
        if uids:
            for idx, uid in enumerate(uids):
                ttype = types[idx] if idx < len(types) else (types[-1] if types else None)
                equipmentObject = Equipment.SetRelationship(equipmentObject, relationshipName, linkedObjectUID=uid, linkedObjectType=ttype, append=append, avoidDuplicates=avoidDuplicates)
                append = True
        return equipmentObject

    @staticmethod
    def SetLocationRelationship(equipmentObject, *, linkedObject=None, linkedObjectUID=None,
                                linkedObjectType=None, relationshipName="brick:hasLocation", append=True, avoidDuplicates=True):
        return Equipment.SetRelationship(equipmentObject, relationshipName, linkedObject=linkedObject,
            linkedObjectUID=linkedObjectUID, linkedObjectType=linkedObjectType, append=append, avoidDuplicates=avoidDuplicates)

    @staticmethod
    def SetPartOfRelationship(equipmentObject, *, linkedObject=None, linkedObjectUID=None,
                              linkedObjectType="brick:System", relationshipName="brick:isPartOf", append=True, avoidDuplicates=True):
        return Equipment.SetRelationship(equipmentObject, relationshipName, linkedObject=linkedObject,
            linkedObjectUID=linkedObjectUID, linkedObjectType=linkedObjectType, append=append, avoidDuplicates=avoidDuplicates)

    @staticmethod
    def Type(equipmentObject):
        if not isinstance(equipmentObject, dict):
            raise TypeError("equipmentObject must be a dict.")
        return equipmentObject.get("@type")

    @staticmethod
    def Types():
        return [
            "brick:Equipment","brick:HVAC_Equipment","brick:Electrical_Equipment",
            "brick:Lighting_Equipment","brick:Mechanical_Equipment","brick:Plumbing_Equipment",
            "brick:Fire_Safety_Equipment","brick:Air_Handling_Unit","brick:Fan_Coil_Unit",
            "brick:Variable_Air_Volume_Box","brick:Constant_Air_Volume_Box","brick:Chiller",
            "brick:Boiler","brick:Heat_Exchanger","brick:Cooling_Tower","brick:Heat_Pump",
            "brick:Air_Conditioning_Unit","brick:Dehumidifier","brick:Humidifier",
            "brick:Condensing_Unit","brick:Reheat_Coil","brick:Cooling_Coil","brick:Heating_Coil",
            "brick:Compressor","brick:Economizer","brick:Energy_Recovery_Ventilator",
            "brick:Air_Filter","brick:Air_Damper","brick:Fan","brick:Supply_Fan","brick:Return_Fan",
            "brick:Exhaust_Fan","brick:Relief_Fan","brick:Pump","brick:Chilled_Water_Pump",
            "brick:Condenser_Water_Pump","brick:Hot_Water_Pump","brick:Booster_Pump",
            "brick:Circulation_Pump","brick:Variable_Speed_Pump","brick:Valve",
            "brick:Control_Valve","brick:Mixing_Valve","brick:Isolation_Valve","brick:Meter",
            "brick:Electric_Meter","brick:Thermal_Meter","brick:Water_Meter","brick:Gas_Meter",
            "brick:Energy_Meter","brick:BTU_Meter","brick:Power_Meter","brick:Current_Transformer",
            "brick:Voltage_Transformer","brick:Electrical_Panel","brick:Distribution_Board",
            "brick:Switchboard","brick:Transformer","brick:Inverter","brick:Generator","brick:UPS",
            "brick:Battery","brick:Solar_Panel","brick:Photovoltaic_System","brick:Luminaire",
            "brick:Light_Fixture","brick:Lighting_Controller","brick:Lighting_Panel",
            "brick:Lighting_System","brick:Occupancy_Sensor","brick:Daylight_Sensor",
            "brick:Water_Heater","brick:Hot_Water_Tank","brick:Expansion_Tank",
            "brick:Water_Softener","brick:Heat_Recovery_Unit","brick:Circulator",
            "brick:Pump_Station","brick:Smoke_Detector","brick:Fire_Alarm_Panel",
            "brick:Fire_Sprinkler_System","brick:Fire_Pump","brick:Emergency_Lighting_System",
            "brick:Security_Camera","brick:Access_Control_Panel","brick:Network_Switch",
            "brick:Server","brick:Gateway","brick:Controller","brick:Building_Automation_Controller",
            "brick:Thermostat","brick:Sensor_Module","brick:Actuator_Module",
        ]

    @staticmethod
    def UID(equipmentObject):
        if not isinstance(equipmentObject, dict):
            raise TypeError("equipmentObject must be a dict.")
        if "@id" not in equipmentObject:
            raise KeyError("equipmentObject is missing '@id'.")
        uid = equipmentObject["@id"]
        if not isinstance(uid, str) or not uid.strip():
            raise ValueError("equipmentObject['@id'] must be a non-empty string.")
        return uid


class Inventory:

    @staticmethod
    def Template(savePath=None):
        columns = ["id","name","type","brick:isPartOf System","brick:hasLocation"]
        data = [
            ["ahu1","AHU (below ceiling)","brick:Air_Handling_Unit","heatingSystem","mySpace1"],
            ["ahu2","AHU (below ceiling)","brick:Air_Handling_Unit","heatingSystem","mySpace2"],
            ["fc1","Fan coil","brick:Fan_Coil_Unit","heatingSystem","mySpace1"],
            ["hp1","Heat pump","brick:Packaged_Heat_Pump","heatingSystem","mySpace1"],
            ["hwb1","Hot water boiler","brick:Electric_Boiler","dhwSystem","mySpace2"],
        ]
        df = pd.DataFrame(data, columns=columns)
        if savePath is not None:
            path = savePath if savePath.lower().endswith(".xlsx") else f"{savePath}.xlsx"
            df.to_excel(path, index=False)
        return df

    @staticmethod
    def ToJSONLD(xlsxPath, *, buildingUID=None, sheetNames=None, createSystems=False,
                 systemType="brick:System", locationType="bot:Space", defaultTypeIfMissing=None,
                 columnMap=None, dropEmptyId=True, stripWhitespace=True):
        defaultColumnMap = {"id":"id","name":"name","type":"type",
                            "isPartOf":"brick:isPartOf System","hasLocation":"brick:hasLocation"}
        colMap = {**defaultColumnMap, **(columnMap or {})}

        def norm(x):
            if x is None: return None
            s = str(x)
            return s.strip() if stripWhitespace else s

        try:
            if sheetNames is None:
                sheets = pd.read_excel(xlsxPath, sheet_name=None)
            else:
                sheets = pd.read_excel(xlsxPath, sheet_name=sheetNames)
                if not isinstance(sheets, dict): sheets = {str(sheetNames): sheets}
        except FileNotFoundError:
            raise
        except Exception as exc:
            raise ValueError(f"Failed to read Excel: {exc}")

        jsonldObjects = []
        systemIds = set()

        for sheetName, df in sheets.items():
            if not isinstance(df, pd.DataFrame) or df.empty: continue
            if colMap["id"] not in df.columns:
                raise ValueError(f"Sheet '{sheetName}' missing column: {colMap['id']}")
            for _, row in df.iterrows():
                equipId = norm(row.get(colMap["id"]))
                if (not equipId) and dropEmptyId: continue
                rawType = row.get(colMap["type"]) if colMap["type"] in df.columns else None
                equipType = norm(rawType)
                if not equipType:
                    if defaultTypeIfMissing: equipType = defaultTypeIfMissing
                    else: raise ValueError(f"Row id='{equipId}' has no type.")
                equipName = norm(row.get(colMap["name"])) if colMap["name"] in df.columns else None
                systemVal = norm(row.get(colMap["isPartOf"])) if colMap["isPartOf"] in df.columns else None
                locationVal = norm(row.get(colMap["hasLocation"])) if colMap["hasLocation"] in df.columns else None
                equipObj = Equipment.Constructor(equipmentObjectUID=equipId, equipmentObjectType=equipType, name=equipName)
                if systemVal:
                    Equipment.SetRelationship(equipObj, "brick:isPartOf", linkedObjectUID=systemVal, linkedObjectType=systemType)
                    systemIds.add(systemVal)
                if locationVal:
                    Equipment.SetRelationship(equipObj, "brick:hasLocation", linkedObjectUID=locationVal, linkedObjectType=locationType)
                jsonldObjects.append(equipObj)

        if createSystems and systemIds:
            for sid in sorted(systemIds):
                sysObj = {"@id": sid, "@type": systemType, "name": sid, "relationships": {}}
                if isinstance(buildingUID, str) and buildingUID.strip():
                    Equipment.SetRelationship(sysObj, "brick:feeds", linkedObjectUID=buildingUID, linkedObjectType="bot:Building")
                jsonldObjects.append(sysObj)

        return jsonldObjects


# ══════════════════════════════════════════════════════════════════════════
# KPI_SET
# ══════════════════════════════════════════════════════════════════════════


class KPISet:

    @staticmethod
    def Constructor(kpisetUID, name="None", hasBeginning=None, hasEnd=None):
        if not isinstance(kpisetUID, str) or kpisetUID.strip() == "":
            raise ValueError("kpisetUID cannot be empty.")
        if not isinstance(name, str):
            raise TypeError("name must be a string.")

        def _norm_ts(ts):
            if ts is None: return None
            if not isinstance(ts, str): raise TypeError("Timestamps must be strings or None.")
            if ts.strip() == "" or ts.lower() == "none": return None
            try:
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                return dt.isoformat().replace("+00:00", "Z")
            except Exception:
                raise ValueError(f"Invalid ISO 8601 timestamp: {ts}")

        return {
            "@id": kpisetUID, "name": name, "@type": "btwin:KPISet",
            "relationships": {
                "eko:hasEvaluationTimestep": [{
                    "@type": "time:interval",
                    "time:hasBeginning": _norm_ts(hasBeginning),
                    "time:hasEnd": _norm_ts(hasEnd),
                }],
            },
            "btwin:hasKPIs": {},
        }

    @staticmethod
    def SetAssociatedObject(kpiSet, linkedObject=None, linkedObjectUID=None, linkedObjectType=None):
        return KPISet.SetRelationship(kpiSet, "eko:hasAssociatedObject",
            linkedObject=linkedObject, linkedObjectUID=linkedObjectUID, linkedObjectType=linkedObjectType)

    @staticmethod
    def SetKPI(kpiSet, kpi, overwrite=False):
        if not isinstance(kpiSet, dict): raise TypeError("kpiSet must be a dict.")
        if "btwin:hasKPIs" not in kpiSet: raise KeyError("kpiSet missing 'btwin:hasKPIs'.")
        if not isinstance(kpiSet["btwin:hasKPIs"], dict): raise TypeError("btwin:hasKPIs must be dict.")
        if not isinstance(kpi, dict): raise TypeError("kpi must be a dict.")
        kpiId = kpi.get("@id")
        if not isinstance(kpiId, str) or kpiId.strip() == "":
            raise ValueError("kpi['@id'] must be a non-empty string.")
        if overwrite or kpiId not in kpiSet["btwin:hasKPIs"]:
            kpiSet["btwin:hasKPIs"][kpiId] = kpi
        return kpiSet

    @staticmethod
    def SetKPIsTimestep(kpiSet):
        if not isinstance(kpiSet, dict): raise TypeError("kpiSet must be a dict.")
        rels = kpiSet.get("relationships", {})
        refList = rels.get("eko:hasEvaluationTimestep") if isinstance(rels, dict) else None
        if not (isinstance(refList, list) and refList and isinstance(refList[0], dict)):
            raise ValueError("No valid evaluation timestep in KPISet relationships.")
        kpisContainer = kpiSet.get("btwin:hasKPIs", {})
        kpiIter = list(kpisContainer.values()) if isinstance(kpisContainer, dict) else kpisContainer
        for kpi in kpiIter:
            if isinstance(kpi, dict):
                kpi.setdefault("relationships", {})["eko:hasEvaluationTimestep"] = deepcopy(refList)
        return kpiSet

    @staticmethod
    def SetRelationship(kpiSet, relationshipName, linkedObject=None,
                        linkedObjectUID=None, linkedObjectType=None, append=False):
        if not isinstance(kpiSet, dict): raise TypeError("kpiSet must be a dict.")
        if not isinstance(relationshipName, str) or not relationshipName.strip():
            raise TypeError("relationshipName must be a non-empty string.")
        if "relationships" not in kpiSet or not isinstance(kpiSet["relationships"], dict):
            raise KeyError("kpiSet['relationships'] must exist and be a dict.")
        resolvedUID = resolvedType = None
        if isinstance(linkedObject, dict):
            for k in ("UID", "@id"):
                v = linkedObject.get(k)
                if isinstance(v, str) and v.strip(): resolvedUID = v; break
            for k in ("label", "@type", "type"):
                v = linkedObject.get(k)
                if isinstance(v, str) and v.strip(): resolvedType = v; break
        resolvedUID = resolvedUID or linkedObjectUID
        resolvedType = resolvedType or linkedObjectType
        if not resolvedUID: raise ValueError("A related element UID is required.")
        if not resolvedType: raise ValueError("A related element type is required.")
        payload = {"@id": resolvedUID, "@type": resolvedType}
        if append:
            current = kpiSet["relationships"].get(relationshipName, [])
            if not isinstance(current, list): current = []
            current.append(payload)
            kpiSet["relationships"][relationshipName] = current
        else:
            kpiSet["relationships"][relationshipName] = [payload]
        return kpiSet

    @staticmethod
    def SetScenario(kpiSet, scenarioObject=None, scenarioObjectUID=None, scenarioObjectType="kpi:Scenario"):
        return KPISet.SetRelationship(kpiSet, "kpi:relatedScenario",
            linkedObject=scenarioObject, linkedObjectUID=scenarioObjectUID, linkedObjectType=scenarioObjectType)

    @staticmethod
    def SetTimestep(kpiSet, hasBeginning, hasEnd):
        if not isinstance(kpiSet, dict): raise TypeError("kpiSet must be a dict.")
        def _norm(ts):
            if ts is None or (isinstance(ts, str) and ts.strip().lower() in {"", "none", "null"}):
                return None
            if isinstance(ts, datetime):
                if ts.tzinfo is None: ts = ts.replace(tzinfo=timezone.utc)
                return ts.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
            if isinstance(ts, str):
                s = ts.strip()
                try:
                    if s.endswith("Z"): dt = datetime.fromisoformat(s[:-1]+"+00:00")
                    else: dt = datetime.fromisoformat(s)
                    if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
                    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
                except Exception:
                    raise ValueError(f"Invalid ISO 8601 timestamp: {ts!r}")
            raise TypeError("Timestamps must be str, datetime, or None.")
        fromNorm = _norm(hasBeginning)
        toNorm = _norm(hasEnd)
        kpiSet["relationships"]["eko:hasEvaluationTimestep"][0]["time:hasBeginning"] = fromNorm
        kpiSet["relationships"]["eko:hasEvaluationTimestep"][0]["time:hasEnd"] = toNorm
        return kpiSet

    @staticmethod
    def UID(kpiSet):
        if not isinstance(kpiSet, dict): raise TypeError("kpiSet must be a dict.")
        if "@id" not in kpiSet: raise KeyError("kpiSet missing '@id'.")
        uid = kpiSet["@id"]
        if not isinstance(uid, str) or uid.strip() == "":
            raise ValueError("kpiSet['@id'] must be a non-empty string.")
        return uid


class KPI:

    @staticmethod
    def Constructor(kpiUID, kpiName=None, kpiValue=None, kpiType="eko:KPI",
                    hasBeginning=None, hasEnd=None, kpiUnit=None, kpiClass="eko:KPI",
                    allowNaiveDatetimeAsUTC=True):
        if not isinstance(kpiUID, str) or kpiUID.strip() == "":
            raise ValueError("kpiUID must be a non-empty string.")

        def _norm(ts):
            if ts is None or (isinstance(ts, str) and ts.strip().lower() in {"", "none", "null"}):
                return None
            if isinstance(ts, datetime):
                if ts.tzinfo is None: ts = ts.replace(tzinfo=timezone.utc)
                return ts.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
            if isinstance(ts, str):
                s = ts.strip()
                try:
                    if s.endswith("Z"): dt = datetime.fromisoformat(s[:-1]+"+00:00")
                    else: dt = datetime.fromisoformat(s)
                    if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
                    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
                except Exception:
                    raise ValueError(f"Invalid ISO 8601 timestamp: {ts!r}")
            raise TypeError("Timestamps must be str, datetime, or None.")

        beginISO = _norm(hasBeginning)
        endISO = _norm(hasEnd)
        return {
            "@id": kpiUID, "@type": kpiClass, "name": kpiName,
            "relationships": {
                "eko:hasAssociatedObject": [{"@id": None, "@type": None}],
                "eko:hasEvaluationTimestep": [{"@type": "time:interval",
                    "time:hasBeginning": beginISO, "time:hasEnd": endISO}],
            },
            "nominalValue": {"@type": kpiType, "value": kpiValue, "unit": kpiUnit},
        }

    @staticmethod
    def Name(kpi):
        if not isinstance(kpi, dict): raise TypeError("kpi must be a dict.")
        return kpi.get("name")

    @staticmethod
    def SetTimestep(kpi, hasBeginning=None, hasEnd=None, allowNaiveDatetimeAsUTC=True):
        if not isinstance(kpi, dict): raise TypeError("kpi must be a dict.")
        rel = kpi.setdefault("relationships", {})
        evalSteps = rel.setdefault("eko:hasEvaluationTimestep", [])
        if not evalSteps:
            evalSteps.append({"@type": "time:interval", "time:hasBeginning": None, "time:hasEnd": None})
        interval = evalSteps[0]
        def _norm(ts):
            if ts is None or (isinstance(ts, str) and ts.strip().lower() in {"", "none", "null"}):
                return None
            if isinstance(ts, str):
                s = ts.strip()
                try:
                    if s.endswith("Z"): dt = datetime.fromisoformat(s[:-1]+"+00:00")
                    else: dt = datetime.fromisoformat(s)
                    if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
                    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
                except Exception:
                    raise ValueError(f"Invalid ISO 8601 timestamp: {ts!r}")
            return None
        interval["time:hasBeginning"] = _norm(hasBeginning)
        interval["time:hasEnd"] = _norm(hasEnd)
        return kpi

    @staticmethod
    def Timestep(kpi):
        if not isinstance(kpi, dict): raise TypeError("kpi must be a dict.")
        rel = kpi.get("relationships", {})
        evalSteps = rel.get("eko:hasEvaluationTimestep", [])
        if evalSteps and isinstance(evalSteps, list) and isinstance(evalSteps[0], dict):
            return {"time:hasBeginning": evalSteps[0].get("time:hasBeginning"),
                    "time:hasEnd": evalSteps[0].get("time:hasEnd")}
        return {"time:hasBeginning": None, "time:hasEnd": None}

    @staticmethod
    def UID(kpi):
        if not isinstance(kpi, dict): raise TypeError("kpi must be a dict.")
        if "@id" not in kpi: raise KeyError("KPI missing '@id'.")
        return kpi["@id"]

    @staticmethod
    def Value(kpi):
        if not isinstance(kpi, dict): raise TypeError("kpi must be a dict.")
        return kpi.get("nominalValue", {}).get("value")


# ══════════════════════════════════════════════════════════════════════════
# GRAPH
# ══════════════════════════════════════════════════════════════════════════
"""
BTWIN Graph Module — MCP server edition (patched import)
"""



class NetworkX():

    @staticmethod
    def AddEdgesByObject(nxGraph, object, *, deduplicate=True):
        try:
            import networkx as nx
        except Exception as exc:
            raise ImportError("NetworkX is required.") from exc
        if not hasattr(nxGraph, "add_edge") or not hasattr(nxGraph, "nodes"):
            raise TypeError("nxGraph must be a NetworkX graph instance.")
        if not isinstance(object, dict):
            raise TypeError("object must be a dict.")
        subjectUid = object.get("@id")
        if not isinstance(subjectUid, str) or not subjectUid.strip():
            raise ValueError("obj['@id'] must be a non-empty string.")
        subjectType = object.get("@type")
        if subjectUid not in nxGraph:
            print(f"Error: source node '{subjectUid}' not found in graph.")
            return nxGraph
        relationships = object.get("relationships", {})
        if relationships is None:
            return nxGraph
        if not isinstance(relationships, dict):
            raise ValueError("'relationships' must be a dict.")

        def add_edge_if_present(u, v, rel, attrs):
            if v not in nxGraph:
                return
            if deduplicate and nxGraph.has_edge(u, v):
                try:
                    for _, data in nxGraph.get_edge_data(u, v).items():
                        if isinstance(data, dict) and data.get("type") == rel:
                            return
                except AttributeError:
                    data = nxGraph.get_edge_data(u, v) or {}
                    if isinstance(data, dict) and data.get("type") == rel:
                        return
            nxGraph.add_edge(u, v, **attrs)

        for relName, targets in relationships.items():
            if not isinstance(relName, str) or not relName.strip():
                raise ValueError("Relationship names must be non-empty strings.")
            if targets is None:
                continue
            if not isinstance(targets, list):
                raise ValueError(f"Relationship '{relName}' must map to a list.")
            for target in targets:
                if not isinstance(target, dict):
                    raise ValueError(f"Targets of '{relName}' must be dicts.")
                targetUid = target.get("@id")
                targetType = target.get("@type", "")
                if targetType and "time" in str(targetType):
                    continue
                if not isinstance(targetUid, str) or not targetUid.strip():
                    continue
                edgeAttrs = {"type": relName, "subjectType": subjectType or "", "objectType": targetType or ""}
                if relName not in ["eko:hasEvaluationTimestep"]:
                    add_edge_if_present(subjectUid, targetUid, relName, edgeAttrs)
        return nxGraph

    @staticmethod
    def AddNodeByObject(nxGraph, object, *, upsert=True, applyDefaults=True, extraAttrs=None, keepPSetMetadata=False):
        try:
            import networkx as nx
        except Exception as exc:
            raise ImportError("NetworkX is required.") from exc
        if not hasattr(nxGraph, "nodes") or not hasattr(nxGraph, "add_node"):
            raise TypeError("nxGraph must be a NetworkX graph instance.")
        if not isinstance(object, dict):
            raise TypeError("object must be a dict.")
        uid = object.get("@id")
        if not isinstance(uid, str) or not uid.strip():
            raise ValueError("object['@id'] must be a non-empty string.")
        nodeType = object.get("@type")
        nodeName = object.get("name")

        def is_pset(t):
            return isinstance(t, str) and t.lower().replace("_", ":") == "ifc:ifcpropertyset"

        def flatten_pset_props(obj):
            out = {}
            propList = obj.get("ifc:HasProperties", obj.get("hasProperties", []))
            if isinstance(propList, list):
                for p in propList:
                    if not isinstance(p, dict): continue
                    key = p.get("name")
                    if not key: continue
                    if isinstance(p.get("nominalValue"), dict) and "value" in p["nominalValue"]:
                        val = p["nominalValue"]["value"]
                    elif isinstance(p.get("enumeratedValues"), list):
                        val = [it.get("value") for it in p["enumeratedValues"] if isinstance(it, dict)]
                    else:
                        val = None
                    out[str(key)] = val
            return out

        def extract_kpi_pairs_from_dict(kpis_dict):
            out = {}
            if not isinstance(kpis_dict, dict): return out
            for kpi_id, kpi in kpis_dict.items():
                if not isinstance(kpi, dict): continue
                k_name = kpi.get("name") or kpi.get("@id") or str(kpi_id)
                nv = kpi.get("nominalValue", {})
                val = nv.get("value") if isinstance(nv, dict) else None
                unit = nv.get("unit") if isinstance(nv, dict) else None
                if isinstance(k_name, str) and k_name:
                    out[k_name] = val
                    if unit is not None: out[f"{k_name}_unit"] = unit
            return out

        def get_eval_timestep(obj):
            rel = obj.get("relationships")
            if not isinstance(rel, dict): return None, None
            lst = rel.get("eko:hasEvaluationTimestep")
            if not (isinstance(lst, list) and lst and isinstance(lst[0], dict)): return None, None
            return lst[0].get("time:hasBeginning"), lst[0].get("time:hasEnd")

        def get_associated_object(obj):
            rel = obj.get("relationships")
            if not isinstance(rel, dict): return None, None
            lst = rel.get("eko:hasAssociatedObject")
            if not (isinstance(lst, list) and lst and isinstance(lst[0], dict)): return None, None
            rid = lst[0].get("@id"); rtype = lst[0].get("@type")
            return (rid if isinstance(rid, str) and rid.strip() else None,
                    rtype if isinstance(rtype, str) and rtype.strip() else None)

        attrs = {}
        if applyDefaults:
            defaults = nxGraph.graph.get("node_defaults")
            if defaults is not None:
                if not isinstance(defaults, dict): raise TypeError("node_defaults must be a dict.")
                attrs.update(defaults)

        if is_pset(nodeType) and not keepPSetMetadata:
            attrs = {"id": uid, "type": nodeType}
            if isinstance(nodeName, str) and nodeName.strip(): attrs["name"] = nodeName
            attrs.update(flatten_pset_props(object))
        elif nodeType == "btwin:KPISet":
            attrs["id"] = uid; attrs["type"] = nodeType
            if isinstance(nodeName, str) and nodeName.strip(): attrs["name"] = nodeName
            begin, end = get_eval_timestep(object)
            attrs["hasBeginning"] = begin; attrs["hasEnd"] = end
            assoc_id, assoc_type = get_associated_object(object)
            if assoc_id: attrs["associatedObjectId"] = assoc_id
            if assoc_type: attrs["associatedObjectType"] = assoc_type
            kpi_pairs = extract_kpi_pairs_from_dict(object.get("btwin:hasKPIs", {}))
            attrs.update(kpi_pairs)
            for k, v in object.items():
                if k in {"@id","@type","name","relationships","btwin:hasKPIs"}: continue
                attrs[k] = v
        else:
            attrs["id"] = uid
            if isinstance(nodeType, str) and nodeType.strip(): attrs["type"] = nodeType
            if isinstance(nodeName, str) and nodeName.strip(): attrs["name"] = nodeName
            for k, v in object.items():
                if k in {"@id","@type","name","relationships"}: continue
                if is_pset(nodeType):
                    if keepPSetMetadata or k not in {"ifc:HasProperties","hasProperties"}:
                        attrs[k] = v
                else:
                    attrs[k] = v
            if is_pset(nodeType):
                attrs.update(flatten_pset_props(object))

        if extraAttrs is not None:
            if not isinstance(extraAttrs, dict): raise TypeError("extraAttrs must be a dict.")
            attrs.update(extraAttrs)

        if uid in nxGraph:
            if not upsert: raise ValueError(f"Node '{uid}' already exists and upsert=False.")
            nxGraph.nodes[uid].update(attrs)
        else:
            nxGraph.add_node(uid, **attrs)
        return nxGraph

    @staticmethod
    def ByJSONLD(jsonld=None, *, jsonPath=None, graph=None, graphType="MultiDiGraph",
                 nodeUpsert=True, applyNodeDefaults=True, edgeDeduplicate=True,
                 validateGraph=True, printReport=True, haltOnInvalid=False):
        try:
            import json, networkx as nx
        except Exception as exc:
            raise ImportError("NetworkX is required.") from exc
        if jsonld is None and jsonPath is None:
            raise ValueError("Provide either jsonld or jsonPath.")
        if jsonld is None:
            with Path(jsonPath).open("r", encoding="utf-8") as fh:
                jsonld = json.load(fh)
        graphObjects = jsonld.get("@graph") if isinstance(jsonld, dict) else None
        if not isinstance(graphObjects, list):
            raise ValueError("JSON-LD must contain an '@graph' list.")
        if graph is None:
            graph = NetworkX.Constructor(graphType=graphType)
        for obj in graphObjects:
            if obj is None or not isinstance(obj, dict): continue
            NetworkX.AddNodeByObject(graph, obj, upsert=nodeUpsert, applyDefaults=applyNodeDefaults)
        for obj in graphObjects:
            if obj is None or not isinstance(obj, dict): continue
            NetworkX.AddEdgesByObject(graph, obj, deduplicate=edgeDeduplicate)
        if validateGraph:
            report = NetworkX.Validate(graph, printReport=printReport)
            if haltOnInvalid and not report.get("ok", False):
                raise ValueError("Validation failed.")
        else:
            report = {"ok": True, "invalidNodes": [], "invalidEdges": [],
                      "counts": {"nodesChecked":0,"edgesChecked":0,"invalidNodes":0,"invalidEdges":0},
                      "allowed": {"nodeTypes": set(), "edgeTypes": set()}}
        return graph

    @staticmethod
    def CompactKPISets(nxGraph=None, *, overwriteExisting=True, preferNonNull=True,
                       kpiSetTypeCandidates=("btwin:KPISet",),
                       relCandidates=("eko:hasAssociatedObject","HAS_ASSOCIATED_OBJECT"),
                       relAttrKeys=("type","label","relationship","relation","name"),
                       reservedKeys=("@id","@type","id","type","name","relationships","btwin:hasKPIs"),
                       deleteOrphanKpiSets=False, attachAllIfNoRelMatch=False,
                       includeUnits=True, kpiNamePrefix="", kpiUnitSuffix="__unit",
                       includeTimestep=False, includeAssociatedObject=False,
                       stripForbiddenKeys=True, beginningKey="hasBeginning", endKey="hasEnd"):
        try:
            import networkx as nx
        except Exception as exc:
            raise ImportError("NetworkX is required.") from exc
        if nxGraph is None: raise ValueError("`nxGraph` must be provided.")
        kpiSetTypesCI = {str(t).lower() for t in kpiSetTypeCandidates}
        relCandidatesCI = {str(r).lower() for r in relCandidates}
        reservedSet = set(reservedKeys)
        forbiddenKeys = {beginningKey, endKey, "associatedObjectId", "associatedObjectType"}

        def is_kpiset(nid):
            data = nxGraph.nodes[nid]
            t = (data.get("type") or data.get("@type") or "") if isinstance(data, dict) else ""
            return str(t).lower() in kpiSetTypesCI

        def edge_matches(ed):
            return any(k in ed and str(ed[k]).lower() in relCandidatesCI for k in relAttrKeys) if isinstance(ed, dict) else False

        def extract_kpi_pairs(kpis_dict):
            out = {}
            if not isinstance(kpis_dict, dict): return out
            for _, kpi in kpis_dict.items():
                if not isinstance(kpi, dict): continue
                name = kpi.get("name") or kpi.get("@id")
                if not isinstance(name, str) or not name.strip(): continue
                key = f"{kpiNamePrefix}{name}"
                nv = kpi.get("nominalValue")
                val = nv.get("value") if isinstance(nv, dict) else None
                out[key] = val
                if includeUnits and isinstance(nv, dict) and "unit" in nv:
                    out[f"{key}{kpiUnitSuffix}"] = nv.get("unit")
            return out

        def owner_nodes(ksid):
            owners = set()
            if isinstance(nxGraph, (nx.DiGraph, nx.MultiDiGraph)):
                for _, v, ed in nxGraph.out_edges(ksid, data=True):
                    if edge_matches(ed) or attachAllIfNoRelMatch: owners.add(v)
                for u, _, ed in nxGraph.in_edges(ksid, data=True):
                    if edge_matches(ed) or attachAllIfNoRelMatch: owners.add(u)
            else:
                for u, v, ed in nxGraph.edges(ksid, data=True):
                    other = v if u == ksid else u
                    if edge_matches(ed) or attachAllIfNoRelMatch: owners.add(other)
            return list(owners)

        def attach(ownerData, key, val):
            if key in forbiddenKeys: return False, False
            if key not in ownerData: ownerData[key] = val; return True, False
            if overwriteExisting:
                if preferNonNull and ownerData[key] is None and val is not None: ownerData[key] = val
                elif not preferNonNull: ownerData[key] = val
            return False, True

        kpiSetIds = [n for n in nxGraph.nodes if is_kpiset(n)]
        toDelete = []
        for ksid in kpiSetIds:
            data = nxGraph.nodes[ksid] if isinstance(nxGraph.nodes[ksid], dict) else {}
            owners = owner_nodes(ksid)
            if not owners:
                if deleteOrphanKpiSets: toDelete.append(ksid)
                continue
            kpiPairs = extract_kpi_pairs(data.get("btwin:hasKPIs", {}))
            lightweight = {k: v for k, v in data.items() if k not in reservedSet}
            for ownerId in owners:
                ownerData = nxGraph.nodes[ownerId]
                for k, v in kpiPairs.items(): attach(ownerData, k, v)
                for k, v in lightweight.items(): attach(ownerData, k, v)
                if stripForbiddenKeys:
                    for fk in forbiddenKeys:
                        if fk in ownerData: del ownerData[fk]
            toDelete.append(ksid)
        if toDelete: nxGraph.remove_nodes_from(toDelete)
        return nxGraph

    @staticmethod
    def CompactPSets(nxGraph=None, *, overwriteExisting=True, preferNonNull=True,
                     psetTypeCandidates=("ifc:IfcPropertySet","ifc_IfcPropertySet"),
                     relCandidates=("ifc:HasPropertySets","ifc:HasPropertySet","IFC_HASPROPERTYSET"),
                     relAttrKeys=("type","label","relationship","relation","name"),
                     reservedKeys=("@id","@type","id","type","name","ifc:HasProperties","hasProperties","relationships"),
                     deleteOrphanPSets=False, attachAllIfNoRelMatch=False):
        try:
            import networkx as nx
        except Exception as exc:
            raise ImportError("NetworkX is required.") from exc
        if nxGraph is None: raise ValueError("`nxGraph` must be provided.")
        psetTypesCI = {str(t).lower() for t in psetTypeCandidates}
        relCandidatesCI = {str(r).lower() for r in relCandidates}
        reservedSet = set(reservedKeys)

        def is_pset(nid):
            data = nxGraph.nodes[nid]
            t = (data.get("type") or data.get("@type") or "") if isinstance(data, dict) else ""
            return str(t).lower() in psetTypesCI

        def edge_matches(ed):
            return any(k in ed and str(ed[k]).lower() in relCandidatesCI for k in relAttrKeys) if isinstance(ed, dict) else False

        def owner_nodes(psetId):
            owners = set()
            if isinstance(nxGraph, (nx.DiGraph, nx.MultiDiGraph)):
                for _, v, ed in nxGraph.out_edges(psetId, data=True):
                    if edge_matches(ed) or attachAllIfNoRelMatch: owners.add(v)
                for u, _, ed in nxGraph.in_edges(psetId, data=True):
                    if edge_matches(ed) or attachAllIfNoRelMatch: owners.add(u)
            else:
                for u, v, ed in nxGraph.edges(psetId, data=True):
                    other = v if u == psetId else u
                    if edge_matches(ed) or attachAllIfNoRelMatch: owners.add(other)
            return list(owners)

        psetIds = [n for n in nxGraph.nodes if is_pset(n)]
        toDelete = []
        for psetId in psetIds:
            data = nxGraph.nodes[psetId] if isinstance(nxGraph.nodes[psetId], dict) else {}
            props = {k: v for k, v in data.items() if k not in reservedSet}
            owners = owner_nodes(psetId)
            if not owners:
                if deleteOrphanPSets: toDelete.append(psetId)
                continue
            for ownerId in owners:
                ownerData = nxGraph.nodes[ownerId]
                for k, v in props.items():
                    if k not in ownerData: ownerData[k] = v
                    elif overwriteExisting:
                        if preferNonNull and ownerData[k] is None and v is not None: ownerData[k] = v
                        elif not preferNonNull: ownerData[k] = v
            toDelete.append(psetId)
        if toDelete: nxGraph.remove_nodes_from(toDelete)
        return nxGraph

    @staticmethod
    def Constructor(graphType="MultiDiGraph", *, name=None, graphAttrs=None, nodeDefaults=None, edgeDefaults=None):
        try:
            import networkx as nx
        except Exception as exc:
            raise ImportError("NetworkX is required.") from exc
        if graphType not in {"Graph","DiGraph","MultiGraph","MultiDiGraph"}:
            raise ValueError("graphType must be one of {Graph, DiGraph, MultiGraph, MultiDiGraph}.")
        G = getattr(nx, graphType)()
        if name: G.graph["name"] = name
        if graphAttrs:
            for k, v in graphAttrs.items(): G.graph[k] = v
        if nodeDefaults: G.graph["node_defaults"] = dict(nodeDefaults)
        if edgeDefaults: G.graph["edge_defaults"] = dict(edgeDefaults)
        return G

    @staticmethod
    def IsolatedNodes(nxGraph=None):
        import networkx as nx
        if not isinstance(nxGraph, (nx.Graph, nx.DiGraph, nx.MultiGraph, nx.MultiDiGraph)):
            raise TypeError("Input must be a valid NetworkX graph object.")
        return [node for node, degree in nxGraph.degree() if degree == 0]

    @staticmethod
    def NodeLinkedNodes(nxGraph=None, nodeObjectUID=None, nodeNumber=None, linkedNodesType=None, relationshipName=None):
        import networkx as nx
        if nxGraph is None: raise ValueError("`nxGraph` must be provided.")
        if not isinstance(nxGraph, (nx.Graph, nx.DiGraph, nx.MultiGraph, nx.MultiDiGraph)):
            raise TypeError("`nxGraph` must be a NetworkX graph instance.")
        if nodeNumber is None and nodeObjectUID is None:
            raise ValueError("Provide nodeNumber or nodeObjectUID.")
        if nodeNumber is not None:
            if nodeNumber not in nxGraph: raise KeyError(f"nodeNumber '{nodeNumber}' not found.")
            sourceNode = nodeNumber
        else:
            uidAttrs = ("uid","UID","id","objectUID")
            matches = [nid for nid, data in nxGraph.nodes(data=True)
                       if isinstance(data, dict) and any(data.get(a)==nodeObjectUID for a in uidAttrs)]
            if not matches: raise ValueError(f"No node matches nodeObjectUID '{nodeObjectUID}'.")
            if len(matches) > 1: raise ValueError(f"Multiple nodes match: {matches}")
            sourceNode = matches[0]

        relAttrs = ("relationship","relation","label","type","name")
        nodeTypeAttrs = ("label","type","node_type")

        def edge_matches(data):
            if relationshipName is None: return True
            if not isinstance(data, dict): return False
            return any(data.get(a) == relationshipName for a in relAttrs)

        def node_type_matches(nid):
            if linkedNodesType is None: return True
            nd = nxGraph.nodes[nid]
            return isinstance(nd, dict) and any(nd.get(a) == linkedNodesType for a in nodeTypeAttrs)

        results = []
        if isinstance(nxGraph, (nx.DiGraph, nx.MultiDiGraph)):
            for _, v, data in nxGraph.out_edges(sourceNode, data=True):
                if edge_matches(data) and node_type_matches(v): results.append(v)
            for u, _, data in nxGraph.in_edges(sourceNode, data=True):
                if edge_matches(data) and node_type_matches(u): results.append(u)
        else:
            for u, v, data in nxGraph.edges(sourceNode, data=True):
                other = v if u == sourceNode else u
                if edge_matches(data) and node_type_matches(other): results.append(other)
        seen = set(); dedup = []
        for n in results:
            if n not in seen: seen.add(n); dedup.append(n)
        return dedup

    @staticmethod
    def SubgraphByObjectTypes(nxGraph=None, objectTypes=None, *, typeAttr="type", keepIsolates=True):
        try:
            import networkx as nx
        except Exception as exc:
            raise ImportError("NetworkX is required.") from exc
        if nxGraph is None or not hasattr(nxGraph, "nodes"):
            raise TypeError("nxGraph must be a valid NetworkX graph instance.")
        if objectTypes is None: raise ValueError("objectTypes must be provided.")
        objectTypeSet = {t for t in objectTypes if isinstance(t, str) and t.strip()}
        if not objectTypeSet: raise ValueError("objectTypes must contain at least one non-empty string.")
        keepNodes = [n for n, data in nxGraph.nodes(data=True)
                     if isinstance(data, dict) and data.get(typeAttr) in objectTypeSet]
        if not keepNodes:
            G_empty = nxGraph.__class__()
            if hasattr(nxGraph, "graph"): G_empty.graph.update(nxGraph.graph)
            return G_empty
        subGraph = nxGraph.subgraph(keepNodes).copy()
        if not keepIsolates:
            subGraph.remove_nodes_from(list(nx.isolates(subGraph)))
        return subGraph

    @staticmethod
    def SubgraphByObjectUID(nxGraph=None, objectUID=None, nodeDegree=2):
        import networkx as nx
        if nxGraph is None or objectUID is None:
            raise ValueError("Both nxGraph and objectUID must be provided.")
        if objectUID in nxGraph:
            sourceNode = objectUID
        else:
            candidates = [nid for nid, data in nxGraph.nodes(data=True)
                          if isinstance(data, dict) and (data.get("UID")==objectUID or data.get("id")==objectUID)]
            if not candidates: raise ValueError(f"No node found for UID/id='{objectUID}'.")
            if len(candidates) > 1: raise ValueError(f"Multiple nodes found: {candidates}")
            sourceNode = candidates[0]
        nodesWithinDegree = nx.single_source_shortest_path_length(nxGraph, source=sourceNode, cutoff=nodeDegree).keys()
        return nxGraph.subgraph(nodesWithinDegree).copy()

    @staticmethod
    def ToJSON(nxGraph=None, savePath=None, *, indent=2, sortKeys=True, ensureAscii=False):
        try:
            import json, networkx as nx
        except Exception as exc:
            raise ImportError("networkx and json are required.") from exc
        if nxGraph is None or not hasattr(nxGraph, "nodes"):
            raise TypeError("nxGraph must be a valid NetworkX graph instance.")
        data = nx.node_link_data(nxGraph)
        jsonData = json.dumps(data, indent=indent, sort_keys=sortKeys, ensure_ascii=ensureAscii)
        if savePath:
            outPath = Path(savePath)
            if outPath.suffix.lower() != ".json": outPath = outPath.with_suffix(".json")
            outPath.write_text(jsonData, encoding="utf-8")
        return jsonData

    @staticmethod
    def Validate(nxGraph, *, schemaProvider=None, nodeTypeAttr="type", edgeTypeAttr="type", printReport=True):
        try:
            import networkx as nx
        except Exception as exc:
            raise ImportError("NetworkX is required.") from exc
        if not hasattr(nxGraph, "nodes") or not hasattr(nxGraph, "edges"):
            raise TypeError("nxGraph must be a NetworkX graph instance.")
        provider = schemaProvider or Schema
        relNames = list((provider.RelationshipNames() or {}).keys()) if hasattr(provider, "RelationshipNames") else []
        allowedNodeTypes = set((provider.Types() or {}).keys())
        allowedEdgeTypes = set(relNames)
        invalidNodes, invalidEdges = [], []
        nodesChecked = edgesChecked = 0
        for nodeId, data in nxGraph.nodes(data=True):
            nodesChecked += 1
            foundType = data.get(nodeTypeAttr)
            if not isinstance(foundType, str) or not foundType.strip():
                invalidNodes.append({"id": nodeId, "foundType": foundType, "reason": f"Missing/invalid '{nodeTypeAttr}'"})
            elif foundType not in allowedNodeTypes:
                invalidNodes.append({"id": nodeId, "foundType": foundType, "reason": "Type not in schema"})
        isMulti = hasattr(nxGraph, "is_multigraph") and nxGraph.is_multigraph()
        if isMulti:
            for u, v, k, data in nxGraph.edges(keys=True, data=True):
                edgesChecked += 1
                foundType = data.get(edgeTypeAttr)
                if not isinstance(foundType, str) or not foundType.strip():
                    invalidEdges.append({"u":u,"v":v,"key":k,"foundType":foundType,"reason":f"Missing/invalid '{edgeTypeAttr}'"})
                elif foundType not in allowedEdgeTypes:
                    invalidEdges.append({"u":u,"v":v,"key":k,"foundType":foundType,"reason":"Edge type not in schema"})
        else:
            for u, v, data in nxGraph.edges(data=True):
                edgesChecked += 1
                foundType = data.get(edgeTypeAttr)
                if not isinstance(foundType, str) or not foundType.strip():
                    invalidEdges.append({"u":u,"v":v,"key":None,"foundType":foundType,"reason":f"Missing/invalid '{edgeTypeAttr}'"})
                elif foundType not in allowedEdgeTypes:
                    invalidEdges.append({"u":u,"v":v,"key":None,"foundType":foundType,"reason":"Edge type not in schema"})
        report = {
            "ok": not invalidNodes and not invalidEdges,
            "invalidNodes": invalidNodes, "invalidEdges": invalidEdges,
            "counts": {"nodesChecked":nodesChecked,"edgesChecked":edgesChecked,
                       "invalidNodes":len(invalidNodes),"invalidEdges":len(invalidEdges)},
            "allowed": {"nodeTypes": allowedNodeTypes, "edgeTypes": allowedEdgeTypes},
        }
        if printReport:
            if report["ok"]: print("✓ NetworkX validation passed.")
            else: print(f"✖ Validation failed. {len(invalidNodes)} invalid nodes, {len(invalidEdges)} invalid edges.")
        return report


class RDF():

    @staticmethod
    def ByJSONLD(jsonld=None, savePath=None, *, strict=True):
        try:
            from rdflib import Graph as RDFGraph, Namespace, URIRef
            from rdflib.namespace import RDF
        except Exception as exc:
            raise ImportError("rdflib is required. Install with `pip install rdflib`.") from exc

        def split_curie(curie):
            if not isinstance(curie, str) or ":" not in curie:
                raise ValueError(f"Invalid CURIE: {curie!r}")
            p, l = curie.split(":", 1)
            if not p or not l: raise ValueError(f"Invalid CURIE: {curie!r}")
            return p, l

        if not isinstance(jsonld, dict):
            raise ValueError("jsonld must be a dict.")
        context = jsonld.get("@context")
        graphNodes = jsonld.get("@graph")
        if context is None or graphNodes is None:
            raise ValueError("jsonld must contain '@context' and '@graph'.")

        rdfGraph = RDFGraph()
        namespaces = {}
        for prefix, baseIri in context.items():
            if not isinstance(prefix, str) or not isinstance(baseIri, str): continue
            ns = Namespace(baseIri if baseIri.endswith(("#","/",":")) else baseIri+"#")
            namespaces[prefix] = ns
            rdfGraph.bind(prefix, ns)

        for obj in graphNodes:
            if not isinstance(obj, dict): continue
            subjId = obj.get("@id")
            if not isinstance(subjId, str) or not subjId.strip():
                if strict: raise ValueError("Node missing '@id'.")
                continue
            subj = URIRef(subjId)
            typesVal = obj.get("@type", [])
            typesList = typesVal if isinstance(typesVal, list) else ([typesVal] if typesVal else [])
            for t in typesList:
                if not isinstance(t, str): continue
                try: pref, local = split_curie(t)
                except ValueError as e:
                    if strict: raise
                    continue
                if pref in namespaces:
                    rdfGraph.add((subj, RDF.type, namespaces[pref][local]))

        for obj in graphNodes:
            if not isinstance(obj, dict): continue
            subjId = obj.get("@id")
            if not isinstance(subjId, str) or not subjId.strip(): continue
            subj = URIRef(subjId)
            rels = obj.get("relationships")
            if not isinstance(rels, dict): continue
            for predCurie, targets in rels.items():
                if not isinstance(predCurie, str): continue
                try: pfx, local = split_curie(predCurie)
                except ValueError as e:
                    if strict: raise
                    continue
                if pfx not in namespaces: continue
                if not isinstance(targets, list): continue
                for tgt in targets:
                    if not isinstance(tgt, dict): continue
                    tgtId = tgt.get("@id")
                    if isinstance(tgtId, str) and tgtId.strip():
                        rdfGraph.add((subj, namespaces[pfx][local], URIRef(tgtId)))

        turtleText = rdfGraph.serialize(format="turtle")
        if savePath:
            outPath = Path(savePath)
            if outPath.suffix.lower() != ".ttl": outPath = outPath.with_suffix(".ttl")
            outPath.write_text(turtleText, encoding="utf-8")
        return rdfGraph, turtleText


# ══════════════════════════════════════════════════════════════════════════
# PLOT
# ══════════════════════════════════════════════════════════════════════════

class Color():
    @staticmethod
    def Dark(): return 'rgb(89,89,89)'
    @staticmethod
    def Light(): return 'rgb(237,237,237)'
    @staticmethod
    def Orange(): return 'rgb(250,160,120)'
    @staticmethod
    def Purple(): return 'rgb(160,30,120)'
    @staticmethod
    def Red(): return 'rgb(230,80,110)'
    @staticmethod
    def Sunsetdark():
        import plotly.express as px
        from matplotlib.colors import LinearSegmentedColormap
        sunsetdarkColors=[tuple(int(n)/255 for n in c.strip("rgb()").split(",")) for c in px.colors.sequential.Sunsetdark]
        return LinearSegmentedColormap.from_list("Sunsetdark", sunsetdarkColors)

class GraphPlot():
    @staticmethod
    def NetworkXByMatplotlib(nxGraph=None, *, showNodeLabels=True, showEdgeLabels=False,
        nodeColorMap="turbo", nodeSize=50, nodeOpacity=1.0, edgeColorMap="turbo",
        edgeWidth=1.0, savePath=None, figsize=(10,10), showLegend=True,
        layout="spring", layoutSeed=42, dpi=300):
        try:
            import re, matplotlib as mpl, matplotlib.pyplot as plt, networkx as nx
        except Exception as exc:
            raise ImportError("Requires matplotlib and networkx.") from exc
        if nxGraph is None or not hasattr(nxGraph, "nodes"):
            raise ValueError("`nxGraph` must be a valid NetworkX graph instance.")
        layouts = {"spring": lambda: nx.spring_layout(nxGraph, seed=layoutSeed),
                   "kamada_kawai": lambda: nx.kamada_kawai_layout(nxGraph),
                   "circular": lambda: nx.circular_layout(nxGraph),
                   "random": lambda: nx.random_layout(nxGraph, seed=layoutSeed),
                   "shell": lambda: nx.shell_layout(nxGraph),
                   "spectral": lambda: nx.spectral_layout(nxGraph)}
        if layout not in layouts: raise ValueError(f"Unsupported layout '{layout}'.")
        pos = layouts[layout]()
        def node_group(n, data):
            return str(data.get("label") or data.get("type") or data.get("@type") or "Unknown") if isinstance(data, dict) else "Unknown"
        nodeList = list(nxGraph.nodes())
        nodeGroupsOrdered = [node_group(n, nxGraph.nodes[n]) for n in nodeList]
        uniqueNodeGroups = sorted(set(nodeGroupsOrdered))
        nodeCmap = mpl.colormaps[nodeColorMap].resampled(max(len(uniqueNodeGroups),1))
        nodePalette = {g: nodeCmap(i) for i, g in enumerate(uniqueNodeGroups)}
        nodeColors = [nodePalette[g] for g in nodeGroupsOrdered]
        def edge_lbl(edata):
            return str(edata.get("label") or edata.get("type") or edata.get("relationship") or edata.get("name") or "Unknown") if isinstance(edata, dict) else "Unknown"
        edgeList = list(nxGraph.edges())
        edgeLabelAttr = {(u,v): edge_lbl(nxGraph.get_edge_data(u,v)) for u,v in edgeList}
        uniqueEdgeGroups = sorted(set(edgeLabelAttr.values()))
        edgeCmap = mpl.colormaps[edgeColorMap].resampled(max(len(uniqueEdgeGroups),1))
        edgePalette = {g: edgeCmap(i) for i, g in enumerate(uniqueEdgeGroups)}
        edgeColors = [edgePalette[edgeLabelAttr[(u,v)]] for u,v in edgeList]
        fig, ax = plt.subplots(figsize=figsize, dpi=dpi)
        ax.set_axis_off()
        nx.draw_networkx_nodes(nxGraph, pos, nodelist=nodeList, node_color=nodeColors, node_size=nodeSize, alpha=nodeOpacity, ax=ax)
        nx.draw_networkx_edges(nxGraph, pos, edgelist=edgeList, edge_color=edgeColors, width=edgeWidth, ax=ax)
        if showNodeLabels:
            labels = {n: str(n) for n in nxGraph.nodes()}
            nx.draw_networkx_labels(nxGraph, pos, labels=labels, font_size=10, ax=ax)
        if showEdgeLabels:
            nx.draw_networkx_edge_labels(nxGraph, pos, edge_labels=edgeLabelAttr, font_size=8, ax=ax)
        if showLegend:
            import matplotlib.lines as mlines
            handles = ([mlines.Line2D([],[],marker='o',linestyle='None',markersize=8,label=g,color=nodePalette[g]) for g in uniqueNodeGroups] +
                       [mlines.Line2D([],[],marker='_',linestyle='None',markersize=12,label=g,color=edgePalette[g]) for g in uniqueEdgeGroups])
            ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.02,1), borderaxespad=0., frameon=True)
        if savePath:
            fig.savefig(savePath, format="png", dpi=dpi, bbox_inches="tight")
        print(f"Drawn graph: {nxGraph.number_of_nodes()} nodes, {nxGraph.number_of_edges()} edges.")
        if mpl.get_backend().lower() != "agg":
            plt.show()
        return fig, ax

    @staticmethod
    def NetworkXByPlotly(nxGraph=None, *, showNodeLabels=True, showEdgeLabels=False,
        nodeColorMap="Turbo", nodeSize=12, nodeOpacity=1.0, edgeColorMap="Turbo",
        edgeWidth=1.0, savePath=None, figsize=(1000,800), showLegend=True,
        layout="spring", layoutSeed=42, legendOutside=True):
        try:
            import networkx as nx, plotly.graph_objects as go
            from plotly.colors import sample_colorscale
        except Exception as exc:
            raise ImportError("Requires plotly and networkx.") from exc
        if nxGraph is None or not hasattr(nxGraph, "nodes"):
            raise ValueError("`nxGraph` must be a valid NetworkX graph instance.")
        layouts = {"spring": lambda: nx.spring_layout(nxGraph, seed=layoutSeed),
                   "kamada_kawai": lambda: nx.kamada_kawai_layout(nxGraph),
                   "circular": lambda: nx.circular_layout(nxGraph),
                   "random": lambda: nx.random_layout(nxGraph, seed=layoutSeed),
                   "shell": lambda: nx.shell_layout(nxGraph),
                   "spectral": lambda: nx.spectral_layout(nxGraph)}
        if layout not in layouts: raise ValueError(f"Unsupported layout '{layout}'.")
        pos = layouts[layout]()
        def node_group(data):
            return str(data.get("label") or data.get("type") or data.get("@type") or "Unknown") if isinstance(data, dict) else "Unknown"
        def edge_lbl(edata):
            return str(edata.get("label") or edata.get("type") or edata.get("relationship") or "Unknown") if isinstance(edata, dict) else "Unknown"
        nodeList = list(nxGraph.nodes())
        nodeGroupsOrdered = [node_group(nxGraph.nodes[n]) for n in nodeList]
        uniqueNodeGroups = sorted(set(nodeGroupsOrdered)) or ["Unknown"]
        fracs = [i/(max(len(uniqueNodeGroups)-1,1)) for i in range(len(uniqueNodeGroups))]
        nodePalette = {g: sample_colorscale(nodeColorMap, fracs)[i] for i, g in enumerate(uniqueNodeGroups)}
        edgeList = list(nxGraph.edges())
        edgeGroupsOrdered = [edge_lbl(nxGraph.get_edge_data(u,v)) for u,v in edgeList]
        uniqueEdgeGroups = sorted(set(edgeGroupsOrdered)) or ["Unknown"]
        efracs = [i/(max(len(uniqueEdgeGroups)-1,1)) for i in range(len(uniqueEdgeGroups))]
        edgePalette = {g: sample_colorscale(edgeColorMap, efracs)[i] for i, g in enumerate(uniqueEdgeGroups)}
        fig = go.Figure()
        edgesByGroup = {g: [] for g in uniqueEdgeGroups}
        for (u,v), g in zip(edgeList, edgeGroupsOrdered):
            x0,y0=pos[u]; x1,y1=pos[v]; edgesByGroup[g].append((x0,y0,x1,y1))
        for g, segs in edgesByGroup.items():
            if not segs: continue
            xs,ys=[],[]
            for x0,y0,x1,y1 in segs: xs+=[x0,x1,None]; ys+=[y0,y1,None]
            fig.add_trace(go.Scatter(x=xs,y=ys,mode="lines",line=dict(color=edgePalette[g],width=edgeWidth),hoverinfo="skip",name=f"Edge:{g}",showlegend=showLegend))
        nodesByGroup = {g: [] for g in uniqueNodeGroups}
        for n, g in zip(nodeList, nodeGroupsOrdered):
            x,y=pos[n]; nodesByGroup[g].append((n,x,y))
        for g, items in nodesByGroup.items():
            if not items: continue
            xs,ys,texts,hovers=[],[],[],[]
            for n,x,y in items:
                xs.append(x); ys.append(y)
                data = nxGraph.nodes[n]
                texts.append(str(n) if showNodeLabels else "")
                hname = data.get("name",n) if isinstance(data,dict) else n
                hovers.append(f"<b>{hname}</b><br>id: {n}")
            fig.add_trace(go.Scatter(x=xs,y=ys,mode="markers+text" if showNodeLabels else "markers",
                text=texts,textposition="top center",
                marker=dict(size=nodeSize,color=nodePalette[g],opacity=nodeOpacity),
                hovertext=hovers,hoverinfo="text",name=f"Node:{g}",showlegend=showLegend))
        fig.update_layout(width=figsize[0],height=figsize[1],template="plotly_white",
            xaxis=dict(visible=False),yaxis=dict(visible=False),
            margin=dict(l=20,r=220 if (showLegend and legendOutside) else 20,t=20,b=20),
            legend=dict(x=1.02 if legendOutside else 0.01,y=1.0,xanchor="left",yanchor="top",
                bgcolor="rgba(255,255,255,0.7)",bordercolor="rgba(0,0,0,0.15)",borderwidth=1))
        fig.update_yaxes(scaleanchor="x",scaleratio=1)
        if savePath:
            if str(savePath).lower().endswith(".html"): fig.write_html(savePath, include_plotlyjs="cdn")
            else:
                try: fig.write_image(savePath, scale=2)
                except Exception as e: print(f"Warning: could not save image ({e}).")
        return fig


# ══════════════════════════════════════════════════════════════════════════
# HIERARCHY BUILDER
# ══════════════════════════════════════════════════════════════════════════

_HIER_PARENT_REL = {
    "bot:Site":"bot:hasBuilding","bot:Building":"bot:hasStorey",
    "bot:Storey":"bot:hasSpace","bot:Space":"brick:hasLocation",
}

def _hierarchy_flatten(node, parent=None, parentType=None, objects=None):
    if objects is None: objects = []
    uid  = node.get("id") or node.get("@id")
    typ  = node.get("type") or node.get("@type")
    name = node.get("name")
    if not uid or not typ:
        raise ValueError(f"Each hierarchy node must have 'id' and 'type'. Got: {node}")
    obj = {"@id": uid, "@type": typ, "relationships": {}}
    if name: obj["name"] = name
    for k, v in node.items():
        if k not in ("id","@id","type","@type","name","children","relationships"):
            obj[k] = v
    if isinstance(node.get("relationships"), dict):
        obj["relationships"].update(node["relationships"])
    if parent and parentType:
        rel = _HIER_PARENT_REL.get(parentType, "brick:hasLocation")
        obj["relationships"].setdefault(rel, [])
        if not any(t.get("@id") == parent for t in obj["relationships"][rel]):
            obj["relationships"][rel].append({"@id": parent, "@type": parentType})
    objects.append(obj)
    for child in node.get("children", []):
        _hierarchy_flatten(child, parent=uid, parentType=typ, objects=objects)
    return objects

def _hierarchy_to_nested(jsonld):
    nodes = {o["@id"]: dict(o) for o in jsonld.get("@graph",[]) if isinstance(o,dict) and "@id" in o}
    child_of = {}
    for uid, node in nodes.items():
        for rel, targets in (node.get("relationships") or {}).items():
            if not isinstance(targets, list): continue
            for t in targets:
                tid = t.get("@id") if isinstance(t,dict) else None
                if tid and tid in nodes and uid not in child_of:
                    child_of[uid] = tid
    def build(uid):
        n = nodes[uid]
        d = {k: v for k,v in {"id":uid,"type":n.get("@type"),"name":n.get("name")}.items() if v}
        children = [build(c) for c,p in child_of.items() if p==uid]
        if children: d["children"] = children
        return d
    roots = [uid for uid in nodes if uid not in child_of]
    return build(roots[0]) if len(roots)==1 else [build(r) for r in roots]

def _hierarchy_validate(jsonld):
    nodes = {o["@id"]:o for o in jsonld.get("@graph",[]) if isinstance(o,dict) and "@id" in o}
    parent_of = {}
    for uid, node in nodes.items():
        for rel, targets in (node.get("relationships") or {}).items():
            if not isinstance(targets,list): continue
            for t in targets:
                tid = t.get("@id") if isinstance(t,dict) else None
                if tid and tid in nodes and uid not in parent_of:
                    parent_of[uid] = tid
    errors = []
    for start in nodes:
        visited, cur = set(), start
        while cur in parent_of:
            if cur in visited: errors.append(f"Cycle at '{start}' through '{cur}'"); break
            visited.add(cur); cur = parent_of[cur]
    return {"ok": not errors, "errors": errors, "nodeCount": len(nodes)}


# ══════════════════════════════════════════════════════════════════════════
# GRAPH QUERY HELPERS
# ══════════════════════════════════════════════════════════════════════════

def _gq_nodes(G, filters):
    import re as _re
    results = []
    for nid, data in G.nodes(data=True):
        if not isinstance(data,dict): continue
        if "type" in filters and data.get("type") != filters["type"]: continue
        if "nameContains" in filters:
            if not _re.search(filters["nameContains"], str(data.get("name","")), _re.IGNORECASE): continue
        ok = True
        for k,v in filters.items():
            if k in ("type","nameContains"): continue
            if data.get(k) != v: ok=False; break
        if ok: results.append({"id":nid,"type":data.get("type"),"name":data.get("name")})
    return results

def _gq_neighbors(G, uid, depth=1, nodeType=None):
    import networkx as nx
    if uid not in G: raise ValueError(f"Node '{uid}' not in graph.")
    nearby = nx.single_source_shortest_path_length(G, uid, cutoff=depth)
    out = []
    for nid, d in nearby.items():
        if nid==uid: continue
        data = G.nodes[nid]
        if nodeType and isinstance(data,dict) and data.get("type")!=nodeType: continue
        out.append({"id":nid,"depth":d,"type":data.get("type") if isinstance(data,dict) else None,
                    "name":data.get("name") if isinstance(data,dict) else None})
    return out

def _gq_path(G, src, tgt):
    import networkx as nx
    try:
        p = nx.shortest_path(G, source=src, target=tgt)
        return {"found":True,"path":p,"length":len(p)-1}
    except nx.NetworkXNoPath: return {"found":False,"path":[],"length":-1}
    except nx.NodeNotFound as e: raise ValueError(str(e))

def _gq_connected(G):
    import networkx as nx
    comps = list(nx.weakly_connected_components(G) if isinstance(G,(nx.DiGraph,nx.MultiDiGraph)) else nx.connected_components(G))
    return [{"component":i,"size":len(c),"nodes":sorted(c)} for i,c in enumerate(sorted(comps,key=len,reverse=True))]

def _gq_attribute(G, attr, val):
    return [{"id":nid,"type":d.get("type"),"name":d.get("name")} for nid,d in G.nodes(data=True)
            if isinstance(d,dict) and d.get(attr)==val]

def _graph_stats(G):
    import networkx as nx
    from collections import Counter
    nt = Counter(d.get("type","?") for _,d in G.nodes(data=True) if isinstance(d,dict))
    et = Counter()
    for *_,d in G.edges(data=True):
        if isinstance(d,dict): et[d.get("type","?")] += 1
    comps = nx.number_weakly_connected_components(G) if isinstance(G,(nx.DiGraph,nx.MultiDiGraph)) else nx.number_connected_components(G)
    isolated = [n for n,deg in G.degree() if deg==0]
    return {"nodes":G.number_of_nodes(),"edges":G.number_of_edges(),
            "nodesByType":dict(nt),"edgesByType":dict(et),
            "density":round(nx.density(G),6),"connectedComponents":comps,"isolatedNodes":isolated}


# ══════════════════════════════════════════════════════════════════════════
# JSON-LD MERGE / DIFF / FILTER
# ══════════════════════════════════════════════════════════════════════════

def _jsonld_merge(graphA, graphB, conflict="keep_last"):
    by_id = {}
    for obj in graphA:
        if isinstance(obj,dict) and "@id" in obj: by_id[obj["@id"]] = dict(obj)
    for obj in graphB:
        if not isinstance(obj,dict) or "@id" not in obj: continue
        uid = obj["@id"]
        if uid in by_id:
            if conflict=="keep_last": by_id[uid]=dict(obj)
            elif conflict=="raise": raise ValueError(f"Duplicate @id: '{uid}'")
        else: by_id[uid]=dict(obj)
    return list(by_id.values())

def _jsonld_diff(graphA, graphB):
    a={o["@id"]:o for o in graphA if isinstance(o,dict) and "@id" in o}
    b={o["@id"]:o for o in graphB if isinstance(o,dict) and "@id" in o}
    added=[uid for uid in b if uid not in a]
    removed=[uid for uid in a if uid not in b]
    changed=[]
    for uid in a:
        if uid not in b: continue
        rA=a[uid].get("relationships",{}) or {}
        rB=b[uid].get("relationships",{}) or {}
        ra={k:rB[k] for k in rB if k not in rA}
        rr={k:rA[k] for k in rA if k not in rB}
        if ra or rr: changed.append({"@id":uid,"relationships":{"added":ra,"removed":rr}})
    return {"added":added,"removed":removed,"changed":changed}

def _jsonld_filter(graph, typeFilter=None, idPattern=None):
    import re as _re
    out=[]
    for obj in graph:
        if not isinstance(obj,dict): continue
        if typeFilter and obj.get("@type")!=typeFilter: continue
        if idPattern and not _re.search(idPattern, obj.get("@id","")): continue
        out.append(obj)
    return out


# ══════════════════════════════════════════════════════════════════════════
# BATCH CREATION
# ══════════════════════════════════════════════════════════════════════════

def _batch_spatial(items):
    out=[]
    for item in items:
        uid=item.get("id") or item.get("uid") or item.get("@id")
        typ=item.get("type") or item.get("@type")
        if not uid or not typ: raise ValueError(f"Need 'id' and 'type': {item}")
        obj=SpatialElement.Constructor(uid,typ,name=item.get("name"))
        loc=item.get("location")
        if loc:
            lid=loc if isinstance(loc,str) else loc.get("id")
            ltyp="bot:Storey" if isinstance(loc,str) else loc.get("type","bot:Storey")
            SpatialElement.SetLocationRelationship(obj,linkedObjectUID=lid,linkedObjectType=ltyp)
        out.append(obj)
    return out

def _batch_equipment(items):
    out=[]
    for item in items:
        uid=item.get("id") or item.get("uid") or item.get("@id")
        typ=item.get("type") or item.get("@type")
        if not uid or not typ: raise ValueError(f"Need 'id' and 'type': {item}")
        obj=Equipment.Constructor(uid,typ,name=item.get("name"))
        loc=item.get("location")
        if loc:
            lid=loc if isinstance(loc,str) else loc.get("id")
            ltyp="bot:Space" if isinstance(loc,str) else loc.get("type","bot:Space")
            Equipment.SetLocationRelationship(obj,linkedObjectUID=lid,linkedObjectType=ltyp)
        po=item.get("partOf")
        if po:
            pid=po if isinstance(po,str) else po.get("id")
            ptyp="brick:System" if isinstance(po,str) else po.get("type","brick:System")
            Equipment.SetPartOfRelationship(obj,linkedObjectUID=pid,linkedObjectType=ptyp)
        feeds=item.get("feeds",[])
        if isinstance(feeds,str): feeds=[feeds]
        for f in feeds:
            fid=f if isinstance(f,str) else f.get("id")
            ftyp="bot:Space" if isinstance(f,str) else f.get("type","bot:Space")
            Equipment.SetFeedingRelationship(obj,linkedObjectUID=fid,linkedObjectType=ftyp)
        out.append(obj)
    return out

def _batch_kpis(kpisetUID,kpisetName,hasBeginning,hasEnd,kpiItems,scenarioUID=None,associatedUID=None,associatedType=None):
    ks=KPISet.Constructor(kpisetUID,name=kpisetName or "None",hasBeginning=hasBeginning,hasEnd=hasEnd)
    if scenarioUID: KPISet.SetScenario(ks,scenarioObjectUID=scenarioUID)
    if associatedUID and associatedType: KPISet.SetAssociatedObject(ks,linkedObjectUID=associatedUID,linkedObjectType=associatedType)
    for item in kpiItems:
        kpi=KPI.Constructor(
            kpiUID=item.get("uid") or item.get("id") or item.get("@id"),
            kpiName=item.get("name"),kpiValue=item.get("value"),kpiUnit=item.get("unit"),
            kpiType=item.get("kpiType","eko:KPI"),kpiClass=item.get("kpiClass","eko:KPI"))
        KPISet.SetKPI(ks,kpi,overwrite=True)
    KPISet.SetKPIsTimestep(ks)
    return ks


# ══════════════════════════════════════════════════════════════════════════
# CSV IMPORT
# ══════════════════════════════════════════════════════════════════════════

def _csv_to_equipment(csvPath,*,buildingUID=None,createSystems=False,
                      systemType="brick:System",locationType="bot:Space",
                      defaultTypeIfMissing=None,encoding="utf-8"):
    import pandas as pd
    df=pd.read_csv(csvPath,encoding=encoding)
    objects=[]; sysIds=set()
    for _,row in df.iterrows():
        uid=str(row.get("id","")).strip()
        if not uid: continue
        typ=str(row.get("type","")).strip() or defaultTypeIfMissing
        if not typ: raise ValueError(f"Row id='{uid}' has no type.")
        name=str(row.get("name","")).strip() or None
        sys_=str(row.get("brick:isPartOf System","")).strip() or None
        loc=str(row.get("brick:hasLocation","")).strip() or None
        obj=Equipment.Constructor(uid,typ,name=name)
        if sys_: Equipment.SetRelationship(obj,"brick:isPartOf",linkedObjectUID=sys_,linkedObjectType=systemType); sysIds.add(sys_)
        if loc: Equipment.SetRelationship(obj,"brick:hasLocation",linkedObjectUID=loc,linkedObjectType=locationType)
        objects.append(obj)
    if createSystems:
        for sid in sorted(sysIds):
            s={"@id":sid,"@type":systemType,"name":sid,"relationships":{}}
            if buildingUID: Equipment.SetRelationship(s,"brick:feeds",linkedObjectUID=buildingUID,linkedObjectType="bot:Building")
            objects.append(s)
    return objects

def _csv_to_observations(csvPath,sqlitePath,tableName,*,ifExists="append",encoding="utf-8"):
    import pandas as pd, sqlite3 as _sq
    df=pd.read_csv(csvPath,encoding=encoding)
    rename={}
    for col in df.columns:
        cl=col.lower().strip()
        if cl in ("sensor","sosa:madebysensor"): rename[col]="sosa:madeBySensor"
        elif cl in ("property","observedproperty","sosa:observedproperty"): rename[col]="sosa:ObservedProperty"
        elif cl in ("unit","units"): rename[col]="Unit"
        elif cl in ("value","val"): rename[col]="Value"
        elif cl in ("timestamp","time","datetime"): rename[col]="Timestamp"
    df.rename(columns=rename,inplace=True)
    conn=_sq.connect(sqlitePath)
    try: df.to_sql(tableName,conn,if_exists=ifExists,index=False); conn.commit()
    finally: conn.close()
    return {"written":len(df),"sqlitePath":sqlitePath,"tableName":tableName}


# ══════════════════════════════════════════════════════════════════════════
# OBSERVATION WRITE
# ══════════════════════════════════════════════════════════════════════════

def _observation_write(sqlitePath,tableName,observations,*,ifExists="append"):
    import pandas as pd, sqlite3 as _sq
    df=pd.DataFrame(observations)
    conn=_sq.connect(sqlitePath)
    try: df.to_sql(tableName,conn,if_exists=ifExists,index=False); conn.commit()
    finally: conn.close()
    return {"written":len(df),"sqlitePath":sqlitePath,"tableName":tableName}


# ══════════════════════════════════════════════════════════════════════════
# OBSERVATION ANALYTICS
# ══════════════════════════════════════════════════════════════════════════

def _analytics_summary(sqlitePath,tableName,sensor,observedProperty):
    import pandas as pd, sqlite3 as _sq
    conn=_sq.connect(sqlitePath)
    try: df=pd.read_sql_query(f'SELECT Value FROM "{tableName}" WHERE "sosa:madeBySensor"=? AND "sosa:ObservedProperty"=?',conn,params=[sensor,observedProperty])
    finally: conn.close()
    if df.empty: return {"count":0}
    v=df["Value"].dropna()
    return {"count":int(len(v)),"mean":round(float(v.mean()),4),"std":round(float(v.std()),4),
            "min":round(float(v.min()),4),"max":round(float(v.max()),4),
            "p5":round(float(v.quantile(0.05)),4),"p95":round(float(v.quantile(0.95)),4)}

def _analytics_outliers(sqlitePath,tableName,sensor,observedProperty,nSigma=3.0):
    import pandas as pd, sqlite3 as _sq
    conn=_sq.connect(sqlitePath)
    try: df=pd.read_sql_query(f'SELECT Timestamp,Value FROM "{tableName}" WHERE "sosa:madeBySensor"=? AND "sosa:ObservedProperty"=? ORDER BY Timestamp',conn,params=[sensor,observedProperty])
    finally: conn.close()
    if df.empty: return {"outliers":[]}
    mean=df["Value"].mean(); std=df["Value"].std()
    mask=(df["Value"]-mean).abs()>nSigma*std
    return {"outliers":df[mask][["Timestamp","Value"]].to_dict(orient="records"),
            "mean":round(mean,4),"std":round(std,4),"nSigma":nSigma}

def _analytics_resample(sqlitePath,tableName,sensor,observedProperty,freq="1h",fillMethod="ffill"):
    import pandas as pd, sqlite3 as _sq
    conn=_sq.connect(sqlitePath)
    try: df=pd.read_sql_query(f'SELECT Timestamp,Value FROM "{tableName}" WHERE "sosa:madeBySensor"=? AND "sosa:ObservedProperty"=? ORDER BY Timestamp',conn,params=[sensor,observedProperty])
    finally: conn.close()
    if df.empty: return []
    df["Timestamp"]=pd.to_datetime(df["Timestamp"])
    s=df.set_index("Timestamp").resample(freq)["Value"].mean()
    s=s.ffill() if fillMethod=="ffill" else (s.bfill() if fillMethod=="bfill" else s.interpolate())
    out=s.reset_index(); out["Timestamp"]=out["Timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return out.to_dict(orient="records")

def _analytics_compare(sqlitePath,tableName,sensorA,sensorB,observedProperty):
    import pandas as pd, sqlite3 as _sq
    conn=_sq.connect(sqlitePath)
    try:
        qa=f'SELECT Timestamp,Value FROM "{tableName}" WHERE "sosa:madeBySensor"=? AND "sosa:ObservedProperty"=? ORDER BY Timestamp'
        dfA=pd.read_sql_query(qa,conn,params=[sensorA,observedProperty]).set_index("Timestamp").rename(columns={"Value":"A"})
        dfB=pd.read_sql_query(qa,conn,params=[sensorB,observedProperty]).set_index("Timestamp").rename(columns={"Value":"B"})
    finally: conn.close()
    m=dfA.join(dfB,how="inner").dropna()
    if m.empty: return {"correlation":None,"meanDiff":None,"count":0}
    return {"correlation":round(float(m["A"].corr(m["B"])),4),"meanDiff":round(float((m["A"]-m["B"]).mean()),4),
            "count":int(len(m)),"sensorA":sensorA,"sensorB":sensorB}


# ══════════════════════════════════════════════════════════════════════════
# OBJECT CLONE
# ══════════════════════════════════════════════════════════════════════════

def _object_clone(obj,newUID,*,clearRelationships=False):
    c=deepcopy(obj); c["@id"]=newUID
    if clearRelationships: c["relationships"]={}
    return c


# ══════════════════════════════════════════════════════════════════════════
# SPATIAL ADJACENCY
# ══════════════════════════════════════════════════════════════════════════

def _adjacency_from_graph(jsonld):
    result={}
    for obj in jsonld.get("@graph",[]):
        if not isinstance(obj,dict): continue
        uid=obj.get("@id"); typ=obj.get("@type","")
        if "Space" not in str(typ): continue
        rels=obj.get("relationships",{}) or {}
        adj=[{"id":t["@id"],"via":rel} for rel in ("btwin:isAdjacentTo","btwin:hasPassageTo")
             for t in rels.get(rel,[]) if isinstance(t,dict) and t.get("@id")]
        result[uid]=adj
    return result

def _adjacency_set_bulk(objects_map,pairs,relName="btwin:isAdjacentTo"):
    for pair in pairs:
        if isinstance(pair,(list,tuple)): uid1,uid2=pair[0],pair[1]
        else: uid1=pair.get("uid1") or pair.get("id1"); uid2=pair.get("uid2") or pair.get("id2")
        o1=objects_map.get(uid1); o2=objects_map.get(uid2)
        if not o1: raise ValueError(f"Object '{uid1}' not found.")
        if not o2: raise ValueError(f"Object '{uid2}' not found.")
        SpatialElement.SetRelationship(o1,relName,linkedObjectUID=uid2,linkedObjectType=o2.get("@type","bot:Space"),deduplicate=True)
        SpatialElement.SetRelationship(o2,relName,linkedObjectUID=uid1,linkedObjectType=o1.get("@type","bot:Space"),deduplicate=True)
    return list(objects_map.values())

def _adjacency_path(jsonld,startUID,endUID):
    from collections import deque
    graph={}
    for obj in jsonld.get("@graph",[]):
        if not isinstance(obj,dict): continue
        uid=obj.get("@id"); rels=obj.get("relationships",{}) or {}
        for rel in ("btwin:hasPassageTo","btwin:isAdjacentTo"):
            for t in rels.get(rel,[]):
                if isinstance(t,dict) and t.get("@id"):
                    graph.setdefault(uid,set()).add(t["@id"])
    if startUID not in graph: return {"found":False,"path":[],"length":-1}
    q=deque([[startUID]]); vis={startUID}
    while q:
        path=q.popleft(); cur=path[-1]
        if cur==endUID: return {"found":True,"path":path,"length":len(path)-1}
        for nb in graph.get(cur,set()):
            if nb not in vis: vis.add(nb); q.append(path+[nb])
    return {"found":False,"path":[],"length":-1}


# ══════════════════════════════════════════════════════════════════════════
# INPUT COERCION
# ══════════════════════════════════════════════════════════════════════════

def _coerce(args, schema):
    for key, prop in (schema.get("properties") or {}).items():
        if key not in args or args[key] is None: continue
        pt=prop.get("type")
        if pt=="boolean" and isinstance(args[key],str):
            args[key]=args[key].lower() in ("true","1","yes")
        elif pt=="string" and not isinstance(args[key],str):
            args[key]=str(args[key])
        elif pt=="integer" and isinstance(args[key],float):
            args[key]=int(args[key])
    return args


# ══════════════════════════════════════════════════════════════════════════
# SESSION GRAPH CACHE
# ══════════════════════════════════════════════════════════════════════════

import hashlib as _hashlib
_GRAPH_CACHE: dict = {}

def _cached_graph(jsonld, graphType="MultiDiGraph"):
    key = _hashlib.md5(json.dumps(jsonld, sort_keys=True, ensure_ascii=False).encode()).hexdigest() + graphType
    if key not in _GRAPH_CACHE:
        _GRAPH_CACHE[key] = _graph_from_jsonld(jsonld, graphType)
    return _GRAPH_CACHE[key]


BTWIN_REFERENCE = {
    "Schema": [
        {"sig": "Schema.RelationshipNames()", "doc": ""},
        {"sig": "Schema.Types()", "doc": ""},
    ],
    "Serialization": [
        {"sig": "Serialization.IRIs()", "doc": ""},
        {"sig": "Serialization.JSONLODByObjects(objects=None, savePath=None)", "doc": ""},
    ],
    "SpatialElement": [
        {"sig": "SpatialElement.Constructor(spatialElementUID=None, spatialElementType=None, name=None)", "doc": ""},
        {"sig": "SpatialElement.Relationships(spatialElementObject=None)", "doc": ""},
        {"sig": "SpatialElement.SetRelationship(spatialElementObject=None, relationshipName=None, linkedObject=None, linkedObjectUID=None, linkedObjectType=None)", "doc": ""},
        {"sig": "SpatialElement.SetLocationRelationship(spatialElementObject=None, linkedObject=None, linkedObjectUID=None, linkedObjectType=None)", "doc": ""},
        {"sig": "SpatialElement.SetPSetRelationship(spatialElementObject=None, pset=None, psetUID=None)", "doc": ""},
        {"sig": "SpatialElement.Type(spatialElementObject=None)", "doc": ""},
        {"sig": "SpatialElement.UID(spatialElementObject=None)", "doc": ""},
    ],
    "Point": [
        {"sig": "Point.Constructor(pointUID=None, pointType=None, name=None)", "doc": ""},
        {"sig": "Point.Name(pointObject)", "doc": ""},
        {"sig": "Point.Relationships(pointObject)", "doc": ""},
        {"sig": "Point.SetRelationship(pointObject, relationshipName, linkedObject=None, linkedObjectUID=None, linkedObjectType=None)", "doc": ""},
        {"sig": "Point.Types()", "doc": ""},
        {"sig": "Point.UID(pointObject)", "doc": ""},
    ],
    "Observation": [
        {"sig": "Observation.SQLiteByDF(df, sqlitePath, tableName)", "doc": ""},
        {"sig": "Observation.SQLiteQuery(sqlitePath, tableName)", "doc": ""},
        {"sig": "Observation.Template(savePath=None)", "doc": ""},
    ],
    "PropertySet": [
        {"sig": "PropertySet.Constructor(psetUID=None, psetName=None)", "doc": ""},
        {"sig": "PropertySet.Properties(pset=None)", "doc": ""},
        {"sig": "PropertySet.Property(pset=None, propertyName=None)", "doc": ""},
        {"sig": "PropertySet.SetProperties(pset=None, properties=None, overwrite=False)", "doc": ""},
        {"sig": "PropertySet.SetProperty(pset=None, property=None, overwrite=False)", "doc": ""},
        {"sig": "PropertySet.UID(pset=None)", "doc": ""},
    ],
    "Property": [
        {"sig": "Property.Constructor(propertyName=None, propertyValue=None, propertyValues=None, propertyQuantity=None, propertyType='IfcPropertySingleValue', propertyUnit=None)", "doc": ""},
        {"sig": "Property.Value(property=None)", "doc": ""},
        {"sig": "Property.SetValue(property=None, propertyValue=None, propertyType='IfcPropertySingleValue', propertyQuantity=None, propertyUnit=None)", "doc": ""},
        {"sig": "Property.QuantityType(property=None)", "doc": ""},
        {"sig": "Property.Unit(property=None)", "doc": ""},
    ],
    "Scenario": [
        {"sig": "Scenario.Constructor(scenarioUID=None, scenarioType='kpi:Scenario', name=None, description=None)", "doc": ""},
        {"sig": "Scenario.UID(scenarioObject)", "doc": ""},
        {"sig": "Scenario.Name(scenarioObject)", "doc": ""},
        {"sig": "Scenario.Description(scenarioObject)", "doc": ""},
        {"sig": "Scenario.Relationships(scenarioObject)", "doc": ""},
        {"sig": "Scenario.SetRelationship(scenarioObject=None, relationshipName=None, linkedObject=None, linkedObjectUID=None, linkedObjectType=None)", "doc": ""},
    ],
    "Document": [
        {"sig": "Document.Constructor(documentObjectUID=None, name=None)", "doc": ""},
        {"sig": "Document.Name(documentObject)", "doc": ""},
        {"sig": "Document.Relationships(documentObject)", "doc": ""},
        {"sig": "Document.SetRelationship(documentObject, relationshipName, linkedObject=None, linkedObjectUID=None, linkedObjectType=None)", "doc": ""},
        {"sig": "Document.SetScenario(documentObject)", "doc": ""},
        {"sig": "Document.UID(documentObject)", "doc": ""},
    ],
    "Equipment": [
        {"sig": "Equipment.Constructor(equipmentObjectUID=None, equipmentObjectType=None, name=None)", "doc": ""},
        {"sig": "Equipment.Name(equipmentObject)", "doc": ""},
        {"sig": "Equipment.Relationships(equipmentObject)", "doc": ""},
        {"sig": "Equipment.SetRelationship(equipmentObject, relationshipName, linkedObject=None, linkedObjectUID=None, linkedObjectType=None)", "doc": ""},
        {"sig": "Equipment.SetFeedingRelationship(equipmentObject)", "doc": ""},
        {"sig": "Equipment.SetLocationRelationship(equipmentObject)", "doc": ""},
        {"sig": "Equipment.SetPartOfRelationship(equipmentObject)", "doc": ""},
        {"sig": "Equipment.Type(equipmentObject)", "doc": ""},
        {"sig": "Equipment.Types()", "doc": ""},
        {"sig": "Equipment.UID(equipmentObject)", "doc": ""},
    ],
    "Inventory": [
        {"sig": "Inventory.Template(savePath=None)", "doc": ""},
        {"sig": "Inventory.ToJSONLD(xlsxPath)", "doc": ""},
    ],
    "KPISet": [
        {"sig": "KPISet.Constructor(kpisetUID, name='None', hasBeginning=None, hasEnd=None)", "doc": ""},
        {"sig": "KPISet.SetAssociatedObject(kpiSet, linkedObject=None, linkedObjectUID=None, linkedObjectType=None)", "doc": ""},
        {"sig": "KPISet.SetKPI(kpiSet, kpi, overwrite=False)", "doc": ""},
        {"sig": "KPISet.SetKPIsTimestep(kpiSet)", "doc": ""},
        {"sig": "KPISet.SetRelationship(kpiSet, relationshipName, linkedObject=None, linkedObjectUID=None, linkedObjectType=None, append=False)", "doc": ""},
        {"sig": "KPISet.SetScenario(kpiSet, scenarioObject=None, scenarioObjectUID=None, scenarioObjectType='kpi:Scenario')", "doc": ""},
        {"sig": "KPISet.SetTimestep(kpiSet, hasBeginning, hasEnd)", "doc": ""},
        {"sig": "KPISet.UID(kpiSet)", "doc": ""},
    ],
    "KPI": [
        {"sig": "KPI.Constructor(kpiUID, kpiName=None, kpiValue=None, kpiType='eko:KPI', hasBeginning=None, hasEnd=None, kpiUnit=None, kpiClass='eko:KPI', allowNaiveDatetimeAsUTC=True)", "doc": ""},
        {"sig": "KPI.Name(kpi)", "doc": ""},
        {"sig": "KPI.SetTimestep(kpi, hasBeginning=None, hasEnd=None, allowNaiveDatetimeAsUTC=True)", "doc": ""},
        {"sig": "KPI.Timestep(kpi)", "doc": ""},
        {"sig": "KPI.UID(kpi)", "doc": ""},
        {"sig": "KPI.Value(kpi)", "doc": ""},
    ],
    "NetworkX": [
        {"sig": "NetworkX.AddEdgesByObject(nxGraph, object)", "doc": ""},
        {"sig": "NetworkX.AddNodeByObject(nxGraph, object)", "doc": ""},
        {"sig": "NetworkX.ByJSONLD(jsonld=None)", "doc": ""},
        {"sig": "NetworkX.CompactKPISets(nxGraph=None)", "doc": ""},
        {"sig": "NetworkX.CompactPSets(nxGraph=None)", "doc": ""},
        {"sig": "NetworkX.Constructor(graphType='MultiDiGraph')", "doc": ""},
        {"sig": "NetworkX.IsolatedNodes(nxGraph=None)", "doc": ""},
        {"sig": "NetworkX.NodeLinkedNodes(nxGraph=None, nodeObjectUID=None, nodeNumber=None, linkedNodesType=None, relationshipName=None)", "doc": ""},
        {"sig": "NetworkX.SubgraphByObjectTypes(nxGraph=None, objectTypes=None)", "doc": ""},
        {"sig": "NetworkX.SubgraphByObjectUID(nxGraph=None, objectUID=None, nodeDegree=2)", "doc": ""},
        {"sig": "NetworkX.ToJSON(nxGraph=None, savePath=None)", "doc": ""},
        {"sig": "NetworkX.Validate(nxGraph)", "doc": ""},
    ],
    "RDF": [
        {"sig": "RDF.ByJSONLD(jsonld=None, savePath=None)", "doc": ""},
    ],
    "Color": [
        {"sig": "Color.Dark()", "doc": ""},
        {"sig": "Color.Light()", "doc": ""},
        {"sig": "Color.Orange()", "doc": ""},
        {"sig": "Color.Purple()", "doc": ""},
        {"sig": "Color.Red()", "doc": ""},
        {"sig": "Color.Sunsetdark()", "doc": ""},
    ],
    "GraphPlot": [
        {"sig": "GraphPlot.NetworkXByMatplotlib(nxGraph=None)", "doc": ""},
        {"sig": "GraphPlot.NetworkXByPlotly(nxGraph=None)", "doc": ""},
    ],
}



# ══════════════════════════════════════════════════════════════════════════
# MCP WIRING
# ══════════════════════════════════════════════════════════════════════════

import json, os, sys, traceback



PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "btwin", "version": __version__}

# The JSON-RPC channel is the *original* stdout. At startup sys.stdout is
# pointed at stderr, so a stray print() (from user scripts, libraries or a
# timed-out btwin_exec thread) can never corrupt the protocol stream.
_PROTOCOL_OUT = sys.stdout

def _send(obj):
    _PROTOCOL_OUT.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")
    _PROTOCOL_OUT.flush()
def _ok(rid, result): _send({"jsonrpc":"2.0","id":rid,"result":result})
def _err(rid, code, msg): _send({"jsonrpc":"2.0","id":rid,"error":{"code":code,"message":msg}})

# ───────────────────────────────── TOOLS ──────────────────────────────────────

TOOLS = [
  {
    "name": "btwin_exec",
    "description": (
        "Execute a Python script that uses the BTWIN API directly. "
        "All BTWIN classes are pre-imported: SpatialElement, Point, Observation, "
        "PropertySet, Property, Scenario, Document, Equipment, Inventory, "
        "KPISet, KPI, NetworkX, RDF, Serialization, Schema, Plot, "
        "plus helper functions: _hierarchy_flatten, _batch_spatial, "
        "_batch_equipment, _batch_kpis, _csv_to_equipment, _csv_to_observations, "
        "_observation_write, _analytics_summary, _analytics_outliers, "
        "_analytics_resample, _analytics_compare, _adjacency_from_graph, "
        "_adjacency_set_bulk, _adjacency_path, _jsonld_merge, _jsonld_diff, "
        "_jsonld_filter, _object_clone, _gq_nodes, _gq_neighbors, _gq_path, "
        "_gq_connected, _gq_attribute, _graph_stats. "
        "The script must assign its final result to a variable named `result`. "
        "stdout is captured and returned alongside result. "
        "Use btwin_help first to discover available signatures. "
        "Relative file paths are resolved inside the BTWIN working folder "
        "(default: ~/Documents/BTWIN, override with env BTWIN_WORKDIR); "
        "the variable WORKDIR holds its absolute path."
    ),
    "inputSchema": {
      "type": "object",
      "properties": {
        "code": {
          "type": "string",
          "description": "Python script. Must set result = <value>. All BTWIN classes pre-imported."
        },
        "timeout": {
          "type": "integer",
          "description": "Execution timeout in seconds (default 30)."
        }
      },
      "required": ["code"]
    }
  },
  {
    "name": "btwin_help",
    "description": (
        "Search the BTWIN API reference by keyword and return matching function "
        "signatures with docstrings. Use this for progressive disclosure: "
        "call btwin_help(\'space\') to see SpatialElement methods before writing "
        "code, instead of loading all 90 signatures upfront. "
        "detail_level=\'sig\' returns signatures only; "
        "detail_level=\'full\' returns signatures + docstrings."
    ),
    "inputSchema": {
      "type": "object",
      "properties": {
        "query": {
          "type": "string",
          "description": "Keyword to search in module names, function names, and docstrings."
        },
        "detail_level": {
          "type": "string",
          "enum": ["sig", "full"],
          "description": "sig = signatures only (default). full = signatures + docstrings."
        }
      },
      "required": ["query"]
    }
  }
]


# ───────────────────────────── GRAPH HELPERS ─────────────────────────────────

def _graph_from_jsonld(jsonld, graphType="MultiDiGraph"):
    G = NetworkX.Constructor(graphType=graphType)
    for obj in jsonld.get("@graph", []):
        if obj and isinstance(obj, dict):
            NetworkX.AddNodeByObject(G, obj, upsert=True, applyDefaults=False)
    for obj in jsonld.get("@graph", []):
        if obj and isinstance(obj, dict):
            try: NetworkX.AddEdgesByObject(G, obj, deduplicate=True)
            except Exception: pass
    return G

def _graph_summary(G):
    return {"nodes": G.number_of_nodes(), "edges": G.number_of_edges(),
            "nodeList": [str(n) for n in G.nodes()]}

# ─────────────────────────────── DISPATCHER ──────────────────────────────────

def _call_tool(name, args):

    # SpatialElement
    if name == "spatial_element_constructor":
        return SpatialElement.Constructor(spatialElementUID=args["spatialElementUID"],spatialElementType=args["spatialElementType"],name=args.get("name"))
    if name == "spatial_element_uid":
        return {"uid": SpatialElement.UID(spatialElementObject=args["spatialElementObject"])}
    if name == "spatial_element_type":
        return {"type": SpatialElement.Type(spatialElementObject=args["spatialElementObject"])}
    if name == "spatial_element_relationships":
        return SpatialElement.Relationships(spatialElementObject=args["spatialElementObject"])
    if name == "spatial_element_set_relationship":
        return SpatialElement.SetRelationship(spatialElementObject=args["spatialElementObject"],relationshipName=args["relationshipName"],linkedObjectUID=args["linkedObjectUID"],linkedObjectType=args["linkedObjectType"],deduplicate=args.get("deduplicate",True),validate=args.get("validate",False),inPlace=True)
    if name == "spatial_element_set_location":
        return SpatialElement.SetLocationRelationship(spatialElementObject=args["spatialElementObject"],linkedObjectUID=args["linkedObjectUID"],linkedObjectType=args["linkedObjectType"],relationshipName=args.get("relationshipName","brick:hasLocation"),deduplicate=args.get("deduplicate",True),validate=args.get("validate",False),inPlace=True)
    if name == "spatial_element_set_pset":
        return SpatialElement.SetPSetRelationship(spatialElementObject=args["spatialElementObject"],pset=args.get("pset"),psetUID=args.get("psetUID"),relationshipName=args.get("relationshipName","ifc:HasPropertySets"),deduplicate=args.get("deduplicate",True),validate=args.get("validate",False),inPlace=True)

    # Point
    if name == "point_constructor":
        return Point.Constructor(pointUID=args["pointUID"],pointType=args["pointType"],name=args.get("name"))
    if name == "point_uid":
        return {"uid": Point.UID(pointObject=args["pointObject"])}
    if name == "point_name":
        return {"name": Point.Name(pointObject=args["pointObject"])}
    if name == "point_relationships":
        return Point.Relationships(pointObject=args["pointObject"])
    if name == "point_set_relationship":
        return Point.SetRelationship(pointObject=args["pointObject"],relationshipName=args["relationshipName"],linkedObjectUID=args.get("linkedObjectUID"),linkedObjectType=args.get("linkedObjectType"),append=args.get("append",True),avoidDuplicates=args.get("avoidDuplicates",True))
    if name == "point_types":
        return Point.Types()

    # Observation
    if name == "observation_sqlite_query":
        df = Observation.SQLiteQuery(sqlitePath=args["sqlitePath"],tableName=args["tableName"],sensor=args.get("sensor"),observedProperty=args.get("observedProperty"),unit=args.get("unit"),aggregate=args.get("aggregate"),groupByTime=args.get("groupByTime"),startTime=args.get("startTime"),endTime=args.get("endTime"),limit=args.get("limit"))
        return df.to_dict(orient="records")
    if name == "observation_template":
        df = Observation.Template(savePath=args.get("savePath"))
        return df.to_dict(orient="records")

    # PropertySet
    if name == "propertyset_constructor":
        return PropertySet.Constructor(psetUID=args["psetUID"],psetName=args["psetName"])
    if name == "propertyset_uid":
        return {"uid": PropertySet.UID(pset=args["pset"])}
    if name == "propertyset_properties":
        return PropertySet.Properties(pset=args["pset"])
    if name == "propertyset_get_property":
        return PropertySet.Property(pset=args["pset"],propertyName=args["propertyName"])
    if name == "propertyset_set_property":
        return PropertySet.SetProperty(pset=args["pset"],property=args["property"],overwrite=args.get("overwrite",False))
    if name == "propertyset_set_properties":
        return PropertySet.SetProperties(pset=args["pset"],properties=args["properties"],overwrite=args.get("overwrite",False))

    # Property
    if name == "property_constructor":
        return Property.Constructor(propertyName=args["propertyName"],propertyValue=args.get("propertyValue"),propertyValues=args.get("propertyValues"),propertyQuantity=args.get("propertyQuantity"),propertyType=args.get("propertyType","IfcPropertySingleValue"),propertyUnit=args.get("propertyUnit"))
    if name == "property_value":
        return {"value": Property.Value(property=args["property"])}
    if name == "property_set_value":
        return Property.SetValue(property=args["property"],propertyValue=args.get("propertyValue"),propertyType=args.get("propertyType","IfcPropertySingleValue"),propertyQuantity=args.get("propertyQuantity"),propertyUnit=args.get("propertyUnit"))
    if name == "property_quantity_type":
        return {"quantityType": Property.QuantityType(property=args["property"])}
    if name == "property_unit":
        return {"unit": Property.Unit(property=args["property"])}

    # Scenario
    if name == "scenario_constructor":
        return Scenario.Constructor(scenarioUID=args["scenarioUID"],scenarioType=args.get("scenarioType","kpi:Scenario"),name=args.get("name"),description=args.get("description"))
    if name == "scenario_uid":
        return {"uid": Scenario.UID(scenarioObject=args["scenarioObject"])}
    if name == "scenario_name":
        return {"name": Scenario.Name(scenarioObject=args["scenarioObject"])}
    if name == "scenario_description":
        return {"description": Scenario.Description(scenarioObject=args["scenarioObject"])}
    if name == "scenario_relationships":
        return Scenario.Relationships(scenarioObject=args["scenarioObject"])
    if name == "scenario_set_relationship":
        return Scenario.SetRelationship(scenarioObject=args["scenarioObject"],relationshipName=args["relationshipName"],linkedObjectUID=args.get("linkedObjectUID"),linkedObjectType=args.get("linkedObjectType"),append=args.get("append",True),avoidDuplicates=args.get("avoidDuplicates",True))

    # Document
    if name == "document_constructor":
        return Document.Constructor(documentObjectUID=args["documentObjectUID"],name=args.get("name"))
    if name == "document_uid":
        return {"uid": Document.UID(documentObject=args["documentObject"])}
    if name == "document_name":
        return {"name": Document.Name(documentObject=args["documentObject"])}
    if name == "document_relationships":
        return Document.Relationships(documentObject=args["documentObject"])
    if name == "document_set_relationship":
        return Document.SetRelationship(documentObject=args["documentObject"],relationshipName=args["relationshipName"],linkedObjectUID=args.get("linkedObjectUID"),linkedObjectType=args.get("linkedObjectType"),append=args.get("append",True),avoidDuplicates=args.get("avoidDuplicates",True))
    if name == "document_set_scenario":
        return Document.SetScenario(documentObject=args["documentObject"],scenarioUID=args["scenarioUID"],scenarioType=args.get("scenarioType","kpi:Scenario"),append=args.get("append",True),avoidDuplicates=args.get("avoidDuplicates",True))

    # Equipment
    if name == "equipment_constructor":
        return Equipment.Constructor(equipmentObjectUID=args["equipmentObjectUID"],equipmentObjectType=args["equipmentObjectType"],name=args.get("name"))
    if name == "equipment_uid":
        return {"uid": Equipment.UID(equipmentObject=args["equipmentObject"])}
    if name == "equipment_type":
        return {"type": Equipment.Type(equipmentObject=args["equipmentObject"])}
    if name == "equipment_name":
        return {"name": Equipment.Name(equipmentObject=args["equipmentObject"])}
    if name == "equipment_relationships":
        return Equipment.Relationships(equipmentObject=args["equipmentObject"])
    if name == "equipment_set_relationship":
        return Equipment.SetRelationship(equipmentObject=args["equipmentObject"],relationshipName=args["relationshipName"],linkedObjectUID=args.get("linkedObjectUID"),linkedObjectType=args.get("linkedObjectType"),append=args.get("append",True),avoidDuplicates=args.get("avoidDuplicates",True))
    if name == "equipment_set_location":
        return Equipment.SetLocationRelationship(equipmentObject=args["equipmentObject"],linkedObjectUID=args.get("linkedObjectUID"),linkedObjectType=args.get("linkedObjectType"),relationshipName=args.get("relationshipName","brick:hasLocation"),append=args.get("append",True),avoidDuplicates=args.get("avoidDuplicates",True))
    if name == "equipment_set_part_of":
        return Equipment.SetPartOfRelationship(equipmentObject=args["equipmentObject"],linkedObjectUID=args.get("linkedObjectUID"),linkedObjectType=args.get("linkedObjectType","brick:System"),relationshipName=args.get("relationshipName","brick:isPartOf"),append=args.get("append",True),avoidDuplicates=args.get("avoidDuplicates",True))
    if name == "equipment_set_feeding":
        uid_arg = args["linkedObjectUID"]; type_arg = args["linkedObjectType"]
        if isinstance(uid_arg, list):
            return Equipment.SetFeedingRelationship(equipmentObject=args["equipmentObject"],linkedObjectUID=uid_arg,linkedObjectType=type_arg if isinstance(type_arg,list) else [type_arg],relationshipName=args.get("relationshipName","brick:feeds"),append=args.get("append",True),avoidDuplicates=args.get("avoidDuplicates",True))
        return Equipment.SetRelationship(equipmentObject=args["equipmentObject"],relationshipName=args.get("relationshipName","brick:feeds"),linkedObjectUID=uid_arg,linkedObjectType=type_arg,append=args.get("append",True),avoidDuplicates=args.get("avoidDuplicates",True))
    if name == "equipment_types":
        return Equipment.Types()
    if name == "inventory_template":
        df = Inventory.Template(savePath=args.get("savePath"))
        return df.to_dict(orient="records")
    if name == "inventory_to_jsonld":
        return Inventory.ToJSONLD(xlsxPath=args["xlsxPath"],buildingUID=args.get("buildingUID"),createSystems=args.get("createSystems",False),systemType=args.get("systemType","brick:System"),locationType=args.get("locationType","bot:Space"),defaultTypeIfMissing=args.get("defaultTypeIfMissing"),dropEmptyId=args.get("dropEmptyId",True))

    # KPISet
    if name == "kpiset_constructor":
        return KPISet.Constructor(kpisetUID=args["kpisetUID"],name=args.get("name","None"),hasBeginning=args.get("hasBeginning"),hasEnd=args.get("hasEnd"))
    if name == "kpiset_uid":
        return {"uid": KPISet.UID(kpiSet=args["kpiSet"])}
    if name == "kpiset_set_kpi":
        return KPISet.SetKPI(kpiSet=args["kpiSet"],kpi=args["kpi"],overwrite=args.get("overwrite",False))
    if name == "kpiset_set_kpis_timestep":
        return KPISet.SetKPIsTimestep(kpiSet=args["kpiSet"])
    if name == "kpiset_set_associated_object":
        return KPISet.SetAssociatedObject(kpiSet=args["kpiSet"],linkedObjectUID=args["linkedObjectUID"],linkedObjectType=args["linkedObjectType"])
    if name == "kpiset_set_scenario":
        return KPISet.SetScenario(kpiSet=args["kpiSet"],scenarioObjectUID=args["scenarioObjectUID"],scenarioObjectType=args.get("scenarioObjectType","kpi:Scenario"))
    if name == "kpiset_set_timestep":
        return KPISet.SetTimestep(kpiSet=args["kpiSet"],hasBeginning=args["hasBeginning"],hasEnd=args["hasEnd"])
    if name == "kpiset_set_relationship":
        return KPISet.SetRelationship(kpiSet=args["kpiSet"],relationshipName=args["relationshipName"],linkedObjectUID=args.get("linkedObjectUID"),linkedObjectType=args.get("linkedObjectType"),append=args.get("append",False))

    # KPI
    if name == "kpi_constructor":
        return KPI.Constructor(kpiUID=args["kpiUID"],kpiName=args.get("kpiName"),kpiValue=args.get("kpiValue"),kpiUnit=args.get("kpiUnit"),kpiType=args.get("kpiType","eko:KPI"),kpiClass=args.get("kpiClass","eko:KPI"),hasBeginning=args.get("hasBeginning"),hasEnd=args.get("hasEnd"))
    if name == "kpi_uid":
        return {"uid": KPI.UID(kpi=args["kpi"])}
    if name == "kpi_name":
        return {"name": KPI.Name(kpi=args["kpi"])}
    if name == "kpi_value":
        return {"value": KPI.Value(kpi=args["kpi"])}
    if name == "kpi_timestep":
        return KPI.Timestep(kpi=args["kpi"])
    if name == "kpi_set_timestep":
        return KPI.SetTimestep(kpi=args["kpi"],hasBeginning=args.get("hasBeginning"),hasEnd=args.get("hasEnd"))

    # Graph – NetworkX
    if name == "graph_constructor":
        G = NetworkX.Constructor(graphType=args.get("graphType","MultiDiGraph"),name=args.get("name"))
        return {"graphType":args.get("graphType","MultiDiGraph"),"name":args.get("name"),"nodes":0,"edges":0}
    if name == "graph_by_jsonld":
        G = _cached_graph(args["jsonld"],args.get("graphType","MultiDiGraph"))
        result = _graph_summary(G)
        if args.get("validateGraph",False):
            try:
                report = NetworkX.Validate(G,printReport=False)
                if isinstance(report,dict):
                    for k in ("nodeTypes","edgeTypes"):
                        if k in report.get("allowed",{}) and isinstance(report["allowed"][k],set):
                            report["allowed"][k] = sorted(report["allowed"][k])
                result["validationReport"] = report
            except Exception as e: result["validationError"] = str(e)
        return result
    if name == "graph_validate":
        G = _cached_graph(args["jsonld"])
        report = NetworkX.Validate(G,printReport=False)
        if isinstance(report,dict):
            for k in ("nodeTypes","edgeTypes"):
                if k in report.get("allowed",{}) and isinstance(report["allowed"][k],set):
                    report["allowed"][k] = sorted(report["allowed"][k])
        return report
    if name == "graph_to_json":
        G = _cached_graph(args["jsonld"])
        import json as _json
        return _json.loads(NetworkX.ToJSON(nxGraph=G,savePath=args.get("savePath")))
    if name == "graph_isolated_nodes":
        G = _cached_graph(args["jsonld"])
        return {"isolatedNodes": NetworkX.IsolatedNodes(nxGraph=G)}
    if name == "graph_subgraph_by_types":
        G = _cached_graph(args["jsonld"])
        sub = NetworkX.SubgraphByObjectTypes(G,objectTypes=args["objectTypes"],keepIsolates=args.get("keepIsolates",True))
        return _graph_summary(sub)
    if name == "graph_subgraph_by_uid":
        G = _cached_graph(args["jsonld"])
        sub = NetworkX.SubgraphByObjectUID(G,objectUID=args["objectUID"],nodeDegree=args.get("nodeDegree",2))
        return _graph_summary(sub)
    if name == "graph_compact_psets":
        G = _cached_graph(args["jsonld"])
        G = NetworkX.CompactPSets(G,overwriteExisting=args.get("overwriteExisting",True),deleteOrphanPSets=args.get("deleteOrphanPSets",False))
        return _graph_summary(G)
    if name == "graph_compact_kpisets":
        G = _cached_graph(args["jsonld"])
        G = NetworkX.CompactKPISets(G,overwriteExisting=args.get("overwriteExisting",True),deleteOrphanKpiSets=args.get("deleteOrphanKpiSets",False),includeUnits=args.get("includeUnits",True))
        return _graph_summary(G)
    if name == "graph_node_linked_nodes":
        G = _cached_graph(args["jsonld"])
        neighbors = NetworkX.NodeLinkedNodes(nxGraph=G,nodeObjectUID=args["objectUID"],linkedNodesType=args.get("linkedNodesType"),relationshipName=args.get("relationshipName"))
        return {"linkedNodes": [str(n) for n in neighbors]}

    # Graph – RDF
    if name == "rdf_by_jsonld":
        _, turtle = RDF.ByJSONLD(jsonld=args["jsonld"],savePath=args.get("savePath"),strict=args.get("strict",True))
        return {"turtle": turtle}

    # Plot
    if name == "plot_colors":
        return {"dark":Color.Dark(),"light":Color.Light(),"orange":Color.Orange(),"purple":Color.Purple(),"red":Color.Red()}
    if name == "plot_graph_matplotlib":
        import matplotlib; matplotlib.use("Agg")
        G = _cached_graph(args["jsonld"])
        GraphPlot.NetworkXByMatplotlib(nxGraph=G,showNodeLabels=args.get("showNodeLabels",True),showEdgeLabels=args.get("showEdgeLabels",False),nodeColorMap=args.get("nodeColorMap","turbo"),edgeColorMap=args.get("edgeColorMap","turbo"),nodeSize=args.get("nodeSize",50),layout=args.get("layout","spring"),figsize=tuple(args.get("figsize",[10,10])),showLegend=args.get("showLegend",True),savePath=args["savePath"])
        return {"saved":args["savePath"],"nodes":G.number_of_nodes(),"edges":G.number_of_edges()}
    if name == "plot_graph_plotly":
        G = _cached_graph(args["jsonld"])
        GraphPlot.NetworkXByPlotly(nxGraph=G,showNodeLabels=args.get("showNodeLabels",True),showEdgeLabels=args.get("showEdgeLabels",False),nodeColorMap=args.get("nodeColorMap","Turbo"),edgeColorMap=args.get("edgeColorMap","Turbo"),nodeSize=args.get("nodeSize",12),layout=args.get("layout","spring"),figsize=tuple(args.get("figsize",[1000,800])),showLegend=args.get("showLegend",True),savePath=args["savePath"])
        return {"saved":args["savePath"],"nodes":G.number_of_nodes(),"edges":G.number_of_edges()}

    # Schema
    if name == "schema_types":
        return Schema.Types()
    if name == "schema_relationship_names":
        return Schema.RelationshipNames()

    # Serialization
    if name == "serialization_iris":
        return Serialization.IRIs()
    if name == "serialization_jsonld":
        return Serialization.JSONLODByObjects(objects=args["objects"],savePath=args.get("savePath"),strictValidation=args.get("strictValidation",True))


    # Utility
    if name == "btwin_ping":
        import sys as _sys
        deps = {}
        for mod in ("pandas","networkx","rdflib","matplotlib","plotly","openpyxl","kaleido"):
            try: __import__(mod); deps[mod]=True
            except ImportError: deps[mod]=False
        return {"server":"btwin","version":__version__,"python":_sys.version.split()[0],"optionalDeps":deps}

    # Object clone
    if name == "object_clone":
        return _object_clone(args["object"],args["newUID"],clearRelationships=args.get("clearRelationships",False))

    # Hierarchy
    if name == "hierarchy_from_dict":
        objects = _hierarchy_flatten(args["node"])
        if args.get("savePath"):
            p=args["savePath"]
            if not p.endswith(".json"): p+=".json"
            with open(p,"w",encoding="utf-8") as fh: json.dump({"@graph":objects},fh,indent=2,ensure_ascii=False)
        return {"objects":objects,"count":len(objects)}
    if name == "hierarchy_to_dict":
        return _hierarchy_to_nested(args["jsonld"])
    if name == "hierarchy_validate":
        return _hierarchy_validate(args["jsonld"])

    # Graph stats + query
    if name == "graph_stats":
        return _graph_stats(_cached_graph(args["jsonld"]))
    if name == "graph_query_nodes":
        return _gq_nodes(_cached_graph(args["jsonld"]),args.get("filters",{}))
    if name == "graph_query_neighbors":
        return _gq_neighbors(_cached_graph(args["jsonld"]),args["objectUID"],depth=args.get("depth",1),nodeType=args.get("nodeType"))
    if name == "graph_query_path":
        return _gq_path(_cached_graph(args["jsonld"]),args["sourceUID"],args["targetUID"])
    if name == "graph_query_connected":
        return _gq_connected(_cached_graph(args["jsonld"]))
    if name == "graph_query_attribute":
        return _gq_attribute(_cached_graph(args["jsonld"]),args["attribute"],args["value"])

    # JSON-LD ops
    if name == "jsonld_merge":
        return _jsonld_merge(args["graphA"],args["graphB"],conflict=args.get("conflict","keep_last"))
    if name == "jsonld_diff":
        return _jsonld_diff(args["graphA"],args["graphB"])
    if name == "jsonld_filter":
        return _jsonld_filter(args["graph"],typeFilter=args.get("typeFilter"),idPattern=args.get("idPattern"))

    # Batch creation
    if name == "batch_create_spatial":
        return _batch_spatial(args["items"])
    if name == "batch_create_equipment":
        return _batch_equipment(args["items"])
    if name == "batch_create_kpis":
        return _batch_kpis(args["kpisetUID"],args.get("kpisetName"),args.get("hasBeginning"),
                           args.get("hasEnd"),args["kpiItems"],
                           scenarioUID=args.get("scenarioUID"),
                           associatedUID=args.get("associatedUID"),associatedType=args.get("associatedType"))

    # CSV import
    if name == "csv_to_equipment":
        return _csv_to_equipment(args["csvPath"],buildingUID=args.get("buildingUID"),
                                 createSystems=args.get("createSystems",False),
                                 systemType=args.get("systemType","brick:System"),
                                 locationType=args.get("locationType","bot:Space"),
                                 defaultTypeIfMissing=args.get("defaultTypeIfMissing"))
    if name == "csv_to_observations":
        return _csv_to_observations(args["csvPath"],args["sqlitePath"],args["tableName"],
                                    ifExists=args.get("ifExists","append"))

    # Observation write
    if name == "observation_write":
        return _observation_write(args["sqlitePath"],args["tableName"],args["observations"],
                                  ifExists=args.get("ifExists","append"))

    # Analytics
    if name == "analytics_summary":
        return _analytics_summary(args["sqlitePath"],args["tableName"],args["sensor"],args["observedProperty"])
    if name == "analytics_outliers":
        return _analytics_outliers(args["sqlitePath"],args["tableName"],args["sensor"],args["observedProperty"],nSigma=args.get("nSigma",3.0))
    if name == "analytics_resample":
        return _analytics_resample(args["sqlitePath"],args["tableName"],args["sensor"],args["observedProperty"],freq=args.get("freq","1h"),fillMethod=args.get("fillMethod","ffill"))
    if name == "analytics_compare":
        return _analytics_compare(args["sqlitePath"],args["tableName"],args["sensorA"],args["sensorB"],args["observedProperty"])

    # Adjacency
    if name == "adjacency_from_graph":
        return _adjacency_from_graph(args["jsonld"])
    if name == "adjacency_set_bulk":
        obj_map={o["@id"]:o for o in args["objects"] if isinstance(o,dict) and "@id" in o}
        pairs=args["pairs"]
        return _adjacency_set_bulk(obj_map,pairs,relName=args.get("relName","btwin:isAdjacentTo"))
    if name == "adjacency_path":
        return _adjacency_path(args["jsonld"],args["startUID"],args["endUID"])


    # ── btwin_help ────────────────────────────────────────────────────────────
    if name == "btwin_help":
        raw_query = args.get("query", "").strip()
        detail = args.get("detail_level", "sig")
        results = {}

        # Build alias map so common words find the right module
        _ALIASES = {
            "space": "SpatialElement", "spatial": "SpatialElement",
            "building": "SpatialElement", "storey": "SpatialElement",
            "floor": "SpatialElement", "site": "SpatialElement",
            "sensor": "Point", "point": "Point",
            "observation": "Observation", "obs": "Observation",
            "sqlite": "Observation", "query": "Observation",
            "pset": "PropertySet", "propertyset": "PropertySet", "ifc": "PropertySet",
            "property": "Property",
            "scenario": "Scenario",
            "document": "Document", "doc": "Document",
            "equipment": "Equipment", "hvac": "Equipment",
            "inventory": "Inventory", "excel": "Inventory",
            "kpiset": "KPISet", "kpi": "KPI",
            "graph": "NetworkX", "network": "NetworkX",
            "rdf": "RDF", "turtle": "RDF",
            "serial": "Serialization", "jsonld": "Serialization",
            "schema": "Schema", "type": "Schema",
            "plot": "Plot", "chart": "Plot",
        }

        # Resolve query through alias
        queries = [raw_query.lower()]
        alias_module = _ALIASES.get(raw_query.lower())
        if alias_module:
            queries.append(alias_module.lower())

        for module, funcs in BTWIN_REFERENCE.items():
            matched = []
            for f in funcs:
                searchable = (module + " " + f["sig"] + " " + f["doc"]).lower()
                if not raw_query or any(q in searchable for q in queries):
                    if detail == "full":
                        matched.append({"sig": f["sig"], "doc": f["doc"]})
                    else:
                        matched.append(f["sig"])
            if matched:
                results[module] = matched

        if not results:
            avail = list(BTWIN_REFERENCE.keys())
            return {"matches": 0,
                    "hint": f"No match for '{raw_query}'. Available modules: {avail}. Try: space, equipment, kpi, graph, observation, hierarchy"}
        total = sum(len(v) for v in results.values())
        return {"matches": total, "modules": results}

    # ── btwin_exec ────────────────────────────────────────────────────────────
    if name == "btwin_exec":
        import io, contextlib, traceback, signal
        code = args.get("code", "")
        timeout = int(args.get("timeout", 30))

        # Build execution namespace with all BTWIN classes + helpers
        ns = {
            # Core classes
            "SpatialElement": SpatialElement, "Point": Point,
            "Observation": Observation, "PropertySet": PropertySet,
            "Property": Property, "Scenario": Scenario, "Document": Document,
            "Equipment": Equipment, "Inventory": Inventory,
            "KPISet": KPISet, "KPI": KPI, "NetworkX": NetworkX,
            "RDF": RDF, "Serialization": Serialization, "Schema": Schema,
            "Plot": GraphPlot, "GraphPlot": GraphPlot, "Color": Color,
            "WORKDIR": os.getcwd(),
            # Helper functions from v4
            "_hierarchy_flatten": _hierarchy_flatten,
            "_hierarchy_to_nested": _hierarchy_to_nested,
            "_hierarchy_validate": _hierarchy_validate,
            "_batch_spatial": _batch_spatial,
            "_batch_equipment": _batch_equipment,
            "_batch_kpis": _batch_kpis,
            "_csv_to_equipment": _csv_to_equipment,
            "_csv_to_observations": _csv_to_observations,
            "_observation_write": _observation_write,
            "_analytics_summary": _analytics_summary,
            "_analytics_outliers": _analytics_outliers,
            "_analytics_resample": _analytics_resample,
            "_analytics_compare": _analytics_compare,
            "_adjacency_from_graph": _adjacency_from_graph,
            "_adjacency_set_bulk": _adjacency_set_bulk,
            "_adjacency_path": _adjacency_path,
            "_jsonld_merge": _jsonld_merge,
            "_jsonld_diff": _jsonld_diff,
            "_jsonld_filter": _jsonld_filter,
            "_object_clone": _object_clone,
            "_gq_nodes": _gq_nodes, "_gq_neighbors": _gq_neighbors,
            "_gq_path": _gq_path, "_gq_connected": _gq_connected,
            "_gq_attribute": _gq_attribute, "_graph_stats": _graph_stats,
            "_graph_from_jsonld": _graph_from_jsonld,
            "_cached_graph": _cached_graph,
            "deepcopy": deepcopy,
            "json": json,
            "result": None,
        }

        stdout_buf = io.StringIO()

        def _run():
            exec(compile(code, "<btwin_exec>", "exec"), ns)

        exc_box = [None]

        def _run_in_thread():
            try:
                with contextlib.redirect_stdout(stdout_buf):
                    _run()
            except Exception:
                exc_box[0] = traceback.format_exc()

        import threading as _threading
        t = _threading.Thread(target=_run_in_thread, daemon=True)
        t.start()
        t.join(timeout if timeout > 0 else None)

        if t.is_alive():
            return {"ok": False,
                    "error": f"btwin_exec exceeded {timeout}s timeout",
                    "stdout": stdout_buf.getvalue()}
        if exc_box[0]:
            return {"ok": False, "error": exc_box[0], "stdout": stdout_buf.getvalue()}

        return {
            "ok": True,
            "result": ns.get("result"),
            "stdout": stdout_buf.getvalue()
        }

    raise ValueError(f"Unknown tool: {name!r}")

# ─────────────────────────────── MCP HANDLERS ────────────────────────────────

def handle_initialize(rid, params):
    _ok(rid, {"protocolVersion":PROTOCOL_VERSION,"capabilities":{"tools":{}},"serverInfo":SERVER_INFO})

def handle_ping(rid, params):
    _ok(rid, {})

def handle_tools_list(rid, params):
    _ok(rid, {"tools": TOOLS})

def handle_tools_call(rid, params):
    tool_name = params.get("name","")
    arguments = params.get("arguments") or {}
    schema = next((t.get("inputSchema",{}) for t in TOOLS if t.get("name")==tool_name), {})
    arguments = _coerce(arguments, schema)
    try:
        result = _call_tool(tool_name, arguments)
        _ok(rid, {"content":[{"type":"text","text":json.dumps(result,ensure_ascii=False,indent=2)}],"isError":False})
    except (ValueError, TypeError, KeyError) as exc:
        body=json.dumps({"error":{"type":type(exc).__name__,"message":str(exc),"tool":tool_name}},ensure_ascii=False)
        _ok(rid, {"content":[{"type":"text","text":body}],"isError":True})
    except Exception:
        body=json.dumps({"error":{"type":"Exception","message":traceback.format_exc(),"tool":tool_name}},ensure_ascii=False)
        _ok(rid, {"content":[{"type":"text","text":body}],"isError":True})

HANDLERS = {"initialize":handle_initialize,"ping":handle_ping,
            "tools/list":handle_tools_list,"tools/call":handle_tools_call}


def _documents_dir():
    """The user's real Documents folder (on Windows it may be redirected, e.g. to OneDrive)."""
    if sys.platform == "win32":
        try:
            import winreg
            key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
                path = os.path.expandvars(winreg.QueryValueEx(k, "Personal")[0])
            if os.path.isdir(path):
                return path
        except OSError:
            pass
    return os.path.join(os.path.expanduser("~"), "Documents")


def _setup_io_and_workdir():
    """UTF-8 stdio on every OS (Windows defaults to cp1252) and a writable,
    predictable working folder (MCP clients may start the server in
    C:\\Windows\\System32 or /, where nothing can be saved)."""
    global _PROTOCOL_OUT
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try: stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception: pass
    _PROTOCOL_OUT = sys.stdout
    sys.stdout = sys.stderr
    workdir = os.environ.get("BTWIN_WORKDIR") or os.path.join(_documents_dir(), "BTWIN")
    try:
        os.makedirs(workdir, exist_ok=True)
        os.chdir(workdir)
    except OSError as exc:
        print(f"[btwin] cannot use working folder {workdir!r}: {exc}", file=sys.stderr)
    print(f"[btwin] v{__version__} ready - working folder: {os.getcwd()}", file=sys.stderr)


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("--version", "-V"):
        print(f"btwin-mcp {__version__}"); return
    _setup_io_and_workdir()
    for raw_line in sys.stdin:
        raw_line = raw_line.strip()
        if not raw_line: continue
        try: msg = json.loads(raw_line)
        except json.JSONDecodeError: _err(None, -32700, "Parse error"); continue
        rid = msg.get("id"); method = msg.get("method",""); params = msg.get("params") or {}
        handler = HANDLERS.get(method)
        if handler: handler(rid, params)
        elif rid is not None: _err(rid, -32601, f"Method not found: {method}")

if __name__ == "__main__":
    main()