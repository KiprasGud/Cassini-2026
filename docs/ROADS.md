# Road blockage forecast (WP11)

`blackout/roads.py` forecasts which forest roads the storm is likely to block with fallen trees (PLAN_V2 D1).
It is a forecast input to dispatch. Sentinel-1 change is a separate, post-event kind (`s1_candidate`).

## Model
The model is applied to every drivable edge of class unclassified, track, service, residential or tertiary
(`dispatch.BLOCK_CLASSES`):

```
share   = fraction of points every 40 m along the edge whose distance to forest < H (a tree can reach)
p_km    = sigmoid(-5.8 + 2.5*share + 0.25*(gust - 20 m/s) + 0.5*soil_z)
p_block = 1 - (1 - p_km) ** (edge length within reach, km)
```

| Term | Source | Status |
|---|---|---|
| Forest | OSM forest polygons (`data/raw/osm/forest.gpkg`); CLMS/VMT when WP02 supplies them | PARTIAL |
| H, stand height | 20 m for every edge (mature pine/spruce in southern Lithuania), or `stand_height` per edge (VMT cadastre `H`, WP02) | assumption |
| Gust, soil | ERA5 / ERA5-Land of the nearest power-line segment (within 20 km), the same forcing as line risk | REAL |
| Slopes | judgement | assumption |
| B0 = −5.8 | set so that 22 Aug 2026 gives tens of forest roads with p ≥ 0.2 in Varėna (51), not hundreds | tuned, not fitted |
| Clearance | `config.ROAD_CLEAR_MEDIAN_H` (4 h), reported as `cleared_by_h` | assumption, PAGD to confirm |

Tuning on Varėna (22 Aug 2026 ERA5): B0 −4.6 gives 189 roads with p ≥ 0.2, −5.4 gives 96, and **−5.8 gives
51**. For scale, PAGD logged 191 storm reports that day across Alytus county, the county Varėna is in.

Only edges with p_block ≥ 0.05 are returned. The output's provenance is `road_blockage`, status INFERRED.

## Use in dispatch (WP00)
`dispatch.blocked_edges` uses `road_blockage()` as `kind="forecast"`. Routing multiplies the edge's travel
time by min(1/(1−p_block), 5), the expected delay; forecast edges are not removed from the graph.

## Limits and next steps
- No validation against observed road closures: there is no record of closures for this storm.
  `restrictions.eismoinfo.lt` covers state roads only and is live only.
- Not yet correlated with line failures inside the Monte Carlo (PLAN_V2 D1/E4); blockage is an expected value.
- Stand height becomes real once WP02 delivers VMT `H` per edge; pass it as `stand_height`.

CLI: `python -m blackout.roads` prints the p_block distribution for the configured area (using the fallback gust).
