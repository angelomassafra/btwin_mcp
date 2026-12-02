# BTWIN API reference

Everything below is available inside `btwin_exec` without any import.
You normally do not need to read this: the LLM discovers the API by itself with `btwin_help`.

---

## Tool reference

### `btwin_exec`

```
btwin_exec(code: str, timeout: int = 30) → {ok, result, stdout}
```

Executes `code` in a Python environment with all BTWIN classes and helper functions pre-imported. The script must assign its final output to `result`. `stdout` is captured and returned alongside it.

**Returns:**
- `ok: bool` — `true` if execution succeeded
- `result: any` — whatever the script assigned to `result`  
- `stdout: str` — captured print output
- `error: str` — traceback if `ok` is `false`

**Pre-imported names** (all available without import):

| Name | Type | Description |
|------|------|-------------|
| `SpatialElement` | class | BOT/IFC spatial objects |
| `Point` | class | Brick sensor points |
| `Observation` | class | SOSA observations + SQLite |
| `PropertySet` | class | IFC PropertySet |
| `Property` | class | IFC Property |
| `Scenario` | class | Energy scenarios |
| `Document` | class | Documents / reports |
| `Equipment` | class | Brick equipment |
| `Inventory` | class | Excel inventory import |
| `KPISet` | class | KPI sets with time interval |
| `KPI` | class | Individual KPIs |
| `NetworkX` | class | Graph construction + analysis |
| `RDF` | class | RDF/Turtle export |
| `Serialization` | class | JSON-LD assembly |
| `Schema` | class | Ontology catalogue |
| `GraphPlot` (alias `Plot`) | class | Matplotlib / Plotly rendering |
| `Color` | class | BTWIN brand palette |
| `_hierarchy_flatten` | fn | Nested dict → flat @graph |
| `_hierarchy_to_nested` | fn | Flat @graph → nested dict |
| `_hierarchy_validate` | fn | Detect hierarchy cycles |
| `_batch_spatial` | fn | Create N spaces in one call |
| `_batch_equipment` | fn | Create N equipment in one call |
| `_batch_kpis` | fn | Create KPISet + N KPIs |
| `_csv_to_equipment` | fn | CSV → equipment objects |
| `_csv_to_observations` | fn | CSV time-series → SQLite |
| `_observation_write` | fn | Insert SOSA observations |
| `_analytics_summary` | fn | count, mean, std, min, max, P5, P95 |
| `_analytics_outliers` | fn | Detect N-sigma outliers |
| `_analytics_resample` | fn | Resample time-series |
| `_analytics_compare` | fn | Correlation between two sensors |
| `_adjacency_from_graph` | fn | Read adjacency from JSON-LD |
| `_adjacency_set_bulk` | fn | Set adjacency pairs |
| `_adjacency_path` | fn | BFS route between spaces |
| `_jsonld_merge` | fn | Merge two @graph lists |
| `_jsonld_diff` | fn | Diff two @graph lists |
| `_jsonld_filter` | fn | Filter @graph by type / @id |
| `_object_clone` | fn | Deep-copy with new @id |
| `_graph_stats` | fn | Compact graph summary |
| `_gq_nodes` | fn | Filter nodes by attribute |
| `_gq_neighbors` | fn | Get neighbours up to depth N |
| `_gq_path` | fn | Shortest path between UIDs |
| `_gq_connected` | fn | Connected components |
| `_gq_attribute` | fn | Find nodes by attribute value |
| `_cached_graph` | fn | Build NetworkX graph with caching |
| `_graph_from_jsonld` | fn | Build NetworkX graph (no cache) |
| `deepcopy` | fn | Standard deep copy |
| `json` | module | Standard json module |
| `WORKDIR` | str | Absolute path of the BTWIN working folder (relative paths are saved here) |

---

### `btwin_help`

```
btwin_help(query: str, detail_level: "sig" | "full" = "sig") → {matches, modules}
```

Search the BTWIN API reference by keyword. Returns only the matching functions.

**`detail_level`:**
- `"sig"` — function signatures only (default, compact)
- `"full"` — signatures + docstrings

**Query aliases** (these natural-language words map to the right module):

| You type | Finds |
|----------|-------|
| `space`, `building`, `storey`, `floor`, `site` | `SpatialElement` |
| `sensor`, `point` | `Point` |
| `observation`, `obs`, `sqlite`, `query` | `Observation` |
| `pset`, `propertyset`, `ifc` | `PropertySet` |
| `property` | `Property` |
| `scenario` | `Scenario` |
| `document`, `doc` | `Document` |
| `equipment`, `hvac` | `Equipment` |
| `inventory`, `excel` | `Inventory` |
| `kpiset` | `KPISet` |
| `kpi` | `KPI` |
| `graph`, `network` | `NetworkX` |
| `rdf`, `turtle` | `RDF` |
| `serial`, `jsonld` | `Serialization` |
| `schema`, `type` | `Schema` |
| `plot`, `chart` | `GraphPlot` |

---

## Full API reference

All 90 functions available inside `btwin_exec`. Call `btwin_help(query)` to search interactively.

### Schema (2)
```python
Schema.RelationshipNames()      # All valid relationship names + IRIs
Schema.Types()                  # All valid @type values + IRIs
```

### Serialization (2)
```python
Serialization.IRIs()                                         # Namespace table
Serialization.JSONLODByObjects(objects, savePath=None)       # Build JSON-LD doc
```
Set `savePath` to write to disk — only the path returns to context, not the full JSON.

### SpatialElement (7)
```python
SpatialElement.Constructor(spatialElementUID, spatialElementType, name=None)
SpatialElement.Relationships(spatialElementObject)
SpatialElement.SetRelationship(spatialElementObject, relationshipName, linkedObjectUID, linkedObjectType)
SpatialElement.SetLocationRelationship(spatialElementObject, linkedObjectUID, linkedObjectType)
SpatialElement.SetPSetRelationship(spatialElementObject, pset=None, psetUID=None)
SpatialElement.Type(spatialElementObject)
SpatialElement.UID(spatialElementObject)
```
Valid types: `bot:Site`, `bot:Building`, `bot:Storey`, `bot:Space`, `bot:Zone`, `brick:Zone`, `brick:Region`

### Point (6)
```python
Point.Constructor(pointUID, pointType, name=None)
Point.Name(pointObject)
Point.Relationships(pointObject)
Point.SetRelationship(pointObject, relationshipName, linkedObjectUID, linkedObjectType)
Point.Types()                                    # Lists all 55+ valid Brick Point types
Point.UID(pointObject)
```

### Observation (3)
```python
Observation.SQLiteByDF(df, sqlitePath, tableName)
Observation.SQLiteQuery(sqlitePath, tableName)   # Returns a pandas DataFrame
Observation.Template(savePath=None)              # Sample SOSA template
```
Use `_observation_write` and `_analytics_*` helpers for the full analytics workflow.

### PropertySet (6)
```python
PropertySet.Constructor(psetUID, psetName)
PropertySet.Properties(pset)
PropertySet.Property(pset, propertyName)
PropertySet.SetProperties(pset, properties, overwrite=False)
PropertySet.SetProperty(pset, property, overwrite=False)
PropertySet.UID(pset)
```

### Property (5)
```python
Property.Constructor(propertyName, propertyValue=None, propertyValues=None,
                     propertyQuantity=None, propertyType='IfcPropertySingleValue',
                     propertyUnit=None)
Property.Value(property)
Property.SetValue(property, propertyValue, propertyType='IfcPropertySingleValue',
                  propertyQuantity=None, propertyUnit=None)
Property.QuantityType(property)
Property.Unit(property)
```

### Scenario (6)
```python
Scenario.Constructor(scenarioUID, scenarioType='kpi:Scenario', name=None, description=None)
Scenario.UID(scenarioObject)
Scenario.Name(scenarioObject)
Scenario.Description(scenarioObject)
Scenario.Relationships(scenarioObject)
Scenario.SetRelationship(scenarioObject, relationshipName, linkedObjectUID, linkedObjectType)
```

### Document (6)
```python
Document.Constructor(documentObjectUID, name=None)
Document.Name(documentObject)
Document.Relationships(documentObject)
Document.SetRelationship(documentObject, relationshipName, linkedObjectUID, linkedObjectType)
Document.SetScenario(documentObject)
Document.UID(documentObject)
```

### Equipment (10)
```python
Equipment.Constructor(equipmentObjectUID, equipmentObjectType, name=None)
Equipment.Name(equipmentObject)
Equipment.Relationships(equipmentObject)
Equipment.SetRelationship(equipmentObject, relationshipName, linkedObjectUID, linkedObjectType)
Equipment.SetFeedingRelationship(equipmentObject)
Equipment.SetLocationRelationship(equipmentObject)
Equipment.SetPartOfRelationship(equipmentObject)
Equipment.Type(equipmentObject)
Equipment.Types()                                # Lists all 90+ valid Brick equipment types
Equipment.UID(equipmentObject)
```

### Inventory (2)
```python
Inventory.Template(savePath=None)               # 5-row Excel template
Inventory.ToJSONLD(xlsxPath)                    # Excel inventory → equipment objects
```
Expected columns: `id`, `name`, `type`, `brick:isPartOf System`, `brick:hasLocation`

### KPISet (8)
```python
KPISet.Constructor(kpisetUID, name='None', hasBeginning=None, hasEnd=None)
KPISet.SetAssociatedObject(kpiSet, linkedObjectUID, linkedObjectType)
KPISet.SetKPI(kpiSet, kpi, overwrite=False)
KPISet.SetKPIsTimestep(kpiSet)                  # Propagate timestamps to all KPIs
KPISet.SetRelationship(kpiSet, relationshipName, linkedObjectUID, linkedObjectType)
KPISet.SetScenario(kpiSet, scenarioObjectUID, scenarioObjectType='kpi:Scenario')
KPISet.SetTimestep(kpiSet, hasBeginning, hasEnd)
KPISet.UID(kpiSet)
```

### KPI (6)
```python
KPI.Constructor(kpiUID, kpiName=None, kpiValue=None, kpiType='eko:KPI',
                hasBeginning=None, hasEnd=None, kpiUnit=None, kpiClass='eko:KPI')
KPI.Name(kpi)
KPI.SetTimestep(kpi, hasBeginning=None, hasEnd=None)
KPI.Timestep(kpi)
KPI.UID(kpi)
KPI.Value(kpi)
```

### NetworkX (12)
```python
NetworkX.AddEdgesByObject(nxGraph, object)
NetworkX.AddNodeByObject(nxGraph, object)
NetworkX.ByJSONLD(jsonld)                        # Build graph from JSON-LD
NetworkX.CompactKPISets(nxGraph)                 # Flatten KPISet nodes into owners
NetworkX.CompactPSets(nxGraph)                   # Flatten PropertySet nodes into owners
NetworkX.Constructor(graphType='MultiDiGraph')
NetworkX.IsolatedNodes(nxGraph)
NetworkX.NodeLinkedNodes(nxGraph, nodeObjectUID, linkedNodesType=None, relationshipName=None)
NetworkX.SubgraphByObjectTypes(nxGraph, objectTypes)
NetworkX.SubgraphByObjectUID(nxGraph, objectUID, nodeDegree=2)
NetworkX.ToJSON(nxGraph, savePath=None)          # Set savePath to keep off context
NetworkX.Validate(nxGraph)
```
Prefer `_cached_graph(jsonld)` and `_graph_stats(G)` / `_gq_*` helpers over raw NetworkX.

### RDF (1)
```python
RDF.ByJSONLD(jsonld, savePath=None)              # Returns Turtle string (or saves to file)
```
Set `savePath` to write to disk — only the path returns to context.

### GraphPlot (2)
```python
GraphPlot.NetworkXByMatplotlib(nxGraph, savePath="graph.png", layout="spring",
                               showNodeLabels=True, nodeSize=50, dpi=300)   # -> (fig, ax)
GraphPlot.NetworkXByPlotly(nxGraph, savePath="graph.html", layout="spring") # -> plotly Figure
```
Static Plotly images (PNG/SVG) additionally need `kaleido`; HTML output works out of the box.

### Color (6)
```python
Color.Dark()      # "rgb(89,89,89)"
Color.Light()     # "rgb(237,237,237)"
Color.Orange()    # "rgb(250,160,120)"
Color.Purple()    # "rgb(160,30,120)"
Color.Red()       # "rgb(230,80,110)"
Color.Sunsetdark()  # matplotlib colormap
```

---

## Helper functions reference

All available inside `btwin_exec` without import.

### Hierarchy
```python
_hierarchy_flatten(node)               # {id,type,name,children:[…]} → flat list
_hierarchy_to_nested(jsonld)           # Flat @graph → nested dict
_hierarchy_validate(jsonld)            # → {ok, errors, nodeCount}
```

### Batch creation
```python
_batch_spatial(items)                  # [{id,type,name,location?}] → objects
_batch_equipment(items)                # [{id,type,name,location?,partOf?,feeds?}]
_batch_kpis(kpisetUID, kpisetName, hasBeginning, hasEnd, kpiItems, ...)
```

### CSV import
```python
_csv_to_equipment(csvPath, *, buildingUID=None, createSystems=False, ...)
_csv_to_observations(csvPath, sqlitePath, tableName, *, ifExists='append')
```

### Observations
```python
_observation_write(sqlitePath, tableName, observations, *, ifExists='append')
```

### Analytics
```python
_analytics_summary(sqlitePath, tableName, sensor, observedProperty)
# → {count, mean, std, min, max, p5, p95}

_analytics_outliers(sqlitePath, tableName, sensor, observedProperty, nSigma=3.0)
# → {outliers:[{Timestamp,Value}], mean, std, nSigma}

_analytics_resample(sqlitePath, tableName, sensor, observedProperty, freq='1h', fillMethod='ffill')
# → [{Timestamp, Value}, …]

_analytics_compare(sqlitePath, tableName, sensorA, sensorB, observedProperty)
# → {correlation, meanDiff, count}
```

### Graph query
```python
_cached_graph(jsonld, graphType='MultiDiGraph')  # Cached NetworkX graph
_graph_stats(G)                                  # {nodes, edges, nodesByType, …}
_gq_nodes(G, filters)                            # [{id,type,name}, …]
_gq_neighbors(G, uid, depth=1, nodeType=None)
_gq_path(G, src, tgt)                            # {found, path, length}
_gq_connected(G)                                 # [{component, size, nodes}, …]
_gq_attribute(G, attr, val)                      # [{id,type,name}, …]
```

### JSON-LD operations
```python
_jsonld_merge(graphA, graphB, conflict='keep_last')
_jsonld_diff(graphA, graphB)         # → {added, removed, changed}
_jsonld_filter(graph, typeFilter=None, idPattern=None)
```

### Spatial adjacency
```python
_adjacency_from_graph(jsonld)                        # → {spaceUID: [{id,via}]}
_adjacency_set_bulk(objects_map, pairs, relName=…)   # Bidirectional bulk set
_adjacency_path(jsonld, startUID, endUID)             # → {found, path, length}
```

### Utility
```python
_object_clone(obj, newUID, *, clearRelationships=False)
```

---

## Data model

Every BTWIN object is a plain Python dict / JSON object:

```json
{
  "@id":   "space-101",
  "@type": "bot:Space",
  "name":  "Meeting Room A",
  "relationships": {
    "brick:hasLocation": [
      {"@id": "storey-02", "@type": "bot:Storey"}
    ],
    "ifc:HasPropertySets": [
      {"@id": "pset-area-101", "@type": "ifc:IfcPropertySet"}
    ]
  }
}
```

Assembled into a JSON-LD document with `Serialization.JSONLODByObjects`:

```json
{
  "@context": {"bot": "https://w3id.org/bot#", "brick": "…", "…": "…"},
  "@graph": […]
}
```

---

## Supported namespaces

| Prefix | Namespace |
|--------|-----------|
| `bot` | `https://w3id.org/bot#` |
| `brick` | `https://brickschema.org/schema/Brick#` |
| `ifc` | `https://standards.buildingsmart.org/IFC/DEV/IFC4/ADD2_TC1/OWL#` |
| `eko` | `http://energy.linkeddata.es/em-kpi/ontology#` |
| `kpi` | `http://bimerr.iot.linkeddata.es/def/key-performance-indicator#` |
| `btwin` | `btwin#` |
| `top` | `top#` |
| `time` | `https://www.w3.org/TR/2022/CRD-owl-time-20221115#` |

---

