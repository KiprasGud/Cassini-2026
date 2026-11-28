# Galileo EWSS / CAMF: our "CAMF-structured draft" encoder

`blackout/ewss.py` turns each alert in `web/data/alerts.json` into a 122-bit Emergency Warning Message (EWM)
laid out according to the **Common Alert Message Format (CAMF)**. It returns the message as a hex string.

**Honesty label.** This is a **CAMF-structured draft**, not a certified, bit-exact CAMF implementation.
The field layout, bit lengths, value tables and formulas all come from the published spec (sources below).
A few values have no published entry (provider ID, library version). The spec also contains no complete
example message to check our output against. The broadcast is **SIMULATED**: EUSPA describes Galileo EWSS as
under development, not operational.

## Sources

| What | URL |
|---|---|
| CAMF spec in force: *EWSS Common Alert Message Format, Issue 1.2, March 2026* (EC / Japan Cabinet Office) | https://www.gsc-europa.eu/sites/default/files/sites/all/files/EWSS-CAMF_in_force.pdf |
| GSC page listing it ("Galileo EWSS in force Reference Documents") | https://www.gsc-europa.eu/node/7779 |
| Previous issue, v1.1 (Dec 2025, archived, not used) | https://www.gsc-europa.eu/node/7828 |
| Service status: EUSPA EWSS page ("currently under development") | https://www.euspa.europa.eu/galileo-ewss |

All "§" references below point to sections of Issue 1.2. Hazard names and instruction texts in the code are
excerpts from it. Source: Common Alert Message Format Specification. © European Union/Japan Cabinet Office, 2026.

I found no CAMF test vectors on gsc-europa.eu or in the wider web search. The spec gives only field-level
examples, and those are what the tests check.

## Field table (`ewss.FIELDS`)

Fields are sent in this order, MSB first. The total is 122 bits (§1.3 "EWM: the 122-bit code", §2.1 Figure 2).

| Offset | Field | Bits | Content | Spec | Our value for a village alert |
|---|---|---|---|---|---|
| 0 | A1 Message type | 2 | 00 Test, 01 Alert, 10 Update, 11 All Clear | §3.1.1, Annex C §1 | 01 Alert |
| 2 | A2 Country/region | 9 | ISO-3166-based list; Lithuania = `001111110` (126), Japan = `001101111` (111) | §3.1.2, Annex C §2 | 126 Lithuania |
| 11 | A3 Provider identifier | 5 | 32 issuing authorities per country. **Annex C §3 lists all codes as "Reserved"** | §3.1.3, Annex C §3 | **0 = placeholder** |
| 16 | A4 Hazard category & type | 7 | 113 types (0 = not used, 114–127 reserved) | §3.2.1, Annex C §4 | 55 `0110111` INFRASTRUCTURE – Emergency number outage |
| 23 | A5 Severity | 2 | 00 Unknown, 01 Moderate, 10 Severe, 11 Extreme ("minor" maps to Unknown) | §3.2.2, Annex C §5 | from `severity` |
| 25 | A6 Onset week | 1 | 0 current week, 1 next week (weeks run Mon 00:00 to Sun 23:59 UTC) | §3.3.1, Annex C §6 | relative to the send time |
| 26 | A7 Onset time of week | 14 | minute of week + 1 (0 = not used, >10080 reserved) | §3.3.1, Annex C §7 | from `onset_utc` |
| 40 | A8 Duration | 2 | 00 Unknown, 01 <6 h, 10 6–12 h, 11 12–24 h | §3.3.2, Annex C §8 | 00 Unknown, unless `duration_h` is given |
| 42 | A9 Library type | 1 | 0 international, 1 country/region | §3.5.1, Annex C §9 | 0 |
| 43 | A10 Library version | 3 | 000 = #1 … 111 = #8 | §3.5.2, Annex C §10 | **#1, assumed** |
| 46 | A11 Instruction, list A | 5 | 32 entries, IC-A-01…32 (code+1) | §3.5.3, Annex C §11 | `01001` IC-A-10 "Prepare emergency food and relief material … batteries" |
| 51 | A11 Instruction, list B | 5 | 32 entries, IC-B-01…32 | §3.5.3, Annex C §11 | `00010` IC-B-03 "Find out the location of the information points set up by the authorities …" |
| 56 | A12 Ellipse centre lat | 16 | −90 + i·180/(2¹⁶−1) ° (0.002746°, about 305 m) | §3.6.1, Annex C §12 | village point |
| 72 | A13 Ellipse centre lon | 17 | −180 + i·360/(2¹⁷−1) ° | §3.6.2, Annex C §13 | village point |
| 89 | A14 Semi-major axis | 5 | log10 L(i) = log10 Lmin + i/31·(log10 Lmax − log10 Lmin), Lmin ≈ 0.216 km, Lmax = 2500 km | §3.6.3, Annex C §14 | covers `radius_km` |
| 94 | A15 Semi-minor axis | 5 | same formula as A14 | §3.6.4, Annex C §15 | same as A14 (circle) |
| 99 | A16 Azimuth | 6 | −90 + i·180/2⁶ °, measured from East towards North | §3.6.5, Annex C §16 | `100000` = 0° |
| 105 | A17 Type of specific settings | 2 | 00 B1, 01 B2, 10 B3, 11 B4 | §3.7, Annex C §17 | B1 by default (§3.7 note) |
| 107 | A18 Specific settings | 15 | layout depends on A17, see the next table | §3.7.1–3.7.4, Annex C §18 | |

A18 sub-fields (`ewss.SUBFIELDS`). "Bits 0–2" is read as the first three bits after A17.

| A17 | Sub-fields (A18 bit ranges) | Spec | Encoder | Decoder |
|---|---|---|---|---|
| B1 | C1 lat refine 0–2 (+j·Δlat/8), C2 lon refine 3–5, C3 major refine 6–8, C4 minor refine 9–11, reserved 12–14 | §3.7.1, Annex C §18.1 | yes (default) | yes |
| B2 | C5 Δlat 0–6, C6 Δlon 7–13 (±10° in steps of 20/2⁷ °, with no zero step), reserved 14 | §3.7.2, Annex C §18.2 | no | yes |
| B3 | C7 shift 0–1, C8 homothetic factor 2–4 ((k+1)/4), C9 bearing 5–9 (k·11.25°), C10 list-C instruction 10–14 | §3.7.3, Annex C §18.3 | no | factors only (no geometry, no list-C texts) |
| B4 | for INFRASTRUCTURE outage hazards (codes 55, 56, 57, 58, 60): D29 outage estimated duration 0–4 (13 classes + Unknown), reserved 5–14 | §3.7.4, Annex C §18.4.30, §18.4.35.29 | yes, when `outage_duration_h` is given | yes; other B4 hazards return raw bits |

### How we checked the tables against the spec
- **Lmin.** §3.6.3 prints Lmin = 0.216 km, but the A14/A15 table is built from the unrounded value
  (√2/2)·πR/(2¹⁶−1) = 0.21620 km, with R = 6378.137 km (§3.6.1). With 0.216 only rows 0–2 come out right;
  with 0.21620 all 32 rows match Annex C §14 to 3 decimals. We use the unrounded value.
- **A13 bit count.** The prose in §3.6.2 says "coded on 16 bits", but the formula, the 17-bit table codes and
  the 49-bit target-area total all say 17. We use 17.
- **Symbol loss in C3/C4.** The PDF typesets the C3/C4 formula with symbols our text extraction lost. We
  rebuilt it as L(i,k) = L(i) − k/8·ΔL(i), with ΔL(i) = L(i) − L(i−1) (ΔL(0) = L(0)). The table's
  interpolation factors 0…0.875 back this up, but the formula is a reconstruction and is flagged as such.
- **Copied tables.** We copied the C1, C5, C8, C9, A7 and A16 tables from Annex C, and the tests check a
  few rows of each.

## Mapping our alert dict to CAMF
| Alert key | CAMF | Notes |
|---|---|---|
| `hazard` (free text "Loss of mobile network and 112 access…") | A4 = 55 Emergency number outage | The closest A4 entry. Alternatives are 60 Telephone line outage and 58 Power outage. Override with `hazard_code`. |
| `severity` | A5 | |
| `onset_utc` | A6 + A7 | A6 needs the send time. The pipeline passes `config.STORM_START_UTC`. |
| `area.radius_km` + `lon`/`lat` | A12–A16 + B1 | A circle is an ellipse with LM = Lm. We use the smallest code that still covers the radius: 3 km encodes as 3.056 km, and the centre is accurate to about 0.000343° (≈ 38 m). |
| — | A8 | The alerts carry no expected duration, so we send "Unknown". §3.3.2 then requires a later "All Clear" message. |
| `outage_duration_h` (optional) | A17 = B4, D29 | Gives up the B1 refinement (centre about 305 m). |
| `instruction_lt` / `instruction_en` (free text) | **not encodable** | §3.5: "it is not possible to broadcast free text in the GNSS signals". Only library codes A11 (and C10 for a secondary ellipse) can be sent. |
| `probability`, `sender` text, village name, help-point name and distance | **not encodable** | CAMF has no fields for these. |
| `status`, `format` | — | Labels only. The decoder sets `status` = SIMULATED and `format` = "CAMF-structured draft …". |

## What fits in one message, and what does not
- **Fits** (122 bits): who issued it (country plus provider number), the hazard type (113-entry list),
  severity, onset to the minute up to the end of next week, a 4-class duration, two pre-defined
  instructions (one from list A, one from list B), an ellipse target area, plus *one* of B1 (finer
  geometry), B2 (hazard centre), B3 (a secondary ellipse, e.g. a safe zone with its own list-C
  instruction) or B4 (hazard details, such as outage duration).
- **Does not fit:** free text, place names, the name of our help point, probabilities, URLs, more than
  two instructions. In the "evacuation" configuration (§3.7.3, Figure 11) a B3 secondary ellipse could mark
  the help point as a safe zone. This draft does not do that, because the alert dict has no coordinates for
  the help point.

## How a Lithuanian-language instruction reaches the user
Instructions go out as library codes, never as text. The receiver looks the codes up in its pre-installed
library and shows them in the device language. The international library exists in 25 languages, and
Lithuanian is one of them (§3.5.1, footnote 6); devices in other languages fall back to English. Issue 1.2
prints only the English texts, which is why our decoder can only show `instruction_en`. Our tailored
`instruction_lt` sentence ("Artimiausias pagalbos punktas: …") cannot be sent over EWSS. Two other routes
exist: Lithuania could publish a country library (A9 = 1, §3.5.1 note), or the text could go out over
another channel.

## Assumptions and unverified points (do not claim these as spec-compliant)
1. **A3 provider ID = 0**: a placeholder, because Annex C §3 lists every code as "Reserved". §1.3 says
   reserved values "shall not be encoded by senders", so a real message would need a provider list for
   Lithuania first.
2. **A10 library version = #1**: the spec does not say which version number the current library has.
3. **Bit order.** Fields are MSB first, in A1…A18 order. The spec's examples support this: §3.3.1 gives A6+A7
   as `100000000000011`, and §3.5.2 gives A9+A10 = `0110`. Inside A18, "bit 0" is the first bit after A17,
   as the field diagrams draw it.
4. **Hex form.** We append 6 zero bits after the 122 bits, giving 128 bits = 32 hex digits. The spec defines
   no hex form and no way of packing the message into the Galileo signal (§1.1). That is left to the Galileo
   OS SIS ICD and is not done here.
5. **No complete test message.** The spec has none, so `tests/fixtures/wp07/vectors.json` holds
   self-generated regression vectors, not official ones.
6. **A11 code 00000.** The list tables label it "reserved" (IC-A-01 and IC-B-01), but the §3.5.3 note talks
   about a "null" (empty) value. We never send 00000.
7. **C3/C4 formula** reconstructed (see above). **B3 geometry** is not computed.
8. **A1 = Alert.** The message is a realistic Alert. If such bits were ever transmitted for a demo, A1 would
   have to be 00 Test (or A4 = 113 OTHER – Test alert). The `message_type` key overrides it.

## Usage
```python
from blackout import ewss
hex_str = ewss.encode_camf(alert, sent_utc="2026-08-22T12:00:00")  # alert needs lon/lat
d = ewss.decode_camf(hex_str, reference_utc="2026-08-22T12:00:00")
ewss.annotate(alert_list, sent_utc=config.STORM_START_UTC)        # adds camf_hex, registers provenance
```
CLI: `python -m blackout.ewss` reads `web/data/alerts.json` and takes coordinates from
`web/data/villages.geojson`. It prints one hex string per alert, followed by its decoded summary.
