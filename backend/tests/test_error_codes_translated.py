"""D3: every business-rule error code the server raises has a message in all three languages.

Presence before absence: the scan must find a sane number of raise sites first, or an empty scan
would pass vacuously.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCALES = ROOT.parent / "frontend" / "src" / "locales"
RAISE = re.compile(r'raise\s+\w+\((?:[^()]|\([^()]*\))*?\bcode="([a-z_]+)"', re.S)


def raised_codes() -> set[str]:
    codes: set[str] = set()
    for path in ROOT.rglob("*.py"):
        if any(p in path.parts for p in (".venv", "tests", "migrations", "node_modules")):
            continue
        codes |= set(RAISE.findall(path.read_text(encoding="utf-8")))
    return codes


def test_the_scan_finds_the_raise_sites_it_is_meant_to_check():
    codes = raised_codes()
    assert len(codes) >= 40, f"only {len(codes)} codes found; the scan is broken"
    assert {
        "payment_exceeds_total",
        "no_farms",
        "invalid_answer",
        "not_enough_quantity_to_confirm",
    } <= codes


def test_every_raised_code_has_a_message_in_en_mr_and_hi():
    codes = raised_codes()
    assert codes
    for lang in ("en", "mr", "hi"):
        errors = json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))["apiErrors"]
        assert len(errors) >= 40, f"{lang}: apiErrors looks empty"
        missing = sorted(c for c in codes if c not in errors)
        assert not missing, f"{lang}: no translation for {missing}"
