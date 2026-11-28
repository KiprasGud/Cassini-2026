"""WP01 tests: OSNMA summary (always) and GnssLogger parsing / full OSNMA run (only if OSNMAlib is cloned)."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "wp01"
LIB = ROOT / "osnma" / "OSNMA"


def _load(name):
    spec = importlib.util.spec_from_file_location(f"wp01_{name}", ROOT / "osnma" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ro = _load("run_osnma")
needs_lib = pytest.mark.skipif(not (LIB / "osnma").exists(), reason="OSNMAlib not cloned (osnma/OSNMA)")


def test_summarise_real_trimmed_status_log(tmp_path):
    out = tmp_path / "osnma_status.json"
    s = ro.summarise(FIX / "status_log_sample_first6.json", "sample", "osnmalib_sample_sbf", out,
                     "OSNMA_PublicKey_2.xml")
    assert json.loads(out.read_text()) == s
    for k in ("input", "subframes", "authenticated", "max_authenticated_satellites", "ttfaf_s",
              "osnmalib_final_state", "status_log"):
        assert k in s  # C01 keys
    assert s["subframes"] == 6
    assert s["authenticated"] is True
    assert s["max_authenticated_satellites"] == 9
    assert s["ttfaf_s"] == 90          # 480090 -> 480180
    assert s["osnmalib_final_state"] == "STARTED"
    assert s["crew_device"] is False and "not a crew device" in s["label"]
    assert s["nma_status"] == "OPERATIONAL"
    assert s["recording_start_utc"] == "2025-12-12T13:21:12Z"  # GST WN 1372 TOW 480090


def test_summarise_unauthenticated(tmp_path):
    log = [{"metadata": {"GST_subframe": [1372, 100 + 30 * i], "OSNMAlib_status": "COLD_START"},
            "authenticated_nav_data": {"ADKD0": {"11": {}, "12": {}}} if i else None} for i in range(3)]
    f = tmp_path / "status_log.json"
    f.write_text(json.dumps(log))
    s = ro.summarise(f, "x", "gnsslogger", None)
    assert s["authenticated"] is False and s["ttfaf_s"] is None
    assert s["max_authenticated_satellites"] == 2 and s["crew_device"] is True


def test_gst_to_utc_epoch():
    assert ro.gst_to_utc(0, 18) == "1999-08-22T00:00:00Z"


def test_load_status_missing(tmp_path):
    assert ro.load_status(tmp_path / "nope.json") is None


def test_missing_gnsslogger_file_returns_none(tmp_path):
    assert ro.main(["--gnsslogger", str(tmp_path / "nope.txt"), "--out", str(tmp_path / "o.json")]) is None
    assert not (tmp_path / "o.json").exists()


def test_fixture_is_marked_synthetic():
    assert ro.is_synthetic_gnsslogger(FIX / "gnsslogger_from_sbf_5min.txt")


@needs_lib
def test_gnsslogger_encoding_roundtrip():
    """Pages written by sbf_to_gnsslogger parse back bit-exact through OSNMAlib's AndroidGNSSLog."""
    conv = _load("sbf_to_gnsslogger")
    sys.path.insert(0, str(LIB))
    from osnma.input_formats.input_misc import AndroidGNSSLog
    pages = list(AndroidGNSSLog(str(FIX / "gnsslogger_from_sbf_5min.txt"), gnss_chipset="broadcom"))
    assert len(pages) > 1000
    p = pages[0]
    assert p.gst_page.tow % 2 == 1 and len(p.nav_bits) == 240
    # re-encode and parse again: identical bits
    raw = conv.encode_page(p.nav_bits, "broadcom")
    line = ["Nav", str(p.svid), "1537", "1", "0", "0"] + [str(b) for b in raw]
    reader = AndroidGNSSLog.__new__(AndroidGNSSLog)
    from osnma.input_formats.input_misc import GnssChipset
    reader.gnss_chipset = GnssChipset.BROADCOM
    assert reader._get_formatted_bits(line) == p.nav_bits


@needs_lib
def test_full_osnma_run_on_gnsslogger_fixture(tmp_path):
    status = ro.run("gnsslogger", FIX / "gnsslogger_from_sbf_5min.txt", logs=tmp_path / "logs")
    s = ro.summarise(status, "fixture", "gnsslogger_synthetic", tmp_path / "o.json")
    assert s["authenticated"] is True
    assert s["max_authenticated_satellites"] >= 4
    assert s["crew_device"] is False
