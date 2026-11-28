# Sentinel-1 change layer: validation (WP05)

Reproduce: `python -m blackout.s1_change --osm-dir data/raw/osm` → `data/processed/s1_validation.json`
(all numbers below come from that file, run 2026-11-28 on the committed rasters).

After downloading, run the check only when the download succeeded. In PowerShell:

```powershell
python download/get_s1.py --planetary
if ($LASTEXITCODE -eq 0) { python download/get_s1.py --check }
```

Do not join these commands with `;`: a failed download may leave older rasters in place,
and `--check` would validate those older files.

## Update 28 Nov: 20 m, three dates (committed rasters)
The committed `pre.tif` / `post.tif` / `pre_early.tif` are now **Sentinel-1 RTC (radiometrically terrain-corrected
gamma0, 10 m)** from Microsoft Planetary Computer (`python download/get_s1.py --planetary`, no login), averaged to
**20 m**, cropped to the municipality (3533 × 3178 px, ~94 % valid). Dates: 15 Aug (S1C), 21 Aug (S1D), 27 Aug (S1C),
all relative orbit 153 descending, read from the STAC item ids. `--check` passes.

Results on the 20 m data (`data/processed/s1_validation.json`, `--osm-dir` pointing at the full OSM layers):
- 3,889,233 forest pixels; median forest ratio **−0.48 dB** (std 1.13), same S1D→S1C bias as before.
- Drop vs rise inside forest at 3 dB: **1.60 % vs 0.085 % (18.9 : 1)**; after removing the median bias 0.68 % vs
  0.32 % (2.1 : 1). At 4 dB, bias-removed: 7.2 : 1. Drops cluster (45 % in patches ≥ 9 px, largest 705 px); rises
  do not (3 %, largest 17 px).
- Stability pair 15→21 Aug (both pre-storm): forest drops 0.05 % at 3 dB, rises 3.4 % (a wet/dry swing, not damage).
  202,262 unstable forest pixels are excluded from detection.
- Roads: 12 forest roads blocked at 3 dB (24 directed edges) before the pipeline's area/street filter; **0 after it**
  (all 12 are residential or outside the municipality). Dispatch therefore runs on the full road graph.
- Sections 1–5 below describe the earlier ~68 m Browser export and are kept for comparison.

## What the data is, and what it is not
- **Pre:** 21 Aug 2026, Sentinel-1**D**. **Post:** 27 Aug 2026, Sentinel-1**C**. Both IW GRD, relative orbit 153,
  descending (~04:42 UTC), **VV only**. Earlier Browser export: EPSG:4326, ~68 m pixels (2500 × 2368 px); now 20 m RTC
  (see the update above).
- **The 27 Aug image is 5 days after the storm.** The S1 layer is *hindsight*: a post-event update that can
  confirm damage and blocked roads once the satellite has passed. It is **not** a forecast input, and must not
  be presented as one. Any forecast skill claim must come from the model without S1.
- Pre and post come from two different satellites (S1D vs S1C) on the same track. Same geometry, but any
  inter-sensor calibration offset shows up as a global bias (see the −0.46 dB median below).
- No ground truth exists in the repo. Everything here is internal consistency checks, not accuracy.

## Method (blackout/s1_change.py)
10·log10(post/pre) of 3 × 3 box-filtered linear VV. A pixel is changed when VV **drops** by more than 3 dB
and it lies on an OSM forest polygon. Pixels whose 3 × 3 window touches nodata are dropped (bug B5 fix: the filter
used to average nodata zeros into valid neighbours and create fake drops at mask edges; on the committed rasters
nodata is NaN, so the fix doesn't change today's counts, but it matters for re-exports with 0-filled borders.
The test `test_nodata_edge_does_not_fake_drop` fails on the old code). A road (dispatch classes unclassified,
track, service, residential, tertiary) is blocked when more than 30 % of its 40 m samples have a changed pixel within
1 px, and at least 50 % of its samples lie within 1 px of forest.

Statistics are computed inside the municipality polygon (`area.gpkg`). The raster and the road graph also cover
neighbouring districts.

## 1. Drop vs rise asymmetry inside forest
Windthrow lowers VV. Speckle and moisture noise are roughly symmetric. 336,557 valid forest pixels:

| threshold | drop % | rise % | drop : rise | drop:rise after removing the median bias |
|---|---|---|---|---|
| 2 dB | 0.932 | 0.016 | 59 | 11 |
| 3 dB | 0.138 | 0.008 | 17 | 5.9 |
| 4 dB | 0.029 | 0.004 | 7.1 | 3.0 |

- The median forest ratio is **−0.46 dB** (std 0.52 dB): post is darker overall. That fits S1C/S1D calibration
  or moisture differences as well as damage, so the raw asymmetry overstates the signal. Even after centring,
  drops outnumber rises 6 : 1 at 3 dB.
- Clustering at 3 dB: 465 drop pixels form 97 patches (largest 56 px ≈ 0.26 km²), and 65 % of them sit in
  patches of 9 px or more. There are 27 rise pixels in 8 patches (largest 11 px). Patchy drops are what
  windthrow would look like. Isolated speckle would not form patches. The 3 × 3 smoothing also creates some
  clustering on its own, so the drop-vs-rise comparison is the fair one.

## 2. False-positive proxies
- **Non-forest pixels** (more than 1 px from forest, 88,724 px, mostly fields): drop rate 1.56 % at 3 dB, 11 × the
  forest rate. This is late-August harvest and ploughing, not storm damage. It is why the forest mask is needed.
  It is not a stable class, so it is an upper bound on non-storm change. The inputs have no stable land-cover
  class (no CLMS land cover; the OSM settlement polygons all lie outside the municipality), so no clean
  "stable surface" false-positive rate can be computed yet.
- **Road samples far from forest** (19,893 samples): 4.27 % have any 3 dB drop within 1 px, and 0.56 % a rise.
  Road samples near forest (30,168): 1.32 % drop, 0.18 % rise.
- **Rise-null for roads:** the same road rule applied to VV *rises* instead of drops "blocks" 2 roads, against
  45 for drops. If noise were symmetric, that would put the noise share of blocked roads at about 5 %. After
  removing the −0.46 dB bias it is 2 rise-null vs 41 blocked. Systematic effects such as harvest inside OSM
  forest, or urban changes next to urban forest, are not covered by this proxy.

## 3. Sensitivity of the blocked-road count
Undirected roads (the graph stores most roads twice, u→v and v→u; the pipeline's "86 road segments" = 86
directed edges = **45 roads**). 5,104 candidate roads.

| rule | blocked roads | rise-null |
|---|---|---|
| 2 dB, >30 % adj, ≥50 % forest | 98 | 16 |
| **3 dB, >30 %, ≥50 % (current)** | **45** | **2** |
| 4 dB, >30 %, ≥50 % | 23 | 1 |
| 3 dB, >20 %, ≥50 % | 50 | 4 |
| 3 dB, >50 %, ≥50 % | 24 | 0 |
| 3 dB, >30 %, ≥30 % | 47 | 2 |
| 3 dB, >30 %, ≥70 % | 37 | 2 |
| 3 dB centred on −0.46 dB, >30 %, ≥50 % | 41 | 2 |

The count roughly halves per dB of threshold, so the 3 dB number is a choice, not a measurement. The
forest-share rule matters little. The adjacency rule matters a lot. The full 3 × 3 × 4 grid is in the JSON.

## 4. Where the blocked roads are (important)
- **Only 5 of the 45 blocked roads lie inside Varėna municipality.** The other 40 are outside it, mostly town
  streets in **Alytus** (≈54.40 N 24.04 E: Vidzgirio g., Dainavos g., Tvirtovės g. next to the Vidzgiris urban
  forest) and **Druskininkai** (≈54.02 N 23.98 E).
- By class: 36 residential, 6 unclassified, 3 tertiary, **0 tracks**. The layer is meant to find fallen trees on
  forest tracks, but it currently flags urban residential streets next to OSM forest polygons. At ~68 m a 3 × 3
  window (~200 m) mixes buildings, gardens and trees. These are the most likely false positives.
- The 5 in-municipality roads (all residential): 54.21052, 24.58749 (Varėna town); 54.28024, 24.67150;
  54.35992, 24.64324; 54.35741, 24.85122 (Mokyklos g.); 54.35831, 24.85161.

## 5. Sample to hand-check (20 random blocked roads, seed = config.SEED)

**Status for issue #37:** the table below belongs to the earlier ~68 m export; it is not a visual validation of the current 20 m RTC data. On this checkout `data/raw/osm/forest.gpkg` and the road graph are absent, so `python -m blackout.s1_change --osm-dir data/raw/osm --no-write` reports a missing forest mask and cannot regenerate the sample. No 20 m road or patch has been classified here. Obtain the OSM inputs, regenerate the report, and inspect the 12 pre-filter roads and 10 largest drop patches against suitable imagery before recording results.
Open each point in Copernicus Browser (https://browser.dataspace.copernicus.eu, link format
`?zoom=15&lat=…&lng=…`). Compare Sentinel-2 L2A true colour before (≤ 21 Aug) and after (≥ 23 Aug, cloud-free)
2026, plus the S1 VV of 21 and 27 Aug. Record the outcome (fallen trees / clear-cut / no visible change /
cloudy) and the scene IDs in the last column.

| # | lat, lon (road midpoint) | class | name | length m | adj share | in municipality | OSM way | outcome + scene ID |
|---|---|---|---|---|---|---|---|---|
| 1 | 54.35992, 24.64324 | residential | - | 651 | 0.35 | yes | 262990842 | |
| 2 | 54.46032, 24.96963 | unclassified | Pušų g. | 363 | 0.4 | no | 204002593 | |
| 3 | 54.35741, 24.85122 | residential | Mokyklos g. | 213 | 0.5 | yes | 458637826 | |
| 4 | 54.35831, 24.85161 | residential | - | 70 | 1.0 | yes | 1509869560 | |
| 5 | 54.02912, 23.98379 | residential | Kaziulių g. | 208 | 0.67 | no | 1376409475 | |
| 6 | 54.40204, 24.03750 | residential | Tvirtovės g. | 221 | 0.67 | no | 407188390 | |
| 7 | 54.40094, 24.03740 | residential | Vingio g. | 12 | 1.0 | no | 1182643931 | |
| 8 | 54.40141, 24.03893 | residential | Skardžio g. | 225 | 0.33 | no | 97869402 | |
| 9 | 54.40069, 24.03733 | residential | Tvirtovės g. | 55 | 0.5 | no | 407188389 | |
| 10 | 54.39727, 24.09685 | residential | Pilėnų g. | 530 | 0.64 | no | 62283348 | |
| 11 | 54.39830, 24.09991 | unclassified | Druskininkų g. | 119 | 0.33 | no | 606105674 | |
| 12 | 54.39837, 24.09870 | residential | - | 101 | 1.0 | no | 1028311247 | |
| 13 | 54.36529, 24.14319 | unclassified | Alovėlės g. | 540 | 0.36 | no | 847304578 | |
| 14 | 54.38552, 24.03814 | residential | Dainavos g. | 145 | 0.5 | no | 87302767 | |
| 15 | 54.38482, 24.03895 | residential | Vidzgirio g. | 103 | 0.67 | no | 606077925 | |
| 16 | 54.30738, 24.01937 | unclassified | - | 172 | 0.8 | no | 900388533 | |
| 17 | 54.36567, 24.20602 | unclassified | Varsos g. | 279 | 0.71 | no | 346555418 | |
| 18 | 54.44555, 24.11830 | residential | Parko g. | 97 | 1.0 | no | 116881912 | |
| 19 | 54.41745, 24.01387 | residential | Putinų g. | 189 | 1.0 | no | 1567353505 | |
| 20 | 54.36566, 24.20821 | residential | Gėlių g. | 55 | 0.5 | no | 906748968 | |

Not done yet: an optical check. M2 asks for precision on this sample, and it can be reported only after
someone fills the last column.

## 6. Planned 20 m re-export (user action)
`python download/get_s1.py --howto` prints the Copernicus Browser steps and writes AOI GeoJSONs. Three dates of
orbit 153 descending: 15 Aug (expected S1C; fall back to 9 Aug, S1D, if absent), 21 Aug, and 27 Aug 2026.
Export VV and VH, raw bands, 32-bit float TIFF, WGS 84, 20 m. config.BBOX at 20 m is ~4070 × 3340 px, which can
need 4 tiles of ≤ 2500 px. Then run `--pack` (mosaic, crop to the municipality, one shared grid, int16 dB, about
≤ 18 MB per file worst case) and `--check` (offline: same grid, CRS and size, units, file size). With
`pre_early.tif` present, only pixels stable between 15 and 21 Aug can be flagged, and the JSON gains a non-storm
pair false-positive rate (`pre_pair_15_21Aug`). At 20 m the 3 × 3 window is 60 m. Expect more speckle per pixel
and re-run this report before trusting the thresholds.
