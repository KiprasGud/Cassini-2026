"""WP07 - CAMF (Galileo EWSS) structured-draft encoder/decoder.

Spec vectors below are the field-level examples printed in CAMF Issue 1.2 (March 2026),
https://www.gsc-europa.eu/sites/default/files/sites/all/files/EWSS-CAMF_in_force.pdf
The spec contains no complete 122-bit message, so whole-message vectors are self-generated
regression vectors (tests/fixtures/wp07/vectors.json).
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pytest

from blackout import ewss

FIX = Path(__file__).resolve().parent / "fixtures" / "wp07"
VECTORS = json.loads((FIX / "vectors.json").read_text(encoding="utf-8"))["vectors"]
SENT = "2026-08-22T12:00:00"   # Saturday


def _alert(**kw):
    a = json.loads(json.dumps(VECTORS[0]["alert"]))
    a.update(kw)
    return a


# --------------------------------------------------------------------------- field table
def test_fields_total_122_bits_in_spec_order():
    assert sum(f["bits"] for f in ewss.FIELDS) == 122
    expected = [("A1", 2), ("A2", 9), ("A3", 5), ("A4", 7), ("A5", 2), ("A6", 1), ("A7", 14),
                ("A8", 2), ("A9", 1), ("A10", 3), ("A11a", 5), ("A11b", 5), ("A12", 16),
                ("A13", 17), ("A14", 5), ("A15", 5), ("A16", 6), ("A17", 2), ("A18", 15)]
    assert [(f["id"], f["bits"]) for f in ewss.FIELDS] == expected
    # group sizes from §2.1 Figure 2: 16 / 9 / 17 / 14 / 49 / 17
    groups = [("A1", "A3"), ("A4", "A5"), ("A6", "A8"), ("A9", "A11b"), ("A12", "A16"), ("A17", "A18")]
    ids = [f["id"] for f in ewss.FIELDS]
    sizes = [sum(f["bits"] for f in ewss.FIELDS[ids.index(a):ids.index(b) + 1]) for a, b in groups]
    assert sizes == [16, 9, 17, 14, 49, 17]
    assert all(f["spec_ref"] for f in ewss.FIELDS)
    for sub in ewss.SUBFIELDS.values():
        assert sum(b for _, b in sub) == 15


# --------------------------------------------------------------------------- spec examples
def test_spec_example_onset_next_week_monday_0002():
    # §3.3.1: "the code 100000000000011 indicates ... Monday next week, ... 00:02 am"
    bits = "100000000000011"
    a6, a7 = int(bits[0], 2), int(bits[1:], 2)
    d = ewss.decode_onset(a6, a7)
    assert (d["week"], d["weekday"], d["time_utc"]) == ("next", "MONDAY", "00:02")
    assert ewss.encode_onset("2026-08-24T00:02:00", SENT) == (a6, a7)


def test_spec_example_time_of_week_table_ends():
    # Annex C §7: 00000000000001 = MONDAY 00:00, 10011101100000 = SUNDAY 11:59 PM
    assert ewss.encode_onset("2026-08-17T00:00:00")[1] == 0b00000000000001
    assert ewss.encode_onset("2026-08-23T23:59:00")[1] == 0b10011101100000
    assert ewss.decode_onset(0, 0)["time_of_week"] == "not used"


def test_spec_example_country_codes():
    # §3.5.1 example: A2 = '001101111' -> Japan; Annex C §2: '001111110' 126 Lithuania
    assert ewss.COUNTRIES[0b001101111] == "Japan"
    assert ewss.COUNTRIES[0b001111110] == "Lithuania" == ewss.COUNTRIES[ewss.COUNTRY_LITHUANIA]


def test_spec_example_library_version_7():
    # §3.5.2: "international library in its version 7 would be coded as 0110"
    h = ewss.encode_camf(_alert(), sent_utc=SENT)
    f = ewss.decode_fields(h)
    f["A9"], f["A10"] = 0, 7 - 1
    bits = ewss.to_bits(ewss.encode_fields(f))
    off = next(x["offset"] for x in ewss.FIELDS if x["id"] == "A9")
    assert bits[off:off + 4] == "0110"


def test_spec_example_hazard_codes():
    assert ewss.HAZARDS[0b0101100] == "GEO - Tsunami"                    # §2.3.2 example
    assert ewss.HAZARDS[0b1001101] == "MET - Storm or thunderstorm"      # §3.2.1
    assert ewss.HAZARDS[0b0110111] == "INFRASTRUCTURE - Emergency number outage"  # §18.4.30
    assert ewss.HAZARDS[0b0111100] == "INFRASTRUCTURE - Telephone line outage"
    assert ewss.HAZARDS[0b1110001] == "OTHER - Test alert"
    assert len(ewss.HAZARDS) - 1 == 113


@pytest.mark.parametrize("i,km", [(0, 0.216), (1, 0.292), (2, 0.395), (9, 3.269), (16, 27.035),
                                  (30, 1848.727), (31, 2500.0)])
def test_spec_axis_table(i, km):
    assert round(ewss.axis_length_km(i), 3) == km          # Annex C §14/§15


def test_spec_geometry_tables():
    assert round(-90 + 1 * ewss.LAT_STEP, 6) == -89.997253           # Annex C §12
    assert round(-180 + 2 * ewss.LON_STEP, 6) == -179.994507         # Annex C §13
    assert -90 + 0b111111 * ewss.AZ_STEP == 87.1875                  # Annex C §16
    assert -90 + 0b100000 * ewss.AZ_STEP == 0
    assert round(ewss.LAT_STEP / 8 * 7, 6) == 0.002403               # Annex C §18.1.1 C1 '111'
    assert [ewss.refined_axis_km(9, k) for k in (0,)] == [ewss.axis_length_km(9)]


def test_spec_b2_delta_table():
    h = ewss.encode_camf(_alert(), sent_utc=SENT)
    f = ewss.decode_fields(h)
    for c, expect in [(0b0000000, -10), (0b0111111, -0.15625), (0b1000000, 0.15625), (0b1111111, 10)]:
        f["A17"], f["A18"] = 1, (c << 8) | (c << 1)
        d = ewss.decode_camf(ewss.encode_fields(f))
        s = d["specific_settings"]
        assert math.isclose(s["hazard_centre_lat"] - d["area"]["lat"], expect, abs_tol=1e-5)


# --------------------------------------------------------------------------- bit layout
def test_bit_layout_matches_independent_construction():
    a = _alert()
    bits = ewss.to_bits(ewss.encode_camf(a, sent_utc=SENT))
    # built by hand from spec code tables
    a7 = 5 * 1440 + 18 * 60 + 1                       # Saturday 18:00 UTC
    head = ("01" + "001111110" + "00000" + "0110111" + "10" + "0" + f"{a7:014b}" + "00"
            + "0" + "000" + "01001" + "00010")
    assert bits[:len(head)] == head
    x = (a["lat"] + 90) / ewss.LAT_STEP
    i_lat = math.floor(x)
    assert bits[56:72] == f"{i_lat:016b}"
    assert bits[105:107] == "00"                      # A17 = B1
    assert len(bits) == 122


def test_spec_b4_outage_reserved_bits_vector():
    # CAMF 1.2 Annex C 18.4.30: D29 is 5 bits followed by 10 reserved bits.
    fields = {field["id"]: 0 for field in ewss.FIELDS}
    fields["A17"] = 0b11
    fields["A18"] = int("00101" + "0000000000", 2)
    encoded = ewss.encode_fields(fields)
    bits = ewss.to_bits(encoded)
    assert bits[105:107] == "11" and bits[107:122] == "001010000000000"
    assert ewss.decode_fields(encoded) == fields


def test_regression_vectors():
    for v in VECTORS:
        assert ewss.encode_camf(v["alert"], sent_utc=v["sent_utc"]) == v["hex"], v["name"]


# --------------------------------------------------------------------------- round trip
def test_round_trip_alerts():
    for v in VECTORS:
        a = v["alert"]
        h = ewss.encode_camf(a, sent_utc=SENT)
        assert len(h) == 32
        d = ewss.decode_camf(h, reference_utc=SENT)
        assert d["severity"] == a["severity"]
        assert d["hazard"] == "INFRASTRUCTURE - Emergency number outage"
        assert d["onset_utc"] == a["onset_utc"]
        assert d["country"] == "Lithuania"
        assert d["message_type"] == "Alert"
        tol = 0.0004 if d["specific_settings"]["type"] == "B1" else 0.0015
        assert abs(d["area"]["lat"] - a["lat"]) < tol and abs(d["area"]["lon"] - a["lon"]) < tol
        r = a["area"]["radius_km"]
        assert r <= d["area"]["radius_km"] < r * (1.05 if tol < 0.001 else 1.4)
        assert d["instruction_codes"] == {"A": "IC-A-10", "B": "IC-B-03"}
        assert "batteries" in d["instruction_en"]
        assert ewss.encode_fields(d["fields"]) == h


def test_round_trip_real_alerts_json():
    root = Path(__file__).resolve().parent.parent
    p = root / "web" / "data" / "alerts.json"
    if not p.exists():
        pytest.skip("no web/data/alerts.json")
    alerts = ewss.add_coords_from_villages(json.loads(p.read_text(encoding="utf-8")),
                                           root / "web" / "data" / "villages.geojson")
    for a in alerts:
        if a.get("lon") is None:
            continue
        d = ewss.decode_camf(ewss.encode_camf(a, sent_utc=SENT), reference_utc=SENT)
        assert (d["severity"], d["onset_utc"]) == (a["severity"], a["onset_utc"])


def test_round_trip_random_fields():
    rnd = random.Random(7)
    for _ in range(200):
        f = {x["id"]: rnd.randrange(2 ** x["bits"]) for x in ewss.FIELDS}
        assert ewss.decode_fields(ewss.encode_fields(f)) == f


def test_b4_outage_duration_and_next_week():
    v = VECTORS[1]
    d = ewss.decode_camf(v["hex"], reference_utc=SENT)
    assert d["specific_settings"]["type"] == "B4"
    assert d["specific_settings"]["outage_duration"] == "5 h <= duration < 10 h"
    assert d["onset"]["week"] == "next" and d["onset_utc"] == "2026-08-24T06:30:00"
    assert ewss.d29_code(None) == ewss.D29_UNKNOWN and ewss.d29_code(200) == 12


def test_mappings():
    assert ewss.severity_code("minor") == 0 and ewss.severity_code("extreme") == 3
    assert ewss.duration_code(None) == 0 and ewss.duration_code(5) == 1 and ewss.duration_code(30) == 0
    assert ewss.hazard_code("mobile network down") == ewss.HAZARD_TELEPHONE_LINE_OUTAGE


# --------------------------------------------------------------------------- errors / pipeline
def test_errors():
    a = _alert()
    a.pop("lon")
    with pytest.raises(ValueError):
        ewss.encode_camf(a)
    with pytest.raises(ValueError):
        ewss.encode_camf(_alert(onset_utc="2026-09-10T00:00:00"), sent_utc=SENT)
    with pytest.raises(ValueError):
        ewss.decode_camf("4fc06f20590122cd14916ea53012a401")     # pad bits set
    with pytest.raises(ValueError):
        ewss.decode_camf("abcd")
    with pytest.raises(ValueError):
        ewss.encode_camf(_alert(hazard="MET - Fog", outage_duration_h=3), sent_utc=SENT)


def test_annotate_registers_simulated_provenance():
    from blackout import sources
    alerts = [_alert(), {"area": {"village": "x"}, "onset_utc": SENT}]
    ewss.annotate(alerts, sent_utc=SENT)
    assert len(alerts[0]["camf_hex"]) == 32 and "camf_hex" not in alerts[1]
    assert sources.PROVENANCE["ewss_camf"]["status"] == "SIMULATED"


def test_cli_runs(capsys):
    assert ewss.main([]) == 0
    assert "CAMF-structured draft" in capsys.readouterr().out
