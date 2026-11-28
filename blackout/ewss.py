"""Galileo EWSS Common Alert Message Format (CAMF) encoder/decoder - "CAMF-structured draft".

Specification used (the only source for every bit length, enumeration and formula below):
  "Common Alert Message Format (CAMF)", EWSS, Issue 1.2, March 2026, European Commission / Japan
  Cabinet Office. https://www.gsc-europa.eu/sites/default/files/sites/all/files/EWSS-CAMF_in_force.pdf
  (listed on https://www.gsc-europa.eu/node/7779). Section numbers below refer to that document.
  Excerpts (hazard names, instruction texts) - Source: Common Alert Message Format Specification.
  (c) European Union/Japan Cabinet Office, 2026.

What is verified against the spec: the 122-bit Emergency Warning Message (EWM) layout - field order
A1..A18, every bit length, the value tables / formulas of A1, A2 (Lithuania and a few neighbours),
A4 (all 113 hazards), A5-A16, A17, B1 (C1-C4), B2 (C5-C6), B3 sub-field split, B4/D29 for the
INFRASTRUCTURE outage hazards, and the international instruction library lists A and B (EN text).

What is NOT verified / chosen by us (see docs/EWSS.md "Assumptions"):
  * A3 provider identifier: Annex C §3 marks all 32 codes "Reserved" (lists are per country and none
    is published for Lithuania). We encode placeholder 0.
  * A10 library version: the spec does not state which version number the current library has. We
    encode #1 (code 000).
  * Bit numbering inside A18 ("bits 0-2" etc.): we take bit 0 as the first (left-most) bit after A17,
    as the field diagrams in §3.7 / Annex C §18 draw it; MSB-first within every field, as the
    spec's own examples (§3.3.1 '100000000000011', §3.5.2 '0110') read.
  * Hex rendering: the spec defines bits, not hex, and no signal encapsulation (§1.1). We append 6
    zero bits to reach 128 bits = 32 hex digits. This padding is our convention.
  * No complete 122-bit test message exists in the spec, so whole-message bit-exactness is
    unverified; field-level examples from the spec are tested in tests/test_ewss.py.
The broadcast itself is SIMULATED: Galileo EWSS is not operational.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SPEC = "EWSS Common Alert Message Format (CAMF) Issue 1.2, March 2026"
SPEC_URL = "https://www.gsc-europa.eu/sites/default/files/sites/all/files/EWSS-CAMF_in_force.pdf"
FORMAT_LABEL = "CAMF-structured draft (CAMF Issue 1.2 field layout, 122 bits; not certified bit-exact)"
STATUS_LABEL = "SIMULATED - Galileo EWSS not yet operational"

MESSAGE_BITS = 122            # §1.3 / §2.1
PAD_BITS = 6                  # our convention: 122 + 6 = 128 bits = 32 hex digits
HEX_DIGITS = (MESSAGE_BITS + PAD_BITS) // 4

# ---- our defaults (placeholders where the spec gives no value; see module docstring)
COUNTRY_LITHUANIA = 126       # Annex C §2: '001111110' = 126 = Lithuania
PROVIDER_ID_PLACEHOLDER = 0   # Annex C §3: all codes 'Reserved' - no Lithuanian provider list published
LIBRARY_VERSION = 1           # A10 #1 (code 000) - current version number not stated in the spec
DEFAULT_INSTRUCTION_A = 0b01001  # IC-A-10: prepare emergency supplies of water, food, cash, batteries
DEFAULT_INSTRUCTION_B = 0b00010  # IC-B-03: find out the location of the information points

# ----------------------------------------------------------------------------- field table
# (id, name, bits, meaning, spec reference). Order = transmission order (§2.1 Figure 2, §3).
_F = [
    ("A1", "message_type", 2, "Test / Alert / Update / All Clear", "§3.1.1; Annex C §1"),
    ("A2", "country_region", 9, "Country/region (ISO 3166 based list, 512 entries)", "§3.1.2; Annex C §2"),
    ("A3", "provider_id", 5, "Issuing authority within A2 (32 per country/region)", "§3.1.3; Annex C §3"),
    ("A4", "hazard", 7, "Hazard category & type (113 types)", "§3.2.1; Annex C §4"),
    ("A5", "severity", 2, "Unknown / Moderate / Severe / Extreme", "§3.2.2; Annex C §5"),
    ("A6", "onset_week", 1, "Hazard onset week: current / next", "§3.3.1; Annex C §6"),
    ("A7", "onset_time_of_week", 14, "Minute of week + 1 (0 = not used), UTC", "§3.3.1; Annex C §7"),
    ("A8", "duration", 2, "Unknown / <6 h / 6-12 h / 12-24 h", "§3.3.2; Annex C §8"),
    ("A9", "library_type", 1, "International (0) / country-region (1) library", "§3.5.1; Annex C §9"),
    ("A10", "library_version", 3, "Library version #1..#8", "§3.5.2; Annex C §10"),
    ("A11a", "instruction_a", 5, "Instruction list A (A11 bits 0-4)", "§3.5.3; Annex C §11"),
    ("A11b", "instruction_b", 5, "Instruction list B (A11 bits 5-9)", "§3.5.3; Annex C §11"),
    ("A12", "ellipse_lat", 16, "Ellipse centre latitude, -90 + i*180/(2^16-1) deg", "§3.6.1; Annex C §12"),
    ("A13", "ellipse_lon", 17, "Ellipse centre longitude, -180 + i*360/(2^17-1) deg", "§3.6.2; Annex C §13"),
    ("A14", "semi_major", 5, "Semi-major axis, log scale 0.216..2500 km", "§3.6.3; Annex C §14"),
    ("A15", "semi_minor", 5, "Semi-minor axis, log scale 0.216..2500 km", "§3.6.4; Annex C §15"),
    ("A16", "azimuth", 6, "Ellipse azimuth, -90 + i*180/2^6 deg (East->North)", "§3.6.5; Annex C §16"),
    ("A17", "specific_type", 2, "B1 / B2 / B3 / B4 selector for A18", "§3.7; Annex C §17"),
    ("A18", "specific_settings", 15, "Content depends on A17 (B1..B4)", "§3.7.1-3.7.4; Annex C §18"),
]
FIELDS: list[dict] = []
_off = 0
for _id, _name, _bits, _meaning, _ref in _F:
    FIELDS.append({"id": _id, "name": _name, "bits": _bits, "offset": _off, "meaning": _meaning,
                   "spec_ref": _ref, "layout": "per spec"})
    _off += _bits
assert _off == MESSAGE_BITS, _off
_BY_ID = {f["id"]: f for f in FIELDS}
_BY_ID["A3"]["value_note"] = "UNCONFIRMED value: no provider list published; placeholder 0"
_BY_ID["A10"]["value_note"] = "UNCONFIRMED value: current library version not stated; #1 assumed"
_BY_ID["A18"]["value_note"] = "bit 0 = first bit after A17 (from field diagrams)"

# A18 sub-fields: (name, bits) in order from A18 bit 0. Annex C §18.1-18.4.
SUBFIELDS = {
    "B1": [("C1_lat_refine", 3), ("C2_lon_refine", 3), ("C3_major_refine", 3),
           ("C4_minor_refine", 3), ("reserved", 3)],
    "B2": [("C5_dlat", 7), ("C6_dlon", 7), ("reserved", 1)],
    "B3": [("C7_shift", 2), ("C8_homothetic", 3), ("C9_bearing", 5), ("C10_instruction", 5)],
    "B4_outage": [("D29_outage_duration", 5), ("reserved", 10)],   # §18.4.30
}

# ----------------------------------------------------------------------------- value tables
MESSAGE_TYPES = ["Test", "Alert", "Update", "All Clear"]                       # Annex C §1
SEVERITIES = ["unknown", "moderate", "severe", "extreme"]                      # Annex C §5
DURATIONS = ["Unknown", "< 6 h", "6 h <= d < 12 h", "12 h <= d < 24 h"]       # Annex C §8
LIBRARY_TYPES = ["International library", "Country/region library"]           # Annex C §9
SPECIFIC_TYPES = ["B1", "B2", "B3", "B4"]                                      # Annex C §17
WEEKDAYS = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]

# Annex C §2 - subset (codes read from the table; the full list has 249 countries + 3 international).
COUNTRIES = {33: "Belarus", 111: "Japan", 122: "Latvia", 126: "Lithuania", 176: "Poland",
             500: "EU Organisations", 501: "UN Organisations", 502: "International"}

# Annex C §4, index = 7-bit code. 0 = not used, 114..127 reserved.
HAZARDS = [
    "not used",
    "CBRNE - Air strike", "CBRNE - Attack on IT systems", "CBRNE - Attack with nuclear weapons",
    "CBRNE - Biological hazard", "CBRNE - Chemical hazard", "CBRNE - Explosive hazard",
    "CBRNE - Meteorite impact", "CBRNE - Missile attack", "CBRNE - Nuclear hazard",
    "CBRNE - Nuclear power station accident", "CBRNE - Radiological hazard",
    "CBRNE - Satellite/space re-entry debris", "CBRNE - Siren test",
    "ENVIRONMENT - Acid rain", "ENVIRONMENT - Air pollution",
    "ENVIRONMENT - Contaminated drinking water", "ENVIRONMENT - Gas leak",
    "ENVIRONMENT - Marine pollution", "ENVIRONMENT - Noise pollution",
    "ENVIRONMENT - Plague of insects", "ENVIRONMENT - River pollution",
    "ENVIRONMENT - Suspended dust", "ENVIRONMENT - UV radiation",
    "FIRE - Conflagration", "FIRE - Fire brigade deployment", "FIRE - Fire gases",
    "FIRE - Forest fire", "FIRE - Fumes", "FIRE - Odour nuisance", "FIRE - Risk of fire",
    "FIRE - Structure fire / Industrial fire",
    "GEO - Ash fall", "GEO - Avalanche risk", "GEO - Crack in the ground/sinkhole",
    "GEO - Debris flow", "GEO - Earthquake", "GEO - Geomagnetic or solar storm",
    "GEO - Glacial ice avalanche", "GEO - Landslide", "GEO - Lava flow", "GEO - Pyroclastic flow",
    "GEO - Snowdrifts", "GEO - Tidal wave", "GEO - Tsunami", "GEO - Volcanic mud flow",
    "GEO - Volcano eruption", "GEO - Wind/wave/storm surge",
    "HEALTH - Epizootic", "HEALTH - Food safety alert", "HEALTH - Health hazard",
    "HEALTH - Pandemic", "HEALTH - Pest infestation", "HEALTH - Risk of infection",
    "INFRASTRUCTURE - Building collapse", "INFRASTRUCTURE - Emergency number outage",
    "INFRASTRUCTURE - Gas supply outage", "INFRASTRUCTURE - Outage of IT systems",
    "INFRASTRUCTURE - Power outage", "INFRASTRUCTURE - Raw sewage",
    "INFRASTRUCTURE - Telephone line outage",
    "MET - Black Ice", "MET - Coastal flooding", "MET - Cold wave", "MET - Derecho",
    "MET - Drought", "MET - Dust storm", "MET - Floating ice / icebergs", "MET - Flood",
    "MET - Fog", "MET - Hail", "MET - Heat wave", "MET - Lightning", "MET - Pollens",
    "MET - Rainfall", "MET - Snow storm / blizzard", "MET - Snowfall",
    "MET - Storm or thunderstorm", "MET - Thawing", "MET - Tornado",
    "MET - Tropical cyclone (hurricane)", "MET - Wind chill/frost",
    "MET - Tropical cyclone (typhoon)",
    "RESCUE - Dam failure or bursting of a dam", "RESCUE - Dike failure or bursting of a dike",
    "RESCUE - Explosive ordnance disposal", "RESCUE - Factory accident", "RESCUE - Mine hazard",
    "SAFETY - Bomb/ammunition discovery", "SAFETY - Demonstration",
    "SAFETY - Hazardous material accident", "SAFETY - Life Threatening situation",
    "SAFETY - Major event", "SAFETY - Missing person/abduction", "SAFETY - Risk of explosion",
    "SAFETY - Safety warning", "SAFETY - Undefined flying object", "SAFETY - Unidentified animal",
    "SECURITY - Chemical attack", "SECURITY - Guerrilla attack", "SECURITY - Hijack",
    "SECURITY - Shooting or danger due to weapons", "SECURITY - Special forces attack",
    "SECURITY - Terrorism",
    "TRANSPORT - Aircraft crash", "TRANSPORT - Bridge collapse",
    "TRANSPORT - Dangerous goods accident", "TRANSPORT - Inland waterway transport accident",
    "TRANSPORT - Nautical disaster/Maritime/Marine Security", "TRANSPORT - Oil spill",
    "TRANSPORT - Road traffic incident", "TRANSPORT - Train/rail accident",
    "TRANSPORT - Tunnel accident",
    "OTHER - Test alert",
]
assert len(HAZARDS) == 114 and HAZARDS[44] == "GEO - Tsunami" and HAZARDS[77].startswith("MET - Storm")
HAZARD_EMERGENCY_NUMBER_OUTAGE = 55   # '0110111' (Annex C §4 and §18.4.30)
HAZARD_TELEPHONE_LINE_OUTAGE = 60     # '0111100'
HAZARD_POWER_OUTAGE = 58              # '0111010'
OUTAGE_HAZARDS = {55, 56, 57, 58, 60}  # B4 -> D29 applies (§18.4.30)

# Annex C §11, international library, English. Index = 5-bit code; None = 'reserved'.
LIST_A = [
    None,
    "You are in the danger zone, leave the area immediately. Listen to radio or media for directions and information.",
    "You are in the danger zone, leave the area immediately and reach the evacuation point indicated by the area plotted in yellow. Listen to radio or media for directions and information.",
    "Seek shelter in a building immediately. Stay under cover and stay informed.",
    "Seek out a cellar or interior rooms on lower floors.",
    "If you are in an alpine terrain, start descending immediately and seek for shelter.",
    "Quickly move into interior rooms. If you are in a vehicle: Stop driving immediately on the edge of the road. If a building is nearby, seek shelter in that building.",
    "If you are in open terrain and you cannot find shelter, lie face-down on the ground and protect your head and neck with your hands, in a hollow where possible",
    "Prepare for evacuation. Take only the essentials with you, especially ID cards, passport, credit cards and cash. Evacuate only after the instruction of the emergency authorities.",
    "Prepare emergency food and relief material: Check and restock your equipment and supplies of water, food, medicine, cash and batteries.",
    "Stay away from glass surfaces such as windows and glass doors. There is a risk of injury from glass splinters.",
    "Reduce your power consumption to a minimum.",
    "Reduce your water consumption to a minimum.",
    "Boil water before drinking it or using it in the kitchen.",
    "Keep at least one metre away from any conversation partners. Avoid physical contact with other people such as kissing and shaking hands. Wash your hands regularly and thoroughly.",
    "Do not drink any tap water. Avoid any skin contact with tap water. Only drink mineral water from a bottle. Turn off the water supply to your house.",
    "Watch out for escaping gas. This can be indicated by hissing noises or a typical gas odour. Do not use matches, lighters or the like: naked flames in combination with leaking gas can lead to explosions and fires.",
    "Do not go outside and do not use your car.",
    "Do not touch any objects that seem suspicious to you. Debris can cause additional hazards such as fires and explosions. Inform the emergency services about damage and debris.",
    "Do not enter smoke-filled rooms. Deadly gases can form there.",
    "Do not enter cellars or underground car parks.",
    "Do not leave pets or livestock outside.",
    "Do not touch any dead animals. Report any findings of dead wild animals to the authorities.",
    "Avoid driving",
    "Avoid all items with metal parts such as umbrellas and bicycles. Do not bathe or shower during a thunderstorm. Bathing and showering can be life-threatening.",
    "Avoid rooms directly underneath the roof truss. Avoid very large rooms, such as halls, in which the ceiling is not supported by pillars.",
    "Avoid going outdoors. Keep away from trees, towers and masts. Keep at least 20 m away from power lines. Watch out for flying objects and falling objects.",
    "Avoid the danger area",
    "Avoid going out when it is not necessary",
    "This is only a test. You do not have to take any action or to adopt any particular sheltering behaviour",
    "This replaces the warning previously in effect for this area.",
    "Conditions have improved and are no longer expected to meet alert criteria.",
]
LIST_B = [
    None,
    "Check with the weather services and local authorities for additional information",
    "Find out the location of the information points set up by the authorities on official channels (radio, internet, TV, social networks...)",
    "Sensitive or vulnerable people should not go out unless they must.",
    "Rescue operation under process by security forces and emergency services. Avoid moving to facilitate security and emergency actions.",
    "Protect the most vulnerable and hear from your loved ones. Be aware of their special needs and support, as required. If you notice distressed or vulnerable persons, call the emergency services. Provide first aid if necessary but do not put yourself in any danger.",
    "Pay attention to announcements made by the police, fire brigade and by officials.",
    "Stay aware, keep listening to official instructions broadcast on the radio, television, websites and social networks pages",
    "If you need help leaving your home, call the emergency services.",
    "Only make phone calls in serious emergencies to avoid overloading the mobile network.",
    "Extreme intensity weather phenomena expected. The weather is very dangerous and implies high level of threat to health, even the life hazard. BE AWARE and keep up to date with the latest weather forecast.",
    "Severe weather expected. BE PREPARED. Take precautions and keep up to date with the latest weather forecast. Severe damages to people and properties may occur, especially to those vulnerable or in exposed areas.",
    "Moderate intensity weather phenomena expected. BE AWARE, keep up to date with the latest weather forecast. Moderate damages to people and properties may occur, especially to those vulnerable or in exposed areas",
    "BE PREPARED to protect yourself and your property. Flooding of properties and transport networks is expected. Disruption to power, communications and water supplies are possible. Evacuation may be required. Dangerous driving conditions due to reduced visibility and aquaplaning",
    "Do not go near or in flooded waters. Do not walk or drive on a submerged road. Flood waves may surprise you, the river bank may collapse or you could be sucked in a manhole or hit by a floating debris. Keep drains and shafts clear so that the water can drain away. Secure and/or move assets away from vulnerable area (car along the river, basements).",
    "Take shelter in the most resistant part of a permanent building, a municipal shelter if possible, and keep away from windows. BE AWARE of the \"eye of the storm\", the calm area in its centre. It will be followed by an inversion and the strengthening of winds. Do not go outside and do not use your car. Wait until the alert is over.",
    "TAKE PRECAUTIONS, High temperatures are expected. Protect yourself from the heat and avoid physical and sports activities. Wet your body several times a day. Drink plenty of water and eat light food.",
    "Forest fire danger. Under these conditions fires may develop and spread rapidly resulting in damage to property and possible loss of human and/or animal life. Do not throw away any burning cigarettes or matches to the environment. Do not make a fire outdoors. Do not light any fireworks. Do not barbeque in open places. Vegetation is easily ignited and large areas may be affected. Follow the instructions from the local authorities.",
    "Risks of fire. Use permanent fireplaces when barbecuing. Make sure your fire is completely extinguished before you leave. Only light fireworks with the permission of the municipality, keep a safe distance from the forest and have water to hand.",
    "Keep as far away as possible from coastal areas, beaches and rivers. Get immediately to the highest ground possible and wait until the alert is over. If you are in danger of being overtaken by waves, climb onto a roof or up a solid tree, or cling on to a floating object carried along by the water.",
    "Do not go to sea and keep as far away as possible from the coast and wait until the alert is over. If you are at sea, don't return to port. Keep away from the coast. Waves are much less dangerous out at sea.",
    "Leave the affected area immediately and seek higher ground or move to higher parts of the building. Listen to radio or media for directions and information",
    "Indoors: during the quake, take shelter near a wall or a solid piece of furniture. Outside: during the quake, keep away from anything that might collapse. In a car: during the quake, stop as far away from buildings as you can. After, be prepared for aftershocks. If you are indoor, leave by the stairs.",
    "Leave the impact site immediately and cover your mouth and nose with improvised respiratory protection (cloth, garment, surgical mask). This protects you from dust, but not from gaseous hazardous substances. Seek out a building. Move wherever possible at a right angle to the wind direction as this is the quickest way to leave the danger zone with a possible cloud of hazardous substances.",
    "Switch off the ventilation and air conditioning systems. Close all windows, doors and shutters. Cover your mouth and nose and breathe through a facemask or an improvised respiratory protection (cloth, garment, surgical mask) if the air is filled with smoke and ashes",
    "Have iodine tablets ready. DO NOT take the iodine tablets now. If this becomes necessary, we will inform you in good time.",
    "Take the iodine tablets NOW according to the package insert.",
    "Avoid watering your plants during the hottest hours, avoid using water for secondary uses such as washing your car.",
    "Seek shelter if you cannot leave the area immediately.",
    None,
    None,
    "This replaces the warning previously in effect for this area.",
]
assert len(LIST_A) == 32 and len(LIST_B) == 32

# Annex C §18.4.35.29, D29 outage estimated duration: (code, label, upper bound in hours).
D29 = [
    (0, "0 < duration < 30 min", 0.5), (1, "30 min <= duration < 45 min", 0.75),
    (2, "45 min <= duration < 1 h", 1.0), (3, "1 h <= duration < 1 h 30 min", 1.5),
    (4, "1 h 30 min <= duration < 2 h", 2.0), (5, "2 h <= duration < 3 h", 3.0),
    (6, "3 h <= duration < 4 h", 4.0), (7, "4 h <= duration < 5 h", 5.0),
    (8, "5 h <= duration < 10 h", 10.0), (9, "10 h <= duration < 24 h", 24.0),
    (10, "24 h <= duration < 2 days", 48.0), (11, "2 days <= duration < 7 days", 168.0),
    (12, "7 days <= duration", math.inf),
]
D29_UNKNOWN = 13

# ----------------------------------------------------------------------------- geometry formulas
LAT_STEP = 180.0 / (2 ** 16 - 1)     # §3.6.1
LON_STEP = 360.0 / (2 ** 17 - 1)     # §3.6.2
R_EARTH_KM = 6378.137                # §3.6.1, WGS84 equatorial radius
# §3.6.3: Lmin = (sqrt(2)/2) * pi*R/(2^16-1) = 0.216 km (printed rounded). The unrounded value
# reproduces all 32 rows of the Annex C §14 table to 3 decimals; 0.216 itself does not.
L_MIN, L_MAX = math.sqrt(2) / 2 * math.pi * R_EARTH_KM / (2 ** 16 - 1), 2500.0
AZ_STEP = 180.0 / 2 ** 6             # §3.6.5


def axis_length_km(i: int) -> float:
    """A14/A15: log10 L(i) = log10 Lmin + i/(2^5-1) * (log10 Lmax - log10 Lmin)."""
    return 10 ** (math.log10(L_MIN) + i / (2 ** 5 - 1) * (math.log10(L_MAX) - math.log10(L_MIN)))


def _axis_delta(i: int) -> float:
    """§3.7.1.3: Delta L(i) = L(i) - L(i-1) for i > 0, L(0) for i = 0."""
    return axis_length_km(i) - axis_length_km(i - 1) if i > 0 else axis_length_km(0)


def refined_axis_km(i: int, k: int) -> float:
    """C3/C4: L(i, k) = L(i) - k/2^3 * Delta L(i)."""
    return axis_length_km(i) - k / 8 * _axis_delta(i)


def _encode_axis(length_km: float, refine: bool) -> tuple[int, int]:
    """Smallest code whose length covers length_km (never shrink the alert area)."""
    length_km = min(max(length_km, 1e-9), L_MAX)
    i = next(j for j in range(32) if axis_length_km(j) >= length_km - 1e-9)
    if not refine:
        return i, 0
    k = max(kk for kk in range(8) if refined_axis_km(i, kk) >= length_km - 1e-9)
    return i, k


def _encode_coord(value: float, origin: float, step: float, nbits: int, refine: bool):
    x = (value - origin) / step
    top = 2 ** nbits - 1
    if not refine:
        return min(max(round(x), 0), top), 0
    i = min(max(math.floor(x), 0), top)
    j = round((x - i) * 8)
    if j == 8:
        i, j = min(i + 1, top), 0
    return i, min(max(j, 0), 7)


# ----------------------------------------------------------------------------- bit packing
def encode_fields(fields: dict) -> str:
    """Pack raw integer field values {A1: int, ...} (A18 as a 15-bit int) into the hex string."""
    v = 0
    for f in FIELDS:
        x = int(fields[f["id"]])
        if not 0 <= x < 2 ** f["bits"]:
            raise ValueError(f"{f['id']}={x} does not fit in {f['bits']} bits")
        v = (v << f["bits"]) | x
    return f"{v << PAD_BITS:0{HEX_DIGITS}x}"


def decode_fields(hex_str: str) -> dict:
    """Inverse of encode_fields: hex string -> {A1: int, ..., A18: int}."""
    h = hex_str.strip().lower().removeprefix("0x").replace(" ", "")
    if len(h) != HEX_DIGITS:
        raise ValueError(f"expected {HEX_DIGITS} hex digits (122 bits + {PAD_BITS} pad), got {len(h)}")
    v = int(h, 16)
    if v & (2 ** PAD_BITS - 1):
        raise ValueError("padding bits are not zero - not produced by this encoder")
    v >>= PAD_BITS
    out = {}
    for f in reversed(FIELDS):
        out[f["id"]] = v & (2 ** f["bits"] - 1)
        v >>= f["bits"]
    return {f["id"]: out[f["id"]] for f in FIELDS}


def to_bits(hex_str: str) -> str:
    """The 122-bit EWM as a '0'/'1' string (padding removed)."""
    return f"{int(hex_str, 16):0{MESSAGE_BITS + PAD_BITS}b}"[:MESSAGE_BITS]


def _pack_sub(layout, values) -> int:
    v = 0
    for (name, bits), x in zip(layout, values):
        if not 0 <= x < 2 ** bits:
            raise ValueError(f"{name}={x} does not fit in {bits} bits")
        v = (v << bits) | x
    return v


def _unpack_sub(layout, value: int) -> dict:
    out, shift = {}, sum(b for _, b in layout)
    for name, bits in layout:
        shift -= bits
        out[name] = (value >> shift) & (2 ** bits - 1)
    return out


# ----------------------------------------------------------------------------- time
def _parse_utc(s) -> datetime:
    if isinstance(s, datetime):
        d = s
    else:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return d if d.tzinfo is None else d.astimezone(timezone.utc).replace(tzinfo=None)


def _week_start(d: datetime) -> datetime:
    return datetime(d.year, d.month, d.day) - timedelta(days=d.weekday())


def encode_onset(onset_utc, sent_utc=None) -> tuple[int, int]:
    """A6, A7 for an onset time; week relative to the broadcast (sent) time. §3.3.1."""
    onset = _parse_utc(onset_utc)
    sent = _parse_utc(sent_utc) if sent_utc is not None else onset
    weeks = (_week_start(onset) - _week_start(sent)).days // 7
    if weeks not in (0, 1):
        raise ValueError(f"onset {onset} must be in the week of sending ({sent}) or the next week")
    minute = int((onset - _week_start(onset)).total_seconds() // 60)
    return weeks, minute + 1


def decode_onset(a6: int, a7: int, reference_utc=None) -> dict:
    if a7 == 0 or a7 > 7 * 1440:
        return {"week": ["current", "next"][a6], "time_of_week": "not used" if a7 == 0 else "reserved"}
    m = a7 - 1
    out = {"week": ["current", "next"][a6], "weekday": WEEKDAYS[m // 1440],
           "time_utc": f"{(m % 1440) // 60:02d}:{m % 60:02d}"}
    if reference_utc is not None:
        t = _week_start(_parse_utc(reference_utc)) + timedelta(weeks=a6, minutes=m)
        out["onset_utc"] = t.isoformat()
    return out


# ----------------------------------------------------------------------------- mapping helpers
def hazard_code(text: str) -> int:
    """Closest A4 entry for our free-text hazard (spec has no 'mobile network outage')."""
    t = (text or "").lower()
    if "112" in t or "emergency number" in t:
        return HAZARD_EMERGENCY_NUMBER_OUTAGE
    if "mobile" in t or "telephone" in t or "phone" in t:
        return HAZARD_TELEPHONE_LINE_OUTAGE
    if "power" in t:
        return HAZARD_POWER_OUTAGE
    for i, name in enumerate(HAZARDS):
        if name.lower() == t:
            return i
    return HAZARD_EMERGENCY_NUMBER_OUTAGE


def severity_code(s: str) -> int:
    s = (s or "").lower()
    return SEVERITIES.index(s) if s in SEVERITIES else 0   # 'minor' -> Unknown (§3.2.2 note)


def duration_code(hours) -> int:
    if hours is None or (isinstance(hours, float) and math.isnan(hours)) or hours >= 24:
        return 0
    return 1 if hours < 6 else 2 if hours < 12 else 3


def d29_code(hours) -> int:
    if hours is None or (isinstance(hours, float) and math.isnan(hours)):
        return D29_UNKNOWN
    return next(c for c, _, hi in D29 if hours < hi)


# ----------------------------------------------------------------------------- public API
def encode_camf(alert: dict, *, sent_utc=None) -> str:
    """Encode one alert dict (web/data/alerts.json item + lon/lat) as CAMF hex (32 digits).

    Required: onset_utc, lon, lat (WGS84), area.radius_km. Optional overrides in the alert:
    message_type ('Alert'), country_code (126 Lithuania), provider_id (placeholder 0),
    hazard_code, duration_h, instruction_a / instruction_b (5-bit codes), outage_duration_h
    (if given -> A17=B4/D29 instead of B1), sent_utc (or keyword) for the A6 week bit.
    """
    lon, lat = alert.get("lon"), alert.get("lat")
    if lon is None or lat is None:
        raise ValueError("alert needs 'lon' and 'lat' (WGS84) to encode the CAMF target area")
    radius = float((alert.get("area") or {}).get("radius_km", 3))
    sent = sent_utc if sent_utc is not None else alert.get("sent_utc")
    a6, a7 = encode_onset(alert["onset_utc"], sent)
    use_b4 = alert.get("outage_duration_h", None) is not None or alert.get("specific") == "B4"
    hz = int(alert.get("hazard_code", hazard_code(alert.get("hazard", ""))))
    if use_b4 and hz not in OUTAGE_HAZARDS:
        raise ValueError("B4/D29 outage duration only defined for INFRASTRUCTURE outage hazards")
    refine = not use_b4
    i_lat, j_lat = _encode_coord(float(lat), -90.0, LAT_STEP, 16, refine)
    i_lon, j_lon = _encode_coord(float(lon), -180.0, LON_STEP, 17, refine)
    i_maj, k_maj = _encode_axis(radius, refine)
    i_min, k_min = i_maj, k_maj          # circle: semi-minor = semi-major
    if use_b4:
        a17, a18 = 3, _pack_sub(SUBFIELDS["B4_outage"], [d29_code(alert.get("outage_duration_h")), 0])
    else:
        a17, a18 = 0, _pack_sub(SUBFIELDS["B1"], [j_lat, j_lon, k_maj, k_min, 0])
    fields = {
        "A1": MESSAGE_TYPES.index(alert.get("message_type", "Alert")),
        "A2": int(alert.get("country_code", COUNTRY_LITHUANIA)),
        "A3": int(alert.get("provider_id", PROVIDER_ID_PLACEHOLDER)),
        "A4": hz,
        "A5": severity_code(alert.get("severity")),
        "A6": a6, "A7": a7,
        "A8": duration_code(alert.get("duration_h")),
        "A9": 0, "A10": LIBRARY_VERSION - 1,
        "A11a": int(alert.get("instruction_a", DEFAULT_INSTRUCTION_A)),
        "A11b": int(alert.get("instruction_b", DEFAULT_INSTRUCTION_B)),
        "A12": i_lat, "A13": i_lon, "A14": i_maj, "A15": i_min,
        "A16": 32,                       # code 100000 = 0 deg; irrelevant for a circle
        "A17": a17, "A18": a18,
    }
    return encode_fields(fields)


def decode_camf(hex_str: str, *, reference_utc=None) -> dict:
    """Decode CAMF hex into an alert-like dict. reference_utc (broadcast time) resolves onset_utc."""
    f = decode_fields(hex_str)
    spec_type = SPECIFIC_TYPES[f["A17"]]
    lat = -90.0 + f["A12"] * LAT_STEP
    lon = -180.0 + f["A13"] * LON_STEP
    maj, mnr = axis_length_km(f["A14"]), axis_length_km(f["A15"])
    specific: dict = {"type": spec_type}
    if spec_type == "B1":
        s = _unpack_sub(SUBFIELDS["B1"], f["A18"])
        lat += s["C1_lat_refine"] * LAT_STEP / 8
        lon += s["C2_lon_refine"] * LON_STEP / 8
        maj = refined_axis_km(f["A14"], s["C3_major_refine"])
        mnr = refined_axis_km(f["A15"], s["C4_minor_refine"])
        specific.update(s)
    elif spec_type == "B2":
        s = _unpack_sub(SUBFIELDS["B2"], f["A18"])
        dl = lambda c: -10 + c * 20 / 2 ** 7 if c <= 63 else -10 + (c + 1) * 20 / 2 ** 7  # §3.7.2
        specific.update(s, hazard_centre_lat=lat + dl(s["C5_dlat"]),
                        hazard_centre_lon=lon + dl(s["C6_dlon"]))
    elif spec_type == "B3":
        s = _unpack_sub(SUBFIELDS["B3"], f["A18"])
        specific.update(s, shift_factor=s["C7_shift"], homothetic_factor=(s["C8_homothetic"] + 1) / 4,
                        bearing_deg=s["C9_bearing"] * 360 / 2 ** 5,
                        note="list C instruction texts not included in this draft")
    elif f["A4"] in OUTAGE_HAZARDS:
        s = _unpack_sub(SUBFIELDS["B4_outage"], f["A18"])
        c = s["D29_outage_duration"]
        specific.update(s, outage_duration=D29[c][1] if c < len(D29) else
                        "Unknown" if c == D29_UNKNOWN else "reserved")
    else:
        specific.update(raw=f["A18"], note="B4 lower-level fields for this hazard not decoded")
    ia, ib = f["A11a"], f["A11b"]
    texts = [t for t in ((LIST_A[ia] if f["A9"] == 0 else None),
                         (LIST_B[ib] if f["A9"] == 0 else None)) if t]
    onset = decode_onset(f["A6"], f["A7"], reference_utc)
    out = {
        "status": STATUS_LABEL,
        "format": FORMAT_LABEL,
        "message_type": MESSAGE_TYPES[f["A1"]],
        "country": COUNTRIES.get(f["A2"], f"code {f['A2']}"),
        "country_code": f["A2"],
        "provider_id": f["A3"],
        "sender": f"provider #{f['A3']} of {COUNTRIES.get(f['A2'], f['A2'])} (placeholder, no list published)",
        "hazard": HAZARDS[f["A4"]] if f["A4"] < len(HAZARDS) else "reserved",
        "hazard_code": f["A4"],
        "severity": SEVERITIES[f["A5"]],
        "onset": onset,
        "duration": DURATIONS[f["A8"]],
        "library": {"type": LIBRARY_TYPES[f["A9"]], "version": f["A10"] + 1},
        "instruction_codes": {"A": f"IC-A-{ia + 1:02d}", "B": f"IC-B-{ib + 1:02d}"},
        "instruction_en": " ".join(texts) if texts else None,
        "area": {"lat": round(lat, 6), "lon": round(lon, 6), "semi_major_km": round(maj, 3),
                 "semi_minor_km": round(mnr, 3), "azimuth_deg": -90 + f["A16"] * AZ_STEP},
        "specific_settings": specific,
        "fields": f,
    }
    if maj == mnr:
        out["area"]["radius_km"] = round(maj, 3)
    if "onset_utc" in onset:
        out["onset_utc"] = onset["onset_utc"]
    return out


def annotate(alerts: list[dict], *, sent_utc=None, register: bool = True) -> list[dict]:
    """Add 'camf_hex' to every alert with lon/lat (others unchanged). Registers provenance."""
    n = 0
    for a in alerts:
        if a.get("lon") is not None and a.get("lat") is not None:
            a["camf_hex"] = encode_camf(a, sent_utc=sent_utc)
            n += 1
    if register:
        from blackout import sources
        sources.note("ewss_camf", "SIMULATED", f"{SPEC} ({SPEC_URL})",
                     f"{n} alerts bit-encoded as CAMF-structured draft: field layout/lengths/tables per "
                     "spec; A3 provider id and A10 library version are placeholders; hex = 122 bits + "
                     "6 zero pad bits (our convention); no spec test message to verify against; "
                     "broadcast simulated (EWSS not operational)")
    return alerts


def add_coords_from_villages(alerts: list[dict], villages_geojson: Path) -> list[dict]:
    """Fill lon/lat from web/data/villages.geojson by area.village_id (for the CLI)."""
    g = json.loads(Path(villages_geojson).read_text(encoding="utf-8"))
    pos = {}
    for feat in g.get("features", []):
        geom = feat.get("geometry") or {}
        if geom.get("type") == "Point":
            pos[feat["properties"].get("village_id")] = geom["coordinates"][:2]
    for a in alerts:
        vid = (a.get("area") or {}).get("village_id")
        if a.get("lon") is None and vid in pos:
            a["lon"], a["lat"] = pos[vid]
    return alerts


def main(argv=None):
    root = Path(__file__).resolve().parent.parent
    p = argparse.ArgumentParser(description="Encode web/data/alerts.json as CAMF hex (draft)")
    p.add_argument("--alerts", default=str(root / "web" / "data" / "alerts.json"))
    p.add_argument("--villages", default=str(root / "web" / "data" / "villages.geojson"))
    p.add_argument("--sent", default=None, help="broadcast time UTC (default config.STORM_START_UTC)")
    a = p.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sent = a.sent
    if sent is None:
        try:
            import config
            sent = config.STORM_START_UTC
        except Exception:
            sent = None
    alerts = json.loads(Path(a.alerts).read_text(encoding="utf-8"))
    if Path(a.villages).exists():
        add_coords_from_villages(alerts, Path(a.villages))
    print(f"{SPEC}\n{FORMAT_LABEL}\nsent (A6 week reference): {sent}")
    for al in alerts:
        name = (al.get("area") or {}).get("village", "?")
        if al.get("lon") is None:
            print(f"  {name}: no coordinates - skipped")
            continue
        h = encode_camf(al, sent_utc=sent)
        d = decode_camf(h, reference_utc=sent)
        print(f"  {name:14} {h}  {d['hazard']} | {d['severity']} | onset {d.get('onset_utc')} | "
              f"({d['area']['lat']:.5f}, {d['area']['lon']:.5f}) r={d['area'].get('radius_km')} km | "
              f"{d['instruction_codes']['A']}+{d['instruction_codes']['B']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
