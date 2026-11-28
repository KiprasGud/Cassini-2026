"""Audit web/assets/i18n.js, app.js, index.html, and report.html for complete EN/LT coverage."""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"


def _parse_dicts(js_text: str) -> tuple[dict[str, str], dict[str, str]]:
    en_m = re.search(r"en:\s*\{(.*?)\n\s*\},\n\s*lt:\s*\{", js_text, re.S)
    lt_m = re.search(r"lt:\s*\{(.*?)\n\s*\},\n\s*\};", js_text, re.S)
    assert en_m and lt_m, "Could not locate en/lt blocks in web/assets/i18n.js"

    def extract(block: str) -> dict[str, str]:
        out = {}
        for m in re.finditer(r"^\s*([A-Za-z0-9_]+):\s*(['\"])((?:\\.|(?!\2).)*)\2", block, re.M):
            out[m.group(1)] = m.group(3)
        # Also handle multi-key single lines like: step1h: '...', step1d: '...',
        for m in re.finditer(r"([A-Za-z0-9_]+):\s*(['\"])((?:\\.|(?!\2).)*)\2", block):
            out.setdefault(m.group(1), m.group(3))
        return out

    return extract(en_m.group(1)), extract(lt_m.group(1))


def test_i18n_dictionaries_match_and_nonempty():
    en, lt = _parse_dicts((WEB / "assets" / "i18n.js").read_text(encoding="utf-8"))
    assert set(en) == set(lt), f"Mismatch en-lt={set(en) - set(lt)}, lt-en={set(lt) - set(en)}"
    empty = [k for k, v in {**en, **lt}.items() if not v.strip()]
    assert not empty, f"Empty i18n values: {empty}"


def test_all_rendered_tr_keys_exist_in_both_languages():
    en, lt = _parse_dicts((WEB / "assets" / "i18n.js").read_text(encoding="utf-8"))
    both = set(en) & set(lt)
    missing = []
    for path in (WEB / "assets" / "app.js", WEB / "report.html"):
        text = path.read_text(encoding="utf-8")
        for _, key in re.findall(r"\btr\(\s*(['\"])([A-Za-z0-9_]+)\1\s*[,)]", text):
            if key not in both:
                missing.append(f"{path.name}: tr('{key}')")
    # Dynamic status keys ('st' + status)
    for st in ("stREAL", "stPARTIAL", "stINFERRED", "stSIMULATED", "stLIVE"):
        if st not in both:
            missing.append(f"dynamic status key: {st}")
    assert not missing, f"Missing i18n keys: {missing}"


def test_set_text_keys_and_ids_exist():
    en, lt = _parse_dicts((WEB / "assets" / "i18n.js").read_text(encoding="utf-8"))
    both = set(en) & set(lt)
    app_js = (WEB / "assets" / "app.js").read_text(encoding="utf-8")
    index_html = (WEB / "index.html").read_text(encoding="utf-8")
    html_ids = set(re.findall(r'id="([^"]+)"', index_html))

    # Single-arg setText('k') and array passed to forEach((k) => setText(k))
    single_keys = re.findall(r"setText\(\s*'([A-Za-z0-9_]+)'\s*\)", app_js)
    arr_m = re.search(r"\[([^\]]+)\]\.forEach\(\(k\)\s*=>\s*setText\(k\)\)", app_js, re.S)
    assert arr_m
    single_keys += re.findall(r"'([A-Za-z0-9_]+)'", arr_m.group(1))
    for k in single_keys:
        assert k in both, f"setText('{k}') missing from I18N"
        assert k in html_ids, f"setText('{k}') id missing from index.html"


def test_i18n_persistence_navigator_html_lang_and_intl():
    i18n_js = (WEB / "assets" / "i18n.js").read_text(encoding="utf-8")
    app_js = (WEB / "assets" / "app.js").read_text(encoding="utf-8")
    report_html = (WEB / "report.html").read_text(encoding="utf-8")

    assert "navigator.language" in i18n_js
    assert "localStorage" in i18n_js
    assert "Intl.NumberFormat" in i18n_js and "Intl.DateTimeFormat" in i18n_js
    assert "document.documentElement.lang = lang" in app_js
    assert "document.documentElement.lang = lang" in report_html
    assert "lang === 'lt'" not in app_js
    assert "lang === 'lt'" not in report_html
