"""Self-review (2026-06-07) Round-3 regression guards (static_checks precision).

D6: scan_symbols' SDK allowlist missed current Apple types (Charts/MapKit/PhotosUI/
    SwiftUI) → flagged them undefined_symbol → BLOCKED a green gate (the worst case
    the corpus check names). Allowlisting kills the FP; ambiguous domain words
    (Map/Chart/Marker/Annotation) stay OUT so a user-defined one is still catchable.
D7: hardcoded_secret missed Google API keys (AIza…). High-precision token added.
"""

from agent_appdev.static_checks import scan_symbols, scan_text


def test_d6_current_sdk_types_no_longer_false_positive():
    corpus = {"V.swift":
              "struct V { let b: [BarMark]; var p: MapCameraPosition; "
              "var i: PhotosPickerItem; var cs: ColorScheme; "
              "func mk() -> AsyncImage { fatalError() } }"}
    kinds = {v.kind for v in scan_symbols(corpus)}
    assert "undefined_symbol" not in kinds


def test_d6_omitted_ambiguous_name_still_catchable():
    # 'Marker' was deliberately NOT allowlisted (common user domain word). An
    # undefined reference to it in a type position must still be flagged (recall).
    corpus = {"V.swift": "struct V { var m: Marker }"}
    kinds = {v.kind for v in scan_symbols(corpus)}
    assert "undefined_symbol" in kinds


def test_d6_genuinely_undefined_type_still_flagged():
    corpus = {"V.swift": "struct V { var x: TotallyUndefinedThing }"}
    assert any(v.kind == "undefined_symbol" for v in scan_symbols(corpus))


def test_d7_google_api_key_flagged():
    # real Google API keys are exactly AIza + 35 chars = 39 chars
    key = "AIza" + "Sy0123456789abcdefghij0123456789ABC"  # 35 chars after AIza
    assert len(key) == 39
    v = scan_text(f'let k = "{key}"', "x.swift")
    assert any(x.kind == "hardcoded_secret" for x in v)


def test_d7_placeholder_still_suppressed():
    assert scan_text('let apiKey = "your_key_here"', "x.swift") == []
